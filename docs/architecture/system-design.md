# System Design: Reusable Telegram Bot Module

**Version**: 1.0  
**Date**: 2026-05-31  
**Architecture Pattern**: Modular Monolith (Embeddable Module)  
**Status**: Draft

---

## 1. Tổng Quan Kiến Trúc (Architecture Overview)

### Triết lý thiết kế
Module này **KHÔNG** phải là một ứng dụng độc lập. Nó là một **thư viện nhúng** (embeddable library) được cắm vào Host App (FastAPI). Mọi quyết định thiết kế đều xoay quanh nguyên tắc:

> **"Zero coupling with Host App business logic."**

### Sơ Đồ Kiến Trúc Tổng Thể

```
┌─────────────────────────────────────────────────────────────────────┐
│                        TELEGRAM CLOUD                              │
│                     (api.telegram.org)                              │
│   ┌───────────────────┐         ┌──────────────────────┐           │
│   │  Inbound Updates  │         │  Outbound Messages   │           │
│   │  (Webhook POST)   │         │  (Bot API Calls)     │           │
│   └────────┬──────────┘         └──────────▲───────────┘           │
└────────────┼───────────────────────────────┼───────────────────────┘
             │ HTTPS                         │ HTTPS
             ▼                               │
┌─────────────────────────────────────────────────────────────────────┐
│                    HOST APP (FastAPI Server)                        │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              TELEGRAM BOT MODULE (Embeddable)               │   │
│  │                                                              │   │
│  │  ┌──────────┐  ┌──────────────┐  ┌─────────────────────┐   │   │
│  │  │ Webhook  │→ │  Middleware   │→ │   Command Router    │   │   │
│  │  │ Router   │  │  Pipeline     │  │   (Dispatch)        │   │   │
│  │  │ (FastAPI │  │              │  │                     │   │   │
│  │  │ APIRouter│  │ ┌──────────┐ │  │  ┌───────────────┐  │   │   │
│  │  │  )       │  │ │RateLimit │ │  │  │HostAppInterface│  │   │   │
│  │  │          │  │ ├──────────┤ │  │  │  (ABC)         │  │   │   │
│  │  │          │  │ │Idempotent│ │  │  │  .on_message() │  │   │   │
│  │  │          │  │ ├──────────┤ │  │  │  .on_link()    │  │   │   │
│  │  │          │  │ │Sanitizer │ │  │  │  .on_media()   │  │   │   │
│  │  └──────────┘  │ └──────────┘ │  │  └───────┬───────┘  │   │   │
│  │                └──────────────┘  │          │          │   │   │
│  │                                   └──────────┼──────────┘   │   │
│  │                                              │              │   │
│  │  ┌──────────────────────┐  ┌─────────────────▼──────────┐  │   │
│  │  │   Outbound Services  │  │    Background Workers      │  │   │
│  │  │                      │  │                             │  │   │
│  │  │  ┌────────────────┐  │  │  ┌───────────────────────┐  │  │   │
│  │  │  │StreamingBuffer │  │  │  │  BroadcastWorker      │  │  │   │
│  │  │  │(1.5s debounce) │  │  │  │  (25 msg/s pacing)   │  │  │   │
│  │  │  ├────────────────┤  │  │  ├───────────────────────┤  │  │   │
│  │  │  │ContextManager  │  │  │  │  TypingIndicator      │  │  │   │
│  │  │  │(Thread Routing)│  │  │  │  (keep-alive)        │  │  │   │
│  │  │  ├────────────────┤  │  │  └───────────────────────┘  │  │   │
│  │  │  │MediaDownloader │  │  │                             │  │   │
│  │  │  └────────────────┘  │  └─────────────────────────────┘  │   │
│  │  └──────────────────────┘                                   │   │
│  │                                                              │   │
│  │  ┌──────────────────────────────────────────────────────┐   │   │
│  │  │                  Cache Backend                        │   │   │
│  │  │         ┌─────────────┐  ┌─────────────────┐         │   │   │
│  │  │         │ RedisBackend│  │ InMemoryBackend │         │   │   │
│  │  │         │ (Production)│  │ (Dev/Fallback)  │         │   │   │
│  │  │         └─────────────┘  └─────────────────┘         │   │   │
│  │  └──────────────────────────────────────────────────────┘   │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              HOST APP BUSINESS LOGIC                        │   │
│  │  (AI Trading Engine / VanLy / Bất Động Sản / ...)           │   │
│  │                                                              │   │
│  │  class MyApp(HostAppInterface):                              │   │
│  │      async def on_message(dto) -> AsyncGenerator[str]:       │   │
│  │          # Gọi LangGraph / GPT / RAG / ...                  │   │
│  │          yield "Đang phân tích..."                           │   │
│  │          yield result                                        │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
             │                               │
             ▼                               ▼
┌─────────────────────────┐   ┌──────────────────────────┐
│        Redis             │   │    Host App Database     │
│  ┌───────────────────┐   │   │  (SQLite/Postgres/...)   │
│  │ tg:session:{id}   │   │   │  (Managed by Host App)  │
│  │ tg:rate:{id}      │   │   └──────────────────────────┘
│  │ tg:idem:{uuid}    │   │
│  │ tg:thread:{id}    │   │
│  │ tg:broadcast:queue│   │
│  └───────────────────┘   │
└─────────────────────────┘
```

