import unittest, os, json, tempfile, shutil
from pathlib import Path
from src.scripts.report_ml_analyze import (
    analyze_trainer_log,
    parse_oos_jsonl_sample,
    compute_trade_quality_score,
    generate_action_tags,
    check_train_state,
    cross_compare_genes
)

class TestMLAnalyzeUnitAndNegative(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    # 1. Negative Path: Non-existent or empty log file
    def test_log_missing_graceful(self):
        fake_log = os.path.join(self.tmp_dir, "non_existent.log")
        res = analyze_trainer_log(log_path=Path(fake_log), prefer_latest=False)
        self.assertFalse(res["log_exists"])
        self.assertEqual(res["total_analyzed_lines"], 0)
        self.assertEqual(res["time_budget_timeouts"], 0)
        self.assertIsNone(res["detected_timeout_seconds"])

    # 2. Dynamic Time Budget Extraction from log line
    def test_dynamic_timeout_parsing(self):
        log_file = os.path.join(self.tmp_dir, "trainer.log")
        with open(log_file, "w", encoding="utf-8") as f:
            f.write("2026-09-22 10:00:00 INFO [Worker 1] BẮT ĐẦU MODEL: m1_match2 LÚC 10:00\n")
            f.write("2026-09-22 14:00:00 WARNING ⏳ Đã hết Time Budget (39600.0s)! Ngắt WFO sớm để chốt Champion.\n")
            f.write("2026-09-22 14:00:01 WARNING Outer Gate thất bại: Không có Champion nào đạt chuẩn.\n")
            f.write("2026-09-22 14:00:02 INFO Swarm fallback sang gene an toàn.\n")

        res = analyze_trainer_log(log_path=Path(log_file), prefer_latest=False)
        self.assertTrue(res["log_exists"])
        self.assertEqual(res["time_budget_timeouts"], 1)
        self.assertEqual(res["detected_timeout_seconds"], 39600.0)
        self.assertEqual(res["outer_gate_rejections"], 1)
        self.assertEqual(res["swarm_fallbacks"], 1)
        self.assertIn("m1_match2", res["recent_streams_run"])

    # 3. Negative Path: OOS JSONL parse with corrupted lines, missing fields, or empty file
    def test_oos_jsonl_corrupted_and_empty(self):
        # Empty
        empty_jsonl = os.path.join(self.tmp_dir, "empty_oos_audit.jsonl")
        Path(empty_jsonl).touch()
        base_thresh = os.path.join(self.tmp_dir, "empty_threshold.json")
        res_empty = parse_oos_jsonl_sample(base_thresh)
        self.assertTrue(res_empty["has_oos_log"])
        self.assertEqual(res_empty["sample_days"], 0)
        self.assertEqual(res_empty["recent_trades"], 0)

        # Corrupted & mixed fields
        corrupt_jsonl = os.path.join(self.tmp_dir, "test_model_oos_audit.jsonl")
        with open(corrupt_jsonl, "w", encoding="utf-8") as f:
            f.write("{invalid json}\n")
            f.write('{"pnl": 100.0, "hit": 1, "bets": 2}\n')
            f.write('{"daily_pnl": -50.0, "hits": 0, "n_bets": 2}\n')
            f.write('{"random_garbage": 123}\n')

        res = parse_oos_jsonl_sample(os.path.join(self.tmp_dir, "test_model_threshold.json"))
        self.assertTrue(res["has_oos_log"])
        self.assertEqual(res["sample_days"], 4)
        self.assertEqual(res["recent_trades"], 4)
        self.assertEqual(res["recent_pnl"], 50.0)
        self.assertEqual(res["recent_win_rate"], 25.0)  # 1 hit / 4 bets = 25%

    # 4. Negative Path: Compute trade quality score with empty, NaN, or 1 data point
    def test_trade_quality_metrics_negative(self):
        # Empty eq data
        res_empty = compute_trade_quality_score([], n_trades=0, oos_pnl=0.0)
        self.assertEqual(res_empty["sharpe_ratio"], 0.0)
        self.assertEqual(res_empty["calmar_ratio"], 0.0)
        self.assertEqual(res_empty["profit_factor"], 0.0)

        # Single row eq data (variance requires > 5 data points)
        res_single = compute_trade_quality_score([{"cumulative_pnl": 100}], n_trades=1, oos_pnl=100.0)
        self.assertEqual(res_single["sharpe_ratio"], 0.0)

        # Multiple valid rows
        eq_data = [
            {"cumulative_pnl": 10},
            {"cumulative_pnl": 20},
            {"cumulative_pnl": 15},
            {"cumulative_pnl": 30},
            {"cumulative_pnl": 45},
            {"cumulative_pnl": 60}
        ]
        res_valid = compute_trade_quality_score(eq_data, n_trades=10, oos_pnl=60.0)
        self.assertGreater(res_valid["sharpe_ratio"], 0.0)
        self.assertEqual(res_valid["max_drawdown_vnd"], 5.0)

    # 5. Action tag generation logic
    def test_action_tags_rules(self):
        # Fail audit
        champ_fail = {
            "name": "test_fail",
            "audit": {"status": "FAIL"},
            "wfo_certified": True,
            "cpcv_certified": True,
            "gene": {},
            "oos_sample": {"regime_decay_warning": False}
        }
        tags = generate_action_tags(champ_fail)
        self.assertIn("🔴 ACTION_QUARANTINE_AUDIT_FAIL", tags)

        # Certified
        champ_pass = {
            "name": "test_pass",
            "oos_pnl": 50000.0,
            "audit": {"status": "PASS"},
            "wfo_certified": True,
            "cpcv_certified": True,
            "gene": {"thr_pct": 50},
            "oos_sample": {"regime_decay_warning": False}
        }
        tags = generate_action_tags(champ_pass)
        self.assertIn("🟢 ACTION_PRODUCTION_CERTIFIED", tags)

    # 6. Cross compare genes
    def test_cross_compare_genes_edge_case(self):
        champs = [
            {"name": "MB_m1_match2_test", "gene": {"thr_pct": 80, "kelly_fraction": 0.05, "max_depth": 4, "lr": 0.03}},
            {"name": "MB_m2_combo2_test", "gene": None},  # None gene handling
        ]
        summary = cross_compare_genes(champs)
        self.assertIn("match2", summary)
        self.assertEqual(summary["match2"]["model_count"], 1)
        self.assertEqual(summary["match2"]["avg_thr_pct"], 80.0)

if __name__ == "__main__":
    unittest.main()
