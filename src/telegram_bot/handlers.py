"""
Handlers - Nơi tiếp nhận và xử lý trực tiếp các tương tác từ Telegram.
"""
from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject, Command
from aiogram.types import Message, CallbackQuery, PreCheckoutQuery, ReplyKeyboardMarkup, KeyboardButton
import logging

from .interface import HostAppInterface
from .cache import CacheBackend
from .schemas import UnifiedDTO, MessageType, PreCheckoutQueryDTO, SuccessfulPaymentDTO
from .services.streaming import StreamingBuffer
from .services.circuit_breaker import host_app_breaker

logger = logging.getLogger(__name__)

bot_router = Router()

# ===== PERSISTENT MENU KEYBOARDS (Vận Lý SuperApp v5.4.1) =====

# 1. MENU CHÍNH
VANLY_MAIN_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🌟 1. Bản Mệnh & Lá Số"),
            KeyboardButton(text="⚡ 2. Dự Báo & Trạch Cát")
        ],
        [
            KeyboardButton(text="🌿 3. Y Thuật Dưỡng Sinh"),
            KeyboardButton(text="📡 4. Báo Cáo Tự Động")
        ],
        [
            KeyboardButton(text="👤 5. Hồ Sơ Cá Nhân"),
            KeyboardButton(text="💎 Ví & Nạp Credit")
        ],
        [
            KeyboardButton(text="🏛️ Bảng Menu Chính (/menu)")
        ]
    ],
    resize_keyboard=True,
    is_persistent=True
)

# 2. SUB-KEYBOARD: BẢN MỆNH & LÁ SỐ
BANMENH_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🌟 Xem Lá Số Tử Vi"),
            KeyboardButton(text="📜 Xem Bát Tự Tứ Trụ")
        ],
        [
            KeyboardButton(text="🛸 Kỳ Môn Độn Giáp"),
            KeyboardButton(text="☯️ Gieo Quẻ Kinh Dịch")
        ],
        [
            KeyboardButton(text="🌸 Quẻ Mai Hoa Dịch Số"),
            KeyboardButton(text="🌙 Chiêm Tinh Bản Mệnh")
        ],
        [
            KeyboardButton(text="🏠 Phong Thủy Cửu Cung"),
            KeyboardButton(text="🔢 Tra Thần Số Học")
        ],
        [
            KeyboardButton(text="🔙 Quay Lại Menu Chính")
        ]
    ],
    resize_keyboard=True,
    is_persistent=True
)

# 3. SUB-KEYBOARD: DỰ BÁO & TRẠCH CÁT
DUBAO_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🗓️ Dự Báo Khí Vận 7 Ngày"),
            KeyboardButton(text="🔮 Vận Sư AI Tư Vấn")
        ],
        [
            KeyboardButton(text="📅 Trạch Cát Khai Trương"),
            KeyboardButton(text="📅 Trạch Cát Ký Hợp Đồng")
        ],
        [
            KeyboardButton(text="📅 Trạch Cát Xuất Hành"),
            KeyboardButton(text="📅 Trạch Cát Cầu Tài")
        ],
        [
            KeyboardButton(text="🔙 Quay Lại Menu Chính")
        ]
    ],
    resize_keyboard=True,
    is_persistent=True
)

# 4. SUB-KEYBOARD: Y THUẬT DƯỠNG SINH
SUKHOE_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🩺 Tầm Soát Tật Ách"),
            KeyboardButton(text="🌿 Tư Vấn Dưỡng Sinh Đông Y")
        ],
        [
            KeyboardButton(text="📜 Bài Thuốc Quế Chi Thang"),
            KeyboardButton(text="📜 Bài Thuốc Lục Vị Địa Hoàng")
        ],
        [
            KeyboardButton(text="🔙 Quay Lại Menu Chính")
        ]
    ],
    resize_keyboard=True,
    is_persistent=True
)

# 5. SUB-KEYBOARD: BÁO CÁO TỰ ĐỘNG
DISPATCH_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🔔 Bật Báo Cáo Sáng (07:00)"),
            KeyboardButton(text="🔕 Tắt Báo Cáo Sáng")
        ],
        [
            KeyboardButton(text="🗓️ Bật Báo Cáo Tháng (Mồng 1)"),
            KeyboardButton(text="🔕 Tắt Báo Cáo Tháng")
        ],
        [
            KeyboardButton(text="📋 Xem Đăng Ký Hiện Tại"),
            KeyboardButton(text="🛑 Hủy Nhận Toàn Bộ")
        ],
        [
            KeyboardButton(text="🔙 Quay Lại Menu Chính")
        ]
    ],
    resize_keyboard=True,
    is_persistent=True
)

