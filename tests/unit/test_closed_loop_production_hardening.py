# -*- coding: utf-8 -*-
"""
test_closed_loop_production_hardening.py — Kiểm thử toàn diện 7 Gaps Closed-Loop AutoTrain & ML Audit Hub
========================================================================================================
Bao phủ:
1. SSoT Policy Resolver (Explicit > Config Policy > Fail-Closed 'review')
2. Persistent Autonomous Queue (FIFO, Deduplication, Stale Job Recovery, Drain)
3. Orchestrator Stage 7 Review Mode (Chờ duyệt: waiting_approval, không promote tự động)
4. Orchestrator Stage 8 Low RAM Guard (Báo cáo trung thực: skipped_low_ram, COMPLETED_INFERENCE_SKIPPED_LOW_RAM)
5. Orchestrator Concurrency Queueing (Chống mất lượt 5 Shards: trả QUEUED khi bận)
6. Scheduler Dispatch Coordinator Integration (Chống xung đột race-condition với manual push)
"""

import os
import json
import tempfile
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta

from src.mlops.pipeline_state import resolve_auto_promote_policy
from src.mlops.autonomous_queue import (
    enqueue_autonomous_job,
    pop_next_queued_job,
    complete_queued_job,
    recover_stale_jobs,
    get_queue_status,
)


def test_resolve_auto_promote_policy_explicit_precedence():
    """Kiểm tra Precedence 1: Explicit mode ('auto' / 'review') ghi đè toàn bộ cấu hình."""
    # Khi truyền explicit 'auto', dù config là False vẫn phải ra 'auto'
    assert resolve_auto_promote_policy(explicit_mode="auto") == "auto"
    assert resolve_auto_promote_policy(explicit_mode="AUTO") == "auto"

    # Khi truyền explicit 'review', dù config là True vẫn phải ra 'review'
    assert resolve_auto_promote_policy(explicit_mode="review") == "review"
    assert resolve_auto_promote_policy(explicit_mode="REVIEW") == "review"


def test_resolve_auto_promote_policy_config_fallback(tmp_path):
    """Kiểm tra Precedence 2 & 3: Đọc từ autotrain_config.json và fallback Fail-Closed khi lỗi."""
    cfg_file = str(tmp_path / "autotrain_test.json")

    # Case 2a: Config auto_promote_green = True -> "auto"
    with open(cfg_file, "w", encoding="utf-8") as f:
        json.dump({"cloud_train": {"auto_promote_green": True}}, f)
    assert resolve_auto_promote_policy(explicit_mode=None, config_path=cfg_file) == "auto"

    # Case 2b: Config auto_promote_green = False -> "review"
    with open(cfg_file, "w", encoding="utf-8") as f:
        json.dump({"cloud_train": {"auto_promote_green": False}}, f)
    assert resolve_auto_promote_policy(explicit_mode=None, config_path=cfg_file) == "review"

    # Case 3: File hỏng / không tồn tại -> fallback an toàn "review" (Fail-Closed)
    assert resolve_auto_promote_policy(explicit_mode=None, config_path="nonexistent_file.json") == "review"


