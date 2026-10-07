# -*- coding: utf-8 -*-
"""
test_autotrain_audit_hardening.py — Regression & Hardening tests for ML Audit Hub
=================================================================================
Covering:
- Concurrency & Run-ID verification in run_candidate_audit_locked (AC-10 / T4.1, T4.3)
- Stale artifact rejection on exit code 0 (AC-10 / T4.3)
- Subprocess failure handling (AC-10)
- Shared normalizer: Freshness > 60d -> STALE (AC-11 / T4.4)
- Shared normalizer: NaN/Inf metrics -> NOT_EVALUABLE (AC-11 / T4.4)
- Shared normalizer: PnL <= 0 -> FAIL (AC-11 / T4.4)
- Daily auditor keeps failed models retryable
"""

import os
import json
import math
import subprocess
import sys
from datetime import datetime, timedelta
import pytest
from unittest.mock import patch, MagicMock

from src.mlops.pipeline_contracts import AuditRunStatus
from src.mlops import audit_hub_service


@pytest.mark.parametrize("outcome", ["ERROR", "UNKNOWN"])
def test_daily_auditor_keeps_failed_model_retryable(tmp_path, monkeypatch, outcome):
    from src.pipeline import daily_champion_auditor as auditor
    champions = tmp_path / "models_champion"
    champions.mkdir()
    (champions / "MB_m1_combo2_win_1_threshold.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(auditor, "CHAMPION_DIR", champions)
    monkeypatch.setattr(auditor, "AUDIT_STATE", tmp_path / "auditor_state.json")
    monkeypatch.setattr(auditor, "AUDIT_LOG", tmp_path / "auto_audit.log")
    monkeypatch.setattr(auditor, "process_champion", lambda _model: outcome)
    auditor.run_daily_mode()
    state = json.loads((tmp_path / "auditor_state.json").read_text(encoding="utf-8"))
    assert "MB_m1_combo2_win_1" not in state["audited_files"]


def test_daily_auditor_exits_nonzero_for_failed_batch(monkeypatch):
    from src.pipeline import daily_champion_auditor as auditor
    monkeypatch.setattr(auditor, "run_daily_mode", lambda **_kwargs: {"ERROR": 1})
    monkeypatch.setattr(sys, "argv", ["daily_champion_auditor", "--daily"])
    assert auditor.main() == 1


def test_manual_audit_reports_nonzero_exit(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs:
                        subprocess.CompletedProcess(["auditor"], 3, "", "audit failed"))
    result = audit_hub_service.run_daily_champion_audit()
    assert result["success"] is False
    assert "audit failed" in result["error"]


def test_hub_legacy_audit_is_not_pass():
    report = audit_hub_service.normalize_audit_report(
        {"status": "PASS", "production_safe": True, "audit_version": "v1",
         "settlement_version": "LEGACY_MIN", "audited": {"pnl": 1000}},
        model_name="MB_m1_combo2_win_1",
    )
    assert report["status"] == report["verdict"] == "STALE"
    assert report["production_safe"] is False
    assert report["can_promote"] is False


def test_hub_holdout_without_audit_is_unchecked():
    report = audit_hub_service.holdout_audit_placeholder(
        {"name": "MB_m1_combo2_win_1", "wfo_certified": True,
         "net_pnl": 1000, "actual_capital_required": 2000},
        audit_date="2026-09-29",
    )
    assert report["status"] == report["verdict"] == "UNCHECKED"
    assert report["production_safe"] is False
    assert report["can_promote"] is False


def test_run_candidate_audit_locked_success_with_matching_run_id(tmp_path):
    """T4.1, T4.3 / AC-10: Audit thành công khi subprocess exit 0 và artifact khớp run_id."""
    champions_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"
    champions_dir.mkdir()
    cache_dir.mkdir()

    cand_id = "MB_m2_match2_cand1"

    # Giả lập subprocess ghi artifact có run_id được truyền
    def fake_subprocess_run(cmd, **kwargs):
        # Lấy run_id từ cmd
        run_id_idx = cmd.index("--run-id") + 1
        given_run_id = cmd[run_id_idx]
        art_path = champions_dir / f"{cand_id}_audit.json"
        art_path.write_text(json.dumps({
            "model": cand_id,
            "run_id": given_run_id,
            "status": "PASS",
            "production_safe": True,
            "audit_version": "v2.0",
        }), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="Audit OK", stderr="")

    with patch("subprocess.run", side_effect=fake_subprocess_run):
        run = audit_hub_service.run_candidate_audit_locked(
            candidate_id=cand_id,
            bundle_dir=str(champions_dir),
            lock_dir=str(cache_dir),
        )
        assert run.status == AuditRunStatus.SUCCESS
        assert run.exit_code == 0
        assert run.output_artifact_path is not None


def test_exit_zero_with_stale_artifact_is_failed(tmp_path):
    """T4.3 / AC-10: Subprocess exit 0 nhưng file artifact chứa run_id cũ -> FAILED!"""
    champions_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"
    champions_dir.mkdir()
    cache_dir.mkdir()

    cand_id = "MB_m2_match2_stale"
    art_path = champions_dir / f"{cand_id}_audit.json"
    # Giả lập artifact cũ từ trước
    art_path.write_text(json.dumps({
        "model": cand_id,
        "run_id": "old_run_12345",
        "status": "PASS",
    }), encoding="utf-8")

    # Subprocess exit 0 nhưng KHÔNG cập nhật artifact mới
    with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "OK", "")):
        run = audit_hub_service.run_candidate_audit_locked(
            candidate_id=cand_id,
            bundle_dir=str(champions_dir),
            lock_dir=str(cache_dir),
        )
        assert run.status == AuditRunStatus.FAILED
        assert "Stale artifact detected" in run.error


def test_normalize_audit_report_stale_over_60_days():
    """T4.4 / AC-11: Audit quá hạn > 60 ngày -> STALE và production_safe=False."""
    old_date = (datetime.now() - timedelta(days=65)).strftime("%Y-%m-%d")
    report = audit_hub_service.normalize_audit_report(
        {
            "status": "PASS",
            "production_safe": True,
            "audit_version": "v2",
            "evaluated_at": old_date,
            "audited": {"pnl": 500000},
        },
        model_name="MB_m2_match2_old",
    )
    assert report["display_status"] == "STALE"
    assert report["production_safe"] is False
    assert report["can_promote"] is False


def test_normalize_audit_report_non_finite_metrics():
    """T4.4 / AC-11: Chỉ số NaN hoặc Inf trong financial metrics -> NOT_EVALUABLE."""
    report = audit_hub_service.normalize_audit_report(
        {
            "status": "PASS",
            "production_safe": True,
            "audit_version": "v2",
            "evaluated_at": datetime.now().strftime("%Y-%m-%d"),
            "financial_metrics": {"net_pnl_vnd": float("nan"), "roi_pct": 10.0},
        },
        model_name="MB_m2_match2_nan",
    )
    assert report["display_status"] == "NOT_EVALUABLE"
    assert report["production_safe"] is False
    assert report["can_promote"] is False


def test_normalize_audit_report_negative_pnl():
    """T4.4 / AC-11: Net PnL <= 0 thì không bao giờ được PASS."""
    report = audit_hub_service.normalize_audit_report(
        {
            "status": "PASS",
            "production_safe": True,
            "audit_version": "v2",
            "evaluated_at": datetime.now().strftime("%Y-%m-%d"),
            "audited": {"pnl": -50000},
        },
        model_name="MB_m2_match2_loss",
    )
    assert report["display_status"] == "FAIL"
    assert report["production_safe"] is False
    assert report["can_promote"] is False
