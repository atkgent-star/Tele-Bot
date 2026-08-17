# tests/unit/test_m8_swarm_consensus.py
"""
Unit tests for M8 Swarm Consensus Engineer (Sprint 50).
Testing Polars-accelerated consensus feature engineering, Tiered Confidence Weighted voting,
and Edge Cases / Graceful Fallbacks.
"""
import pytest
import pandas as pd
import numpy as np
import polars as pl
import json
import tempfile
import os

from src.strategy.m8_consensus_engineer import (
    get_consensus_agents,
    build_swarm_consensus_features,
    build_consensus_matrix,
)


@pytest.fixture
def mock_swarm_registry(tmp_path):
    """Tạo file registry giả lập 10 sub-champions."""
    reg_path = tmp_path / "swarm_subchampions_registry.json"
    data = {
        "schema_version": "v1.0_swarm_subchampions",
        "total_agents": 10,
        "stream_counts": {"m2_combo2": 5, "m1_match2": 5},
        "agents": [
            {
                "agent_id": f"subchamp_m2_combo2_fold{i}_g{i:04d}",
                "stream_name": "m2_combo2",
                "fold": f"fold{i}",
                "trial_id": i,
                "pnl": 100.0 * i,
                "params": {"max_depth": 3, "lr": 0.05},
                "metrics": {"folds_passed": i % 5 + 1}
            }
            for i in range(1, 11)
        ]
    }
    with open(reg_path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return str(reg_path)


def test_get_consensus_agents(mock_swarm_registry):
    """Kiểm tra đọc agents từ registry."""
    agents = get_consensus_agents(registry_path=mock_swarm_registry)
    assert len(agents) == 10
    assert agents[0]["agent_id"].startswith("subchamp_m2_combo2")


def test_get_consensus_agents_fallback():
    """Kiểm tra fallback khi file registry không tồn tại."""
    agents = get_consensus_agents(registry_path="non_existent_registry.json")
    assert isinstance(agents, list)


def test_build_swarm_consensus_features():
    """Kiểm tra tính toán các đặc trưng thống kê bầy đàn."""
    n_samples = 100
    probas_dict = {
        "agent_1": np.random.uniform(0.1, 0.9, n_samples),
        "agent_2": np.random.uniform(0.1, 0.9, n_samples),
        "agent_3": np.random.uniform(0.1, 0.9, n_samples),
        "agent_4": np.random.uniform(0.1, 0.9, n_samples),
    }
    weights_dict = {
        "agent_1": 1.0,
        "agent_2": 2.0,
        "agent_3": 4.0,
        "agent_4": 8.0,
    }
    stream_map = {
        "agent_1": "match2",
        "agent_2": "match2",
        "agent_3": "top2",
        "agent_4": "combo2",
    }
    
    features_df = build_swarm_consensus_features(
        probas_dict=probas_dict,
        weights_dict=weights_dict,
        stream_map=stream_map,
        threshold=0.5
    )
    
    assert isinstance(features_df, pd.DataFrame)
    assert len(features_df) == n_samples
    assert "swarm_mean_proba" in features_df.columns
    assert "swarm_max_proba" in features_df.columns
    assert "swarm_std_proba" in features_df.columns
    assert "swarm_entropy" in features_df.columns
    assert "swarm_tiered_vote_count" in features_df.columns
    assert "match2_vote_count" in features_df.columns
    assert "top2_vote_count" in features_df.columns
    assert "combo2_vote_count" in features_df.columns
    assert "cross_consensus_flag" in features_df.columns


def test_build_swarm_consensus_features_empty():
    """Kiểm tra xử lý đầu vào rỗng (Empty Guard)."""
    features_df = build_swarm_consensus_features(probas_dict={})
    assert isinstance(features_df, pd.DataFrame)
    assert features_df.empty
