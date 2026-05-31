import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.services.broadcast import BroadcastService
from telegram_bot.schemas import BroadcastPayload, MessageType
from aiogram.exceptions import TelegramRetryAfter

@pytest.mark.asyncio
async def test_broadcast_worker_normal():
    """Kiểm tra worker gửi tin bình thường"""
    bot_registry = AsyncMock()
    bot = AsyncMock()
    bot_registry.get_bot.return_value = bot
    
    # Giới hạn rất thấp để test chạy nhanh
    service = BroadcastService(bot_registry, rate_limit_per_second=10)
    
    # Đẩy 2 tin nhắn vào Queue
    payload1 = BroadcastPayload(bot_token="token1", chat_id=1, text="Test 1", message_type=MessageType.TEXT)
    payload2 = BroadcastPayload(bot_token="token1", chat_id=2, text="Test 2", message_type=MessageType.TEXT)
    
    await service.enqueue(payload1)
    await service.enqueue(payload2)
    
    # Bật worker ngầm
    worker_task = asyncio.create_task(service.start_worker())
    
    # Đợi 1 chút cho worker xử lý hết queue (2 tin)
    await asyncio.sleep(0.1)
    
    # Hủy worker
    worker_task.cancel()
    
    # Khẳng định bot.send_message đã được gọi 2 lần
    assert bot.send_message.call_count == 2

@pytest.mark.asyncio
async def test_broadcast_worker_retry_after():
    """Kiểm tra xử lý lỗi 429 Too Many Requests"""
    bot_registry = AsyncMock()
    bot = AsyncMock()
    bot_registry.get_bot.return_value = bot
    
    # Lần 1: Bắn lỗi TelegramRetryAfter (bắt đợi 1 giây)
    # Lần 2: Gửi thành công
    bot.send_message.side_effect = [
        TelegramRetryAfter(method="sendMessage", message="Too many requests", retry_after=1),
        AsyncMock()
    ]
    
    service = BroadcastService(bot_registry, rate_limit_per_second=10)
    payload = BroadcastPayload(bot_token="token1", chat_id=1, text="Test", message_type=MessageType.TEXT)
    
    await service.enqueue(payload)
    
    worker_task = asyncio.create_task(service.start_worker())
    
    # Chờ 1.5 giây để nó backoff 1 giây xong chạy lại lần 2
    await asyncio.sleep(1.5)
    worker_task.cancel()
    
    # Lần 1 thất bại, lần 2 thành công -> tổng gọi 2 lần
    assert bot.send_message.call_count == 2
