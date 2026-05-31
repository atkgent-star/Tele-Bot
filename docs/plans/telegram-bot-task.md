| Task ID | Component | Description | File | Test Command | Status |
|---|---|---|---|---|---|
| T-001 | **Core** | Khởi tạo cấu trúc module và APIRouter | `telegram_bot/router.py` | `pytest tests/test_router.py` | TODO |
| T-002 | **Core** | Cấu hình Webhook & Schema DTO (Pydantic) | `telegram_bot/schemas.py` | `pytest tests/test_schemas.py` | TODO |
| T-003 | **Core** | Xây dựng Command Router (Đăng ký lệnh động) | `telegram_bot/command_router.py` | `pytest tests/test_commands.py` | TODO |
| T-004 | **Identity** | Viết Middleware Deep Linking (`/start UUID`) | `telegram_bot/middlewares/auth.py` | `pytest tests/test_auth.py` | TODO |
| T-005 | **Monetize** | Viết Middleware Idempotency (Chống Double-Spend) | `telegram_bot/middlewares/idempotency.py` | `pytest tests/test_idempotency.py` | TODO |
| T-006 | **UX** | Xây dựng Async Streaming Buffer (Edit Text 1.5s) | `telegram_bot/services/streaming.py` | `pytest tests/test_streaming.py` | TODO |
| T-007 | **Queue** | Xây dựng Broadcast Worker (Rate limit 25 msg/s) | `telegram_bot/workers/broadcast.py` | `pytest tests/test_broadcast.py` | TODO |
| T-008 | **Context** | Xây dựng Redis Threading Context (Nhớ luồng chat) | `telegram_bot/services/context.py` | `pytest tests/test_context.py` | TODO |
| T-009 | **Media** | Xây dựng File Downloader (Ảnh/Audio sang bytes) | `telegram_bot/services/media.py` | `pytest tests/test_media.py` | TODO |
| T-010 | **Security** | Circuit Breaker & Global Exception Handler | `telegram_bot/exceptions.py` | `pytest tests/test_exceptions.py` | TODO |
| T-011 | **Handover** | Đóng gói `setup.py` hoặc Document cấu hình `.env` | `telegram_bot/README.md` | `cat telegram_bot/README.md` | TODO |
