# tests/unit/test_swarm_subchampion_extractor.py
"""
Unit tests for Swarm Sub-Champion Extractor (Sprint 50).
Testing Polars-accelerated SQLite DB scanning, Euclidean Diversity Clustering,
and Registry / Prediction Matrix packaging.
"""
import pytest
import sqlite3
import tempfile
import os
import json
from pathlib import Path
import polars as pl
import numpy as np

from src.strategy.swarm_subchampion_extractor import (
    SwarmSubchampionExtractor,
    euclidean_diversity_filter,
    calculate_normalized_distance_matrix
)


@pytest.fixture
def temp_optuna_db():
    """Tạo một database SQLite Optuna giả lập để test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "optuna_wfo_test_match2.db")
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Tạo bảng studies
        cursor.execute("""
            CREATE TABLE studies (
                study_id INTEGER PRIMARY KEY,
                study_name TEXT
            )
        """)
        # Tạo bảng trials
        cursor.execute("""
            CREATE TABLE trials (
                trial_id INTEGER PRIMARY KEY,
                study_id INTEGER,
                number INTEGER,
                state TEXT
            )
        """)
        # Tạo bảng trial_values
        cursor.execute("""
            CREATE TABLE trial_values (
                value_id INTEGER PRIMARY KEY,
                trial_id INTEGER,
                value REAL
            )
        """)
        # Tạo bảng trial_params
        cursor.execute("""
            CREATE TABLE trial_params (
                param_id INTEGER PRIMARY KEY,
                trial_id INTEGER,
                param_name TEXT,
                param_value REAL,
                distribution_json TEXT
            )
        """)
        # Tạo bảng trial_user_attributes
        cursor.execute("""
            CREATE TABLE trial_user_attributes (
                user_attribute_id INTEGER PRIMARY KEY,
                trial_id INTEGER,
                key TEXT,
                value_json TEXT
            )
        """)

        # Insert study cho 2 folds
        cursor.execute("INSERT INTO studies VALUES (1, 'wfo_fold1')")
        cursor.execute("INSERT INTO studies VALUES (2, 'wfo_fold2')")

        # Insert 10 trials cho study 1 (fold 1)
        for i in range(1, 11):
            cursor.execute(f"INSERT INTO trials VALUES ({i}, 1, {i}, 'COMPLETE')")
            # Value là PnL (từ -100 đến +500)
            val = float((i - 3) * 50)  # i=1,2 âm, i=3..10 dương
            cursor.execute(f"INSERT INTO trial_values VALUES ({i}, {i}, {val})")

            # Params
            p1 = 2 + (i % 5)
            p2 = 0.01 * i
            cursor.execute(f"INSERT INTO trial_params VALUES ({i*2-1}, {i}, 'max_depth', {p1}, '{{}}')")
            cursor.execute(f"INSERT INTO trial_params VALUES ({i*2}, {i}, 'learning_rate', {p2}, '{{}}')")

            # User attr
            attrs = json.dumps({"sharpe": 1.2 + i * 0.1, "win_rate": 0.55 + i * 0.01})
            cursor.execute(f"INSERT INTO trial_user_attributes VALUES ({i}, {i}, 'metrics', '{attrs}')")

        conn.commit()
        conn.close()

        yield tmpdir


def test_calculate_normalized_distance_matrix():
    """Kiểm tra tính ma trận khoảng cách chuẩn hóa."""
    params_list = [
        {"max_depth": 2, "learning_rate": 0.01},
        {"max_depth": 6, "learning_rate": 0.10},
        {"max_depth": 2, "learning_rate": 0.01},  # Trùng cái 1
    ]
    dist_matrix = calculate_normalized_distance_matrix(params_list)
    assert dist_matrix.shape == (3, 3)
    assert np.isclose(dist_matrix[0, 0], 0.0)
    assert np.isclose(dist_matrix[0, 2], 0.0)  # Khoảng cách giữa 2 gene giống hệt = 0
    assert dist_matrix[0, 1] > 0.5  # Khoảng cách giữa 2 gene xa nhau lớn


def test_euclidean_diversity_filter():
    """Kiểm tra thuật toán lọc đa dạng Max-Min."""
    candidates = [
        {"trial_id": 1, "pnl": 500, "params": {"max_depth": 6, "learning_rate": 0.10}},
        {"trial_id": 2, "pnl": 490, "params": {"max_depth": 6, "learning_rate": 0.099}}, # Gần trùng trial 1
        {"trial_id": 3, "pnl": 350, "params": {"max_depth": 2, "learning_rate": 0.01}},  # Rất khác trial 1
        {"trial_id": 4, "pnl": 300, "params": {"max_depth": 4, "learning_rate": 0.05}},  # Ở giữa
    ]
    # Lấy top 2 đa dạng nhất
    selected = euclidean_diversity_filter(candidates, top_k=2)
    assert len(selected) == 2
    # Trial 1 (pnl cao nhất) bắt buộc phải có
    assert selected[0]["trial_id"] == 1
    # Trial thứ 2 phải là trial 3 (khác biệt nhất) chứ không phải trial 2 (bị trùng tham số)
    assert selected[1]["trial_id"] == 3


def test_extractor_db_scan(temp_optuna_db):
    """Kiểm tra Polars quét SQLite DB và trích xuất subchampions."""
    extractor = SwarmSubchampionExtractor(
        models_dir=temp_optuna_db,
        top_k_per_fold=3,
        min_pnl=0.0
    )
    results = extractor.scan_all_databases()

    assert "test_match2" in results
    stream_results = results["test_match2"]
    assert "fold1" in stream_results
    assert len(stream_results["fold1"]) == 3  # top 3 per fold
    # Kiểm tra tất cả trial được chọn đều có PnL dương
    for trial in stream_results["fold1"]:
        assert trial["pnl"] >= 0.0


def test_export_registry_and_matrix(temp_optuna_db, tmp_path):
    """Kiểm tra xuất registry JSON và Parquet matrix."""
    extractor = SwarmSubchampionExtractor(
        models_dir=temp_optuna_db,
        output_dir=str(tmp_path),
        top_k_per_fold=3,
        min_pnl=0.0
    )
    extractor.extract_and_save()

    registry_file = tmp_path / "swarm_subchampions_registry.json"
    assert registry_file.exists()

    parquet_file = tmp_path / "swarm_predictions.parquet"
    assert parquet_file.exists()

    with open(registry_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert "total_agents" in data
    assert data["total_agents"] > 0
    assert "agents" in data
