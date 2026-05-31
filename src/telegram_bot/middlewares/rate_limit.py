"""
Rate Limit Middleware - Chống spam cơ bản dựa trên thời gian giữa các tin nhắn.
"""
from aiogram import BaseMiddleware
from aiogram.types import Message
from typing import Callable, Dict, Any, Awaitable
import time

from ..cache import CacheBackend

class RateLimitMiddleware(BaseMiddleware):
    def __init__(self, cache: CacheBackend, limit_seconds: int = 2):
        super().__init__()
        self.cache = cache
        self.limit_seconds = limit_seconds

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        # Nếu không có thông tin user, bỏ qua rate limit
        if not event.from_user:
            return await handler(event, data)

        user_id = event.from_user.id
        key = f"rate_limit:{user_id}"
        
        # Kiểm tra xem user có bị block tạm thời do spam không
        last_time = await self.cache.get(key)
        
        current_time = time.time()
        
        if last_time and (current_time - last_time) < self.limit_seconds:
            # Gửi thông báo chặn (chỉ gọi `answer` nếu event là Message)
            if hasattr(event, "answer"):
                await event.answer("Bạn gửi tin nhắn quá nhanh. Vui lòng chậm lại!")
            return None # Drop update

        # Cho phép đi tiếp và cập nhật thời gian
        # Set expire time = limit_seconds để tự động dọn dẹp cache
        await self.cache.set(key, current_time, expire_seconds=self.limit_seconds)
        
        return await handler(event, data)
