import os
import json
import pytest
from fastapi.testclient import TestClient
from src.dinhso_engine import app

client = TestClient(app)

def test_api_confidence_status_empty(tmp_path, monkeypatch):
    """Test 1: Endpoint /api/confidence-status khi chưa có cache file."""
    monkeypatch.chdir(tmp_path)
    response = client.get("/api/confidence-status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "today_gate_status" in data
    assert "cio_advisor_thresholds" in data
    assert data["active_models_count"] == 0
    assert data["pass_models_count"] == 0

def test_api_confidence_status_with_data(tmp_path, monkeypatch):
    """Test 2: Endpoint /api/confidence-status khi có dữ liệu gate và advisor."""
    monkeypatch.chdir(tmp_path)
    os.makedirs("cache", exist_ok=True)
    
    today_status = {
        "m1_match2": {
            "model_key": "m1_match2",
            "p_max": 0.38,
            "p_abs": 0.45,
            "source": "cio_advisor",
            "status": "PASS",
            "num_qualified": 0
        },
        "m2_match2": {
            "model_key": "m2_match2",
            "p_max": 0.65,
            "p_abs": 0.40,
            "source": "cio_advisor",
            "status": "ACTIVE",
            "num_qualified": 3
        }
    }
    with open("cache/today_confidence_status.json", "w", encoding="utf-8") as f:
        json.dump(today_status, f)
        
    cio_thresholds = {
        "m1_match2": {"p_abs": 0.45, "method": "oos_audit_win_rate_scan"},
        "m2_match2": {"p_abs": 0.40, "method": "oos_audit_win_rate_scan"}
    }
    with open("cache/cio_confidence_thresholds.json", "w", encoding="utf-8") as f:
        json.dump(cio_thresholds, f)

    response = client.get("/api/confidence-status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["pass_models_count"] == 1
    assert data["active_models_count"] == 1
    assert data["today_gate_status"]["m1_match2"]["status"] == "PASS"
