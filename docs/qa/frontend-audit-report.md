# Full-Stack Control Center - Comprehensive Gap Audit Report

## 1. Tổng Quan Giai Đoạn (Overview)
- **Dự án**: Dinh So (DestinyQuant)
- **Giai đoạn**: Sprint 14 Phase E (Frontend Control Center)
- **Trạng thái**: Giao diện React/Vite đã hoàn thành khung cấu trúc (skeleton) với đầy đủ các ô nhập liệu nghiệp vụ (Chat IDs list, Setup giờ, Payout parameters, Scrape/ML/Inference runner). Dev server chạy ở port `5174`.

---

## 2. Phân Tích Khoảng Trống Nghiệp Vụ & Logic (Gap Analysis)

Sau khi rà soát chéo giữa giao diện React vừa dựng và lõi Backend FastAPI (`src/dinhso_engine.py`), chúng tôi phát hiện ra **6 Khoảng trống Kỹ thuật (Gap) Cực kỳ Nghiêm trọng** ở phía Backend. Nếu không xử lý, giao diện sẽ hoàn toàn bị cô lập và không thể hoạt động.

| Hạng Mục | Mô Tả Gap tại Backend | Ảnh Hưởng Vận Hành | Hướng Khắc Phục (Backend Action) |
|----------|----------------------|--------------------|----------------------------------|
| **1. Quản lý Đa Chat IDs** | Endpoint `/api/bot/config` hiện chỉ nhận duy nhất một chuỗi `chat_id` dạng Single string. Không có khả năng lưu trữ, phân tách mảng chat IDs để gửi tin nhắn đa kênh. | **Nghiêm trọng**. Không thể gửi số dự đoán sang nhiều group/kênh khác nhau. | Cập nhật Model Pydantic `BotConfigRequest` để nhận `chat_ids: List[str]`, lưu dạng JSON array trong `bot_config.json`. |
| **2. WebSocket Live Logs** | Backend hoàn toàn **CHƯA CÓ** tuyến dẫn `/ws/logs` WebSocket. Logs hiện tại chỉ ghi ra file tĩnh `dinhso_engine.log` mà không stream động. | **Nghiêm trọng**. Giao diện Virtual Terminal trên Web sẽ bị trống trơn. | Tích hợp `fastapi.WebSocket` vào `dinhso_engine.py`. Viết một Log queue listener để stream các dòng log trực tiếp từ file/hệ thống qua WebSocket. |
| **3. Setup Giờ Chạy Scraper (Cron)** | Lịch trình `daily_ingestion_and_inference` hiện tại bị **hard-code cứng** tại `CronTrigger(hour=19, minute=0)`. Chưa có API để thay đổi giờ tự động. | **Trung bình**. User không thể sửa giờ cào số và dự báo qua web. | Viết API `POST /api/settings/cron` nhận time string (HH:MM), gọi `scheduler.reschedule_job()` để cập nhật lịch trình động. |
| **4. Thay Đổi Tham Số Payout** | `PAYOUT_CONFIG` (giá mua, tỷ lệ thắng đài) hiện tại đang bị hard-code tĩnh trong core Python. Chưa có API để đọc và ghi đè tham số này. | **Cao**. Không thể tối ưu hóa tính toán PnL khi đài thay đổi cơ cấu thưởng hoặc giá vé. | Lưu `payout_config.json` và tạo API `GET/POST /api/settings/payout` để đọc/ghi đè các tham số động cho MB, MT, MN. |
| **5. Trigger Cào Số Độc Lập** | Chưa có API endpoint để kích hoạt tác vụ cào số `bulk_scrape.py` thủ công theo tham số Days và Region tự chọn từ UI. | **Nghiêm trọng**. Nút bấm "Bulk Scrape" trên web không hoạt động. | Viết API `POST /api/pipeline/scrape` nhận `days` và `region`, kích hoạt tiến trình cào số thông qua `BackgroundTasks` hoặc subprocess. |
| **6. Trigger ML & Training Linh Hoạt** | Endpoint `/api/pipeline/trigger` hiện chỉ nhận `mode` (daily/weekly). Không cho phép lựa chọn huấn luyện riêng biệt từng Stream, cấu hình số vòng Optuna và tỉ lệ Holdout từ Web UI. | **Cao**. Không thể tinh chỉnh vòng đời tiến hóa của AI trực tiếp từ giao diện. | Cải tiến endpoint hoặc tạo mới `POST /api/pipeline/train` nhận `stream_id`, `trials_count`, `holdout_ratio` để đẩy tiến trình train chuyên biệt vào background. |

