import pytest
from pydantic import ValidationError
from telegram_bot.schemas import UnifiedDTO, MessageType, LinkResult, BroadcastPayload

def test_unified_dto_validation():
    """Kiểm tra validation của UnifiedDTO"""
    dto = UnifiedDTO(
        bot_token="123456:ABC",
        telegram_id=123,
        chat_id=123,
        message_id=1,
        message_type=MessageType.TEXT,
        text="Hello"
    )
    assert dto.bot_token == "123456:ABC"
    assert dto.text == "Hello"
    assert dto.message_type == MessageType.TEXT
    
    # Bắt buộc phải có bot_token
    with pytest.raises(ValidationError):
        UnifiedDTO(
            telegram_id=123, 
            chat_id=123, 
            message_id=1, 
            message_type=MessageType.TEXT
        )

def test_broadcast_payload_validation():
    """Kiểm tra validation của BroadcastPayload"""
    payload = BroadcastPayload(
        bot_token="123:ABC",
        message="Test message",
        target=["123", "-100123"]
    )
    assert payload.target == ["123", "-100123"]
    assert payload.parse_mode == "HTML"
    
    # Message quá ngắn
    with pytest.raises(ValidationError):
        BroadcastPayload(bot_token="123:ABC", message="", target="all")
