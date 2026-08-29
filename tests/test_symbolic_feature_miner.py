import pytest
import pandas as pd
import numpy as np
from datetime import date

from src.strategy.feature_builders.symbolic_feature_miner import SymbolicFeatureMiner


def test_symbolic_miner_blocks_vault_dates():
    miner = SymbolicFeatureMiner(stream_key="m1_match2", module_name="MB_m1")
    
    # Train dates touch Vault (>= 2026-04-18)
    dates = pd.date_range("2026-04-01", "2026-04-25", freq="D")
    X_tr = pd.DataFrame({"f1": np.random.randn(len(dates)), "f2": np.random.randn(len(dates))}, index=dates)
    y_tr = pd.Series(np.random.randint(0, 2, len(dates)), index=dates)
    
    with pytest.raises(ValueError) as excinfo:
        miner.mine_formulas(X_tr, y_tr, vault_cutoff_date=date(2026, 4, 18))
    assert "VAULT BREACH" in str(excinfo.value)


def test_symbolic_miner_mines_formulas_on_active_pool():
    miner = SymbolicFeatureMiner(stream_key="m1_match2", module_name="MB_m1")
    
    dates = pd.date_range("2026-01-01", "2026-03-31", freq="D")
    np.random.seed(42)
    X_tr = pd.DataFrame({
        "hit_rate_3d": np.random.uniform(0.1, 0.9, len(dates)),
        "streak_win": np.random.randint(0, 5, len(dates)),
        "day_of_week_sin": np.sin(np.arange(len(dates))),
        "day_of_week_cos": np.cos(np.arange(len(dates))),
    }, index=dates)
    y_tr = pd.Series((X_tr["hit_rate_3d"] * 2 + X_tr["day_of_week_sin"] > 1.0).astype(int), index=dates)
    
    st, formulas = miner.mine_formulas(X_tr, y_tr, vault_cutoff_date=date(2026, 4, 18))
    assert isinstance(formulas, list)
    assert len(formulas) > 0
