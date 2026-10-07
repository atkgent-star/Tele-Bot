# -*- coding: utf-8 -*-
"""
Tests for P0.4: Read Path Unification and ONCE_PER_DAY Combo Settlement (Q1).
"""

import json
import pytest
from unittest.mock import patch, MagicMock

from src.strategy.reality_gap_evaluator import RealityGapEvaluator


def test_reality_gap_evaluator_uses_prize_contract_no_fake_tokens():
    """Kiểm tra: RealityGapEvaluator sử dụng PrizeContract, token phụ '9' không bị biến thành '09'."""
    evaluator = RealityGapEvaluator()

    mock_db_rows = [
        {
            "date": "2026-09-23",
            "special_prize": "76406",
            "first_prize": "15822",
            "all_prizes": json.dumps({
                "DB": ["76406", "0", "3", "9"],  # Dính token rác 0, 3, 9
                "G1": ["15822"],
                "G7": ["15", "74", "83", "45"]   # G7 KHÔNG có 09
            })
        }
    ]

    with patch.object(evaluator, "load_real_draws", return_value=mock_db_rows):
        recent_draws = evaluator._load_draws_for_inference(region="MB", days=1)
        assert len(recent_draws) == 1
        day_numbers = recent_draws[0]["numbers"]

        # '06' từ DB phải có
        assert "06" in day_numbers
        # '09' KHÔNG được xuất hiện từ token rác '9'
        assert "09" not in day_numbers


def test_base_stream_trainer_once_per_day_settlement_no_multi_hit():
    """Kiểm tra Q1: BaseStreamTrainer tính đúng 1 payout/cặp/ngày, bất kể số lần xuất hiện (xóa min(hit_counts))."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    # Tạo mock trainer cho stream combo2
    class DummyComboTrainer(BaseStreamTrainer):
        def __init__(self):
            self.stream_name = "m1_combo2"
            self.module_name = "MB"
            self._target_column = "combo_2_hits"

        def _evaluate_gene(self, gene, X, y):
            pass

        def train_fold(self, *args, **kwargs):
            pass

    trainer = DummyComboTrainer()

    # Giả sử 1 ngày Allocate 1 cặp (bets=2), 2 số đều nổ (số A nổ 2 nháy, số B nổ 3 nháy)
    daily_results = {
        "2026-09-23": {
            "bets": 2,
            "hits": 2,
            "hit_counts": [2, 3],  # 2 số, mỗi số nhiều nháy
        }
    }

    # payout = 500, cost = 50
    # Theo ONCE_PER_DAY: 1 cặp thắng -> raw_pnl = 1 * 500 - 1 * 50 = +450
    # Nếu còn nhánh cũ min(2,3) = 2 -> raw_pnl = 2 * 500 - 1 * 50 = +950 (SAI)
    eval_res = trainer._evaluate_gene_on_daily_results(
        daily_results=daily_results,
        params={"kelly_fraction": 0.0, "max_dd_limit": 0.5, "max_l_streak": 20, "dd_penalty_mult": 0.0},
        win_payout=500.0,
        cost=50.0
    )

    assert eval_res["net_pnl"] == 450.0, f"Expected 450.0 (ONCE_PER_DAY), got {eval_res['net_pnl']}"


def test_legacy_gene_without_settlement_version_backward_compat():
    """Kiểm tra: Gene cũ không có settlement_version vẫn chạy an toàn với ONCE_PER_DAY."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    class DummyComboTrainer(BaseStreamTrainer):
        def __init__(self):
            self.stream_name = "m2_combo2"
            self.module_name = "MB"
            self._target_column = "combo_2_hits"
        def _evaluate_gene(self, gene, X, y): pass
        def train_fold(self, *args, **kwargs): pass

    trainer = DummyComboTrainer()
    # Gene cũ không có key settlement_version
    legacy_gene = {"thr_pct": 50, "kelly_fraction": 0.05}

    daily_results = {
        "2026-09-23": {
            "bets": 2,
            "hits": 2,
            "hit_counts": [1, 1],
        }
    }

    res = trainer._evaluate_gene_on_daily_results(
        daily_results=daily_results,
        params=legacy_gene,
        win_payout=500.0,
        cost=50.0
    )
    assert res is not None
    assert "net_pnl" in res
