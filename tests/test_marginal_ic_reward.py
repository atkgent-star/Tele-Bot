import pytest
import numpy as np
from src.strategy.trainers.base_stream_trainer import _compute_marginal_ic_reward


def test_marginal_ic_fallback_when_empty_pool():
    np.random.seed(42)
    y_true = np.random.randn(100)
    cand_preds = y_true * 0.5 + np.random.randn(100) * 0.5

    # With empty pool, returns raw correlation
    r_empty = _compute_marginal_ic_reward(cand_preds, [], y_true)
    r_raw = float(np.corrcoef(cand_preds, y_true)[0, 1])

    assert r_empty == pytest.approx(r_raw, abs=1e-4)
    assert r_empty > 0.3


def test_marginal_ic_real_pool_differs_from_empty():
    np.random.seed(42)
    y_true = np.random.randn(100)
    
    # Existing champion in pool already captures signal feature 1
    f1 = y_true * 0.6 + np.random.randn(100) * 0.4
    existing_pool = [f1]

    # Candidate 1: Identical/redundant to existing pool (f1 + small noise)
    cand_redundant = f1 + np.random.randn(100) * 0.05

    # Candidate 2: Orthogonal signal capturing residual error
    residual = y_true - f1 * 0.6
    cand_orthogonal = residual * 0.5 + np.random.randn(100) * 0.2

    mic_redundant = _compute_marginal_ic_reward(cand_redundant, existing_pool, y_true)
    mic_orthogonal = _compute_marginal_ic_reward(cand_orthogonal, existing_pool, y_true)

    # Orthogonal candidate must have strictly higher Marginal IC than redundant candidate
    assert mic_orthogonal > mic_redundant
    assert abs(mic_redundant - mic_orthogonal) > 1e-4


def test_marginal_ic_handles_constant_or_nan_safely():
    y_true = np.ones(50)
    cand_preds = np.ones(50)
    res = _compute_marginal_ic_reward(cand_preds, [np.ones(50)], y_true)
    assert res == 0.0
