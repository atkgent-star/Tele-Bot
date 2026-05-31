# Reusable Telegram Bot Module

Module Telegram Bot Đa Nhiệm (Plug & Play) với kiến trúc độc lập, giúp dễ dàng nhúng vào bất kỳ dự án Host App (FastAPI) nào.

## Tính Năng Chính
- **Command Router**: Đăng ký lệnh linh hoạt.
- **Rate Limit Middleware & Idempotency Key**: Ngăn chặn spam và lỗi race condition khi thanh toán/trừ Credit.
- **Streaming Buffer**: Hỗ trợ streaming text realtime cho AI.
- **Broadcast Queue**: Hàng đợi gửi thông báo số lượng lớn an toàn, không bị Rate Limit bởi Telegram.

## Cấu Trúc Thư Mục
- `docs/`: Chứa các tài liệu phân tích, PRD, QA, và system design.
- `src/`: Mã nguồn chính của module bot.
- `tests/`: Các kịch bản kiểm thử (unit, integration).
- `.brain`: Bộ nhớ context của dự án dành cho AI Agent.
