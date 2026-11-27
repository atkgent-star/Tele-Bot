import pandas as pd
from typing import Tuple
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.feature_engineer import FeatureEngineer

class TrainerCenterTop3(BaseStreamTrainer):
    """
    Model dự báo Tâm (Center Digit - Hàng trăm) cho Top_3 (Giải Đặc Biệt).
    Huấn luyện trên không gian 10 số (0-9).
    Mục tiêu: is_top3_center (binary 0/1).
    """
    STREAM_NAME = "center_top3"

    def __init__(self, module_name: str = "m3"):
        # Đặt mặc định là m3 vì model này chuyên phục vụ cho luồng m3
        super().__init__(stream_name=self.STREAM_NAME, module_name=module_name)

    def _get_dataframe(self) -> pd.DataFrame:
        """Load 10 dòng/ngày cho Center Top3."""
        return FeatureEngineer.build_center_dataset_top3(region_code="MB", use_cache=True)
        
    def get_target_col(self) -> str:
        return "is_top3_center"
        
    def prepare_data(self, df: pd.DataFrame, target_col: str = "is_top3_center", fit_encoders: bool = True) -> Tuple[pd.DataFrame, pd.Series]:
        return super().prepare_data(df, target_col, fit_encoders=fit_encoders)

    def get_min_pnl_to_promote(self) -> float:
        """
        Auxiliary model (features generator) - KHÔNG phong Champion
        """
        return float('inf')

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """
        Base rate là 1/10 (10%), nên threshold hợp lý khoảng P50-P95.
        """
        return (50, 95)

    def get_hyperparams(self) -> dict:
        """Override siêu tham số cho Imbalanced Data (1:9)."""
        base = super().get_hyperparams()
        base.update({
            "max_depth":        3,      # 10 số nên tree nông
            "scale_pos_weight": 9.0,    # Bù imbalance 1:9
            "tree_method":      "hist",
        })
        return base

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", type=str, default="m3", help="m1, m2 or m3")
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--budget", type=float, default=0, help="Time budget (giay)")
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy: forward (default) or cpcv")
    args = parser.parse_args()

    trainer = TrainerCenterTop3(module_name=args.module)
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget, fold_strategy=args.fold_strategy)
