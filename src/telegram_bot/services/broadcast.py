"""
Broadcast Service - Quản lý việc gửi tin nhắn hàng loạt (Queue + Rate Limit + Zero-Trust Masking).
"""
import asyncio
import logging
from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

from ..schemas import BroadcastPayload, MessageType
from ..registry import BotRegistry
from src.utils.security_masking import mask_chat_id, mask_token, redact_sensitive_text, SensitiveDataLogFilter

logger = logging.getLogger(__name__)
if not any(isinstance(f, SensitiveDataLogFilter) for f in logger.filters):
    logger.addFilter(SensitiveDataLogFilter())

from typing import Union, List, Optional

class InternalBroadcastPayload:
    def __init__(self, bot_token: str, chat_id: Union[int, str], text: str, message_type: MessageType = MessageType.TEXT, media_url: Optional[str] = None):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.text = text
        self.message_type = message_type
        self.media_url = media_url

class BroadcastService:
    def __init__(self, bot_registry: BotRegistry, rate_limit_per_second: int = 25):
        """
        Khởi tạo Broadcast Service.
        Telegram giới hạn: 
        - 30 tin / giây cho toàn bot.
        - 1 tin / giây / user.
        - 20 tin / phút / group.
        Nên mặc định cấu hình 25 tin / giây để an toàn.
        """
        self.bot_registry = bot_registry
        self.queue: asyncio.Queue = asyncio.Queue()
        self.rate_limit_per_second = rate_limit_per_second
        self.sleep_interval = 1.0 / rate_limit_per_second

    def _get_configured_chat_ids(self, purpose: str = "ALL") -> list:
        """Đọc và giải mã danh sách chat_id theo mục đích từ bot_config.json"""
        import os
        import json
        from src.utils.crypto_utils import decrypt_value

        target_ids = []
        if os.path.exists("bot_config.json"):
            try:
                with open("bot_config.json", "r", encoding="utf-8") as f:
                    config = json.load(f)
                    
                    groups = config.get("TELEGRAM_CHAT_GROUPS", [])
                    p_upper = purpose.upper()
                    for g in groups:
                        g_purpose = str(g.get("purpose", "ALL")).upper()
                        cid_raw = g.get("chat_id")
                        if not cid_raw:
                            continue
                        dec_cid = str(decrypt_value(cid_raw)).strip()
                        if p_upper == "ALL" or g_purpose == "ALL" or g_purpose == p_upper:
                            if dec_cid and dec_cid not in target_ids:
                                target_ids.append(dec_cid)

                    # Fallback sang TELEGRAM_CHAT_IDS
                    if not target_ids:
                        chat_ids = config.get("TELEGRAM_CHAT_IDS", [])
                        if isinstance(chat_ids, list):
                            for cid in chat_ids:
                                dec = str(decrypt_value(cid)).strip()
                                if dec and dec not in target_ids:
                                    target_ids.append(dec)
            except Exception as e:
                logger.error(f"Lỗi đọc bot_config.json trong BroadcastService: {redact_sensitive_text(str(e))}")
        return target_ids

    async def enqueue(self, payload: BroadcastPayload):
        """Đẩy tin nhắn vào hàng đợi từ Webhook/API"""
        targets = []
        t_str = str(payload.target).upper() if isinstance(payload.target, str) else ""

        if isinstance(payload.target, list):
            targets = payload.target
        elif t_str in ("TRADE", "TRADE_SIGNALS"):
            targets = self._get_configured_chat_ids("TRADE")
        elif t_str in ("SYS_LOG", "SYSTEM_LOG", "SYSTEM"):
            targets = self._get_configured_chat_ids("SYS_LOG")
        elif t_str in ("ALL", "TẤT CẢ"):
            targets = self._get_configured_chat_ids("ALL")
        else:
            targets = [payload.target]

        for chat_id in targets:
            internal_payload = InternalBroadcastPayload(
                bot_token=payload.bot_token,
                chat_id=chat_id,
                text=payload.message,
                message_type=MessageType.TEXT
            )
            await self.queue.put(internal_payload)
            logger.debug(f"Đã đưa tin nhắn gửi đến chat {mask_chat_id(chat_id)} vào Queue.")

    async def enqueue_message(self, target: str, message: str, bot_token: Optional[str] = None):
        """Phương thức hỗ trợ gửi tin nhắn trực tiếp từ DinhSo Engine"""
        if not bot_token:
            tokens = list(self.bot_registry._bots.keys())
            if tokens:
                bot_token = tokens[0]
            else:
                import os
                import json
                from src.utils.crypto_utils import decrypt_value
                if os.path.exists("bot_config.json"):
                    try:
                        with open("bot_config.json", "r", encoding="utf-8") as f:
                            config = json.load(f)
                            raw_token = config.get("TELEGRAM_BOT_TOKENS")
                            if raw_token:
                                bot_token = decrypt_value(raw_token)
                    except Exception:
                        pass
        
        if not bot_token:
            logger.error("Không thể xác định bot_token để gửi broadcast.")
            return

        targets = []
        t_upper = target.upper() if isinstance(target, str) else ""

        if t_upper in ("TRADE", "TRADE_SIGNALS"):
            targets = self._get_configured_chat_ids("TRADE")
        elif t_upper in ("SYS_LOG", "SYSTEM_LOG", "SYSTEM"):
            targets = self._get_configured_chat_ids("SYS_LOG")
        elif t_upper in ("ALL", "TẤT CẢ"):
            targets = self._get_configured_chat_ids("ALL")
        else:
            targets = [target]

        for chat_id in targets:
            internal_payload = InternalBroadcastPayload(
                bot_token=bot_token,
                chat_id=chat_id,
                text=message,
                message_type=MessageType.TEXT
            )
            await self.queue.put(internal_payload)
            logger.info(f"Đã hàng đợi tin nhắn gửi đến chat {mask_chat_id(chat_id)}: {message[:30]}...")

    async def start_worker(self):
        """Vòng lặp ngầm: Rút tin từ Queue và gửi đi"""
        logger.info("Khởi động Broadcast Worker...")
        while True:
            try:
                payload: InternalBroadcastPayload = await self.queue.get()
                
                # Cố gắng gửi tin, nếu dính rate limit thì retry
                await self._process_with_retry(payload)
                
                self.queue.task_done()
                
                # Ngủ một khoảng nhỏ để đảm bảo không vượt quá rate limit (25 msg/s)
                await asyncio.sleep(self.sleep_interval)
                
            except asyncio.CancelledError:
                logger.info("Broadcast Worker đã bị hủy.")
                break
            except Exception as e:
                logger.error(f"Lỗi không xác định trong Broadcast Worker: {redact_sensitive_text(str(e))}")
                
    async def _process_with_retry(self, payload: InternalBroadcastPayload, max_retries: int = 3):
        """Thực thi gửi và xử lý Backoff khi bị Telegram chặn 429."""
        bot = self.bot_registry.get_bot(payload.bot_token)
        if not bot:
            logger.error(f"Không tìm thấy Bot với token: {mask_token(payload.bot_token)}")
            return

        masked_cid = mask_chat_id(payload.chat_id)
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
                logger.error(f"Lỗi BadRequest khi gửi tin đến {masked_cid}: {redact_sensitive_text(str(e))}")
                break # Lỗi cú pháp/ID sai, không cần retry
                
            except Exception as e:
                logger.error(f"Lỗi khi broadcast đến {masked_cid}: {redact_sensitive_text(str(e))}")
                await asyncio.sleep(1) # Lỗi mạng, đợi 1s rồi thử lại
                
        logger.error(f"Thất bại gửi tin đến {masked_cid} sau {max_retries} lần thử.")
