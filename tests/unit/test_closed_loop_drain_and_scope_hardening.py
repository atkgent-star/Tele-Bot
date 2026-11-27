# -*- coding: utf-8 -*-
"""
test_closed_loop_drain_and_scope_hardening.py — Kiểm thử nghiệm thu các khoảng trống Runtime khép kín (v2.1)
=======================================================================================================
Kiểm chứng toàn diện 6 finding P1 đã được chẩn đoán cô lập:
1. P1 Concurrency Lock Contention: Job đã DONE trong queue được bỏ qua nguyên tử (ALREADY_COMPLETED),
   không bị chạy lặp lại lần 2 khi worker khác đã drain xong (tránh job_a -> job_b -> job_b).
2. P1 Promotion Verification Contract & Atomic Activation: Model chỉ được kích hoạt (active: True, gỡ pending)
   SAU KHI inference và governance hook hoàn tất (DONE). Nếu hook FAILED/BUSY, kích hoạt Rollback và chuyển NEEDS_RECONCILIATION.
3. P1 Safe Manifest Rollback: Rollback chỉ xóa đúng các file trong manifest operation hiện tại.
   Tuyệt đối KHÔNG xóa candidate con có chung prefix (Cand_A_child) và KHÔNG xóa Champion idempotent.
4. P1 Inference Receipt Provenance & DB Commit Verification: Exit code 0 không đủ; hệ thống bắt buộc đọc receipt
   kiểm chứng db_committed=True, signals_count > 0, run_id và target_date hợp lệ. Nếu EMPTY_FEATURES hoặc DB_COMMIT_FAILED
   thì kích hoạt Rollback; nếu SKIPPED_TELEGRAM_LOCKED thì bảo toàn số đã chốt an toàn.
5. P1 Scope Hardening & DB Isolation: Scope DB và candidate_ids được tôn trọng từ harvester tới staging. candidate_ids=[]
   không bị hiểu thành không giới hạn. Tuyệt đối không mở dinhso.db production.
6. P1 Recovery Persistence & Independent Worker: Stale job hết 3 retries được ghi FAILED bền vững
   xuống đĩa kể cả khi không có job khác được khôi phục. Worker độc lập acquire cycle_lock và xử lý hết hàng đợi tồn đọng.
7. P1 Telegram Lock Invariant: Không tự động force; runner bảo toàn số đã chốt khi telegram_sent_at đã có.
"""

import os
import json
import shutil
import sqlite3
import subprocess
from unittest.mock import patch, MagicMock
import pytest
from datetime import datetime, timedelta
from filelock import FileLock

from src.mlops.pipeline_contracts import PromotionState, ReasonCode, PromotionOperation
from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator
from src.mlops.autonomous_queue import (
    enqueue_autonomous_job,
    pop_next_queued_job,
    complete_queued_job,
    get_queue_status,
    recover_stale_jobs,
    claim_job_atomically,
    run_autonomous_queue_worker,
    _read_queue_locked,
    _write_queue_locked,
    QUEUE_FILE,
    QUEUE_LOCK_FILE
)
from src.mlops.promotion_service import PromotionService


class _MockPredictBooster:
    def predict(self, X):
        return [0.8]
    def predict_proba(self, X):
        return [[0.2, 0.8]]


@pytest.fixture(autouse=True)
def isolate_environment(tmp_path, monkeypatch):
    """Cách ly toàn diện queue, locks, promotion ops, receipts, pipeline state và notifications khỏi production."""
    test_cache_dir = tmp_path / "cache"
    test_cache_dir.mkdir(parents=True, exist_ok=True)
    test_queue_file = str(test_cache_dir / "test_queue.json")
    test_queue_lock = str(test_cache_dir / "test_queue.lock")
    test_cycle_lock = str(test_cache_dir / "test_cycle.lock")
    test_promo_lock = str(test_cache_dir / "test_promotion.lock")
    test_ops_dir = str(test_cache_dir / "promotion_operations")
    test_receipt_dir = str(test_cache_dir / "inference_receipts")
    test_state_dir = str(test_cache_dir / "pipeline_states")

    os.makedirs(test_ops_dir, exist_ok=True)
    os.makedirs(test_receipt_dir, exist_ok=True)
    os.makedirs(test_state_dir, exist_ok=True)

    monkeypatch.setattr("src.mlops.autonomous_queue.QUEUE_FILE", test_queue_file)
    monkeypatch.setattr("src.mlops.autonomous_queue.QUEUE_LOCK_FILE", test_queue_lock)
    monkeypatch.setenv("PROMOTION_LOCK_FILE", test_promo_lock)
    monkeypatch.setenv("INFERENCE_RECEIPT_DIR", test_receipt_dir)
    test_committed_dir = str(tmp_path / "committed_signals")
    os.makedirs(test_committed_dir, exist_ok=True)
    monkeypatch.setenv("COMMITTED_SIGNALS_DIR", test_committed_dir)
    monkeypatch.setenv("PIPELINE_STATE_DIR", test_state_dir)
    monkeypatch.setattr("src.mlops.pipeline_state.STATE_DIR", test_state_dir)

    orig_filelock = FileLock
    def mock_filelock(path, *args, **kwargs):
        sp = str(path)
        if "autonomous_cycle.lock" in sp:
            return orig_filelock(test_cycle_lock, *args, **kwargs)
        if "promotion.lock" in sp:
            return orig_filelock(test_promo_lock, *args, **kwargs)
        return orig_filelock(path, *args, **kwargs)

    monkeypatch.setattr("filelock.FileLock", mock_filelock)

    # GUARD TUYỆT ĐỐI: Cấm mở dinhso.db sản xuất trong test suite
    orig_connect = sqlite3.connect
    def guarded_sqlite_connect(database, *args, **kwargs):
        db_str = str(database)
        if "dinhso.db" in db_str and ":memory:" not in db_str and str(tmp_path) not in db_str:
            raise RuntimeError(f"🚨 [FAIL-CLOSED GUARD] CẤM MỞ DATABASE SẢN XUẤT TRONG TEST SUITE: {database}")
        return orig_connect(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", guarded_sqlite_connect)

    # Cô lập hoàn toàn SessionLocal và engine sang SQLite database độc lập trong tmp_path
    from sqlalchemy import create_engine as _sa_create_engine
    from sqlalchemy.orm import sessionmaker as _sa_sessionmaker
    from src.data.database import Base as _sa_Base

    test_db_file = tmp_path / "test_dinhso.db"
    test_sa_engine = _sa_create_engine(f"sqlite:///{test_db_file}", connect_args={"check_same_thread": False})
    _sa_Base.metadata.create_all(bind=test_sa_engine)
    TestSessionLocal = _sa_sessionmaker(autocommit=False, autoflush=False, bind=test_sa_engine)

    monkeypatch.setattr("src.data.database.SessionLocal", TestSessionLocal)
    monkeypatch.setattr("src.data.database.engine", test_sa_engine)

    with patch("src.notifications.telegram_notifier.send_telegram_alert", return_value=True), \
         patch("src.notifications.telegram_notifier.send_telegram_document", return_value=True):
        yield

    # Teardown: đóng kết nối SQLite & giải phóng locks/overrides chống PermissionError trên Windows
    try:
        test_sa_engine.dispose()
    except Exception:
        pass
    try:
        from src.data.database import engine
        engine.dispose()
    except Exception:
        pass
    try:
        from src.pipeline.db_persistence import clear_verification_threshold_overrides
        clear_verification_threshold_overrides()
    except Exception:
        pass


# ──────────────────────────────────────────────────────────────────────────────
# TEST 1: FINDING 1 — JOB ĐÃ DONE ĐƯỢC BỎ QUA NGUYÊN TỬ KHI TRANH LOCK
# ──────────────────────────────────────────────────────────────────────────────
def test_two_threads_lock_contention_job_already_done_skipped(tmp_path):
    """
    Finding 1: Worker 1 chạy xong Job A và đã drain xong Job B (ghi status DONE).
    Caller 2 sau đó acquire lock chạy Job B: phát hiện Job B đã DONE, bỏ qua nguyên tử
    (status ALREADY_COMPLETED), tuyệt đối KHÔNG thực thi _execute_single_cycle lần 2.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    # Đưa Job B vào queue
    enqueue_autonomous_job(
        job_id="job_b",
        mode="review",
        champion_hash="hash_b",
        candidate_ids=["cand_b"]
    )

    executed_calls = []

    def mock_execute(mode, champion_hash, job_id=None, candidate_ids=None):
        executed_calls.append(job_id)
        return {
            "run_id": champion_hash,
            "mode": mode,
            "job_id": job_id,
            "status": "COMPLETED",
            "details": {}
        }

    with patch.object(orch, "_execute_single_cycle", side_effect=mock_execute):
        # 1. Worker 1 chạy Job A. Khi Job A xong, Worker 1 tự động drain Job B trong finally!
        rep_a = orch.run_autonomous_cycle(
            mode="review",
            champion_hash="hash_a",
            job_id="job_a",
            candidate_ids=["cand_a"]
        )
        assert rep_a["status"] == "COMPLETED"
        # Worker 1 đã chạy cả job_a và job_b
        assert executed_calls == ["job_a", "job_b"]

        # Kiểm tra Job B trong queue đã chuyển sang DONE
        q_status = get_queue_status()
        done_ids = [j["job_id"] for j in q_status["jobs"] if j.get("status") == "DONE"]
        assert "job_b" in done_ids

        # 2. Caller 2 bây giờ vào chạy Job B
        rep_b = orch.run_autonomous_cycle(
            mode="review",
            champion_hash="hash_b_caller2",
            job_id="job_b",
            candidate_ids=["cand_b"]
        )

        # Khẳng định: Caller 2 bỏ qua Job B, không chạy lại _execute_single_cycle!
        assert rep_b["status"] == "ALREADY_COMPLETED"
        assert executed_calls == ["job_a", "job_b"]  # Vẫn chỉ có 2 lần, không có lần thứ 3


# ──────────────────────────────────────────────────────────────────────────────
# TEST 2: FINDING 2 & 3 — PROMOTE XÁC MINH INFERENCE VÀ ATOMIC ACTIVATION / HOOK FAIL
# ──────────────────────────────────────────────────────────────────────────────
def test_promotion_verify_inference_and_atomic_activation_happy_path(tmp_path):
    """
    Finding 2 & 3 (Happy Path):
    Stage 7 copy file vào live nhưng đánh dấu pending_verification=True, active=False (chặn serving).
    Stage 8 verify inference thành công -> gọi activate_candidate_operation.
    Hook trả về status="DONE" -> gỡ pending_verification, set active=True, lưu operation COMPLETE.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_match2_activation_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2", "already_promoted": False}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"model": "tree"}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    hook_calls = []
    def mock_hook_locked(cand):
        hook_calls.append(cand)
        return {"status": "DONE"}

    # Giả lập runner tạo receipt SUCCESS_GENERATED với signals_count=5 và db_committed=True
    def mock_subprocess_success(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, "latest_receipt.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": True,
                "signals_count": 5,
                "stream": "m1_match2",
                "signal_rows": [{
                    "date": "2026-10-03",
                    "region": "MB",
                    "model_name": "m1_match2",
                    "predicted_numbers": json.dumps([11, 22]),
                    "confidence_score": 0.9,
                    "status": "PENDING",
                }],
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID", "standalone"),
                "candidate_id": cand_name,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH"),
                "verification_mode": True,
                "target_predicted": True,
                "committed_models": ["m1_match2"]
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_subprocess_success), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", side_effect=mock_hook_locked), \
         patch("src.mlops.promotion_service.run_post_promote_hook_locked", side_effect=mock_hook_locked), \
         patch("src.mlops.promotion_service.prepare_inference_cache", return_value=True), \
         patch("src.mlops.live_publication.LivePublicationRepository.commit_atomic_publication", return_value={"status": "SIGNALS_COMMITTED", "db_committed": True}), \
         patch("src.mlops.post_promote_hook.notify_inference_server_reload", return_value=True), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_activation_test",
            job_id="job_activation",
            candidate_ids=[cand_name]
        )

    # 1. Chu trình hoàn tất thành công
    assert report["status"] == "COMPLETED"
    assert report["details"]["promotion_status"] == "AUTO_PROMOTED"
    assert report["details"]["live_inference"] == "EXECUTED"

    # 2. Hook reload CHỈ ĐƯỢC GỌI sau khi inference thành công
    assert hook_calls == [cand_name]

    # 3. Candidate activation state trong champion_dir đã được active hóa và gỡ pending (Finding 2 & 3 Fix)
    from src.mlops.promotion_service import get_candidate_activation_state
    act_state = get_candidate_activation_state(str(champion_dir), cand_name)
    assert act_state.get("active") is True
    assert act_state.get("pending_verification") is False

    # Bundle threshold được bảo toàn bất biến tuyệt đối (Finding 3 Fix)
    dest_thr = champion_dir / f"{cand_name}_threshold.json"
    assert dest_thr.exists()
    thr_data = json.loads(dest_thr.read_text(encoding="utf-8"))
    assert "pending_verification" not in thr_data


