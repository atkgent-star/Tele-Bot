import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.services.streaming import StreamingBuffer
from aiogram.exceptions import TelegramBadRequest

@pytest.mark.asyncio
async def test_streaming_buffer_normal():
    """Kiểm tra luồng streaming bình thường (debounce 1.5s)"""
    bot = AsyncMock()
    
    # Giả lập AsyncGenerator nhả 3 cục chữ mỗi 0.6s
    async def fake_generator():
        yield "Hello"
        await asyncio.sleep(0.6)
        yield " World"
        await asyncio.sleep(0.6)
        yield "!"
        
    buffer = StreamingBuffer(
        bot=bot,
        chat_id=123,
        message_id=456,
        generator=fake_generator(),
        debounce_seconds=1.0 # Để test nhanh
    )
    
    await buffer.start()
    
    # 0s: Hello (chưa edit, đợi debounce)
    # 0.6s: Hello World (chưa đủ 1.0s, chưa edit)
    # 1.0s: Edit -> "Hello World"
    # 1.2s: Hello World! (generator xong)
    # Kết thúc buffer loop: Edit lần cuối cùng -> "Hello World!"
    
    # Gọi hàm edit_message_text ít nhất 1 lần và tối đa 2 lần (thực tế 2 lần)
    assert bot.edit_message_text.call_count >= 1
    # Lần edit cuối cùng phải là full text
    bot.edit_message_text.assert_called_with(
        chat_id=123,
        message_id=456,
        text="Hello World!",
        parse_mode="HTML"
    )

@pytest.mark.asyncio
async def test_streaming_buffer_message_not_modified():
    """Kiểm tra xử lý lỗi MessageNotModified"""
    bot = AsyncMock()
    
    # Mock bot.edit_message_text bắn lỗi nếu message not modified
    def mock_edit(*args, **kwargs):
        if kwargs.get('text') == "SameText":
            raise TelegramBadRequest(method="editMessageText", message="message is not modified")
        return AsyncMock()
        
    bot.edit_message_text.side_effect = mock_edit
    
    async def fake_generator():
        yield "SameText"
        await asyncio.sleep(1.1) # Kích hoạt lần edit 1 (sẽ raise error)
        yield "NewText" # Kích hoạt lần edit 2 (kết thúc)
        
    buffer = StreamingBuffer(
        bot=bot,
        chat_id=123,
        message_id=456,
        generator=fake_generator(),
        debounce_seconds=1.0
    )
    
    # Không được sập luồng (crash)
    await buffer.start()
    
    # Lần edit cuối cùng phải thành công (text thay đổi)
    bot.edit_message_text.assert_called_with(
        chat_id=123,
        message_id=456,
        text="SameTextNewText",
        parse_mode="HTML"
    )
