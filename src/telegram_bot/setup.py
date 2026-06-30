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

dp = Dispatcher()
bot_registry = BotRegistry()

_setup_done = False

def setup_telegram_module(cache: CacheBackend, host_app: HostAppInterface):
    """
    Hàm khởi tạo Module. Host App PHẢI gọi hàm này lúc startup.
    - Tiêm Cache Backend (InMemory hoặc Redis)
    - Tiêm HostAppInterface (để handle logic kinh doanh)
    - Đăng ký các Middlewares và Routers vào Dispatcher
    - Kích hoạt Broadcast Worker ngầm
    """
    global _setup_done
    if _setup_done:
        broadcast_service = BroadcastService(bot_registry=bot_registry)
        setup_dependencies(dp, bot_registry, broadcast_service)
        return dp, bot_registry, broadcast_service
        
    _setup_done = True
    # 1. Đăng ký Middlewares
    dp.message.middleware(RateLimitMiddleware(cache=cache, limit_seconds=2))
    dp.message.middleware(AuthMiddleware(cache=cache))
    dp.message.middleware(ContextMiddleware(cache=cache))
    dp.message.middleware(SanitizerMiddleware(max_length=2000))
    
    # Cho CallbackQuery (Inline Keyboard)
    dp.callback_query.middleware(IdempotencyMiddleware(cache=cache, ttl_seconds=3))
    dp.callback_query.middleware(AuthMiddleware(cache=cache))
    
    # 2. Đăng ký Router
    if hasattr(bot_router, "_parent_router"):
        bot_router._parent_router = None
    dp.include_router(bot_router)
    
    # 3. Khởi tạo Broadcast Service
    broadcast_service = BroadcastService(bot_registry=bot_registry)
    
    # 4. Lưu trữ dependency global để dùng ở webhook handler (FastAPI)
    setup_dependencies(dp, bot_registry, broadcast_service)
    
    return dp, bot_registry, broadcast_service

async def start_telegram_workers(broadcast_service: BroadcastService):
    """
    Host App BẮT BUỘC phải gọi hàm này trong sự kiện `startup` (hoặc `lifespan` của FastAPI)
    để kích hoạt vòng lặp gửi tin nhắn hàng loạt ngầm.
    VD: 
    @app.on_event("startup")
    async def startup():
        asyncio.create_task(start_telegram_workers(broadcast_service))
    """
    await broadcast_service.start_worker()
