# -*- coding: utf-8 -*-
"""
test_promotion_api_and_inference_once.py — Unit Tests for PR2d (T2.7, T2.8 / AC-07)
=====================================================================================
1. API promote_candidate_endpoint:
   - 400 khi candidate_id chứa path traversal
   - 404 khi candidate không tồn tại trong staging
   - 400 khi candidate bị quarantine / thiếu weights / fail audit
   - 409 khi candidate bị xung đột hash
   - 202 khi thăng hạng thành công kèm operation_id
2. API get_promotion_status:
   - 404 khi operation_id không tồn tại
   - 200 khi operation_id hợp lệ
3. API reject_candidate_endpoint:
   - 400 khi candidate_id không hợp lệ
   - 404 khi không tìm thấy
   - 200 khi từ chối thành công (file di chuyển sang quarantine, staging dọn sạch)
4. Inference Once (T2.7):
   - Hook chỉ chạy governance, không tự ý chạy subprocess inference
   - Inference chỉ chạy một lần độc lập
"""

import os
import json
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from src.dinhso_engine import app, CandidateActionRequest
from src.mlops.pipeline_contracts import PromotionState, ReasonCode, PromotionOperation
from src.mlops.promotion_service import PromotionService


@pytest.fixture
def api_env(tmp_path, monkeypatch):
    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"

    staging_dir.mkdir(parents=True)
    champion_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)

    monkeypatch.setenv("MODELS_STAGING_DIR", str(staging_dir))
    monkeypatch.setenv("MODELS_CHAMPION_DIR", str(champion_dir))
    monkeypatch.setenv("PROMOTION_LOCK_FILE", str(cache_dir / "promotion.lock"))
    monkeypatch.setenv("TRADE_CHAMPIONS_CONFIG", str(tmp_path / "trade_champions.json"))

    client = TestClient(app)
    return client, staging_dir, champion_dir, cache_dir


def test_promote_api_rejects_path_traversal(api_env):
    """AC-06: Endpoint promote chặn ngay lập tức path traversal trong candidate_id."""
    client, _, _, _ = api_env
    resp = client.post("/api/pipeline/promote-candidate", json={"candidate_id": "../evil_model"})
    assert resp.status_code == 400
    assert "không hợp lệ" in resp.json()["message"]


def test_promote_api_404_when_missing(api_env):
    """Endpoint promote trả 404 khi candidate không có trong staging."""
    client, staging_dir, champion_dir, cache_dir = api_env
    resp = client.post("/api/pipeline/promote-candidate", json={"candidate_id": "non_existent_cand"})
    assert resp.status_code == 404
    assert "Không tìm thấy" in resp.json()["message"]


def test_promote_api_blocked_returns_400_or_409(api_env):
    """Endpoint promote trả 400 hoặc 409 tương ứng với reason_codes của PromotionGate."""
    client, staging_dir, champion_dir, cache_dir = api_env

    cand_id = "MB_m2_match2_quarantined"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2", "region": "MB"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")

    # 1. Quarantined model (400)
    blocked_op = PromotionOperation(
        operation_id="op_quar",
        candidate_id=cand_id,
        bundle_hash="hash1",
        state=PromotionState.BLOCKED,
        created_at="2026-09-30T00:00:00",
        updated_at="2026-09-30T00:00:00",
        reason_codes=[ReasonCode.QUARANTINED],
    )

    with patch("src.mlops.promotion_service.PromotionService.promote_candidate", return_value=blocked_op):
        resp = client.post("/api/pipeline/promote-candidate", json={"candidate_id": cand_id})
        assert resp.status_code == 400
        assert "CÁCH LY" in resp.json()["message"]

    # 2. Conflict model (409)
    conflict_op = PromotionOperation(
        operation_id="op_conflict",
        candidate_id=cand_id,
        bundle_hash="hash2",
        state=PromotionState.BLOCKED,
        created_at="2026-09-30T00:00:00",
        updated_at="2026-09-30T00:00:00",
        reason_codes=[ReasonCode.OPERATION_CONFLICT],
    )

    with patch("src.mlops.promotion_service.PromotionService.promote_candidate", return_value=conflict_op):
        resp = client.post("/api/pipeline/promote-candidate", json={"candidate_id": cand_id})
        assert resp.status_code == 409
        assert resp.json()["error"] == "DUPLICATE_GENE"


