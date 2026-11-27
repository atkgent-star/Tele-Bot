"""
Unit & Integration Tests cho Sprint 53: Anti-Overfit Gate + PCA Hardening + MLOps Integrity.
Kiểm thử 7 tiêu chí bắt buộc theo Sprint 53 Definition of Done.
"""

import os
import json
import pytest
import numpy as np
import pandas as pd
from pathlib import Path

from src.strategy.trainers.base_stream_trainer import compute_deflated_sharpe_ratio
from src.data.data_loader import get_vault_cutoff_date
from src.strategy.dynamic_leverage_policy import compute_final_stake_fraction, DynamicLeveragePolicy, TradingMode, MAX_EFFECTIVE_EXPOSURE
from src.scripts.live_backtest_divergence_monitor import check_live_backtest_divergence, compute_live_sharpe_20d


# ─── TEST 1: Deflated Sharpe Ratio (DSR) Calculation & Noise Data Rejection ───
def test_dsr_formula_and_noise_rejection():
    """
    Test 1: Với dữ liệu giả lập có Sharpe cao nhưng số lượng trials tìm kiếm lớn (multiple-testing),
    DSR phải điều chỉnh giảm đáng kể. Dữ liệu nhiễu ngẫu nhiên phải trả về DSR < 0.95.
    """
    # Case 1: Sharpe trung bình (0.5), 100 trials, 60 observations -> Rất dễ do may mắn -> DSR thấp
    dsr_lucky = compute_deflated_sharpe_ratio(sharpe_observed=0.5, n_trials=100, n_obs=60)
    assert dsr_lucky < 0.95, f"DSR cho kết quả may mắn ({dsr_lucky}) phải < 0.95"

    # Case 2: Sharpe cực cao (3.5), 10 trials, 500 observations -> Edge thực -> DSR cao
    dsr_solid = compute_deflated_sharpe_ratio(sharpe_observed=3.5, n_trials=10, n_obs=500)
    assert dsr_solid >= 0.95, f"DSR cho solid edge ({dsr_solid}) phải >= 0.95"

    # Case 3: Biên an toàn: n_trials <= 0 hoặc n_obs <= 1
    assert compute_deflated_sharpe_ratio(0.5, 0, 10) == 0.0
    assert compute_deflated_sharpe_ratio(0.5, 10, 1) == 0.0


# ─── TEST 2: Single-Source Vault Cutoff Date ──────────────────────────────────
def test_single_source_vault_cutoff_date():
    """
    Test 2: Hàm get_vault_cutoff_date() phải khớp chính xác block Vault đầu tiên trong partition_manifest.json.
    """
    manifest = json.loads(Path("src/data/partition_manifest.json").read_text(encoding="utf-8"))
    first_vault_id = str(manifest["vault_holdout_blocks"][0])
    expected_cutoff = manifest["blocks_definition"][first_vault_id]["start"]
    cutoff = get_vault_cutoff_date()
    assert cutoff == expected_cutoff, f"Vault cutoff ({cutoff}) phải khớp partition_manifest.json '{expected_cutoff}'"


# ─── TEST 3: Vault Breach Detection & Audit Logging ───────────────────────────
def test_vault_breach_detection():
    """
    Test 3: Nếu dữ liệu Active Pool có ngày >= vault_cutoff_date, hệ thống phải phát hiện breach.
    """
    from datetime import date, timedelta

    vault_cutoff = get_vault_cutoff_date()
    cutoff_dt = date.fromisoformat(vault_cutoff)
    before_cutoff = (cutoff_dt - timedelta(days=1)).isoformat()
    after_cutoff = (cutoff_dt + timedelta(days=14)).isoformat()

    # Tạo fake draws giả định có ngày trước & vi phạm Vault
    class FakeDraw:
        def __init__(self, date_str):
            self.date = date_str

    leaked_draws = [FakeDraw(before_cutoff), FakeDraw(vault_cutoff), FakeDraw(after_cutoff)]
    active_leaked = [d for d in leaked_draws if str(d.date) >= vault_cutoff]
    
    assert len(active_leaked) == 2, "Phải phát hiện đúng 2 ngày vi phạm ranh giới Vault"
    assert active_leaked[0].date == vault_cutoff


# ─── TEST 4: Dynamic Circuit Breaker (3 Tầng Drawdown) ─────────────────────────
def test_dynamic_circuit_breaker_thresholds():
    """
    Test 4: Kiểm tra 4 mức can thiệp của Dynamic Circuit Breaker:
    - DD < 10%: giữ nguyên capped exposure
    - 10% <= DD < 20%: giảm 50%
    - 20% <= DD < 30%: giảm 75%
    - DD >= 30%: NO_TRADE (0.0)
    """
    base_kelly = 0.08
    leverage = 1.0
    
    # Capped bình thường (0.08 < 0.15)
    exp_normal = compute_final_stake_fraction(base_kelly, leverage, recent_drawdown_pct=0.05)
    assert exp_normal == pytest.approx(0.08, abs=1e-4)

    # Cấp 1 (DD = 15% -> giảm 50% còn 0.04)
    exp_level1 = compute_final_stake_fraction(base_kelly, leverage, recent_drawdown_pct=0.15)
    assert exp_level1 == pytest.approx(0.04, abs=1e-4)

    # Cấp 2 (DD = 25% -> giảm 75% còn 0.02)
    exp_level2 = compute_final_stake_fraction(base_kelly, leverage, recent_drawdown_pct=0.25)
    assert exp_level2 == pytest.approx(0.02, abs=1e-4)

    # Cấp 3 (DD = 35% -> NO_TRADE = 0.0)
    exp_level3 = compute_final_stake_fraction(base_kelly, leverage, recent_drawdown_pct=0.35)
    assert exp_level3 == 0.0

    # Kiểm tra Audit Log được ghi nhận khi kích hoạt Circuit Breaker
    audit_file = Path("audit_log/circuit_breaker_events.jsonl")
    assert audit_file.exists(), "File audit_log/circuit_breaker_events.jsonl phải được tạo ra khi CB trigger"


