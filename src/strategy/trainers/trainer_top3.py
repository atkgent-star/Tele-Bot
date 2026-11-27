import pandas as pd
from typing import Tuple
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.feature_engineer import FeatureEngineer

class TrainerTop3(BaseStreamTrainer):
    """
    V3.0 Unified Ranker cho Top3 (3 số cuối giải đặc biệt).
    Huấn luyện trên không gian 1000 số (000-999).
    """
    STREAM_NAME = "top3"

    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name=self.STREAM_NAME, module_name=module_name)

    def _get_dataframe(self) -> pd.DataFrame:
        """Override: Load 1000 dòng/ngày cho Top3."""
        return FeatureEngineer.build_3digit_dataset(region_code="MB", use_cache=True)
        
    def get_min_pnl_to_promote(self) -> float:
        """
        Base rate 0.1% -> Holdout PnL proxy rất thấp.
        Cho phép PnL âm vẫn lưu model nếu nó là tốt nhất trong các vòng,
        để inference engine có model mà scan (hệ thống 3-Digit PnL thực tế ~400x).
        """
        return float('-inf')

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """
        Vì dữ liệu cực kỳ mất cân bằng (1/1000), ta chỉ quan tâm những dự đoán cực kỳ tự tin.
        Scan threshold từ P90 đến P99.9.
        """
        return (90, 100)

    def get_hyperparams(self) -> dict:
        """Override siêu tham số cho Imbalanced Data (1:999)."""
        base = super().get_hyperparams()
        base.update({
            "max_depth":        2,      # Shallow tree để tránh overfit với 1000 số
            "reg_lambda":       5.0,    # L2 penalty mạnh
            "reg_alpha":        2.0,    # L1 penalty
            "scale_pos_weight": 999.0,  # Bù imbalance 1:999
            "subsample":        0.8,
            "colsample_bytree": 0.7,
            "tree_method":      "hist",
        })
        return base

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", type=str, default="m1", help="m1, m2 or m3")
    parser.add_argument("--loops", type=int, default=1, help="(deprecated) kept for backward compat")
    parser.add_argument("--budget", type=float, default=0,
                        help="Time budget (giay). 0 = khong gioi han")
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy: forward (default) or cpcv")
    args = parser.parse_args()

    trainer = TrainerTop3(module_name=args.module)
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget, fold_strategy=args.fold_strategy)
