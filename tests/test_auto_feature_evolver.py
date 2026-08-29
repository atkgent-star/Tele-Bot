import pytest
import pandas as pd
import numpy as np
from datetime import date, datetime
from pathlib import Path

from src.strategy.feature_builders.auto_feature_evolver import AutoFeatureEvolver


def test_autofe_blocks_vault_dates(tmp_path):
    evolver = AutoFeatureEvolver(stream_key="test_stream", cache_dir=tmp_path)
    
    # Train is before cutoff, but Val touches Vault (>= 2026-04-18)
    train_dates = pd.date_range("2026-01-01", "2026-03-31", freq="D")
    val_dates = pd.date_range("2026-04-10", "2026-04-20", freq="D")
    
    X_tr = pd.DataFrame({"f1": np.random.randn(len(train_dates))}, index=train_dates)
    y_tr = pd.Series(np.random.randint(0, 2, len(train_dates)), index=train_dates)
    
    X_val = pd.DataFrame({"f1": np.random.randn(len(val_dates))}, index=val_dates)
    y_val = pd.Series(np.random.randint(0, 2, len(val_dates)), index=val_dates)
    
    with pytest.raises(ValueError) as excinfo:
        evolver.discover_features(X_tr, y_tr, X_val, y_val, vault_cutoff_date=date(2026, 4, 18))
    assert "VAULT BREACH" in str(excinfo.value)


def test_autofe_blocks_lookahead_leakage(tmp_path):
    evolver = AutoFeatureEvolver(stream_key="test_stream", cache_dir=tmp_path)
    
    # Val overlaps or is before Train
    train_dates = pd.date_range("2026-02-01", "2026-03-31", freq="D")
    val_dates = pd.date_range("2026-01-01", "2026-02-15", freq="D")
    
    X_tr = pd.DataFrame({"f1": np.random.randn(len(train_dates))}, index=train_dates)
    y_tr = pd.Series(np.random.randint(0, 2, len(train_dates)), index=train_dates)
    
    X_val = pd.DataFrame({"f1": np.random.randn(len(val_dates))}, index=val_dates)
    y_val = pd.Series(np.random.randint(0, 2, len(val_dates)), index=val_dates)
    
    with pytest.raises(ValueError) as excinfo:
        evolver.discover_features(X_tr, y_tr, X_val, y_val, vault_cutoff_date=date(2026, 4, 18))
    assert "Leakage" in str(excinfo.value) or "Data Leakage" in str(excinfo.value)


def test_autofe_discovers_and_persists_features(tmp_path):
    evolver = AutoFeatureEvolver(stream_key="MB_test_stream", cache_dir=tmp_path)
    
    train_dates = pd.date_range("2026-01-01", "2026-02-28", freq="D")
    val_dates = pd.date_range("2026-03-01", "2026-03-31", freq="D")
    
    np.random.seed(42)
    X_tr = pd.DataFrame({
        "f1": np.random.randn(len(train_dates)),
        "f2": np.random.randn(len(train_dates)),
    }, index=train_dates)
    y_tr = pd.Series((X_tr["f1"] * 2 + X_tr["f2"] > 0).astype(int), index=train_dates)
    
    X_val = pd.DataFrame({
        "f1": np.random.randn(len(val_dates)),
        "f2": np.random.randn(len(val_dates)),
    }, index=val_dates)
    y_val = pd.Series((X_val["f1"] * 2 + X_val["f2"] > 0).astype(int), index=val_dates)
    
    cands = evolver.discover_features(X_tr, y_tr, X_val, y_val, vault_cutoff_date=date(2026, 4, 18))
    assert isinstance(cands, list)
    assert len(cands) > 0
    assert "feature_hash" in cands[0]
    assert len(cands[0]["feature_hash"]) == 8
    
    # Check cache file written safely
    cache_file = tmp_path / "auto_features_MB_test_stream.json"
    assert cache_file.exists()