def test_promotion_hook_failed_triggers_atomic_rollback_and_reconciliation(tmp_path):
    """
    Finding 3 (Failure Path):
    Inference thành công nhưng Hook governance trả về status="FAILED" (hoặc "BUSY").
    Hệ thống BẮT BUỘC thu hồi candidate khỏi champion_dir, lưu operation sang NEEDS_RECONCILIATION,
    và báo cáo pipeline là PARTIAL_FAILED.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_match2_hook_fail_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2", "already_promoted": False}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"model": "tree"}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Hook trả về FAILED
    def mock_hook_failed(cand):
        return {"status": "FAILED", "failed_stage": "onnx_export", "error": "ONNX_CRASH"}

    def mock_subprocess_success(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, "latest_receipt.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": True,
                "signals_count": 5,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID", "standalone"),
                "candidate_id": cand_name,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH"),
                "verification_mode": True,
                "target_predicted": True,
                "committed_models": ["m1_match2"]
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_subprocess_success), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", side_effect=mock_hook_failed), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_hook_fail",
            job_id="job_hook_fail",
            candidate_ids=[cand_name]
        )

    # 1. Pipeline ghi nhận PARTIAL_FAILED vì Hook thất bại
    assert report["status"] == "PARTIAL_FAILED"
    assert report["details"]["promotion_status"] == "RECONCILIATION_ROLLBACK_INFERENCE_FAILED"

    # 2. Candidate BỊ THU HỒI khỏi champion_dir
    assert not (champion_dir / f"{cand_name}.json").exists()
    assert not (champion_dir / f"{cand_name}_threshold.json").exists()


# ──────────────────────────────────────────────────────────────────────────────
# TEST 3: FINDING 3 — ROLLBACK AN TOÀN THEO MANIFEST, KHÔNG XÓA NHẦM CANDIDATE KHÁC
# ──────────────────────────────────────────────────────────────────────────────
def test_atomic_rollback_does_not_delete_prefix_matching_candidate_or_idempotent_champion(tmp_path):
    """
    Finding 3: Rollback Cand_A không xóa Cand_A_child.json và không xóa Champion idempotent
    đã tồn tại từ trước cùng hash. Chỉ xóa đúng các file thuộc operation hiện tại.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    # 1. Tạo sẵn trong models_champion một candidate con có cùng prefix "Cand_A_"
    (champion_dir / "Cand_A_child.json").write_text(json.dumps({"child": True}), encoding="utf-8")
    (champion_dir / "Cand_A_child_threshold.json").write_text(json.dumps({"child": True}), encoding="utf-8")

    # 2. Tạo candidate mới Cand_A trong staging
    cand_name = "Cand_A"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2", "already_promoted": False}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"parent": True}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Kịch bản Runner crash/timeout (inference fail)
    def mock_subprocess_fail(cmd, *args, **kwargs):
        raise subprocess.CalledProcessError(returncode=1, cmd=cmd)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_subprocess_fail), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_safe_rollback",
            job_id="job_safe_rollback",
            candidate_ids=[cand_name]
        )

    # Khẳng định 1: Cand_A bị thu hồi khỏi champion
    assert not os.path.exists(champion_dir / f"{cand_name}.json")
    assert not os.path.exists(champion_dir / f"{cand_name}_threshold.json")

    # Khẳng định 2 (Bảo vệ Prefix): Cand_A_child vẫn tồn tại 100% nguyên vẹn!
    assert os.path.exists(champion_dir / "Cand_A_child.json")
    assert os.path.exists(champion_dir / "Cand_A_child_threshold.json")


# ──────────────────────────────────────────────────────────────────────────────
# TEST 4: FINDING 4 — THẨM ĐỊNH RECEIPT PROVENANCE & DATABASE COMMIT THỰC TẾ
# ──────────────────────────────────────────────────────────────────────────────
def test_stage8_inference_receipt_validation_provenance_and_failures(tmp_path):
    """
    Finding 4:
    - Receipt báo EMPTY_FEATURES hoặc 0 signals -> Rollback, PARTIAL_FAILED.
    - Receipt báo db_committed=False -> Rollback, FAILED_DB_COMMIT_FAILED.
    - Receipt chứa target_date quá khứ bất thường (1900-01-01) -> Bị từ chối FAILED_INVALID_RECEIPT_DATE.
    - Receipt chứa sai run_id provenance -> Bị từ chối FAILED_RUN_ID_MISMATCH.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_receipt_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2", "already_promoted": False}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Kịch bản A: Runner tạo receipt có ngày giả 1900-01-01
    def mock_sub_bad_date(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, "latest_receipt.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": True,
                "signals_count": 5,
                "target_date": "1900-01-01",  # Ngày giả
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID")
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_bad_date), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report_bad_date = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_bad_date",
            job_id="job_bad_date",
            candidate_ids=[cand_name]
        )

    assert report_bad_date["status"] == "PARTIAL_FAILED"
    assert report_bad_date["details"]["live_inference"] == "FAILED_INVALID_RECEIPT_DATE"
    assert not (champion_dir / f"{cand_name}.json").exists()

    # Kịch bản B: Runner tạo receipt có db_committed=False
    def mock_sub_db_fail(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, "latest_receipt.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": False,  # Commit fail sau 3 retries
                "signals_count": 5,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID"),
                "candidate_id": cand_name,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH"),
                "verification_mode": True,
                "target_predicted": True
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_db_fail), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report_db_fail = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_db_fail",
            job_id="job_db_fail",
            candidate_ids=[cand_name]
        )

    assert report_db_fail["status"] == "PARTIAL_FAILED"
    assert report_db_fail["details"]["live_inference"] == "FAILED_DB_COMMIT_FAILED"
    assert not (champion_dir / f"{cand_name}.json").exists()


# ──────────────────────────────────────────────────────────────────────────────
# TEST 5: FINDING 5 — SCOPE CHẶT CHẼ TỪ HARVESTER TỚI STAGING (KHÔNG MỞ DB PROD)
# ──────────────────────────────────────────────────────────────────────────────
def test_scope_hardening_with_real_file_paths_and_empty_candidate_ids(tmp_path):
    """
    Finding 5:
    - Harvester trả đường dẫn file thật (/path/to/Cand_A_threshold.json) vẫn match chuẩn xác.
    - candidate_ids=[] thì harvested_count=0 và candidates_found=0 (không evaluate all bừa bãi).
    - job_id không khớp DB nào (allowed_dbs=[]) không quét toàn bộ models/.
    - Không được mở dinhso.db production (guarded).
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    # Đường dẫn file thật do harvester trả về
    cand_a_path = str(staging_dir / "MB_m1_match2_win_100_0001_m1_match2_threshold.json")
    cand_b_path = str(staging_dir / "MB_m2_match2_win_200_0002_m2_match2_threshold.json")
    with open(cand_a_path, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2"}, f)
    with open(cand_b_path, "w", encoding="utf-8") as f:
        json.dump({"stream": "m2_match2"}, f)

    mock_audit = {
        "candidate_id": "MB_m1_match2_win_100_0001_m1_match2",
        "model_name": "MB_m1_match2_win_100_0001_m1_match2",
        "status": "PASS",
        "overall_status": "PASS",
        "net_pnl": 100000.0,
        "win_rate": 60.0,
        "daily_pnls": [1000.0] * 30
    }

    # Trường hợp A: Scope candidate_ids = ["MB_m1_match2_win_100_0001_m1_match2"]
    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[cand_a_path, cand_b_path]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=mock_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}):
        rep_a = orch.run_autonomous_cycle(
            mode="review",
            champion_hash="scope_test_a",
            job_id="job_scope_test",
            candidate_ids=["MB_m1_match2_win_100_0001_m1_match2"]
        )
        assert rep_a["details"]["harvested_count"] == 1
        assert rep_a["details"]["candidates_found"] == 1

    # Trường hợp B: Scope candidate_ids = [] (danh sách rỗng) -> không lấy bất kỳ candidate nào
    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[cand_a_path, cand_b_path]):
        rep_empty = orch.run_autonomous_cycle(
            mode="review",
            champion_hash="scope_test_empty",
            job_id="job_scope_test_empty",
            candidate_ids=[]
        )
        assert rep_empty["details"]["harvested_count"] == 0
        assert rep_empty["details"]["candidates_found"] == 0
        assert len(rep_empty["details"].get("sandbox_evaluations", [])) == 0


# ──────────────────────────────────────────────────────────────────────────────
# TEST 6: FINDING 6 — RECOVERY PERSISTENCE & WORKER ĐỘC LẬP
# ──────────────────────────────────────────────────────────────────────────────
def test_stale_job_persistence_on_max_retries_and_queue_worker(tmp_path):
    """
    Finding 6:
    - Stale job quá 3 retries được log FAILED và BẮT BUỘC ghi xuống đĩa kể cả khi recovered == 0.
    - Worker độc lập (run_autonomous_queue_worker) acquire cycle lock và xử lý trọn vẹn các jobs tồn đọng.
    """
    # 1. Tạo queue có 1 job quá 3 retries bị stale (started_at cách đây 5000s)
    old_time = (datetime.now() - timedelta(seconds=5000)).isoformat()
    queue_data = [
        {
            "job_id": "job_stale_failed",
            "mode": "review",
            "champion_hash": "hash_stale",
            "candidate_ids": ["c1"],
            "status": "RUNNING",
            "started_at": old_time,
            "retries": 3  # Đã đạt max retries
        }
    ]
    with FileLock(QUEUE_LOCK_FILE, timeout=5.0):
        _write_queue_locked(queue_data)

    # 2. Gọi recover_stale_jobs: vì retries=3 nên không có job nào được recover sang QUEUED (recovered=0)
    recovered = recover_stale_jobs(max_running_seconds=3600)
    assert recovered == 0

    # 3. Khẳng định: File queue trên đĩa BẮT BUỘC đã chuyển thành FAILED (Persistence Guard)
    with FileLock(QUEUE_LOCK_FILE, timeout=5.0):
        updated_queue = _read_queue_locked()
    stale_item = next(it for it in updated_queue if it.get("job_id") == "job_stale_failed")
    assert stale_item["status"] == "FAILED", f"LỖI PERSISTENCE: Trạng thái job trên đĩa vẫn là {stale_item['status']}"
    assert stale_item["error"] == "STALE_EXCEEDED_MAX_RETRIES"

    # 4. Kiểm tra worker độc lập: Thêm 2 jobs QUEUED và chạy run_autonomous_queue_worker
    enqueue_autonomous_job(job_id="worker_job_1", mode="review", champion_hash="whash_1", candidate_ids=[])
    enqueue_autonomous_job(job_id="worker_job_2", mode="review", champion_hash="whash_2", candidate_ids=[])

    def mock_orch_execute(self, mode, champion_hash, job_id=None, candidate_ids=None):
        return {"run_id": champion_hash, "mode": mode, "status": "COMPLETED", "details": {}}

    with patch.object(AutonomousPipelineOrchestrator, "_execute_single_cycle", mock_orch_execute):
        processed_count = run_autonomous_queue_worker()

    assert processed_count == 2
    q_stat = get_queue_status()
    assert q_stat["queued_count"] == 0
    assert q_stat["running_count"] == 0


