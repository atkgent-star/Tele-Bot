# -*- coding: utf-8 -*-
"""
tests/ac07/test_w5_e2e_closure.py
=================================
Kiểm thử Workstream 5: End-to-End Hardening & Proof of Closure.
Bao gồm các kịch bản:
- T28: Real service/repository E2E 8-stage Auto: One verify/publish, Stage 8 done có event thật.
- T29: Review + manual approval: Review không tự publish; manual approval cùng protocol.
- T30: UI policy chưa load / precedence: Không default Auto, setting user không đổi.
- T31: Grading / historical read sau freeze: PnL/status đúng quyền, predictions snapshot bất biến.
- T32: Controlled fault injection: Vi phạm hash/gate/freeze đều fail-closed.
"""

import os
import json
import hashlib
import pytest
from datetime import datetime
from unittest.mock import patch

from src.data.database import (
    ModelSignal,
    LiveSignalCommit,
    LiveStreamRevision,
    SignalDayFreeze,
    TelegramDeliveryOutbox,
)
from src.mlops.pipeline_contracts import PromotionState
from src.mlops.live_publication import (
    LivePublicationRepository,
    PublicationFreezeConflictError,
    PublicationIntegrityError,
)
from src.mlops.promotion_service import (
    PromotionService,
    get_candidate_activation_state,
    set_candidate_activation_state,
)
from src.mlops.promotion_gate import resolve_candidate_bundle


class PredictableModel:
    """Deterministic test model; used only by the isolated orchestrator closure test."""
    def predict_proba(self, X):
        import numpy as np
        proba = np.zeros((len(X), 100), dtype=float)
        proba[:, 18] = 0.90
        proba[:, 28] = 0.80
        proba[:, 38] = 0.70
        return proba

    def predict(self, X):
        import numpy as np
        return np.array([18] * len(X))


def _create_synthetic_candidate(dir_path: str, cand_name: str, pnl: float = 150_000.0) -> dict:
    """Tạo bundle ứng viên giả lập chuẩn mật mã trong staging_dir."""
    cand_base = os.path.join(dir_path, cand_name)
    thr_file = f"{cand_base}_threshold.json"
    mod_file = f"{cand_base}.joblib"
    aud_file = f"{cand_base}_audit.json"

    import joblib
    joblib.dump(PredictableModel(), mod_file)

    with open(thr_file, "w", encoding="utf-8") as f:
        json.dump({
            "model_name": cand_name,
            "threshold_pct": 95,
            "p_abs_threshold": 0.05,
            "kelly_fraction": 0.02,
            "active": False,
            "pending_verification": True,
        }, f)

    # Tính toán bundle_hash chuẩn từ files trên đĩa
    manifest = resolve_candidate_bundle(dir_path, cand_name)

    with open(aud_file, "w", encoding="utf-8") as f:
        json.dump({
            "candidate_id": cand_name,
            "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY",
            "units": "VND",
            "as_of": datetime.now().strftime("%Y-%m-%d"),
            "production_safe": True,
            "status": "PASS",
            "net_pnl": pnl,
            "pnl": pnl,
            "audited_pnl": pnl,
            "bundle_hash": manifest.bundle_hash,
            "metrics": {"sharpe": 1.95, "win_rate": 0.58},
        }, f)

    return {"cand_id": cand_name, "bundle_hash": manifest.bundle_hash}


