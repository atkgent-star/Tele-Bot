"""
Idempotency Middleware - Chống Double Click trên Inline Keyboard.
Đảm bảo tính Idempotency (Tính Lũy Đẳng) cho các tác vụ quan trọng (như Mua/Bán).
"""
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery
from typing import Callable, Dict, Any, Awaitable
import logging

from ..cache import CacheBackend

logger = logging.getLogger(__name__)

class IdempotencyMiddleware(BaseMiddleware):
    def __init__(self, cache: CacheBackend, ttl_seconds: int = 3):
        """
        Khóa nút bấm trong `ttl_seconds` giây. 
        Đủ lâu để Host App xử lý xong và edit lại message, xóa nút bấm đó đi.
        """
        super().__init__()
        self.cache = cache
        self.ttl_seconds = ttl_seconds

    async def __call__(
        self,
        handler: Callable[[CallbackQuery, Dict[str, Any]], Awaitable[Any]],
        event: CallbackQuery,
        data: Dict[str, Any]
    ) -> Any:
        
        # Chỉ áp dụng cho CallbackQuery (Nút bấm Inline)
        if not isinstance(event, CallbackQuery):
            return await handler(event, data)

        user_id = event.from_user.id
        msg_id = event.message.message_id if event.message else 0
        callback_data = event.data

        # Tạo khóa (Idempotency Key) duy nhất
        # Bao gồm: Ai bấm + Bấm ở tin nhắn nào + Data của nút đó là gì
        idempotency_key = f"idem:{user_id}:{msg_id}:{callback_data}"

        # Kiểm tra xem có đang bị khóa không
        is_locked = await self.cache.get(idempotency_key)
        
        if is_locked:
            logger.warning(f"Chặn hành động Double Click từ user {user_id}: {callback_data}")
            # Gọi .answer để tắt biểu tượng đồng hồ cát xoay xoay trên nút bấm Telegram
            await event.answer("Đang xử lý yêu cầu trước, vui lòng chờ...", show_alert=False)
            return None # Drop update

        # Khóa nút bấm lại
        await self.cache.set(idempotency_key, True, expire_seconds=self.ttl_seconds)

        # Cho phép đi tiếp
        return await handler(event, data)
