import os
import pytest
import numpy as np
from src.strategy.trainers.base_stream_trainer import (
    load_evolution_config,
    validate_training_config,
    _survival_gate,
    compute_deflated_sharpe_ratio,
)
from src.mlops.diversity_index import compute_diversity_index


def test_phase0_config_loader():
    cfg = load_evolution_config('config/evolution_engine.yaml')
    assert isinstance(cfg, dict), 'Config must be a dictionary'
    assert 'warm_start' in cfg
    assert 'diversity_gate' in cfg
    assert 'survival_gate' in cfg
    assert cfg['warm_start']['n_startup_trials'] >= 10
    assert cfg['diversity_gate']['corr_threshold'] == 0.85
    assert cfg['survival_gate']['min_dsr'] == 0.95


def test_phase0_5_validate_training_config_mutually_exclusive():
    # Test collision raises error
    os.environ['CONTINUAL_LEARNING'] = '1'
    os.environ['DIVERSITY_GATE_ENABLED'] = '1'
    with pytest.raises(ValueError) as excinfo:
        validate_training_config()
    assert 'xung đột' in str(excinfo.value) or 'ConfigError' in str(excinfo.value)

    # Test normal mode passes
    os.environ['CONTINUAL_LEARNING'] = '0'
    os.environ['DIVERSITY_GATE_ENABLED'] = '1'
    validate_training_config()  # Should not raise


def test_phase0_5_survival_gate_dsr():
    # Model with good metrics
    good_metrics = {'sharpe': 2.8, 'skew': -0.1, 'kurtosis': 3.1, 'n_obs': 120}
    passed, dsr = _survival_gate(good_metrics, n_trials_this_session=20, best_existing_dsr=None)
    assert isinstance(passed, bool)
    assert isinstance(dsr, float)

    # Model with poor sharpe -> Fail DSR
    poor_metrics = {'sharpe': 0.1, 'skew': 0.0, 'kurtosis': 3.0, 'n_obs': 50}
    passed_poor, dsr_poor = _survival_gate(poor_metrics, n_trials_this_session=100, best_existing_dsr=None)
    assert not passed_poor, 'Poor Sharpe should fail DSR gate'
    assert dsr_poor < 0.95


def test_phase0_5_survival_gate_improvement_margin():
    # High DSR (0.98) but existing champion already has 0.975 (margin requires +0.02)
    metrics = {'sharpe': 2.2, 'skew': 0.0, 'kurtosis': 3.0, 'n_obs': 100}
    passed, dsr = _survival_gate(
        metrics, n_trials_this_session=10, best_existing_dsr=0.99, min_improvement_dsr=0.02
    )
    assert not passed, 'Candidate with insufficient DSR delta must be rejected'


def test_phase0_5_diversity_index():
    dates = ['2026-08-01', '2026-08-02', '2026-08-03', '2026-08-04', '2026-08-05', '2026-08-06']
    # Identical models (corr = 1.0)
    preds_map = {
        'model_a': np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6]),
        'model_b': np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6]),
    }
    div_idx = compute_diversity_index(['model_a', 'model_b'], dates, preds_map)
    assert div_idx == 1.0, f'Identical models should have corr=1.0, got {div_idx}'

    # Uncorrelated / Diverse models
    preds_diverse = {
        'model_a': np.array([0.1, 0.9, 0.2, 0.8, 0.1, 0.9]),
        'model_c': np.array([0.8, 0.1, 0.7, 0.2, 0.9, 0.1]),
    }
    div_idx_div = compute_diversity_index(['model_a', 'model_c'], dates, preds_diverse)
    assert div_idx_div > 0.0