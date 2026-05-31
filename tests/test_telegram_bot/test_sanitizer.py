import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.middlewares.sanitizer import SanitizerMiddleware

@pytest.mark.asyncio
async def test_sanitizer_middleware_basic():
    """Kiểm tra loại bỏ ký tự nguy hiểm"""
    middleware = SanitizerMiddleware(max_length=50)
    handler = AsyncMock(return_value="handled")
    
    event = MagicMock()
    # Chứa thẻ HTML nguy hiểm và dài
    event.text = "<script>alert('hack');</script> Hello World!"
    
    await middleware(handler, event, {})
    
    # Phải lọc thẻ script
    assert event.text == "alert('hack'); Hello World!"

@pytest.mark.asyncio
async def test_sanitizer_middleware_length():
    """Kiểm tra cắt ngắn văn bản quá dài"""
    middleware = SanitizerMiddleware(max_length=10)
    handler = AsyncMock(return_value="handled")
    
    event = MagicMock()
    event.text = "123456789012345"
    
    await middleware(handler, event, {})
    
    # Phải bị cắt còn 10 ký tự
    assert event.text == "1234567890"

@pytest.mark.asyncio
async def test_sanitizer_middleware_no_text():
    """Kiểm tra với tin nhắn không có text (ảnh, sticker)"""
    middleware = SanitizerMiddleware()
    handler = AsyncMock(return_value="handled")
    
    event = MagicMock()
    event.text = None
    
    await middleware(handler, event, {})
    
    assert event.text is None