# 6. SUB-KEYBOARD: HỒ SƠ CÁ NHÂN & VÍ
PROFILE_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="👤 Xem Hồ Sơ Cá Nhân"),
            KeyboardButton(text="📝 Hướng Dẫn Cài Đặt Hồ Sơ")
        ],
        [
            KeyboardButton(text="💎 Kiểm Tra Số Dư & Ví"),
            KeyboardButton(text="💳 Nạp 100k VietQR (+10%)")
        ],
        [
            KeyboardButton(text="📋 Lịch Sử Biến Động Số Dư"),
            KeyboardButton(text="💳 Nạp 50k VietQR")
        ],
        [
            KeyboardButton(text="🔙 Quay Lại Menu Chính")
        ]
    ],
    resize_keyboard=True,
    is_persistent=True
)

def resolve_reply_keyboard(text: str) -> ReplyKeyboardMarkup:
    """
    Tự động chọn Bàn Phím con phù hợp với ngữ cảnh lựa chọn của người dùng.
    """
    t = (text or "").lower()

    # 1. Quay lại Menu chính hoặc Menu lệnh
    if "quay lại" in t or "/menu" in t or "/start" in t or "bảng menu" in t:
        return VANLY_MAIN_KEYBOARD

    # 2. Nhóm 1: Bản Mệnh & Lá Số
    if "1. bản mệnh" in t or "bản mệnh & lá số" in t:
        return BANMENH_KEYBOARD
    if any(k in t for k in ["xem lá số", "xem bát tự", "kỳ môn", "kinh dịch", "mai hoa", "chiêm tinh", "phong thủy", "thần số", "/laso", "/battu", "/kymon", "/kinhdich", "/maihoa", "/chiemtinh", "/phongthuy", "/thanso", "/hopban", "/cothu"]):
        return BANMENH_KEYBOARD

    # 3. Nhóm 2: Dự Báo & Trạch Cát
    if "2. dự báo" in t or "dự báo & trạch cát" in t:
        return DUBAO_KEYBOARD
    if any(k in t for k in ["dự báo", "vận sư", "trạch cát", "/vanly-forecast", "/vanly-trach-cat", "/vanly-consult"]):
        return DUBAO_KEYBOARD

    # 4. Nhóm 3: Y Thuật Dưỡng Sinh
    if "3. y thuật" in t or "y thuật dưỡng sinh" in t:
        return SUKHOE_KEYBOARD
    if any(k in t for k in ["tật ách", "đông y", "dưỡng sinh", "quế chi", "lục vị", "/health-check", "/health-consult", "/health-formula"]):
        return SUKHOE_KEYBOARD

    # 5. Nhóm 4: Báo Cáo Tự Động
    if "4. báo cáo" in t or "báo cáo tự động" in t:
        return DISPATCH_KEYBOARD
    if any(k in t for k in ["báo cáo sáng", "báo cáo tháng", "đăng ký", "hủy nhận", "/daily", "/monthly", "/subscriptions", "/stop"]):
        return DISPATCH_KEYBOARD

    # 6. Nhóm 5: Hồ Sơ & Ví Credit
    if "5. hồ sơ" in t or "hồ sơ cá nhân" in t or "ví & nạp credit" in t:
        return PROFILE_KEYBOARD
    if any(k in t for k in ["xem hồ sơ", "cài đặt hồ sơ", "số dư", "nạp 100k", "nạp 50k", "lịch sử", "/profile", "/balance", "/nap", "/lichsu"]):
        return PROFILE_KEYBOARD

    return VANLY_MAIN_KEYBOARD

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
            
        await message.answer(text, parse_mode="HTML", reply_markup=VANLY_MAIN_KEYBOARD)
        
    except Exception as e:
        logger.error(f"Lỗi khi xử lý deep link: {e}")
        await message.answer("⚠️ Hệ thống đang quá tải. Vui lòng thử lại sau.", parse_mode="HTML", reply_markup=VANLY_MAIN_KEYBOARD)

@bot_router.message(Command("id"))
async def get_chat_id_handler(message: Message, **kwargs):
    """
    Tiện ích lấy Chat ID nhanh chóng cho Nhóm hoặc Cá nhân.
    """
    chat_type = "Nhóm" if message.chat.type in ["group", "supergroup"] else "Cá nhân"
    title = message.chat.title or message.from_user.full_name
    await message.reply(
        f"📍 <b>Thông tin ID:</b>\n"
        f"• Loại: <code>{chat_type}</code>\n"
        f"• <b>Chat ID:</b> <code>{message.chat.id}</code>\n"
        f"• Tên: <code>{title}</code>",
        parse_mode="HTML"
    )

