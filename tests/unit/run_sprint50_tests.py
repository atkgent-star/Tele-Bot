# tests/unit/run_sprint50_tests.py
"""
Sprint 50 Autonomous Test Suite Runner.
Runs unit tests for Swarm Sub-Champion Extractor, M8 Consensus Engineer,
and A_Allocator with Polars Fast Pivot.
"""
import sys
import os
import io
import json
import tempfile
import numpy as np
import pandas as pd
from unittest.mock import patch

# Force UTF-8 stdout
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.strategy.swarm_subchampion_extractor import (
    SwarmSubchampionExtractor,
    euclidean_diversity_filter,
    calculate_normalized_distance_matrix,
    PREDICTIONS_PARQUET_FILENAME,
    REGISTRY_FILENAME
)
from src.strategy.m8_consensus_engineer import (
    get_consensus_agents,
    build_swarm_consensus_features,
    build_consensus_matrix,
)
from src.strategy.trainers.trainer_a_allocator import AllocatorTrainer


def run_test_calculate_normalized_distance_matrix():
    params_list = [
        {"max_depth": 2, "learning_rate": 0.01},
        {"max_depth": 6, "learning_rate": 0.10},
        {"max_depth": 2, "learning_rate": 0.01},
    ]
    dist_matrix = calculate_normalized_distance_matrix(params_list)
    assert dist_matrix.shape == (3, 3), f"Expected shape (3, 3), got {dist_matrix.shape}"
    assert np.isclose(dist_matrix[0, 0], 0.0)
    assert np.isclose(dist_matrix[0, 2], 0.0)
    assert dist_matrix[0, 1] > 0.5


def run_test_euclidean_diversity_filter():
    candidates = [
        {"trial_id": 1, "pnl": 500, "params": {"max_depth": 6, "learning_rate": 0.10}},
        {"trial_id": 2, "pnl": 490, "params": {"max_depth": 6, "learning_rate": 0.099}},
        {"trial_id": 3, "pnl": 350, "params": {"max_depth": 2, "learning_rate": 0.01}},
        {"trial_id": 4, "pnl": 300, "params": {"max_depth": 4, "learning_rate": 0.05}},
    ]
    selected = euclidean_diversity_filter(candidates, top_k=2)
    assert len(selected) == 2, f"Expected 2 selected, got {len(selected)}"
    assert selected[0]["trial_id"] == 1
    assert selected[1]["trial_id"] == 3


def run_test_swarm_extractor_and_parquet_export():
    import sqlite3
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "optuna_wfo_test_match2.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("CREATE TABLE studies (study_id INTEGER PRIMARY KEY, study_name TEXT)")
        cur.execute("CREATE TABLE trials (trial_id INTEGER PRIMARY KEY, study_id INTEGER, number INTEGER, state TEXT)")
        cur.execute("CREATE TABLE trial_values (value_id INTEGER PRIMARY KEY, trial_id INTEGER, value REAL)")
        cur.execute("CREATE TABLE trial_params (param_id INTEGER PRIMARY KEY, trial_id INTEGER, param_name TEXT, param_value REAL, distribution_json TEXT)")
        cur.execute("CREATE TABLE trial_user_attributes (user_attribute_id INTEGER PRIMARY KEY, trial_id INTEGER, key TEXT, value_json TEXT)")

        cur.execute("INSERT INTO studies VALUES (1, 'wfo_fold1')")
        for i in range(1, 6):
            cur.execute(f"INSERT INTO trials VALUES ({i}, 1, {i}, 'COMPLETE')")
            val = float(i * 100)
            cur.execute(f"INSERT INTO trial_values VALUES ({i}, {i}, {val})")
            cur.execute(f"INSERT INTO trial_params VALUES ({i*2-1}, {i}, 'max_depth', {i+1}, '{{}}')")
            cur.execute(f"INSERT INTO trial_params VALUES ({i*2}, {i}, 'learning_rate', {0.01*i}, '{{}}')")
            attrs = json.dumps({"sharpe": 1.5})
            cur.execute(f"INSERT INTO trial_user_attributes VALUES ({i}, {i}, 'metrics', '{attrs}')")
        conn.commit()
        conn.close()

        out_dir = os.path.join(tmpdir, "output")
        extractor = SwarmSubchampionExtractor(models_dir=tmpdir, output_dir=out_dir, top_k_per_fold=3, min_pnl=0.0)
        summary = extractor.extract_and_save()

        reg_file = os.path.join(out_dir, REGISTRY_FILENAME)
        parq_file = os.path.join(out_dir, PREDICTIONS_PARQUET_FILENAME)

        assert os.path.exists(reg_file), "Registry JSON was not created"
        assert os.path.exists(parq_file), "Predictions Parquet was not created (BUG #1 regression)"
        assert summary["total_agents"] == 3


