import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.middlewares.idempotency import IdempotencyMiddleware
from telegram_bot.cache import InMemoryCacheBackend

@pytest.mark.asyncio
async def test_idempotency_middleware_allow():
    """Kiểm tra luồng nhấn nút lần đầu tiên"""
    cache = InMemoryCacheBackend()
    middleware = IdempotencyMiddleware(cache=cache)
    
    handler = AsyncMock(return_value="handled")
    
    # Giả lập CallbackQuery
    event = MagicMock()
    event.from_user.id = 123
    event.message.message_id = 456
    event.data = "buy_apple"
    
    # Phải gọi handler
    result = await middleware(handler, event, {})
    assert result == "handled"
    handler.assert_called_once()

@pytest.mark.asyncio
async def test_idempotency_middleware_block_double_click():
    """Kiểm tra luồng nhấn đúp (double click) bị chặn"""
    cache = InMemoryCacheBackend()
    middleware = IdempotencyMiddleware(cache=cache)
    
    handler = AsyncMock(return_value="handled")
    
    event = MagicMock()
    event.from_user.id = 123
    event.message.message_id = 456
    event.data = "buy_apple"
    event.answer = AsyncMock() # Hàm answer của callback query
    
    # Lần 1: Cho phép
    await middleware(handler, event, {})
    
    # Lần 2: Bị chặn ngay lập tức
    result = await middleware(handler, event, {})
    
    # Không gọi handler thêm lần nào nữa (call_count vẫn là 1)
    assert handler.call_count == 1
    # Trả về None
    assert result is None
    # Phải trả lời Telegram bằng answer() để tắt loading xoay xoay
    event.answer.assert_called_once_with("Đang xử lý yêu cầu trước, vui lòng chờ...", show_alert=False)
