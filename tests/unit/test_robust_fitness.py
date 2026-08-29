"""
Unit Tests for Sprint 52 Epic 5: Robust Fitness Metric
Kiểm tra hàm mục tiêu phạt nặng Max Drawdown và Chuỗi Thua Liên Tiếp (Max Lose Streak).
"""

import unittest
import numpy as np


def compute_allocator_fitness(
    daily_pnls: list,
    sharpe_ratio: float,
    max_drawdown_pct: float,
    max_lose_streak: int,
    initial_bankroll: float = 10_000_000.0
) -> float:
    """
    Hàm mục tiêu cải tiến Sprint 52 (Task 52.9):
    Fitness = Sharpe_CPCV * sqrt(max(0, ROI)) * (1 - DD_Penalty) - 2.0 * (MaxLoseStreak / 30.0)
    """
    total_pnl = sum(daily_pnls)
    roi = total_pnl / initial_bankroll if initial_bankroll > 0 else 0.0
    
    if roi <= 0:
        return float(total_pnl - 1000.0 * max_lose_streak)

    # Phạt Drawdown lũy tiến
    dd_penalty = float(np.clip(max_drawdown_pct * 1.5, 0.0, 0.95))
    
    # Phạt chuỗi thua
    streak_penalty = 2.0 * float(max_lose_streak) / 30.0

    fitness = (sharpe_ratio * np.sqrt(roi) * (1.0 - dd_penalty)) - streak_penalty
    return float(fitness)


class TestRobustFitness(unittest.TestCase):
    """Test suite cho Robust Fitness Metric."""

    def test_streak_and_drawdown_penalizes_unstable_model(self):
        """Mô hình có cùng Sharpe nhưng Drawdown sâu và Chuỗi thua dài sẽ có điểm Fitness thấp hơn đáng kể."""
        daily_pnls_stable = [1000.0] * 30  # Thắng đều
        daily_pnls_volatile = [-5000.0] * 10 + [7000.0] * 10  # Chuỗi thua 10 ngày liên tiếp
        
        fit_stable = compute_allocator_fitness(
            daily_pnls=daily_pnls_stable,
            sharpe_ratio=2.5,
            max_drawdown_pct=0.05,
            max_lose_streak=0
        )
        
        fit_volatile = compute_allocator_fitness(
            daily_pnls=daily_pnls_volatile,
            sharpe_ratio=2.5,
            max_drawdown_pct=0.45,
            max_lose_streak=10
        )
        
        self.assertGreater(fit_stable, fit_volatile)
        self.assertGreater(fit_stable, 0.0)

    def test_negative_roi_returns_deep_negative_score(self):
        """Mô hình lỗ vốn nhận điểm phạt âm sâu."""
        fit_losing = compute_allocator_fitness(
            daily_pnls=[-1000.0] * 30,
            sharpe_ratio=-1.2,
            max_drawdown_pct=0.60,
            max_lose_streak=20
        )
        self.assertLess(fit_losing, -30000.0)


if __name__ == "__main__":
    unittest.main()