---

## 3. Khả Năng Vận Hành Hệ Thống (Operational Readiness)
Hệ thống hiện tại **ĐÃ SẴN SÀNG 50%** (Phần vỏ UI đã chuẩn bị xong tất cả các trường dữ liệu và nút bấm tương ứng). 
Để đạt mức **100% Ready**, chúng ta cần tập trung toàn lực viết bổ sung **6 API/WebSocket** ở phía Backend FastAPI để khớp nối dữ liệu.

---

## 4. Kế Hoạch Tích Hợp (Integration Plan)

1. **Sprint 14 Phase E.1 (Backend Updates)**: Sửa đổi `src/dinhso_engine.py` để bổ sung:
   - WebSocket handler cho Live Logs.
   - Thao tác CRUD cho `bot_config.json` (hỗ trợ `chat_ids` mảng) và `payout_config.json`.
   - Dynamic rescheduling cho Cron Job.
   - Phân luồng background task cho Custom Scraper & ML Retraining.
2. **Sprint 14 Phase E.2 (Frontend API Binding)**: Viết service layer (Axios) ở React ứng với các endpoint trên.

---

## 5. Top Xuất Kiến Trúc & Tính Năng Nâng Cao (Advanced Recommendations)

Ngoài 6 Gap cấp bách cần giải quyết, để hệ thống DestinyQuant đạt tiêu chuẩn **Enterprise Trading/Quant Control Center**, chúng tôi Top xuất bổ sung 3 điểm tối ưu hóa sau:

### Top xuất 1: Cấu hình Reverse Proxy trên Vite (Đã thực hiện)
- **Vấn Top**: Việc gọi trực tiếp `http://localhost:8888` từ browser chạy cổng `5174` sẽ gây ra lỗi CORS. Khi deploy thật, cấu hình cũng sẽ bị phân mảnh.
- **Giải pháp**: Đã cấu hình bộ **Reverse Proxy** động trong `vite.config.js`. Khi gọi `/api/...` hoặc `/ws/...` ở frontend, Vite sẽ tự động định tuyến ngầm tới FastAPI `8888`. Điều này triệt tiêu hoàn toàn lỗi CORS và đồng nhất đường dẫn API.

### Top xuất 2: Nâng cấp Model Management (Leaderboard Actions)
- **Vấn Top**: Leaderboard hiện tại mới dừng ở mức "Xem". Nếu phát hiện một Model Champion có dấu hiệu drawdown hoặc suy giảm hiệu suất đột ngột, Admin không thể can thiệp.
- **Giải pháp**: Thêm nút **"Deploy to Production"** hoặc **"Archive Model (Đóng băng)"** ngay bên cạnh mỗi Model ID trên bảng xếp hạng. Nút này sẽ tương tác với một API backend để đổi trạng thái kích hoạt của file `.pkl` model trong thư mục `models_champion/`.

### Top xuất 3: Cơ chế Chống Nghẽn UI Khi Logs Dồn Dập (WebSocket Buffering)
- **Vấn Top**: Khi AI chạy training hoặc cào số 10 năm (`days=3650`), hệ thống bắn ra hàng ngàn dòng log/giây. Nếu React re-render liên tục cho mỗi dòng log mới, trình duyệt sẽ bị **treo (freeze UI)**.
- **Giải pháp**: Thiết lập một cơ chế **Log Buffer** ở React. Gom các dòng log vào một hàng đợi tạm thời và chỉ re-render cập nhật màn hình Terminal ảo sau mỗi `300ms`, đồng thời giới hạn hiển thị tối đa `500 dòng` log gần nhất để bảo vệ RAM.

---
*Bản báo cáo đánh giá được thực hiện tự động bởi ABI Framework v2.1.0.*
