import pytest
from telegram_bot.services.encryption import EncryptionService
from cryptography.fernet import Fernet

def test_encryption_decryption():
    """Kiểm tra mã hóa và giải mã string/dict"""
    # Tạo key ngẫu nhiên cho test
    test_key = Fernet.generate_key().decode()
    service = EncryptionService(secret_key=test_key)
    
    # 1. Test String
    original_text = "Mã số bí mật: 123456"
    encrypted_text = service.encrypt(original_text)
    
    assert encrypted_text != original_text
    assert service.decrypt(encrypted_text) == original_text
    
    # 2. Test Dict (Context)
    original_dict = {"topic": "AI Trading", "balance": 5000}
    encrypted_dict = service.encrypt_dict(original_dict)
    
    assert encrypted_dict != str(original_dict)
    assert service.decrypt_dict(encrypted_dict) == original_dict

def test_encryption_with_invalid_key():
    """Kiểm tra phản ứng khi truyền key rỗng (tắt mã hóa)"""
    service = EncryptionService(secret_key=None)
    
    # Nếu không có key, nó phải trả về nguyên gốc (Bypass)
    assert service.encrypt("Hello") == "Hello"
    assert service.decrypt("Hello") == "Hello"
