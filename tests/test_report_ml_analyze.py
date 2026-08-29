"""
test_report_ml_analyze.py
=========================
Unit tests for ML & WFO Deep Intelligence Engine (report_ml_analyze.py v2.0).
"""

import os
import json
import sqlite3
import shutil
import unittest
from pathlib import Path

from src.scripts.report_ml_analyze import (
    check_train_state,
    analyze_trainer_log,
    read_audit_check,
    parse_oos_jsonl_sample,
    compute_trade_quality_score,
    analyze_optuna_dbs,
    cross_compare_genes,
    generate_action_tags,
    load_all_champions_intelligence
)


class TestReportMLAnalyze(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = Path("e:/GrowMindset/Dinh so/.abi_cache/tmp/test_report_ml")
        if cls.td.exists():
            shutil.rmtree(cls.td, ignore_errors=True)
        cls.td.mkdir(parents=True, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        if cls.td.exists():
            shutil.rmtree(cls.td, ignore_errors=True)

    def test_check_train_state(self):
        # 1. Mock cloud state
        cloud_file = self.td / "cloud_job_state.json"
        with open(cloud_file, "w", encoding="utf-8") as f:
            json.dump({
                "status": "RUNNING",
                "master_job_id": "master_test_123",
                "shards": {
                    "shard_1": "COMPLETED",
                    "shard_2": "RUNNING",
                    "shard_3": "RUNNING"
                }
            }, f)

        # 2. Mock autotrain config
        autotrain_file = self.td / "autotrain_config.json"
        with open(autotrain_file, "w", encoding="utf-8") as f:
            json.dump({
                "full_train": {"enabled": True, "cpu_limit_pct": 60},
                "background_train": {"enabled": False},
                "models": ["m1_match2", "m2_combo2"]
            }, f)

        state = check_train_state(cloud_file=cloud_file, autotrain_file=autotrain_file)
        self.assertEqual(state["cloud"]["status"], "RUNNING")
        self.assertEqual(state["cloud"]["master_job_id"], "master_test_123")
        self.assertTrue("COMPLETED: 1" in state["cloud"]["shards_summary"])
        self.assertTrue(state["local"]["full_train"])
        self.assertEqual(state["local"]["cpu_limit"], 60)

    def test_analyze_trainer_log(self):
        log_file = self.td / "trainer_error.log"
        sample_log = (
            "2026-08-26 [INFO] BẮT ĐẦU MODEL: m1_match2 LÚC 2026-08-26\n"
            "2026-08-26 [WARNING] Hết Time Budget (480.0s)! Dừng sớm.\n"
            "2026-08-26 [WARNING] Không có Champion nào được promote. Tất cả gene đều thất bại ở Outer Gate.\n"
            "2026-08-26 [WARNING] [Swarm] Fold 1: Không có gene nào net_pnl > 0. Dùng best_gene làm fallback.\n"
        )
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(sample_log)

        log_res = analyze_trainer_log(log_path=log_file, max_lines=100)
        self.assertTrue(log_res["log_exists"])
        self.assertEqual(log_res["time_budget_timeouts"], 1)
        self.assertEqual(log_res["outer_gate_rejections"], 1)
        self.assertEqual(log_res["swarm_fallbacks"], 1)
        self.assertIn("m1_match2", log_res["recent_streams_run"])

    def test_read_audit_check(self):
        # 1. Unchecked threshold
        th_file = self.td / "MB_test_model_threshold.json"
        with open(th_file, "w", encoding="utf-8") as f:
            json.dump({"oos_pnl": 1000}, f)

        res_unchecked = read_audit_check(str(th_file))
        self.assertFalse(res_unchecked["has_audit"])
        self.assertEqual(res_unchecked["status"], "UNCHECKED")

        # 2. Checked audit FAIL
        audit_file = self.td / "MB_test_model_audit.json"
        with open(audit_file, "w", encoding="utf-8") as f:
            json.dump({
                "status": "FAIL",
                "diff_pct": {"pnl": 95.5},
                "audited": {"pnl": 50},
                "production_safe": False,
                "bug_patterns": ["PnL Diff > 50%"]
            }, f)

        res_fail = read_audit_check(str(th_file))
        self.assertTrue(res_fail["has_audit"])
        self.assertEqual(res_fail["status"], "FAIL")
        self.assertEqual(res_fail["pnl_diff_pct"], 95.5)
        self.assertFalse(res_fail["production_safe"])

    def test_parse_oos_jsonl_sample(self):
        th_file = self.td / "MB_test_oos_threshold.json"
        jsonl_file = self.td / "MB_test_oos_oos_audit.jsonl"
        with open(th_file, "w", encoding="utf-8") as f:
            json.dump({}, f)

        # Write 100 days of OOS trade logs
        with open(jsonl_file, "w", encoding="utf-8") as f:
            for i in range(100):
                pnl = 50.0 if i < 80 else -100.0
                f.write(json.dumps({"date": f"2026-01-{i:02d}", "pnl": pnl, "bets": 5, "hits": 2 if i < 80 else 0}) + "\n")

        res = parse_oos_jsonl_sample(str(th_file), sample_days=30)
        self.assertTrue(res["has_oos_log"])
        self.assertEqual(res["sample_days"], 30)
        self.assertTrue(res["regime_decay_warning"])
        self.assertLess(res["recent_pnl"], 0)

    def test_compute_trade_quality_score(self):
        eq_data = [
            {"cumulative_pnl": 100.0, "cumulative_cost": 23.0},
            {"cumulative_pnl": 200.0, "cumulative_cost": 46.0},
            {"cumulative_pnl": 150.0, "cumulative_cost": 69.0},
            {"cumulative_pnl": 300.0, "cumulative_cost": 92.0},
            {"cumulative_pnl": 250.0, "cumulative_cost": 115.0},
            {"cumulative_pnl": 400.0, "cumulative_cost": 138.0}
        ]
        res = compute_trade_quality_score(eq_data, n_trades=10, oos_pnl=400.0)
        self.assertGreater(res["sharpe_ratio"], 0)
        self.assertGreater(res["profit_factor"], 1.0)
        self.assertEqual(res["max_drawdown_vnd"], 50.0)

    def test_analyze_optuna_dbs(self):
        db_path = self.td / "optuna_wfo_test_match2.db"
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE trials (trial_id INTEGER PRIMARY KEY, state INTEGER)")
        cursor.execute("CREATE TABLE trial_values (trial_id INTEGER, value REAL)")

        for i in range(1, 60):
            cursor.execute("INSERT INTO trials VALUES (?, ?)", (i, 1 if i % 2 == 0 else 2))
            cursor.execute("INSERT INTO trial_values VALUES (?, ?)", (i, float(i * 10)))

        conn.commit()
        conn.close()

        res = analyze_optuna_dbs(models_dir=self.td)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["total_trials"], 59)
        self.assertEqual(res[0]["best_value"], 590.0)
        self.assertTrue(res[0]["converged"])

    def test_cross_compare_genes(self):
        champions = [
            {
                "name": "MB_m1_match2_win_100",
                "gene": {"thr_pct": 95, "kelly_fraction": 0.05, "max_depth": 3, "lr": 0.03}
            },
            {
                "name": "MB_m2_match2_win_200",
                "gene": {"thr_pct": 97, "kelly_fraction": 0.03, "max_depth": 4, "lr": 0.02}
            }
        ]
        summary = cross_compare_genes(champions)
        self.assertIn("match2", summary)
        self.assertEqual(summary["match2"]["model_count"], 2)
        self.assertEqual(summary["match2"]["avg_thr_pct"], 96.0)
        self.assertEqual(summary["match2"]["avg_kelly"], 0.04)

    def test_generate_action_tags(self):
        champ_fail = {
            "name": "MB_fail_model",
            "oos_pnl": 50000,
            "audit": {"status": "FAIL"},
            "oos_sample": {},
            "gene": {}
        }
        tags_fail = generate_action_tags(champ_fail)
        self.assertIn("🔴 ACTION_QUARANTINE_AUDIT_FAIL", tags_fail)

        champ_pass = {
            "name": "MB_pass_model",
            "oos_pnl": 50000,
            "wfo_certified": True,
            "audit": {"status": "PASS"},
            "oos_sample": {"regime_decay_warning": False},
            "gene": {"thr_pct": 85, "kelly_fraction": 0.05}
        }
        tags_pass = generate_action_tags(champ_pass)
        self.assertIn("🟢 ACTION_PRODUCTION_CERTIFIED", tags_pass)


if __name__ == "__main__":
    unittest.main()
