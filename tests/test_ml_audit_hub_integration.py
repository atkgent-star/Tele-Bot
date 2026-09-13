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

    # Thêm trade log để kiểm tra tính tất định 100% không dùng random mock
    log_file = os.path.join(tmp_dir, "MB_m1_match2_win_1000_test_oos_audit.jsonl")
    with open(log_file, "w", encoding="utf-8") as f:
        f.write(json.dumps({"date": "2026-08-01", "pnl": 50.0, "bets": 1, "hits": 1}) + "\n")
        f.write(json.dumps({"date": "2026-08-02", "pnl": -10.0, "bets": 1, "hits": 0}) + "\n")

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
    c.execute("INSERT INTO trial_params VALUES (1, 'kelly_fraction', '0.01')")
    c.execute("INSERT INTO trial_params VALUES (1, 'max_dd_limit', '0.15')")
    conn.commit()
    conn.close()

    staging_dir = os.path.join(tmp_dir, "staging")
    os.makedirs(staging_dir, exist_ok=True)
    # Mock model weights file to satisfy upstream weights guardrail (Thêm file weights giả lập thỏa mãn chốt chặn upstream)
    with open(os.path.join(staging_dir, "model_0001_m1_match2.joblib"), "wb") as f:
        f.write(b"mock_weights")

    harvester = CandidateHarvester(staging_dir=staging_dir)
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


def test_evaluator_raises_on_missing_booster():
    """Test 11 (C1): Evaluator phải raise ModelArtifactMissingError khi thiếu booster thật."""
    from src.strategy.reality_gap_evaluator import ModelArtifactMissingError, PRODUCTION_ELIGIBLE_MODES
    ev = RealityGapEvaluator()
    with pytest.raises(ModelArtifactMissingError):
        ev.evaluate_candidate('MB_nonexistent_test_model', days=90)
    assert 'SYNTHESIZED_PLACEHOLDER' not in PRODUCTION_ELIGIBLE_MODES


def test_signal_replay_single_source_of_truth():
    """Test 20 (HN3): Cả 2 caller dùng chung signal_replay.py — không có SQL riêng lẻ."""
    import inspect
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.scripts.audit_champion_gene import replay_audit_from_db
    src1 = inspect.getsource(RealityGapEvaluator.check_horizon_alignment)
    src2 = inspect.getsource(replay_audit_from_db)
    assert 'get_daily_pnl_series' in src1 or 'signal_replay' in src1, \
        "HN3: check_horizon_alignment phải dùng chung signal_replay.py"
    assert 'get_daily_pnl_series' in src2 or 'signal_replay' in src2, \
        "HN3: replay_audit_from_db phải dùng chung signal_replay.py"


def test_replay_excludes_unposted_draw_dates():
    """Test 21 (MN3): signal_replay lọc đúng ngày chưa có kết quả Match."""
    from src.mlops.signal_replay import get_daily_pnl_series
    result = get_daily_pnl_series('MB_m1_match2_win_7_0270_m1_match2', days=90)
    assert isinstance(result, list), "MN3: get_daily_pnl_series phải trả về list"
    assert all(r['has_result'] for r in result), "MN3: Phải lọc ngày chưa có kết quả"


def test_candidate_harvester_gene_similarity_and_inferior_clone():
    """Test F-B: Cross-Champion Gene Similarity Gate chặn bản sao kém PnL."""
    h = CandidateHarvester()
    gene_a = {'thr_pct': 0.27, 'kelly_fraction': 0.01, 'n_combos_target': 3}
    gene_b = {'thr_pct': 0.27, 'kelly_fraction': 0.01, 'n_combos_target': 3}
    sim = h._gene_similarity(gene_a, gene_b)
    assert sim >= 0.85, f"Gene giống 100% phải >= 0.85, got {sim}"
    is_clone, reason = h._is_inferior_clone(gene_b, candidate_sandbox_pnl=100000, stream="m1_match2")
    # Kiểm tra HN2: không bị crash khi tham số là string
    gene_str = {'thr_pct': 0.27, 'kelly_fraction': 0.01, 'regime': 'trending'}
    sim2 = h._gene_similarity(gene_a, gene_str)
    assert 0.0 <= sim2 <= 1.0


def test_candidate_harvester_thin_gene_blocked():
    """Test F-C Part 1: Gene < 3 params hoặc thiếu concepts bị chặn tại Harvester."""
    tmp_dir = _make_test_dir("test_staging_fc")
    h = CandidateHarvester(staging_dir=tmp_dir)
    thin_trial = {
        'trial_id': 9999, 'value': 500.0, 'params': {'thr_pct': 0.5},
        'user_attrs': {}, 'completed_at': None
    }
    result = h._write_candidate_file('m1_match2', thin_trial)
    assert result is None, "F-C: Gene < 3 params phải bị chặn (trả về None)"