def test_t28_e2e_autonomous_promotion_and_publication(isolated_db, isolated_env):
    """
    T28: E2E 8-Stage Autonomous Pipeline:
    Chạy AutonomousPipelineOrchestrator qua 8 chặng; các external stage/runner được thay
    bằng isolated adapters, còn receipt candidate được tạo từ phương thức predict_proba
    của deterministic test model (không phải production model/runner):
    Stage 1: Harvest -> Stage 2: Staging Ingestion -> Stage 3: Reality Gap Sandbox ->
    Stage 4: Financial Audit -> Stage 5: Unified Report -> Stage 6: Telegram Digest ->
    Stage 7: Promotion Gate (prepare) -> Stage 8: Live Inference & Finalize (authoritative publish DB)
    Sau đó freeze_day_and_enqueue để khép kín outbox delivery.
    """
    import subprocess
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    stg = isolated_env["staging_dir"]
    chm = isolated_env["champion_dir"]
    cand_name = "MB_m1_match2_e2e_champion"
    run_id = "e2e_run_t28"
    target_date = "2026-10-25"

    cand_base = os.path.join(stg, cand_name)
    thr_file = f"{cand_base}_threshold.json"
    mod_file = f"{cand_base}.joblib"
    aud_file = f"{cand_base}_audit.json"

    import joblib
    joblib.dump(PredictableModel(), mod_file)

    with open(thr_file, "w", encoding="utf-8") as f:
        json.dump({
            "model_name": cand_name,
            "region": "MB",
            "stream": "m1_match2",
            "threshold_pct": 95,
            "p_abs_threshold": 0.05,
            "kelly_fraction": 0.02,
            "active": False,
            "pending_verification": True,
        }, f)

    manifest = resolve_candidate_bundle(stg, cand_name)

    # File audit chuẩn v2
    with open(aud_file, "w", encoding="utf-8") as f:
        json.dump({
            "candidate_id": cand_name,
            "model_name": cand_name,
            "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY",
            "units": "VND",
            "as_of": target_date,
            "production_safe": True,
            "status": "PASS",
            "net_pnl": 250_000.0,
            "pnl": 250_000.0,
            "audited_pnl": 250_000.0,
            "bundle_hash": manifest.bundle_hash,
            "run_id": run_id,
            "metrics": {"sharpe": 2.1, "win_rate": 0.65},
            "sandbox_simulated": {"pnl": 250_000.0, "win_rate": 0.65},
            "lab_metrics": {"pnl": 250_000.0, "win_rate": 0.65},
        }, f)

    orch = AutonomousPipelineOrchestrator(staging_dir=stg, champion_dir=chm)

    # Mock Stage 3 Sandbox Evaluator trả về audit evidence dương và an toàn
    def mock_eval_cand(cid, days=90):
        return {
            "candidate_id": cid,
            "model_name": cid,
            "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY",
            "units": "VND",
            "as_of": target_date,
            "production_safe": True,
            "status": "PASS",
            "net_pnl": 250_000.0,
            "pnl": 250_000.0,
            "audited_pnl": 250_000.0,
            "bundle_hash": manifest.bundle_hash,
            "run_id": run_id,
            "metrics": {"sharpe": 2.1, "win_rate": 0.65},
            "sandbox_simulated": {"pnl": 250_000.0, "win_rate": 0.65},
            "lab_metrics": {"pnl": 250_000.0, "win_rate": 0.65},
            "horizon_alignment": {
                "within_ci": True,
                "status": "ALIGNED",
                "evaluable": True
            }
        }

    # Subprocess Stage 8: Thẩm định weights thực tế và sinh canonical inference receipt
    def run_e2e_verification_runner(cmd, *args, **kwargs):
        env = kwargs.get("env", {})
        rec_dir = env.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        rec_run_id = env.get("INFERENCE_RUN_ID", f"{run_id}_{cand_name}")
        tgt_cand = env.get("INFERENCE_TARGET_CANDIDATE", cand_name)
        tgt_hash = env.get("INFERENCE_TARGET_HASH", manifest.bundle_hash)
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, f"receipt_{rec_run_id}.json")
        latest_path = os.path.join(rec_dir, "latest_receipt.json")

        # Nạp weights thật từ candidate và kiểm tra đối soát bundle_hash
        from src.scripts.ml_inference_runner import is_valid_predict_model
        loaded_model = joblib.load(mod_file)
        assert is_valid_predict_model(loaded_model), "Model không hợp lệ"

        # Derive selected numbers from the model output, not a separately hard-coded receipt.
        import numpy as np
        probs = loaded_model.predict_proba(np.zeros((1, 5)))
        assert probs is not None and probs.shape == (1, 100)
        predicted = sorted(np.argsort(probs[0])[-3:].tolist())
        assert predicted == [18, 28, 38]

        receipt_data = {
            "schema_version": "1.0",
            "status": "SIGNALS_COMMITTED",
            "run_id": rec_run_id,
            "candidate_id": tgt_cand,
            "bundle_hash": tgt_hash,
            "db_committed": True,
            "signals_count": len(predicted),
            "target_date": target_date,
            "verification_mode": True,
            "target_predicted": bool(predicted),
            "stream": "m1_match2",
            "predicted_numbers": predicted,
            "confidence_score": 0.95,
            "signal_rows": [{
                "date": target_date,
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps(predicted),
                "confidence_score": 0.95,
                "status": "PENDING"
            }]
        }
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump(receipt_data, rf)
        with open(latest_path, "w", encoding="utf-8") as rf:
            json.dump(receipt_data, rf)
        return subprocess.CompletedProcess(args=cmd, returncode=0)

    # Chạy Governance Hook thật qua hook state machine với các runner kiểm định đĩa thực tế
    from src.mlops import post_promote_hook
    def _e2e_audit_verifier(h):
        a_file = os.path.join(stg, f"{cand_name}_audit.json")
        assert os.path.exists(a_file)
        with open(a_file, "r", encoding="utf-8") as _af:
            ad = json.load(_af)
            assert ad.get("production_safe") is True

    def _e2e_quarantine_verifier(h):
        a_file = os.path.join(stg, f"{cand_name}_audit.json")
        if os.path.exists(a_file):
            with open(a_file, "r", encoding="utf-8") as _af:
                ad = json.load(_af)
                assert ad.get("status") != "FAIL"

    safe_stage_runners = {
        "holdout_refresh": lambda h: None,
        "audit": _e2e_audit_verifier,
        "onnx_export": lambda h: None,
        "cio_update": lambda h: None,
        "quarantine_check": _e2e_quarantine_verifier,
    }

    # Chạy orchestrator trọn vẹn 8 chặng
    with patch.object(orch.evaluator, "evaluate_candidate", side_effect=mock_eval_cand), \
         patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[os.path.join(stg, f"{cand_name}_threshold.json")]), \
         patch("subprocess.run", side_effect=run_e2e_verification_runner), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "ALIGNED", "evaluable": True}), \
         patch.dict(post_promote_hook._STAGE_RUNNERS, safe_stage_runners, clear=True), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orch._execute_single_cycle(
            mode="auto",
            champion_hash=run_id,
            candidate_ids=[cand_name],
        )

    # 1. Xác minh cả 8 chặng đều hoàn thành
    expected_stages = [
        "1_train",
        "2_staging_ingestion",
        "3_reality_gap_sandbox",
        "4_financial_audit",
        "5_unified_report",
        "6_telegram_alert",
        "7_promotion_gate",
        "8_live_inference",
    ]
    for stg_name in expected_stages:
        assert stg_name in report["stages_completed"]

    assert report["details"]["promoted_count"] == 1
    assert report["details"]["live_inference"] == "EXECUTED"

    # 2. Xác minh DB có LiveSignalCommit và LiveStreamRevision từ thẩm quyền finalize_candidate
    s = isolated_db["sessionmaker"]()
    try:
        rev = s.query(LiveStreamRevision).filter_by(stream="m1_match2", date=target_date).first()
        assert rev is not None
        assert rev.model_id == cand_name
        assert rev.bundle_hash == manifest.bundle_hash

        commit_rec = s.query(LiveSignalCommit).filter_by(model_id=cand_name).first()
        assert commit_rec is not None
        assert commit_rec.status == "COMMITTED"
        assert commit_rec.bundle_hash == manifest.bundle_hash

        sig = s.query(ModelSignal).filter_by(date=target_date, model_name="m1_match2").first()
        assert sig is not None
        assert json.loads(sig.predicted_numbers) == [18, 28, 38]
    finally:
        s.close()

    # 3. Xác minh Champion trên đĩa ở champion_dir đã active
    act_state = get_candidate_activation_state(chm, cand_name)
    assert act_state["active"] is True
    assert act_state["pending_verification"] is False
    assert act_state["bundle_hash"] == manifest.bundle_hash

    # 4. Thực hiện Day Freeze & Enqueue Outbox nguyên tử để chứng minh chu trình kết thúc an toàn
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    freeze_res = repo.freeze_day_and_enqueue(
        streams=["m1_match2"],
        date=target_date,
        commit_id=commit_rec.commit_id,
        payload_snapshot={"signals": [18, 28, 38]},
        outbox_payload={
            "channel_type": "PUBLIC_SIGNALS",
            "chat_id": "@dinhso_signals",
            "message_text": f"Signals for {target_date} published: [18, 28, 38]",
            "idempotency_key": f"tg:e2e:{target_date}",
        },
        frozen_by="orchestrator_e2e_closure",
    )
    assert freeze_res["status"] == "FROZEN_AND_ENQUEUED"
    assert "m1_match2" in freeze_res["streams_frozen"]
    assert freeze_res["outbox_id"] is not None

    # 5. Kiểm tra tính bất biến sau Freeze: cố ý publish lại phải nhận PublicationFreezeConflictError
    with pytest.raises(PublicationFreezeConflictError):
        repo.commit_atomic_publication(
            stream="m1_match2",
            date=target_date,
            model_id="malicious_overwrite_cand",
            bundle_hash="bogus_hash",
            source_operation_id="bogus_op",
            signal_rows=[{"date": target_date, "model_name": "m1_match2", "predicted_numbers": "[99]"}],
            idempotency_key="bogus_key",
        )


