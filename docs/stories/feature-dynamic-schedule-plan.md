# Kế Hoạch Triển Khai: Tái Cấu Trúc "True Full Pipeline" (Exploration + Exploitation)

## 1. Mổ Xẻ Thực Trạng Hiện Tại (Trùng lặp, Thiếu sót, Sai lệch)

Khi rà soát lại toàn bộ kiến trúc MLOps V2, hệ thống đang gặp phải các vấn đề nghiêm trọng về sự phân mảnh:

- **Sự Trùng Lặp (Overlap):** Hệ thống có cả script cày tay (`train_all_streams.py`) và hàm cày tự động (`master_dispatcher_job` trong FastAPI). Cả hai làm cùng một nhiệm vụ là cày Optuna 5 năm tìm Model vô địch. Việc có 2 nơi gọi cày ngầm rất dễ gây xung đột tài nguyên nếu không tắt bản cày tay.
- **Sự Thiếu Sót (Missing Component):** Trong hàm cày tự động `master_dispatcher_job`, danh sách quản lý hoàn toàn thiếu vắng **M8 (Trọng tài Consensus)** và **M4 (Trọng tài Meta-Evolution)**. Dẫn đến 2 AI quan trọng nhất bị bỏ đói, không được tiến hóa ban ngày.
- **Sự Sai Lệch Trí Nhớ (Hallucination):** File `nightly_maintenance.py` (chạy lúc 02:00) được thiết kế với mục đích "Cập nhật hàng ngày". Nhưng code bên trong (`backtest_runner.py`) lại **thiếu lệnh nạp Memory (`load_latest`)**. Hậu quả: Thay vì học tăng cường 1 ngày, nó xóa sạch trí nhớ 5 năm và train lại từ con số 0. Tệ hơn, nó bị comment khóa mất 12 luồng, chỉ chạy đúng 6 luồng.
- **Lỗ Hổng Dòng Chảy (Orchestrator):** `orchestrator.py` hiện tại chạy cào data, xong lại đè đầu M4 ra train ngay lập tức, bỏ qua hoàn toàn việc nhồi data mới vào M1-M3.

---

## 2. Kế Hoạch Tái Cấu Trúc Thành 4 Module Chuẩn Mực

Để giải quyết triệt để, chúng ta đập bỏ sự lôm côm và xây dựng lại "True Full Pipeline" theo 4 Module nối tiếp nhau:

### MODULE 1: THE MINER (Cày Ngầm Khám Phá - Exploration)
- **Bản chất:** Chạy ngầm ban ngày để bới rác 5 năm tìm Vàng (Champion Model).
- **Trị dứt điểm trùng lặp:** Bỏ dùng script tay, chỉ sử dụng duy nhất `master_dispatcher_job` tích hợp trong FastAPI để có kiểm soát RAM/CPU.
- **Bổ sung Thiếu sót:** Khai báo thêm `m8_consensus` và `m4_meta_evolution` vào biến `TRAINER_SCRIPT_MAP` để bộ cày ngầm bao phủ 100% mọi AI của dự án.
- **Frontend UI "Silent Train All Day":** Cung cấp công tắc trên React. Bật ON -> Hệ thống bỏ qua mốc giờ, tuần tự cày 24/7. Tắt OFF -> Hiện ô nhập giờ (Ví dụ 11h-13h) để gò luồng cày vào giờ nghỉ.

### MODULE 2: THE EXPLOITER (Cập Nhật Trí Nhớ Hàng Ngày - Exploitation)
- **Bản chất:** Chạy trước giờ chốt số để "Mài gươm", đảm bảo AI học được số Match Top 2 vừa xổ hôm nay.
- **Khắc phục Sai lệch:** Viết mới hoàn toàn script `src/mlops/daily_top_k_updater.py`:
  1. Đọc tham số `top_k` (Ví dụ: bốc Top 3 hoặc Top 5 model xịn nhất do Module 1 cày ra).
  2. Dùng lệnh `xgb_model = existing_model` để **nạp toàn bộ trí nhớ cũ (Warm Start)**.
  3. Lấy đúng 1 dòng dữ liệu draw_result của ngày hôm nay nhồi vào. Train 1 epoch.
  4. Save đè lại file và đẩy sang bước Inference.

### MODULE 3: MASTER ORCHESTRATOR & SETTINGS API (Xếp Lịch Tự Động)
- Sắp xếp lại luồng `orchestrator.py` chạy tuần tự:
  Cào Data -> Build Parquet -> **Gọi Module 2 (`daily_top_k_updater.py`)** -> Train M4 -> Module 4.
- **API `POST /api/settings/schedule`:** Nhận JSON cấu hình từ Frontend: `{ "pipeline_time": "19:55", "top_k": 3, "silent_train_all_day": true }` và cập nhật trực tiếp vào Scheduler trong bộ nhớ.

### MODULE 4: THE BROADCASTER (Chốt Số & Đẩy Dữ Liệu Lên Frontend/Telegram)
Đây là chốt chặn cuối cùng sau khi Full Luồng hoàn tất (Khoảng 19:56):
- **Phía Inference (`ml_inference_runner.py`):** Sau khi dàn AI dự báo xong, kết quả (Prediction, Confidence Score, Entry/SL/TP) sẽ được lưu xuống DB SQLite (`ModelSignal`) và xuất ra file `pre_filled_report.json`.
- **Phía API & Frontend:** Các Component React sẽ call API `/api/vltk/consensus` (hoặc Dashboard API) để fetch toàn bộ kết quả lên UI theo thời gian thực (Hiển thị Top 10 Models, Bảng PnL mới nhất).
- **Phía Telegram:** Tích hợp `telegram_bot.py`. Ngay khi file report sinh xong, Orchestrator sẽ kích hoạt cờ (trigger) để Bot tự động đóng gói bảng số (đã format đẹp) và bắn lệnh **Broadcast** vào Group Telegram VIP cho khách hàng.

---

## ⚠️ Lịch Trình Code (Execution Plan)

Xin vui lòng xác nhận Bản Quy hoạch 4 Module này. Nếu bạn chốt (Approve), tôi sẽ đi theo trình tự:
1. **Module 3:** Viết API Settings + Gắn UI Frontend.
2. **Module 1:** Fix lỗi thiếu M8/M4.
3. **Module 2:** Viết mới trái tim "Warm Start Top K".
4. **Module 4:** Hoàn thiện luồng bắn Message lên Telegram và DB cho Frontend.
