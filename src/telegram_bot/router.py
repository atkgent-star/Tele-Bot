"""
Webhook Router - Xử lý incoming requests từ Telegram (FastAPI)
"""
from fastapi import APIRouter, Request, Response, BackgroundTasks, Depends, HTTPException, Header
from typing import Dict, Any, Optional
from aiogram import Dispatcher
from aiogram.types import Update
import logging

from .registry import BotRegistry
from .schemas import BroadcastPayload
from .services.broadcast import BroadcastService
from .config import settings

logger = logging.getLogger(__name__)

# --- DI Container (FastAPI Dependency Injection) ---
_dp: Dispatcher = None
_bot_registry: BotRegistry = None
_broadcast_service: BroadcastService = None

def setup_dependencies(dp: Dispatcher, registry: BotRegistry, broadcast_service: BroadcastService):
    global _dp, _bot_registry, _broadcast_service
    _dp = dp
    _bot_registry = registry
    _broadcast_service = broadcast_service

def get_dp() -> Dispatcher:
    return _dp

def get_registry() -> BotRegistry:
    return _bot_registry
    
def get_broadcast_service() -> BroadcastService:
    return _broadcast_service
# --------------------------------------------------

router = APIRouter(prefix="/api/v1/telegram", tags=["Telegram"])

async def process_update(dp: Dispatcher, bot: Any, update: Update):
    """Xử lý update ở background để không block webhook."""
    try:
        await dp.feed_update(bot, update)
    except Exception as e:
        logger.error(f"Lỗi khi xử lý Update: {e}")

@router.post("/{bot_token}/webhook")
async def webhook_handler(
    bot_token: str, 
    request: Request, 
    background_tasks: BackgroundTasks,
    x_telegram_bot_api_secret_token: Optional[str] = Header(None),
    dp: Dispatcher = Depends(get_dp),
    registry: BotRegistry = Depends(get_registry)
):
    """
    Endpoint duy nhất cho Webhook của Telegram.
    Sử dụng path parameter {bot_token} để nhận dạng yêu cầu thuộc về Bot nào.
    """
    # [Security] Verify Webhook Secret Token
    if settings.telegram_webhook_secret:
        if x_telegram_bot_api_secret_token != settings.telegram_webhook_secret:
            logger.warning(f"Unauthorized webhook access attempt for bot {bot_token}")
            raise HTTPException(status_code=401, detail="Unauthorized: Invalid Secret Token")

    bot = registry.get_bot(bot_token)
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    try:
        update_data = await request.json()
        update = Update(**update_data)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    
    # Đẩy tác vụ xử lý Update vào background để trả về HTTP 200 OK ngay lập tức (tránh timeout)
    background_tasks.add_task(process_update, dp, bot, update)
    
    return Response(content="OK", status_code=200)

@router.post("/broadcast")
async def broadcast_endpoint(
    payload: BroadcastPayload,
    x_api_key: Optional[str] = Header(None),
    broadcast_service: BroadcastService = Depends(get_broadcast_service)
):
    """
    Host App gọi endpoint này để gửi tin nhắn (Báo cáo, Cảnh báo) cho User/Group.
    Tin nhắn sẽ được đẩy vào Queue nội bộ để gửi từ từ, tránh Rate Limit.
    """
    # [Security] Verify Broadcast API Key
    if settings.telegram_broadcast_api_key:
        if x_api_key != settings.telegram_broadcast_api_key:
            raise HTTPException(status_code=401, detail="Unauthorized: Invalid X-API-Key")

    targets = payload.target if isinstance(payload.target, list) else [payload.target]
    
    for target_id in targets:
        # Clone payload để gán chat_id riêng lẻ cho worker
        internal_payload = payload.model_copy()
        internal_payload.chat_id = str(target_id)
        internal_payload.text = payload.message
        await broadcast_service.enqueue(internal_payload)
        
    return {"status": "queued", "count": len(targets)}

@router.get("/health")
async def health_check(
    registry: BotRegistry = Depends(get_registry),
    broadcast_service: BroadcastService = Depends(get_broadcast_service)
):
    """
    Health check endpoint (GAP-4).
    Trả về trạng thái của module, số lượng bot và độ dài hàng đợi broadcast.
    """
    queue_depth = await broadcast_service.cache.qsize(broadcast_service.queue_name)
    return {
        "status": "healthy",
        "registered_bots": len(registry._bots),
        "broadcast_queue_depth": queue_depth,
        "mode": settings.telegram_mode
    }