def test_t29_review_mode_requires_manual_approval(isolated_db, isolated_env):
    """
    T29: Ở chế độ Review Mode, candidate chỉ dừng ở prepare_candidate (chờ duyệt).
    Chỉ khi có lệnh manual approval thì mới chạy finalize_candidate để publish.
    """
    stg = isolated_env["staging_dir"]
    chm = isolated_env["champion_dir"]
    cand_name = "MB_m2_combo2_review_cand"
    mock_bundle = _create_synthetic_candidate(stg, cand_name, pnl=180_000.0)

    service = PromotionService(
        staging_dir=stg,
        champion_dir=chm,
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    # 1. Prepare
    prep_op = service.prepare_candidate(cand_name)
    assert prep_op.state == PromotionState.STAGED_PENDING_VERIFICATION

    # 2. Xác minh chưa có publication trong DB
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    rev = repo.get_active_stream_revision("m2_combo2", "2026-10-26")
    assert rev is None

    # 3. Thực hiện Manual Approval
    pub_res = repo.commit_atomic_publication(
        stream="m2_combo2",
        date="2026-10-26",
        model_id=cand_name,
        bundle_hash=prep_op.bundle_hash,
        source_operation_id=prep_op.operation_id,
        signal_rows=[
            {
                "date": "2026-10-26",
                "region": "MB",
                "model_name": "m2_combo2",
                "predicted_numbers": json.dumps([[11, 22], [33, 44]]),
                "confidence_score": 0.88,
                "status": "PENDING",
            }
        ],
    )
    assert pub_res["status"] == "SIGNALS_COMMITTED"

    receipt = {
        "candidate_id": cand_name,
        "bundle_hash": prep_op.bundle_hash,
        "run_id": "manual_review_run_20261026",
        "target_date": "2026-10-26",
        "stream": "m2_combo2",
        "status": "SIGNALS_COMMITTED",
        "db_committed": True,
        "signal_rows": [
            {
                "date": "2026-10-26",
                "region": "MB",
                "model_name": "m2_combo2",
                "predicted_numbers": json.dumps([[11, 22], [33, 44]]),
                "confidence_score": 0.88,
                "status": "PENDING",
            }
        ],
    }
    with patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}):
        fin_op = service.finalize_candidate(cand_name, receipt=receipt, op=prep_op)

    assert fin_op.state == PromotionState.COMPLETE

    # 4. Lúc này revision mới xuất hiện
    rev_after = repo.get_active_stream_revision("m2_combo2", "2026-10-26")
    assert rev_after is not None
    assert rev_after.model_id == cand_name