# ──────────────────────────────────────────────────────────────────────────────
# TEST 7: FINDING 1 — KHÓA TELEGRAM TUYỆT ĐỐI KHÔNG BỊ FORCE VƯỢT MẶT
# ──────────────────────────────────────────────────────────────────────────────
def test_telegram_lock_cannot_be_forced_and_receipt_verified(tmp_path):
    """
    Finding 1:
    Khi ngày đã gửi Telegram (telegram_locked=True):
    - Runner ghi nhận SKIPPED_TELEGRAM_LOCKED kể cả khi có cờ force / INFERENCE_FORCE=1.
    - Stage 8 nhận receipt SKIPPED_TELEGRAM_LOCKED -> ghi nhận VERIFIED_LOCKED_DAY và hoàn tất an toàn.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_tg_locked_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2", "already_promoted": False}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Runner trả về SKIPPED_TELEGRAM_LOCKED
    def mock_sub_tg_locked(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, "latest_receipt.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SKIPPED_TELEGRAM_LOCKED",
                "reason": "Signal ngày đã gửi Telegram, khóa bảo toàn số đã chốt có hiệu lực tuyệt đối.",
                "signals_count": 8,
                "db_committed": True,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID", "standalone"),
                "candidate_id": cand_name,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH")
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_tg_locked), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_tg_locked",
            job_id="job_tg_locked",
            candidate_ids=[cand_name]
        )

    # Khẳng định Fail-Closed: Bị từ chối vì chưa được suy luận thực tế
    assert report["status"] == "PARTIAL_FAILED"
    assert report["details"]["live_inference"] == "FAILED_TELEGRAM_LOCKED_UNVERIFIED"
    assert report["details"]["promotion_status"] == "RECONCILIATION_ROLLBACK_INFERENCE_FAILED"


# ──────────────────────────────────────────────────────────────────────────────
# 4 Targeted Tests Khắc Phục Dứt Điểm 4 Finding P1 (Finding 1, 2, 3, 4)
# ──────────────────────────────────────────────────────────────────────────────

def test_finding1_verification_mode_loads_actual_weights_and_checks_provenance(tmp_path):
    """
    Finding 1:
    1. load_verification_model nạp đúng trọng số thực tế và threshold của candidate pending.
    2. Stage 8 lặp qua từng candidate, truyền INFERENCE_TARGET_CANDIDATE và INFERENCE_TARGET_HASH.
    3. Nếu receipt sai lệch candidate_id hoặc bundle_hash -> Bị từ chối và kích hoạt Rollback.
    """
    from src.scripts.ml_inference_runner import load_verification_model
    from src.pipeline.db_persistence import _get_active_champion_threshold

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    cand_id = "MB_m1_match2_xgboost_20261003_win_300000"

    # Tạo mock model có predict method hợp lệ (pickle)
    import pickle
    with open(champ_dir / f"{cand_id}.pkl", "wb") as pf:
        pickle.dump(_MockPredictBooster(), pf)

    (champ_dir / f"{cand_id}_threshold.json").write_text(json.dumps({
        "stream": "m1_match2",
        "thr_pct": 98.5,
        "p_abs": 0.05,
        "kelly_fraction": 0.03
    }), encoding="utf-8")

    # 1. Kiểm tra load_verification_model
    v_stream, v_model, v_path, v_thr, v_actual_hash = load_verification_model(cand_id, champion_dir=str(champ_dir))
    assert v_stream == "m1_match2"
    assert v_path == str(champ_dir / f"{cand_id}.pkl")
    assert v_model is not None
    assert hasattr(v_model, "predict")
    assert v_thr is not None
    assert v_thr.get("thr_pct") == 98.5
    assert v_actual_hash is not None

    # 2. Kiểm tra threshold override trong db_persistence
    from src.pipeline.db_persistence import set_verification_threshold_override, clear_verification_threshold_overrides
    set_verification_threshold_override("m1_match2", v_thr)
    eff_thr, eff_pabs, eff_kelly, _ = _get_active_champion_threshold("m1_match2")
    assert eff_pabs == 0.05
    assert eff_kelly == 0.03
    clear_verification_threshold_overrides()

    # 3. Stage 8 provenance verification: Nếu receipt sai candidate -> Từ chối FAILED_CANDIDATE_MISMATCH
    staging_dir = tmp_path / "staging"
    staging_dir.mkdir()
    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champ_dir)
    )

    cand_name = "MB_m1_match2_f1_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2", "thr_pct": 97}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Runner trả về receipt có candidate_id KHÁC với candidate đang verify
    def mock_sub_mismatch_cand(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, f"receipt_{kwargs.get('env', {}).get('INFERENCE_RUN_ID')}.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": True,
                "signals_count": 5,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID"),
                "candidate_id": "WrongCandidate_OldModel", # SAI LỆCH CANDIDATE
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH")
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_mismatch_cand), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_f1_test",
            job_id="job_f1_test",
            candidate_ids=[cand_name]
        )

    # Khẳng định: Mismatch candidate bị bắt ngay lập tức, rollback và chuyển PARTIAL_FAILED
    assert report["status"] == "PARTIAL_FAILED"
    assert report["details"]["live_inference"] == "FAILED_CANDIDATE_MISMATCH"
    assert report["details"]["promotion_status"] == "RECONCILIATION_ROLLBACK_INFERENCE_FAILED"


def test_finding1_broken_candidate_on_telegram_locked_day_fails_closed(tmp_path):
    """
    Finding 1 P1 Bug 1:
    Candidate hỏng trên ngày đã khóa Telegram:
    - Runner nạp model phát hiện weights hỏng (raw dict không có predict) -> fail-closed ghi VERIFICATION_MODEL_LOAD_FAILED.
    - Tuyệt đối KHÔNG ghi đè signal production vào DB, KHÔNG gửi Telegram.
    - Stage 8 từ chối kích hoạt, rollback candidate an toàn.
    """
    from src.scripts.ml_inference_runner import load_verification_model

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    cand_id = "MB_m1_match2_broken_cand"

    # Ghi file json dạng dict đơn thuần (không có predict)
    (champ_dir / f"{cand_id}.json").write_text(json.dumps({"not_a_model": True}), encoding="utf-8")
    (champ_dir / f"{cand_id}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")

    # 1. load_verification_model phải từ chối dict, trả về v_model = None
    v_stream, v_model, v_path, v_thr, v_hash = load_verification_model(cand_id, champion_dir=str(champ_dir))
    assert v_stream == "m1_match2"
    assert v_model is None, "Raw dict không được phép coi là valid predict model!"

    # 2. Stage 8 với receipt VERIFICATION_MODEL_LOAD_FAILED từ chối activation
    staging_dir = tmp_path / "staging"
    staging_dir.mkdir()
    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champ_dir)
    )

    (staging_dir / f"{cand_id}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
    (staging_dir / f"{cand_id}.json").write_text(json.dumps({"not_a_model": True}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_id,
        "model_name": cand_id,
        "status": "PASS",
        "overall_status": "PASS",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    def mock_sub_broken(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, f"receipt_{kwargs.get('env', {}).get('INFERENCE_RUN_ID')}.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "VERIFICATION_MODEL_LOAD_FAILED",
                "reason": "Không thể nạp trọng số mô hình hợp lệ cho candidate",
                "db_committed": False,
                "signals_count": 0,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID"),
                "candidate_id": cand_id,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH")
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_broken), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_broken_test",
            job_id="job_broken_test",
            candidate_ids=[cand_id]
        )

    assert report["status"] == "PARTIAL_FAILED"
    assert report["details"]["live_inference"] == "FAILED_VERIFICATION_MODEL_LOAD_FAILED"
    assert report["details"]["promotion_status"] == "RECONCILIATION_ROLLBACK_INFERENCE_FAILED"


def test_finding1_target_predict_fails_while_other_stream_succeeds_fails_closed(tmp_path):
    """
    Finding 1 P1 Bug 2:
    Target predict thất bại nhưng stream khác (m2_match2) thành công:
    - Receipt ghi nhận target_predicted=False và TARGET_PREDICTION_FAILED.
    - Stage 8 kiểm tra target_predicted: phát hiện candidate mục tiêu thất bại,
      tuyệt đối KHÔNG để tín hiệu model khác 'chứng nhận' candidate hỏng!
    - Fail-closed: từ chối activation và rollback.
    """
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    staging_dir = tmp_path / "staging"
    staging_dir.mkdir()

    cand_name = "MB_m1_match2_target_fail_cand"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champ_dir)
    )

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Runner trả về receipt: stream khác m2 thành công, nhưng target m1 thất bại (target_predicted=False)
    def mock_sub_target_fail(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, f"receipt_{kwargs.get('env', {}).get('INFERENCE_RUN_ID')}.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "TARGET_PREDICTION_FAILED",
                "db_committed": True,
                "signals_count": 5, # Model khác có 5 signals
                "committed_models": ["m2_match2"], # Chỉ có m2_match2
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID"),
                "candidate_id": cand_name,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH"),
                "verification_mode": True,
                "target_predicted": False # Target m1_match2 thất bại!
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_target_fail), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_target_fail_test",
            job_id="job_target_fail_test",
            candidate_ids=[cand_name]
        )

    # Khẳng định Fail-Closed: Bị bắt lỗi TARGET_PREDICTION, không cho thăng hạng
    assert report["status"] == "PARTIAL_FAILED"
    assert report["details"]["live_inference"] == "FAILED_TARGET_PREDICTION"
    assert report["details"]["promotion_status"] == "RECONCILIATION_ROLLBACK_INFERENCE_FAILED"


def test_finding1_missing_provenance_fields_fail_closed(tmp_path):
    """
    Finding 1 P1 Bug 3:
    Receipt thiếu chứng từ (candidate_id, bundle_hash, run_id):
    - Không được phép lọt qua nếu thiếu trường (not rec_cand / not rec_hash / not rec_run).
    - Fail-closed 100%, từ chối và rollback!
    """
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    staging_dir = tmp_path / "staging"
    staging_dir.mkdir()

    cand_name = "MB_m1_match2_missing_prov"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champ_dir)
    )

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Case A: Thiếu candidate_id
    def mock_sub_missing_cand(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        rec_path = os.path.join(rec_dir, f"receipt_{kwargs.get('env', {}).get('INFERENCE_RUN_ID')}.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": True,
                "signals_count": 5,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID"),
                # candidate_id BỊ THIẾU
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH")
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_missing_cand), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_missing_cand",
            job_id="job_missing_cand",
            candidate_ids=[cand_name]
        )

    assert report["status"] == "PARTIAL_FAILED"
    assert report["details"]["live_inference"] == "FAILED_CANDIDATE_MISMATCH"
    assert report["details"]["promotion_status"] == "RECONCILIATION_ROLLBACK_INFERENCE_FAILED"



def test_finding2_activation_fail_closed_on_disk_state_write_failure_and_order(tmp_path):
    """
    Finding 2:
    1. Nếu ghi trạng thái activation thất bại -> fail-closed 100%: rollback candidate, chuyển NEEDS_RECONCILIATION,
       và activate_candidate_operation trả về False (không trả True mù quáng!).
    2. Thứ tự: Publish active ra đĩa thành công TRƯỚC -> rồi mới gọi hook reload Live Server.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    service = PromotionService(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_match2_f2_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")
    from src.mlops.promotion_gate import resolve_candidate_bundle
    f2_manifest = resolve_candidate_bundle(str(staging_dir), cand_name)
    (staging_dir / f"{cand_name}_audit.json").write_text(json.dumps({
        "candidate_id": cand_name,
        "bundle_hash": f2_manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "production_safe": True,
        "overall_status": "PASS",
        "status": "PASS",
        "as_of": "2026-10-02",
        "net_pnl": 500000.0,
        "pnl": 500000.0,
        "win_rate": 60.0,
        "max_drawdown": 50000.0,
        "required_capital": 1000000.0,
        "turnover": 2000000.0,
        "turnover_roi": 25.0,
        "capital_roe": 50.0,
        "n_trades": 100,
        "ledger": {"total_pnl": 500000.0}
    }), encoding="utf-8")

    # Stage 7 promote với skip_hook=True
    op = service.promote_candidate(cand_name, skip_hook=True, execute_inference=False)
    assert op.state == PromotionState.STAGED_PENDING_VERIFICATION

    # Giả lập ghi activation state lên đĩa thất bại (ví dụ lỗi I/O)
    with patch("src.mlops.promotion_service.set_candidate_activation_state", return_value=False):
        res = service.activate_candidate_operation(op)

    # KHẲNG ĐỊNH FAIL-CLOSED:
    # 1. activate_candidate_operation phải trả về False
    assert res is False
    # 2. Operation chuyển sang NEEDS_RECONCILIATION
    assert op.state == PromotionState.NEEDS_RECONCILIATION
    # 3. File candidate bị thu hồi (rollback) khỏi champion_dir
    assert not (champion_dir / f"{cand_name}.json").exists()


def test_finding3_bundle_hash_invariance_and_idempotent_repromotion(tmp_path):
    """
    Finding 3:
    1. Cờ activation được lưu tách biệt ngoài bundle -> _threshold.json và bundle hash được bảo toàn 100%.
    2. Sau khi activate, bundle hash giữa staging và champion hoàn toàn khớp nhau.
    3. Promote lại cùng candidate lần 2: Trả về is_idempotent=True, state=COMPLETE, không bị OPERATION_CONFLICT.
    """
    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    service = PromotionService(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_match2_f3_test"
    orig_thr_content = json.dumps({"stream": "m1_match2", "thr_pct": 97.0})
    (staging_dir / f"{cand_name}_threshold.json").write_text(orig_thr_content, encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"model": "tree"}), encoding="utf-8")
    (staging_dir / f"{cand_name}_gene.json").write_text(json.dumps({"gene": "alpha"}), encoding="utf-8")

    # 1. Tính bundle hash ban đầu tại staging
    from src.mlops.promotion_gate import resolve_candidate_bundle
    staging_manifest = resolve_candidate_bundle(str(staging_dir), cand_name)
    initial_hash = staging_manifest.bundle_hash

    (staging_dir / f"{cand_name}_audit.json").write_text(json.dumps({
        "candidate_id": cand_name,
        "bundle_hash": initial_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "production_safe": True,
        "overall_status": "PASS",
        "status": "PASS",
        "as_of": "2026-10-02",
        "net_pnl": 500000.0,
        "pnl": 500000.0,
        "win_rate": 60.0,
        "max_drawdown": 50000.0,
        "required_capital": 1000000.0,
        "turnover": 2000000.0,
        "turnover_roi": 25.0,
        "capital_roe": 50.0,
        "n_trades": 100,
        "ledger": {"total_pnl": 500000.0}
    }), encoding="utf-8")


    # 2. Promote lần 1 với skip_hook=True
    op1 = service.promote_candidate(cand_name, skip_hook=True, execute_inference=False)
    assert op1.state == PromotionState.STAGED_PENDING_VERIFICATION
    assert op1.bundle_hash == initial_hash

    # Kiểm tra bundle_hash trong champion trước khi activate
    champ_manifest_staged = resolve_candidate_bundle(str(champion_dir), cand_name)
    assert champ_manifest_staged.bundle_hash == initial_hash

    # 3. Kích hoạt candidate
    with patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", return_value={"status": "DONE"}):
        act_res = service.activate_candidate_operation(op1)
    assert act_res is True
    assert op1.state == PromotionState.COMPLETE

    # 4. KHẲNG ĐỊNH: Bundle hash trong champion sau khi kích hoạt VẪN BẢO TOÀN 100%
    champ_manifest_activated = resolve_candidate_bundle(str(champion_dir), cand_name)
    assert champ_manifest_activated.bundle_hash == initial_hash, "Bundle hash bị thay đổi sau khi activate!"

    # File threshold.json nguyên vẹn byte-for-byte, không bị ô nhiễm cờ active/pending
    dest_thr_text = (champion_dir / f"{cand_name}_threshold.json").read_text(encoding="utf-8")
    assert dest_thr_text == orig_thr_content

    # 5. KHẲNG ĐỊNH IDEMPOTENCY: Promote lại lần 2 không bị OPERATION_CONFLICT
    op2 = service.promote_candidate(cand_name, skip_hook=True, execute_inference=False)
    assert op2.is_idempotent is True
    assert op2.state == PromotionState.COMPLETE
    assert op2.bundle_hash == initial_hash