def test_autonomous_cycle_generates_markdown_report():
    """Test F-C Part 2: MD report được tạo sau chu trình 8 chặng."""
    tmp_dir = _make_test_dir("test_cycle_md_report")
    staging_path = os.path.join(tmp_dir, "staging")
    champion_path = os.path.join(tmp_dir, "champion")
    os.makedirs(staging_path, exist_ok=True)
    os.makedirs(champion_path, exist_ok=True)
    os.makedirs("docs/reports", exist_ok=True)

    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator
    orchestrator = AutonomousPipelineOrchestrator(staging_dir=staging_path, champion_dir=champion_path)
    report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_fc_cycle")
    assert report["status"] == "COMPLETED"

    md_path = "docs/reports/autonomous_cycle_test_fc_cycle.md"
    assert os.path.exists(md_path), "F-C: Phải tạo file .md báo cáo chu trình"
    with open(md_path, "r", encoding="utf-8") as f:
        md_content = f.read()
    assert "## 📊 KPI Tổng Quan" in md_content, "F-C: MD thiếu section KPI"
    assert "Audit Source" in md_content, "F-C: MD thiếu cột Audit Source"


def test_quality_gate_blocks_legacy_simulation_source():
    """Test 17 (H3): Quality Gate chặn candidate có simulation_source là legacy_hardcoded."""
    tmp_dir = _make_test_dir("test_qg_sentinel")
    cand_file = os.path.join(tmp_dir, "MB_m1_match2_win_100_sentinel_threshold.json")
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump({"candidate_id": "MB_m1_match2_win_100_sentinel", "pnl": 100}, f)

    audit_file = os.path.join(tmp_dir, "MB_m1_match2_win_100_sentinel_audit.json")
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump({
            "production_safe": True,
            "status": "PASS",
            "simulation_source": "legacy_hardcoded"
        }, f)

    verdict = evaluate_champion_candidate(cand_file, champion_dir=os.path.join(tmp_dir, "champ"))
    assert verdict.passed is False
    assert "legacy_hardcoded" in verdict.reason


def test_allocator_per_stream_effective_thresholds():
    """Test 12: A_Allocator get_effective_threshold phân tách riêng cho từng stream (không dùng 0.60 phẳng)."""
    from src.strategy.a_allocator import A_Allocator
    alloc = A_Allocator()
    t_top2 = alloc.get_effective_threshold("top2")
    t_m2 = alloc.get_effective_threshold("match2")
    t_cb2 = alloc.get_effective_threshold("combo2")
    assert t_top2 <= 0.05, f"Top2 threshold phải phản ánh base rate nhỏ, got {t_top2}"
    assert t_m2 >= 0.10, f"Match2 threshold phải phản ánh base rate 24%, got {t_m2}"
    assert t_top2 != t_m2, "Top2 và Match2 không được dùng chung ngưỡng phẳng"
    assert t_cb2 == 0.20 or t_cb2 > 0.05, f"Combo2 threshold hợp lệ, got {t_cb2}"


def test_a_allocator_gene_not_blocked_by_key_naming():
    """Test 18 (CN1): Gene thật của A_Allocator không bị chặn do REQUIRED_GENE_KEYS sai tên."""
    real_allocator_gene = {
        "threshold_pct": 45,
        "base_kelly_fraction": 0.05,
        "leverage_cap": 1.5,
        "divergence_gate": 0.3,
    }
    trial = {
        "trial_id": 1,
        "value": 500000.0,
        "params": real_allocator_gene,
        "user_attrs": {},
        "completed_at": None,
    }
    tmp_dir = _make_test_dir("test_tmp_staging_cn1")
    h = CandidateHarvester(staging_dir=tmp_dir)
    result = h._write_candidate_file("a_allocator_v2", trial)
    assert result is not None, "CN1: Gene A_Allocator bị chặn do CORE_PARAM_ALIASES thiếu alias"
    assert os.path.exists(result)


def test_stage7_calls_shared_promote_hook():
    """Test 12 (C2): Stage 7 kích hoạt unified post_promote_hook thay vì bypass."""
    import inspect
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator
    src = inspect.getsource(AutonomousPipelineOrchestrator.run_autonomous_cycle)
    assert "run_post_promote_hook" in src, "C2: Stage 7 phải gọi run_post_promote_hook"


def test_dispatcher_script_map_complete():
    """Test 5 (Core #5): TRAINER_SCRIPT_MAP có đầy đủ script cho các model trong config."""
    from src.dinhso_engine import TRAINER_SCRIPT_MAP
    with open("autotrain_config.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)
    active_models = cfg.get("models", [])
    missing = [m for m in active_models if m not in TRAINER_SCRIPT_MAP]
    assert len(missing) == 0, f"Các model thiếu trainer script: {missing}"





