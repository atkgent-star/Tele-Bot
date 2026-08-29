import pytest
import pandas as pd
from datetime import date, datetime
from src.mlops.vault_guard import assert_active_pool_only


def test_assert_passes_active_pool():
    cutoff = date(2026, 4, 18)
    dates = [date(2026, 1, 1), date(2026, 3, 15), date(2026, 4, 17)]
    assert_active_pool_only(dates, vault_cutoff_date=cutoff, context="test_active")


def test_assert_passes_pandas_series():
    cutoff = date(2026, 4, 18)
    s = pd.Series([pd.Timestamp("2026-01-01"), pd.Timestamp("2026-04-17")])
    assert_active_pool_only(s, vault_cutoff_date=cutoff, context="test_series")


def test_assert_blocks_vault_dates_exact():
    cutoff = date(2026, 4, 18)
    dates = [date(2026, 1, 1), date(2026, 4, 18)]
    with pytest.raises(ValueError) as excinfo:
        assert_active_pool_only(dates, vault_cutoff_date=cutoff, context="test_exact_breach")
    assert "VAULT BREACH" in str(excinfo.value)


def test_assert_blocks_vault_dates_future():
    cutoff = date(2026, 4, 18)
    dates = [date(2026, 5, 1)]
    with pytest.raises(ValueError) as excinfo:
        assert_active_pool_only(dates, vault_cutoff_date=cutoff, context="test_future_breach")
    assert "VAULT BREACH" in str(excinfo.value)


def test_assert_passes_empty_dates():
    cutoff = date(2026, 4, 18)
    assert_active_pool_only([], vault_cutoff_date=cutoff, context="test_empty")
    assert_active_pool_only(pd.Series([], dtype="datetime64[ns]"), vault_cutoff_date=cutoff, context="test_empty_series")


def test_assert_handles_string_dates():
    cutoff = date(2026, 4, 18)
    assert_active_pool_only(["2026-01-01", "2026-04-17"], vault_cutoff_date=cutoff)
    with pytest.raises(ValueError):
        assert_active_pool_only(["2026-01-01", "2026-04-19"], vault_cutoff_date=cutoff)
