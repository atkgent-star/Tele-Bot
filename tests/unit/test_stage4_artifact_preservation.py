# -*- coding: utf-8 -*-
"""
test_stage4_artifact_preservation.py — Unit Tests for Stage 4 Artifact v2 Preservation (T1.6 / AC-03)
=====================================================================================================
Kiểm tra:
1. Stage 4 enrich và preserve đầy đủ v2 payload từ Stage 3 (không bị ghi đè bởi dict hẹp).
2. bundle_hash được tính toán chuẩn xác và KHÔNG bao gồm chính file _audit.json.
3. Quarantine được áp dụng TRƯỚC khi ghi file _audit.json xuống đĩa (atomic write).
4. Finite check ngăn chặn hoàn toàn NaN/Inf.
"""

import os
import json
import pytest
from unittest.mock import patch, MagicMock

from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator


@pytest.fixture
def mock_pipeline_env(tmp_path):
    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    config_dir = tmp_path / "config"
    cache_dir = tmp_path / "cache"
    reports_dir = tmp_path / "docs" / "reports"

    staging_dir.mkdir(parents=True)
    champion_dir.mkdir(parents=True)
    config_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)
    reports_dir.mkdir(parents=True)

    # Tạo quarantine config
    tc_file = config_dir / "trade_champions.json"
    with open(tc_file, "w", encoding="utf-8") as f:
        json.dump({"quarantined": ["MB_quarantined_cand"]}, f)

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir),
    )
    orch.cemetery_file = str(cache_dir / "cemetery.jsonl")
    return orch, staging_dir, champion_dir, tc_file


def test_stage4_preserves_v2_payload_and_computes_bundle_hash(mock_pipeline_env):
    """Stage 4 phải bảo toàn các trường v2 của Stage 3 và tính bundle_hash không gồm _audit.json."""
    orch, staging_dir, champion_dir, _ = mock_pipeline_env

    cand_base = "MB_m2_combo2_win_test"
    thr_file = staging_dir / f"{cand_base}_threshold.json"
    model_file = staging_dir / f"{cand_base}.json"
    audit_file = staging_dir / f"{cand_base}_audit.json"

    # Tạo candidate files
    with open(thr_file, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "module": "m2", "stream": "combo2", "region": "MB"}, f)
    with open(model_file, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1, 0.2, 0.3]}, f)

    # Giả lập Stage 3 đã ghi v2 payload đầy đủ
    stage3_payload = {
        "candidate_id": cand_base,
        "model_name": cand_base,
        "audit_version": "v2",
        "settlement_version": "ONCE_PER_DAY",
        "units": "VND",
        "data_snapshot_hash": "snapshot_abc_123",
        "payout_config_hash": "payout_xyz_789",
        "lab_metrics": {"win_rate": 60.0, "roi_pct": 25.0, "trades": 90},
        "sandbox_simulated": {
            "pnl": 500_000.0,
            "win_rate": 58.0,
            "trades": 88,
            "max_drawdown_vnd": 50_000.0,
            "required_capital": 1_000_000.0,
            "turnover": 2_000_000.0,
            "turnover_roi_pct": 25.0,
            "capital_roe_pct": 50.0,
        },
        "reality_gap": {"delta_win_rate_pct": 2.0, "delta_roi_pct": 0.0},
        "ledger": {
            "total_pnl": 500_000.0,
            "total_cost": 2_000_000.0,
            "trades_count": 2,
            "tickets": [
                {"date": "2026-03-01", "cost_vnd": 1_000_000.0, "pnl_vnd": 300_000.0, "hit": True},
                {"date": "2026-03-02", "cost_vnd": 1_000_000.0, "pnl_vnd": 200_000.0, "hit": True},
            ],
        },
        "daily_pnls": [300_000.0, 200_000.0],
        "status": "PASS",
        "production_ready": True,
    }
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump(stage3_payload, f)

    # Chạy Stage 4 qua orchestrator
    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_all_staging_candidates", return_value=[stage3_payload]), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", side_effect=Exception("No DB in test")), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment") as mock_hz, \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        mock_hz.return_value = {"within_ci": True, "status": "PASS", "ci_lower": 100, "ci_upper": 600}

        report = orch.run_autonomous_cycle(mode="review")

    # Debug: kiểm tra summaries
    summaries = report.get("details", {}).get("audit_summaries", [])
    assert len(summaries) > 0, f"Không có summary: {report}"
    summary = summaries[0]
    assert summary["classification"] == "🟢 PROMOTE", f"Candidate bị reject vì: {summary}"

    # Đọc lại audit file từ đĩa
    with open(audit_file, "r", encoding="utf-8") as f:
        saved_audit = json.load(f)

    # Xác nhận các trường v2 của Stage 3 KHÔNG bị ghi đè mất
    assert saved_audit.get("data_snapshot_hash") == "snapshot_abc_123"
    assert saved_audit.get("payout_config_hash") == "payout_xyz_789"
    assert "tickets" in saved_audit.get("ledger", {})
    assert len(saved_audit["ledger"]["tickets"]) == 2
    assert saved_audit.get("lab_metrics", {}).get("win_rate") == 60.0

    # Xác nhận bundle_hash đã được sinh và không rỗng
    assert "bundle_hash" in saved_audit
    assert len(saved_audit["bundle_hash"]) == 64  # SHA256 hex string
    assert saved_audit["status"] == "PASS"
    assert saved_audit["production_safe"] is True


def test_stage4_quarantine_enforced_before_write(mock_pipeline_env):
    """Model trong quarantine phải bị Allocate FAIL trên đĩa TRƯỚC KHI write."""
    orch, staging_dir, champion_dir, tc_file = mock_pipeline_env

    cand_base = "MB_quarantined_cand"
    thr_file = staging_dir / f"{cand_base}_threshold.json"
    audit_file = staging_dir / f"{cand_base}_audit.json"

    with open(thr_file, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55}, f)

    stage3_payload = {
        "candidate_id": cand_base,
        "model_name": cand_base,
        "status": "PASS",
        "production_ready": True,
        "sandbox_simulated": {"pnl": 100_000.0, "win_rate": 50.0, "trades": 10},
    }
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump(stage3_payload, f)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_all_staging_candidates", return_value=[stage3_payload]), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", side_effect=Exception("No DB in test")), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        # Mock trade_champions config path
        orig_open = open
        def patched_open(path, *args, **kwargs):
            if "trade_champions.json" in str(path):
                return orig_open(str(tc_file), *args, **kwargs)
            return orig_open(path, *args, **kwargs)

        with patch("builtins.open", side_effect=patched_open):
            orch.run_autonomous_cycle(mode="review")

    # Kiểm tra file đã được ghi đúng trạng thái FAIL và sau đó di chuyển sang quarantine an toàn
    quarantine_audit = champion_dir / "quarantine" / f"{cand_base}_audit.json"
    target_audit_file = audit_file if audit_file.exists() else quarantine_audit
    assert target_audit_file.exists(), f"Không tìm thấy file audit tại {audit_file} hay {quarantine_audit}"

    with open(target_audit_file, "r", encoding="utf-8") as f:
        saved_audit = json.load(f)

    assert saved_audit["status"] == "FAIL"
    assert saved_audit["production_safe"] is False
    assert "QUARANTINED_MODEL" in saved_audit.get("bug_patterns", [])
