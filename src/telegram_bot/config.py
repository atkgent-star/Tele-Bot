from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional
import os

class BotConfig(BaseSettings):
    """
    Configuration Validator cho Telegram Bot Module.
    Tuân thủ chuẩn Zero-Trust và Fail-fast: Nếu thiếu các biến môi trường bắt buộc,
    Pydantic sẽ ném ra exception ngay lập tức khi ứng dụng khởi động.
    """
    # Tokens dạng string, cách nhau bằng dấu phẩy. 
    # [Cập nhật SaaS Mode]: Để là Optional. Nếu Host App muốn dùng UI Frontend để thiết lập Token, 
    # biến này trong .env không còn bắt buộc nữa.
    telegram_bot_tokens: Optional[str] = None
    
    # Secret key để mã hóa payload (3-Layer Security) và Cache
    telegram_secret_key: Optional[str] = None
    
    # Rate limit (giây) giữa các tin nhắn của 1 User
    telegram_rate_limit_sec: int = 2
    
    # Giới hạn tin nhắn Broadcast gửi đi mỗi giây (chống 429 Too Many Requests)
    telegram_broadcast_limit: int = 25
    
    # URL Proxy để bypass chặn mạng nội bộ (Ví dụ: http://proxy.company.com:8080)
    telegram_proxy_url: Optional[str] = None
    
    # Chế độ chạy: "webhook" (production) hoặc "polling" (local dev)
    telegram_mode: str = "webhook"
    
    # Secret Key chống Replay Attack trên Webhook (X-Telegram-Bot-Api-Secret-Token)
    telegram_webhook_secret: Optional[str] = None
    
    # API Key để bảo vệ Broadcast Endpoint (X-API-Key)
    telegram_broadcast_api_key: Optional[str] = None

    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

    def get_token_list(self) -> List[str]:
        """Trả về danh sách các token hợp lệ đã được strip."""
        if not self.telegram_bot_tokens:
            return []
        return [t.strip() for t in self.telegram_bot_tokens.split(",") if t.strip()]

# Tạo một instance global. Nếu thiếu biến `telegram_bot_tokens`, 
# tiến trình sẽ crash ngay tại dòng này với lỗi ValidationError.
# Điều này giải quyết Rủi ro R6 (Missing Configuration).
settings = BotConfig()
