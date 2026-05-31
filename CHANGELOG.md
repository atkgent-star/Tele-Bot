# CHANGELOG

Tất cả các thay đổi lớn đối với dự án này sẽ được ghi nhận trong file này.

Phiên bản tuân thủ chuẩn **Semantic Versioning (SemVer)**.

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