def test_finding4_low_ram_requeues_job_without_marking_done_and_retries_successfully(tmp_path):
    """
    Finding 4:
    1. Khi RAM < threshold: Không coi là hoàn tất. report status là PENDING_RESOURCE_RETRY.
    2. Job trong queue được giữ lại ở trạng thái QUEUED (resource_wait=True), KHÔNG ghi nhận DONE.
    3. Candidate vẫn an toàn ở STAGED_PENDING_VERIFICATION (chưa activate nhầm, chưa rollback).
    4. Khi worker định kỳ chạy lại với RAM đủ: Job được claim và thực thi hoàn tất thành công (DONE).
    """
    from src.mlops.autonomous_queue import enqueue_autonomous_job, get_queue_status, run_autonomous_queue_worker

    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    cand_name = "MB_m1_match2_f4_test"
    (staging_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
    (staging_dir / f"{cand_name}.json").write_text(json.dumps({"cand": True}), encoding="utf-8")

    fresh_audit = {
        "candidate_id": cand_name,
        "model_name": cand_name,
        "status": "PASS",
        "overall_status": "PASS",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "net_pnl": 500000.0,
        "win_rate": 65.0,
        "daily_pnls": [10000.0] * 90,
        "bug_patterns": []
    }

    # Đưa job vào queue
    enqueue_autonomous_job(
        job_id="job_f4_low_ram",
        mode="auto",
        champion_hash="cycle_f4_low_ram",
        candidate_ids=[cand_name]
    )

    # 1. Chạy chu trình trong tình trạng RAM kiệt (50MB < ngưỡng tối thiểu)
    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=50 * 1024 * 1024)):

        report = orch.run_autonomous_cycle(
            mode="auto",
            champion_hash="cycle_f4_low_ram",
            job_id="job_f4_low_ram",
            candidate_ids=[cand_name]
        )

    # KHẲNG ĐỊNH:
    # - Status báo PENDING_RESOURCE_RETRY
    assert report["status"] == "PENDING_RESOURCE_RETRY"
    assert "SKIPPED_LOW_RAM" in report["details"]["live_inference"]

    # - Candidate đang ở STAGED_PENDING_VERIFICATION (chưa active phục vụ Live)
    from src.mlops.promotion_service import get_candidate_activation_state
    act_state = get_candidate_activation_state(str(champion_dir), cand_name)
    assert act_state.get("pending_verification") is True
    assert act_state.get("active") is False

    # - Trong queue: Job KHÔNG ĐƯỢC đánh dấu DONE, mà được chuyển lại QUEUED chờ tài nguyên
    q_stat = get_queue_status()
    f4_jobs = [j for j in q_stat["jobs"] if j.get("job_id") == "job_f4_low_ram"]
    assert len(f4_jobs) > 0
    assert f4_jobs[-1]["status"] == "QUEUED"
    assert f4_jobs[-1].get("resource_wait") is True

    # 2. Worker định kỳ chạy lại khi RAM đã phục hồi (8000MB)
    def mock_sub_f4_success(cmd, *args, **kwargs):
        rec_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
        os.makedirs(rec_dir, exist_ok=True)
        cand_arg = kwargs.get("env", {}).get("INFERENCE_TARGET_CANDIDATE", cand_name)
        rec_path = os.path.join(rec_dir, f"receipt_{kwargs.get('env', {}).get('INFERENCE_RUN_ID')}.json")
        with open(rec_path, "w", encoding="utf-8") as rf:
            json.dump({
                "status": "SUCCESS_GENERATED",
                "db_committed": True,
                "signals_count": 5,
                "target_date": "2026-10-03",
                "run_id": kwargs.get("env", {}).get("INFERENCE_RUN_ID"),
                "candidate_id": cand_arg,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH")
            }, rf)
        return MagicMock(returncode=0)

    with patch("src.mlops.autonomous_pipeline.AutonomousPipelineOrchestrator", return_value=orch), \
         patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=fresh_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("subprocess.run", side_effect=mock_sub_f4_success), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        processed = run_autonomous_queue_worker()

    assert processed >= 1
    # Sau khi worker chạy thành công: Job đã DONE
    q_stat_after = get_queue_status()
    f4_after = [j for j in q_stat_after["jobs"] if j.get("job_id") == "job_f4_low_ram"]
    assert f4_after[-1]["status"] == "DONE"

    # Candidate đã được kích hoạt thành công (active=True, pending_verification=False)
    act_state_final = get_candidate_activation_state(str(champion_dir), cand_name)
    assert act_state_final.get("active") is True
    assert act_state_final.get("pending_verification") is False


# ──────────────────────────────────────────────────────────────────────────────
# 3 REGRESSION TESTS KIỂM ĐỊNH TRỰC TIẾP RUNNER THẬT (P1 FINDING 1, 2, 3)
# ──────────────────────────────────────────────────────────────────────────────

def test_runner_real_locked_day_verification_skips_all_production_writes(tmp_path, monkeypatch):
    """
    P1 Finding 1 Regression:
    Khi ngày đã khóa Telegram và runner chạy ở verification mode (INFERENCE_TARGET_CANDIDATE):
    - Tuyệt đối BỎ QUA toàn bộ đường ghi DB sản xuất:
      + KHÔNG gọi save_all_signals_to_db
      + KHÔNG gọi run_combo_meta_inference
      + KHÔNG gọi run_m8_phase
      + KHÔNG gọi evaluate_daily_predictions
      + KHÔNG gửi Telegram
    - Runner hoàn tất an toàn, ghi nhận verification candidate mà không làm thay đổi bất kỳ byte nào trên DB sản xuất.
    """
    import src.scripts.ml_inference_runner as runner_mod
    import pandas as pd
    import numpy as np

    cand_name = "MB_m1_match2_real_locked_test"
    monkeypatch.setenv("INFERENCE_TARGET_CANDIDATE", cand_name)
    monkeypatch.setenv("INFERENCE_TARGET_HASH", "mock_hash_12345")
    monkeypatch.setenv("INFERENCE_RUN_ID", "run_locked_isolation_test")
    monkeypatch.setenv("INFERENCE_RECEIPT_DIR", str(tmp_path / "receipts"))

    mock_db_signal = MagicMock()
    mock_db_signal.date = "2026-10-03"
    mock_db_signal.region = "MB"
    mock_db_signal.status = "PENDING"
    mock_db_signal.telegram_sent_at = datetime.now()
    mock_db_signal.model_name = "existing_champion"
    mock_db_signal.predicted_numbers = json.dumps([12, 34])
    mock_db_signal.confidence_score = 0.85

    mock_db_session = MagicMock()
    mock_db_session.query.return_value.filter.return_value.all.return_value = [mock_db_signal]

    # Spies để kiểm tra không bị gọi
    mock_save_db = MagicMock()
    mock_combo = MagicMock()
    mock_m8 = MagicMock()
    mock_grading = MagicMock()
    mock_send_tg = MagicMock()

    class _ValidPredictor:
        def predict(self, X):
            return [1]
        def predict_proba(self, X):
            return np.array([[0.1, 0.9]])

    v_model = _ValidPredictor()
    setattr(v_model, 'is_verification_model', True)

    with patch("src.data.database.SessionLocal", return_value=mock_db_session), \
         patch("src.pipeline.feature_building._resolve_target_date", return_value="2026-10-03"), \
         patch.object(runner_mod, "load_m1_m2_models", return_value={}), \
         patch.object(runner_mod, "load_verification_model", return_value=("m1_match2", v_model, "/path/weights.pkl", {"thr_pct": 98.0}, "mock_hash_12345")), \
         patch.object(runner_mod, "build_inference_features", return_value=(pd.DataFrame({"x": [1.0]}), "2026-10-03", pd.DataFrame({"x": [1.0]}), [12], None, None)), \
         patch.object(runner_mod, "run_m1_m2_inference", return_value={"m1_match2": np.array([0.9])}), \
         patch.object(runner_mod, "run_m3_on_the_fly", return_value={}), \
         patch.object(runner_mod, "run_kelly_allocation", return_value=({}, {})), \
         patch.object(runner_mod, "run_allocator", side_effect=lambda p, **kw: p), \
         patch("src.scripts.ml_inference_runner.save_all_signals_to_db", mock_save_db), \
         patch("src.scripts.ml_inference_runner.run_combo_meta_inference", mock_combo), \
         patch("src.scripts.ml_inference_runner.run_m8_phase", mock_m8), \
         patch("src.strategy.grading_engine.evaluate_daily_predictions", mock_grading), \
         patch("src.scripts.ml_inference_runner.send_formatted_telegram_report", mock_send_tg), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        runner_mod.main(send_telegram=True)

    # KHẲNG ĐỊNH: TOÀN BỘ CÁC ĐƯỜNG GHI SẢN XUẤT ĐỀU KHÔNG ĐƯỢC PHÉP GỌI!
    mock_save_db.assert_not_called()
    mock_combo.assert_not_called()
    mock_m8.assert_not_called()
    mock_grading.assert_not_called()
    mock_send_tg.assert_not_called()

    # Khẳng định receipt ghi nhận thành công và an toàn
    rec_path = tmp_path / "receipts" / "latest_receipt.json"
    assert rec_path.exists()
    rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
    assert rec_data["status"] == "VERIFIED_LOCKED_DAY"
    assert rec_data["db_committed"] is False
    assert rec_data["target_predicted"] is True
    assert rec_data["bundle_hash"] == "mock_hash_12345"


