"""
test_audit_champion_gene.py
===========================
Unit tests for Champion Gene & Financial Metrics Auditor (audit_champion_gene.py v2.0).
"""

import os
import json
import unittest
from pathlib import Path

from src.scripts.audit_champion_gene import (
    parse_model_name,
    get_payout,
    evaluate_gene_sandbox,
    audit_one_champion
)


class TestAuditChampionGene(unittest.TestCase):

    def test_parse_model_name(self):
        info1 = parse_model_name("MB_m1_combo2_win_14637_38601d8b")
        self.assertEqual(info1["region"], "MB")
        self.assertEqual(info1["module"], "m1")
        self.assertEqual(info1["stream"], "combo2")

        info2 = parse_model_name("MT_m2_match2_win_-11814")
        self.assertEqual(info2["region"], "MT")
        self.assertEqual(info2["module"], "m2")
        self.assertEqual(info2["stream"], "match2")

    def test_get_payout(self):
        # Match2: 115K an 400K
        cost_m2, win_m2 = get_payout("MB", "match2")
        self.assertEqual(cost_m2, 115.0)
        self.assertEqual(win_m2, 400.0)

        # Combo2: 50K an 500K
        cost_cb2, win_cb2 = get_payout("MB", "combo2")
        self.assertEqual(cost_cb2, 50.0)
        self.assertEqual(win_cb2, 500.0)

    def test_evaluate_gene_sandbox_8_metrics(self):
        # 10 days of trades: 5 win days, 5 loss days
        daily_results = {}
        for i in range(10):
            daily_results[f"2026-01-{i+1:02d}"] = {
                "bets": 2,
                "hits": 1 if i % 2 == 0 else 0,
                "pnl": 50.0 if i % 2 == 0 else -46.0,
                "hit_counts": [1 if i % 2 == 0 else 0, 0]
            }

        gene = {
            "kelly_fraction": 0.05,
            "max_dd_limit": 0.5,
            "max_l_streak_limit": 10
        }

        res = evaluate_gene_sandbox(daily_results, gene, stream="match2", win_payout=80.0, cost=23.0)
        
        # Verify 8 metrics exist and are calculated
        self.assertIn("pnl", res)
        self.assertIn("win_rate", res)
        self.assertIn("n_trades", res)
        self.assertIn("max_drawdown_vnd", res)
        self.assertIn("required_capital", res)
        self.assertIn("actual_invested_capital", res)
        self.assertIn("roi_on_invested_pct", res)
        self.assertIn("roi_on_required_capital_pct", res)
        self.assertEqual(res["n_trades"], 20)
        self.assertEqual(res["win_rate"], 25.0)

    def test_temporal_drift_detection(self):
        # 30 days: first 15 days 100% win, last 15 days 0% win -> severe drift
        daily_results = {}
        for i in range(30):
            is_first_half = i < 15
            daily_results[f"2026-01-{i+1:02d}"] = {
                "bets": 2,
                "hits": 2 if is_first_half else 0,
                "pnl": 100.0 if is_first_half else -46.0,
                "hit_counts": [1 if is_first_half else 0, 1 if is_first_half else 0]
            }

        gene = {"kelly_fraction": 0.02, "max_dd_limit": 1.0, "max_l_streak_limit": 50}
        res = evaluate_gene_sandbox(daily_results, gene, stream="match2", win_payout=80.0, cost=23.0)
        
        temp_analysis = res["temporal_analysis"]
        self.assertTrue(temp_analysis["drift_detected"])
        self.assertGreater(temp_analysis["first_half_wr"], temp_analysis["second_half_wr"])
        self.assertEqual(temp_analysis["second_half_wr"], 0.0)

    def test_combo2_pair_bet_mode(self):
        # 5 days, 5 pair bets each day, cost=50, payout=500
        daily_results = {
            "2026-08-01": {"bets": 5, "hits": 1, "pnl": 250.0, "hit_counts": [1, 0, 0, 0, 0]},
            "2026-08-02": {"bets": 5, "hits": 0, "pnl": -250.0, "hit_counts": [0, 0, 0, 0, 0]},
            "2026-08-03": {"bets": 5, "hits": 2, "pnl": 750.0, "hit_counts": [1, 1, 0, 0, 0]},
            "2026-08-04": {"bets": 5, "hits": 0, "pnl": -250.0, "hit_counts": [0, 0, 0, 0, 0]},
            "2026-08-05": {"bets": 5, "hits": 0, "pnl": -250.0, "hit_counts": [0, 0, 0, 0, 0]},
        }
        gene = {"kelly_fraction": 0.0}

        # Pair-bet mode (ONCE_PER_DAY): 25 bets * 50k = 1,250k; 3 hits * 500k = 1,500k -> PnL = +250k (+250,000đ)
        res_pair = evaluate_gene_sandbox(daily_results, gene, stream="combo2",
                                         win_payout=500.0, cost=50.0, is_pair_bet_mode=True)
        self.assertEqual(res_pair["pnl"], 250000.0)
        self.assertEqual(res_pair["n_trades"], 25)
        self.assertEqual(res_pair["win_rate"], 12.0)
        self.assertEqual(res_pair["actual_invested_capital"], 1250000.0)

        # Legacy mode: C(5, 2) = 10 combos per day -> 50 combos * 50k = 2,500k wagered -> PnL is negative
        res_legacy = evaluate_gene_sandbox(daily_results, gene, stream="combo2",
                                           win_payout=500.0, cost=50.0, is_pair_bet_mode=False)
        self.assertLess(res_legacy["pnl"], 0.0)
        self.assertEqual(res_legacy["n_trades"], 25)


if __name__ == "__main__":
    unittest.main()

