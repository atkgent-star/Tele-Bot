import pytest
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../src')))

from telegram_bot.services.encryption import EncryptionService
from cryptography.fernet import Fernet

def test_encryption_bypass():
    """Kiểm tra khi không có secret_key (Bypass mode)"""
    svc = EncryptionService(None)
    assert not svc.is_active
    assert svc.encrypt("hello") == "hello"
    assert svc.decrypt("hello") == "hello"
    
    # Dict
    d = {"test": 1}
    assert svc.encrypt_dict(d) == '{"test": 1}'
    assert svc.decrypt_dict('{"test": 1}') == d

def test_encryption_active():
    """Kiểm tra khi có secret_key hợp lệ"""
    key = Fernet.generate_key().decode()
    svc = EncryptionService(key)
    
    assert svc.is_active
    text = "sensitive_data"
    encrypted = svc.encrypt(text)
    
    assert encrypted != text
    assert type(encrypted) == str
    assert svc.decrypt(encrypted) == text

def test_encryption_dict():
    """Kiểm tra mã hóa/giải mã Dictionary (Cache payload)"""
    key = Fernet.generate_key().decode()
    svc = EncryptionService(key)
    
    data = {"user": 123, "balance": 500, "vip": True}
    encrypted = svc.encrypt_dict(data)
    
    assert encrypted != str(data)
    
    decrypted = svc.decrypt_dict(encrypted)
    assert decrypted["user"] == 123
    assert decrypted["balance"] == 500
    assert decrypted["vip"] is True
