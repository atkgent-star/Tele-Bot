# Epic Hierarchy: Reusable Telegram Bot Module

## Priority Matrix

| Epic ID | Epic Name | Priority | Story Count | Est. Effort |
|---------|-----------|----------|-------------|-------------|
| E-001   | Core Architecture & Routing | P0 | 4 | M (3 days) |
| E-002   | Identity & Monetization | P0 | 4 | L (5 days) |
| E-003   | High-Performance Communication | P0 | 3 | L (5 days) |
| E-004   | Advanced Data & Event Handling | P1 | 3 | M (3 days) |

## Epic Details

### E-001: Core Architecture & Routing
**Goal**: Xây dựng móng vững chắc với FastAPI Webhook, bóc tách DTO và Command Router để dự án chủ cắm logic vào dễ dàng.

**User Stories**:
- US-001: Khởi tạo FastAPI Router và cấu hình Webhook.
- US-002: Xây dựng Command Router (Đăng ký lệnh).
- US-003: Chuyển đổi Telegram Update thành Unified Pydantic DTO.
- US-004: Tự động đồng bộ Menu Commands lên UI của Telegram.

**Dependencies**: None.

---

### E-002: Identity & Monetization
**Goal**: Xử lý việc liên kết tài khoản Web, trừ tiền an toàn và chống Spam.

**User Stories**:
- US-005: Xây dựng cơ chế Deep Linking `/start UUID`.
- US-006: Phát triển RateLimitMiddleware (Chống Spam).
- US-007: Phát triển Idempotency Middleware (Chống Double-Spend cho Inline Keyboard).
- US-008: Cung cấp API nội bộ cho Host App cập nhật số dư Cache trên Redis của Bot.

**Dependencies**: E-001.

---

### E-003: High-Performance Communication
**Goal**: Cải thiện UX qua Streaming text mượt mà và quản lý bối cảnh cuộc trò chuyện (Context Threading).

**User Stories**:
- US-009: Triển khai Async Streaming Buffer (Cập nhật tin nhắn mỗi 1.5s).
- US-010: Xây dựng Thread Routing (Hash Redis) dựa vào `reply_to_message_id`.
- US-011: Tạo Background Task "Typing..." giữ chân User khi AI xử lý lâu.

**Dependencies**: E-001, E-002.

---

### E-004: Advanced Data & Event Handling
**Goal**: Phát sóng tin nhắn diện rộng an toàn, xử lý file media và cầu dao an toàn.

**User Stories**:
- US-012: Xây dựng Broadcast Queue (Giới hạn tốc độ < 30 tin/s).
- US-013: Phát triển File Downloader (Tải ảnh/âm thanh vào RAM chuyển cho Host App).
- US-014: Global Exception Handler & Circuit Breaker (Graceful Degradation).

**Dependencies**: E-001.
