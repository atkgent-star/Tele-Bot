"""
Unit tests for Module M3 feature engineering (TASK-M3-07)
Verifies current-day T signal inclusion, lags 1-3, and region filtering.
"""
import os
import json
import pytest
import pandas as pd
from unittest.mock import patch, MagicMock
from src.strategy.feature_engineer import FeatureEngineer


class MockDraw:
    def __init__(self, date, prizes):
        self.date = date
        self.all_prizes = json.dumps(prizes)

    def get_all_prizes(self):
        return json.loads(self.all_prizes)


class TestM3FeatureEngineer:
    def test_m3_current_and_lag_features(self):
        """Test that day T current signals and lags are correctly generated."""
        fe = FeatureEngineer()

        # Create dummy dataframe for table_vltk_signals
        vltk_data = [
            {
                "date": "2026-11-01",
                "region": "MB",
                "engine": "NUM",
                "variant": "BatQuai",
                "signal_list": json.dumps({"05": {"s": "num"}, "42": {"s": "num"}}),
                "hit_count": 1,
            },
            {
                "date": "2026-11-02",
                "region": "MB",
                "engine": "NUM",
                "variant": "BatQuai",
                "signal_list": json.dumps({"42": {"s": "num"}, "88": {"s": "num"}}),
                "hit_count": 0,
            },
            {
                "date": "2026-11-02",
                "region": "MT",  # Different region, should be filtered out
                "engine": "NUM",
                "variant": "BatQuai",
                "signal_list": json.dumps({"99": {"s": "num"}}),
                "hit_count": 0,
            },
        ]
        vltk_df = pd.DataFrame(vltk_data)

        # Create dummy draws
        mock_draws = [
            MockDraw("2026-11-01", {"DB": ["12305"], "G1": ["45678"]}),
            MockDraw("2026-11-02", {"DB": ["98742"], "G1": ["11188"]}),
        ]

        mock_db = MagicMock()
        mock_db.query.return_value.all.return_value = mock_draws

        def mock_read_parquet(path):
            if "table_vltk_signals" in path:
                return vltk_df.copy()
            if "regional_astro_cache" in path:
                return pd.DataFrame([
                    {"region": "MB", "date": "2026-11-01", "bazi_features": "{}", "qimen_features": "{}", "ziwei_features": "{}"},
                    {"region": "MB", "date": "2026-11-02", "bazi_features": "{}", "qimen_features": "{}", "ziwei_features": "{}"},
                ])
            if "table_user_vltk_signals" in path:
                return pd.DataFrame(columns=["region", "date", "signal_list", "hit_count"])
            return pd.DataFrame()

        with patch("src.strategy.feature_engineer.SessionLocal", return_value=mock_db):
            with patch("src.strategy.feature_engineer.read_parquet_fast", side_effect=mock_read_parquet):
                with patch("os.path.exists", return_value=True):
                    with patch("src.strategy.feature_engineer.LotteryTechBuilder") as mock_builder:
                        mock_builder.get_shadow_pos.return_value = "00"
                        mock_builder.get_shadow_neg.return_value = "00"
                        mock_builder.get_sub_100.return_value = "00"

                        df = fe.build_dataset(region_code="MB", start_date="2026-11-02", end_date="2026-11-02", use_cache=False)

                        assert not df.empty, "Dataset should not be empty"
                        m3_col = "m3_NUM_BatQuai"
                        m3_col_curr = "m3_NUM_BatQuai_current"
                        m3_col_l1 = "m3_NUM_BatQuai_lag1"

                        assert m3_col in df.columns, f"{m3_col} should be in columns"
                        assert m3_col_curr in df.columns, f"{m3_col_curr} should be in columns"
                        assert m3_col_l1 in df.columns, f"{m3_col_l1} should be in columns"

                        # On 2026-11-02:
                        # Number 42 is in current signals -> should be 1
                        row_42 = df[df["number"] == 42].iloc[0]
                        assert row_42[m3_col] == 1
                        assert row_42[m3_col_curr] == 1
                        # Number 42 was also in 2026-11-01 signals -> lag1 should be 1
                        assert row_42[m3_col_l1] == 1

                        # Number 88 is in current signals (2026-11-02) but not in 2026-11-01
                        row_88 = df[df["number"] == 88].iloc[0]
                        assert row_88[m3_col] == 1
                        assert row_88[m3_col_curr] == 1
                        assert row_88[m3_col_l1] == 0

                        # Number 05 was in 2026-11-01 (lag1) but NOT in 2026-11-02 (current)
                        row_05 = df[df["number"] == 5].iloc[0]
                        assert row_05[m3_col] == 0
                        assert row_05[m3_col_curr] == 0
                        assert row_05[m3_col_l1] == 1

                        # Number 99 was only in MT region -> should NOT be in MB signals
                        row_99 = df[df["number"] == 99].iloc[0]
                        assert row_99[m3_col] == 0
                        assert row_99[m3_col_curr] == 0
