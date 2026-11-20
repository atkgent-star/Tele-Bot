"""
Handlers - Nơi tiếp nhận và xử lý trực tiếp các tương tác từ Telegram.
"""
from aiogram import Router
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.types import Message
import logging

from .interface import HostAppInterface
from .cache import CacheBackend
from .schemas import UnifiedDTO, MessageType
from .services.streaming import StreamingBuffer
from src.services.pnl_calculator_service import PnLCalculatorService

logger = logging.getLogger(__name__)

bot_router = Router()

@bot_router.message(Command("ds_pnl", "dspnl", "pnl", "ds-pnl"))
async def ds_pnl_command_handler(
    message: Message,
    command: CommandObject
):
    """
    Xử lý trực tiếp lệnh /ds-pnl, /ds_pnl, /dspnl, /pnl trên Telegram
    """
    raw_query = f"/ds-pnl {command.args}" if command.args else "/ds-pnl"
    report = PnLCalculatorService.process_pnl_command(raw_query)
    await message.answer(report, parse_mode="HTML")

@bot_router.message(CommandStart(deep_link=True))
async def start_command_handler(
    message: Message, 
    command: CommandObject,
    host_app: HostAppInterface,
    cache: CacheBackend
):
    """
    Xử lý Deep Linking khi User bấm vào nút Link trên Web (VD: t.me/Bot?start=UUID)
    """
    uuid_payload = command.args
    telegram_id = message.from_user.id
    
    # Gọi Host App để verify UUID
    try:
        result = await host_app.on_account_link(telegram_id, uuid_payload)
        
        if result.success:
            # Lưu app_user_id vào session cache
            await cache.set(f"session:{telegram_id}", uuid_payload)
            text = f"✅ Liên kết thành công! Chào mừng <b>{result.user_name}</b>.\n💰 Số dư: {result.balance}"
        else:
            text = f"❌ Liên kết thất bại: {result.error_message}"
            
        await message.answer(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Lỗi khi xử lý deep link: {e}")
        await message.answer("⚠️ Hệ thống đang bận. Vui lòng thử lại sau.")

@bot_router.message()
async def general_message_handler(
    message: Message,
    host_app: HostAppInterface,
    app_user_id: str = None,
    thread_context: dict = None,
    reply_to_message_id: int = None,
    clean_text: str = None
):
    """
    Handler bắt mọi tin nhắn text thông thường và chuyển thành UnifiedDTO cho Host App.
    """
    # Fix XSS Bug: Nếu clean_text = "", không được fallback về message.text
    final_text = clean_text if clean_text is not None else message.text
    if not final_text:
        return # Tạm thời chỉ hỗ trợ Text, Media sẽ làm ở phase sau
        
    # 1. Đóng gói DTO
    dto = UnifiedDTO(
        bot_token=message.bot.token,
        telegram_id=message.from_user.id,
        chat_id=message.chat.id,
        message_id=message.message_id,
        message_type=MessageType.TEXT,
        text=final_text,
        app_user_id=app_user_id,
        thread_context=thread_context,
        reply_to_message_id=reply_to_message_id,
        username=message.from_user.username,
        first_name=message.from_user.first_name
    )
    
    # 2. Báo cho Telegram biết Bot đang gõ chữ
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")
    
    # 3. Gửi tin nhắn rỗng làm Placeholder
    placeholder = await message.answer("⏳ Đang suy nghĩ...", parse_mode="HTML")
    
    # 4. Kích hoạt Streaming Buffer
    generator = await host_app.on_message(dto)
    
    buffer = StreamingBuffer(
        bot=message.bot,
        chat_id=placeholder.chat.id,
        message_id=placeholder.message_id,
        generator=generator,
        debounce_seconds=1.5
    )
    
    await buffer.start()
