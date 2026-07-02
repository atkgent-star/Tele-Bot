import asyncio
import logging
from aiogram import Dispatcher
from .registry import BotRegistry
from .config import settings

logger = logging.getLogger(__name__)

async def start_polling(dp: Dispatcher, registry: BotRegistry):
    """
    Khởi chạy polling cho tất cả các bot đã đăng ký.
    Chỉ dùng trong môi trường Local Dev.
    """
    if settings.telegram_mode != "polling":
        return
        
    logger.info("Khởi động chế độ Polling (Local Dev)...")
    tokens = settings.get_token_list()
    if not tokens:
        logger.warning("Không có bot token nào để chạy polling.")
        return
        
    tasks = []
    for token in tokens:
        bot = registry.get_bot(token)
        if bot:
            tasks.append(dp.start_polling(bot))
            logger.info(f"Bot {token[:10]}... đang chạy Polling.")
        
    if tasks:
        await asyncio.gather(*tasks)
