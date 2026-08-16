import os
import sys
import pytest
from fastapi.testclient import TestClient
import hmac
import hashlib
import json
from unittest.mock import patch, mock_open, MagicMock

# Đảm bảo đường dẫn import
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
os.environ.setdefault("CGH_API_KEY", "mock_key_for_test")
os.environ.setdefault("CGH_WEBHOOK_SECRET", "mock_secret_for_test")

from src.dinhso_engine import app
from src.mlops.hub_client import submit_ml_job, download_best_model, WEBHOOK_SECRET


client = TestClient(app)

def test_webhook_unauthorized():
    # Test request thiếu signature
    response = client.post("/api/dinhso/training-callback", content=b'{"job_id": "123"}')
    assert response.status_code == 400

    # Test request sai signature
    response = client.post("/api/dinhso/training-callback", content=b'{"job_id": "123"}', headers={"x-hub-signature-256": "sha256=invalid"})
    assert response.status_code == 403

@patch('src.mlops.hub_client.download_best_model')
def test_webhook_authorized(mock_download):
    # Test request hợp lệ
    body = b'{"job_id": "test_job_123", "status": "DONE"}'
    signature = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    
    mock_download.return_value = "models/test_job_123_best_params.json"
    
    response = client.post("/api/dinhso/training-callback", content=body, headers={"x-hub-signature-256": signature})
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    
    # Đảm bảo hàm download đã được gọi
    mock_download.assert_called_once_with("test_job_123")

@patch('src.mlops.hub_client.requests.post')
@patch('builtins.open', new_callable=mock_open, read_data=b'dummy_notebook_content')
@patch('os.path.exists', return_value=True)
def test_submit_ml_job(mock_exists, mock_file, mock_post):
    # Mock API response
    mock_response = MagicMock()
    mock_response.status_code = 202
    mock_response.json.return_value = {"job_id": "job_001"}
    mock_post.return_value = mock_response

    job_id = submit_ml_job("dummy.ipynb")
    assert job_id == "job_001"
    
    mock_post.assert_called_once()
    args, kwargs = mock_post.call_args
    assert "notebook_content_b64" in kwargs["json"]
    assert kwargs["json"]["project_name"] == "Dinh_SO"

@patch('src.mlops.hub_client.requests.get')
def test_download_best_model(mock_get):
    # Mock API response
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.content = b'{"learning_rate": 0.05}'
    mock_get.return_value = mock_response

    with patch('builtins.open', new_callable=mock_open) as mock_file:
        save_path = download_best_model("job_001")
        assert save_path.endswith("job_001_best_params.json")
        mock_get.assert_called_once()
        mock_file.assert_called_once_with(save_path, 'wb')
        mock_file().write.assert_called_once_with(b'{"learning_rate": 0.05}')

if __name__ == "__main__":
    print("Running Tests for Cloud GPU Hub Integration...")
    pytest.main(["-v", __file__])
