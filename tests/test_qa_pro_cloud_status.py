import os, sys, json, hmac, hashlib
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
os.environ.setdefault("CGH_API_KEY", "mock_key_for_test")
os.environ.setdefault("CGH_WEBHOOK_SECRET", "mock_secret_for_test")

from src.dinhso_engine import app, TERMINAL_STATES
from src.mlops.hub_client import WEBHOOK_SECRET

client = TestClient(app)

def test_terminal_states_contains_done_and_completed():
    """Kiểm tra TERMINAL_STATES đã chứa cả COMPLETED và DONE"""
    assert "COMPLETED" in TERMINAL_STATES
    assert "DONE" in TERMINAL_STATES
    assert "REJECTED" in TERMINAL_STATES
    assert "FAILED" in TERMINAL_STATES

def test_negative_path_missing_signature():
    """Negative Path 1: Missing signature header returns 400"""
    response = client.post("/api/dinhso/training-callback", content=b'{"job_id": "test_123"}')
    assert response.status_code == 400
    assert "Missing X-Hub-Signature-256" in response.json()["detail"]

def test_negative_path_invalid_signature():
    """Negative Path 2: Invalid signature header returns 403"""
    response = client.post(
        "/api/dinhso/training-callback",
        content=b'{"job_id": "test_123"}',
        headers={"x-hub-signature-256": "sha256=wrong_signature"}
    )
    assert response.status_code == 403
    assert "Invalid signature" in response.json()["detail"]

def test_negative_path_corrupt_json():
    """Negative Path 3: Corrupt JSON payload raises 500 error gracefully"""
    bad_body = b'{not_valid_json'
    sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), bad_body, hashlib.sha256).hexdigest()
    response = client.post(
        "/api/dinhso/training-callback",
        content=bad_body,
        headers={"x-hub-signature-256": sig}
    )
    assert response.status_code == 500

@patch("src.dinhso_engine._load_cloud_state")
@patch("src.dinhso_engine._update_cloud_state")
@patch("src.mlops.hub_client.download_and_promote")
@patch("src.notifications.telegram_notifier.send_telegram_alert")
def test_webhook_completed_with_new_champion(mock_tg, mock_dl, mock_save, mock_load):
    """Positive Path: Webhook completed with new champion promoted"""
    mock_load.return_value = {
        "master_job_id": "master_123",
        "shards": {"job_shard_1": "RUNNING"},
        "status": "RUNNING"
    }
    mock_save.side_effect = lambda mutate: mutate(mock_load.return_value)
    
    payload = json.dumps({
        "job_id": "job_shard_1",
        "status": "COMPLETED",
        "promoted": True,
        "metrics": {"auc": 0.56, "oos_sharpe": 2.1}
    }).encode("utf-8")
    
    sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    
    response = client.post(
        "/api/dinhso/training-callback",
        content=payload,
        headers={"x-hub-signature-256": sig}
    )
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    mock_save.assert_called_once()
    saved_state = mock_load.return_value
    assert saved_state["shards"]["job_shard_1"] == "ARTIFACT_PENDING"
    assert saved_state["status"] == "ARTIFACT_PENDING"
    assert saved_state["hub_status"]["job_shard_1"] == "COMPLETED"

@patch("src.dinhso_engine._load_cloud_state")
@patch("src.dinhso_engine._update_cloud_state")
@patch("src.mlops.hub_client.download_and_promote")
@patch("src.notifications.telegram_notifier.send_telegram_alert")
def test_webhook_completed_outer_gate_filtered_no_champion(mock_tg, mock_dl, mock_save, mock_load):
    """Positive Path: Webhook completed when Outer Gate filtered all (promoted=False)"""
    mock_load.return_value = {
        "master_job_id": "master_123",
        "shards": {"job_shard_2": "RUNNING"},
        "status": "RUNNING"
    }
    mock_save.side_effect = lambda mutate: mutate(mock_load.return_value)
    
    payload = json.dumps({
        "job_id": "job_shard_2",
        "status": "COMPLETED",
        "promoted": False,
        "metrics": {"note": "Outer Gate filtered all candidates"}
    }).encode("utf-8")
    
    sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    
    response = client.post(
        "/api/dinhso/training-callback",
        content=payload,
        headers={"x-hub-signature-256": sig}
    )
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    mock_save.assert_called_once()
    saved_state = mock_load.return_value
    assert saved_state["shards"]["job_shard_2"] == "ARTIFACT_PENDING"
    assert saved_state["status"] == "ARTIFACT_PENDING"

@patch("src.dinhso_engine._load_cloud_state")
@patch("src.dinhso_engine._update_cloud_state")
@patch("src.mlops.hub_client.download_and_promote")
def test_webhook_done_status_handled_as_terminal(mock_dl, mock_save, mock_load):
    """Positive Path: Webhook 'DONE' status properly transitions shard to terminal state"""
    mock_load.return_value = {
        "master_job_id": "master_456",
        "shards": {"job_shard_3": "RUNNING"},
        "status": "RUNNING"
    }
    mock_save.side_effect = lambda mutate: mutate(mock_load.return_value)
    
    payload = json.dumps({
        "job_id": "job_shard_3",
        "status": "DONE",
        "promoted": False
    }).encode("utf-8")
    
    sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode(), payload, hashlib.sha256).hexdigest()
    
    response = client.post(
        "/api/dinhso/training-callback",
        content=payload,
        headers={"x-hub-signature-256": sig}
    )
    
    assert response.status_code == 200
    saved_state = mock_load.return_value
    assert saved_state["shards"]["job_shard_3"] == "ARTIFACT_PENDING"
    assert saved_state["status"] == "ARTIFACT_PENDING"


@patch("src.dinhso_engine._load_cloud_state")
def test_get_cloud_status_normalizes_rejected_shards(mock_load):
    """Kiểm tra API /api/pipeline/cloud_status chuẩn hóa tất cả shards REJECTED thành COMPLETED_NO_CHAMP"""
    mock_load.return_value = {
        "last_job_id": "job_shard_1",
        "master_job_id": "master_789",
        "shards": {
            "job_shard_1": "REJECTED",
            "job_shard_2": "REJECTED"
        },
        "status": "COMPLETED",
        "error": None
    }
    response = client.get("/api/pipeline/cloud_status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "COMPLETED_NO_CHAMP"
    assert data["shards"]["job_shard_1"] == "COMPLETED_NO_CHAMP"
    assert data["shards"]["job_shard_2"] == "COMPLETED_NO_CHAMP"


@patch("src.dinhso_engine._load_cloud_state")
def test_get_cloud_shards_detail_normalizes_rejected_shards(mock_load):
    """Kiểm tra API /api/pipeline/cloud-shards chuẩn hóa shard REJECTED thành COMPLETED_NO_CHAMP"""
    mock_load.return_value = {
        "last_job_id": "job_shard_1",
        "master_job_id": "master_789",
        "shards": {
            "job_shard_1": "REJECTED"
        },
        "status": "COMPLETED",
        "error": None
    }

    response = client.get("/api/pipeline/cloud-shards")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["overall_status"] == "COMPLETED_NO_CHAMP"
    assert len(data["shards"]) == 1
    assert data["shards"][0]["status"] == "COMPLETED_NO_CHAMP"
    assert data["completed_shards"] == 1

