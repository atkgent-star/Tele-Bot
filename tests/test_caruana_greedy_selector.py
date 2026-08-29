import pytest
import numpy as np
import pandas as pd

from src.mlops.caruana_ensemble_selector import (
    CaruanaGreedySelector,
    CasuanaGreedySelector,
    EnsembleWeights,
)
from src.strategy.trainers.trainer_m8_consensus import TrainerM8Consensus
from src.strategy.trainers.trainer_a_allocator import AllocatorTrainer


def test_caruana_weights_sum_to_one():
    np.random.seed(42)
    y_true = np.random.randint(0, 2, 100)
    m1_preds = y_true * 0.7 + np.random.uniform(0, 0.3, 100)
    m2_preds = y_true * 0.6 + np.random.uniform(0, 0.4, 100)
    m3_preds = np.random.uniform(0, 1, 100)  # noise model

    oof_dict = {
        "champ_m1": np.clip(m1_preds, 0, 1),
        "champ_m2": np.clip(m2_preds, 0, 1),
        "noise_m3": np.clip(m3_preds, 0, 1),
    }

    selector = CaruanaGreedySelector(n_iterations=30, loss_fn="brier")
    ew = selector.select(oof_dict, y_true)

    assert isinstance(ew, EnsembleWeights)
    assert len(ew.weights) == 3
    assert ew.weights.sum() == pytest.approx(1.0, abs=1e-5)
    assert all(w >= 0.0 for w in ew.weights)


def test_caruana_prefers_better_and_diverse_models():
    np.random.seed(42)
    y_true = np.random.randint(0, 2, 200)
    good_m1 = np.clip(y_true * 0.8 + np.random.normal(0, 0.1, 200), 0, 1)
    good_m2 = np.clip(y_true * 0.75 + np.random.normal(0, 0.15, 200), 0, 1)
    bad_m3 = np.random.uniform(0, 1, 200)

    oof_dict = {"good_m1": good_m1, "good_m2": good_m2, "bad_m3": bad_m3}
    selector = CaruanaGreedySelector(n_iterations=25, loss_fn="brier")
    ew = selector.select(oof_dict, y_true)

    # Strong models must get high weights, noise model gets 0 or near-0
    w_map = dict(zip(ew.model_names, ew.weights))
    assert w_map["good_m1"] > w_map["bad_m3"]
    assert w_map["bad_m3"] <= 0.05


def test_caruana_select_bagged_returns_valid_weights():
    np.random.seed(42)
    y_true = np.random.randint(0, 2, 100)
    m1 = np.clip(y_true * 0.7 + np.random.uniform(0, 0.3, 100), 0, 1)
    m2 = np.clip(y_true * 0.65 + np.random.uniform(0, 0.35, 100), 0, 1)

    oof_dict = {"m1": m1, "m2": m2}
    selector = CaruanaGreedySelector(n_iterations=20)
    ew_bagged = selector.select_bagged(oof_dict, y_true, n_bags=4, frac=0.8)

    assert len(ew_bagged.weights) == 2
    assert ew_bagged.weights.sum() == pytest.approx(1.0, abs=1e-5)
    assert ew_bagged.val_loss_final >= 0.0


def test_caruana_predict_weighted():
    np.random.seed(42)
    oof_dict = {
        "m1": np.array([0.8, 0.2, 0.9]),
        "m2": np.array([0.6, 0.4, 0.7]),
    }
    selector = CaruanaGreedySelector()
    p1 = selector.predict_weighted(oof_dict, np.array([0.5, 0.5]))
    np.testing.assert_allclose(p1, np.array([0.7, 0.3, 0.8]), atol=1e-5)

    p2 = selector.predict_weighted(oof_dict, {"m1": 0.8, "m2": 0.2})
    np.testing.assert_allclose(p2, 0.8 * oof_dict["m1"] + 0.2 * oof_dict["m2"], atol=1e-5)


def test_casuana_alias_backward_compatibility():
    # H4 FIX: Check typo backward compatibility alias
    assert CasuanaGreedySelector is CaruanaGreedySelector
    inst = CasuanaGreedySelector(n_iterations=10)
    assert isinstance(inst, CaruanaGreedySelector)


def test_trainer_m8_and_allocator_caruana_methods():
    np.random.seed(42)
    y_true = np.random.randint(0, 2, 50)
    oof_dict = {
        "m1": np.clip(y_true * 0.7 + np.random.uniform(0, 0.3, 50), 0, 1),
        "m2": np.clip(y_true * 0.6 + np.random.uniform(0, 0.4, 50), 0, 1),
    }

    m8 = TrainerM8Consensus()
    ew_m8 = m8.compute_optimal_ensemble_weights(oof_dict, y_true, use_bagging=False)
    assert ew_m8.weights.sum() == pytest.approx(1.0, abs=1e-5)

    allocator = AllocatorTrainer("match2", "a")
    ew_alloc = allocator.compute_caruana_portfolio_weights(oof_dict, y_true, use_bagging=True)
    assert ew_alloc.weights.sum() == pytest.approx(1.0, abs=1e-5)
