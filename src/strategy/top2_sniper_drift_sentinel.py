# -*- coding: utf-8 -*-
"""
Top2SniperDriftSentinel — Giám sát suy thoái dữ liệu & tự động kích hoạt Retrain (Sprint 58).
Monitors performance decay via SPRT/CUSUM, Binomial test, and PSI/KL-divergence.
"""

from typing import List, Dict, Any, Optional
import math
from datetime import datetime, timedelta
import numpy as np
import scipy.stats as stats
import logging

logger = logging.getLogger(__name__)


class Top2SniperDriftSentinel:
    """
    Hệ thống Sentinel giám sát trôi dạt mô hình Top2 Sniper.
    Sử dụng kiểm định thống kê SPRT (Sequential Probability Ratio Test)
    và kiểm định nhị thức (Binomial test) thay vì tỷ lệ thắng đơn thuần trên mẫu nhỏ.
    """

    def __init__(
        self,
        model_name: str = "MB_m4_top2",
        baseline_hitrate: float = 0.0354,
        breakeven_hitrate: float = 1.0 / 70.0,
        sprt_threshold: float = 1.5,
        cooldown_days: int = 7,
    ):
        self.model_name = model_name
        self.baseline_hitrate = float(baseline_hitrate)
        self.breakeven_hitrate = float(breakeven_hitrate)
        self.sprt_threshold = float(sprt_threshold)
        self.cooldown_days = int(cooldown_days)
        self.last_retrain_time: Optional[datetime] = None
        self.mode = "SHADOW" # Mặc định SHADOW khi mới sinh

    def compute_sprt_llr(self, hits: List[int]) -> float:
        """
        Tính Log-Likelihood Ratio (LLR) của chuỗi kết quả:
          H0 (Mô hình khỏe):   p = baseline_hitrate (~3.54%)
          H1 (Mô hình thoái): p = breakeven_hitrate (~1.43%)
        Mỗi lần trượt (x=0) làm tăng bằng chứng ủng hộ H1.
        Mỗi lần Hit (x=1) làm giảm LLR mạnh mẽ ủng hộ H0.
        """
        if not hits:
            return 0.0

        p0 = self.baseline_hitrate
        p1 = self.breakeven_hitrate

        # Log ratio
        log_ratio_hit = math.log(p1 / p0)
        log_ratio_miss = math.log((1.0 - p1) / (1.0 - p0))

        llr = 0.0
        for h in hits:
            if h == 1:
                llr += log_ratio_hit
            else:
                llr += log_ratio_miss

        return float(llr)

    def should_trigger_retrain(self, llr: float) -> bool:
        """Kích hoạt retrain khi LLR vượt ngưỡng SPRT."""
        return llr >= self.sprt_threshold

    def compute_binomial_p_value(self, hits_count: int, total_trials: int) -> float:
        """
        Kiểm định nhị thức một phía:
          H0: p >= breakeven_hitrate (1/70)
          H1: p < breakeven_hitrate (Kém hơn mức hòa vốn)
        Trả về p-value của giả thuyết H1 (alternative='less').
        """
        if total_trials <= 0 or hits_count < 0 or hits_count > total_trials:
            return 1.0
        res = stats.binomtest(hits_count, total_trials, self.breakeven_hitrate, alternative="less")
        return float(res.pvalue)

    def get_cooldown_days_remaining(self, current_time: Optional[datetime] = None) -> int:
        """Số ngày cooldown còn lại trước khi được phép retrain tiếp."""
        if self.last_retrain_time is None:
            return 0

        now = current_time or datetime.now()
        elapsed = (now - self.last_retrain_time).total_seconds()
        cooldown_sec = self.cooldown_days * 86400

        if elapsed >= cooldown_sec:
            return 0
        remaining_days = math.ceil((cooldown_sec - elapsed) / 86400)
        return int(remaining_days)

    def can_retrain(self, current_time: Optional[datetime] = None) -> bool:
        """Kiểm tra có vi phạm cooldown 7 ngày hay không."""
        return self.get_cooldown_days_remaining(current_time) == 0

    @staticmethod
    def promote_challenger(challenger_metrics: Dict[str, Any], incumbent_metrics: Dict[str, Any]) -> bool:
        """
        Challenger Gate: Mô hình Challenger mới chỉ được thay thế Incumbent nếu:
          1. PnL 90 ngày vượt trội hơn Incumbent
          2. Deflated Sharpe Ratio (DSR) >= 0.95
        """
        chal_pnl = float(challenger_metrics.get("pnl_90d", 0.0))
        inc_pnl = float(incumbent_metrics.get("pnl_90d", 0.0))
        chal_dsr = float(challenger_metrics.get("dsr", 0.0))

        if chal_pnl > inc_pnl and chal_dsr >= 0.95:
            return True
        return False

    @staticmethod
    def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
        """Tính Population Stability Index (PSI) cho phân phối xác suất."""
        if expected is None or actual is None or len(expected) == 0 or len(actual) == 0:
            return 0.0

        expected = np.nan_to_num(expected, nan=0.0)
        actual = np.nan_to_num(actual, nan=0.0)

        quantiles = np.linspace(0, 100, bins + 1)
        bin_edges = np.percentile(expected, quantiles)
        bin_edges = np.unique(bin_edges)
        if len(bin_edges) <= 1:
            return 0.0
        bin_edges[0] -= 1e-5
        bin_edges[-1] += 1e-5

        exp_counts, _ = np.histogram(expected, bins=bin_edges)
        act_counts, _ = np.histogram(actual, bins=bin_edges)

        exp_pct = np.clip(exp_counts / len(expected), 1e-4, 1.0)
        act_pct = np.clip(act_counts / len(actual), 1e-4, 1.0)

        psi = np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct))
        return float(psi)

    def check_all(
        self,
        recent_hits: List[int],
        recent_probas: Optional[np.ndarray] = None,
        baseline_probas: Optional[np.ndarray] = None,
        b3_kl_div: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Chạy toàn bộ 4 thước đo kiểm toán và đưa ra trạng thái hệ thống.
        """
        n_trials = len(recent_hits)
        k_hits = sum(recent_hits)
        hit_rate = (k_hits / n_trials) if n_trials > 0 else 0.0

        # 1. SPRT
        sprt_llr = self.compute_sprt_llr(recent_hits)

        # 2. Binomial 120d
        binom_p = self.compute_binomial_p_value(k_hits, n_trials)

        # 3. PSI
        psi_val = 0.0
        if recent_probas is not None and baseline_probas is not None:
            psi_val = self.compute_psi(baseline_probas, recent_probas)

        # Xác định trạng thái
        drift_status = "STABLE"
        retrain_triggered = False

        if n_trials == 0:
            # Không đủ mẫu thực tế (VD: m4_top2 ở chế độ SHADOW) -> tránh báo giả STABLE
            drift_status = "SHADOW_SKIPPED"
        elif sprt_llr >= self.sprt_threshold:
            if self.can_retrain():
                drift_status = "RETRAIN_TRIGGERED"
                retrain_triggered = True
            else:
                drift_status = "WARNING"
        elif binom_p < 0.10: # Kém hơn hòa vốn rõ rệt
            drift_status = "AUTO_PAUSED"
            self.mode = "SHADOW"
        elif psi_val > 0.25 or b3_kl_div > 0.15:
            drift_status = "WARNING"

        return {
            "model": self.model_name,
            "mode": self.mode,
            "sample_size": n_trials,
            "last_checked": datetime.now().isoformat(),
            "hitrate_observed": round(hit_rate, 4),
            "hitrate_oos_baseline": round(self.baseline_hitrate, 4),
            "breakeven_hitrate": round(self.breakeven_hitrate, 4),
            "sprt_llr": round(sprt_llr, 4),
            "binom_p_value": round(binom_p, 4),
            "psi_proba_30d": round(psi_val, 4),
            "b3_kl_div": round(b3_kl_div, 4),
            "drift_status": drift_status,
            "retrain_triggered": retrain_triggered,
            "cooldown_days_remaining": self.get_cooldown_days_remaining(),
        }