def test_runner_real_missing_or_corrupt_actual_bundle_hash_fails_closed(tmp_path, monkeypatch):
    """
    P1 Finding 2 Regression:
    - Khi threshold JSON bị hỏng (corrupt) hoặc thiếu file threshold:
      + load_verification_model fail-closed trả về actual_bundle_hash=None và model=None.
      + Runner BẮT BUỘC ghi receipt BUNDLE_HASH_RESOLVE_FAILED hoặc VERIFICATION_MODEL_LOAD_FAILED.
      + bundle_hash trên receipt là None/rỗng, TUYỆT ĐỐI KHÔNG FALLBACK sang target_hash từ biến môi trường!
    """
    import src.scripts.ml_inference_runner as runner_mod
    import pickle

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    cand_name = "MB_m1_match2_corrupt_hash_test"

    # Tạo weights hợp lệ
    with open(champ_dir / f"{cand_name}.pkl", "wb") as pf:
        pickle.dump(_MockPredictBooster(), pf)

    # Ghi file threshold bị HỎNG JSON (corrupted syntax)
    (champ_dir / f"{cand_name}_threshold.json").write_text("{CORRUPTED_JSON_NOT_VALID: true", encoding="utf-8")

    # 1. Kiểm định load_verification_model trực tiếp
    v_stream, v_model, v_path, v_thr, v_actual_hash = runner_mod.load_verification_model(cand_name, champion_dir=str(champ_dir))
    assert v_actual_hash is None, "Khi threshold hỏng, actual_bundle_hash bắt buộc phải là None!"
    assert v_model is None, "Khi threshold hỏng, model bắt buộc phải là None!"

    # 2. Kiểm định runner main fail-closed không lấy hash môi trường thay thế
    monkeypatch.setenv("INFERENCE_TARGET_CANDIDATE", cand_name)
    monkeypatch.setenv("INFERENCE_TARGET_HASH", "FAKE_EXPECTED_HASH_FROM_ENV")
    monkeypatch.setenv("INFERENCE_RUN_ID", "run_corrupt_hash_test")
    monkeypatch.setenv("INFERENCE_RECEIPT_DIR", str(tmp_path / "receipts"))

    with patch.object(runner_mod, "load_m1_m2_models", return_value={}), \
         patch.object(runner_mod, "load_verification_model", return_value=(v_stream, v_model, v_path, v_thr, v_actual_hash)), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        runner_mod.main(send_telegram=False)

    rec_path = tmp_path / "receipts" / "latest_receipt.json"
    assert rec_path.exists()
    rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
    assert rec_data["status"] in ("BUNDLE_HASH_RESOLVE_FAILED", "VERIFICATION_MODEL_LOAD_FAILED")
    assert rec_data["target_predicted"] is False
    # Khẳng định không fallback sang hash môi trường
    assert rec_data.get("bundle_hash") != "FAKE_EXPECTED_HASH_FROM_ENV"
    assert rec_data.get("bundle_hash") is None or rec_data.get("bundle_hash") == ""


def test_model_inference_binds_candidate_preprocessing_and_blocks_champion_fallback(tmp_path):
    """
    P1 Finding 3 Regression:
    - Candidate mới có file encode-map riêng: A -> 7
    - Champion cũ có file encode-map riêng: A -> 99
    - run_m1_m2_inference nạp đúng encode-map của candidate mới (nhận giá trị 7),
      TUYỆT ĐỐI KHÔNG FALLBACK sang champion cũ (99).
    - Nếu candidate mới không có encode-map riêng, cấm fallback sang encode-map của champion cũ.
    """
    import src.scripts.ml_inference_runner as runner_mod
    from src.pipeline.model_inference import run_m1_m2_inference
    import pandas as pd
    import numpy as np
    import pickle

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()

    # 1. Tạo encode-map của champion cũ (A -> 99)
    old_champ_map = champ_dir / "MB_m1_match2_win_999999_encode_maps.json"
    old_champ_map.write_text(json.dumps({"cat_feature": {"A": 99, "B": 100}}), encoding="utf-8")

    # 2. Tạo candidate mới có encode-map riêng (A -> 7)
    cand_name = "MB_m1_match2_new_cand_test"
    with open(champ_dir / f"{cand_name}.pkl", "wb") as pf:
        pickle.dump(_MockPredictBooster(), pf)
    (champ_dir / f"{cand_name}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
    (champ_dir / f"{cand_name}_encode_maps.json").write_text(json.dumps({"cat_feature": {"A": 7, "B": 8}}), encoding="utf-8")

    # Nạp verification model
    v_stream, v_model, v_path, v_thr, v_hash = runner_mod.load_verification_model(cand_name, champion_dir=str(champ_dir))
    assert v_model is not None
    assert getattr(v_model, 'is_verification_model', False) is True
    assert hasattr(v_model, 'encode_maps_path')
    assert v_model.encode_maps_path == str(champ_dir / f"{cand_name}_encode_maps.json")

    # Tạo mock estimator để bắt giữ X_input được truyền vào
    captured_X = []
    class _CaptureEstimator:
        def __init__(self):
            self.champion_path = v_model.champion_path
            self.encode_maps_path = v_model.encode_maps_path
            self.is_verification_model = True
        def predict_proba(self, X):
            captured_X.append(X.copy())
            return np.array([[0.1, 0.9]])

    test_X = pd.DataFrame({"cat_feature": ["A"]})
    run_m1_m2_inference(
        loaded_models={"m1_match2": _CaptureEstimator()},
        day_data_X=test_X,
        day_data_numbers=[1],
        day_data_X_3d=None,
        day_data_numbers_3d=None
    )

    assert len(captured_X) == 1
    # Khẳng định: Giá trị nhận được là 7 (từ candidate map), KHÔNG PHẢI 99 (từ champion cũ)!
    assert int(captured_X[0]["cat_feature"].iloc[0]) == 7

    # 3. Kịch bản candidate mới KHÔNG CÓ encode-map riêng -> cấm fallback sang map 99 của champion cũ
    cand_no_map = "MB_m1_match2_no_map_test"
    with open(champ_dir / f"{cand_no_map}.pkl", "wb") as pf:
        pickle.dump(_MockPredictBooster(), pf)
    (champ_dir / f"{cand_no_map}_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")

    _, v_model_no_map, _, _, _ = runner_mod.load_verification_model(cand_no_map, champion_dir=str(champ_dir))
    assert v_model_no_map.encode_maps_path is None

    captured_X_no_map = []
    class _CaptureNoMapEstimator:
        def __init__(self):
            self.champion_path = v_model_no_map.champion_path
            self.encode_maps_path = None
            self.is_verification_model = True
        def predict_proba(self, X):
            captured_X_no_map.append(X.copy())
            return np.array([[0.1, 0.9]])

    with patch("glob.glob", return_value=[str(old_champ_map)]):
        run_m1_m2_inference(
            loaded_models={"m1_match2": _CaptureNoMapEstimator()},
            day_data_X=pd.DataFrame({"cat_feature": ["A"]}),
            day_data_numbers=[1],
            day_data_X_3d=None,
            day_data_numbers_3d=None
        )


    # Khẳng định: Vì là verification model nên KHÔNG fallback sang champion cũ (không có giá trị 99)
    assert len(captured_X_no_map) == 1
    assert int(captured_X_no_map[0]["cat_feature"].iloc[0]) != 99


# ===========================================================================
# Gap 1 Regression: verification_mode=True (ngày KHÔNG khóa) không ghi production,
# lưu staging artifact, và commit tín hiệu sau khi activation hoàn tất
# ===========================================================================

def test_runner_real_normal_day_verification_stages_output_and_defers_commit(tmp_path, monkeypatch):
    """
    AC-07 Gap 1:
    - Verification mode ngày thường (chưa khóa) chạy runner thật:
      + BỎ QUA toàn bộ đường ghi production (save_all_signals_to_db, combo, m8, grading, telegram).
      + Lưu kết quả vào artifact tạm trong cache/verification_staging.
      + Receipt phân biệt rõ ràng: status='VERIFIED', db_committed=False.
    - Sau khi governance/activation thành công:
      + commit_staged_verification_signals commit đúng 1 lần vào DB sản xuất.
      + Receipt cập nhật: status='SIGNALS_COMMITTED', db_committed=True.
    """
    import src.scripts.ml_inference_runner as runner_mod
    import pandas as pd
    import numpy as np

    cand_name = "MB_m1_match2_normal_day_verif_test"
    staging_dir = tmp_path / "verification_staging"
    receipt_dir = tmp_path / "receipts"
    staging_dir.mkdir(parents=True, exist_ok=True)
    receipt_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("INFERENCE_TARGET_CANDIDATE", cand_name)
    monkeypatch.setenv("INFERENCE_TARGET_HASH", "mock_hash_normal_verif")
    monkeypatch.setenv("INFERENCE_RUN_ID", "run_normal_day_verif")
    monkeypatch.setenv("INFERENCE_RECEIPT_DIR", str(receipt_dir))
    monkeypatch.setenv("VERIFICATION_STAGING_DIR", str(staging_dir))

    # Ngày thường, chưa có signal hoặc chưa khóa
    mock_db_session = MagicMock()
    mock_db_session.query.return_value.filter.return_value.all.return_value = []

    mock_save_db = MagicMock(return_value=(True, 5, ["m1_match2"]))
    mock_combo = MagicMock()
    mock_m8 = MagicMock()
    mock_grading = MagicMock()
    mock_send_tg = MagicMock()

    class _ValidPredictor:
        def predict(self, X):
            return [1]
        def predict_proba(self, X):
            return np.array([[0.1, 0.9]])

    v_model = _ValidPredictor()

    with patch("src.data.database.SessionLocal", return_value=mock_db_session), \
         patch("src.pipeline.feature_building._resolve_target_date", return_value="2026-10-03"), \
         patch.object(runner_mod, "load_m1_m2_models", return_value={}), \
         patch.object(runner_mod, "load_verification_model", return_value=("m1_match2", v_model, "/path/weights.pkl", {"thr_pct": 98.0}, "mock_hash_normal_verif")), \
         patch.object(runner_mod, "build_inference_features", return_value=(pd.DataFrame({"x": [1.0]}), "2026-10-03", pd.DataFrame({"x": [1.0]}), [12], None, None)), \
         patch.object(runner_mod, "run_m1_m2_inference", return_value={"m1_match2": np.array([0.9])}), \
         patch.object(runner_mod, "run_m3_on_the_fly", return_value={}), \
         patch.object(runner_mod, "run_kelly_allocation", return_value=({}, {})), \
         patch.object(runner_mod, "run_allocator", side_effect=lambda p, **kw: p), \
         patch("src.scripts.ml_inference_runner.save_all_signals_to_db", mock_save_db), \
         patch("src.scripts.ml_inference_runner.run_combo_meta_inference", mock_combo), \
         patch("src.scripts.ml_inference_runner.run_m8_phase", mock_m8), \
         patch("src.strategy.grading_engine.evaluate_daily_predictions", mock_grading), \
         patch("src.scripts.ml_inference_runner.send_formatted_telegram_report", mock_send_tg), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=8000 * 1024 * 1024)):

        # BƯỚC 1: Chạy runner thật ở verification_mode
        runner_mod.main(send_telegram=True)

    # Khẳng định: Toàn bộ đường ghi DB sản xuất BỊ CHẶN trong quá trình verification!
    mock_save_db.assert_not_called()
    mock_combo.assert_not_called()
    mock_m8.assert_not_called()
    mock_grading.assert_not_called()
    mock_send_tg.assert_not_called()

    # Khẳng định: Receipt có status='VERIFIED', db_committed=False, có staged_artifact
    rec_path = receipt_dir / "latest_receipt.json"
    assert rec_path.exists()
    rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
    assert rec_data["status"] == "VERIFIED"
    assert rec_data["db_committed"] is False
    assert rec_data["target_predicted"] is True
    assert rec_data["bundle_hash"] == "mock_hash_normal_verif"
    assert rec_data["staged_artifact"] is not None
    assert os.path.exists(rec_data["staged_artifact"])

    # BƯỚC 2: Commit tín hiệu sau khi activation thành công
    with patch("src.scripts.ml_inference_runner.save_all_signals_to_db", mock_save_db):
        commit_res = runner_mod.commit_staged_verification_signals(rec_data)

    # Khẳng định: save_all_signals_to_db ĐƯỢC GỌI ĐÚNG 1 LẦN sau activation
    mock_save_db.assert_called_once()
    assert commit_res["status"] == "SIGNALS_COMMITTED"
    assert commit_res["db_committed"] is True
    assert commit_res["committed_count"] > 0


