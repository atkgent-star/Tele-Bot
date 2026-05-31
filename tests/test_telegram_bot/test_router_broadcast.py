import pytest
from fastapi.testclient import TestClient
from telegram_bot.router import webhook_router, setup_dependencies
from telegram_bot.schemas import BroadcastPayload, MessageType
from fastapi import FastAPI
from unittest.mock import AsyncMock

# Setup FastAPI test client
app = FastAPI()
app.include_router(webhook_router, prefix="/api/v1/telegram")

@pytest.fixture
def mock_broadcast_service():
    service = AsyncMock()
    return service

def test_broadcast_endpoint(mock_broadcast_service):
    # Inject dependency
    setup_dependencies(None, None, None, mock_broadcast_service)
    
    client = TestClient(app)
    
    payload = {
        "bot_token": "token123",
        "chat_id": 123456,
        "message_type": "text",
        "text": "Hello Broadcast!"
    }
    
    response = client.post("/api/v1/telegram/broadcast", json=payload)
    
    assert response.status_code == 200
    assert response.json() == {"status": "queued"}
    
    # Assert service was called
    mock_broadcast_service.enqueue.assert_called_once()
    
    # Check payload content
    args, _ = mock_broadcast_service.enqueue.call_args
    queued_payload = args[0]
    assert queued_payload.chat_id == 123456
    assert queued_payload.text == "Hello Broadcast!"