@bot_router.message()
async def general_message_handler(
    message: Message,
    host_app: HostAppInterface,
    app_user_id: str = None,
    thread_context: dict = None,
    reply_to_message_id: int = None,
    current_state: str = None,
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

    # ─── QUY TẮC NHÓM (GROUP / SUPERGROUP): CHỐNG SPAM TIN NHẮN ───
    # Trong nhóm chat, bot chỉ phản hồi khi:
    # 1. Bắt đầu bằng lệnh '/' (VD: /gieoso, /tuvi, /start...)
    # 2. Hoặc người dùng tag trực tiếp bot (@username)
    # 3. Hoặc người dùng reply (trả lời) tin nhắn của chính con bot
    # Nếu là tin nhắn thông thường giữa các thành viên -> BỎ QUA HOÀN TOÀN
    if message.chat.type in ["group", "supergroup"]:
        is_command = final_text.startswith('/')
        is_reply_to_bot = bool(
            message.reply_to_message 
            and message.reply_to_message.from_user 
            and message.reply_to_message.from_user.id == message.bot.id
        )
        me = await message.bot.get_me()
        bot_username = me.username or ""
        is_mentioned = bool(bot_username and f"@{bot_username}".lower() in final_text.lower())

        if not (is_command or is_reply_to_bot or is_mentioned):
            return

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
        current_state=current_state,
        reply_to_message_id=reply_to_message_id,
        username=message.from_user.username,
        first_name=message.from_user.first_name
    )
    
    # 2. Báo cho Telegram biết Bot đang gõ chữ
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")
    
    # 3. Gửi tin nhắn rỗng làm Placeholder (Chỉ hiện bàn phím lớn trong Private Chat, không chiếm bàn phím của Group)
    sub_keyboard = resolve_reply_keyboard(final_text)
    reply_markup = sub_keyboard if message.chat.type == "private" else None
    placeholder = await message.answer("⏳ Đang suy nghĩ...", parse_mode="HTML", reply_markup=reply_markup)
    
    # 4. Kích hoạt Streaming Buffer
    try:
        generator = host_app.on_message(dto)
        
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
    current_state: str = None,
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
        current_state=current_state,
        username=callback_query.from_user.username,
        first_name=callback_query.from_user.first_name
    )
    
    # 2. Gọi Host App qua Circuit Breaker
    try:
        from aiogram.types import InlineKeyboardMarkup
        result = await host_app_breaker.call(host_app.on_callback, dto)
        if isinstance(result, dict):
            answer_text = result.get("answer", "")
            raw_markup = result.get("reply_markup")
            markup = None
            if raw_markup:
                try:
                    markup = InlineKeyboardMarkup.model_validate(raw_markup)
                except Exception as ex:
                    logger.debug(f"Error parsing callback inline markup: {ex}")
            if answer_text:
                try:
                    await callback_query.message.edit_text(answer_text, parse_mode="HTML", reply_markup=markup)
                except Exception as edit_err:
                    logger.debug(f"Could not edit callback message: {edit_err}")
            await callback_query.answer()
        elif isinstance(result, str) and result:
            try:
                await callback_query.message.edit_text(result, parse_mode="HTML")
            except Exception:
                pass
            await callback_query.answer()
        else:
            await callback_query.answer()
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

@bot_router.pre_checkout_query()
async def pre_checkout_handler(
    pre_checkout_query: PreCheckoutQuery,
    host_app: HostAppInterface,
    **kwargs
):
    """Bắt sự kiện User bấm 'Pay', xin phép Host App trước khi Telegram trừ tiền."""
    dto = PreCheckoutQueryDTO(
        telegram_id=pre_checkout_query.from_user.id,
        payload=pre_checkout_query.invoice_payload,
        currency=pre_checkout_query.currency,
        total_amount=pre_checkout_query.total_amount
    )
    try:
        is_ok, error_msg = await host_app_breaker.call(host_app.on_pre_checkout, dto)
        await pre_checkout_query.answer(
            ok=is_ok,
            error_message=None if is_ok else (error_msg or "Giao dịch bị từ chối.")
        )
    except Exception as e:
        logger.error(f"Lỗi pre_checkout: {e}")
        await pre_checkout_query.answer(ok=False, error_message="Hệ thống bận, vui lòng thử lại.")

@bot_router.message(F.successful_payment)
async def successful_payment_handler(
    message: Message,
    host_app: HostAppInterface,
    **kwargs
):
    """Bắt sự kiện thanh toán thành công từ Telegram, báo Host App cộng Credit."""
    sp = message.successful_payment
    dto = SuccessfulPaymentDTO(
        telegram_id=message.from_user.id,
        payload=sp.invoice_payload,
        telegram_payment_charge_id=sp.telegram_payment_charge_id,
        provider_payment_charge_id=sp.provider_payment_charge_id
    )
    try:
        response_text = await host_app_breaker.call(host_app.on_successful_payment, dto)
        await message.answer(response_text or "✅ Thanh toán thành công!")
    except Exception as e:
        logger.error(f"Lỗi successful_payment: {e}")
        # Không báo lỗi cho User vì tiền đã bị trừ — Host App cần cronjob reconcile
        await message.answer("✅ Giao dịch được ghi nhận. Vui lòng chờ hệ thống cập nhật.")
