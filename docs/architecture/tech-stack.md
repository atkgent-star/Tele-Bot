# Tech Stack: Reusable Telegram Bot Module

**Date**: 2026-05-31  
**Decision**: Final

---

## Stack Chính

| Layer | Technology | Version | Lý Do Chọn |
|-------|-----------|---------|------------|
| **Language** | Python | 3.11+ | Đồng nhất với Host Apps hiện tại (AI Trading, VanLy). Ecosystem AI/ML mạnh. |
| **Framework** | FastAPI | 0.110+ | Async-native, auto-docs (Swagger), dễ mount APIRouter. Host App đang dùng. |
| **Telegram Lib** | aiogram 3.x | 3.x | Async-first, middleware system built-in, type hints tốt, community lớn nhất cho Python async bots. |
| **Cache/Queue** | Redis | 7.x | In-memory, sub-ms latency. Dùng cho session, rate limit, idempotency, broadcast queue, thread context. |
| **Redis Client** | redis-py (async) | 5.x | Official async client, connection pooling, pipeline support. |
| **Validation** | Pydantic v2 | 2.x | FastAPI native, DTO validation, Settings management (.env). |
| **Config** | python-dotenv | - | Load `.env` file. Lightweight, zero magic. |
| **Logging** | structlog | 24.x | Structured JSON logs, context binding, production-ready. |
| **Testing** | pytest + pytest-asyncio | - | Async test support, fixture system, parametrize. |

---

## Tại Sao Chọn aiogram 3.x Thay Vì python-telegram-bot?

| Tiêu chí | aiogram 3.x | python-telegram-bot 20.x |
|----------|-------------|--------------------------|
| Async/Await | ✅ Native (aiohttp) | ✅ Native (httpx) |
| Middleware system | ✅ Built-in, powerful | ❌ Phải tự implement |
| Type hints | ✅ Full coverage | ⚠️ Partial |
| Webhook support | ✅ First-class | ✅ Good |
| FastAPI integration | ✅ Dễ mount | ⚠️ Cần adapter |
| Community (VN) | ✅ Phổ biến | ✅ Phổ biến |
| Performance | ✅ aiohttp (C extensions) | ⚠️ httpx (pure Python) |

**Quyết định**: aiogram 3.x vì middleware pipeline built-in (giảm code phải viết), async-native thuần tuý, và tích hợp FastAPI mượt.

**LƯU Ý QUAN TRỌNG**: Module Bot sẽ **wrap** aiogram phía sau `HostAppInterface`. Developer Host App **KHÔNG CẦN** biết Bot dùng aiogram. Nếu sau này đổi sang thư viện khác, chỉ cần sửa internal module.

---

## Dependencies (requirements.txt)

```
# Core
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
aiogram>=3.4.0

# Cache & Queue
redis[hiredis]>=5.0.0

# Validation & Config
pydantic>=2.5.0
pydantic-settings>=2.1.0
python-dotenv>=1.0.0

# Logging
structlog>=24.1.0

# Security
bleach>=6.0.0

# Dev dependencies
pytest>=8.0.0
pytest-asyncio>=0.23.0
pytest-cov>=4.1.0
fakeredis>=2.21.0
httpx>=0.27.0      # Test client cho FastAPI
```

---

## Lựa Chọn Thay Thế (Nếu Có Constraints)

### Không có Redis (Dev local đơn giản)
- Dùng `InMemoryCacheBackend` (dict + TTL) thay thế.
- Mất Broadcast Queue persistence → chấp nhận được cho dev.

### Không có aiogram (Muốn lightweight hơn)
- Dùng `httpx` gọi Telegram Bot API trực tiếp (raw HTTP).
- Phải tự viết middleware pipeline → tốn thời gian hơn ~3 ngày.
- **KHÔNG khuyến khích** trừ khi có lý do rất đặc biệt.
