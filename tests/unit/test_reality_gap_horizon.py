"""
tests/unit/test_reality_gap_horizon.py — Unit Tests for Horizon Alignment & Empty Contract (PR1a / AC-01)
========================================================================================================
Mục tiêu (AC-01, Finding F1, T1.1, T1.4):
1. check_horizon_alignment gọi với keyword arguments không bị TypeError do trùng 'days'.
2. Khi một hoặc cả hai vế (sandbox / holdout) rỗng hoặc thiếu mẫu:
   - status PHẢI là 'NOT_EVALUABLE'
   - within_ci PHẢI là False (TUYỆT ĐỐI KHÔNG ĐƯỢC trả True)
3. Hỗ trợ nhận sandbox_daily_pnls tường minh hoặc lấy từ replay; hỗ trợ random_seed.
"""

import pytest
from src.strategy.reality_gap_evaluator import RealityGapEvaluator


def test_horizon_alignment_empty_lists_return_not_evaluable():
    """T1.4 & AC-01: Rỗng cả 2 vế phải trả status=NOT_EVALUABLE và within_ci=False (chống bug cũ return True)."""
    ev = RealityGapEvaluator()
    res = ev.check_horizon_alignment(
        model_name="MB_test_cand",
        days=90,
        holdout_daily_pnls=[],
        sandbox_daily_pnls=[],
    )
    assert res["within_ci"] is False, "Empty series must NEVER be within CI"
    assert res.get("status") == "NOT_EVALUABLE" or res.get("evaluable") is False


def test_horizon_alignment_empty_holdout_returns_not_evaluable():
    """T1.4 & AC-01: Thiếu holdout phải trả within_ci=False."""
    ev = RealityGapEvaluator()
    res = ev.check_horizon_alignment(
        model_name="MB_test_cand",
        days=90,
        holdout_daily_pnls=None,
        sandbox_daily_pnls=[100.0] * 90,
    )
    assert res["within_ci"] is False
    assert res.get("status") == "NOT_EVALUABLE" or res.get("evaluable") is False


def test_horizon_alignment_call_signature_keyword_safe():
    """T1.1 & AC-01: Gọi với keyword args không bị TypeError (F1 fix)."""
    ev = RealityGapEvaluator()
    # Test gọi đúng keyword không bị ném TypeError
    res = ev.check_horizon_alignment(
        model_name="MB_test_cand",
        days=90,
        holdout_daily_pnls=[500.0] * 90,
        sandbox_daily_pnls=[500.0] * 90,
        random_seed=42,
    )
    assert "within_ci" in res
    assert res["within_ci"] is True
    assert res["ci_lower"] <= 500.0 <= res["ci_upper"]


def test_horizon_alignment_outside_ci():
    """T1.1: Khi sandbox_mean nằm ngoài khoảng tin cậy của holdout -> within_ci=False."""
    ev = RealityGapEvaluator()
    holdout = [100.0, 120.0, 90.0, 110.0] * 25  # quanh 105
    sandbox = [-500.0] * 90  # lỗ nặng
    res = ev.check_horizon_alignment(
        model_name="MB_test_cand",
        days=90,
        holdout_daily_pnls=holdout,
        sandbox_daily_pnls=sandbox,
        random_seed=42,
    )
    assert res["within_ci"] is False
    assert res["sandbox_mean"] < res["ci_lower"]


def test_autonomous_stage4_horizon_empty_blocks(tmp_path, monkeypatch):
    """AC-01 autonomous negative test: Stage 4 phải block candidate khi horizon alignment NOT_EVALUABLE."""
    import sys
    from unittest.mock import MagicMock
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    staging_dir = tmp_path / "staging"
    champion_dir = tmp_path / "champion"
    staging_dir.mkdir(parents=True)
    champion_dir.mkdir(parents=True)

    cand_thr = staging_dir / "MB_m1_combo2_win_100_0001_threshold.json"
    import json
    cand_thr.write_text(json.dumps({
        "candidate_id": "MB_m1_combo2_win_100_0001",
        "stream": "combo2",
        "region": "MB",
        "pnl": 100.0,
    }), encoding="utf-8")

    sys.modules["src.scripts.ml_inference_runner"] = MagicMock()
    sys.modules["src.notifications.telegram_notifier"] = MagicMock()

    orchestrator = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir),
    )

    # Mock Stage 1 harvest để không quét các file DB thật
    monkeypatch.setattr(orchestrator.harvester, "harvest_from_all_dbs", lambda **kwargs: [])

    # Mock Stage 3 sandbox để không quét nặng
    monkeypatch.setattr(
        orchestrator.evaluator,
        "evaluate_all_staging_candidates",
        lambda: [{"candidate_id": "MB_m1_combo2_win_100_0001", "status": "PASS"}]
    )

    # Monkeypatch run_pre_promote_audit để trả về audit kết quả với chuỗi holdout rỗng
    monkeypatch.setattr(
        "src.mlops.autonomous_pipeline.run_pre_promote_audit",
        lambda *args, **kwargs: {
            "status": "PASS",
            "production_safe": True,
            "daily_pnls": [], # Rỗng -> horizon phải NOT_EVALUABLE -> block!
            "pnl": 100.0,
            "audit_source": "log_fallback",
        }
    )
    monkeypatch.setattr(
        "src.mlops.autonomous_pipeline.replay_audit_from_db",
        lambda *args, **kwargs: {}
    )

    report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_h_block")
    # File audit được ghi nhận và di chuyển sang champion_dir/quarantine khi bị reject
    audit_file = champion_dir / "quarantine" / "MB_m1_combo2_win_100_0001_audit.json"
    if not audit_file.exists():
        audit_file = staging_dir / "MB_m1_combo2_win_100_0001_audit.json"
    assert audit_file.exists(), f"Audit file must exist in quarantine ({champion_dir}/quarantine) or staging ({staging_dir})"
    audit_data = json.loads(audit_file.read_text(encoding="utf-8"))
    assert audit_data["production_safe"] is False
    assert audit_data["status"] == "FAIL"
    assert "HORIZON_NOT_EVALUABLE" in audit_data.get("bug_patterns", [])

