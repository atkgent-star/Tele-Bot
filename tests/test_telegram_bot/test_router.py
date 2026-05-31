import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from telegram_bot.router import router, bot_registry

app = FastAPI()
app.include_router(router)
client = TestClient(app)

def test_webhook_endpoint_returns_200():
    """Kiểm tra webhook luôn trả về 200 OK ngay lập tức"""
    token = "123:ABC"
    bot_registry.register(token)
    
    payload = {
        "update_id": 123456789,
        "message": {
            "message_id": 1,
            "date": 1234567,
            "chat": {"id": 1, "type": "private"},
            "from": {"id": 1, "is_bot": False, "first_name": "Test"},
            "text": "Hello"
        }
    }
    
    response = client.post(f"/api/v1/telegram/{token}/webhook", json=payload)
    assert response.status_code == 200
    assert response.json() == {"ok": True}

def test_webhook_invalid_json():
    """Kiểm tra báo lỗi 400 nếu không phải JSON"""
    response = client.post("/api/v1/telegram/123/webhook", data="not json")
    assert response.status_code == 400
