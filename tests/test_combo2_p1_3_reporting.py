# -*- coding: utf-8 -*-
"""
Tests for P1.3: Báo cáo & Shadow Rollout Governance
- Test audit STALE không mang PASS trong report_ml_analyze
- Test audit STALE không mang PASS trong report_mlops_v2_top10
- Test trả về các trường period, source, unit, settlement_version, audit_state
"""

import os
import json
import pytest
import tempfile
from pathlib import Path

from src.scripts.report_ml_analyze import read_audit_check as read_audit_ml_analyze
from src.scripts.report_mlops_v2_top10 import read_audit_check as read_audit_top10


def test_legacy_audit_marked_as_stale_in_ml_analyze(tmp_path):
    """Kiểm tra audit cũ không có audit_version='v2' sẽ bị hạ xuống STALE và production_safe=False."""
    # Tạo mock threshold và audit legacy (v1, settlement cũ)
    th_file = tmp_path / "MB_test_model_threshold.json"
    audit_file = tmp_path / "MB_test_model_audit.json"
    
    th_file.write_text(json.dumps({"pnl": 1000}), encoding="utf-8")
    audit_file.write_text(json.dumps({
        "status": "PASS",
        "production_safe": True,
        "audit_version": "v1",  # legacy
        "settlement_version": "MULTIPLE_HITS"
    }), encoding="utf-8")
    
    res = read_audit_ml_analyze(str(th_file))
    assert res["status"] == "STALE", f"Kỳ vọng status là STALE nhưng nhận {res['status']}"
    assert res["production_safe"] is False
    assert res["settlement_version"] == "MULTIPLE_HITS"


def test_v2_audit_passes_in_ml_analyze(tmp_path):
    """Kiểm tra audit v2 ONCE_PER_DAY được giữ nguyên PASS và production_safe=True."""
    th_file = tmp_path / "MB_test_v2_threshold.json"
    audit_file = tmp_path / "MB_test_v2_audit.json"
    
    th_file.write_text(json.dumps({"pnl": 1000}), encoding="utf-8")
    audit_file.write_text(json.dumps({
        "status": "PASS",
        "production_safe": True,
        "audit_version": "v2",
        "settlement_version": "ONCE_PER_DAY",
        "units": "VND"
    }), encoding="utf-8")
    
    res = read_audit_ml_analyze(str(th_file))
    assert res["status"] == "PASS"
    assert res["production_safe"] is True
    assert res["settlement_version"] == "ONCE_PER_DAY"
    assert res["unit"] == "VND"


def test_legacy_audit_marked_as_stale_in_top10(tmp_path):
    """Kiểm tra logic STALE tương tự trong report_mlops_v2_top10."""
    th_file = tmp_path / "MB_test_top10_threshold.json"
    audit_file = tmp_path / "MB_test_top10_audit.json"
    
    th_file.write_text(json.dumps({"pnl": 1000}), encoding="utf-8")
    audit_file.write_text(json.dumps({
        "status": "PASS",
        "production_safe": True,
        # Không có audit_version -> legacy
    }), encoding="utf-8")
    
    res = read_audit_top10(str(th_file))
    assert res["status"] == "STALE"
    assert res["production_safe"] is False