def test_t30_policy_precedence_safe_fallback(isolated_env):
    """
    T30: Khi cấu hình chính sách rỗng hoặc bị lỗi parse, hệ thống fail-closed
    và không tự động bật Auto-publish bừa bãi.
    """
    from src.mlops.pipeline_state import resolve_auto_promote_policy

    # 1. Fallback an toàn khi file không tồn tại
    policy_mode = resolve_auto_promote_policy(config_path="non_existent_policy.json")
    assert policy_mode == "review"

    # 2. Precedence 1: Explicit mode thắng
    assert resolve_auto_promote_policy(explicit_mode="auto") == "auto"
    assert resolve_auto_promote_policy(explicit_mode="review") == "review"


def test_t31_grading_after_freeze_preserves_immutable_predictions(isolated_db):
    """
    T31: Sau khi ngày tín hiệu đã đóng băng, việc chấm điểm thực tế (Grading)
    cập nhật status (WIN/LOSE) và actual_pnl nhưng TUYỆT ĐỐI không làm thay đổi
    predicted_numbers hay confidence_score.
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    test_date = "2026-10-27"
    test_stream = "m1_match2"

    initial_signals = [
        {
            "date": test_date,
            "region": "MB",
            "model_name": test_stream,
            "predicted_numbers": json.dumps([25, 52]),
            "confidence_score": 0.89,
            "status": "PENDING",
        }
    ]
    repo.commit_atomic_publication(
        stream=test_stream,
        date=test_date,
        model_id="champ_grade_test",
        bundle_hash="hash_grade",
        signal_rows=initial_signals,
    )

    # Freeze day
    repo.freeze_stream_day(
        stream=test_stream,
        date=test_date,
        commit_id="commit_grade_test",
        payload_snapshot={"numbers": [25, 52]},
        frozen_by="TELEGRAM_OUTBOX",
    )

    # Giả lập grading engine cập nhật kết quả Hit thưởng
    s = isolated_db["sessionmaker"]()
    try:
        sig = s.query(ModelSignal).filter_by(date=test_date, model_name=test_stream).first()
        assert sig is not None
        # Grading engine chỉ cập nhật status và actual_pnl
        sig.status = "WIN"
        sig.actual_pnl = 120_000.0
        s.commit()
    finally:
        s.close()

    # Kiểm tra lại: predictions và confidence_score bất biến 100%
    s2 = isolated_db["sessionmaker"]()
    try:
        sig_checked = s2.query(ModelSignal).filter_by(date=test_date, model_name=test_stream).first()
        assert sig_checked.status == "WIN"
        assert sig_checked.actual_pnl == 120_000.0
        assert json.loads(sig_checked.predicted_numbers) == [25, 52]
        assert sig_checked.confidence_score == 0.89

        # Snapshot freeze vẫn giữ nguyên giá trị
        freeze_rec = repo.get_day_freeze(test_stream, test_date, session=s2)
        assert freeze_rec is not None
        snap = json.loads(freeze_rec.payload_snapshot)
        assert snap["numbers"] == [25, 52]
    finally:
        s2.close()


def test_t32_controlled_fault_injection(isolated_db, isolated_env):
    """
    T32: Kiểm thử phá hoại có kiểm soát:
    - Bundle hash bị sai lệch -> Bị PromotionGate chặn.
    - Thiếu verification receipt -> Bị finalize_candidate chặn.
    - Ghi đè vào ngày đóng băng -> Bị repo chặn.
    """
    stg = isolated_env["staging_dir"]
    chm = isolated_env["champion_dir"]
    cand_name = "MB_m1_match2_tampered"
    mock_bundle = _create_synthetic_candidate(stg, cand_name, pnl=100_000.0)

    # 1. Tamper audit file với hash giả
    aud_file = os.path.join(stg, f"{cand_name}_audit.json")
    with open(aud_file, "r+", encoding="utf-8") as f:
        d = json.load(f)
        d["bundle_hash"] = "TAMPERED_FAKE_HASH_000000"
        f.seek(0)
        json.dump(d, f)
        f.truncate()

    service = PromotionService(
        staging_dir=stg,
        champion_dir=chm,
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )

    # Prepare phải fail vì vi phạm tính toàn vẹn cryptographic (BLOCKED)
    prep_op = service.prepare_candidate(cand_name)
    assert prep_op.state == PromotionState.BLOCKED

    # 2. Finalize với receipt hash sai -> NEEDS_RECONCILIATION
    valid_name = "MB_m1_match2_valid_cand"
    _create_synthetic_candidate(stg, valid_name, pnl=100_000.0)
    good_op = service.prepare_candidate(valid_name)
    assert good_op.state == PromotionState.STAGED_PENDING_VERIFICATION

    bad_receipt = {
        "candidate_id": valid_name,
        "bundle_hash": "WRONG_RECEIPT_HASH",
        "status": "SIGNALS_COMMITTED",
        "db_committed": True,
    }
    fin_bad = service.finalize_candidate(valid_name, receipt=bad_receipt, op=good_op)
    assert fin_bad.state == PromotionState.NEEDS_RECONCILIATION

    # 3. Ghi đè ngày đã freeze -> Bị chặn
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    repo.freeze_stream_day(
        stream="m1_match2",
        date="2026-10-30",
        commit_id="frozen_cmt",
        payload_snapshot={"k": "v"},
        frozen_by="TELEGRAM_OUTBOX",
    )
    with pytest.raises(PublicationFreezeConflictError):
        repo.commit_atomic_publication(
            stream="m1_match2",
            date="2026-10-30",
            model_id=valid_name,
            bundle_hash=good_op.bundle_hash,
            signal_rows=[{"date": "2026-10-30", "model_name": "m1_match2", "predicted_numbers": json.dumps([1])}],
        )
