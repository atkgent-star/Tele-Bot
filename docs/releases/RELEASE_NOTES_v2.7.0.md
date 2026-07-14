# Release Notes - v2.7.0 (Cloud AutoTrain Manager Integration)

## 🚀 Tính năng mới (New Features)
- **Cloud AutoTrain Widget**: Tích hợp giao diện điều khiển cấu hình trực tiếp sang Cloud GPU Hub từ Frontend. Hỗ trợ thiết lập số vòng (n_trials) và giới hạn giờ (hours).
- **Polling & Giám sát trạng thái**: Tự động lấy trạng thái công việc (PENDING, RUNNING, COMPLETED, FAILED) mỗi 10 giây.
- **Auto-Guard Filter**: Tự động lọc các mô hình Legacy (Tier 3) không tương thích khi gửi lên Cloud, gắn nhãn (No Cloud).

## 🛡️ Nâng cấp & Bảo mật (Enhancements & Security)
- **State Persistence (G45)**: Đồng bộ state `cloud_job_state.json` để giữ kết nối với Cloud GPU Hub ngay cả khi Dinh So restart.
- **Anti-Spam Cache (NFR-P02)**: Thêm layer đệm (cache 5 giây) chống ngập lụt API sang Hub khi mở nhiều tab theo dõi.
- **Webhook HMAC-SHA256**: Xác thực chữ ký payload gửi về từ Hub, loại bỏ hoàn toàn nguy cơ giả mạo API.

## 🐛 Sửa lỗi (Bug Fixes)
- Khắc phục lỗi Crash do Cloud Hub thay đổi schema (G43-G50).
- Chặn hành vi submit liên tục lệnh training mới khi lệnh cũ chưa vào Terminal State.

---
*Release Date: 2026-07-14*