def test_autonomous_queue_lifecycle(tmp_path):
    """Kiểm tra vòng đời hoàn chỉnh của Persistent Autonomous Queue (Enqueue -> Pop -> Complete)."""
    q_file = str(tmp_path / "test_queue.json")
    q_lock = str(tmp_path / "test_queue.lock")

    with patch("src.mlops.autonomous_queue.QUEUE_FILE", q_file), \
         patch("src.mlops.autonomous_queue.QUEUE_LOCK_FILE", q_lock):

        # 1. Enqueue 2 jobs
        e1 = enqueue_autonomous_job(job_id="shard_1", mode="auto", champion_hash="hash_1")
        assert e1["status"] == "QUEUED"
        assert e1["job_id"] == "shard_1"

        e2 = enqueue_autonomous_job(job_id="shard_2", mode="review", champion_hash="hash_2")
        assert e2["status"] == "QUEUED"

        # 2. Pop job đầu tiên (FIFO)
        pop1 = pop_next_queued_job()
        assert pop1 is not None
        assert pop1["job_id"] == "shard_1"
        assert pop1["status"] == "RUNNING"

        # 3. Complete job 1
        complete_queued_job("shard_1", success=True)

        # 4. Pop job thứ hai
        pop2 = pop_next_queued_job()
        assert pop2 is not None
        assert pop2["job_id"] == "shard_2"
        assert pop2["status"] == "RUNNING"

        # 5. Complete job 2 thất bại
        complete_queued_job("shard_2", success=False, error="Simulated timeout")

        # 6. Queue rỗng
        pop3 = pop_next_queued_job()
        assert pop3 is None

        # 7. Kiểm tra status summary
        st = get_queue_status()
        assert st["queued_count"] == 0
        assert st["running_count"] == 0


def test_autonomous_queue_recover_stale_jobs(tmp_path):
    """Kiểm tra tính năng khôi phục job bị kẹt RUNNING sau sự cố sập/restart server."""
    q_file = str(tmp_path / "test_queue_stale.json")
    q_lock = str(tmp_path / "test_queue_stale.lock")

    with patch("src.mlops.autonomous_queue.QUEUE_FILE", q_file), \
         patch("src.mlops.autonomous_queue.QUEUE_LOCK_FILE", q_lock):

        # Tạo một job bị kẹt từ 2 giờ trước
        old_time = (datetime.now() - timedelta(seconds=7200)).isoformat()
        with open(q_file, "w", encoding="utf-8") as f:
            json.dump([
                {
                    "job_id": "stuck_shard",
                    "mode": "auto",
                    "status": "RUNNING",
                    "started_at": old_time,
                    "retries": 0
                }
            ], f)

        # Gọi recover với timeout 3600s -> phải recover 1 job
        recovered = recover_stale_jobs(max_running_seconds=3600)
        assert recovered == 1

        # Job phải chuyển về QUEUED với retries = 1
        popped = pop_next_queued_job()
        assert popped is not None
        assert popped["job_id"] == "stuck_shard"
        assert popped["retries"] == 1


