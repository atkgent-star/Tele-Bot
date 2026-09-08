"""
Streaming Service - Quản lý việc gửi tin nhắn theo từng phần (Streaming / Typewriter effect)
"""
import asyncio
import time
from typing import AsyncGenerator
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
import logging

logger = logging.getLogger(__name__)

class StreamingBuffer:
    """
    Tích lũy các phần text từ AsyncGenerator và gọi API edit_message_text 
    có kiểm soát (debounce) để tránh bị rate limit (429) từ Telegram.
    """
    def __init__(
        self, 
        bot: Bot, 
        chat_id: int, 
        message_id: int, 
        generator: AsyncGenerator[str, None],
        debounce_seconds: float = 1.5
    ):
        self.bot = bot
        self.chat_id = chat_id
        self.message_id = message_id
        self.generator = generator
        self.debounce_seconds = debounce_seconds
        
        self._buffer: str = ""
        self._last_sent: str = ""
        self._last_edit_time: float = 0
        self._is_completed: bool = False

    async def _flush_loop(self):
        """Vòng lặp ngầm chạy định kỳ để đẩy buffer lên Telegram."""
        while not self._is_completed:
            await asyncio.sleep(self.debounce_seconds)
            await self._edit_message()
            
    async def _edit_message(self, force: bool = False):
        """Thực thi gọi API edit."""
        if not self._buffer:
            return
            
        if self._buffer == self._last_sent:
            return # Không có gì mới
            
        current_time = time.time()
        # Nếu chưa đủ thời gian debounce và không bắt buộc (force) thì bỏ qua
        if not force and (current_time - self._last_edit_time) < self.debounce_seconds:
            return

        try:
            await self.bot.edit_message_text(
                chat_id=self.chat_id,
                message_id=self.message_id,
                text=self._buffer,
                parse_mode="HTML"
            )
            self._last_sent = self._buffer
            self._last_edit_time = time.time()
        except TelegramBadRequest as e:
            # Xử lý lỗi phổ biến: "message is not modified"
            if "message is not modified" in str(e):
                logger.debug(f"Message not modified for chat {self.chat_id}")
            else:
                logger.error(f"Telegram BadRequest during stream: {e}")
        except Exception as e:
            logger.error(f"Error during stream edit: {e}")

    async def start(self):
        """Bắt đầu hút data từ generator và kích hoạt flush loop."""
        # Khởi chạy vòng lặp xả buffer ngầm
        flush_task = asyncio.create_task(self._flush_loop())
        
        try:
            async for chunk in self.generator:
                self._buffer += chunk
                
        except Exception as e:
            logger.error(f"Generator error: {e}")
            self._buffer += "\n\n<i>[Đã xảy ra lỗi khi tạo câu trả lời]</i>"
        finally:
            self._is_completed = True
            flush_task.cancel() # Tắt vòng lặp
            
            # Gửi nốt phần còn lại lần cuối cùng (force=True)
            await self._edit_message(force=True)
