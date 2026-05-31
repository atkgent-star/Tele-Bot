# Tiến Độ Dự Án: Reusable Telegram Bot Module

**Thời gian dự kiến**: 2 Tuần (2 Sprints)  
**Trạng thái**: Khởi động 🚀

---

## 🏃 Sprint 1: Core Foundation & Streaming (Tuần 1)
*Mục tiêu: Module có thể cắm vào Host App, chạy được nhiều bot cùng lúc, nhận tin nhắn và trả lời kiểu gõ chữ (Streaming).*

### 1.1 Khởi tạo Project & Base Architecture
- [x] T-101: Thiết lập cấu trúc thư mục `src/telegram_bot/`.
- [x] T-102: Khởi tạo các Pydantic DTO (`UnifiedDTO`, `LinkResult`, `BroadcastPayload`).
- [x] T-103: Định nghĩa `HostAppInterface` (Abstract Base Class).

### 1.2 Multi-Bot Registry & Webhook
- [x] T-104: Xây dựng class `BotRegistry` để quản lý nhiều Token khởi tạo từ Host App.
- [x] T-105: Viết FastAPI `APIRouter` với đường dẫn `/api/v1/telegram/{bot_token}/webhook`.
- [x] T-106: Tích hợp `aiogram` logic để bắt và parse Update từ Telegram thành `UnifiedDTO`.

### 1.3 Cấu Trúc Cache (InMemory)
- [x] T-107: Khởi tạo `CacheBackend` interface.
- [x] T-108: Implement `InMemoryCacheBackend` (Dùng cho Giai đoạn 1 chạy Local).
- [x] T-109: Viết Middleware `RateLimitMiddleware` (Sử dụng InMemory chống spam đơn giản).

### 1.4 Streaming Buffer (Hiệu ứng gõ chữ)
- [x] T-110: Xây dựng class `StreamingBuffer` (Tích lũy chữ, debounce 1.5s gửi Telegram 1 lần).
- [x] T-111: Tích hợp `AsyncGenerator` từ Host App vào `StreamingBuffer`.
- [x] T-112: Xử lý lỗi `MessageNotModified` của Telegram khi edit text quá nhanh.

---

## 🏃 Sprint 2: Deep Linking, Context & Broadcast (Tuần 2)
*Mục tiêu: Đưa tính năng nghiệp vụ (liên kết Web, nhớ luồng chat, gửi tin nhắn hàng loạt) vào module.*

### 2.1 Deep Linking & Session (Liên kết tài khoản Web)
- [x] T-201: Viết `CommandRouter` để bắt lệnh `/start {UUID}`.
- [x] T-202: Kết nối `on_account_link` của Host App để phân tích UUID.
- [x] T-203: Lưu Session (`app_user_id`) vào Cache sau khi liên kết thành công.
- [x] T-204: Viết `AuthMiddleware` để tự động nạp Session vào mọi tin nhắn đến.

### 2.2 Thread Context (Nhớ luồng chat)
- [x] T-205: Trích xuất `reply_to_message_id` từ Update.
- [x] T-206: Viết logic lưu/lấy Context JSON từ Cache dựa theo Message ID.
- [x] T-207: Đóng gói Context truyền vào `UnifiedDTO` gửi cho Host App.

### 2.3 Broadcast Worker (Phát sóng hàng loạt an toàn)
- [x] T-208: Viết API POST `/api/v1/telegram/broadcast` nhận Payload từ Host App.
- [x] T-209: Implement `asyncio.Queue` (cho InMemory) để xếp hàng tin nhắn.
- [x] T-210: Viết Background Worker chạy ngầm, bốc tin từ Queue (Giới hạn 25 msg/s).
- [x] T-211: Xử lý lỗi `TelegramRetryAfter` (429 Too Many Requests) bằng thuật toán backoff.

### 2.4 Bảo mật & Đóng gói (QA & Security)
- [x] T-212: Viết `IdempotencyMiddleware` chống user click 2 lần trên Inline Keyboard.
- [x] T-213: Viết `SanitizerMiddleware` để lọc các ký tự độc hại/Prompt Injection.
- [x] T-214: Tích hợp mã hóa `Fernet` (AES) để mã hóa nội dung tin nhắn và Context trước khi lưu vào Cache/Queue (Bảo vệ dữ liệu tài chính).

### 2.5 Hướng Dẫn Tích Hợp (Integration Docs) 📑
*Phần cực kỳ quan trọng để Coder của AI Trading/VanLy biết cách ráp Module này vào dự án.*
- [x] T-215: Tạo tài liệu `integration-guide.md` hướng dẫn Copy-Paste module vào dự án mới.
- [x] T-216: Cung cấp `example_host_app.py` chứa mã nguồn mẫu implement `HostAppInterface`.
- [x] T-217: Lập danh sách toàn bộ các biến môi trường (Environment Variables) cần cấu hình.

---

## 🔄 Sprint 3: Đóng gói Thương Mại & Zero-Trust Security
*Mục tiêu: Đưa module đạt chuẩn Product-in-a-Box, sẵn sàng cho mọi dự án tích hợp.*
*Chi tiết: [Sprint Plan](../plans/sprint-3-security-packaging.md)*

### 3.1 Phase 1: Docs & Security Architecture (Master File Updates)
- [x] T-301: Cập nhật `prd.md` (Thêm NFR-S03, NFR-S04).
- [x] T-302: Cập nhật `system-design.md` (Thêm ADR-007 Zero-Trust).
- [x] T-303: Cập nhật `technical-risks.md` (Thêm R6 - Missing Config).
- [x] T-304: Viết `customization-guide.md` & `troubleshooting.md`.
- [x] T-305: Nâng cấp `integration-guide.md` v2 (Polling mode, Health Check).

### 3.2 Phase 2: Frontend Security SDK & Settings Template
- [x] T-311: Tạo `security-sdk.js` (3-Layer: UI Masking + Payload Encryption + Secure Storage).
- [x] T-312: Tạo `bot-settings.html` (Giao diện cấu hình & đấu nối Bot mẫu).
- [x] T-313: Viết `frontend-security-guide.md` (Hướng dẫn sử dụng Frontend SDK).

### 3.3 Phase 3: Code Implementation & Đóng gói Foundation
- [x] T-306: Viết Smoke Test Suite cơ bản.
- [x] T-307: Viết `README.md` chuẩn SDK.
- [x] T-308: Thêm Config Validator (`config.py`).
- [x] T-309: Thêm Version Tracking (`__init__.py` & `CHANGELOG.md`).
- [x] T-310: Tạo `.env.example` đầy đủ.