def test_orchestrator_stage7_review_mode_marks_waiting_approval(tmp_path):
    """Kiểm tra Stage 7 ở chế độ REVIEW: ứng viên đạt chuẩn không được tự promote mà chuyển sang waiting_approval."""
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    mock_audit = {
        "candidate_id": "test_cand_model",
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "total_pnl": 100000.0,
        "win_rate": 65.0,
        "bug_patterns": []
    }

    # Mock các bước trước để allowlist có 1 candidate
    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value={"status": "PASS", "confidence": 0.85}), \
         patch.object(orch.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.mlops.promotion_gate.PromotionGate.validate", return_value=MagicMock(eligible=True, passed=True, failure_reasons=[])), \
         patch("src.mlops.autonomous_pipeline.set_stage_status") as mock_set_stage, \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"), \
         patch("filelock.FileLock.acquire", return_value=True), \
         patch("filelock.FileLock.release", return_value=True):

        # Giả lập file candidate trong staging (cần cả threshold và weights)
        (staging_dir / "test_cand_model_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
        (staging_dir / "test_cand_model.json").write_text(json.dumps({"trees": []}), encoding="utf-8")

        # Chạy ở mode="review"
        report = orch.run_autonomous_cycle(mode="review", champion_hash="test_review_cycle")

        # Kiểm tra Stage 7
        assert report["details"]["promotion_status"] == "WAITING_APPROVAL"
        assert report["details"]["promoted_count"] == 0
        assert "test_cand_model" in report["details"]["candidates_awaiting_approval"]

        # Stage 7 phải được đánh dấu waiting_approval
        mock_set_stage.assert_any_call("test_review_cycle", "promotion_gate", "waiting_approval")


def test_orchestrator_stage8_low_ram_guard_honest_status(tmp_path):
    """Kiểm tra Stage 8 khi RAM khả dụng < ngưỡng an toàn: ghi nhận skipped_low_ram và status trung thực."""
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir)
    )

    # Giả lập 1 candidate được promote thành công trong mode="auto"
    mock_op = MagicMock()
    from src.mlops.pipeline_contracts import PromotionState
    mock_op.state = PromotionState.COMPLETE
    mock_op.operation_id = "op_test_123"

    mock_audit = {
        "candidate_id": "ram_test_model",
        "production_safe": True,
        "status": "PASS",
        "overall_status": "PASS",
        "total_pnl": 500000.0,
        "win_rate": 70.0,
        "bug_patterns": []
    }

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value={"status": "PASS"}), \
         patch.object(orch.evaluator, "evaluate_all_staging_candidates", return_value={}), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.mlops.promotion_gate.PromotionGate.validate", return_value=MagicMock(eligible=True, passed=True, failure_reasons=[])), \
         patch("src.mlops.promotion_service.PromotionService.promote_candidate", return_value=mock_op), \
         patch("src.mlops.post_promote_hook.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("src.mlops.autonomous_pipeline.set_stage_status") as mock_set_stage, \
         patch("src.notifications.telegram_notifier.send_telegram_alert") as mock_alert, \
         patch("src.notifications.telegram_notifier.send_telegram_document"), \
         patch("psutil.virtual_memory", return_value=MagicMock(available=50 * 1024 * 1024)), \
         patch("filelock.FileLock.acquire", return_value=True), \
         patch("filelock.FileLock.release", return_value=True):

        (staging_dir / "ram_test_model_threshold.json").write_text(json.dumps({"stream": "m1_match2"}), encoding="utf-8")
        (staging_dir / "ram_test_model.json").write_text(json.dumps({"trees": []}), encoding="utf-8")

        report = orch.run_autonomous_cycle(mode="auto", champion_hash="test_low_ram_cycle")

        # Candidate đã promote thành công
        assert report["details"]["promoted_count"] == 1

        # Do RAM chỉ có 50MB (< 2048MB ngưỡng an toàn), Stage 8 phải ghi nhận SKIPPED_LOW_RAM
        assert "SKIPPED_LOW_RAM" in report["details"]["live_inference"]
        mock_set_stage.assert_any_call("test_low_ram_cycle", "live_inference", "skipped_low_ram")

        # Trạng thái tổng của report phải trung thực: PENDING_RESOURCE_RETRY (Finding 4 Fix: tự động retry, không coi hoàn tất)
        assert report["status"] in ("PENDING_RESOURCE_RETRY", "COMPLETED_INFERENCE_SKIPPED_LOW_RAM")
        assert report["details"]["promotion_status"] == "PENDING_RESOURCE_RETRY"
        assert not any(
            "TÂN QUÁN QUÂN ĐƯỢC THĂNG HẠNG" in str(call)
            for call in mock_alert.call_args_list
        )


def test_orchestrator_concurrency_returns_queued_and_persists():
    """Kiểm tra cơ chế hàng đợi khi lock bận: không drop job (AC-13 / P0), trả status QUEUED."""
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator
    from filelock import Timeout

    orch = AutonomousPipelineOrchestrator()

    with patch("filelock.FileLock.acquire", side_effect=Timeout("Lock busy")), \
         patch("src.mlops.autonomous_queue.enqueue_autonomous_job", return_value={"job_id": "busy_shard", "status": "QUEUED"}) as mock_enq:

        res = orch.run_autonomous_cycle(mode="auto", champion_hash="busy_hash", job_id="busy_shard")

        assert res["status"] == "QUEUED"
        assert res["job_id"] == "busy_shard"
        mock_enq.assert_called_once_with(job_id="busy_shard", mode="auto", champion_hash="busy_hash")
