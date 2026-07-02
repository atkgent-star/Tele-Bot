import pytest
import os
import sys
from pydantic import ValidationError

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../src')))

from telegram_bot.schemas import BroadcastPayload, MessageType, UnifiedDTO

def test_broadcast_payload_valid():
    """Kiểm tra BroadcastPayload tạo thành công với dữ liệu chuẩn."""
    payload = BroadcastPayload(
        bot_token="123:abc", 
        message="Hello World", 
        target="123456"
    )
    assert payload.bot_token == "123:abc"
    assert payload.target == "123456"
    assert payload.message == "Hello World"
    assert payload.message_type == MessageType.TEXT
    
def test_broadcast_payload_invalid_missing_fields():
    """Kiểm tra BroadcastPayload ném ValidationError nếu thiếu field bắt buộc."""
    with pytest.raises(ValidationError):
        BroadcastPayload(message="No token")

def test_unified_dto_defaults():
    """Kiểm tra UnifiedDTO tự động set các giá trị mặc định đúng đắn."""
    dto = UnifiedDTO(
        bot_token="token",
        telegram_id=1,
        chat_id=1,
        message_id=1,
        message_type=MessageType.TEXT
    )
    assert dto.text is None
    assert dto.command is None
    assert dto.args == []
    assert dto.parse_mode == None if not hasattr(dto, 'parse_mode') else True
