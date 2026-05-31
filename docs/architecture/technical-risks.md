# Technical Risk Assessment: Reusable Telegram Bot Module

**Date**: 2026-05-31

---

## Risk Matrix Summary

| # | Risk | Impact | Likelihood | Priority |
|---|------|--------|------------|----------|
| R1 | Redis Single Point of Failure | HIGH | MEDIUM | 🔴 Critical |
| R2 | Telegram Rate Limit (429) | HIGH | HIGH | 🔴 Critical |
| R3 | Race Condition trên Credit Deduction | HIGH | MEDIUM | 🔴 Critical |
| R4 | Host App callback timeout/crash | MEDIUM | MEDIUM | 🟡 High |
| R5 | Webhook replay attack | MEDIUM | LOW | 🟡 High |

---

## Chi Tiết Từng Rủi Ro

### 🔴 R1: Redis Single Point of Failure

**Scenario**: Redis server bị crash hoặc mất kết nối. Tất cả session, rate limit, idempotency, broadcast queue đều mất.

**Impact**: HIGH — Bot ngừng hoạt động hoàn toàn.

**Likelihood**: MEDIUM — Redis ổn định nhưng không miễn nhiễm với network issues.

**Mitigation**:
1. Implement `CacheBackend` abstraction với 2 backend:
   - `RedisCacheBackend` (production)
   - `InMemoryCacheBackend` (dev/fallback)
2. Khi Redis disconnect, tự động fallback sang InMemory cho rate limit và idempotency.
3. Broadcast Queue: nếu Redis unavailable → reject broadcast request với HTTP 503.
4. Health check endpoint report Redis status.

**Contingency Plan**:
- Restart Redis container (nếu Docker).
- Bot tiếp tục chạy ở chế độ degraded (mất thread context, mất broadcast queue).

---

### 🔴 R2: Telegram Rate Limit (429 Too Many Requests)

**Scenario**: Bot gửi quá nhiều tin nhắn trong thời gian ngắn → Telegram block tạm thời (vài giây đến vài phút).

**Impact**: HIGH — Tin nhắn không gửi được, user không nhận response.

**Likelihood**: HIGH — Đặc biệt trong Broadcast và Streaming.

**Mitigation**:
1. **Streaming Buffer**: Debounce `editMessageText` mỗi 1.5s (không gọi liên tục).
2. **Broadcast Worker**: Giới hạn cứng 25 msg/s (dưới ngưỡng 30 của Telegram).
3. **Bắt lỗi `TelegramRetryAfter`**: Đọc `retry_after` seconds → `asyncio.sleep()` → retry.
4. **Per-chat limit**: Không gửi quá 1 msg/s cho cùng 1 chat (Telegram rule).
5. **Exponential backoff**: Nếu bị 429 liên tiếp → tăng delay (2s → 4s → 8s → max 60s).

**Contingency Plan**:
- Nếu bị block > 5 phút: pause toàn bộ outbound, log alert.
- Broadcast queue tự động resume khi hết block period.

---

### 🔴 R3: Race Condition trên Credit Deduction

**Scenario**: User bấm nhanh 2 lần vào nút "Sử dụng 10,000đ" → bị trừ 20,000đ thay vì 10,000đ.

**Impact**: HIGH — Mất tiền user, mất trust, potential legal issues.

**Likelihood**: MEDIUM — Double-click phổ biến trên mobile.

**Mitigation**:
1. **Idempotency Key**: Mỗi InlineKeyboard button có UUID riêng.
2. **Redis SET NX**: `SET tg:idem:{uuid} 1 EX 10 NX` — nếu key đã tồn tại → reject.
3. **Bot-side**: `answerCallbackQuery(text="Thao tác đang xử lý")` cho request thứ 2.
4. **Host App-side**: Credit deduction dùng database transaction với optimistic locking.

**Contingency Plan**:
- Nếu phát hiện double-deduct → Host App có audit log để refund.
- Bot gửi thông báo: "Đã xảy ra lỗi trùng lặp. Số dư sẽ được hoàn trả."

---

### 🟡 R4: Host App Callback Timeout/Crash

**Scenario**: `HostAppInterface.on_message()` mất quá lâu (> 30s) hoặc throw exception → User chờ mãi không thấy response.

**Impact**: MEDIUM — UX xấu, user nghĩ bot chết.

**Likelihood**: MEDIUM — AI inference có thể chậm, Host App có thể có bug.

**Mitigation**:
1. **Timeout wrapper**: Wrap tất cả Host App callbacks trong `asyncio.wait_for(callback, timeout=30)`.
2. **Typing indicator**: Gửi `sendChatAction(typing)` mỗi 5s để user biết bot đang xử lý.
3. **Circuit Breaker**: Nếu Host App fail > 5 lần trong 60s → mở cầu dao → trả lỗi graceful.
4. **Exception catching**: Wrap trong try/except, gửi user-friendly message: "Hệ thống AI đang quá tải, vui lòng thử lại sau."

**Contingency Plan**:
- Circuit breaker HALF_OPEN: probe mỗi 10s, nếu Host App recover → đóng cầu dao.
- Log tất cả exceptions với full traceback cho debugging.

---

### 🟡 R5: Webhook Replay Attack

**Scenario**: Attacker capture webhook request và replay lại → Bot xử lý message giả.

**Impact**: MEDIUM — Có thể gây trừ credit sai, execute commands trái phép.

**Likelihood**: LOW — Cần access vào network traffic.

**Mitigation**:
1. **Secret Token**: Set `secret_token` khi register webhook với Telegram. Mỗi request có header `X-Telegram-Bot-Api-Secret-Token`.
2. **Verify header**: Middleware check header trước khi process.
3. **Update ID tracking**: Lưu `last_update_id` → reject mọi update có ID ≤ last (chống replay).
4. **HTTPS only**: Webhook URL bắt buộc HTTPS.

**Contingency Plan**:
- Nếu phát hiện replay → rotate webhook secret token ngay lập tức.
- Log all rejected requests cho forensics.

---

### 🟡 R6: Missing or Invalid Configuration
**Scenario**: Host App nhúng module nhưng quên thiết lập `TELEGRAM_BOT_TOKENS` hoặc sai định dạng.
**Impact**: MEDIUM — Bot không khởi động hoặc hoạt động sai lệch.
**Likelihood**: HIGH — Rất dễ xảy ra khi dev mới tích hợp.
**Mitigation**:
1. Implement `ConfigValidator` (Pydantic Settings) chạy ngay lúc khởi tạo module.
2. Ném ra exception rõ ràng `MissingConfigurationError` ngay lập tức (Fail-fast).
3. Đóng gói sẵn file `.env.example` và `README.md` rõ ràng.
