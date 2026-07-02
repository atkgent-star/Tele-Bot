"""
Schemas - Các DTOs chuẩn hóa dữ liệu cho Telegram Bot Module.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Union
from enum import Enum

class MessageType(str, Enum):
    TEXT = "text"
    COMMAND = "command"
    CALLBACK = "callback"
    MEDIA = "media"

class UnifiedDTO(BaseModel):
    """DTO chuẩn hoá từ Telegram Update, che giấu complexity của Telegram API."""
    bot_token: str                         # Để Host App biết Update đến từ Bot nào
    telegram_id: int
    chat_id: int
    message_id: int
    message_type: MessageType
    text: Optional[str] = None
    command: Optional[str] = None          
    args: List[str] = Field(default_factory=list)  
    callback_data: Optional[str] = None
    callback_uuid: Optional[str] = None    
    reply_to_message_id: Optional[int] = None
    thread_context: Optional[dict] = None  
    app_user_id: Optional[str] = None      
    username: Optional[str] = None
    first_name: Optional[str] = None

class LinkResult(BaseModel):
    """Kết quả trả về từ Host App sau khi xử lý Deep Linking."""
    success: bool
    user_name: Optional[str] = None
    balance: int = 0
    error_message: Optional[str] = None

class BroadcastPayload(BaseModel):
    """Payload từ Host App để gửi Broadcast."""
    bot_token: str = Field(..., description="Token của Bot sẽ gửi tin nhắn")
    message: str = Field(..., min_length=1, max_length=4096)
    parse_mode: str = "HTML"
    target: Union[str, List[str]] = "all"  # "all" hoặc list telegram_ids/group_ids
    
    # --- Internal fields mapping cho Broadcast Worker ---
    chat_id: Optional[str] = None
    text: Optional[str] = None
    message_type: MessageType = MessageType.TEXT
    media_url: Optional[str] = None
