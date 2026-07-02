"""
Broadcast Service - Quản lý việc gửi tin nhắn hàng loạt (Queue + Rate Limit).
"""
import asyncio
import logging
from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

from ..schemas import BroadcastPayload, MessageType
from ..registry import BotRegistry
from ..cache import CacheBackend

logger = logging.getLogger(__name__)

class BroadcastService:
    def __init__(self, bot_registry: BotRegistry, cache: CacheBackend, rate_limit_per_second: int = 25):
        """
        Khởi tạo Broadcast Service.
        Telegram giới hạn: 
        - 30 tin / giây cho toàn bot.
        - 1 tin / giây / user.
        - 20 tin / phút / group.
        Nên mặc định cấu hình 25 tin / giây để an toàn.
        """
        self.bot_registry = bot_registry
        self.cache = cache
        self.queue_name = "telegram:broadcast_queue"
        self.rate_limit_per_second = rate_limit_per_second
        self.sleep_interval = 1.0 / rate_limit_per_second

    async def enqueue(self, payload: BroadcastPayload):
        """Đẩy tin nhắn vào hàng đợi"""
        await self.cache.push_queue(self.queue_name, payload.model_dump_json())
        logger.debug(f"Đã đưa tin nhắn gửi đến chat {payload.chat_id} vào Queue.")

    async def start_worker(self):
        """Vòng lặp ngầm: Rút tin từ Queue và gửi đi"""
        logger.info("Khởi động Broadcast Worker...")
        while True:
            try:
                # Chờ tối đa 1s để lấy tin nhắn ra (để có thể check shutdown signal)
                item = await self.cache.pop_queue(self.queue_name, timeout=1.0)
                
                if item:
                    payload = BroadcastPayload.model_validate_json(item)
                    # Cố gắng gửi tin, nếu dính rate limit thì retry
                    await self._process_with_retry(payload)
                    
                    # Ngủ một khoảng nhỏ để đảm bảo không vượt quá rate limit (25 msg/s)
                    await asyncio.sleep(self.sleep_interval)
                
            except asyncio.CancelledError:
                logger.info("Broadcast Worker đã bị hủy.")
                break
            except Exception as e:
                logger.error(f"Lỗi không xác định trong Broadcast Worker: {e}")

    async def stop_worker(self):
        """Graceful shutdown cho Broadcast Worker"""
        pending = await self.cache.qsize(self.queue_name)
        if pending > 0:
            logger.info(f"Đang chờ {pending} tin nhắn trong queue xử lý xong (Graceful Shutdown)...")
            import time
            start_time = time.time()
            
            while await self.cache.qsize(self.queue_name) > 0:
                if time.time() - start_time > 10.0:
                    logger.warning("Timeout 10s khi chờ drain queue. Shutdown 강 chế.")
                    break
                await asyncio.sleep(0.5)
                
            if await self.cache.qsize(self.queue_name) == 0:
                logger.info("Tất cả tin nhắn đã được gửi an toàn.")
        else:
            logger.info("Broadcast queue đã rỗng. Shutdown an toàn.")
                
    async def _process_with_retry(self, payload: BroadcastPayload, max_retries: int = 3):
        """Thực thi gửi và xử lý Backoff khi bị Telegram chặn 429."""
        bot = self.bot_registry.get_bot(payload.bot_token)
        if not bot:
            logger.error(f"Không tìm thấy Bot với token: {payload.bot_token[:10]}...")
            return

        for attempt in range(max_retries):
            try:
                if payload.message_type == MessageType.TEXT:
                    await bot.send_message(
                        chat_id=payload.chat_id, 
                        text=payload.text, 
                        parse_mode="HTML"
                    )
                elif payload.message_type == MessageType.PHOTO:
                    await bot.send_photo(
                        chat_id=payload.chat_id, 
                        photo=payload.media_url, 
                        caption=payload.text, 
                        parse_mode="HTML"
                    )
                # Có thể mở rộng thêm DOCUMENT, VIDEO...
                
                # Thành công thì thoát loop
                return 
                
            except TelegramRetryAfter as e:
                wait_time = e.retry_after
                logger.warning(f"Bị Rate Limit (429)! Chờ {wait_time}s rồi thử lại... (Lần {attempt+1}/{max_retries})")
                await asyncio.sleep(wait_time)
                
            except TelegramBadRequest as e:
                logger.error(f"Lỗi BadRequest khi gửi tin đến {payload.chat_id}: {e}")
                break # Lỗi cú pháp/ID sai, không cần retry
                
            except Exception as e:
                logger.error(f"Lỗi khi broadcast đến {payload.chat_id}: {e}")
                await asyncio.sleep(1) # Lỗi mạng, đợi 1s rồi thử lại
                
        logger.error(f"Thất bại gửi tin đến {payload.chat_id} sau {max_retries} lần thử.")
