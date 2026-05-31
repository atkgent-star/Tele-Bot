# Kế Hoạch Kiểm Thử (Test Plan): Reusable Telegram Bot Module

## 1. Phạm Vi Kiểm Thử (Scope)
Kiểm thử toàn diện Module Telegram Bot tích hợp đa Bot, hỗ trợ streaming, xử lý hàng đợi broadcast và các cơ chế bảo mật (Rate Limit, Idempotency, Sanitizer, Encryption).

- **Unit Tests**: Kiểm tra các logic độc lập của schemas, cache, registry, middleware độc lập, services.
- **Integration Tests**: Kiểm tra sự phối hợp giữa Router (FastAPI) và Dispatcher (Aiogram), bao gồm webhook update và broadcast API.
- **Security Gates**: Kiểm tra hiệu quả chống spam, chống double click, chống prompt injection/XSS và mã hóa.

## 2. Các Lớp Quality Gate (5-Layer Quality Gate)
- **Layer 1: Environment Check**
  - Đảm bảo các thư viện thiết yếu (`aiogram >= 3.x`, `fastapi`, `pydantic >= 2.x`, `cryptography`) đều đúng version và không bị xung đột.
- **Layer 2: Security Scanner**
  - Quét mã độc tĩnh, kiểm tra rò rỉ token qua file `.env`.
  - Kiểm tra khả năng chặn đứng chuỗi HTML/Script độc hại trước khi chuyển sang Host App.
- **Layer 3: Validation**
  - Xác thực cấu trúc dữ liệu đầu vào thông qua Pydantic DTOs (`UnifiedDTO`, `BroadcastPayload`, `LinkResult`).
- **Layer 4: Test Execution**
  - Thực thi toàn bộ test suite. Mục tiêu tối thiểu 14 test suite đạt trạng thái **PASS**.
- **Layer 5: Quality Metrics**
  - Coverage đạt trên 85% cho các file core.
  - Tuân thủ chuẩn coding standards (PEP8, đặt tên biến rõ ràng, xử lý exception chu đáo).

## 3. Danh Sách Test Cases Chi Tiết
| ID | Nhóm | Mô tả Test Case | Kết quả kỳ vọng |
|---|---|---|---|
| TC-001 | Core | Schema UnifiedDTO validate dữ liệu | Pass khi đủ trường, Fail khi thiếu token hoặc tin nhắn rỗng |
| TC-002 | Registry | Khởi tạo đa bot, tránh trùng lặp bot trùng token | Đăng ký thành công, lấy bot chính xác |
| TC-003 | Cache | InMemoryCache lưu trữ, dọn dẹp bằng TTL | Lưu trữ đúng, xóa tự động sau khi hết hạn |
| TC-004 | Middleware | Rate Limit chặn spam tin nhắn quá nhanh | Chặn tin nhắn thứ 2 nếu cách tin 1 < 2 giây |
| TC-005 | Streaming | StreamingBuffer gom cụm text, trì hoãn debounce | Giảm số lần gọi edit_message_text, chịu lỗi message not modified |
| TC-006 | Deep Link | Bắt lệnh /start UUID | Báo liên kết thành công, ghi nhận session cache |
| TC-007 | Context | Tự động lôi chat history khi reply | Data DTO nhận được thread_context của chat cũ |
| TC-008 | Broadcast | Queue xử lý và gửi tin, tự động backoff khi gặp 429 | Không rớt tin, tự động sleep đúng số giây yêu cầu khi gặp 429 |
| TC-009 | Security | Idempotency chặn click button nhiều lần | Chỉ gọi handler 1 lần trong 3s, gửi answer thông báo |
| TC-010 | Security | Sanitizer dọn dẹp thẻ HTML nguy hại, chống XSS/Injection | Chuỗi "<script>" bị lột hoàn toàn, khống chế độ dài tin |
| TC-011 | Security | Encryption mã hóa/giải mã AES | Chuỗi lưu cache mã hóa hoàn toàn, tự động bypass khi tắt |
