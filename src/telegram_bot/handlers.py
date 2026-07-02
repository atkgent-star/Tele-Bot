"""
Handlers - Nơi tiếp nhận và xử lý trực tiếp các tương tác từ Telegram.
"""
from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import Message, CallbackQuery
import logging

from .interface import HostAppInterface
from .cache import CacheBackend
from .schemas import UnifiedDTO, MessageType
from .services.streaming import StreamingBuffer
from .services.circuit_breaker import host_app_breaker

logger = logging.getLogger(__name__)

bot_router = Router()

@bot_router.message(CommandStart(deep_link=True))
async def start_command_handler(
    message: Message, 
    command: CommandObject,
    host_app: HostAppInterface,
    cache: CacheBackend,
    **kwargs
):
    """
    Xử lý Deep Linking khi User bấm vào nút Link trên Web (VD: t.me/Bot?start=UUID)
    """
    uuid_payload = command.args
    telegram_id = message.from_user.id
    
    # Gọi Host App qua Circuit Breaker
    try:
        result = await host_app_breaker.call(host_app.on_account_link, telegram_id, uuid_payload)
        
        if result.success:
            # Lưu app_user_id vào session cache
            await cache.set(f"session:{telegram_id}", uuid_payload)
            text = f"✅ Liên kết thành công! Chào mừng <b>{result.user_name}</b>.\n💰 Số dư: {result.balance}"
        else:
            text = f"❌ Liên kết thất bại: {result.error_message}"
            
        await message.answer(text, parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Lỗi khi xử lý deep link: {e}")
        await message.answer("⚠️ Hệ thống đang quá tải. Vui lòng thử lại sau.", parse_mode="HTML")

@bot_router.message()
async def general_message_handler(
    message: Message,
    host_app: HostAppInterface,
    app_user_id: str = None,
    thread_context: dict = None,
    reply_to_message_id: int = None,
    clean_text: str = None,
    **kwargs
):
    """
    Handler bắt mọi tin nhắn text thông thường và chuyển thành UnifiedDTO cho Host App.
    """
    # Fix XSS Bug: Nếu clean_text = "", không được fallback về message.text
    final_text = clean_text if clean_text is not None else message.text
    if not final_text:
        return # Tạm thời chỉ hỗ trợ Text, Media sẽ làm ở phase sau
        
    # Phân giải Command (US-002)
    parsed_command = None
    parsed_args = []
    if final_text.startswith('/'):
        parts = final_text.split()
        parsed_command = parts[0]
        parsed_args = parts[1:]
        
    # 1. Đóng gói DTO
    dto = UnifiedDTO(
        bot_token=message.bot.token,
        telegram_id=message.from_user.id,
        chat_id=message.chat.id,
        message_id=message.message_id,
        message_type=MessageType.COMMAND if parsed_command else MessageType.TEXT,
        text=final_text,
        command=parsed_command,
        args=parsed_args,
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
    
    # 4. Kích hoạt Streaming Buffer qua Circuit Breaker
    try:
        generator = await host_app_breaker.call(host_app.on_message, dto)
        
        buffer = StreamingBuffer(
            bot=message.bot,
            chat_id=placeholder.chat.id,
            message_id=placeholder.message_id,
            generator=generator,
            debounce_seconds=1.5
        )
        
        await buffer.start()
    except Exception as e:
        logger.error(f"Host App on_message error: {e}")
        await placeholder.edit_text("⚠️ Hệ thống AI đang quá tải, vui lòng thử lại sau.", parse_mode="HTML")

@bot_router.callback_query()
async def general_callback_handler(
    callback_query: CallbackQuery,
    host_app: HostAppInterface,
    app_user_id: str = None,
    thread_context: dict = None,
    **kwargs
):
    """
    Handler bắt mọi sự kiện click vào Inline Keyboard.
    """
    # 1. Đóng gói DTO
    dto = UnifiedDTO(
        bot_token=callback_query.bot.token,
        telegram_id=callback_query.from_user.id,
        chat_id=callback_query.message.chat.id,
        message_id=callback_query.message.message_id,
        message_type=MessageType.CALLBACK,
        callback_data=callback_query.data,
        app_user_id=app_user_id,
        thread_context=thread_context,
        username=callback_query.from_user.username,
        first_name=callback_query.from_user.first_name
    )
    
    # 2. Gọi Host App qua Circuit Breaker
    try:
        response_text = await host_app_breaker.call(host_app.on_callback, dto)
        # 3. Trả lời callback query (hiển thị pop-up hoặc tắt loading)
        await callback_query.answer(text=response_text if response_text else None, show_alert=bool(response_text))
    except Exception as e:
        logger.error(f"Lỗi khi xử lý CallbackQuery: {e}")
        await callback_query.answer(text="⚠️ Đã có lỗi xảy ra hoặc hệ thống đang quá tải.", show_alert=True)

@bot_router.message(F.photo | F.document | F.video | F.audio)
async def general_media_handler(
    message: Message,
    host_app: HostAppInterface,
    app_user_id: str = None,
    **kwargs
):
    """
    Xử lý khi User gửi file đính kèm (Ảnh, Tài liệu, Video)
    Và chuyển giao file_bytes cho Host App qua hàm on_media.
    """
    if message.photo:
        file_id = message.photo[-1].file_id # Lấy ảnh chất lượng cao nhất
        mime_type = "image/jpeg"
    elif message.document:
        file_id = message.document.file_id
        mime_type = message.document.mime_type or "application/octet-stream"
    elif message.video:
        file_id = message.video.file_id
        mime_type = message.video.mime_type or "video/mp4"
    elif message.audio:
        file_id = message.audio.file_id
        mime_type = message.audio.mime_type or "audio/mpeg"
    else:
        return
        
    # Gửi hành động đang tải
    await message.bot.send_chat_action(chat_id=message.chat.id, action="upload_document")
    placeholder = await message.answer("📥 Đang tải file xuống hệ thống AI...", parse_mode="HTML")
    
    try:
        # 1. Tải file về RAM (BytesIO)
        import io
        file_io = io.BytesIO()
        await message.bot.download(file=file_id, destination=file_io)
        file_bytes = file_io.getvalue()
        caption = message.caption or ""
        
        # 2. Gọi Host App qua Circuit Breaker
        response_text = await host_app_breaker.call(
            host_app.on_media, 
            telegram_id=message.from_user.id, 
            file_bytes=file_bytes, 
            mime_type=mime_type, 
            caption=caption
        )
        
        # 3. Trả lời user
        await placeholder.edit_text(response_text if response_text else "✅ Đã xử lý file thành công.", parse_mode="HTML")
        
    except Exception as e:
        logger.error(f"Lỗi xử lý file media: {e}")
        await placeholder.edit_text("⚠️ Có lỗi xảy ra khi tải hoặc xử lý file.", parse_mode="HTML")
