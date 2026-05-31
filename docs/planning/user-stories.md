# User Stories: Reusable Telegram Bot Module

## Epic: E-001 - Core Architecture & Routing

### US-001: Khởi tạo FastAPI Router và Webhook
**Story**: Là Developer, tôi muốn mount Module Bot dưới dạng APIRouter vào dự án FastAPI của tôi, để Bot chạy chung port với hệ thống chủ.
**Acceptance Criteria**:
- [ ] AC-1: Hàm `get_telegram_router()` trả về `fastapi.APIRouter`.
- [ ] AC-2: Webhook endpoint luôn trả về HTTP 200 ngay lập tức, đẩy logic xử lý vào BackgroundTasks.
**Estimation**: S (1 day)

### US-002: Xây dựng Command Router (Dependency Injection)
**Story**: Là Developer, tôi muốn dùng cú pháp `bot.register_command('/report', my_func)` để đăng ký xử lý logic.
**Acceptance Criteria**:
- [ ] AC-1: Module nhận callback function.
- [ ] AC-2: Khi user gọi `/report`, hàm `my_func` được kích hoạt với tham số DTO chuẩn hóa.
**Estimation**: S (1 day)

---

## Epic: E-002 - Identity & Monetization

### US-005: Cơ chế Deep Linking /start UUID
**Story**: Là User, tôi click link từ Web để kết nối Telegram nhanh chóng.
**Acceptance Criteria**:
- [ ] AC-1: Bắt được payload `UUID` phía sau lệnh `/start`.
- [ ] AC-2: Gọi hàm callback `on_account_link(telegram_id, UUID)` của Host App.
**Estimation**: S (1 day)

### US-007: Chống Double-Spend cho Inline Keyboard (Idempotency)
**Story**: Là User, nếu tôi bấm đúp liên tục vào nút "Thanh toán", tôi chỉ bị trừ tiền 1 lần.
**Acceptance Criteria**:
- [ ] AC-1: Mọi nút bấm do Bot sinh ra đều gắn UUID callback.
- [ ] AC-2: Khi nhận callback, Bot set UUID vào Redis với TTL 10s.
- [ ] AC-3: Nếu Redis báo Key đã tồn tại, lập tức bỏ qua và hiển thị `bot.answerCallbackQuery(text="Thao tác đang xử lý")`.
**Estimation**: M (2 days)

---

## Epic: E-003 - High-Performance Communication

### US-009: Triển khai Async Streaming Buffer
**Story**: Là User, tôi muốn thấy chữ nhảy ra dần dần như ChatGPT để không phải chờ lâu.
**Acceptance Criteria**:
- [ ] AC-1: Hàm `stream_reply(chat_id, async_gen)` nhận vào một AsyncGenerator.
- [ ] AC-2: Cứ sau mỗi 1.5s (Time Buffer), Bot gọi `editMessageText` gộp số token lại.
- [ ] AC-3: Bắt được lỗi `MessageNotModified` của Telegram nếu text không đổi.
**Estimation**: M (2 days)

### US-010: Xây dựng Thread Routing (Ngữ cảnh cuộc trò chuyện)
**Story**: Là User, tôi có thể Reply tin nhắn cũ để Bot nhớ lại tôi đang nói về mã chứng khoán nào.
**Acceptance Criteria**:
- [ ] AC-1: Nếu tin nhắn có `reply_to_message_id`, trích xuất được `Thread_ID`.
- [ ] AC-2: Load context tương ứng từ Redis dựa trên `Thread_ID`.
**Estimation**: M (2 days)

---

## Epic: E-004 - Advanced Data & Event Handling

### US-012: Hàng đợi Broadcast Queue
**Story**: Là Host App, tôi muốn đẩy 10,000 cảnh báo Thiên Nga Đen qua Bot mà không làm sập Bot.
**Acceptance Criteria**:
- [ ] AC-1: Hàng đợi lưu trong Redis.
- [ ] AC-2: Worker chạy ngầm bốc tin nhắn ra gửi với tốc độ max = 25 req/s.
- [ ] AC-3: Nếu gặp lỗi `Forbidden: bot was blocked by the user`, tự động log và bỏ qua user đó.
**Estimation**: M (2 days)
