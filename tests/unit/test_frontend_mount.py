import pytest
from fastapi.testclient import TestClient
from src.dinhso_engine import app

client = TestClient(app)

def test_frontend_mount_root():
    """Kiểm tra đường dẫn gốc / trả về Frontend index.html thay vì 404 Not Found."""
    resp = client.get("/")
    assert resp.status_code == 200
    assert "<div id=\"root\">" in resp.text
    assert "frontend_app" in resp.text

def test_frontend_mount_bot_setup():
    """Kiểm tra đường dẫn cũ /bot-setup/ vẫn hoạt động bình thường."""
    resp = client.get("/bot-setup/")
    assert resp.status_code == 200
    assert "<div id=\"root\">" in resp.text
