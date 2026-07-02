# Product Requirements Document: Reusable Telegram Bot Module

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: Reusable Telegram Bot Module (Plug & Play)
**Goal**: Build a highly decoupled, scalable, and secure Telegram bot module that acts as an interface between users and any Host App (AI Trading, VanLy, etc.), featuring robust session tracking, account linking, streaming support, and broadcast capabilities.
**Target Users**: 
- End Users (Retail Traders, VanLy App Users) interacting with AI through Telegram.
- Host App Developers (integrating the bot without touching bot internals).

### User Stories (English)
- As a Developer, I want to inject my custom AI logic into the bot via an interface, so that I don't have to alter the bot's core code.
- As a User, I want to securely link my Web App account to Telegram, so that my credits and subscriptions are synced.
- As a User, I want to see real-time streaming text (typing effect), so that I know the AI is actively processing my request.
- As a Host App, I want to broadcast critical alerts to 1000+ users securely, so that I don't trigger Telegram's rate limits.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Module Telegram Bot Đa Nhiệm (Plug & Play)
**Mục tiêu**: Xây dựng một module Telegram Bot độc lập, có thể dễ dàng nhúng (copy-paste) vào bất kỳ dự án nào. Tích hợp sẵn kiến trúc Middleware, Bộ nhớ Redis, Streaming Buffer, và Hàng đợi Phát sóng (Broadcast Queue).
**Đối tượng sử dụng**:
- Người dùng cuối (Người chơi chứng khoán, người xem tử vi) tương tác qua Telegram.
- Lập trình viên hệ thống chủ (Nhúng Bot mà không cần viết lại logic Telegram).

### User Stories (Vietnamese)
- Là lập trình viên, tôi muốn đăng ký các lệnh (commands) và hàm xử lý (handlers) thông qua một Command Router độc lập, để code dự án của tôi không bị trói buộc với thư viện Telegram gốc.
- Là người dùng, tôi muốn liên kết tài khoản Web của tôi với Telegram thông qua Deep Link, để dùng chung một ví tiền (Credit).
- Là người dùng, tôi không muốn bị trừ tiền 2 lần nếu lỡ tay bấm đúp nút thanh toán.
- Là hệ thống, tôi muốn tự động tải các file ảnh/âm thanh người dùng gửi xuống RAM và đẩy qua hệ thống chủ, để hệ thống chủ phân tích mà không cần gọi lại Telegram API.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL expose a Command Router interface allowing Host App to register commands (e.g., `/start`, `/report`).
**REQ-F-002**: System SHALL implement a `RateLimitMiddleware` and `IdempotencyKey` cache to prevent race conditions during credit deduction.
**REQ-F-003**: System SHALL support Account Linking via `/start {uuid}` and pass the UUID to the Host App.
**REQ-F-004**: System SHALL implement a Text Streaming Buffer that updates Telegram messages no faster than once per 1.5 seconds to prevent `429 Too Many Requests`.
**REQ-F-005**: System SHALL implement a Broadcast Queue capable of pacing outbound messages to strictly < 30 msgs/second.

### Data Validation Rules
- **Idempotency Key**: UUIDv4 attached to all InlineKeyboard button callbacks.
- **Sanitizer**: Input text SHALL be stripped of standard execution escape characters before passing to Host App.

### API Endpoints
**POST /api/v1/telegram/webhook**
- Purpose: Primary ingest for Telegram Updates.
**POST /api/v1/telegram/broadcast**
- Purpose: Internal endpoint for Host App to trigger mass notifications.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Quy Tắc Validate
- **Tránh trùng lặp (Idempotency)**: Bất kỳ nút bấm (Inline Callback) nào cũng phải mang một UUID. UUID này được lưu vào Redis (TTL 10s) ngay khi bấm lần 1. Nếu hệ thống nhận được request bấm lần 2, chặn ngay lập tức.
- **Giới hạn tốc độ (Rate Limit)**: User chỉ được phép gửi tối đa 1 tin nhắn mỗi 2 giây. Vượt quá sẽ bị chặn bởi Middleware.

### Luồng Nghiệp Vụ
1. **Khởi tạo (Startup)**: Host App đăng ký các Commands. Bot gọi API Telegram `setMyCommands` để cập nhật Menu UI.
2. **Nhận tin nhắn (Inbound)**: Webhook nhận `Update` -> Chạy qua Middleware (Auth/Credit) -> Gọi hàm xử lý của Host App.
3. **Phản hồi (Outbound - Streaming)**: Host App trả về AsyncGenerator. Bot gom các token từ generator vào bộ đệm (Buffer), cứ 1.5s đẩy API `editMessageText` lên Telegram 1 lần cho đến khi kết thúc.

### Lưu Ý Đặc Biệt
- **Trường hợp Telegram sập hoặc Timeout**: Hệ thống phải dùng Circuit Breaker (Cầu dao). Trả về tin nhắn lỗi Graceful: "Hệ thống AI đang quá tải, vui lòng thử lại sau".

---

## 5. Goals & Success Metrics
- **Khả năng nhúng (Plug & Play)**: Hoàn thành setup vào một dự án mới dưới 10 phút.
- **Hiệu năng**: Không bị Telegram block IP khi Host App bắn tín hiệu Thiên Nga Đen cho 10,000 user.
- **Độ ổn định**: Không có tình trạng trừ tiền sai lệch do Race Conditions.

