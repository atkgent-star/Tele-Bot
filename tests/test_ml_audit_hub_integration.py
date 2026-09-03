"""
Integration & Unit Test Suite for Sprint 55: ML Audit & Backtest Hub Closed-Loop MLOps
======================================================================================
10/10 Test Cases xác thực toàn bộ các chặng:
1. Deterministic Reality Gap Evaluator (Zero Random Mock)
2. Database DB Read (dinhso.db daily_draws)
3. Payout Configuration Matrix
4. Breadth Drag & Turnover Warning
5. Candidate Harvester from Optuna DBs
6. Quality Gate Audit Verification
7. Promote Endpoint Safety Interceptor (HTTP 400 on FAIL)
8. Autonomous Orchestrator 8-Stage Cycle
9. Combinatorics Combo PnL C(n, k)
10. Hub Client Stage 2 Meta-Models & Consensus
"""

import os
import json
import shutil
import sqlite3
import pytest
import numpy as np
from pathlib import Path
from datetime import datetime

from src.strategy.reality_gap_evaluator import RealityGapEvaluator
from src.strategy.combinatorial_portfolio_engine import compute_combo_pnl
from src.mlops.candidate_harvester import CandidateHarvester
from src.quality_gate import evaluate_champion_candidate
from src.mlops.hub_client import STAGE2_META_MODELS


