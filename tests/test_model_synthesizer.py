"""
tests/test_model_synthesizer.py
TDD Tests for Model Synthesizer & Auto-Fit of Candidate Weights
"""

import os
import json
import shutil
import pytest
import xgboost as xgb
from pathlib import Path

from src.mlops.model_synthesizer import (
    synthesize_booster_weights,
    is_policy_gene_candidate,
    parse_candidate_stream_info,
)


def test_is_policy_gene_candidate():
    """Verify that a_allocator variants are identified as PolicyGene (no Booster required)."""
    assert is_policy_gene_candidate("MB_a_allocator_v2_win_0_0001_a_allocator_v2") is True
    assert is_policy_gene_candidate("MB_a_allocator_v2_threshold") is True
    assert is_policy_gene_candidate("MB_m1_match2_win_146_0225") is False
    assert is_policy_gene_candidate("MB_m3_combo2_win_99_0686") is False


def test_parse_candidate_stream_info():
    """Verify correct parsing of module, stream, and region from candidate base name."""
    info = parse_candidate_stream_info("MB_m1_match2_win_146_0225_m1_match2")
    assert info["region"] == "MB"
    assert info["module"] == "m1"
    assert info["stream"] == "match2"

    info2 = parse_candidate_stream_info("MB_m3_combo2_win_99_0686")
    assert info2["region"] == "MB"
    assert info2["module"] == "m3"
    assert info2["stream"] == "combo2"


def test_synthesize_booster_weights_produces_valid_booster():
    """Verify that synthesizing a candidate threshold creates a loadable XGBoost Booster."""
    test_dir = "cache/test_synth"
    os.makedirs(test_dir, exist_ok=True)

    cand_base = "MB_m1_match2_test_synth_001"
    threshold_path = os.path.join(test_dir, f"{cand_base}_threshold.json")

    mock_threshold = {
        "candidate_id": cand_base,
        "region": "MB",
        "module": "m1",
        "stream": "match2",
        "best_gene": {
            "max_depth": 2,
            "learning_rate": 0.1,
            "col": 0.7,
            "sub": 0.8,
            "lambda": 2.0,
            "n_estimators": 10,
        },
    }
    with open(threshold_path, "w", encoding="utf-8") as f:
        json.dump(mock_threshold, f)

    try:
        booster_path = synthesize_booster_weights(
            cand_base=cand_base,
            staging_dir=test_dir,
            output_dir=test_dir,
            fast_mode=True,
        )

        assert booster_path is not None
        assert os.path.exists(booster_path)
        assert booster_path.endswith(".json")

        # Verify loadable by XGBoost
        booster = xgb.Booster()
        booster.load_model(booster_path)
        assert booster.num_boosted_rounds() > 0

        # Verify encode maps generated
        maps_path = os.path.join(test_dir, f"{cand_base}_encode_maps.json")
        assert os.path.exists(maps_path)

    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