## 6. User Personas
- **Developer Hệ thống chủ (Host Dev)**: Muốn gọi `bot.send_message()` mà không quan tâm Bot dùng thư viện `aiogram` hay `python-telegram-bot`.
- **Người dùng VIP**: Muốn chat đa luồng (Multi-threading) bằng cách Reply tin nhắn cũ để tiếp tục mạch truyện.

## 7. Feature Breakdown

### 7.1 Epic: E-001 - Core Architecture & Routing
**Priority**: P0 (Must-Have)
**Goal**: Thiết lập khung Webhook, Command Router và cơ chế bóc tách DTO (Data Transfer Object).

### 7.2 Epic: E-002 - Identity & Monetization
**Priority**: P0 (Must-Have)
**Goal**: Xử lý Deep Linking, Rate Limit Middleware và cơ chế trừ Credit Idempotency.

### 7.3 Epic: E-003 - High-Performance Communication
**Priority**: P0 (Must-Have)
**Goal**: Quản lý Streaming Buffer và Threading Context (trí nhớ ngắn hạn trên Redis).

### 7.4 Epic: E-004 - Advanced Data & Event Handling
**Priority**: P1 (Should-Have)
**Goal**: Hàng đợi Broadcast Queue, Quản lý vòng đời File (Hình ảnh/Âm thanh) và Circuit Breaker.

## 8. Use Cases

### Use Case: UC-001 - Account Deep Linking
**Main Flow**:
1. User click "Kết nối Telegram" trên Web.
2. Web sinh `UUID`, redirect user tới `t.me/Bot?start=UUID`.
3. User ấn Start trên Telegram.
4. Bot nhận lệnh `/start UUID`.
5. Bot trích xuất `UUID` và `telegram_id`.
6. Bot gọi hàm `HostApp.link_account(UUID, telegram_id)`.
7. Host App trả kết quả Thành công.
8. Bot thông báo cho User: "Kết nối tài khoản thành công! Số dư: 50,000đ".

## 9. Non-Functional Requirements

### 9.1 Performance (English - For AI)
- **NFR-P01**: Webhook response time SHALL be < 200ms (Must delegate heavy tasks to background workers).
- **NFR-P02**: Broadcast queue SHALL strictly enforce maximum 25 msgs/second outbound.

### 9.2 Performance (Vietnamese - For Developers)
- **NFR-P01**: API Webhook không được chạy logic nặng, phải nhả response 200 OK ngay lập tức, chuyển việc xử lý AI sang Background Task.

### 9.3 Network & Infrastructure (Vietnamese - For Developers)
- **NFR-N01 (Network Bypass)**: Bot MUST hỗ trợ kết nối qua HTTP/SOCKS5 Proxy thông qua biến môi trường để vượt tường lửa nội bộ khi Host App được triển khai ở môi trường corporate (block kết nối trực tiếp đến api.telegram.org).

### 9.3 Security
- **NFR-S01**: Bot MUST sanitize inputs to prevent LLM prompt injection.
- **NFR-S02**: API Keys for Telegram MUST be injected via Environment Variables securely.
- **NFR-S03 (Zero-Trust Vault)**: Secret keys MUST NOT be exposed or stored in Frontend plain text. Backend MUST act as the sole vault, providing encryption/decryption for outgoing payloads.
- **NFR-S04 (Config Safety)**: The module MUST perform strict Config Validation at startup and fail-fast if environment variables are missing, instead of failing silently.

## 10. Data Requirements

### 10.1 Data Entities (English - For AI)
**Entity: TgSession (Stored in Redis)**
- Attributes: telegram_id, app_user_id, current_thread_id, balance_cache

**Entity: IdempotencyKey (Stored in Redis)**
- Attributes: key_uuid, action_name, expires_in (10s)

### 10.2 Thực Thể Dữ Liệu (Vietnamese - For Developers)
- Schema database gốc của Bot (Nếu dùng SQLite/Postgres) phải có tiền tố `bot_` (Vd: `bot_users`) để không đụng hàng với Host App.

## 11. Integration Requirements
- **INT-001**: Require `redis-server` for Caching, Rate Limiting and Queues.
- **INT-002**: Require `FastAPI` to mount the bot's `APIRouter`.

## 12. Localization & Internationalization
- Mặc định: Thông báo hệ thống bằng tiếng Việt.
- Dễ dàng thay đổi thông qua file `bot_locales.yaml`.

## 13. Assumptions & Dependencies
- Hệ thống chủ (Host App) là một framework dùng Python `asyncio` (FastAPI).

## 14. Out of Scope (Future Phases)
- Tích hợp trực tiếp Stripe (Telegram Stars sẽ được cân nhắc sau, tạm thời lấy số dư từ Host App).

## 15. Open Questions
- [ ] Host App sẽ sử dụng ORM nào (SQLAlchemy, Tortoise)? -> Module Bot nên tự xài DB thuần túy (SQLite/SQLModel) độc lập hay chỉ cần Redis? (Ưu tiên: Chỉ Redis, DB bền vững do Host App lo).

## 16. Approval Sign-Off
- [x] Product Manager: AI Agent - Date: 2026-05-29
- [ ] Tech Lead: TBD

## 17. Next Steps
- [ ] Run `/architect` to create technical design
