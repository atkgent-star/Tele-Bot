import os
import json
import pytest
import numpy as np

from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor

def test_cio_infer_breakeven():
    """Test 1: Tự động suy luận breakeven win-rate từ tỷ lệ thắng/thua thực tế."""
    advisor = CIOConfidenceAdvisor()
    # Payout: Thắng +70k, Thua -23k -> breakeven = 23 / (70 + 23) = 0.2473 (~24.7%)
    trades = [
        {"hit": True, "pnl": 70.0},
        {"hit": True, "pnl": 70.0},
        {"hit": False, "pnl": -23.0},
        {"hit": False, "pnl": -23.0},
    ]
    be = advisor._infer_breakeven(trades)
    expected = 23.0 / (70.0 + 23.0)
    assert np.isclose(be, expected, atol=1e-3)

def test_cio_compute_p_abs_insufficient_sample():
    """Test 2: Khi số lượng mẫu < min_sample_size -> Fallback an toàn p_abs = 1.0."""
    advisor = CIOConfidenceAdvisor()
    # Chỉ có 5 trades (< 30)
    mock_trades = [{"hit": True, "pnl": 70.0, "proba": 0.5, "allocated": True, "date": "2026-08-01"}] * 5
    
    # Mock load_oos_trades
    advisor._load_oos_trades = lambda stream, lookback: mock_trades
    
    res = advisor.compute_p_abs("m1_match2", min_sample_size=30)
    assert res["p_abs"] == 1.0
    assert res["method"] == "insufficient_sample_default_block"
    assert res["n_trades"] == 5

def test_cio_compute_p_abs_percentile_scan():
    """Test 3: Tìm đúng ngưỡng P_abs thấp nhất đạt Win Rate >= Breakeven."""
    advisor = CIOConfidenceAdvisor()
    
    # 50 trades thấp: prob in [0.10, 0.247], 0 hits -> win rate = 0%
    trades = []
    for i in range(50):
        p = 0.10 + i * 0.003
        trades.append({"hit": False, "pnl": -23.0, "proba": p, "allocated": True, "date": "2026-08-01"})
        
    # 50 trades cao: prob in [0.40, 0.89], 25 hits -> win rate = 50%
    for i in range(50):
        p = 0.40 + i * 0.01
        hit = (i % 2 == 0)
        trades.append({"hit": hit, "pnl": 70.0 if hit else -23.0, "proba": p, "allocated": True, "date": "2026-08-01"})

    advisor._load_oos_trades = lambda stream, lookback: trades

    # Tổng cộng: 25 hits / 100 trades = 25% overall win rate.
    # Breakeven = 48%. Chỉ khi lọc bỏ toàn bộ 50 trades thấp (threshold ở median ~0.3235),
    # win rate của tập lọc mới đạt 25/50 = 50% >= 48%.
    res = advisor.compute_p_abs("m1_match2", breakeven_win_rate=0.48, min_sample_size=20)
    assert res["method"] == "oos_audit_win_rate_scan"
    assert 0.25 <= res["p_abs"] <= 0.45

def test_cio_run_full_advisory_persists_cache(tmp_path, monkeypatch):
    """Test 4: Lưu kết quả ra file cache/cio_confidence_thresholds.json."""
    cache_path = str(tmp_path / "cache" / "cio_confidence_thresholds.json")
    advisor = CIOConfidenceAdvisor(cache_path=cache_path)
    
    # Mock compute_p_abs
    advisor.compute_p_abs = lambda stream: {"p_abs": 0.42, "method": "test_scan", "n_trades": 100}
    
    results = advisor.run_full_advisory(["m1_match2", "m2_match2"])
    assert "m1_match2" in results
    assert "m2_match2" in results
    assert os.path.exists(cache_path)
    
    with open(cache_path, "r", encoding="utf-8") as f:
        saved_data = json.load(f)
    assert saved_data["m1_match2"]["p_abs"] == 0.42