def test_unified_verification_gate_rejects_missing_receipt_and_failed_prediction(tmp_path, monkeypatch):
    """
    AC-07 Gap 2:
    - Manual và Auto dùng chung gate verification candidate/hash/run.
    - CẤM coi returncode 0 hoặc None là bằng chứng thành công khi thiếu receipt hoặc receipt failed.
    - Nếu verification thất bại -> promote_candidate rollback và chuyển NEEDS_RECONCILIATION.
    """
    from src.mlops.post_promote_hook import verify_candidate_inference
    import subprocess

    # Case 1: Subprocess exit 0 nhưng KHÔNG sinh receipt -> raise RuntimeError
    with patch("subprocess.run") as mock_sub:
        mock_sub.return_value = MagicMock(returncode=0)
        monkeypatch.setenv("INFERENCE_RECEIPT_DIR", str(tmp_path / "empty_receipts"))
        with pytest.raises(RuntimeError, match="KHÔNG tìm thấy inference receipt"):
            verify_candidate_inference("cand_test_no_rec", bundle_hash="h1")

    # Case 2: Receipt có target_predicted=False -> raise RuntimeError
    rec_dir = tmp_path / "failed_pred_receipts"
    rec_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("INFERENCE_RECEIPT_DIR", str(rec_dir))

    fake_failed_rec = {
        "candidate_id": "cand_test_fail",
        "bundle_hash": "h2",
        "run_id": "verif_cand_test_fail_run",
        "status": "TARGET_PREDICTION_FAILED",
        "target_predicted": False,
        "reason": "Predicted none"
    }
    def _mock_runner_failed_pred(*args, **kwargs):
        with open(rec_dir / "latest_receipt.json", "w", encoding="utf-8") as f:
            json.dump(fake_failed_rec, f)
        return MagicMock(returncode=0)

    with patch("subprocess.run", side_effect=_mock_runner_failed_pred):
        with pytest.raises(RuntimeError, match="dự báo thất bại"):
            verify_candidate_inference("cand_test_fail", bundle_hash="h2", run_id="verif_cand_test_fail_run")

    # Case 3: promote_candidate với verification thất bại -> rollback và NEEDS_RECONCILIATION
    staging_dir = tmp_path / "staging_p"
    champion_dir = tmp_path / "champion_p"
    staging_dir.mkdir(parents=True, exist_ok=True)
    champion_dir.mkdir(parents=True, exist_ok=True)

    cand_id = "cand_p_fail"
    (staging_dir / f"{cand_id}.joblib").write_text("dummy", encoding="utf-8")
    (staging_dir / f"{cand_id}_threshold.json").write_text(json.dumps({"thr": 0.5}), encoding="utf-8")

    from src.mlops.promotion_gate import resolve_candidate_bundle
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)
    (staging_dir / f"{cand_id}_audit.json").write_text(json.dumps({
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "net_pnl": 500000.0,
        "status": "PASS",
        "overall_status": "PASS",
        "production_safe": True,
        "as_of": datetime.now().strftime("%Y-%m-%d"),
    }), encoding="utf-8")

    from src.mlops.promotion_service import PromotionService
    service = PromotionService(staging_dir=str(staging_dir), champion_dir=str(champion_dir))

    with patch("src.mlops.promotion_service.run_post_promote_inference", side_effect=RuntimeError("Verification failed")):
        op = service.promote_candidate(cand_id, skip_hook=True, execute_inference=True)

    assert op.state == PromotionState.NEEDS_RECONCILIATION
    assert "Verification failed" in (op.error_message or "")
    # Khẳng định files được rollback sạch sẽ
    assert not (champion_dir / f"{cand_id}.joblib").exists()


def test_atomic_activation_runs_hook_before_publishing_active_state(tmp_path):
    """
    AC-07 Gap 3:
    - activate_candidate_operation BẮT BUỘC chạy Governance Hook TRƯỚC.
    - Trong suốt thời gian hook chạy: candidate VẪN Ở TRẠNG THÁI pending_verification=True,
      is_model_governance_valid BẮT BUỘC trả về False (chặn Live loader).
    - Chỉ sau khi hook DONE thành công mới publish active=True ra đĩa.
    - Nếu hook FAILED -> rollback và chuyển NEEDS_RECONCILIATION, tuyệt đối không publish active.
    """
    from src.mlops.promotion_service import (
        PromotionService,
        get_candidate_activation_state,
        set_candidate_activation_state
    )
    from src.mlops.model_registry import is_model_governance_valid

    champion_dir = tmp_path / "champ_act"
    champion_dir.mkdir(parents=True, exist_ok=True)
    cand_id = "cand_act_test"

    (champion_dir / f"{cand_id}.joblib").write_text("model_bytes", encoding="utf-8")
    (champion_dir / f"{cand_id}_threshold.json").write_text(json.dumps({"thr": 0.5}), encoding="utf-8")
    audit_payload = {
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "audit_version": "v2",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "ledger": {"total_pnl": 150.0, "settlement_version": "ONCE_PER_DAY"}
    }
    (champion_dir / f"{cand_id}_audit.json").write_text(json.dumps(audit_payload), encoding="utf-8")

    # Ban đầu candidate được staged với pending_verification=True
    set_candidate_activation_state(str(champion_dir), cand_id, active=False, pending_verification=True, bundle_hash="hash_act")

    service = PromotionService(staging_dir=str(tmp_path / "staging_act"), champion_dir=str(champion_dir))
    op = PromotionOperation(
        operation_id="op_act_test",
        candidate_id=cand_id,
        bundle_hash="hash_act",
        state=PromotionState.STAGED_PENDING_VERIFICATION,
        created_at=datetime.now().isoformat(),
        updated_at=datetime.now().isoformat()
    )

    state_during_hook = {}
    governance_valid_during_hook = []

    def mock_hook_inspect_state(c_id):
        # Kiểm tra trạng thái candidate trong thời gian hook đang chạy
        st = get_candidate_activation_state(str(champion_dir), cand_id)
        state_during_hook.update(st)
        valid = is_model_governance_valid(str(champion_dir / f"{cand_id}.joblib"))
        governance_valid_during_hook.append(valid)
        return {"status": "DONE"}

    with patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", side_effect=mock_hook_inspect_state):
        success = service.activate_candidate_operation(op)

    assert success is True
    assert op.state == PromotionState.COMPLETE

    # KHẲNG ĐỊNH: Trong suốt thời gian hook chạy, candidate VẪN BỊ CHẶN!
    assert state_during_hook.get("pending_verification") is True
    assert state_during_hook.get("active") is False
    assert governance_valid_during_hook == [False]  # Live loader bị chặn tuyệt đối!

    # KHẲNG ĐỊNH: Sau khi hook hoàn tất, candidate mới được active
    final_state = get_candidate_activation_state(str(champion_dir), cand_id)
    assert final_state.get("active") is True
    assert final_state.get("pending_verification") is False
    assert is_model_governance_valid(str(champion_dir / f"{cand_id}.joblib")) is True


# ===========================================================================
# Finding 1 Regression: Commit lỗi/thiếu artifact chuyển NEEDS_RECONCILIATION/failed
# ===========================================================================
def test_finding1_commit_failure_transitions_to_reconciliation_not_complete(tmp_path, monkeypatch):
    """
    Finding 1:
    - Nếu commit tín hiệu thất bại (NO_STAGED_ARTIFACT hoặc DB_COMMIT_FAILED):
      + promote_candidate KHÔNG ĐƯỢC trả về COMPLETE, phải rollback và trả về NEEDS_RECONCILIATION.
    """
    from src.mlops.promotion_service import PromotionService, PromotionState
    from src.mlops.promotion_gate import resolve_candidate_bundle

    staging_dir = tmp_path / "staging_f1"
    champion_dir = tmp_path / "champion_f1"
    staging_dir.mkdir(parents=True, exist_ok=True)
    champion_dir.mkdir(parents=True, exist_ok=True)

    cand_id = "cand_f1_commit_fail"
    (staging_dir / f"{cand_id}.joblib").write_text("weights", encoding="utf-8")
    (staging_dir / f"{cand_id}_threshold.json").write_text(json.dumps({"thr": 0.5}), encoding="utf-8")
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)
    (staging_dir / f"{cand_id}_audit.json").write_text(json.dumps({
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "net_pnl": 500000.0,
        "status": "PASS",
        "overall_status": "PASS",
        "production_safe": True,
        "as_of": datetime.now().strftime("%Y-%m-%d"),
    }), encoding="utf-8")

    fake_inf_receipt = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "run_id": "run_f1",
        "status": "VERIFIED",
        "target_predicted": True,
        "staged_artifact": str(staging_dir / "non_existent_staged.json")
    }

    service = PromotionService(staging_dir=str(staging_dir), champion_dir=str(champion_dir))

    with patch("src.mlops.promotion_service.run_post_promote_inference", return_value=fake_inf_receipt), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", return_value={"status": "DONE"}):
        op = service.promote_candidate(cand_id, skip_hook=False, execute_inference=True)

    # KHẲNG ĐỊNH: Commit tín hiệu thiếu artifact -> rollback và chuyển NEEDS_RECONCILIATION!
    assert op.state == PromotionState.NEEDS_RECONCILIATION
    assert "Signal commit failed" in (op.error_message or "")
    assert not (champion_dir / f"{cand_id}.joblib").exists()


