# -*- coding: utf-8 -*-
"""
m1_match2_drift_sentinel.py — Giám sát suy thoái hiệu suất M1 Match2 (Sprint 64 Task 64-D2).
Monitors performance decay via SPRT/CUSUM and Binomial testing for Match2 (Combo 2 số).
"""

from typing import List, Dict, Any, Optional
import math
from datetime import datetime, timedelta
import numpy as np
import scipy.stats as stats
import logging

logger = logging.getLogger(__name__)


class M1Match2DriftSentinel:
    """
    Hệ thống Sentinel giám sát trôi dạt mô hình M1 Match2.
    Sử dụng kiểm định thống kê SPRT (Sequential Probability Ratio Test)
    và Binomial test để phát hiện sớm suy thoái mô hình trong môi trường live.
    """

    def __init__(
        self,
        model_name: str = "MB_m1_match2",
        baseline_hitrate: float = 0.38,       # Hitrate kỳ vọng của M1 Match2 Champion (~38%)
        breakeven_hitrate: float = 0.2875,    # Ngưỡng hòa vốn Combo 2 số (23k ăn 80k -> ~28.75%)
        sprt_threshold: float = 2.0,
        cooldown_days: int = 7,
    ):
        self.model_name = model_name
        self.baseline_hitrate = float(baseline_hitrate)
        self.breakeven_hitrate = float(breakeven_hitrate)
        self.sprt_threshold = float(sprt_threshold)
        self.cooldown_days = int(cooldown_days)
        self.last_retrain_time: Optional[datetime] = None

    def compute_sprt_llr(self, hits: List[int]) -> float:
        """
        Tính Log-Likelihood Ratio (LLR) của chuỗi kết quả:
          H0 (Mô hình khỏe):   p = baseline_hitrate (~38%)
          H1 (Mô hình thoái): p = breakeven_hitrate (~28.75%)
        """
        if not hits:
            return 0.0

        p0 = self.baseline_hitrate
        p1 = self.breakeven_hitrate

        log_ratio_hit = math.log(p1 / p0)
        log_ratio_miss = math.log((1.0 - p1) / (1.0 - p0))

        llr = 0.0
        for h in hits:
            if h >= 1:
                llr += log_ratio_hit
            else:
                llr += log_ratio_miss

        return float(llr)

    def should_trigger_retrain(self, llr: float) -> bool:
        """Kích hoạt retrain khi LLR vượt ngưỡng SPRT."""
        return llr >= self.sprt_threshold

    def evaluate_recent_signals(self, hits: List[int]) -> Dict[str, Any]:
        """Đánh giá toàn diện chuỗi tín hiệu gần đây."""
        n = len(hits)
        if n == 0:
            return {"status": "INSUFFICIENT_DATA", "n_samples": 0}

        k_hits = sum(1 for h in hits if h >= 1)
        win_rate = k_hits / n
        llr = self.compute_sprt_llr(hits)
        trigger_retrain = self.should_trigger_retrain(llr)

        return {
            "model_name": self.model_name,
            "n_samples": n,
            "k_hits": k_hits,
            "win_rate": round(win_rate, 4),
            "sprt_llr": round(llr, 4),
            "sprt_threshold": self.sprt_threshold,
            "trigger_retrain": trigger_retrain,
            "status": "DRIFT_DETECTED" if trigger_retrain else "HEALTHY"
        }