def run_test_m8_swarm_consensus_features():
    n_samples = 50
    probas_dict = {
        "ag_1": np.random.uniform(0.2, 0.8, n_samples),
        "ag_2": np.random.uniform(0.2, 0.8, n_samples),
        "ag_3": np.random.uniform(0.2, 0.8, n_samples),
    }
    weights_dict = {"ag_1": 1.0, "ag_2": 2.0, "ag_3": 4.0}
    stream_map = {"ag_1": "match2", "ag_2": "match2", "ag_3": "top2"}

    df_feats = build_swarm_consensus_features(probas_dict, weights_dict, stream_map, threshold=0.5)
    assert not df_feats.empty
    assert "swarm_mean_proba" in df_feats.columns
    assert "swarm_entropy" in df_feats.columns
    assert "swarm_tiered_vote_count" in df_feats.columns


def run_test_a_allocator_initialization():
    trainer = AllocatorTrainer(stream_name="allocator_unified", module_name="a")
    assert trainer.stream_name == "allocator_unified"
    assert hasattr(trainer, "_get_dataframe")


def run_test_a_allocator_mock_records():
    with tempfile.TemporaryDirectory() as tmpdir:
        audit_file = os.path.join(tmpdir, "win_m1_match2_oos_audit.jsonl")
        with open(audit_file, "w", encoding="utf-8") as f:
            f.write(json.dumps({"_type": "AUDIT_HEADER"}) + "\n")
            for d in range(1, 10):
                record = {
                    "date": f"2026-01-{d:02d}",
                    "number": 42,
                    "proba": 0.65,
                    "hit": True if d % 2 == 0 else False,
                    "pnl": 50 if d % 2 == 0 else -20,
                    "drawdown_pct": 0.05
                }
                f.write(json.dumps(record) + "\n")

        trainer = AllocatorTrainer(stream_name="match2", module_name="a")
        with patch("glob.glob", return_value=[audit_file]):
            df = trainer._get_dataframe()
            assert isinstance(df, pd.DataFrame)
            assert not df.empty
            assert "date" in df.columns
            assert "number" in df.columns


if __name__ == "__main__":
    test_cases = [
        ("test_calculate_normalized_distance_matrix", run_test_calculate_normalized_distance_matrix),
        ("test_euclidean_diversity_filter", run_test_euclidean_diversity_filter),
        ("test_swarm_extractor_and_parquet_export", run_test_swarm_extractor_and_parquet_export),
        ("test_m8_swarm_consensus_features", run_test_m8_swarm_consensus_features),
        ("test_a_allocator_initialization", run_test_a_allocator_initialization),
        ("test_a_allocator_mock_records", run_test_a_allocator_mock_records),
    ]

    print("=" * 60)
    print("🚀 SPRINT 50 AUTOTEST RUNNER: TESTING SWARM ML & POLARS ENGINE")
    print("=" * 60)

    passed = 0
    failed = 0

    for name, fn in test_cases:
        try:
            fn()
            print(f"✅ PASSED: {name}")
            passed += 1
        except Exception as e:
            print(f"❌ FAILED: {name} — {e}")
            failed += 1

    print("=" * 60)
    print(f"🏁 RESULT: {passed}/{len(test_cases)} Passed | {failed} Failed")
    print("=" * 60)

    if failed > 0:
        sys.exit(1)
    else:
        sys.exit(0)