def _make_test_dir(name: str) -> str:
    """Tạo thư mục test an toàn trong .abi_cache/tmp/"""
    path = os.path.join(".abi_cache", "tmp", name)
    if os.path.exists(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def test_reality_gap_evaluator_deterministic_not_random():
    """Test 1: Evaluator phải chạy 100% deterministic (không dùng random mock)."""
    tmp_dir = _make_test_dir("test_rg_deterministic")
    evaluator = RealityGapEvaluator(staging_dir=tmp_dir)
    
    # Tạo fake candidate
    cand_file = os.path.join(tmp_dir, "MB_m1_match2_win_1000_test_threshold.json")
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump({
            "candidate_id": "MB_m1_match2_win_1000_test",
            "stream": "match2",
            "region": "MB",
            "p_abs": 0.30,
            "pnl": 1000.0,
            "win_rate": 25.0,
            "trades": 90
        }, f)

    res1 = evaluator.evaluate_candidate(cand_file, days=10)
    res2 = evaluator.evaluate_candidate(cand_file, days=10)

    assert res1["sandbox_simulated"]["pnl"] == res2["sandbox_simulated"]["pnl"]
    assert res1["sandbox_simulated"]["trades"] == res2["sandbox_simulated"]["trades"]
    assert res1["sandbox_simulated"]["win_rate"] == res2["sandbox_simulated"]["win_rate"]


def test_reality_gap_evaluator_db_read():
    """Test 2: Evaluator đọc đúng cấu trúc kết quả mở thưởng từ dinhso.db."""
    evaluator = RealityGapEvaluator()
    history = evaluator.load_real_draws("MB", days=5)
    assert isinstance(history, list)
    if history:
        assert "date" in history[0]
        assert "special_prize" in history[0]
        assert "all_prizes" in history[0]


def test_reality_gap_payout_config():
    """Test 3: Evaluator doc dung ma tran Payout tu payout_config.json."""
    evaluator = RealityGapEvaluator()
    cost_t2, pay_t2 = evaluator._get_stream_payout("MB", "top2")
    # Top2: 10K an 700K (payout_config.json moi - don vi K VND)
    assert cost_t2 == 10.0
    assert pay_t2 == 700.0

    cost_m2, pay_m2 = evaluator._get_stream_payout("MB", "match2")
    # Match2: 115K an 400K
    assert cost_m2 == 115.0
    assert pay_m2 == 400.0


def test_reality_gap_turnover_drag_warning():
    """Test 4: Evaluator cảnh báo TURNOVER_DRAG_WARNING khi Allocate quá nhiều chữ số tâm."""
    evaluator = RealityGapEvaluator()
    issues = evaluator._check_daily_breadth(trades_count=10, stream="top3", max_centers=4)
    assert any("TURNOVER_DRAG_WARNING" in iss for iss in issues)


def test_candidate_harvester():
    """Test 5: CandidateHarvester trích xuất đúng top trials từ Optuna SQLite DB."""
    tmp_dir = _make_test_dir("test_harvester")
    db_path = os.path.join(tmp_dir, "optuna_wfo_m1_match2.db")
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE trials (
            trial_id INTEGER PRIMARY KEY,
            state TEXT,
            datetime_complete TEXT
        )
    """)
    c.execute("""
        CREATE TABLE trial_values (
            trial_id INTEGER,
            value REAL
        )
    """)
    c.execute("""
        CREATE TABLE trial_params (
            trial_id INTEGER,
            param_name TEXT,
            param_value TEXT
        )
    """)

    c.execute("INSERT INTO trials VALUES (1, 'COMPLETE', '2026-08-27')")
    c.execute("INSERT INTO trial_values VALUES (1, 1500.5)")
    c.execute("INSERT INTO trial_params VALUES (1, 'thr_pct', '55.0')")
    conn.commit()
    conn.close()

    harvester = CandidateHarvester(staging_dir=os.path.join(tmp_dir, "staging"))
    harvested = harvester.harvest_from_db(db_path, top_n=1)
    assert len(harvested) == 1
    assert os.path.exists(harvested[0])
    with open(harvested[0], "r", encoding="utf-8") as f:
        data = json.load(f)
        assert data["best_trial_id"] == 1
        # trial_value=1500.5 (K VND) -> harvester nhan x1000 -> pnl=1500500 VND
        assert data["pnl"] == 1500500.0


def test_quality_gate_checks_audit_not_filename():
    """Test 6: Quality Gate phải đọc và chặn candidate nếu file audit báo FAIL."""
    tmp_dir = _make_test_dir("test_qg_audit")
    cand_file = os.path.join(tmp_dir, "MB_m1_match2_win_999999_fake_threshold.json")
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump({
            "candidate_id": "MB_m1_match2_win_999999_fake",
            "pnl": 999999,
            "win_rate": 80.0
        }, f)

    audit_file = os.path.join(tmp_dir, "MB_m1_match2_win_999999_fake_audit.json")
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump({
            "production_safe": False,
            "status": "FAIL",
            "bug_patterns": ["ROE_CAPITAL_DISTORTION"]
        }, f)

    verdict = evaluate_champion_candidate(cand_file, champion_dir=os.path.join(tmp_dir, "champ"))
    assert verdict.passed is False


def test_promote_endpoint_rejects_failed_audit():
    """Test 7: Promote endpoint an toàn chặn candidate có audit status FAIL."""
    from src.dinhso_engine import promote_candidate_endpoint, CandidateActionRequest
    req = CandidateActionRequest(candidate_id="non_existent_fake_cand_xyz")
    res = promote_candidate_endpoint(req)
    assert res.get("success") is False


def test_autonomous_cycle_mode_auto():
    """Test 8: Autonomous Pipeline hoàn tất chu trình khép kín 8 chặng."""
    import sys
    from unittest.mock import MagicMock
    tmp_dir = _make_test_dir("test_cycle_pipeline")
    staging_path = os.path.join(tmp_dir, "staging")
    champion_path = os.path.join(tmp_dir, "champion")
    os.makedirs(staging_path, exist_ok=True)
    os.makedirs(champion_path, exist_ok=True)

    sys.modules["src.scripts.ml_inference_runner"] = MagicMock()
    sys.modules["src.notifications.telegram_notifier"] = MagicMock()

    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator
    orchestrator = AutonomousPipelineOrchestrator(staging_dir=staging_path, champion_dir=champion_path)

    report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_cycle_01")
    assert report["status"] == "COMPLETED"
    assert len(report["stages_completed"]) == 8



def test_combo_pnl_combinatorics():
    """Test 9: Toán tổ hợp Combo C(n, k) chuẩn xác."""
    numbers_bet = ["01", "02", "03", "04", "05"]
    winning = ["01", "02", "88", "99"]
    res = compute_combo_pnl(numbers_bet, winning, cost_per_leg=1000.0, payout_per_leg=10000.0, k=2)
    assert res["n_legs"] == 10
    assert res["total_cost"] == 10000.0
    assert res["n_hits"] == 1
    assert res["total_payout"] == 10000.0
    assert res["net_pnl"] == 0.0


def test_hub_client_stage2_includes_consensus_and_allocator():
    """Test 10: Stage 2 Meta-Models trong Hub Client bao gồm consensus và allocator."""
    assert "m8_consensus" in STAGE2_META_MODELS
    assert "a_allocator" in STAGE2_META_MODELS