---

## 2. Luồng Dữ Liệu Chi Tiết (Data Flow)

### 2.1 Luồng Inbound: User → Bot → Host App

```
User gửi "/report VN30F1M"
        │
        ▼
[1] Telegram Cloud gửi Update JSON → POST /api/v1/telegram/webhook
        │
        ▼
[2] FastAPI trả HTTP 200 ngay lập tức (< 50ms)
    Đẩy Update vào BackgroundTasks
        │
        ▼
[3] Parse Update → UnifiedDTO (Pydantic Model)
    {
      telegram_id: 123456,
      chat_id: 123456,
      text: "/report VN30F1M",
      command: "report",
      args: ["VN30F1M"],
      reply_to_message_id: null,
      media: null
    }
        │
        ▼
[4] Middleware Pipeline (theo thứ tự):
    ├─ RateLimitMiddleware: Check tg:rate:{telegram_id} (1 msg/2s)
    ├─ SanitizerMiddleware: Strip escape chars, chống prompt injection
    └─ AuthMiddleware: Lookup tg:session:{telegram_id} → lấy app_user_id
        │
        ▼
[5] CommandRouter.dispatch("report", dto)
    → Gọi HostAppInterface.on_message(dto)
        │
        ▼
[6] Host App xử lý (async generator):
    yield "⏳ Đang phân tích VN30F1M..."
    yield "📊 VN30F1M: 1,285.5 (+0.8%)..."
    yield "[Kết thúc]"
        │
        ▼
[7] StreamingBuffer nhận tokens:
    Buffer tích luỹ → Cứ 1.5s gọi editMessageText 1 lần
    Kết thúc → gọi editMessageText lần cuối (final=true)
```

### 2.2 Luồng Deep Linking: Web → Telegram → Account Link

```
[1] User click "Kết nối Telegram" trên Web App
        │
        ▼
[2] Web App sinh UUID, redirect → t.me/MyBot?start={UUID}
        │
        ▼
[3] User ấn Start trên Telegram
        │
        ▼
[4] Bot nhận: /start {UUID}
    CommandRouter nhận diện → Deep Link handler
        │
        ▼
[5] Bot gọi HostAppInterface.on_account_link(telegram_id, UUID)
        │
        ▼
[6] Host App verify UUID → Link telegram_id với app_user_id
    → Trả về LinkResult(success=True, user_name="Minh", balance=50000)
        │
        ▼
[7] Bot lưu session vào Redis:
    tg:session:{telegram_id} = {app_user_id, balance_cache}
        │
        ▼
[8] Bot gửi: "✅ Kết nối thành công! Xin chào Minh. Số dư: 50,000đ"
```

### 2.3 Luồng Broadcast: Host App → Bot → 10,000 Users

```
[1] Host App gọi POST /api/v1/telegram/broadcast
    {
      "message": "🚨 THIÊN NGA ĐEN: VN30 -7%!",
      "target": "all" | ["user_id_1", "user_id_2", ...]
    }
        │
        ▼
[2] API validate → đẩy vào Redis Queue: tg:broadcast:queue
        │
        ▼
[3] BroadcastWorker (background) bốc từ Queue:
    ├─ Lấy batch 25 messages
    ├─ Gửi song song (asyncio.gather)
    ├─ Sleep 1 giây (đảm bảo < 30 msg/s)
    ├─ Xử lý lỗi:
    │   ├─ 403 Forbidden (user block bot) → Log + skip
    │   ├─ 429 Too Many Requests → Exponential backoff
    │   └─ Network error → Retry 3 lần
    └─ Lặp lại cho đến khi Queue rỗng
```

---

## 3. Dual Mode: Webhook vs Polling

```
┌──────────────────────────────────────────────────────┐
│                    .env config                        │
│                                                      │
│  TELEGRAM_MODE=webhook     # Production              │
│  TELEGRAM_MODE=polling     # Dev/Local               │
│                                                      │
│  WEBHOOK_URL=https://yourdomain.com/api/v1/telegram  │
│  WEBHOOK_SECRET=your_secret_token                    │
└──────────────────────────────────────────────────────┘

Webhook Mode (Production):
  Telegram → POST /webhook/{bot_token} → FastAPI (Bot Registry) → Process

Polling Mode (Dev/Local):
  Bot Registry → loop over bot_tokens → getUpdates (long poll) → Process
  (Không cần ngrok, không cần domain)
```

**Quyết định thiết kế**: Cả 2 mode đều đi qua cùng một pipeline xử lý (Middleware → CommandRouter → HostApp). Chỉ khác ở tầng **nhận Update**.

---

## 4. Circuit Breaker Pattern

