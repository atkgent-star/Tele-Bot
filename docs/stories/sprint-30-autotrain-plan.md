---
title: Sprint 30 - Auto Train Scheduler & Frontend Expansion
version: 2.0.0
objective: Thiết lập lịch trình Auto Train trên Frontend và tái cấu trúc kiến trúc Master-Worker Dispatcher cho 9 mô hình MLOps V2
status: planning
---

# Sprint 30: Auto Train Scheduler & Frontend Expansion (Production-Grade Architecture)

**Mục tiêu:** 
1. Mở rộng tính năng cho phép người dùng tự động bật/tắt quá trình huấn luyện Machine Learning (ML) trên Frontend theo khung giờ chỉ định (VD: 00:00 đến 04:00 sáng).
2. Cập nhật lại toàn bộ danh sách 9 mô hình ML mới nhất từ Sprint 29 lên giao diện để người dùng có thể chọn.
3. **[CRITICAL]** Thay thế triệt để cơ chế chạy vòng lặp vô hạn & `taskkill` thô sơ bằng kiến trúc **Master-Worker Dispatcher** kết hợp **Atomic Write**, giải quyết dứt điểm Memory Leak và rủi ro hỏng file model XGBoost.

---

## I. Giải Quyết Lỗ Hổng Kỹ Thuật (Gap Analysis)

Dựa trên góc nhìn của chuyên gia MLOps, hệ thống cũ có các lỗ hổng cực kỳ nguy hiểm đã được xử lý trong thiết kế V2 này:
1. **Loại bỏ `taskkill`:** `taskkill` cắt đứt tiến trình đang ghi file hoặc giao tiếp DB, gây Corrupt Model hoặc Locked SQLite.
2. **Khắc phục Memory Leak:** Chạy vòng lặp XGBoost liên tục nhiều giờ khiến Python không thể nhả bộ nhớ C++ DMatrix về cho OS, làm phình RAM.
3. **Chống hỏng file (Atomic Write):** Đảm bảo an toàn tuyệt đối khi ghi file Model.

---

## II. Proposed Changes (Chi tiết triển khai)

### 1. Kiến trúc Master-Worker Dispatcher (Phần Lõi - Backend)

Thay vì các Trainer tự chạy vòng lặp vô hạn `while True`, chúng sẽ được sửa đổi để chỉ chạy một lượng Trials nhỏ (Ví dụ: `n_trials=20`) rồi tự động kết thúc (Graceful Exit).

#### [MODIFY] `src/dinhso_engine.py` (Master Dispatcher)
- Bổ sung file lưu cấu hình `autotrain_config.json`.
- Thêm API `GET /api/settings/autotrain` và `POST /api/settings/autotrain`.
- **Background Scheduler Manager**: Thêm một job chạy mỗi 1 phút bằng `AsyncIOScheduler`.
  - **Logic Thời Gian (Midnight Span):** 
    ```python
    if start_hour < end_hour:
        is_active = start_hour <= current_hour < end_hour
    else: # Chạy xuyên đêm
        is_active = current_hour >= start_hour or current_hour < end_hour
    ```
  - **Dispatcher Logic:** 
    - Nếu nằm **TRONG** khung giờ (`is_active == True`): Master sẽ quyét hệ thống qua `psutil`. Đối với mỗi model được tick chọn, nếu thấy tiến trình của model đó KHÔNG CÒN CHẠY, Master lập tức "Bơm" (Spawn) một Worker mới bằng lệnh: `subprocess.Popen("python ... --trials 20")`. 
    - Nếu nằm **NGOÀI** khung giờ (`is_active == False`): Master **KHÔNG LÀM GÌ CẢ**. Worker nào đang chạy nốt 20 vòng sẽ tự kết thúc êm ái, đảm bảo Model được lưu trọn vẹn và RAM được trả lại cho OS. Tuyệt đối không dùng lệnh kill.
  - **Mapping Dictionary:** Bắt buộc phải khai báo một `TRAINER_SCRIPT_MAP` để ánh xạ chính xác Frontend ID sang đường dẫn file Python (VD: `"vip_ensemble": "src/strategy/trainers/trainer_vip_ensemble.py"`).

#### [MODIFY] Tất cả 9 file `src/strategy/trainers/*.py` (Worker)
- Sửa đổi phương thức `run_infinite_loop()` thành `start_evolution(max_loops=20)` (hoặc tương tự) để Optuna chỉ chạy hữu hạn số vòng rồi thoát an toàn.
- **Argparse CLI:** Bắt buộc bổ sung thư viện `argparse` vào khối `if __name__ == "__main__":` của tất cả 9 file (nếu chưa có) để nhận diện cờ `--trials` (ví dụ: `python ... --trials 20`).
- **Áp dụng Atomic Write:** Sửa lại toàn bộ các đoạn code `final_model.save_model("models/X.json")` thành:
  ```python
  tmp_path = "models/X_tmp.json"
  final_model.save_model(tmp_path)
  os.replace(tmp_path, "models/X.json")
  ```

