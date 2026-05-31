"""
Context Middleware - Xử lý ngữ cảnh (Thread Context) của cuộc hội thoại.
"""
from aiogram import BaseMiddleware
from aiogram.types import Message
from typing import Callable, Dict, Any, Awaitable

from ..cache import CacheBackend

class ContextMiddleware(BaseMiddleware):
    """
    Trích xuất `reply_to_message_id` và tải ngữ cảnh cuộc chat từ Cache.
    Giúp Bot nhớ được user đang trả lời cho luồng nào (Thread memory).
    """
    def __init__(self, cache: CacheBackend):
        super().__init__()
        self.cache = cache

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        
        reply_id = None
        thread_context = None

        # Chỉ áp dụng cho Message (text, photo, etc)
        if isinstance(event, Message) and event.reply_to_message:
            reply_id = event.reply_to_message.message_id
            # Tìm Context trong Cache dựa trên message_id của tin nhắn BOT đã gửi trước đó
            key = f"context:{reply_id}"
            thread_context = await self.cache.get(key)
            
        data["reply_to_message_id"] = reply_id
        data["thread_context"] = thread_context
        
        return await handler(event, data)
