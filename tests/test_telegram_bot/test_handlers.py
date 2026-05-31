import pytest
from unittest.mock import AsyncMock, MagicMock
from telegram_bot.handlers import start_command_handler
from telegram_bot.schemas import LinkResult

@pytest.mark.asyncio
async def test_start_command_with_uuid():
    """Kiểm tra xử lý lệnh /start UUID"""
    message = AsyncMock()
    message.from_user.id = 123
    message.from_user.username = "test_user"
    
    # Mock HostAppInterface
    host_app = AsyncMock()
    host_app.on_account_link.return_value = LinkResult(
        success=True, 
        user_name="John", 
        balance=100
    )
    
    # Mock Cache
    cache = AsyncMock()
    
    # payload của lệnh /start là param "uuid_123" (được pass qua CommandObject/args)
    command = MagicMock()
    command.args = "uuid_123"
    
    await start_command_handler(message, command, host_app=host_app, cache=cache)
    
    # Khẳng định gọi Host App đúng
    host_app.on_account_link.assert_called_once_with(123, "uuid_123")
    
    # Khẳng định lưu session vào Cache
    cache.set.assert_called_once_with("session:123", "uuid_123")
    
    # Khẳng định trả lời User
    message.answer.assert_called_once()
    args, kwargs = message.answer.call_args
    assert "Liên kết thành công" in args[0]
