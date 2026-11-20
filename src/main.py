import asyncio
import logging
import os
from src.telegram_bot.setup import setup_telegram_module, start_telegram_workers
from src.telegram_bot.cache import InMemoryCacheBackend
from src.telegram_handler import DinhSoBotLogic


# Cấu hình log để dễ theo dõi
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

async def main():
    logger.info("🚀 Định Số (DestinyQuant) Backend đang khởi động...")
    
    # 1. Khởi tạo Database (sẽ code sau)
    logger.info("🗄️ Đang khởi tạo Database...")
    
    # 2. Khởi tạo Vanly Client (sẽ code sau)
    logger.info("📡 Đang nạp cấu hình kết nối Vanly API...")
    
    # 3. Khởi chạy Telegram Bot Module
    logger.info("🤖 Đang khởi tạo Telegram Bot...")
    cache = InMemoryCacheBackend()
    bot_logic = DinhSoBotLogic()
    dp, registry, broadcast_service = setup_telegram_module(cache, bot_logic)
    
    tokens = os.getenv("TELEGRAM_BOT_TOKENS", "").split(",")
    tokens = [t.strip() for t in tokens if t.strip()]
    
    if not tokens:
        logger.warning("⚠️ Chưa có TELEGRAM_BOT_TOKENS trong môi trường. Bot sẽ KHÔNG chạy.")
        while True:
            await asyncio.sleep(3600)
    else:
        from src.utils.security_masking import mask_token
        for token in tokens:
            await registry.register_bot(token)
            logger.info(f"Đã đăng ký Bot Token: {mask_token(token)}")
            
        # Chạy worker broadcast ngầm
        asyncio.create_task(start_telegram_workers(broadcast_service))
        
        logger.info("🤖 Telegram Bot đang lắng nghe lệnh (Polling)...")
        bots = list(registry.bots.values())
        await dp.start_polling(*bots)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Đã tắt hệ thống.")
