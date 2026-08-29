import pytest
import numpy as np
import pandas as pd
from datetime import date
import xgboost as xgb
from pathlib import Path
from unittest.mock import MagicMock

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer


class DummyTrainer(BaseStreamTrainer):
    def __init__(self):
        self.module_name = "test_mod"
        self.stream_name = "test_stream"
        self.feature_cols = ["f1", "f2"]


def test_precompute_blocks_vault_dates(tmp_path):
    trainer = DummyTrainer()
    vault_cutoff = date(2026, 4, 18)
    dates_with_vault = [date(2026, 1, 1), date(2026, 5, 1)]

    with pytest.raises(ValueError) as excinfo:
        trainer._precompute_existing_champion_predictions(
            diversity_dates=dates_with_vault,
            X_diversity=pd.DataFrame({"f1": [1.0], "f2": [2.0]}),
            vault_cutoff_date=vault_cutoff,
        )
    assert "VAULT BREACH" in str(excinfo.value)


def test_precompute_loads_compatible_champions(tmp_path, monkeypatch):
    trainer = DummyTrainer()
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()

    # Train a toy booster and save
    X = np.random.randn(20, 2)
    y = (X[:, 0] + X[:, 1] > 0).astype(int)
    dtrain = xgb.DMatrix(X, label=y)
    param = {"max_depth": 2, "eta": 1, "objective": "binary:logistic"}
    bst = xgb.train(param, dtrain, num_boost_round=2)

    model_file = champ_dir / "MB_test_mod_test_stream_win_100_abc12345.json"
    bst.save_model(str(model_file))

    # Also create a non-matching stream file
    other_file = champ_dir / "MB_other_mod_other_stream_win_50_xyz99999.json"
    bst.save_model(str(other_file))

    # Also create a metadata file that should be skipped
    thresh_file = champ_dir / "MB_test_mod_test_stream_win_100_abc12345_threshold.json"
    thresh_file.write_text("{}", encoding="utf-8")

    X_test = pd.DataFrame({"f1": np.random.randn(10), "f2": np.random.randn(10)})
    dates = [date(2026, 1, i + 1) for i in range(10)]

    cache = trainer._precompute_existing_champion_predictions(
        diversity_dates=dates,
        X_diversity=X_test,
        vault_cutoff_date=date(2026, 4, 18),
        champ_dir=champ_dir,
    )

    assert "abc12345" in cache
    assert "xyz99999" not in cache
    assert len(cache["abc12345"]) == 10
