# -*- coding: utf-8 -*-
"""
test_stage7_promotion_hardening.py — Tests for AC-14 (F14 No-Synthesize Bypass) & AC-15 (F15 Immutable Staging)
=================================================================================================================
1. AC-14: Stage 7 tuyệt đối không gọi synthesize_booster_weights để thăng hạng model thiếu weights.
2. AC-15: Stage 7 sau khi promote giữ nguyên 100% file trong models_staging/ (không gọi os.remove).
"""

import os
import json
from datetime import datetime
import pytest
from unittest.mock import patch, MagicMock

from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator


@pytest.fixture
def stage7_env(tmp_path):
    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"
    reports_dir = tmp_path / "docs" / "reports"

    staging_dir.mkdir(parents=True)
    champion_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)
    reports_dir.mkdir(parents=True)

    orch = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir),
    )
    orch.cemetery_file = str(cache_dir / "cemetery.jsonl")
    return orch, staging_dir, champion_dir


def test_stage7_immutable_staging_pool(stage7_env):
    """AC-15: Sau khi promote, tất cả staging files vẫn còn nguyên vẹn 100%."""
    orch, staging_dir, champion_dir = stage7_env

    cand_base = "MB_m2_match2_ac15"
    thr_file = staging_dir / f"{cand_base}_threshold.json"
    weights_file = staging_dir / f"{cand_base}.json"
    audit_file = staging_dir / f"{cand_base}_audit.json"

    with open(thr_file, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "stream": "match2", "region": "MB"}, f)
    with open(weights_file, "w", encoding="utf-8") as f:
        json.dump({"weights": [0.1, 0.2]}, f)

    stage3_payload = {
        "candidate_id": cand_base,
        "model_name": cand_base,
        "audit_version": "v2",
        "settlement_version": "ONCE_PER_DAY",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "units": "VND",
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
        "daily_pnls": [300_000.0, 200_000.0],
        "status": "PASS",
        "production_ready": True,
    }
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump(stage3_payload, f)

    from unittest.mock import MagicMock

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
                "candidate_id": cand_base,
                "bundle_hash": kwargs.get("env", {}).get("INFERENCE_TARGET_HASH", ""),
                "committed_models": ["m2_match2"]
            }, rf)
        return MagicMock(returncode=0)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_all_staging_candidates", return_value=[stage3_payload]), \
         patch.object(orch.evaluator, "evaluate_candidate", return_value=stage3_payload), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", side_effect=Exception("No DB in test")), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("subprocess.run", side_effect=mock_subprocess_success), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):

        report = orch.run_autonomous_cycle(mode="auto")

    # Xác nhận đã promote vào champion
    assert (champion_dir / f"{cand_base}_threshold.json").exists()
    assert (champion_dir / f"{cand_base}.json").exists()

    # AC-15: Toàn bộ file trong staging vẫn còn nguyên vẹn, không bị xóa
    assert (staging_dir / f"{cand_base}_threshold.json").exists()
    assert (staging_dir / f"{cand_base}.json").exists()
    assert (staging_dir / f"{cand_base}_audit.json").exists()


def test_stage7_no_synthesize_bypass_when_missing_weights(stage7_env):
    """AC-14: Stage 7 tuyệt đối không gọi synthesize_booster_weights và thăng hạng model thiếu weights."""
    orch, staging_dir, champion_dir = stage7_env

    cand_base = "MB_m2_match2_ac14_noweights"
    thr_file = staging_dir / f"{cand_base}_threshold.json"
    audit_file = staging_dir / f"{cand_base}_audit.json"

    # Chỉ có file threshold, KHÔNG CÓ file weights (.json/.joblib/.pkl)
    with open(thr_file, "w", encoding="utf-8") as f:
        json.dump({"primary_threshold": 0.55, "stream": "match2", "region": "MB"}, f)

    stage3_payload = {
        "candidate_id": cand_base,
        "model_name": cand_base,
        "audit_version": "v2",
        "settlement_version": "ONCE_PER_DAY",
        "units": "VND",
        "lab_metrics": {"win_rate": 60.0, "roi_pct": 25.0, "trades": 90},
        "sandbox_simulated": {"pnl": 500_000.0, "win_rate": 58.0, "trades": 88},
        "daily_pnls": [300_000.0, 200_000.0],
        "status": "PASS",
        "production_ready": True,
    }
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump(stage3_payload, f)

    with patch.object(orch.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orch.evaluator, "evaluate_all_staging_candidates", return_value=[stage3_payload]), \
         patch("src.mlops.autonomous_pipeline.replay_audit_from_db", side_effect=Exception("No DB in test")), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", return_value={"within_ci": True, "status": "PASS"}), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"), \
         patch("src.mlops.model_synthesizer.synthesize_booster_weights") as mock_synth:

        report = orch.run_autonomous_cycle(mode="auto")

        # AC-14: synthesize_booster_weights KHÔNG bao giờ được gọi trong promote flow
        mock_synth.assert_not_called()

    # Model không được promote vào champion
    assert not (champion_dir / f"{cand_base}_threshold.json").exists()
    assert not (champion_dir / f"{cand_base}.json").exists()