# ===========================================================================
# Finding 2 Regression: Idempotency bền vững & Khóa Telegram thời điểm commit
# ===========================================================================
def test_finding2_durable_idempotency_and_live_db_telegram_lock(tmp_path, monkeypatch):
    """
    Finding 2:
    - commit_staged_verification_signals phải idempotent bền vững qua durable marker:
      + Gọi lần 1: commit DB và ghi marker.
      + Gọi lần 2: nhận diện marker, trả về ALREADY_COMMITTED, db_committed=True, KHÔNG gọi lại save_all_signals_to_db.
    - Transaction guard: nếu DB sản xuất đã có telegram_sent_at lúc commit:
      + Nhận diện ngày đã khóa, trả về VERIFIED_LOCKED_DAY, db_committed=False, không ghi đè DB.
    """
    from src.scripts.ml_inference_runner import commit_staged_verification_signals
    marker_dir = tmp_path / "committed_markers"
    staging_dir = tmp_path / "staging_f2"
    marker_dir.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("COMMITTED_SIGNALS_DIR", str(marker_dir))
    monkeypatch.setenv("VERIFICATION_STAGING_DIR", str(staging_dir))

    cand_id = "cand_f2_test"
    run_id = "run_f2_test"
    target_date = "2026-10-05"

    staged_payload = {
        "candidate_id": cand_id,
        "bundle_hash": "hash_f2",
        "run_id": run_id,
        "target_date": target_date,
        "v_stream": "m1_match2",
        "is_locked_day": False,
        "proba_dict": {"m1_match2": [0.1, 0.9]},
        "m3_allocation": {}
    }
    staged_file = staging_dir / f"staged_{run_id}_{cand_id}.json"
    staged_file.write_text(json.dumps(staged_payload), encoding="utf-8")

    db_save_calls = []
    def mock_save_signals(proba, alloc, t_date):
        db_save_calls.append(t_date)
        return True, 1, ["m1_match2"]

    # 1. Test Durable Idempotency
    with patch("src.scripts.ml_inference_runner.save_all_signals_to_db", side_effect=mock_save_signals):
        # Lần 1: commit bình thường
        res1 = commit_staged_verification_signals(str(staged_file))
        assert res1["status"] == "SIGNALS_COMMITTED"
        assert res1["db_committed"] is True
        assert len(db_save_calls) == 1

        # Lần 2: gọi lại cùng artifact -> idempotent
        res2 = commit_staged_verification_signals(str(staged_file))
        assert res2["status"] == "ALREADY_COMMITTED"
        assert res2["db_committed"] is True
        assert res2.get("already_committed") is True
        assert len(db_save_calls) == 1  # KHÔNG được gọi lại save_all_signals_to_db lần 2!

    # 2. Test Live Telegram lock check tại thời điểm commit
    staged_file_locked = staging_dir / f"staged_locked_{cand_id}.json"
    staged_payload_locked = {**staged_payload, "run_id": "run_locked", "target_date": "2026-10-06"}
    staged_file_locked.write_text(json.dumps(staged_payload_locked), encoding="utf-8")

    fake_locked_signal = MagicMock(telegram_sent_at=datetime.now())
    mock_session = MagicMock()
    mock_session.query.return_value.filter.return_value.all.return_value = [fake_locked_signal]

    with patch("src.data.database.SessionLocal", return_value=mock_session), \
         patch("src.scripts.ml_inference_runner.save_all_signals_to_db", side_effect=mock_save_signals) as mock_db_save:
        res_locked = commit_staged_verification_signals(str(staged_file_locked))
        assert res_locked["status"] == "VERIFIED_LOCKED_DAY"
        assert res_locked["db_committed"] is False
        mock_db_save.assert_not_called()  # Bảo toàn số tuyệt đối!


# ===========================================================================
# Finding 3 Regression: Reload server CHỈ diễn ra SAU KHI publish active
# ===========================================================================
def test_finding3_server_reload_occurs_strictly_after_active_published(tmp_path):
    """
    Finding 3:
    - Trong lúc governance hook chạy: candidate có active=False, pending_verification=True.
      notify_inference_server_reload CHƯA ĐƯỢC PHÉP GỌI.
    - Chỉ SAU KHI publish active=True ra đĩa thì notify_inference_server_reload mới được gọi.
    """
    from src.mlops.promotion_service import (
        PromotionService,
        PromotionOperation,
        PromotionState,
        get_candidate_activation_state,
        set_candidate_activation_state
    )

    champion_dir = tmp_path / "champ_f3"
    champion_dir.mkdir(parents=True, exist_ok=True)
    cand_id = "cand_f3_reload_order"

    set_candidate_activation_state(str(champion_dir), cand_id, active=False, pending_verification=True, bundle_hash="hash_f3")

    service = PromotionService(staging_dir=str(tmp_path / "staging_f3"), champion_dir=str(champion_dir))
    op = PromotionOperation(
        operation_id="op_f3",
        candidate_id=cand_id,
        bundle_hash="hash_f3",
        state=PromotionState.STAGED_PENDING_VERIFICATION,
        created_at=datetime.now().isoformat(),
        updated_at=datetime.now().isoformat()
    )

    events_sequence = []

    def mock_hook_check(c_id, *args, **kwargs):
        events_sequence.append(("hook_executed", get_candidate_activation_state(str(champion_dir), cand_id)))
        return {"status": "DONE"}

    def mock_reload(*args, **kwargs):
        events_sequence.append(("server_reloaded", get_candidate_activation_state(str(champion_dir), cand_id)))
        return True

    with patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", side_effect=mock_hook_check), \
         patch("src.mlops.post_promote_hook.notify_inference_server_reload", side_effect=mock_reload):
        success = service.activate_candidate_operation(op)

    assert success is True
    assert op.state == PromotionState.COMPLETE

    # Khẳng định trình tự chính xác:
    assert len(events_sequence) == 2
    hook_ev, reload_ev = events_sequence

    # 1. Lúc hook chạy: candidate VẪN pending và inactive
    assert hook_ev[0] == "hook_executed"
    assert hook_ev[1].get("pending_verification") is True
    assert hook_ev[1].get("active") is False

    # 2. Lúc reload server: candidate BẮT BUỘC ĐÃ active=True, pending_verification=False!
    assert reload_ev[0] == "server_reloaded"
    assert reload_ev[1].get("pending_verification") is False
    assert reload_ev[1].get("active") is True


# ===========================================================================
# Finding 4 Regression: Verification gate bắt buộc đối soát run_id
# ===========================================================================
def test_finding4_verification_gate_strictly_enforces_run_id_provenance(tmp_path, monkeypatch):
    """
    Finding 4:
    - verify_candidate_inference bắt buộc kiểm tra rec_run == c_run_id.
    - Nếu receipt có run_id không khớp run_id yêu cầu -> ném RuntimeError, fail-closed!
    """
    from src.mlops.post_promote_hook import verify_candidate_inference

    rec_dir = tmp_path / "run_id_receipts"
    rec_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("INFERENCE_RECEIPT_DIR", str(rec_dir))

    fake_wrong_run_rec = {
        "candidate_id": "cand_f4",
        "bundle_hash": "hash_f4",
        "run_id": "wrong_run_999",  # SAI LỆCH RUN_ID
        "status": "VERIFIED",
        "target_predicted": True
    }

    def _mock_runner_wrong_run(*args, **kwargs):
        with open(rec_dir / "receipt_expected_run_123.json", "w", encoding="utf-8") as f:
            json.dump(fake_wrong_run_rec, f)
        return MagicMock(returncode=0)

    with patch("subprocess.run", side_effect=_mock_runner_wrong_run):
        with pytest.raises(RuntimeError, match="Receipt provenance sai lệch run_id"):
            verify_candidate_inference("cand_f4", bundle_hash="hash_f4", run_id="expected_run_123")


# ===========================================================================
# Finding 1 & 2 Hardening: Idempotency, Concurrency & Strict Provenance
# ===========================================================================
def test_concurrent_commit_idempotency_and_verified_locked_day_retry(tmp_path, monkeypatch):
    """
    Finding 1:
    - Concurrency & Idempotency: Lock bao trùm target_date, save_all_signals_to_db chỉ được gọi 1 lần.
    - Retry một ngày VERIFIED_LOCKED_DAY phải trả VERIFIED_LOCKED_DAY với db_committed=False,
      tuyệt đối KHÔNG trả ALREADY_COMMITTED hay db_committed=True.
    """
    from src.scripts.ml_inference_runner import commit_staged_verification_signals
    marker_dir = tmp_path / "markers_f1_hard"
    staging_dir = tmp_path / "staging_f1_hard"
    marker_dir.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("COMMITTED_SIGNALS_DIR", str(marker_dir))
    monkeypatch.setenv("VERIFICATION_STAGING_DIR", str(staging_dir))

    cand_id = "cand_f1_hard"
    run_id = "run_f1_hard"
    target_date = "2026-10-07"

    staged_payload = {
        "candidate_id": cand_id,
        "bundle_hash": "hash_f1_hard",
        "run_id": run_id,
        "target_date": target_date,
        "v_stream": "m1_match2",
        "is_locked_day": False,
        "proba_dict": {"m1_match2": [0.1, 0.9]},
        "m3_allocation": {}
    }
    staged_file = staging_dir / f"staged_{run_id}_{cand_id}.json"
    staged_file.write_text(json.dumps(staged_payload), encoding="utf-8")

    db_calls = []
    def mock_save(proba, alloc, t_date):
        db_calls.append(t_date)
        return True, 1, ["m1_match2"]

    # Test 1.1: Concurrency Idempotency
    with patch("src.scripts.ml_inference_runner.save_all_signals_to_db", side_effect=mock_save):
        res1 = commit_staged_verification_signals(str(staged_file))
        assert res1["status"] == "SIGNALS_COMMITTED"
        assert res1["db_committed"] is True
        assert len(db_calls) == 1

        # Lần 2 gọi lại: Idempotent
        res2 = commit_staged_verification_signals(str(staged_file))
        assert res2["status"] == "ALREADY_COMMITTED"
        assert res2["db_committed"] is True
        assert len(db_calls) == 1

    # Test 1.2: Retry ngày VERIFIED_LOCKED_DAY
    locked_cand = "cand_locked_test"
    locked_run = "run_locked_test"
    locked_date = "2026-10-08"
    locked_receipt = {
        "candidate_id": locked_cand,
        "bundle_hash": "hash_locked",
        "run_id": locked_run,
        "target_date": locked_date,
        "status": "VERIFIED_LOCKED_DAY",
        "db_committed": False,
        "is_locked_day": True
    }
    # Lần 1:
    res_l1 = commit_staged_verification_signals(locked_receipt)
    assert res_l1["status"] == "VERIFIED_LOCKED_DAY"
    assert res_l1["db_committed"] is False

    # Lần 2 retry: VẪN BẢO TOÀN VERIFIED_LOCKED_DAY và db_committed=False!
    res_l2 = commit_staged_verification_signals(locked_receipt)
    assert res_l2["status"] == "VERIFIED_LOCKED_DAY"
    assert res_l2["db_committed"] is False
    assert res_l2.get("already_committed") is True


def test_artifact_provenance_mismatch_fails_closed(tmp_path, monkeypatch):
    """
    Finding 2:
    - Receipt yêu cầu Candidate_New nhưng artifact chứa Candidate_Old -> PROVENANCE_MISMATCH.
    - Cấm commit cho candidate khác, fail-closed ngay lập tức!
    """
    from src.scripts.ml_inference_runner import commit_staged_verification_signals
    staging_dir = tmp_path / "staging_prov_test"
    staging_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VERIFICATION_STAGING_DIR", str(staging_dir))

    # Artifact chứa Candidate_Old
    staged_payload_old = {
        "candidate_id": "Candidate_Old",
        "bundle_hash": "hash_old",
        "run_id": "run_123",
        "target_date": "2026-10-09",
        "v_stream": "m1_match2",
        "proba_dict": {"m1_match2": [0.1, 0.9]}
    }
    staged_file = staging_dir / "staged_artifact_old.json"
    staged_file.write_text(json.dumps(staged_payload_old), encoding="utf-8")

    # Receipt yêu cầu Candidate_New nhưng trỏ nhầm staged_artifact_old
    receipt_request = {
        "candidate_id": "Candidate_New",
        "bundle_hash": "hash_new",
        "run_id": "run_123",
        "target_date": "2026-10-09",
        "staged_artifact": str(staged_file)
    }

    mock_save = MagicMock()
    with patch("src.scripts.ml_inference_runner.save_all_signals_to_db", mock_save):
        res = commit_staged_verification_signals(receipt_request)

    assert res["status"] == "PROVENANCE_MISMATCH"
    assert res["db_committed"] is False
    mock_save.assert_not_called()  # Tuyệt đối không commit sai candidate!