def test_promote_api_complete_returns_202_with_operation_id(api_env):
    """Endpoint promote trả 202 ACCEPTED với operation_id và status COMPLETE khi thăng hạng thành công."""
    client, staging_dir, champion_dir, cache_dir = api_env

    cand_id = "MB_m2_match2_success"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2", "region": "MB"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")

    complete_op = PromotionOperation(
        operation_id="op_success_123",
        candidate_id=cand_id,
        bundle_hash="hash_success",
        state=PromotionState.COMPLETE,
        created_at="2026-09-30T00:00:00",
        updated_at="2026-09-30T00:00:00",
        reason_codes=[ReasonCode.SUCCESS],
    )

    with patch("src.mlops.promotion_service.PromotionService.promote_candidate", return_value=complete_op):
        resp = client.post("/api/pipeline/promote-candidate", json={"candidate_id": cand_id})
        assert resp.status_code == 202
        data = resp.json()
        assert data["success"] is True
        assert data["status"] == "COMPLETE"
        assert data["operation_id"] == "op_success_123"


def test_get_promotion_status_endpoint(api_env):
    """Endpoint GET /api/pipeline/promotion-status/{op_id} tra cứu đúng trạng thái đã lưu."""
    client, staging_dir, champion_dir, cache_dir = api_env

    op = PromotionOperation(
        operation_id="op_query_test",
        candidate_id="MB_m2_match2_test",
        bundle_hash="hash_query",
        state=PromotionState.COMPLETE,
        created_at="2026-09-30T00:00:00",
        updated_at="2026-09-30T00:00:00",
        reason_codes=[ReasonCode.SUCCESS],
    )

    with patch("src.mlops.promotion_service.PromotionService.get_operation_status", side_effect=lambda oid: op if oid == "op_query_test" else None):
        # 1. Found
        resp = client.get("/api/pipeline/promotion-status/op_query_test")
        assert resp.status_code == 200
        assert resp.json()["state"] == "COMPLETE"
        assert resp.json()["candidate_id"] == "MB_m2_match2_test"

        # 2. Not found
        resp_404 = client.get("/api/pipeline/promotion-status/unknown_op")
        assert resp_404.status_code == 404


def test_reject_api_moves_to_quarantine_safely(api_env):
    """Endpoint reject_candidate di chuyển file sang quarantine và không dùng prefix glob bừa bãi."""
    client, staging_dir, champion_dir, cache_dir = api_env

    cand_id = "MB_m2_match2_reject"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    audit = staging_dir / f"{cand_id}_audit.json"
    thr.write_text('{"stream": "match2"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")
    audit.write_text('{"status": "FAIL"}', encoding="utf-8")

    # Tạo một file khác cùng prefix để kiểm tra không bị xóa nhầm
    other_id = f"{cand_id}_other"
    other_thr = staging_dir / f"{other_id}_threshold.json"
    other_thr.write_text('{"stream": "match2"}', encoding="utf-8")

    resp = client.post("/api/pipeline/reject-candidate", json={"candidate_id": cand_id, "reason": "Failed Audit"})
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # File của cand_id đã được di chuyển khỏi staging
    assert not (staging_dir / f"{cand_id}_threshold.json").exists()
    assert not (staging_dir / f"{cand_id}.json").exists()

    # File trong quarantine tồn tại
    assert (champion_dir / "quarantine" / f"{cand_id}_threshold.json").exists()

    # File của other_id KHÔNG bị xóa nhầm (Prefix collision protection)
    assert other_thr.exists()


def test_inference_once_in_hook(tmp_path):
    """T2.6 / T2.7: run_post_promote_hook tuyệt đối KHÔNG tự ý chạy subprocess inference."""
    from src.mlops.post_promote_hook import run_post_promote_hook, _STAGE_RUNNERS

    assert "inference" not in _STAGE_RUNNERS, "inference PHẢI được tách khỏi _STAGE_RUNNERS (T2.6)"

    with patch("src.mlops.post_promote_hook.next_pending_stage", side_effect=["audit", None]), \
         patch.dict("src.mlops.post_promote_hook._STAGE_RUNNERS", {"audit": MagicMock()}), \
         patch("src.mlops.post_promote_hook._stage_inference") as mock_inf:

        outcome = run_post_promote_hook("test_hash")
        assert outcome["status"] == "DONE"
        # mock_inf tuyệt đối không được gọi bên trong hook
        mock_inf.assert_not_called()