---

### 2. Mở Rộng Giao Diện (Frontend)

#### [MODIFY] `src/frontend_app/src/components/StreamManager.jsx`
- Thay thế danh sách `initialStreams` cũ bằng danh sách 9 Trainers mới với định dạng chuẩn mực như sau:
  ```javascript
  const initialStreams = [
    { id: 'base_stream', name: 'Base Stream (Can Chi/Tứ Trụ)' },
    { id: 'vip_ensemble', name: 'VIP Ensemble Alpha' },
    { id: 'de', name: 'Top 2 M1/M2' },
    { id: 'xien', name: 'Combo 2/3' },
    { id: 'l2_khung3', name: 'Match 2 Số - Khung 3' },
    { id: 'l2_intraday', name: 'Match 2 Số - Intraday' },
    { id: 'l3_cang', name: 'Match 3 - Tâm Center Digit' },
    { id: '3_cang', name: 'Top 2 3 Center Digit' },
    { id: 'news', name: 'News Event-Driven' },
    { id: 'ensemble', name: 'Ensemble Alpha' }
  ];
  ```
- Cập nhật giao diện khu vực **"Evolutionary ML Trainer"** hoặc tạo mới **"Auto Train Scheduler"**:
  - Tích hợp Dropdown/Input cho `Start Hour` (0-23) và `End Hour` (0-23).
  - Checkbox List cho phép tick chọn các Model sẽ tham gia chạy ngầm.
  - Nút "Save Auto Train Config".
- Tự động lấy cấu hình từ API khi tải trang.

#### [MODIFY] `src/frontend_app/src/services/api.js`
- Bổ sung 2 endpoint gọi API: `getAutoTrainConfig` và `saveAutoTrainConfig`.

---

## III. Kế Hoạch Chạy Thử & Xác Minh (Verification Plan)

### Manual Verification
1. Truy cập vào giao diện Dashboard React.
2. Tại phần "Auto Train Scheduler", cấu hình `Start = Giờ hiện tại` và `End = Giờ hiện tại + 1`. Chọn mô hình "VIP Ensemble" và "Top 2". Nhấn Lưu.
3. Giám sát Terminal Backend, sẽ thấy thông báo Master Dispatcher tự động kích hoạt 2 tiến trình con `--trials 20`.
4. Đợi các tiến trình chạy xong 20 vòng (khoảng 1-2 phút). Sau khi tiến trình tắt (nhả RAM), Master Dispatcher sẽ nhận diện tiến trình vừa tắt và ngay lập tức "bơm" tiếp lượt thứ 2.
5. Sửa `End = Giờ hiện tại` để làm khung giờ bị hết hạn.
8. Khi Worker đang chạy xong nốt lượt cuối cùng, Master Dispatcher sẽ đứng im, không bơm việc mới. Python tự động thoát, giải phóng 100% RAM, các file JSON Model được ghi an toàn nhờ lệnh `os.replace`.

---

## IV. Xử Lý Xung Đột Hệ Thống Cũ (Bridging The Gap)

Để đảm bảo hệ thống vận hành trơn tru mà không phá vỡ các luồng (Inference & Telegram) cũ, Agent phải thực hiện 2 bản vá sau:

### 1. Vá Xung Đột Điều Phối (Orchestrator Conflict)
Hệ thống cũ có tính năng tự động Train vào 2h sáng thứ 7 được **Hardcode** trong `orchestrator.py`. Việc này sẽ tranh chấp (Race Condition) với hệ thống Auto Train Scheduler mới.
- **[MODIFY] `src/orchestrator.py`:** 
  - Tìm và **XÓA BỎ** khối code từ `if mode == "weekly":` liệt kê mảng 8 lệnh `python -m src.strategy.trainers...` (khoảng dòng 126 - 142).
  - Giữ lại các lệnh liên quan đến Ingestion (Scrape) và Inference. 
  - Mục tiêu: Tách bạch hoàn toàn — `orchestrator.py` chỉ lo Data Ingestion và Inference. Trách nhiệm Training giao 100% cho Master Dispatcher trong `dinhso_engine.py`.

### 2. Vá Lệch Pha Dữ Liệu Dự Báo (Inference Mismatch)
Ở Sprint 29, 9 mô hình đã chuyển sang dùng `pd.factorize()` thay cho `pd.get_dummies()`. Nếu luồng Inference vẫn nạp dữ liệu cũ bằng dummies, XGBoost sẽ báo lỗi `Feature Mismatch` và tịt ngòi.
- **[MODIFY/CHECK] `src/scripts/ml_inference_runner.py`:**
  - AI Developer Agent bắt buộc phải vào file này rà soát hàm nạp dữ liệu (data preprocessing).
  - Phải đảm bảo luồng Inference sử dụng đúng method `prepare_data` hoặc `factorize()` được import thẳng từ các lớp Trainer tương ứng. Tuyệt đối không để sót bất kỳ dòng `pd.get_dummies()` nào đối với các cột categorical (Can Chi, Tứ Trụ).
