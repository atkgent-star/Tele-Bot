import asyncio
from aiogram import Dispatcher
from .registry import BotRegistry
from .cache import CacheBackend
from .interface import HostAppInterface
from .middlewares.rate_limit import RateLimitMiddleware
from .middlewares.auth import AuthMiddleware
from .middlewares.context import ContextMiddleware
from .middlewares.idempotency import IdempotencyMiddleware
from .middlewares.sanitizer import SanitizerMiddleware
from .handlers import bot_router
from .services.broadcast import BroadcastService
from .router import setup_dependencies

def setup_telegram_module(cache: CacheBackend, host_app: HostAppInterface):
    """
    Hàm khởi tạo Module. Host App PHẢI gọi hàm này lúc startup.
    - Tiêm Cache Backend (InMemory hoặc Redis)
    - Tiêm HostAppInterface (để handle logic kinh doanh)
    - Đăng ký các Middlewares và Routers vào Dispatcher
    - Kích hoạt Broadcast Worker ngầm
    """
    dp = Dispatcher()
    bot_registry = BotRegistry()
    
    # 1. Đăng ký Middlewares
    dp.message.middleware(RateLimitMiddleware(cache=cache, limit_seconds=2))
    dp.message.middleware(AuthMiddleware(cache=cache))
    dp.message.middleware(ContextMiddleware(cache=cache))
    dp.message.middleware(SanitizerMiddleware(max_length=2000))
    
    # Cho CallbackQuery (Inline Keyboard)
    dp.callback_query.middleware(IdempotencyMiddleware(cache=cache, ttl_seconds=3))
    dp.callback_query.middleware(AuthMiddleware(cache=cache))
    
    # 2. Đăng ký Router
    dp.include_router(bot_router)
    
    # 3. Khởi tạo Broadcast Service (Sử dụng Cache Queue cho P2/Redis Ready)
    broadcast_service = BroadcastService(bot_registry=bot_registry, cache=cache)
    
    # 4. Lưu trữ dependency global để dùng ở webhook handler (FastAPI)
    setup_dependencies(dp, bot_registry, broadcast_service)
    
    return dp, bot_registry, broadcast_service

async def start_telegram_workers(broadcast_service: BroadcastService, dp: Dispatcher = None, bot_registry: BotRegistry = None):
    """
    Host App BẮT BUỘC phải gọi hàm này trong sự kiện `startup` (hoặc `lifespan` của FastAPI)
    để kích hoạt vòng lặp gửi tin nhắn hàng loạt ngầm.
    Nếu TELEGRAM_MODE=polling, hàm này cũng sẽ kích hoạt vòng lặp polling.
    """
    from .config import settings
    
    tasks = [asyncio.create_task(broadcast_service.start_worker())]
    
    if settings.telegram_mode == "polling" and dp and bot_registry:
        from .polling import start_polling
        tasks.append(asyncio.create_task(start_polling(dp, bot_registry)))
        
    await asyncio.gather(*tasks)

async def stop_telegram_workers(broadcast_service: BroadcastService):
    """
    Host App gọi hàm này khi shutdown để drain queue an toàn (Graceful Shutdown).
    """
    await broadcast_service.stop_worker()
