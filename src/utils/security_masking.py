"""
Security Masking Utility - Zero-Trust Sensitive Data Redaction
Ngăn chặn tuyệt đối việc rò rỉ Bot Token và Chat ID ra Console, File Log, và WebSocket.
"""

import re
import logging
from typing import Union, Optional, List

# Regex patterns for Telegram sensitive data
TOKEN_REGEX = re.compile(r'\b\d{8,11}:[A-Za-z0-9_-]{30,40}\b')
BOT_URL_REGEX = re.compile(r'(/bot)\d{8,11}:[A-Za-z0-9_-]+(/[^/\s\?"]*)?', re.IGNORECASE)
CHAT_ID_SUPERGROUP_REGEX = re.compile(r'(-100\d)\d{4,}(\d{3})')
CHAT_ID_USER_REGEX = re.compile(r'(chat[_\s\-:]+)(\d{2})\d{4,}(\d{3})', re.IGNORECASE)

def mask_token(token: Optional[str]) -> str:
    """
    Che giấu Bot Token theo chuẩn Zero-Trust:
    Ví dụ: 8653429803:AAGYnF3u7_4917... -> 86534***9803
    """
    if not token or not isinstance(token, str):
        return ""
    token_str = token.strip()
    if len(token_str) <= 10:
        return "***"
    prefix = token_str[:5]
    suffix = token_str[-4:]
    return f"{prefix}***{suffix}"

def mask_chat_id(chat_id: Union[int, str, None]) -> str:
    """
    Che giấu Chat ID theo chuẩn Zero-Trust:
    Ví dụ: -1003923551986 -> -10039***986
           123456789 -> 12***789
    """
    if chat_id is None:
        return ""
    s = str(chat_id).strip()
    if not s:
        return ""
    if s.startswith("-100") and len(s) > 7:
        prefix = s[:5] # -100x
        suffix = s[-3:]
        return f"{prefix}***{suffix}"
    elif s.startswith("-") and len(s) > 5:
        prefix = s[:3]
        suffix = s[-2:]
        return f"{prefix}***{suffix}"
    elif len(s) > 6:
        prefix = s[:2]
        suffix = s[-3:]
        return f"{prefix}***{suffix}"
    return "***"

def redact_sensitive_text(text: str, extra_tokens: Optional[List[str]] = None, extra_chat_ids: Optional[List[str]] = None) -> str:
    """
    Lọc bỏ và che giấu tất cả các chuỗi nhạy cảm (Token, Chat ID, Bot URL) khỏi một đoạn text.
    """
    if not text or not isinstance(text, str):
        return text

    # 1. Mask Bot URLs (vd: https://api.telegram.org/bot123456:ABC/sendMessage -> .../bot[REDACTED_TOKEN]/sendMessage)
    sanitized = BOT_URL_REGEX.sub(r'\1[REDACTED_TOKEN]\2', text)

    # 2. Mask standalone Tokens
    sanitized = TOKEN_REGEX.sub('[REDACTED_TOKEN]', sanitized)

    # 3. Mask explicit extra tokens if provided
    if extra_tokens:
        for t in extra_tokens:
            if t and isinstance(t, str) and len(t) > 6 and t in sanitized:
                sanitized = sanitized.replace(t, mask_token(t))

    # 4. Mask Supergroup Chat IDs (-100xxxxxxx -> -100***xxx)
    sanitized = CHAT_ID_SUPERGROUP_REGEX.sub(r'\1***\2', sanitized)

    # 5. Mask chat: 12345678 -> chat: 12***678
    sanitized = CHAT_ID_USER_REGEX.sub(r'\1\2***\3', sanitized)

    # 6. Mask explicit extra chat IDs if provided
    if extra_chat_ids:
        for cid in extra_chat_ids:
            if cid and str(cid) in sanitized:
                sanitized = sanitized.replace(str(cid), mask_chat_id(cid))

    return sanitized


class SensitiveDataLogFilter(logging.Filter):
    """
    Logging Filter chặn toàn bộ Token và Chat ID nhạy cảm trước khi xuất ra File Log, Console, hoặc WebSocket.
    """
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = redact_sensitive_text(record.msg)
            if record.args:
                if isinstance(record.args, dict):
                    record.args = {k: redact_sensitive_text(str(v)) if isinstance(v, str) else v for k, v in record.args.items()}
                elif isinstance(record.args, tuple):
                    record.args = tuple(redact_sensitive_text(str(a)) if isinstance(a, str) else a for a in record.args)
            if record.exc_text:
                record.exc_text = redact_sensitive_text(record.exc_text)
        except Exception:
            pass
        return True
