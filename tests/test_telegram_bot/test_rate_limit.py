import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.middlewares.rate_limit import RateLimitMiddleware
from telegram_bot.cache import InMemoryCacheBackend

@pytest.mark.asyncio
async def test_rate_limit_middleware_allow():
    """Kiểm tra cho phép tin nhắn bình thường (không vượt quá rate limit)"""
    cache = InMemoryCacheBackend()
    middleware = RateLimitMiddleware(cache=cache, limit_seconds=1)
    
    handler = AsyncMock(return_value="success")
    event = MagicMock()
    # Mock user id = 123
    event.from_user.id = 123
    event.answer = AsyncMock()
    
    # Lần 1: Chắc chắn pass
    result1 = await middleware(handler, event, {"event": event})
    assert result1 == "success"
    handler.assert_called_once()
    
    # Lần 2: Giả vờ đợi 1.1 giây
    await asyncio.sleep(1.1)
    result2 = await middleware(handler, event, {"event": event})
    assert result2 == "success"
    assert handler.call_count == 2

@pytest.mark.asyncio
async def test_rate_limit_middleware_block():
    """Kiểm tra chặn tin nhắn spam (gửi quá nhanh)"""
    cache = InMemoryCacheBackend()
    # Giới hạn 2 giây / tin
    middleware = RateLimitMiddleware(cache=cache, limit_seconds=2)
    
    handler = AsyncMock(return_value="success")
    event = MagicMock()
    event.from_user.id = 456
    event.answer = AsyncMock()
    
    # Lần 1: Pass
    await middleware(handler, event, {"event": event})
    
    # Lần 2: Gửi ngay lập tức -> Block
    result = await middleware(handler, event, {"event": event})
    
    # Trả về None (không gọi handler)
    assert result is None
    # Đã gọi answer cảnh báo
    event.answer.assert_called_once_with("Bạn gửi tin nhắn quá nhanh. Vui lòng chậm lại!")
    # Handler chỉ được gọi 1 lần (ở lần 1)
    assert handler.call_count == 1
