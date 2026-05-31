import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.middlewares.auth import AuthMiddleware
from telegram_bot.cache import InMemoryCacheBackend

@pytest.mark.asyncio
async def test_auth_middleware_with_session():
    """Kiểm tra nếu user đã link account, session được load vào data"""
    cache = InMemoryCacheBackend()
    # Giả lập user 123 đã link với app_user_id "app_uuid"
    await cache.set("session:123", "app_uuid")
    
    middleware = AuthMiddleware(cache=cache)
    handler = AsyncMock(return_value="handled")
    event = MagicMock()
    event.from_user.id = 123
    data = {}
    
    result = await middleware(handler, event, data)
    
    assert result == "handled"
    assert data["app_user_id"] == "app_uuid" # Auth middleware phải tự bơm vào data
    handler.assert_called_once_with(event, data)

@pytest.mark.asyncio
async def test_auth_middleware_without_session():
    """Kiểm tra nếu user chưa link account"""
    cache = InMemoryCacheBackend()
    middleware = AuthMiddleware(cache=cache)
    
    handler = AsyncMock(return_value="handled")
    event = MagicMock()
    event.from_user.id = 456
    data = {}
    
    await middleware(handler, event, data)
    assert data["app_user_id"] is None
