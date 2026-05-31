import pytest
from pydantic import ValidationError
import os
import sys

# Thêm đường dẫn src vào sys.path để import
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../src')))

from telegram_bot.config import BotConfig

def test_valid_config():
    """Kiểm tra validator hoạt động đúng khi truyền biến môi trường hợp lệ."""
    os.environ["TELEGRAM_BOT_TOKENS"] = "token1, token2"
    os.environ["TELEGRAM_SECRET_KEY"] = "my_secret_key"
    
    config = BotConfig()
    
    assert config.telegram_bot_tokens == "token1, token2"
    tokens_list = config.get_token_list()
    assert len(tokens_list) == 2
    assert tokens_list[0] == "token1"
    assert tokens_list[1] == "token2"
    assert config.telegram_secret_key == "my_secret_key"
    assert config.telegram_rate_limit_sec == 2  # Default value

def test_missing_tokens_fallback():
    """Kiểm tra khi không cấu hình Token qua .env (Dành cho chế độ Frontend SaaS)."""
    if "TELEGRAM_BOT_TOKENS" in os.environ:
        del os.environ["TELEGRAM_BOT_TOKENS"]
        
    config = BotConfig()
    # Nếu truyền qua frontend thì .env sẽ rỗng, hàm này phải trả về list rỗng không bị crash
    assert config.get_token_list() == []
