# -*- coding: utf-8 -*-
"""
tests/ac07/test_w3_promotion_protocol.py — Test suite for W3 One Promotion Protocol.
====================================================================================
Kiểm thử các invariant:
- I04: Transactional Closure Gate
- I08: Atomic Staging Transition
- I09: Failure-Induced Poisoning Isolation
- I15: Dual-Mode Determinism
"""

import os
import json
import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock

from src.mlops.pipeline_contracts import PromotionState, ReasonCode, PromotionOperation
from src.mlops.promotion_gate import resolve_candidate_bundle
from src.mlops.promotion_service import (
    PromotionService,
    get_candidate_activation_state,
    set_candidate_activation_state,
)


class ProtocolTestModel:
    def predict_proba(self, X):
        import numpy as np
        return np.tile(np.array([[0.1, 0.9]]), (len(X), 1))

    def predict(self, X):
        import numpy as np
        return np.ones(len(X), dtype=int)


@pytest.fixture
def mock_candidate_bundle(isolated_env):
    """Tạo bundle ứng viên giả lập chuẩn mật mã trong staging_dir."""
    staging_dir = isolated_env["staging_dir"]
    cand_id = "MB_m1_match2_cand_test01"

    thr_data = {
        "model_name": cand_id,
        "thr_pct": 95,
        "p_abs": 0.05,
        "kelly": 0.02,
        "active": True,
        "pending_verification": False,
    }
    with open(os.path.join(staging_dir, f"{cand_id}_threshold.json"), "w", encoding="utf-8") as f:
        json.dump(thr_data, f)

    import joblib
    joblib.dump(ProtocolTestModel(), os.path.join(staging_dir, f"{cand_id}.joblib"))

    # Tính toán bundle_hash chuẩn từ files trên đĩa
    from src.mlops.promotion_gate import resolve_candidate_bundle
    manifest = resolve_candidate_bundle(staging_dir, cand_id)

    audit_data = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "ONCE_PER_DAY",
        "units": "VND",
        "net_pnl": 150000.0,
        "audited": {"pnl": 150000.0, "win_rate": 0.65},
        "sandbox_simulated": {"pnl": 150000.0},
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "created_at": datetime.now().isoformat(),
    }
    with open(os.path.join(staging_dir, f"{cand_id}_audit.json"), "w", encoding="utf-8") as f:
        json.dump(audit_data, f)

    return {"cand_id": cand_id, "bundle_hash": manifest.bundle_hash}


def test_t14_prepare_candidate_staged_pending(isolated_env, mock_candidate_bundle):
    """T14 / I08: prepare_candidate đưa file vào champion_dir nhưng chưa kích hoạt."""
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    cand_id = mock_candidate_bundle["cand_id"]
    op = service.prepare_candidate(cand_id)

    assert op.state == PromotionState.STAGED_PENDING_VERIFICATION
    assert op.candidate_id == cand_id
    assert len(op.files_copied) > 0

    # Kiểm tra trạng thái vận hành trên đĩa
    act_state = get_candidate_activation_state(isolated_env["champion_dir"], cand_id)
    assert act_state["active"] is False
    assert act_state["pending_verification"] is True


def test_t15_finalize_candidate_activation(isolated_env, mock_candidate_bundle, isolated_db):
    """T15 / I04: finalize_candidate hoàn tất kích hoạt sau khi hook và receipt thành công."""
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    cand_id = mock_candidate_bundle["cand_id"]
    prep_op = service.prepare_candidate(cand_id)
    assert prep_op.state == PromotionState.STAGED_PENDING_VERIFICATION

    # Giả lập receipt hợp lệ
    receipt = {
        "candidate_id": cand_id,
        "bundle_hash": prep_op.bundle_hash,
        "run_id": "run_t15_test",
        "target_date": "2026-10-04",
        "stream": "m1_match2",
        "status": "SUCCESS_GENERATED",
        "db_committed": True,
        "signals_count": 1,
        "signal_rows": [
            {
                "date": "2026-10-04",
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps([11, 22]),
                "confidence_score": 0.85,
                "status": "PENDING",
            }
        ]
    }

    with patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}):
        with patch("src.mlops.post_promote_hook.notify_inference_server_reload", return_value=True):
            fin_op = service.finalize_candidate(cand_id, receipt=receipt, op=prep_op)

    assert fin_op.state == PromotionState.COMPLETE
    act_state = get_candidate_activation_state(isolated_env["champion_dir"], cand_id)
    assert act_state["active"] is True
    assert act_state["pending_verification"] is False


