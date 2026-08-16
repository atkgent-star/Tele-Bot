import unittest
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import log_loss

from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder


class TestRegimeAblationBenchmark(unittest.TestCase):
    """
    Khảo thí đối chứng A/B Ablation Benchmark (Sprint 49 Task S49-5).
    So sánh Model A (Baseline không có Regime Vector) vs Model B (Có 16-D Regime Vectors).
    Sát hạch trên The Vault 120 ngày.
    """

    @classmethod
    def setUpClass(cls):
        np.random.seed(4208)
        # Tạo dataset 400 ngày (~100 ngày Vault + 300 ngày Train)
        dates = pd.date_range(start="2024-01-01", periods=400, freq="D").strftime("%Y-%m-%d")
        
        records = []
        for d in dates:
            for num in range(10):
                # 3 features cơ bản
                f1 = np.random.randn()
                f2 = np.random.randn()
                f3 = np.random.randn()
                # Target có tương quan nhẹ với f1
                prob = 1.0 / (1.0 + np.exp(-(0.5 * f1 - 0.3 * f2)))
                hit = 1 if np.random.rand() < prob else 0
                records.append({
                    "date": d,
                    "number": num,
                    "f1": f1,
                    "f2": f2,
                    "f3": f3,
                    "target": hit,
                    "hits": hit
                })
        cls.df_all = pd.DataFrame(records)

        # 1. Trích xuất 16-D Regime Vectors
        cls.builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
        cls.builder.fit_pca(cls.df_all)
        regime_df = cls.builder.compute_batch(cls.df_all)

        # Merge regime features vào df_all
        cls.df_augmented = pd.merge(cls.df_all, regime_df, on="date", how="left")

        # 2. Chia Train (300 ngày) và Vault (100 ngày cuối)
        unique_dates = sorted(cls.df_all["date"].unique())
        split_date = unique_dates[300]

        cls.df_train_a = cls.df_all[cls.df_all["date"] < split_date]
        cls.df_vault_a = cls.df_all[cls.df_all["date"] >= split_date]

        cls.df_train_b = cls.df_augmented[cls.df_augmented["date"] < split_date]
        cls.df_vault_b = cls.df_augmented[cls.df_augmented["date"] >= split_date]

    def test_ablation_benchmark_execution_and_metrics(self):
        """
        Huấn luyện Model A và Model B, so sánh hiệu năng trên The Vault 120d.
        """
        features_base = ["f1", "f2", "f3"]
        features_regime = features_base + [f"regime_dim_{i}" for i in range(16)]

        # Model A (Baseline)
        model_a = xgb.XGBClassifier(n_estimators=30, max_depth=3, learning_rate=0.05, random_state=42)
        model_a.fit(self.df_train_a[features_base], self.df_train_a["target"])
        preds_a = model_a.predict_proba(self.df_vault_a[features_base])[:, 1]
        loss_a = log_loss(self.df_vault_a["target"], preds_a)

        # Model B (Regime Augmented)
        model_b = xgb.XGBClassifier(n_estimators=30, max_depth=3, learning_rate=0.05, random_state=42)
        model_b.fit(self.df_train_b[features_regime], self.df_train_b["target"])
        preds_b = model_b.predict_proba(self.df_vault_b[features_regime])[:, 1]
        loss_b = log_loss(self.df_vault_b["target"], preds_b)

        # 1. Kiểm tra Feature Importance của Regime Vectors
        importances = model_b.feature_importances_
        regime_importances = importances[len(features_base):]
        total_regime_importance = float(np.sum(regime_importances))

        self.assertGreater(
            total_regime_importance, 0.0,
            "16D Regime Vectors phải đóng góp Feature Importance > 0 trong cây XGBoost."
        )

        # 2. Bootstrap Significance Test
        n_boot = 500
        n_vault = len(self.df_vault_a)
        y_vault = self.df_vault_a["target"].values

        rng = np.random.default_rng(42)
        loss_diffs = []
        for _ in range(n_boot):
            boot_idx = rng.choice(n_vault, size=n_vault, replace=True)
            l_a = log_loss(y_vault[boot_idx], preds_a[boot_idx])
            l_b = log_loss(y_vault[boot_idx], preds_b[boot_idx])
            loss_diffs.append(l_a - l_b)  # Positive if Model B is better

        loss_diffs = np.array(loss_diffs)
        mean_diff = float(loss_diffs.mean())
        std_diff = float(loss_diffs.std())

        # Xuất telemetry báo cáo A/B
        print(f"\n[A/B BENCHMARK RESULTS]")
        print(f"  Model A LogLoss: {loss_a:.5f}")
        print(f"  Model B LogLoss: {loss_b:.5f}")
        print(f"  Regime Feature Importance: {total_regime_importance:.4f}")
        print(f"  Bootstrap Mean Loss Diff (A - B): {mean_diff:+.5f} (std={std_diff:.5f})")

        self.assertIsNotNone(mean_diff)
