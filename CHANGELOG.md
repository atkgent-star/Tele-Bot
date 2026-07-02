# CHANGELOG

Tất cả các thay đổi lớn đối với dự án này sẽ được ghi nhận trong file này.

Phiên bản tuân thủ chuẩn **Semantic Versioning (SemVer)**.

---

## [1.1.0] - 2026-06-04 (Production Hardening)

### 🚀 Tính Năng Mới (Features)
- **Media Handler**: Hỗ trợ tiếp nhận File Đính kèm (Hình ảnh, Tài liệu, Video) và đẩy về Host App qua hàm `on_media`.
- **Dynamic Command Router**: Tự động bóc tách các lệnh `/command args` và đóng gói vào `UnifiedDTO`.
- **Polling Mode**: Hỗ trợ chế độ chạy nền local không cần ngrok/webhook (`TELEGRAM_MODE=polling`).
- **Health Check**: Endpoint `GET /api/v1/telegram/health` để monitor trạng thái Bot.

### 🛡️ Bảo Mật & Kiến trúc (Security & Architecture)
- **Circuit Breaker**: Cầu dao bảo vệ Bot khỏi hiện tượng sập dây chuyền nếu Host App bị treo hoặc Timeout > 25s.
- **Zero-Trust Guards**: Bổ sung xác thực `X-API-Key` cho API Broadcast và `X-Telegram-Bot-Api-Secret-Token` cho Webhook.
- **Graceful Shutdown**: Drain queue Broadcast an toàn trong 10s khi tắt ứng dụng.
- **Queue Abstraction**: Tái cấu trúc Broadcast Worker, đẩy logic Queue vào `CacheBackend`, dọn đường chuyển đổi mượt mà sang Redis Queue.

### 🐛 Sửa Lỗi (Bug Fixes)
- 🔴 Cực kỳ nghiêm trọng (P0): Loại bỏ hàm `eval()` khi giải mã Cache, chặn đứng rủi ro Remote Code Execution (RCE).
- 🔴 Sửa lỗi sập Broadcast Worker do schema `BroadcastPayload` bị mismatch giữa API Router và Worker Loop.
- 🔴 Sửa lỗi Bot không phản hồi nút bấm (Inline Keyboard) bằng việc kích hoạt `general_callback_handler` và định nghĩa `on_callback`.
- Sửa lỗi tiềm ẩn (Middleware Injection Crash) trên Aiogram 3 bằng việc bắt `**kwargs` ở toàn bộ các Handlers.

---

## [1.0.0] - 2026-05-31

### 🚀 Tính Năng Mới (Features)
- **Multi-Bot Registry**: Quản lý nhiều bot Telegram cùng lúc bằng các token riêng biệt.
- **FastAPI Webhook Router**: Hỗ trợ tiếp nhận luồng sự kiện từ Telegram qua Webhook và xử lý ngầm (Background Task).
- **Streaming Buffer**: Hiệu ứng "gõ chữ" mượt mà (Typewriter Effect) giảm tải API cho Telegram.
- **Account Linking via Deep Link**: Bắt lệnh `/start {UUID}` và gọi Host App để đồng bộ session.
- **Thread Context Management**: Lưu trữ và khôi phục lịch sử trò chuyện (Conversation Threads) khi người dùng reply tin nhắn cũ.
- **Broadcast Worker**: Gửi tin nhắn hàng loạt bằng Queue an toàn, giới hạn tốc độ 25 msg/s, tự động phục hồi khi bị rate limit (Error 429).

### 🛡️ Bảo Mật & Ổn Định (Security & Stability)
- **RateLimitMiddleware**: Ngăn chặn spam tin nhắn từ người dùng.
- **IdempotencyMiddleware**: Ngăn chặn tình trạng double click vào các nút bấm inline keyboard.
- **SanitizerMiddleware**: Bộ lọc mã độc, lột thẻ HTML nguy hại, chống Prompt Injection và XSS.
- **Encryption Service**: Sẵn sàng mã hóa AES-128 dữ liệu chat/context nhạy cảm.

### 🧪 Kiểm Thử (Testing)
- Hệ thống Unit & Integration test hoàn chỉnh cho tất cả các Core logic và Middleware.
- Trình tự 5-Layer Quality Gate vượt qua 100% các bài đánh giá bảo mật.