```
┌─────────────────────────────────────────────┐
│            Circuit Breaker FSM              │
│                                             │
│  CLOSED ──(failure > threshold)──→ OPEN     │
│    │                                  │     │
│    │  (success)                (timeout)    │
│    │                                  │     │
│    ▼                                  ▼     │
│  CLOSED ←──(probe success)──── HALF_OPEN   │
│              (probe fail)──→ OPEN           │
│                                             │
│  Thresholds:                                │
│    failure_threshold = 5 (trong 60s)        │
│    recovery_timeout  = 30s                  │
│    probe_interval    = 10s                  │
│                                             │
│  Khi OPEN → trả lỗi graceful:              │
│  "Hệ thống AI đang quá tải,               │
│   vui lòng thử lại sau 30 giây"            │
└─────────────────────────────────────────────┘
```

---

## 5. Redis Key Namespace

| Key Pattern | Type | TTL | Mục đích |
|---|---|---|---|
| `tg:session:{telegram_id}` | Hash | 24h (auto-renew) | Session user (app_user_id, balance_cache, thread_id) |
| `tg:rate:{telegram_id}` | String | 2s | Rate limiting (1 msg/2s per user) |
| `tg:idem:{callback_uuid}` | String | 10s | Idempotency key cho Inline Keyboard |
| `tg:thread:{telegram_id}:{msg_id}` | Hash | 1h | Thread context (conversation memory) |
| `tg:broadcast:queue` | List (FIFO) | ∞ | Broadcast message queue |
| `tg:circuit:{service}` | Hash | 60s | Circuit breaker state + failure count |

**Prefix Convention**: Tất cả key đều bắt đầu bằng `tg:` để không conflict với Host App data.

---

## 6. Quyết Định Kiến Trúc (Architecture Decision Records)

### ADR-001: Module nhúng vs Microservice
- **Quyết định**: Module nhúng (embedded library)
- **Lý do**: Dự án chỉ có 1 developer, microservice tạo overhead vận hành không cần thiết. Module nhúng cho phép share event loop, shared memory, và deploy đơn giản hơn.

### ADR-002: Redis-only, không cần DB riêng
- **Quyết định**: Bot chỉ dùng Redis cho state tạm thời.
- **Lý do**: Dữ liệu bền vững (users, transactions, credits) thuộc trách nhiệm Host App. Bot chỉ cache session ngắn hạn. Giảm phức tạp vận hành.

### ADR-003: Webhook + Polling dual mode
- **Quyết định**: Hỗ trợ cả 2 mode, chuyển đổi qua `.env`.
- **Lý do**: Dev local không cần ngrok (dùng Polling). Production dùng Webhook (hiệu năng cao hơn). Cùng pipeline xử lý → không duplicate code.

### ADR-006: Multi-Bot Architecture (Added 2026-05-31)
- **Quyết định**: Module sử dụng Bot Registry thay vì 1 Bot Instance duy nhất. Host App có thể truyền vào nhiều `bot_token`.
- **Lý do**: Host App (AI Trading) có nhu cầu gửi tin tức, phân tích, báo cáo bằng nhiều Bot khác nhau vào nhiều Nhóm (Group) khác nhau. Kiến trúc Multi-Bot cung cấp khả năng scale vô hạn cho business. Webhook path đổi thành `/api/v1/telegram/{bot_token}/webhook`.

### ADR-004: Cache Backend abstraction
- **Quyết định**: Abstract class `CacheBackend` cho phép swap Redis ↔ InMemory.
- **Lý do**: Khi Redis unavailable, Bot vẫn chạy được ở chế độ degraded (mất thread context nhưng vẫn trả lời được tin nhắn cơ bản).

### ADR-005: AsyncGenerator cho streaming
- **Quyết định**: Host App trả kết quả qua `AsyncGenerator[str, None]`.
- **Lý do**: Pattern này cho phép Bot nhận tokens liên tục mà không block, phù hợp với mọi loại AI backend (LangChain, OpenAI Streaming, local LLM).

### ADR-007: Zero-Trust Secret Management
- **Quyết định**: Áp dụng mô hình bảo mật 3 lớp (UI Masking, Payload Encryption, Server-side Vault). API Keys và Bot Tokens BẮT BUỘC lưu trữ ở Backend (thông qua Environment Variables). Frontend chỉ được phép giữ bản Masking (VD: `1234***5678`). Các gói dữ liệu nhạy cảm gửi đi sẽ được mã hóa bằng thuật toán bất đối xứng (RSA/ECC) hoặc AES-GCM.
- **Lý do**: Ngăn chặn rò rỉ token do tấn công XSS, Screen Scraping hoặc lộ lọt qua Network Sniffing ở phía client. Module nhúng phải thiết lập tiêu chuẩn bảo mật này từ trong trứng nước.

### ADR-008: HTTP Proxy & Network Bypass
- **Quyết định**: Sử dụng `AiohttpSession` hỗ trợ Proxy thay vì HTTP request mặc định của `aiogram`. Cấu hình thông qua `TELEGRAM_PROXY_URL`.
- **Lý do**: Rất nhiều hệ thống Host App nội bộ (on-premise, corporate server) chặn các kết nối ra ngoài internet tới API không trong whitelist. Telegram thường xuyên bị chặn ở các mạng công ty. Sử dụng proxy bypass giúp module có thể chạy được ở mọi môi trường.
