import pytest
import json
import os
import shutil
import numpy as np
import pandas as pd
from unittest.mock import MagicMock, patch

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer


class DummyTrainer(BaseStreamTrainer):
    """Lớp kế thừa giả lập để test BaseStreamTrainer."""
    def __init__(self):
        self.module_name = "test_mod"
        self.stream_name = "match1"
        self.model = MagicMock()
        self.model.get_booster.return_value.save_model = MagicMock()
        self.model.predict_proba.return_value = np.array([[0.2, 0.8], [0.3, 0.7]])
        self.encode_maps = {"f1": {0: 0, 1: 1}}

    def get_target_col(self):
        return "target"

    def get_features(self, cols=None):
        return ["f1", "f2"]

    def _get_dataframe(self):
        dates = pd.date_range(start="2016-06-01", end="2026-08-15", freq="D").strftime("%Y-%m-%d")
        return pd.DataFrame({
            "date": dates,
            "target": np.random.randint(0, 2, len(dates)),
            "f1": np.random.randn(len(dates)),
            "f2": np.random.randn(len(dates))
        })


class TestCPCVBaseTrainer:
    """Kiểm thử tích hợp CPCV và Two-Tier Outer Gate trong BaseStreamTrainer."""

    @pytest.fixture(autouse=True)
    def cleanup_dirs(self):
        os.makedirs("models_champion", exist_ok=True)
        yield
        # Dọn dẹp champion sinh ra trong quá trình test
        for f in os.listdir("models_champion"):
            if f.startswith("MB_test_mod_match1"):
                try:
                    os.remove(os.path.join("models_champion", f))
                except Exception:
                    pass

    def test_save_swarm_champion_includes_cpcv_gate_metrics(self):
        """Xác nhận _save_swarm_champion_with_audit lưu đầy đủ metadata CPCV và Two-Tier Gate."""
        trainer = DummyTrainer()
        df_mock = trainer._get_dataframe()
        
        gene = {
            "thr_pct": 85,
            "kelly_fraction": 0.05,
            "max_dd_limit": 0.40,
            "max_l_streak_limit": 20
        }
        oos_log = [
            {"date": "2026-01-01", "allocated": True, "hit": True, "proba": 0.95, "pnl": 57.0},
            {"date": "2026-01-02", "allocated": True, "hit": False, "proba": 0.88, "pnl": -23.0},
            {"date": "2026-01-03", "allocated": True, "hit": True, "proba": 0.91, "pnl": 57.0},
        ]
        gate_metrics = {
            "pnl_10y": 1500000,
            "pnl_vault": 250000,
            "max_dd_10y": 0.22,
            "streak_10y": 8,
            "max_dd_vault": 0.15,
            "streak_vault": 5
        }

        trainer._save_swarm_champion_with_audit(
            oos_pnl=1500000,
            oos_log=oos_log,
            gene=gene,
            df_full=df_mock,
            n_folds=5,
            schema_hash="mock_schema_hash",
            gene_hash="testgene123",
            gate_metrics=gate_metrics
        )

        expected_json_path = "models_champion/MB_test_mod_match1_win_1500000_testgene123_threshold.json"
        assert os.path.exists(expected_json_path), f"Không tìm thấy threshold JSON tại {expected_json_path}"

        with open(expected_json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["cpcv_certified"] is True
        assert data["wfo_certified"] is True
        assert data["cpcv_10y_pnl"] == 1500000
        assert data["vault_6m_pnl"] == 250000
        assert data["cpcv_max_dd"] == 0.22
        assert data["vault_max_dd"] == 0.15
        assert data["vault_strictness"] == 0.80
        assert "p_abs_oos_p10" in data
        assert data["p_abs_oos_p10"] > 0.0

    def test_two_tier_gate_evaluation_logic(self):
        """Xác nhận logic đánh giá Two-Tier Outer Gate trên các ứng viên."""
        trainer = DummyTrainer()
        gene = {
            "kelly_fraction": 0.05,
            "max_dd_limit": 0.40,
            "max_l_streak_limit": 20
        }
        win_payout = 80.0
        cost = 23.0
        VAULT_STRICTNESS_FACTOR = 0.80

        # Kịch bản 1: Cả 10Y và Vault đều Pass
        daily_10y_good = {f"d_{i}": {"bets": 1, "hits": 1} for i in range(20)}
        daily_vault_good = {f"v_{i}": {"bets": 1, "hits": 1} for i in range(10)}

        eval_10y = trainer._evaluate_gene_on_daily_results(daily_10y_good, gene, win_payout, cost)
        eval_vault = trainer._evaluate_gene_on_daily_results(daily_vault_good, gene, win_payout, cost)

        assert eval_10y["kelly_pnl"] > 0
        assert eval_vault["kelly_pnl"] > 0
        assert eval_10y["max_dd"] <= gene["max_dd_limit"]
        assert eval_vault["max_dd"] <= gene["max_dd_limit"] * VAULT_STRICTNESS_FACTOR

        # Kịch bản 2: 10Y Pass nhưng Vault Bị Thua Lỗ (Fail Tier 2)
        daily_vault_bad = {f"v_{i}": {"bets": 1, "hits": 0} for i in range(10)}
        eval_vault_bad = trainer._evaluate_gene_on_daily_results(daily_vault_bad, gene, win_payout, cost)
        assert eval_vault_bad["kelly_pnl"] < 0, "Vault toàn thua phải có kelly_pnl âm"

    def test_compute_vault_confidence_bound(self):
        """Xác nhận hàm compute_vault_confidence_bound tính đúng thống kê Bootstrap."""
        from src.strategy.trainers.base_stream_trainer import compute_vault_confidence_bound
        
        # Test empty list
        empty_res = compute_vault_confidence_bound([])
        assert empty_res["point_estimate"] == 0.0
        assert empty_res["sigma_bootstrap"] == 0.0
        assert empty_res["lower_bound"] == 0.0

        # Test positive series
        pos_pnls = [57.0, -23.0, 57.0, 57.0, -23.0] * 20  # 100 days
        pos_res = compute_vault_confidence_bound(pos_pnls, z_score=1.0)
        assert pos_res["point_estimate"] > 0
        assert pos_res["sigma_bootstrap"] > 0
        assert pos_res["lower_bound"] == pos_res["point_estimate"] - pos_res["sigma_bootstrap"]
        assert pos_res["n_days"] == 100

        # Test volatile series vs stable series: Higher volatility -> Higher sigma
        stable_pnls = [10.0, 10.0, 10.0, 10.0] * 25
        stable_res = compute_vault_confidence_bound(stable_pnls)
        assert stable_res["sigma_bootstrap"] == 0.0

    def test_soft_gate_bootstrap_behavior_super_gene(self):
        """
        Xác nhận Siêu Gene có PnL Vault âm nhẹ do nhiễu mẫu N=120 vẫn pass Soft-Gate
        nếu lower bound >= -0.5 * sigma.
        """
        from src.strategy.trainers.base_stream_trainer import compute_vault_confidence_bound
        
        # Mô phỏng 120 ngày: 110 ngày hòa, 5 ngày thắng lớn (+100), 5 ngày thua (-110)
        # Tổng PnL âm nhẹ (-50) nhưng phương sai cao -> sigma lớn -> lower bound trong khoảng cho phép
        vault_pnls = ([0.0] * 110) + ([100.0] * 5) + ([-110.0] * 5)
        cb = compute_vault_confidence_bound(vault_pnls, z_score=1.0)
        
        # Threshold: point_estimate >= -0.5 * sigma_bootstrap (cho phép sai số âm nhẹ do nhiễu mẫu N=120)
        pass_soft_gate = cb["point_estimate"] >= -abs(cb["sigma_bootstrap"] * 0.5)
        assert pass_soft_gate is True, f"Siêu gene âm nhẹ do nhiễu phải PASS Soft-Gate (point={cb['point_estimate']}, sigma={cb['sigma_bootstrap']})"


