# -*- coding: utf-8 -*-
"""
Unit tests for portfolio_auditor.py (Sprint 59 Phase 3)
"""

import json
import pathlib
import pytest

from src.strategy.portfolio.portfolio_auditor import (
    PortfolioAuditor, compute_deflated_sharpe_ratio
)

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_compute_deflated_sharpe_ratio():
    """Kiểm tra tính toán Deflated Sharpe Ratio (Bailey & López de Prado)."""
    # Trường hợp Sharpe cao, mẫu lớn -> DSR tiến gần 1.0
    dsr_high = compute_deflated_sharpe_ratio(sr=3.5, t_observations=90, n_trials=8)
    assert dsr_high >= 0.95

    # Trường hợp Sharpe thấp -> DSR thấp
    dsr_low = compute_deflated_sharpe_ratio(sr=0.2, t_observations=90, n_trials=8)
    assert dsr_low < 0.50

    # Trường hợp mẫu nhỏ
    assert compute_deflated_sharpe_ratio(sr=1.0, t_observations=1, n_trials=8) == 0.0


def test_portfolio_auditor_full_run_x7():
    """Kiểm tra toàn bộ 8 chặng kiểm toán trên PF_MB_x7."""
    auditor = PortfolioAuditor(root_dir=ROOT)
    res = auditor.audit_portfolio("PF_MB_x7", n_trials=8)

    assert res["portfolio_id"] == "PF_MB_x7"
    assert res["verdict"] == "PROMOTED"
    assert res["production_safe"] is True
    assert all(r == "COMPONENT_SHADOW_ONLY" for r in res["reason_codes"])

    # Chặng 1 Harvest
    assert res["stages"]["harvest"]["status"] == "PASS"

    # Chặng 2 Staging
    assert res["stages"]["staging"]["status"] == "PASS"

    # Chặng 3 Reality Gap
    assert res["stages"]["reality_gap"]["status"] == "PASS"
    assert res["metrics"]["oos_90d"]["net_pnl"] > 0

    # Chặng 5 Sensitivity & Benchmark
    assert res["stages"]["sensitivity"]["pass"] is True
    assert res["stages"]["sensitivity"]["pass_ratio"] >= 0.70
    assert res["stages"]["benchmark"]["pass"] is True

    # Chặng 7 DSR Gate
    assert res["stages"]["dsr_gate"]["pass"] is True
    assert res["stages"]["dsr_gate"]["dsr"] >= 0.95


def test_portfolio_auditor_full_run_x2_and_pa3():
    """Kiểm tra kiểm toán thành công cho PF_MB_x2 và PF_MB_pa3."""
    auditor = PortfolioAuditor(root_dir=ROOT)

    res_x2 = auditor.audit_portfolio("PF_MB_x2", n_trials=8)
    assert res_x2["verdict"] == "PROMOTED"
    assert res_x2["production_safe"] is True

    res_pa3 = auditor.audit_portfolio("PF_MB_pa3", n_trials=8)
    assert res_pa3["verdict"] == "PROMOTED"
    assert res_pa3["production_safe"] is True


def test_find_latest_oos_audit_dynamic():
    """Kiểm tra tìm kiếm OOS audit tự động không bị hardcode theo tên cũ."""
    auditor = PortfolioAuditor(root_dir=ROOT)
    p_m1 = auditor._find_latest_oos_audit("m1_combo2")
    p_m2 = auditor._find_latest_oos_audit("m2_combo2")
    p_m3 = auditor._find_latest_oos_audit("m3_combo2")

    assert p_m1 is not None and p_m1.exists()
    assert p_m2 is not None and p_m2.exists()
    assert p_m3 is not None and p_m3.exists()


def test_sensitivity_grid_closure_independent_values():
    """Kiểm tra sensitivity grid 27 cells có PnL khác nhau, không bị trùng do closure bug."""
    auditor = PortfolioAuditor(root_dir=ROOT)
    res = auditor.audit_portfolio("PF_MB_x7", n_trials=8)
    cells = res["stages"]["sensitivity"]["cells"]
    assert len(cells) == 27
    
    # Kiểm tra các cấu hình khác nhau cho ra PnL không bị trùng lặp 100%
    pnls = [c["net_pnl"] for c in cells]
    unique_pnls = set(pnls)
    assert len(unique_pnls) > 5, "Closure bug phát hiện: Các ô trong lưới có PnL bị sao chép nhau!"

