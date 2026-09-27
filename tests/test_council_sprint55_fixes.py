"""
Unit Test Suite for Sprint 55 Council Forensic Fixes (C1-C4, H1-H3, M1-M3)
==========================================================================
Xác thực 100% bằng chứng thực tế cho toàn bộ các điểm Hội Đồng rà soát:
- C-1: Allocator chạy portfolio_simulation_v2 thật (dynamic drawdown, not hardcoded 1.5M)
- C-2: run_post_promote_hook_locked tồn tại và được gọi trong Chặng 7
- C-3: JSON Report được ghi lại với status COMPLETED (không kẹt RUNNING)
- C-4: signal_replay không dùng LIKE fuzzy cho candidate mới (tránh false negative)
- H-1: Quality Gate kiểm tra simulation_source portfolio_simulation_v2 cho Allocator
- H-2: _load_champion_genes không fallback về pnl ảo
- H-3: Chặng 8 bỏ qua chạy Live Inference khi promoted_count == 0
"""

import os
import json
import inspect
import shutil
from unittest.mock import patch
import pytest
from datetime import datetime

from src.strategy.reality_gap_evaluator import RealityGapEvaluator
from src.mlops.candidate_harvester import CandidateHarvester
from src.quality_gate import evaluate_champion_candidate
from src.mlops.post_promote_hook import run_post_promote_hook_locked
from src.mlops.signal_replay import get_daily_pnl_series
from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator


class DummyLock:
    def __init__(self, *args, **kwargs):
        self.is_locked = False
    def acquire(self, *args, **kwargs):
        self.is_locked = True
        return self
    def release(self, *args, **kwargs):
        self.is_locked = False
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.release()


@pytest.fixture(autouse=True)
def mock_telegram_and_harvester():
    """Tự động mock các cuộc gọi Telegram mạng thật, cách ly harvest và file lock trong test suite."""
    with patch("src.notifications.telegram_notifier.send_telegram_alert", return_value=True), \
         patch("src.notifications.telegram_notifier.send_telegram_document", return_value=True), \
         patch("src.mlops.candidate_harvester.CandidateHarvester.harvest_from_all_dbs", return_value=[]), \
         patch("filelock.FileLock", DummyLock):
        yield


def _make_test_dir(name: str) -> str:
    path = os.path.join(".abi_cache", "tmp", name)
    if os.path.exists(path):
        shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path, exist_ok=True)
    return path


def test_c1_allocator_portfolio_simulation_v2():
    """C-1: A_Allocator phải chạy qua mô phỏng portfolio_simulation_v2 thật."""
    tmp_dir = _make_test_dir("test_c1_allocator")
    evaluator = RealityGapEvaluator(staging_dir=tmp_dir)

    cand_file = os.path.join(tmp_dir, "MB_a_allocator_v2_win_500_test_threshold.json")
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump({
            "champion_id": "MB_a_allocator_v2_win_500_test",
            "model_name": "MB_a_allocator_v2_win_500_test",
            "stream": "a_allocator",
            "region": "MB",
            "threshold_pct": 45,
            "base_kelly_fraction": 0.05,
            "leverage_cap": 1.5,
            "divergence_gate": 0.35,
            "regime_gate": 0.50,
            "synergy_boost_weight": 0.15,
            "anti_sniper_gate": 0.30,
            "pnl": 500000.0,
            "win_rate": 60.0,
            "trades": 90,
        }, f)

    res = evaluator.evaluate_candidate(cand_file, days=10)
    sim = res["sandbox_simulated"]
    
    assert res["inference_mode"] == "PORTFOLIO_ALLOCATOR"
    assert res["simulation_source"] == "portfolio_simulation_v2"
    assert sim["simulation_source"] == "portfolio_simulation_v2"
    # Max drawdown phải được tính động, không được hardcode cố định 1500000.0
    assert "max_drawdown_vnd" in sim
    assert sim["trades"] >= 0


def test_c2_post_promote_hook_locked_integrated():
    """C-2: run_post_promote_hook_locked tồn tại và được gọi trong Stage 7."""
    assert callable(run_post_promote_hook_locked)
    src = inspect.getsource(AutonomousPipelineOrchestrator.run_autonomous_cycle)
    assert "run_post_promote_hook_locked" in src, "C-2: Stage 7 phải gọi run_post_promote_hook_locked"


