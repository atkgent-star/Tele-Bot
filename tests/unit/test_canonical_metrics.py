# -*- coding: utf-8 -*-
"""
test_canonical_metrics.py — Unit Tests for Canonical 8 Financial Metrics (T1.5 / AC-03)
========================================================================================
Test-Driven Development (Red -> Green -> Refactor):
1. Ledger tính tay chuẩn xác từng cent
2. Zero trade handling
3. Ngày hòa / lỗ (Negative PnL, Drawdown)
4. Combo2 once-per-day aggregation
5. Bắt buộc báo lỗi khi thiếu field (không default cost=1000 hay pnl=0)
6. Tính toán chênh lệch (Deltas) giữa Lab và Sandbox
"""

import pytest
from src.mlops.canonical_metrics import (
    CanonicalFinancialMetrics,
    compute_canonical_metrics,
    compute_metric_deltas,
    IncompleteLedgerError,
    UnitMismatchError,
)


def test_hand_calculated_ledger():
    """Kiểm tra ledger tính tay 3 lệnh: 2 thắng, 1 thua."""
    tickets = [
        {"date": "2026-03-01", "cost_vnd": 100_000.0, "payout_vnd": 400_000.0, "pnl_vnd": 300_000.0, "hit": True},
        {"date": "2026-03-02", "cost_vnd": 100_000.0, "payout_vnd": 0.0, "pnl_vnd": -100_000.0, "hit": False},
        {"date": "2026-03-03", "cost_vnd": 100_000.0, "payout_vnd": 400_000.0, "pnl_vnd": 300_000.0, "hit": True},
    ]

    metrics = compute_canonical_metrics(tickets, unit="VND")

    assert metrics.n_trades == 3
    assert metrics.win_rate_pct == pytest.approx(66.67, abs=0.01)
    assert metrics.net_pnl_vnd == pytest.approx(500_000.0)
    assert metrics.turnover_vnd == pytest.approx(300_000.0)
    assert metrics.max_drawdown_vnd == pytest.approx(100_000.0)
    # Required capital: max(100k * 1.2, 100k * 10, 1M) = 1_000_000 VND
    assert metrics.required_capital_vnd == pytest.approx(1_000_000.0)
    # ROI: (500k / 300k) * 100 = 166.67%
    assert metrics.turnover_roi_pct == pytest.approx(166.67, abs=0.01)
    # ROE: (500k / 1M) * 100 = 50.0%
    assert metrics.capital_roe_pct == pytest.approx(50.0, abs=0.01)


def test_zero_trades():
    """Zero trade: không có giao dịch thì các tỷ suất là 0, vốn tối thiểu được bảo toàn."""
    metrics = compute_canonical_metrics([], unit="VND")

    assert metrics.n_trades == 0
    assert metrics.net_pnl_vnd == 0.0
    assert metrics.win_rate_pct == 0.0
    assert metrics.max_drawdown_vnd == 0.0
    assert metrics.turnover_vnd == 0.0
    assert metrics.turnover_roi_pct == 0.0
    assert metrics.capital_roe_pct == 0.0
    assert metrics.required_capital_vnd >= 1_000_000.0


def test_loss_only():
    """Trường hợp toàn thua: PnL âm, Drawdown bằng tổng lỗ, ROE âm."""
    tickets = [
        {"date": "2026-03-01", "cost_vnd": 50_000.0, "payout_vnd": 0.0, "pnl_vnd": -50_000.0, "hit": False},
        {"date": "2026-03-02", "cost_vnd": 50_000.0, "payout_vnd": 0.0, "pnl_vnd": -50_000.0, "hit": False},
    ]

    metrics = compute_canonical_metrics(tickets, unit="VND")

    assert metrics.n_trades == 2
    assert metrics.win_rate_pct == 0.0
    assert metrics.net_pnl_vnd == pytest.approx(-100_000.0)
    assert metrics.turnover_vnd == pytest.approx(100_000.0)
    assert metrics.max_drawdown_vnd == pytest.approx(100_000.0)
    assert metrics.turnover_roi_pct == pytest.approx(-100.0)
    assert metrics.capital_roe_pct < 0.0


def test_missing_field_raises_error():
    """Tuyệt đối không default cost=1000 hay pnl=0 khi thiếu trường dữ liệu."""
    tickets_missing_cost = [
        {"date": "2026-03-01", "pnl_vnd": 100_000.0, "hit": True}
    ]
    with pytest.raises(IncompleteLedgerError):
        compute_canonical_metrics(tickets_missing_cost, unit="VND")

    tickets_missing_pnl = [
        {"date": "2026-03-01", "cost_vnd": 100_000.0, "hit": True}
    ]
    with pytest.raises(IncompleteLedgerError):
        compute_canonical_metrics(tickets_missing_pnl, unit="VND")


def test_unit_mapping_kvnd():
    """Hỗ trợ chuyển đổi minh bạch từ kVND sang VND."""
    tickets_kvnd = [
        {"date": "2026-03-01", "cost_k": 50.0, "pnl_k": 450.0, "hit": True},
        {"date": "2026-03-02", "cost_k": 50.0, "pnl_k": -50.0, "hit": False},
    ]
    metrics = compute_canonical_metrics(tickets_kvnd, unit="kVND")

    assert metrics.net_pnl_vnd == pytest.approx(400_000.0)
    assert metrics.turnover_vnd == pytest.approx(100_000.0)


def test_compute_metric_deltas():
    """Kiểm tra tính toán độ lệch giữa Lab và Sandbox (AC-03)."""
    lab_metrics = {
        "win_rate": 60.0,
        "roi_pct": 20.0,
        "trades": 50,
    }
    sandbox = CanonicalFinancialMetrics(
        net_pnl_vnd=500_000.0,
        win_rate_pct=55.0,
        n_trades=45,
        max_drawdown_vnd=100_000.0,
        required_capital_vnd=1_000_000.0,
        turnover_vnd=2_500_000.0,
        turnover_roi_pct=20.0,
        capital_roe_pct=50.0,
    )

    deltas = compute_metric_deltas(lab_metrics, sandbox, is_combo=False)
    assert deltas["delta_win_rate_pct"] == pytest.approx(5.0)
    assert deltas["delta_roi_pct"] == pytest.approx(0.0)
    assert deltas["participation_drift_pct"] == pytest.approx(10.0)

    # Với Combo stream: delta_win_rate_pct luôn là 0.0 theo contract
    deltas_combo = compute_metric_deltas(lab_metrics, sandbox, is_combo=True)
    assert deltas_combo["delta_win_rate_pct"] == 0.0
