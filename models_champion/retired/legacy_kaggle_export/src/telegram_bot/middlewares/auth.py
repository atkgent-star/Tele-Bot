"""
Auth Middleware - Tự động load Session của User (app_user_id) nếu họ đã liên kết.
"""
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from typing import Callable, Dict, Any, Awaitable, Union

from ..cache import CacheBackend

class AuthMiddleware(BaseMiddleware):
    """
    Kiểm tra xem User (Telegram ID) đã liên kết tài khoản với Host App chưa.
    Nếu có, nhúng `app_user_id` vào kwargs `data` để các bước tiếp theo xử lý.
    """
    def __init__(self, cache: CacheBackend):
        super().__init__()
        self.cache = cache

    async def __call__(
        self,
        handler: Callable[[Union[Message, CallbackQuery], Dict[str, Any]], Awaitable[Any]],
        event: Union[Message, CallbackQuery],
        data: Dict[str, Any]
    ) -> Any:
        # 1. Trích xuất Telegram ID
        telegram_id = None
        if hasattr(event, "from_user") and event.from_user:
            telegram_id = event.from_user.id

        # 2. Tìm kiếm Session trong Cache
        app_user_id = None
        if telegram_id:
            key = f"session:{telegram_id}"
            app_user_id = await self.cache.get(key)
            
        # 3. Tiêm vào context data
        data["app_user_id"] = app_user_id
        
        # 4. Tiếp tục chuỗi middleware/handler
        return await handler(event, data)