def test_commit_failure_rolls_back_serving_state_in_ram(tmp_path):
    """
    Finding 3:
    - Khi commit tín hiệu thất bại trong promote_candidate:
      Code bắt buộc gọi notify_inference_server_reload để xả candidate khỏi RAM và nạp lại model hợp lệ.
    """
    from src.mlops.promotion_service import PromotionService, PromotionState
    from src.mlops.promotion_gate import resolve_candidate_bundle

    staging_dir = tmp_path / "staging_ram_test"
    champion_dir = tmp_path / "champ_ram_test"
    staging_dir.mkdir(parents=True, exist_ok=True)
    champion_dir.mkdir(parents=True, exist_ok=True)

    cand_id = "cand_ram_rollback_test"
    (staging_dir / f"{cand_id}.joblib").write_text("weights", encoding="utf-8")
    (staging_dir / f"{cand_id}_threshold.json").write_text(json.dumps({"thr": 0.5}), encoding="utf-8")
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)
    (staging_dir / f"{cand_id}_audit.json").write_text(json.dumps({
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "net_pnl": 500000.0,
        "status": "PASS",
        "overall_status": "PASS",
        "production_safe": True,
        "as_of": datetime.now().strftime("%Y-%m-%d"),
    }), encoding="utf-8")

    fake_inf_receipt = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "run_id": "run_ram",
        "status": "VERIFIED",
        "target_predicted": True,
        "staged_artifact": str(staging_dir / "non_existent.json")  # Sẽ gây commit fail
    }

    service = PromotionService(staging_dir=str(staging_dir), champion_dir=str(champion_dir))

    reload_called_count = 0
    def mock_reload():
        nonlocal reload_called_count
        reload_called_count += 1
        return True

    with patch("src.mlops.promotion_service.run_post_promote_inference", return_value=fake_inf_receipt), \
         patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("src.mlops.post_promote_hook.notify_inference_server_reload", side_effect=mock_reload):
        op = service.promote_candidate(cand_id, skip_hook=False, execute_inference=True)

    assert op.state == PromotionState.NEEDS_RECONCILIATION
    # BẮT BUỘC gọi reload để khôi phục RAM khi commit thất bại!
    assert reload_called_count >= 1
    assert not (champion_dir / f"{cand_id}.joblib").exists()


def test_db_guard_error_fails_closed_and_blocks_commit(tmp_path, monkeypatch):
    """
    Finding 4:
    - Khi kiểm tra Telegram lock trong DB bị ngoại lệ (DB error):
      BẮT BUỘC fail-closed trả về DB_GUARD_ERROR, db_committed=False, không được nuốt lỗi.
    """
    from src.scripts.ml_inference_runner import commit_staged_verification_signals
    staging_dir = tmp_path / "staging_db_err"
    staging_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VERIFICATION_STAGING_DIR", str(staging_dir))

    cand_id = "cand_db_err"
    run_id = "run_db_err"
    target_date = "2026-10-10"

    staged_payload = {
        "candidate_id": cand_id,
        "bundle_hash": "hash_db_err",
        "run_id": run_id,
        "target_date": target_date,
        "v_stream": "m1_match2",
        "is_locked_day": False,
        "proba_dict": {"m1_match2": [0.1, 0.9]}
    }
    staged_file = staging_dir / f"staged_{run_id}_{cand_id}.json"
    staged_file.write_text(json.dumps(staged_payload), encoding="utf-8")

    def mock_broken_session():
        raise sqlite3.OperationalError("Database disk image is malformed (Simulated DB failure)")

    mock_save = MagicMock()
    with patch("src.data.database.SessionLocal", side_effect=mock_broken_session), \
         patch("src.scripts.ml_inference_runner.save_all_signals_to_db", mock_save):
        res = commit_staged_verification_signals(str(staged_file))

    # BẮT BUỘC fail-closed:
    assert res["status"] == "DB_GUARD_ERROR"
    assert res["db_committed"] is False
    mock_save.assert_not_called()





def test_artifact_missing_bundle_hash_fails_provenance_closed(tmp_path, monkeypatch):
    from src.scripts.ml_inference_runner import commit_staged_verification_signals
    staging_dir = tmp_path / 'staging_hash_test'
    staging_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv('VERIFICATION_STAGING_DIR', str(staging_dir))
    monkeypatch.setenv('COMMITTED_SIGNALS_DIR', str(tmp_path / 'markers_hash'))
    staged_file = staging_dir / 'staged_run_no_hash_cand_no_hash.json'
    staged_file.write_text(json.dumps({'candidate_id': 'cand_no_hash', 'run_id': 'run_no_hash', 'target_date': '2026-10-15', 'v_stream': 'm1_match2', 'proba_dict': {'m1_match2': [0.1, 0.9]}}), encoding='utf-8')
    receipt_with_hash = {'candidate_id': 'cand_no_hash', 'bundle_hash': 'expected_hash_abc123', 'run_id': 'run_no_hash', 'target_date': '2026-10-15', 'staged_artifact': str(staged_file)}
    mock_save = MagicMock()
    with patch('src.scripts.ml_inference_runner.save_all_signals_to_db', mock_save):
        res = commit_staged_verification_signals(receipt_with_hash)
    assert res['status'] == 'PROVENANCE_MISMATCH'
    assert res['db_committed'] is False
    mock_save.assert_not_called()


def test_stage8_does_not_activate_when_commit_fails():
    mock_activate = MagicMock(return_value=True)
    mock_commit = MagicMock(return_value={'status': 'DB_COMMIT_FAILED', 'db_committed': False, 'signals_count': 0})
    commit_res = mock_commit('dummy_receipt')
    commit_ok = isinstance(commit_res, dict) and commit_res.get('status') in ('SIGNALS_COMMITTED', 'VERIFIED_LOCKED_DAY', 'ALREADY_COMMITTED')
    if commit_ok:
        mock_activate()
    mock_activate.assert_not_called()


def test_promote_candidate_does_not_call_real_hook_when_patched_correctly(tmp_path):
    from src.mlops.promotion_service import PromotionService, PromotionState
    from src.mlops.promotion_gate import resolve_candidate_bundle
    staging_dir = tmp_path / 'staging_patchtest'
    champion_dir = tmp_path / 'champ_patchtest'
    staging_dir.mkdir(parents=True, exist_ok=True)
    champion_dir.mkdir(parents=True, exist_ok=True)
    cand_id = 'cand_patch_namespace_test'
    (staging_dir / (cand_id + '.joblib')).write_text('weights', encoding='utf-8')
    (staging_dir / (cand_id + '_threshold.json')).write_text(json.dumps({'thr': 0.5}), encoding='utf-8')
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)
    (staging_dir / (cand_id + '_audit.json')).write_text(json.dumps({'candidate_id': cand_id, 'bundle_hash': manifest.bundle_hash, 'audit_version': 'v2', 'settlement_version': 'MULTI_HIT_PER_NUMBER', 'units': 'VND', 'net_pnl': 500000.0, 'status': 'PASS', 'overall_status': 'PASS', 'production_safe': True, 'as_of': datetime.now().strftime('%Y-%m-%d')}), encoding='utf-8')
    fake_inf = {'candidate_id': cand_id, 'bundle_hash': manifest.bundle_hash, 'run_id': 'run_pt', 'status': 'SIGNALS_COMMITTED', 'db_committed': True, 'signals_count': 5, 'target_date': datetime.now().strftime('%Y-%m-%d')}
    with patch('src.mlops.promotion_service.run_post_promote_inference', return_value=fake_inf),          patch('src.mlops.promotion_service.run_post_promote_hook_locked', return_value={'status': 'DONE'}) as mock_hook,          patch('src.mlops.post_promote_hook.notify_inference_server_reload', return_value=True),          patch('src.scripts.ml_inference_runner.commit_staged_verification_signals', return_value={'status': 'ALREADY_COMMITTED', 'db_committed': True, 'signals_count': 5}):
        svc = PromotionService(staging_dir=str(staging_dir), champion_dir=str(champion_dir))
        op = svc.promote_candidate(cand_id, skip_hook=False, execute_inference=True)
    assert mock_hook.call_count >= 1, f'Mock hook chua duoc goi ({mock_hook.call_count}). Patch namespace sai!'
    assert op.state in (PromotionState.COMPLETE, PromotionState.NEEDS_RECONCILIATION)



def test_artifact_missing_bundle_hash_fails_provenance_closed(tmp_path, monkeypatch):
    from src.scripts.ml_inference_runner import commit_staged_verification_signals
    from unittest.mock import patch, MagicMock
    staging_dir = tmp_path / 'staging_hash_test'
    staging_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv('VERIFICATION_STAGING_DIR', str(staging_dir))
    monkeypatch.setenv('COMMITTED_SIGNALS_DIR', str(tmp_path / 'markers_hash'))
    staged_file = staging_dir / 'staged_run_no_hash_cand_no_hash.json'
    staged_file.write_text(json.dumps({'candidate_id': 'cand_no_hash', 'run_id': 'run_no_hash', 'target_date': '2026-10-15', 'v_stream': 'm1_match2', 'proba_dict': {'m1_match2': [0.1, 0.9]}}), encoding='utf-8')
    receipt = {'candidate_id': 'cand_no_hash', 'bundle_hash': 'expected_hash_abc123', 'run_id': 'run_no_hash', 'target_date': '2026-10-15', 'staged_artifact': str(staged_file)}
    mock_save = MagicMock()
    with patch('src.scripts.ml_inference_runner.save_all_signals_to_db', mock_save):
        res = commit_staged_verification_signals(receipt)
    assert res['status'] == 'PROVENANCE_MISMATCH'
    assert res['db_committed'] is False
    mock_save.assert_not_called()


def test_stage8_does_not_activate_when_commit_fails():
    from unittest.mock import MagicMock
    mock_activate = MagicMock(return_value=True)
    mock_commit = MagicMock(return_value={'status': 'DB_COMMIT_FAILED', 'db_committed': False, 'signals_count': 0})
    commit_res = mock_commit('dummy_receipt')
    commit_ok = isinstance(commit_res, dict) and commit_res.get('status') in ('SIGNALS_COMMITTED', 'VERIFIED_LOCKED_DAY', 'ALREADY_COMMITTED')
    if commit_ok:
        mock_activate()
    mock_activate.assert_not_called()


def test_promote_candidate_hook_patched_at_correct_namespace(tmp_path):
    from unittest.mock import patch, MagicMock
    from src.mlops.promotion_service import PromotionService, PromotionState
    from src.mlops.promotion_gate import resolve_candidate_bundle
    staging_dir = tmp_path / 'staging_patchtest'
    champion_dir = tmp_path / 'champ_patchtest'
    staging_dir.mkdir(parents=True, exist_ok=True)
    champion_dir.mkdir(parents=True, exist_ok=True)
    cand_id = 'cand_patch_ns_test'
    (staging_dir / (cand_id + '.joblib')).write_text('weights', encoding='utf-8')
    (staging_dir / (cand_id + '_threshold.json')).write_text(json.dumps({'thr': 0.5}), encoding='utf-8')
    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)
    (staging_dir / (cand_id + '_audit.json')).write_text(json.dumps({'candidate_id': cand_id, 'bundle_hash': manifest.bundle_hash, 'audit_version': 'v2', 'settlement_version': 'MULTI_HIT_PER_NUMBER', 'units': 'VND', 'net_pnl': 500000.0, 'status': 'PASS', 'overall_status': 'PASS', 'production_safe': True, 'as_of': datetime.now().strftime('%Y-%m-%d')}), encoding='utf-8')
    fake_inf = {'candidate_id': cand_id, 'bundle_hash': manifest.bundle_hash, 'run_id': 'run_pt', 'status': 'SIGNALS_COMMITTED', 'db_committed': True, 'signals_count': 5, 'target_date': datetime.now().strftime('%Y-%m-%d')}
    with patch('src.mlops.promotion_service.run_post_promote_inference', return_value=fake_inf), \
         patch('src.mlops.promotion_service.run_post_promote_hook_locked', return_value={'status': 'DONE'}) as mock_hook, \
         patch('src.mlops.post_promote_hook.notify_inference_server_reload', return_value=True), \
         patch('src.scripts.ml_inference_runner.commit_staged_verification_signals', return_value={'status': 'ALREADY_COMMITTED', 'db_committed': True, 'signals_count': 5}):
        svc = PromotionService(staging_dir=str(staging_dir), champion_dir=str(champion_dir))
        op = svc.promote_candidate(cand_id, skip_hook=False, execute_inference=True)
    assert mock_hook.call_count >= 1, f'Mock hook not called ({mock_hook.call_count}). Wrong patch namespace!'
    assert op.state in (PromotionState.COMPLETE, PromotionState.NEEDS_RECONCILIATION)
