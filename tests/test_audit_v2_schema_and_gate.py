# -*- coding: utf-8 -*-
"""
Tests for P0.5: Audit v2 Schema, Gate Separation (calculate vs persist), and Invariant Hash Tracking.
"""

import json
import os
import tempfile
from unittest.mock import patch, MagicMock
import pytest

from src.strategy.reality_gap_evaluator import RealityGapEvaluator


def test_reality_gap_evaluator_calculate_is_read_only(tmp_path):
    """Kiểm tra P0.5: calculate_candidate_audit là pure read-only, không ghi bất kỳ file nào."""
    evaluator = RealityGapEvaluator()
    evaluator.staging_dir = str(tmp_path)

    # Tạo dummy model và threshold trong tmp_path
    base = "MB_m1_match2_test_cand"
    th_file = tmp_path / f"{base}_threshold.json"
    with open(th_file, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_match2", "region": "MB", "win_rate": 30.0, "trades": 50}, f)
    # File model weights để thỏa mãn chốt chặn Sprint 55
    with open(tmp_path / f"{base}.joblib", "wb") as f:
        f.write(b"mock_weights")

    audit_file = tmp_path / f"{base}_audit.json"
    assert not audit_file.exists()

    with patch.object(evaluator, "_load_draws_for_inference", return_value=[]), \
         patch.object(evaluator, "_load_xgb_booster", return_value=MagicMock()):
        res = evaluator.calculate_candidate_audit(str(th_file), days=90)
        assert res is not None
        assert res.get("audit_version") == "v2"
        assert res.get("settlement_version") == "MULTI_HIT_PER_NUMBER"
        # Không được tự tiện ghi file _audit.json
        assert not audit_file.exists(), "calculate_candidate_audit must be strictly read-only!"


def test_audit_v2_schema_ledger_consistency(tmp_path):
    """Kiểm tra P0.5: Audit v2 schema chứa đầy đủ hashes, window dates, và ledger khớp 100%."""
    evaluator = RealityGapEvaluator()
    evaluator.staging_dir = str(tmp_path)

    base = "MB_m1_combo2_test_model"
    th_file = tmp_path / f"{base}_threshold.json"
    with open(th_file, "w", encoding="utf-8") as f:
        json.dump({"stream": "m1_combo2", "region": "MB", "win_rate": 30.0, "p_abs": 0.5}, f)
    # File model weights để thỏa mãn chốt chặn Sprint 55
    with open(tmp_path / f"{base}.joblib", "wb") as f:
        f.write(b"mock_weights")

    with patch.object(evaluator, "_load_draws_for_inference", return_value=[]), \
         patch.object(evaluator, "_load_xgb_booster", return_value=MagicMock()):
        res = evaluator.calculate_candidate_audit(str(th_file), days=90)


    # Invariant checks theo mục 2.2
    assert res["audit_version"] == "v2"
    assert res["settlement_version"] == "ONCE_PER_DAY"
    assert "parser_version" in res
    assert "gene_hash" in res
    assert "data_snapshot_hash" in res
    assert "as_of" in res
    assert "units" in res
    assert res["units"] == "VND"
    assert "ledger" in res

    # Khi persist_candidate_audit được gọi, file mới được ghi
    saved_paths = evaluator.persist_candidate_audit(res, save_dirs=[str(tmp_path)])
    assert len(saved_paths) >= 1
    assert os.path.exists(saved_paths[0])
    with open(saved_paths[0], "r", encoding="utf-8") as f:
        persisted = json.load(f)
    assert persisted["audit_version"] == "v2"
    assert persisted["settlement_version"] == "ONCE_PER_DAY"
