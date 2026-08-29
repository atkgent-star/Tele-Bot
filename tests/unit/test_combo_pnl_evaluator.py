import numpy as np
import pytest
from src.strategy.combo_pnl_evaluator import evaluate_combo_pnl

def test_evaluate_combo_pnl_basic():
    # Setup data
    val_preds = np.array([0.9, 0.8, 0.7, 0.6, 0.95, 0.85, 0.75, 0.65])
    pair_labels = np.array([
        1, 0, 0, 1, # Ngày 1: cặp 1 nổ, cặp 2 tịt, cặp 3 tịt, cặp 4 nổ
        1, 1, 0, 0  # Ngày 2: cặp 1 nổ, cặp 2 nổ, cặp 3 tịt, cặp 4 tịt
    ])
    val_dates = np.array([
        "2026-06-25", "2026-06-25", "2026-06-25", "2026-06-25",
        "2026-06-26", "2026-06-26", "2026-06-26", "2026-06-26"
    ])
    pair_indices = [
        ("10", "20"), ("10", "30"), ("20", "30"), ("40", "50"),
        ("11", "22"), ("11", "33"), ("22", "33"), ("44", "55")
    ]
    
    # Act: Chọn top 2 cặp mỗi ngày
    top_k = 2
    cost_per_ticket = 23.0
    win_payout = 170.0
    
    result = evaluate_combo_pnl(
        val_preds, pair_labels, val_dates, pair_indices, 
        top_k, cost_per_ticket, win_payout
    )
    
    # Kiểm tra Ngày 1:
    # Scores: 0.9 (nổ), 0.8 (tịt), 0.7 (tịt), 0.6 (nổ)
    # Top 2 scores: 0.9 và 0.8
    # Cặp đc chọn: ("10", "20") -> win, ("10", "30") -> loss
    # Ngày 1 có 1 win, 2 bets
    
    # Kiểm tra Ngày 2:
    # Scores: 0.95 (nổ), 0.85 (nổ), 0.75 (tịt), 0.65 (tịt)
    # Top 2 scores: 0.95 và 0.85
    # Cặp đc chọn: ("11", "22") -> win, ("11", "33") -> win
    # Ngày 2 có 2 wins, 2 bets
    
    # Tổng: 3 wins, 4 bets
    # PnL = 3 * 170.0 - 4 * 23.0 = 510.0 - 92.0 = 418.0
    
    assert result["total_pnl"] == 418.0
    assert result["n_bets"] == 4
    assert result["n_wins"] == 3
    assert result["win_rate"] == 75.0

def test_evaluate_combo_pnl_zero_wins():
    val_preds = np.array([0.9, 0.8])
    pair_labels = np.array([0, 0])
    val_dates = np.array(["2026-06-25", "2026-06-25"])
    pair_indices = [("10", "20"), ("10", "30")]
    
    result = evaluate_combo_pnl(
        val_preds, pair_labels, val_dates, pair_indices,
        top_k=2, cost_per_ticket=23.0, win_payout=170.0
    )
    
    assert result["n_bets"] == 2
    assert result["n_wins"] == 0
    assert result["total_pnl"] == -46.0

def test_evaluate_combo_pnl_not_enough_preds():
    val_preds = np.array([0.9])
    pair_labels = np.array([1])
    val_dates = np.array(["2026-06-25"])
    pair_indices = [("10", "20")]
    
    # Nếu yêu cầu top_k=5 nhưng chỉ có 1 dự đoán thì chỉ Allocate 1
    result = evaluate_combo_pnl(
        val_preds, pair_labels, val_dates, pair_indices,
        top_k=5, cost_per_ticket=23.0, win_payout=170.0
    )
    
    assert result["n_bets"] == 1
    assert result["n_wins"] == 1
    assert result["total_pnl"] == 170.0 - 23.0
