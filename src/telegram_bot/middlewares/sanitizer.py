"""
Sanitizer Middleware - Lọc ký tự độc hại và cắt ngắn Text quá dài.
Giảm thiểu rủi ro Prompt Injection khi Host App chuyển text cho LLM.
"""
import re
from aiogram import BaseMiddleware
from aiogram.types import Message
from typing import Callable, Dict, Any, Awaitable
import logging

logger = logging.getLogger(__name__)

class SanitizerMiddleware(BaseMiddleware):
    def __init__(self, max_length: int = 2000):
        """
        max_length: Giới hạn độ dài tối đa của tin nhắn để chống spam token LLM.
        Telegram cho phép tối đa 4096 ký tự/tin nhắn, nhưng ta ép 2000 là đủ.
        """
        super().__init__()
        self.max_length = max_length
        # Regex loại bỏ tất cả các thẻ HTML
        self.html_tag_pattern = re.compile(r'<[^>]+>')

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        
        # Chỉ áp dụng cho Message có text
        if isinstance(event, Message) and event.text:
            original_text = event.text
            
            # 1. Lọc HTML Tags
            clean_text = self.html_tag_pattern.sub('', original_text)
            
            # 2. Cắt ngắn nếu quá dài
            if len(clean_text) > self.max_length:
                logger.warning(f"Cắt ngắn tin nhắn từ User {event.from_user.id} vì vượt quá {self.max_length} ký tự.")
                clean_text = clean_text[:self.max_length]
                
            # Cập nhật lại text vào sự kiện
            # (Lưu ý: event.text là property read-only trong một số version, 
            # nhưng trong context test/aiogram thì có thể bị mutate. Cách chuẩn nhất là tiêm vào data)
            # Tuy nhiên, để tiện cho handler, ta tiêm bản sạch vào data
            data["clean_text"] = clean_text.strip()
            
            # Ghi đè khéo léo để handler tự nhiên nhận được (Dù là read_only nhưng Python cho phép setattr)
            try:
                event.text = clean_text.strip()
            except AttributeError:
                pass # Bỏ qua nếu Pydantic/Aiogram khóa strict

        return await handler(event, data)
