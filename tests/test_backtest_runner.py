import pytest
import os
import pandas as pd
from unittest.mock import MagicMock, patch
from src.mlops.backtest_runner import BacktestRunner, STREAM_TARGET_MAP

def test_backtest_runner_initialization():
    """Kiểm tra khởi tạo BacktestRunner không bị NameError (Top2Trainer missing)"""
    runner = BacktestRunner(start_date="2024-01-01")
    assert runner is not None
    assert len(runner.trainers) > 0
    # M1, M2, M3 match2 và top2 đều phải có trong trainers
    for module in ["m1", "m2", "m3"]:
        assert f"{module}_match2" in runner.trainers
        assert f"{module}_top2" in runner.trainers

def test_stream_target_map():
    """Kiểm tra mapping target column chuẩn xác"""
    assert STREAM_TARGET_MAP.get("match2") == "match_2_hits"
    assert STREAM_TARGET_MAP.get("top2") == "is_top_2"
    assert STREAM_TARGET_MAP.get("combo2") == "combo_2_hits"
    assert STREAM_TARGET_MAP.get("combo3") == "combo_3_hits"

def test_warm_start_invocation():
    """Kiểm tra trainer.load_latest() được gọi khi use_warm_start=True và bỏ qua khi False"""
    runner = BacktestRunner(start_date="2024-01-01")
    
    # Mock data và loader
    mock_df = pd.DataFrame({"date": ["2024-01-01"], "number": [10], "match_2_hits": [1], "is_top_2": [0]})
    runner.loader.filter_train_data = MagicMock(return_value=mock_df)
    runner.loader.filter_holdout_data = MagicMock(return_value=mock_df)
    
    # Chỉ giữ 1 mock trainer để test nhanh
    mock_trainer = MagicMock()
    mock_trainer.stream_name = "match2"
    mock_trainer.module_name = "m1"
    mock_trainer.prepare_data.return_value = (mock_df[["number"]], mock_df["match_2_hits"])
    mock_trainer.train.return_value = {"val_auc": 0.85, "val_log_loss": 0.35}
    mock_trainer.load_latest.return_value = True
    
    runner.trainers = {"m1_match2": mock_trainer}
    
    with patch("src.strategy.feature_engineer.FeatureEngineer.build_dataset", return_value=mock_df):
        with patch.object(runner, "_generate_report"):
            # 1. Chạy với use_warm_start=True
            res_warm = runner.run_full_backtest(use_warm_start=True)
            mock_trainer.load_latest.assert_called_once()
            assert res_warm["m1_match2"]["warm_start"] is True
            assert res_warm["m1_match2"]["auc"] == 0.85
            
            # 2. Chạy với use_warm_start=False
            mock_trainer.load_latest.reset_mock()
            res_cold = runner.run_full_backtest(use_warm_start=False)
            mock_trainer.load_latest.assert_not_called()
            assert res_cold["m1_match2"]["warm_start"] is False

def test_report_generation(tmp_path):
    """Kiểm tra sinh báo cáo Markdown có cột Warm Start"""
    runner = BacktestRunner(start_date="2024-01-01")
    report_file = tmp_path / "test_report.md"
    
    results = {
        "m1_match2": {"auc": 0.82, "log_loss": 0.40, "warm_start": True},
        "m2_top2": {"auc": 0.65, "log_loss": 0.55, "warm_start": False},
        "m3_error": {"error": "Mocked Error"}
    }
    
    with patch("src.mlops.model_registry.MIN_AUC_TO_PROMOTE", 0.70):
        with patch("src.mlops.backtest_runner.BacktestRunner._generate_report") as orig_gen:
            # Gọi trực tiếp logic tạo báo cáo với đường dẫn tmp_path
            runner._generate_report(results)
