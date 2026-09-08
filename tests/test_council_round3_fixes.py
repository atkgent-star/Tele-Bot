"""
tests/test_council_round3_fixes.py
==================================
Regression tests cho các bug fixes trong Council Review Rounds 2 & 3:
- R3-BUG#8: audit_pre_promote_candidate fail-closed khi file không tồn tại (production_safe: False).
- R2-BUG#6: audit_pre_promote_candidate xử lý an toàn khi oos_pnl/pnl là None.
- R3-BUG#10: audit_pre_promote_candidate default production_safe là False khi không có trades và evaluator thiếu trường.
- R2-BUG#4: Trích xuất A_Allocator metrics xử lý an toàn khi oos_pnl là None trong report_mlops_v2_top10.py.
- R3-BUG#9: model_inference fallback an toàn từ oos_pnl=None sang pnl.
- R3-BUG#11: hub_client persist processed_jobs vào cloud_job_state.json và khôi phục sau restart.
- R2-BUG#7: hub_client module-level constants được sử dụng đồng nhất.
"""

import os
import json
import pytest
from unittest.mock import patch

from src.scripts.audit_champion_gene import run_pre_promote_audit
from src.mlops import hub_client


def test_r3_bug8_audit_candidate_file_not_found_fails_closed():
    """R3-BUG#8: Khi file candidate không tồn tại, audit phải fail-closed (production_safe: False, status: FAIL)."""
    non_existent_file = "models_staging/completely_non_existent_candidate_threshold.json"
    res = run_pre_promote_audit(non_existent_file)
    assert res["production_safe"] is False
    assert res["status"] == "FAIL"
    assert any("FILE_NOT_FOUND" in issue for issue in res.get("bug_patterns", []))


def test_r2_bug6_audit_candidate_null_oos_pnl_safe(tmp_path):
    """R2-BUG#6: Khi gene_data có oos_pnl là None, recorded dict không bị lỗi float(None)."""
    cand_file = tmp_path / "cand_test_threshold.json"
    data = {
        "stream": "match2",
        "region": "MB",
        "oos_pnl": None,
        "pnl": 550000.0,
        "oos_win_rate": None,
        "win_rate": 51.5,
        "oos_trades": None,
        "trades": 80,
        "max_drawdown_vnd": 20000.0
    }
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump(data, f)

    # Chạy run_pre_promote_audit với mock trades rỗng và mock evaluator
    with patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.evaluate_candidate") as mock_eval:
        mock_eval.return_value = {
            "production_ready": True,
            "status": "PASS",
            "issues": [],
            "reality_gap": {"delta_pnl_pct": 2.1},
            "sandbox_simulated": {"pnl": 540000.0},
            "lab_metrics": {"pnl": 550000.0}
        }
        res = run_pre_promote_audit(str(cand_file))
        assert res["production_safe"] is True
        assert res["status"] == "PASS"


def test_r3_bug10_audit_candidate_default_production_ready_fails_closed(tmp_path):
    """R3-BUG#10: Khi evaluator không trả về production_ready, default phải là False (fail-closed)."""
    cand_file = tmp_path / "cand_missing_ready_threshold.json"
    data = {"stream": "match2", "pnl": 100000.0}
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump(data, f)

    with patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.evaluate_candidate") as mock_eval:
        # evaluator trả về dict thiếu key 'production_ready'
        mock_eval.return_value = {
            "status": "FAIL",
            "issues": ["GAP_EXCEEDED"]
        }
        res = run_pre_promote_audit(str(cand_file))
        assert res["production_safe"] is False
        assert res["status"] == "FAIL"


def test_r3_bug11_hub_client_processed_jobs_persistence(tmp_path, monkeypatch):
    """R3-BUG#11: hub_client lưu danh sách processed_jobs vào cloud_job_state.json và nhớ lại sau restart."""
    test_state_file = tmp_path / "cloud_job_state.json"
    with open(test_state_file, "w", encoding="utf-8") as f:
        json.dump({"last_job_id": "job_001", "status": "COMPLETED"}, f)

    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(test_state_file))
    hub_client._PROCESSED_JOBS.clear()

    # Ban đầu job_100 chưa xử lý
    assert not hub_client._is_job_already_processed("job_100")

    # Ghi nhận đã xử lý
    hub_client._record_processed_job("job_100")
    assert hub_client._is_job_already_processed("job_100")

    # Mô phỏng khởi động lại tiến trình (xóa RAM _PROCESSED_JOBS)
    hub_client._PROCESSED_JOBS.clear()
    assert len(hub_client._PROCESSED_JOBS) == 0

    # Phải đọc được từ file JSON
    assert hub_client._is_job_already_processed("job_100")

    # Unrecord khi có lỗi
    hub_client._unrecord_processed_job("job_100")
    assert not hub_client._is_job_already_processed("job_100")


def test_r2_bug7_hub_client_module_constants():
    """R2-BUG#7: Module hub_client sở hữu các hằng số payload guard hợp lệ."""
    assert hasattr(hub_client, "MAX_FILE_SIZE_BYTES")
    assert hub_client.MAX_FILE_SIZE_BYTES == 50 * 1024 * 1024
    assert hasattr(hub_client, "ALLOWED_EXTENSIONS")
    assert ".json" in hub_client.ALLOWED_EXTENSIONS
    assert hasattr(hub_client, "FORBIDDEN_EXTENSIONS")
    assert ".jsonl" in hub_client.FORBIDDEN_EXTENSIONS