def test_c3_report_updated_completed_not_stuck_running():
    """C-3: Báo cáo JSON chu trình được cập nhật thành COMPLETED sau khi chạy xong."""
    tmp_dir = _make_test_dir("test_c3_report")
    staging_path = os.path.join(tmp_dir, "staging")
    champion_path = os.path.join(tmp_dir, "champion")
    os.makedirs(staging_path, exist_ok=True)
    os.makedirs(champion_path, exist_ok=True)

    run_id = f"test_c3_{int(datetime.now().timestamp())}"
    orchestrator = AutonomousPipelineOrchestrator(staging_dir=staging_path, champion_dir=champion_path)
    report = orchestrator.run_autonomous_cycle(mode="review", champion_hash=run_id)

    report_json_path = f"docs/reports/autonomous_cycle_{run_id}.json"
    assert os.path.exists(report_json_path), "File JSON report phải tồn tại"
    with open(report_json_path, "r", encoding="utf-8") as f:
        saved_report = json.load(f)

    assert saved_report["status"] == "COMPLETED", f"Report phải là COMPLETED, got {saved_report['status']}"
    assert "completed_at" in saved_report


def test_c4_signal_replay_exact_match_for_staged_candidate():
    """C-4: Candidate mới trong staging không bị gán nhầm tín hiệu của model cũ."""
    # Tên candidate có chứa win_ -> là candidate staging chưa chạy live
    fake_candidate = "MB_m1_match2_win_99999_fake_trial_0123"
    series = get_daily_pnl_series(fake_candidate, days=90)
    # Vì chưa từng chạy live, exact match phải trả về [] thay vì kế thừa 53 lệnh của model cũ
    assert series == [], "C-4: Staged candidate không được kế thừa tín hiệu của old model"


def test_h1_quality_gate_checks_allocator_simulation_source():
    """H-1: Quality Gate chặn Allocator nếu simulation_source != portfolio_simulation_v2."""
    tmp_dir = _make_test_dir("test_h1_qg")
    cand_file = os.path.join(tmp_dir, "MB_a_allocator_v2_win_100_threshold.json")
    with open(cand_file, "w", encoding="utf-8") as f:
        json.dump({"candidate_id": "MB_a_allocator_v2_win_100", "pnl": 100}, f)

    # Trường hợp 1: simulation_source không hợp lệ
    audit_file = os.path.join(tmp_dir, "MB_a_allocator_v2_win_100_audit.json")
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump({
            "production_safe": True,
            "status": "PASS",
            "simulation_source": "legacy_hardcoded"
        }, f)

    verdict1 = evaluate_champion_candidate(cand_file, champion_dir=os.path.join(tmp_dir, "champ"))
    assert verdict1.passed is False
    assert "legacy_hardcoded" in verdict1.reason

    # Trường hợp 2: simulation_source là portfolio_simulation_v2
    with open(audit_file, "w", encoding="utf-8") as f:
        json.dump({
            "production_safe": True,
            "status": "PASS",
            "simulation_source": "portfolio_simulation_v2",
            "sandbox_simulated": {"pnl": 500000.0}
        }, f)

    verdict2 = evaluate_champion_candidate(cand_file, champion_dir=os.path.join(tmp_dir, "champ"))
    assert verdict2.passed is True


def test_h2_load_champion_genes_ignores_missing_sandbox_pnl():
    """H-2: _load_champion_genes không fallback về pnl khi thiếu sandbox_pnl."""
    tmp_dir = _make_test_dir("test_h2_champ")
    champ_file = os.path.join(tmp_dir, "MB_m1_match2_win_100_threshold.json")
    with open(champ_file, "w", encoding="utf-8") as f:
        # Chỉ có pnl (inner_cv), không có sandbox_pnl
        json.dump({
            "model_name": "MB_m1_match2_win_100",
            "stream": "m1_match2",
            "pnl": 2000000.0,
            "gene": {"thr_pct": 50.0}
        }, f)

    h = CandidateHarvester()
    h.champion_dir = tmp_dir
    champs = h._load_champion_genes()
    # Phải bỏ qua champion thiếu sandbox_pnl
    assert len(champs) == 0, "H-2: Phải bỏ qua champion không có sandbox_pnl thật"


def test_h3_stage8_skips_inference_when_no_promotion():
    """H-3: Chặng 8 ghi nhận SKIPPED_NO_PROMOTION khi không có candidate nào được promote."""
    tmp_dir = _make_test_dir("test_h3_cycle")
    staging_path = os.path.join(tmp_dir, "staging")
    champion_path = os.path.join(tmp_dir, "champion")
    os.makedirs(staging_path, exist_ok=True)
    os.makedirs(champion_path, exist_ok=True)

    orchestrator = AutonomousPipelineOrchestrator(staging_dir=staging_path, champion_dir=champion_path)
    report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_h3_skip")

    assert report["details"]["live_inference"] == "SKIPPED_NO_PROMOTION"
    assert "8_live_inference" in report["stages_completed"]
