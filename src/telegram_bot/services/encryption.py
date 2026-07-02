"""
Encryption Service - Mã hóa dữ liệu bằng Fernet (AES-128).
Giúp bảo vệ dữ liệu tài chính khi lưu trữ trên Cache/Redis.
"""
import json
import logging
from typing import Optional, Any, Dict
from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

class EncryptionService:
    def __init__(self, secret_key: Optional[str] = None):
        """
        secret_key: Yêu cầu chuỗi 32 byte url-safe base64. 
        Nếu truyền None, chế độ mã hóa sẽ tắt (Bypass) - Hữu ích khi Dev/Test.
        """
        self.is_active = False
        if secret_key:
            try:
                self.fernet = Fernet(secret_key.encode())
                self.is_active = True
                logger.info("EncryptionService đã kích hoạt.")
            except Exception as e:
                logger.error(f"Lỗi khởi tạo EncryptionService (Sai key format?): {e}")

    def encrypt(self, data: str) -> str:
        if not self.is_active or not data:
            return data
        return self.fernet.encrypt(data.encode()).decode()

    def decrypt(self, encrypted_data: str) -> str:
        if not self.is_active or not encrypted_data:
            return encrypted_data
        try:
            return self.fernet.decrypt(encrypted_data.encode()).decode()
        except InvalidToken:
            logger.error("Giải mã thất bại: Token không hợp lệ hoặc sai Key.")
            return encrypted_data

    def encrypt_dict(self, data: Dict[str, Any]) -> str:
        """Biến Dict thành JSON string rồi mã hóa"""
        if not self.is_active or not data:
            return "" if self.is_active else (json.dumps(data) if data else "")
        json_str = json.dumps(data)
        return self.encrypt(json_str)

    def decrypt_dict(self, encrypted_data: str) -> Dict[str, Any]:
        """Giải mã chuỗi rồi parse thành Dict"""
        if not self.is_active or not encrypted_data:
            if self.is_active:
                return {}
            if isinstance(encrypted_data, str):
                try:
                    # Hỗ trợ parse JSON an toàn thay vì dùng eval()
                    return json.loads(encrypted_data.replace("'", '"'))
                except Exception:
                    return {}
            return encrypted_data or {}
        try:
            json_str = self.decrypt(encrypted_data)
            return json.loads(json_str)
        except Exception as e:
            logger.error(f"Lỗi khi giải mã Dict: {e}")
            return {}
