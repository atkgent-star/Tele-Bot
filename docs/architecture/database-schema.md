# Database & Cache Schema: Reusable Telegram Bot Module

**Date**: 2026-05-31  
**Decision**: Bot KHÔNG có database riêng. Chỉ dùng Redis cho transient state.

---

## 1. Quyết Định: Tại Sao Không Cần Database?

| Dữ liệu | Ai quản lý? | Lý do |
|----------|-------------|-------|
| User accounts, credits, subscriptions | Host App DB | Dữ liệu bền vững, thuộc business logic |
| Chat history | Host App DB | Bot chỉ là giao diện, không lưu nội dung chat dài hạn |
| Session, rate limit, idempotency | Redis (Bot) | Dữ liệu tạm thời, TTL-based, mất cũng không sao |
| Thread context (conversation memory) | Redis (Bot) | Ngắn hạn (1h), mất thì user bắt đầu thread mới |
| Broadcast queue | Redis (Bot) | Queue tạm thời, xử lý xong là xóa |

---

## 2. Redis Data Models (Chi Tiết)

### 2.1 TgSession — Phiên làm việc của User

```
Key:    tg:session:{telegram_id}
Type:   HASH
TTL:    24 giờ (auto-renew mỗi lần user tương tác)

Fields:
  app_user_id     : string   # ID user trong Host App (sau Deep Link)
  user_name       : string   # Tên hiển thị (cache từ Host App)
  balance_cache   : int      # Số dư cache (VND, cập nhật bởi Host App)
  linked_at       : string   # ISO timestamp khi link account
  last_active     : string   # ISO timestamp hoạt động cuối
```

**Ví dụ**:
```
HSET tg:session:123456789
  app_user_id   "usr_abc123"
  user_name     "Minh"
  balance_cache "50000"
  linked_at     "2026-05-31T01:40:00+07:00"
  last_active   "2026-05-31T01:50:00+07:00"
EXPIRE tg:session:123456789 86400
```

---

### 2.2 RateLimitCounter — Giới hạn tốc độ

```
Key:    tg:rate:{telegram_id}
Type:   STRING (counter)
TTL:    2 giây

Logic:
  SET tg:rate:{id} 1 EX 2 NX
  → Nếu thành công: cho phép xử lý
  → Nếu thất bại (key exists): trả lỗi "Vui lòng chờ..."
```

---

### 2.3 IdempotencyKey — Chống Double-Spend

```
Key:    tg:idem:{callback_uuid}
Type:   STRING
TTL:    10 giây
Value:  "1" (chỉ cần tồn tại)

Logic:
  SET tg:idem:{uuid} 1 EX 10 NX
  → Nếu thành công: xử lý callback
  → Nếu thất bại: answerCallbackQuery("Thao tác đang xử lý")
```

---

### 2.4 ThreadContext — Ngữ cảnh cuộc trò chuyện

```
Key:    tg:thread:{telegram_id}:{root_message_id}
Type:   HASH
TTL:    1 giờ (auto-renew khi có tin nhắn mới trong thread)

Fields:
  context_json    : string   # JSON serialized context (max 4KB)
  message_count   : int      # Số lượng tin nhắn trong thread
  created_at      : string   # ISO timestamp
  last_message_at : string   # ISO timestamp
```

**Luồng Thread Routing**:
```
User gửi tin nhắn (có reply_to_message_id)
  │
  ├─ Có reply_to → Trích xuất root_message_id
  │   → Load context từ tg:thread:{tg_id}:{root_msg_id}
  │   → Gửi context kèm DTO cho Host App
  │
  └─ Không có reply_to → Thread mới
      → Tạo context mới, root_msg_id = message_id hiện tại
```

---

### 2.5 BroadcastQueue — Hàng đợi phát sóng

```
Key:    tg:broadcast:queue
Type:   LIST (FIFO: RPUSH + LPOP)
TTL:    Không có (worker xử lý xong thì xóa)

Item format (JSON string):
  {
    "chat_id": 123456789,
    "text": "🚨 THIÊN NGA ĐEN: VN30 -7%!",
    "parse_mode": "HTML",
    "retry_count": 0,
    "created_at": "2026-05-31T01:50:00+07:00"
  }
```

**Tracking key** (để biết queue status):
```
Key:    tg:broadcast:status
Type:   HASH

Fields:
  total      : int    # Tổng số tin nhắn cần gửi
  sent       : int    # Đã gửi thành công
  failed     : int    # Gửi thất bại (user blocked, etc.)
  started_at : string # Thời gian bắt đầu
  status     : string # "running" | "completed" | "idle"
```

---

### 2.6 CircuitBreaker — Cầu dao an toàn

```
Key:    tg:circuit:{service_name}
Type:   HASH
TTL:    60 giây

Fields:
  state          : string   # "closed" | "open" | "half_open"
  failure_count  : int      # Số lần fail liên tiếp
  last_failure   : string   # ISO timestamp
  opened_at      : string   # Khi nào mở cầu dao

service_name examples: "telegram_api", "host_app", "redis"
```

---

## 3. Sơ Đồ Quan Hệ Redis Keys

```
                    ┌──────────────────────┐
                    │   Telegram User      │
                    │   telegram_id: 123   │
                    └──────────┬───────────┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
              ▼                ▼                ▼
   ┌─────────────────┐ ┌────────────┐ ┌──────────────────┐
   │ tg:session:123  │ │tg:rate:123 │ │ tg:thread:123:*  │
   │ (HASH, 24h)     │ │(STR, 2s)   │ │ (HASH, 1h)       │
   │                 │ └────────────┘ │                  │
   │ app_user_id     │                │ context_json     │
   │ balance_cache   │                │ message_count    │
   └─────────────────┘                └──────────────────┘
              │
              │ Inline Button Click
              ▼
   ┌─────────────────────┐
   │ tg:idem:{uuid}      │
   │ (STR, 10s)           │
   └─────────────────────┘

              Host App Broadcast
              ▼
   ┌─────────────────────┐    ┌────────────────────┐
   │ tg:broadcast:queue  │───▶│ tg:broadcast:status│
   │ (LIST, persistent)  │    │ (HASH)             │
   └─────────────────────┘    └────────────────────┘
```
