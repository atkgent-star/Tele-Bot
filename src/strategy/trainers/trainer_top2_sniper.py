# -*- coding: utf-8 -*-
"""
TrainerTop2Sniper — Huấn luyện mô hình Top2 Sniper dựa trên không gian 1000 số (Sprint 58).
Trains in 1000-digit space (is_top_3), marginalizes to 100 2-digit numbers, and scores by Top2 PnL (x70).
"""

import logging
from typing import Tuple, Dict, Any, List
import pandas as pd

from src.strategy.trainers.trainer_top3 import TrainerTop3
from src.strategy.top2_marginalizer import Top2Marginalizer

logger = logging.getLogger(__name__)


class TrainerTop2Sniper(TrainerTop3):
    """
    Sprint 58 — Top2 Sniper Unified Ranker.
    Giữ nguyên nguồn Alpha từ không gian 1000 số (build_3digit_dataset),
    gộp xác suất bằng Noisy-OR / Max về 100 số, và đánh giá theo tỷ lệ trả thưởng Top2 (1 ăn 70).
    """

    STREAM_NAME = "top2"

    def __init__(self, module_name: str = "m4"):
        super().__init__(module_name=module_name)
        # Ghi đè stream_name thành 'top2' để đúng metadata hệ thống & bảng trả thưởng
        self.stream_name = self.STREAM_NAME
        self.payout_ratio = 70.0
        self.marginalizer = Top2Marginalizer()

    def get_payout(self) -> float:
        """Tỷ lệ trả thưởng chuẩn cho Top giải đặc biệt miền Bắc (1 ăn 70)."""
        return self.payout_ratio

    def get_min_pnl_to_promote(self) -> float:
        """
        Bảo vệ rủi ro: Chỉ thăng hạng Champion khi PnL thực dương (> 0).
        Không thăng hạng model lỗ như luồng Top3 gốc.
        """
        return 0.0

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """Scan ngưỡng độ tin cậy từ P80 đến P99.9."""
        return (80, 100)

    def get_hyperparams(self) -> dict:
        """
        Khởi tạo siêu tham số ban đầu.
        Kế thừa cấu trúc imbalanced của Top3 nhưng tăng cường Regularization.
        """
        base = super().get_hyperparams()
        base.update({
            "max_depth":        4,      # Độ sâu cân bằng giữa 2 (underfit) và 6 (overfit)
            "reg_lambda":       2.0,    # L2 penalty
            "reg_alpha":        1.0,    # L1 penalty
            "scale_pos_weight": 999.0,  # Bù mất cân bằng 1:999 trong không gian 1000 số
            "subsample":        0.85,
            "colsample_bytree": 0.85,
            "tree_method":      "hist",
        })
        return base


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Sprint 58 — Top2 Sniper Trainer")
    parser.add_argument("--module", type=str, default="m4", help="Module variant (default: m4)")
    parser.add_argument("--loops", type=int, default=1, help="Optimization loops")
    parser.add_argument("--budget", type=float, default=0, help="Time budget in seconds (0 = unlimited)")
    args = parser.parse_args()

    trainer = TrainerTop2Sniper(module_name=args.module)
    logger.info(f"Khởi chạy TrainerTop2Sniper (stream={trainer.STREAM_NAME}, module={trainer.module_name})...")
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
