import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.middlewares.context import ContextMiddleware
from telegram_bot.cache import InMemoryCacheBackend

@pytest.mark.asyncio
async def test_context_middleware_with_reply():
    """Kiểm tra có reply_to_message thì load được Context"""
    cache = InMemoryCacheBackend()
    
    # Giả lập message_id = 99 đang có context
    await cache.set("context:99", {"topic": "AI Trading", "step": 2})
    
    middleware = ContextMiddleware(cache=cache)
    handler = AsyncMock(return_value="handled")
    event = MagicMock()
    # Mock event là một Message có reply
    event.reply_to_message = MagicMock()
    event.reply_to_message.message_id = 99
    
    data = {}
    await middleware(handler, event, data)
    
    assert data["thread_context"] == {"topic": "AI Trading", "step": 2}
    assert data["reply_to_message_id"] == 99

@pytest.mark.asyncio
async def test_context_middleware_no_reply():
    """Kiểm tra tin nhắn mới hoàn toàn, không có context"""
    cache = InMemoryCacheBackend()
    middleware = ContextMiddleware(cache=cache)
    
    handler = AsyncMock(return_value="handled")
    event = MagicMock()
    event.reply_to_message = None # Không reply ai cả
    
    data = {}
    await middleware(handler, event, data)
    
    assert data["thread_context"] is None
    assert data["reply_to_message_id"] is None
