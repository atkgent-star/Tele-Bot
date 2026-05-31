# Master Design System

## 1. Design Philosophy
- **Plug & Play**: Dễ dàng tích hợp vào bất kỳ Host App nào mà không ảnh hưởng tới core.
- **Resilient**: Ngăn chặn race condition, rate limit, và graceful error handling.

## 2. Components
- **Command Router**: Module định tuyến tin nhắn.
- **Rate Limit Middleware**: Middleware giới hạn tin nhắn.
- **Idempotency Key**: Cơ chế chặn thao tác trùng lặp.
- **Streaming Buffer**: Bộ đệm gõ chữ realtime.
- **Broadcast Queue**: Hàng đợi gửi thông báo số lượng lớn.