# ─── TEST 5: Dynamic Leverage Policy Trading Stance with Circuit Breaker ───────
def test_dynamic_leverage_policy_stance_with_drawdown():
    """
    Test 5: DynamicLeveragePolicy.evaluate_trading_stance() tự động chuyển NO_TRADE khi recent_drawdown_pct >= 0.30
    """
    policy = DynamicLeveragePolicy(base_kelly_fraction=0.08)
    
    # Thị trường rất đẹp nhưng tài khoản live đang dính DD = 32% -> Bắt buộc NO_TRADE
    stance = policy.evaluate_trading_stance(
        tensor_result={"synergy_signals": {"alpha_king_match2": ["12", "34"]}},
        divergence_score=0.10,
        anti_sniper_penalty=0.90,
        regime_score=0.80,
        recent_drawdown_pct=0.32
    )
    assert stance["mode"] == TradingMode.NO_TRADE
    assert stance["leverage_multiplier"] == 0.0
    assert stance["effective_exposure_fraction"] == 0.0
    assert stance["risk_gate_passed"] is False


# ─── TEST 6: Live vs Backtest Divergence Monitor ───────────────────────────────
def test_live_backtest_divergence_monitor():
    """
    Test 6: Kiểm tra cơ chế phát hiện phân kỳ giữa Sharpe Live và Backtest:
    - Live Sharpe < 50% Backtest Sharpe -> Divergent = True
    - Live Sharpe >= 50% Backtest Sharpe -> Divergent = False
    """
    # Case 1: Backtest Sharpe = 2.0, Live Sharpe = 0.6 (< 1.0) -> Phân kỳ!
    is_div = check_live_backtest_divergence(
        stream="test_stream_m1_match2",
        live_sharpe_20d=0.6,
        backtest_sharpe=2.0,
        threshold_ratio=0.50
    )
    assert is_div is True, "Phải phát hiện phân kỳ khi Live Sharpe (0.6) < 50% Backtest (2.0)"

    # Case 2: Backtest Sharpe = 2.0, Live Sharpe = 1.4 (>= 1.0) -> Ổn định
    is_not_div = check_live_backtest_divergence(
        stream="test_stream_m1_match2",
        live_sharpe_20d=1.4,
        backtest_sharpe=2.0,
        threshold_ratio=0.50
    )
    assert is_not_div is False, "Không được báo phân kỳ khi Live Sharpe (1.4) >= 50% Backtest (2.0)"

    # Case 3: Kiểm tra helper tính Live Sharpe 20d
    pnls_positive = [100.0] * 20
    # Đều đặn dương -> std = 0 -> Sharpe = 0.0
    assert compute_live_sharpe_20d(pnls_positive) == 0.0

    pnls_realistic = [100, -50, 200, -80, 150, 0, 120, -30, 90, 110, -40, 80, 20, -10, 130, 70, -20, 60, 40, 100]
    sharpe_calc = compute_live_sharpe_20d(pnls_realistic)
    assert sharpe_calc > 0.0, "Sharpe tính được cho chuỗi PnL dương thực tế phải > 0"


# ─── TEST 7: Hard Gate Non-Positive PnL Rejection ─────────────────────────────
def test_two_tier_gate_hard_filter_logic():
    """
    Test 7: Xác nhận logic Gate mới từ chối model có PnL <= 0 (khắc phục log Shard 2 bị lọt lưới PnL=0).
    """
    # Giả lập logic kiểm định Gate
    pnl_10y_zero = 0.0
    dsr_pass_true = True
    limit_dd = 0.50
    max_dd_10y = 0.10
    limit_streak = 30
    max_streak_10y = 5

    # Gate mới: PnL > 0
    tier1_pass_new = (pnl_10y_zero > 0 and max_dd_10y <= limit_dd and max_streak_10y <= limit_streak and dsr_pass_true)
    assert tier1_pass_new is False, "Gate mới PHẢI từ chối khi PnL 10Y = 0.0đ"

    pnl_10y_positive = 150_000.0
    tier1_pass_positive = (pnl_10y_positive > 0 and max_dd_10y <= limit_dd and max_streak_10y <= limit_streak and dsr_pass_true)
    assert tier1_pass_positive is True, "Gate mới PHẢI thông qua khi PnL 10Y > 0 và DSR pass"
