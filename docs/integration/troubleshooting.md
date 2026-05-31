# Cẩm Nang Gỡ Lỗi (Troubleshooting Guide)

Tài liệu này tổng hợp các lỗi thường gặp khi nhúng và chạy Telegram Bot Module, cùng với nguyên nhân và giải pháp khắc phục.

---

## 1. Lỗi Khởi Động (Startup Errors)

### 🔴 Lỗi: `MissingConfigurationError: TELEGRAM_BOT_TOKENS is required`
- **Nguyên nhân**: Bạn chưa khai báo biến môi trường chứa Token của Bot trong file `.env`.
- **Giải pháp**: Kiểm tra lại file `.env`. Đảm bảo có dòng: `TELEGRAM_BOT_TOKENS="1234:ABCD..."`. Nếu dùng nhiều bot thì cách nhau bằng dấu phẩy.

### 🔴 Lỗi: `Conflict: terminated by other getUpdates request`
- **Nguyên nhân**: Bot đang chạy ở **hai nơi khác nhau** dưới dạng Polling. (Ví dụ: Bạn đang chạy dưới local máy tính, và một đồng nghiệp cũng đang chạy, hoặc trên server đang chạy).
- **Giải pháp**: Tắt một bên. Mỗi Token chỉ được phép có duy nhất một kết nối Polling ở một thời điểm.

---

## 2. Lỗi Vận Hành (Runtime Errors)

### 🟡 Lỗi: `TelegramRetryAfter: Flood control exceeded. Retry in X seconds`
- **Nguyên nhân**: Mã lỗi 429 Too Many Requests. Do Host App gửi quá nhiều tin nhắn Broadcast hoặc stream text bằng `MessageNotModified` (sửa tin nhắn liên tục). Giới hạn của Telegram thường là 30 tin/giây/bot, hoặc 20 tin/phút/cùng 1 nhóm chat.
- **Giải pháp**: 
  1. Hạn chế sử dụng vòng lặp `while` để bắn Broadcast tự do. BẮT BUỘC phải đưa tin vào hàng đợi thông qua Endpoint `POST /api/v1/telegram/broadcast`.
  2. Background Worker của module (Broadcast Worker) đã có sẵn thuật toán *Exponential Backoff*. Nếu thấy lỗi này trong log, cứ để worker tự động sleep và retry, tin nhắn sẽ không bị mất.

### 🟡 Lỗi: `Message is not modified: specified new message content and reply markup are exactly the same`
- **Nguyên nhân**: Khi thực hiện hiệu ứng Stream gõ chữ, Host App gửi lại một đoạn text y hệt đoạn text hiện tại trên Telegram (thường xảy ra khi AI sinh ra ký tự rỗng hoặc token trùng lặp liên tiếp).
- **Giải pháp**: `StreamingBuffer` của Module đã bắt exception này và tự động bỏ qua (Ignore). Bạn sẽ thấy cảnh báo trong log nhưng app sẽ không crash.

---

## 3. Lỗi Bảo Mật / Giao Tiếp (Security & Comm Errors)

### 🔴 Lỗi: User bấm vào nút Inline Keyboard không có phản hồi
- **Nguyên nhân**: 
  1. Thiếu `callback_query_handler`.
  2. Bị chặn bởi `IdempotencyMiddleware` (User bấm đúp quá nhanh).
- **Giải pháp**: Nếu là bấm đúp, Middleware đã drop request thứ 2 để chống Race Condition. Nếu là bấm lần đầu mà không có phản hồi, hãy kiểm tra hàm `on_message` của `HostAppLogic`, đảm bảo bạn đang trả về dữ liệu đúng chuẩn `UnifiedDTO`.

### 🔴 Lỗi: `InvalidToken / Fernet.InvalidToken` (Khi giải mã Context)
- **Nguyên nhân**: `TELEGRAM_SECRET_KEY` trong `.env` bị sai, hoặc bạn đổi key mới trong khi dữ liệu cũ trong Cache (Redis) vẫn mã hóa bằng key cũ.
- **Giải pháp**: Flush (xóa) toàn bộ Redis Cache liên quan đến Session.

---

## 4. Các Vấn Đề Về Webhook

### 🟡 Webhook không nhận được tin nhắn
- **Kiểm tra 1**: Đảm bảo URL Webhook là HTTPS và có chứng chỉ SSL/TLS hợp lệ (Telegram từ chối HTTP thường).
- **Kiểm tra 2**: Kiểm tra trạng thái Webhook bằng API: `https://api.telegram.org/bot<TOKEN>/getWebhookInfo`. Nếu `last_error_message` báo lỗi SSL, hãy dùng Nginx Reverse Proxy hoặc Cloudflare để bọc SSL.
- **Kiểm tra 3**: Nếu dev ở Localhost, hãy sử dụng `ngrok` hoặc `localtunnel` và dùng URL ngrok để đăng ký Webhook. Hoặc chuyển sang chế độ Polling trong lúc dev.
