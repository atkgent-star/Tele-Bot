import os
import pandas as pd
import numpy as np
import pytest
from src.data.feature_cache import read_parquet_fast, write_parquet_fast

def test_polars_cache_roundtrip(tmp_path):
    # 1. Create dummy dataframe with numbers, strings (Bazi style), dates, nulls
    df_orig = pd.DataFrame({
        "date": ["2026-08-01", "2026-08-02", "2026-08-03"],
        "number": [12, 34, 56],
        "bazi_day_stem": ["Giáp", "Ất", "Bính"],
        "bazi_day_branch": ["Tý", "Sửu", "Dần"],
        "pnl": [100.5, -23.0, 70.0],
        "missing_col": [1.0, np.nan, 3.0]
    })

    test_file = str(tmp_path / "test_cache.parquet")
    
    # 2. Write with Polars
    write_parquet_fast(df_orig, test_file)
    assert os.path.exists(test_file)

    # 3. Read with Polars fast loader
    df_read = read_parquet_fast(test_file)

    # 4. Assert correctness and zero data loss
    assert len(df_read) == len(df_orig)
    assert list(df_read.columns) == list(df_orig.columns)
    assert list(df_read["bazi_day_stem"]) == list(df_orig["bazi_day_stem"])
    assert list(df_read["bazi_day_branch"]) == list(df_orig["bazi_day_branch"])
    assert np.isclose(df_read["pnl"].iloc[0], 100.5)
    assert np.isnan(df_read["missing_col"].iloc[1])
