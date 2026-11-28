# -*- coding: utf-8 -*-
"""
test_promotion_service.py — Unit Tests for PromotionService & Post-Promote Hook Typed Outcome (PR2b, PR2c, PR2d / AC-05, AC-06, AC-07, AC-15)
===========================================================================================================================================
1. post_promote_hook trả kết quả typed: DONE, FAILED, BUSY (F4, F10).
2. Không reload InferenceServer nếu hook FAILED.
3. PromotionService: kiểm tra gate trước khi sao chép bất kỳ file nào.
4. Immutable Staging (AC-15): promote không xóa file trong staging_dir.
5. Reject: chỉ có explicit reject mới di chuyển file staging vào quarantine.
"""

import os
import json
import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from src.mlops.pipeline_contracts import PromotionState, ReasonCode
from src.mlops.post_promote_hook import run_post_promote_hook, run_post_promote_hook_locked
from src.mlops.promotion_service import PromotionService


def test_rollback_preserves_candidate_if_db_revision_guard_unavailable(service_env, monkeypatch):
    from datetime import datetime
    from types import SimpleNamespace
    from src.mlops.pipeline_contracts import PromotionOperation
    from src.mlops import live_publication

    service, _, champion_dir = service_env
    candidate_id = "candidate_guard_failure"
    weights = champion_dir / f"{candidate_id}.joblib"
    weights.write_bytes(b"keep-when-db-unavailable")
    op = PromotionOperation(
        operation_id="guard_failure_op",
        candidate_id=candidate_id,
        bundle_hash="hash_guard_failure",
        state=PromotionState.STAGED_PENDING_VERIFICATION,
        created_at=datetime.now().isoformat(),
        updated_at=datetime.now().isoformat(),
        files_copied=[weights.name],
    )
    monkeypatch.setattr(
        live_publication,
        "LivePublicationRepository",
        lambda: SimpleNamespace(session_factory=lambda: (_ for _ in ()).throw(
            RuntimeError("db unavailable")
        )),
    )
    assert service.rollback_candidate_operation(op) is False
    assert weights.read_bytes() == b"keep-when-db-unavailable"
    assert op.state == PromotionState.NEEDS_RECONCILIATION


@pytest.fixture
def service_env(tmp_path):
    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"

    staging_dir.mkdir(parents=True)
    champion_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)

    svc = PromotionService(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir),
        lock_file=str(cache_dir / "promotion.lock"),
    )
    return svc, staging_dir, champion_dir


def test_post_promote_hook_typed_outcome_success():
    """Hook hoàn tất thành công phải trả typed status='DONE'."""
    with patch("src.mlops.post_promote_hook.next_pending_stage", side_effect=["audit", None]), \
         patch.dict("src.mlops.post_promote_hook._STAGE_RUNNERS", {"audit": MagicMock()}):
        outcome = run_post_promote_hook("test_hash_success")
        assert outcome["status"] == "DONE"
        assert outcome["failed_stage"] is None


def test_post_promote_hook_typed_outcome_failure():
    """Hook gặp lỗi ở 1 stage phải trả status='FAILED' kèm failed_stage."""
    with patch("src.mlops.post_promote_hook.next_pending_stage", side_effect=["audit", None]), \
         patch.dict("src.mlops.post_promote_hook._STAGE_RUNNERS", {"audit": MagicMock(side_effect=RuntimeError("Audit crash"))}), \
         patch("src.mlops.post_promote_hook._alert_telegram"):
        outcome = run_post_promote_hook("test_hash_fail")
        assert outcome["status"] == "FAILED"
        assert outcome["failed_stage"] == "audit"
        assert "Audit crash" in str(outcome.get("error"))


def test_hook_locked_skips_reload_on_failure():
    """run_post_promote_hook_locked tuyệt đối KHÔNG reload server nếu hook fail."""
    with patch("src.mlops.post_promote_hook.run_post_promote_hook", return_value={"status": "FAILED", "failed_stage": "audit", "error": "fail"}), \
         patch("src.mlops.post_promote_hook.notify_inference_server_reload") as mock_reload:
        res = run_post_promote_hook_locked("test_hash")
        assert res["status"] == "FAILED"
        mock_reload.assert_not_called()


def test_promotion_service_prepares_eligible_and_keeps_staging_intact(service_env):
    """Prepare-only never runs real inference/DB and keeps immutable staging."""
    svc, staging_dir, champion_dir = service_env

    cand_id = "MB_m2_match2_promoted"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    audit = staging_dir / f"{cand_id}_audit.json"

    with open(thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "stream": "match2", "region": "MB"}, f)
    with open(weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1, 0.2]}, f)

    from src.mlops.promotion_gate import resolve_candidate_bundle
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)

    audit_payload = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "as_of": (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500_000.0,
        "win_rate": 60.0,
        "max_drawdown": 50_000.0,
        "required_capital": 1_000_000.0,
        "turnover": 2_000_000.0,
        "turnover_roi": 25.0,
        "capital_roe": 50.0,
        "n_trades": 100,
    }
    with open(audit, "w", encoding="utf-8") as f:
        json.dump(audit_payload, f)

    with patch(
        "src.mlops.promotion_service.run_post_promote_inference",
        side_effect=AssertionError("unit test must not run real inference"),
    ), patch(
        "src.mlops.promotion_service.run_post_promote_hook_locked",
        side_effect=AssertionError("prepare-only must not run hook"),
    ):
        op = svc.promote_candidate(cand_id, execute_inference=False)

    assert op.state == PromotionState.STAGED_PENDING_VERIFICATION
    assert ReasonCode.INFERENCE_REQUIRED in op.reason_codes

    # File phải có trong models_champion/
    assert (champion_dir / f"{cand_id}_threshold.json").exists()
    assert (champion_dir / f"{cand_id}.json").exists()

    # AC-15: File trong models_staging/ VẪN CÒN NGUYÊN (Immutable Staging Pool)
    assert (staging_dir / f"{cand_id}_threshold.json").exists()
    assert (staging_dir / f"{cand_id}.json").exists()


def test_promotion_service_blocks_unhealthy_candidate_zero_copies(service_env):
    """Candidate không đạt tiêu chuẩn bị BLOCKED, 0 file được copy sang champion."""
    svc, staging_dir, champion_dir = service_env

    cand_id = "MB_m2_match2_bad"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    audit = staging_dir / f"{cand_id}_audit.json"

    with open(thr, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "stream": "match2", "region": "MB"}, f)
    with open(weights, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1]}, f)

    from src.mlops.promotion_gate import resolve_candidate_bundle
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)

    # Audit lỗ vốn
    audit_payload = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "status": "FAIL",
        "production_safe": False,
        "net_pnl": -100_000.0,
    }
    with open(audit, "w", encoding="utf-8") as f:
        json.dump(audit_payload, f)

    op = svc.promote_candidate(cand_id)

    assert op.state == PromotionState.BLOCKED
    assert ReasonCode.MALFORMED_AUDIT in op.reason_codes or ReasonCode.NEGATIVE_OR_ZERO_PNL in op.reason_codes

    # 0 file được copy sang models_champion/
    assert not (champion_dir / f"{cand_id}_threshold.json").exists()
    assert not (champion_dir / f"{cand_id}.json").exists()
