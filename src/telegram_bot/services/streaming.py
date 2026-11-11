"""
Streaming Service - Quản lý việc gửi tin nhắn theo từng phần (Streaming / Typewriter effect)
"""
import asyncio
import time
import re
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
        self._reply_markup: dict = None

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
            markup = None
            if self._reply_markup:
                try:
                    from aiogram.types import InlineKeyboardMarkup
                    markup = InlineKeyboardMarkup.model_validate(self._reply_markup)
                except Exception as e:
                    logger.debug(f"Error parsing inline keyboard: {e}")

            kwargs = {
                "chat_id": self.chat_id,
                "message_id": self.message_id,
                "text": self._buffer,
                "parse_mode": "HTML"
            }
            if markup is not None:
                kwargs["reply_markup"] = markup

            await self.bot.edit_message_text(**kwargs)
            self._last_sent = self._buffer
            self._last_edit_time = time.time()
        except TelegramBadRequest as e:
            # Xử lý lỗi phổ biến: "message is not modified"
            if "message is not modified" in str(e):
                logger.debug(f"Message not modified for chat {self.chat_id}")
            else:
                logger.warning(f"Telegram edit_message_text không thành công ({e}). Thử edit lại dạng Plain Text...")
                # 1. Thử edit lại chính placeholder hiện tại dưới dạng plain text thay vì tạo tin nhắn mới (chống đúp tin)
                try:
                    plain_text = re.sub(r'<[^>]+>', '', self._buffer)
                    await self.bot.edit_message_text(
                        chat_id=self.chat_id,
                        message_id=self.message_id,
                        text=plain_text,
                        parse_mode=None
                    )
                    self._last_sent = self._buffer
                    self._last_edit_time = time.time()
                    return
                except Exception as retry_edit_err:
                    logger.warning(f"Edit plain text thất bại: {retry_edit_err}. Fallback sang gửi tin nhắn mới...")

                try:
                    await self.bot.send_message(
                        chat_id=self.chat_id,
                        text=self._buffer,
                        parse_mode="HTML"
                    )
                    self._last_sent = self._buffer
                    self._last_edit_time = time.time()
                except Exception as send_err:
                    logger.warning(f"Gửi HTML mới thất bại: {send_err}. Thử lại dạng Plain Text...")
                    try:
                        await self.bot.send_message(
                            chat_id=self.chat_id,
                            text=re.sub(r'<[^>]+>', '', self._buffer),
                            parse_mode=None
                        )
                        self._last_sent = self._buffer
                        self._last_edit_time = time.time()
                    except Exception as final_err:
                        logger.error(f"Lỗi gửi tin nhắn cuối cùng: {final_err}")
        except Exception as e:
            logger.error(f"Error during stream edit: {e}")

    async def start(self):
        """Bắt đầu hút data từ generator và kích hoạt flush loop."""
        # Khởi chạy vòng lặp xả buffer ngầm
        flush_task = asyncio.create_task(self._flush_loop())
        
        try:
            async for chunk in self.generator:
                if isinstance(chunk, dict):
                    self._buffer += str(chunk.get("answer", ""))
                    if "reply_markup" in chunk and chunk["reply_markup"]:
                        self._reply_markup = chunk["reply_markup"]
                elif isinstance(chunk, str):
                    self._buffer += chunk
                
        except Exception as e:
            logger.error(f"Generator error: {e}")
            self._buffer += "\n\n<i>[Đã xảy ra lỗi khi tạo câu trả lời]</i>"
        finally:
            self._is_completed = True
            flush_task.cancel() # Tắt vòng lặp
            
            # Gửi nốt phần còn lại lần cuối cùng (force=True)
            await self._edit_message(force=True)