def test_t16_finalize_hash_mismatch_rollback(isolated_env, mock_candidate_bundle):
    """T16 / I09: finalize_candidate rollback khi receipt có bundle_hash không khớp."""
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    cand_id = mock_candidate_bundle["cand_id"]
    prep_op = service.prepare_candidate(cand_id)

    # Receipt có bundle hash sai lệch
    bad_receipt = {
        "candidate_id": cand_id,
        "bundle_hash": "WRONG_HASH_000000",
        "status": "SUCCESS_GENERATED",
        "db_committed": True,
    }

    with patch.object(service, "rollback_candidate_operation", wraps=service.rollback_candidate_operation) as mock_rb:
        fin_op = service.finalize_candidate(cand_id, receipt=bad_receipt, op=prep_op)
        assert fin_op.state == PromotionState.NEEDS_RECONCILIATION
        assert mock_rb.called


def test_t17_finalize_hook_failed_rollback(isolated_env, mock_candidate_bundle):
    """T17: finalize_candidate rollback khi governance hook báo FAILED."""
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    cand_id = mock_candidate_bundle["cand_id"]
    prep_op = service.prepare_candidate(cand_id)

    receipt = {
        "candidate_id": cand_id,
        "bundle_hash": prep_op.bundle_hash,
        "run_id": "run_t17_test",
        "target_date": "2026-10-04",
        "stream": "m1_match2",
        "status": "SUCCESS_GENERATED",
        "db_committed": True,
        "signals_count": 1,
        "signal_rows": [
            {
                "date": "2026-10-04",
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps([11, 22]),
                "confidence_score": 0.85,
                "status": "PENDING",
            }
        ]
    }

    with patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "FAILED", "error": "Hook timeout"}):
        fin_op = service.finalize_candidate(cand_id, receipt=receipt, op=prep_op)

    assert fin_op.state == PromotionState.NEEDS_RECONCILIATION
    assert "Hook timeout" in str(fin_op.error_message)


def test_t18_reconcile_operation_cleanup(isolated_env, mock_candidate_bundle):
    """T18: reconcile_operation dọn dẹp các files bị kẹt ở STAGED_PENDING_VERIFICATION."""
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    cand_id = mock_candidate_bundle["cand_id"]
    prep_op = service.prepare_candidate(cand_id)

    copied_f = os.path.join(isolated_env["champion_dir"], f"{cand_id}.joblib")
    assert os.path.exists(copied_f)

    # Chạy reconcile
    ok = service.reconcile_operation(prep_op)
    assert ok is True
    assert not os.path.exists(copied_f)


def test_t19_promote_candidate_wrapper(isolated_env, mock_candidate_bundle, isolated_db):
    """
    T19 / Spec dòng 113:
    Khi execute_inference=False hoặc thiếu receipt: promote_candidate bắt buộc dừng ở
    STAGED_PENDING_VERIFICATION với lý do INFERENCE_REQUIRED, không active.
    Chỉ khi cung cấp receipt thẩm định hợp lệ mới được chuyển sang COMPLETE (active=True).
    """
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    cand_id = mock_candidate_bundle["cand_id"]

    # Pha 1: execute_inference=False -> Dừng ở STAGED_PENDING_VERIFICATION, KHÔNG COMPLETE
    op = service.promote_candidate(cand_id, skip_hook=False, execute_inference=False)
    assert op.state == PromotionState.STAGED_PENDING_VERIFICATION
    assert op.error_message == "INFERENCE_REQUIRED"
    act_state = get_candidate_activation_state(isolated_env["champion_dir"], cand_id)
    assert act_state["active"] is False

    # Pha 2: Cung cấp verification receipt hợp lệ -> Chuyển sang COMPLETE
    manifest = resolve_candidate_bundle(isolated_env["champion_dir"], cand_id)
    valid_receipt = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "run_id": "run_t19_verify",
        "target_date": "2026-10-04",
        "stream": "m1_match2",
        "signal_rows": [{
            "date": "2026-10-04",
            "region": "MB",
            "model_name": "m1_match2",
            "predicted_numbers": json.dumps([11, 22]),
            "confidence_score": 0.85,
            "status": "PENDING"
        }]
    }

    with patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}):
        with patch("src.mlops.post_promote_hook.notify_inference_server_reload", return_value=True):
            op_complete = service.promote_candidate(cand_id, receipt=valid_receipt)

    assert op_complete.state == PromotionState.COMPLETE
    act_state_final = get_candidate_activation_state(isolated_env["champion_dir"], cand_id)
    assert act_state_final["active"] is True
    assert act_state_final["pending_verification"] is False


def test_t20_pipeline_stage7_uses_prepare_candidate():
    """T20: Xác nhận Stage 7 trong autonomous_pipeline.py gọi prepare_candidate không có cờ bypass."""
    pipeline_file = "src/mlops/autonomous_pipeline.py"
    with open(pipeline_file, "r", encoding="utf-8") as f:
        content = f.read()

    assert "promo_service.prepare_candidate(cand_base)" in content
    assert "skip_hook=True" not in content
    assert "execute_inference=False" not in content
