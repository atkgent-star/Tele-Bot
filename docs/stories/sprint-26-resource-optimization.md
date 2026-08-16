# Sprint 26: Kế Hoạch Tối Ưu Hóa Tài Nguyên & Phòng Chống Tràn RAM (OOM)

## Metadata
- **Mục tiêu**: Khắc phục triệt để tình trạng nghẽn CPU 100% và tràn RAM (OOM) do các tiến trình huấn luyện AI chạy ngầm.
- **Tác giả**: Antigravity AI
- **Trạng thái**: Kế hoạch Top xuất (Chờ duyệt)
- **Tài liệu liên quan**:
  - [sprint-20-background-services-plan.md](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint-20-background-services-plan.md)
  - [.brain](file:///e:/GrowMindset/Dinh%20so/.brain)

---

## 1. Phân Tích Nguyên Nhân Nghẽn Tài Nguyên (Root Cause)

1. **Chạy song song quá nhiều tiến trình**: `train_all_streams.py` khởi chạy song song 6-7 luồng trainer cùng lúc bằng lệnh `subprocess.Popen`. 
2. **Spawn đa tiến trình trong Optuna**: Mỗi trainer lại gọi `study.optimize(..., n_jobs=2)` (hoặc `n_jobs=-1`). Trên hệ điều hành Windows, Optuna sử dụng cơ chế `spawn` để tạo tiến trình con mới, nạp lại toàn bộ thư viện Pandas, XGBoost (~300MB - 500MB RAM/process). Việc này nhân số tiến trình lên gấp 3 lần, tiêu tốn 10GB-15GB RAM ngay lập tức và gây nghẽn CPU 100%.
3. **Lỗi khóa SQLite**: Nhiều tiến trình con Optuna cùng ghi vào một file SQLite `models/optuna_memory.db` gây lỗi tranh chấp ghi (Database is locked) dẫn đến treo tiến trình.
4. **Memory Leak trong vòng lặp**: Các tiến trình chạy 300 vòng lặp Optuna liên tục nhưng không giải phóng các đối tượng Python và XGBoost C++ bộ nhớ cuối mỗi loop.
5. **Zombie Processes**: Lệnh kết thúc `p.terminate()` trên Windows chỉ kill tiến trình cha. Các tiến trình con do Optuna sinh ra trở thành tiến trình mồ côi (zombie) tiếp tục chiếm RAM.

---

## 2. Giải Pháp Khắc Phục Hệ Thống (Architecture Patch)

### Giải pháp 2.1: Chạy Tuần Tự (Sequential Evolution)
Thay đổi logic trong `train_all_streams.py` để chạy tuần tự từng trainer trong danh sách. Tại một thời điểm chỉ có tối đa 1 trainer hoạt động.

### Giải pháp 2.2: Triệt Tiêu Đa Tiến Trình của Optuna (`n_jobs=1`)
Ép `n_jobs=1` cho toàn bộ các lệnh gọi `study.optimize` trong tất cả các file trainer. Việc này loại bỏ việc spawn tiến trình con của Optuna, tiết kiệm 100% RAM phụ trội và triệt tiêu lỗi khóa SQLite.

### Giải pháp 2.3: Giới Hạn CPU của XGBoost (`n_jobs=1` hoặc `n_jobs=2`)
Cấu hình tham số `n_jobs` của `XGBClassifier` về `1` hoặc `2` để tránh việc XGBoost chiếm dụng toàn bộ các core CPU của hệ thống, giữ cho máy tính chạy mượt mà.

### Giải pháp 2.4: Bộ Dọn Rác Triệt Để (Hard GC Memory Clean)
Thêm `del study`, `del base_model`, `del final_model` và `gc.collect()` vào cuối mỗi vòng lặp lớn trong toàn bộ các trainer.

### Giải pháp 2.5: Giám Sát RAM Tự Động (Memory Guard)
Tích hợp thư viện `psutil` vào `train_all_streams.py` để theo dõi RAM. Nếu RAM sử dụng > 90% hoặc RAM trống < 1GB, hệ thống tự động tạm dừng 60 giây hoặc dừng hẳn trainer hiện tại để tự cứu hệ thống.

### Giải pháp 2.6: Kill Tiến Trình Triệt Để trên Windows
Sử dụng `taskkill /F /T /PID {pid}` thay cho `p.terminate()` để tiêu diệt toàn bộ cây tiến trình con, chống zombie.

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Implementation Plan)

### Bước 1: Patch `train_all_streams.py`
- Chuyển logic từ chạy song song sang tuần tự.
- Thêm cơ chế Memory Guard bằng `psutil`.
- Thay thế `p.terminate()` bằng `taskkill /F /T`.

### Bước 2: Patch 9 Trainers trong `src/strategy/trainers/` và `auto_trainer.py`
Các file cần patch `n_jobs=1` cho Optuna và XGBoost:
1. [trainer_vip_ensemble.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_vip_ensemble.py)
2. [trainer_de.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_de.py)
3. [trainer_combo_legacy.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_combo_legacy.py)
4. [trainer_news.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_news.py)
5. [trainer_center_digit.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_center_digit.py)
6. [trainer_l2_khung3.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_l2_khung3.py)
7. [trainer_l2_intraday.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_l2_intraday.py)
8. [trainer_top3_legacy.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_top3_legacy.py)
9. [auto_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/auto_trainer.py)

### Bước 3: Đồng bộ hóa cơ chế giải phóng bộ nhớ (GC)
Thêm khối dọn dẹp RAM cuối mỗi vòng lặp `max_loops`.

### Bước 4: Tự động dừng sớm khi đạt chỉ tiêu (Early Stopping)
Nếu tìm thấy mô hình Champion có PnL OOS Test đạt chỉ tiêu tối thiểu (ví dụ: > 500,000 VND), dừng trainer sớm để chuyển sang trainer khác.
