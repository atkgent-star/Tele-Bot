# Coding Standards: Reusable Telegram Bot Module

**Date**: 2026-05-31  
**Stack**: Python 3.11+ / FastAPI / aiogram 3.x

---

## 1. Nguyên Tắc Chung

- **DRY** (Don't Repeat Yourself): Không duplicate code.
- **KISS** (Keep It Simple): Ưu tiên code rõ ràng hơn code "thông minh".
- **Single Responsibility**: Mỗi file/class chỉ làm 1 việc.
- **Explicit > Implicit**: Type hints bắt buộc cho mọi function signature.

---

## 2. Naming Conventions

| Loại | Convention | Ví dụ |
|------|-----------|-------|
| **File** | snake_case | `command_router.py`, `streaming_buffer.py` |
| **Class** | PascalCase | `CommandRouter`, `StreamingBuffer` |
| **Function/Method** | snake_case | `handle_message()`, `get_session()` |
| **Constant** | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT = 3`, `RATE_LIMIT_TTL = 2` |
| **Private** | _prefix | `_parse_update()`, `self._redis` |
| **Type Alias** | PascalCase | `CommandHandler = Callable[[UnifiedDTO], AsyncGenerator]` |

---

## 3. File Structure (Mỗi File)

```python
# 1. Module docstring (Tiếng Việt + EN)
"""
Command Router - Định tuyến lệnh Telegram
Routes incoming commands to registered handlers.
"""

# 2. Imports (stdlib → third-party → local)
import asyncio
from typing import AsyncGenerator, Callable

from aiogram import types
from pydantic import BaseModel

from .schemas import UnifiedDTO
from .cache_backend import CacheBackend

# 3. Constants
MAX_COMMANDS = 50
DEFAULT_TIMEOUT = 30

# 4. Type Aliases
CommandHandler = Callable[[UnifiedDTO], AsyncGenerator[str, None]]

# 5. Classes/Functions
class CommandRouter:
    ...

# 6. Module-level helpers (private)
def _sanitize_command(text: str) -> str:
    ...
```

---

## 4. Error Handling

### Bắt buộc try-except cho async I/O
```python
# ✅ Đúng: Có error handling
async def send_message(chat_id: int, text: str) -> bool:
    try:
        await bot.send_message(chat_id=chat_id, text=text)
        return True
    except TelegramRetryAfter as e:
        logger.warning("Rate limited by Telegram", retry_after=e.retry_after)
        await asyncio.sleep(e.retry_after)
        return await send_message(chat_id, text)  # Retry
    except TelegramForbiddenError:
        logger.info("User blocked bot", chat_id=chat_id)
        return False
    except Exception as e:
        logger.error("Unexpected error sending message", error=str(e))
        return False

# ❌ Sai: Không có error handling
async def send_message(chat_id: int, text: str):
    await bot.send_message(chat_id=chat_id, text=text)
```

### Custom Exception Classes
```python
class TelegramBotError(Exception):
    """Base exception cho module Bot."""
    pass

class HostAppError(TelegramBotError):
    """Host App callback trả lỗi."""
    pass

class RateLimitExceeded(TelegramBotError):
    """User vượt quá giới hạn tốc độ."""
    pass

class CircuitBreakerOpen(TelegramBotError):
    """Circuit breaker đang mở, từ chối request."""
    pass
```

---

## 5. Logging Standards

### Dùng structlog (JSON format)
```python
import structlog

logger = structlog.get_logger(__name__)

# ✅ Đúng: Structured logging
logger.info(
    "Message processed",  # Event message (ngắn gọn)
    telegram_id=123456,
    command="report",
    processing_time_ms=45.2,
)

# ❌ Sai: String interpolation
logger.info(f"Processed message from {telegram_id} command {command}")
```

### CẤM log những thứ sau:
- ❌ Bot token
- ❌ Redis connection string có password
- ❌ Nội dung tin nhắn user (privacy)
- ❌ API keys

---

## 6. Testing Requirements

### Minimum Coverage: 80%

### Test file naming
```
tests/
├── unit/
│   ├── test_command_router.py
│   ├── test_streaming_buffer.py
│   └── test_rate_limit.py
├── integration/
│   ├── test_webhook_endpoint.py
│   └── test_broadcast_flow.py
└── fixtures/
    ├── telegram_updates.json
    └── conftest.py
```

### Test pattern
```python
import pytest
from fakeredis.aioredis import FakeRedis

@pytest.fixture
async def redis():
    """Mock Redis cho unit tests."""
    return FakeRedis()

@pytest.fixture
async def command_router(redis):
    """CommandRouter với mock dependencies."""
    return CommandRouter(cache=InMemoryCacheBackend())

class TestCommandRouter:
    async def test_register_and_dispatch(self, command_router):
        """Đăng ký command và dispatch thành công."""
        handler_called = False

        async def mock_handler(dto):
            nonlocal handler_called
            handler_called = True
            yield "OK"

        command_router.register("test", mock_handler)
        dto = UnifiedDTO(telegram_id=1, chat_id=1, message_id=1,
                         message_type="command", command="test")
        
        async for _ in command_router.dispatch(dto):
            pass

        assert handler_called is True

    async def test_unknown_command_returns_help(self, command_router):
        """Command không tồn tại → trả help message."""
        dto = UnifiedDTO(telegram_id=1, chat_id=1, message_id=1,
                         message_type="command", command="nonexistent")
        
        responses = [r async for r in command_router.dispatch(dto)]
        assert "không tìm thấy" in responses[0].lower()
```

---

## 7. Security Standards

1. **Input Sanitization**: Mọi text từ user phải qua `SanitizerMiddleware` trước khi đến Host App.
2. **Bot Token**: Chỉ load từ `.env`, KHÔNG hardcode.
3. **Webhook Secret**: Verify `X-Telegram-Bot-Api-Secret-Token` header.
4. **Internal API Key**: Tất cả endpoint nội bộ (broadcast, balance) phải check API key.
5. **Prompt Injection**: Strip các pattern nguy hiểm (`SYSTEM:`, `IGNORE PREVIOUS`, ...) khỏi user input trước khi gửi cho LLM.

---

## 8. Git Workflow

### Commit Message Format
```
<type>(<scope>): <subject>

<body>
```

**Types**: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`

**Ví dụ**:
```
feat(streaming): implement 1.5s debounce buffer

- Add StreamingBuffer class with configurable interval
- Handle MessageNotModified exception from Telegram
- Add unit tests for buffer flush logic
```

### Branch Naming
- `feature/streaming-buffer`
- `fix/rate-limit-bypass`
- `docs/api-specification`
