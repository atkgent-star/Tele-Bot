"""
Webhook Router - Xử lý incoming requests từ Telegram (FastAPI)
"""
from fastapi import APIRouter, Request, Response, BackgroundTasks, Depends, HTTPException
from typing import Dict, Any, Optional
from aiogram import Dispatcher
from aiogram.types import Update
import logging

from .registry import BotRegistry
from .schemas import BroadcastPayload
from .services.broadcast import BroadcastService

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
    dp: Dispatcher = Depends(get_dp),
    registry: BotRegistry = Depends(get_registry)
):
    """
    Endpoint duy nhất cho Webhook của Telegram.
    Sử dụng path parameter {bot_token} để nhận dạng yêu cầu thuộc về Bot nào.
    """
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
    broadcast_service: BroadcastService = Depends(get_broadcast_service)
):
    """
    Host App gọi endpoint này để gửi tin nhắn (Báo cáo, Cảnh báo) cho User/Group.
    Tin nhắn sẽ được đẩy vào Queue nội bộ để gửi từ từ, tránh Rate Limit.
    """
    await broadcast_service.enqueue(payload)
    return {"status": "queued"}
