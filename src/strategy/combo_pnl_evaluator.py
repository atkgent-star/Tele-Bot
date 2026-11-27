import numpy as np
import pandas as pd
from typing import Dict, List, Tuple

def _normalize_pair_str(pair_item) -> str:
    """Chuẩn hóa tuple/array pair thành chuỗi '04-38' không dính np.int64."""
    if isinstance(pair_item, (tuple, list, np.ndarray)):
        parts = []
        for val in pair_item:
            try:
                parts.append(f"{int(val):02d}")
            except (ValueError, TypeError):
                parts.append(str(val))
        return "-".join(parts) if parts else str(pair_item)
    return str(pair_item)


def evaluate_combo_pnl(
    val_preds: np.ndarray,
    pair_labels: np.ndarray,
    val_dates: np.ndarray,
    pair_indices: List[Tuple[str, ...]],
    top_k: int,
    cost_per_ticket: float,
    win_payout: float
) -> Dict:
    """
    Mô phỏng Virtual Trading đúng luật Combo cho Combo Meta-Learner.
    
    Args:
        val_preds: Điểm dự đoán của Meta-Learner cho mỗi cặp/bộ số.
        pair_labels: Label thực tế (1 = CẢ N CHÂN ĐỀU NỔ, 0 = Xịt).
        val_dates: Ngày dự đoán tương ứng với mỗi dòng.
        pair_indices: Danh sách các cặp/bộ số (vd: [("10", "20"), ...]).
        top_k: Số lượng vé Combo chọn ra mỗi ngày (chọn những vé có score cao nhất).
        cost_per_ticket: Giá vốn 1 vé (ví dụ 23.0 * N).
        win_payout: Tiền thưởng nếu thắng (ví dụ 170.0).
        
    Returns:
        Dict chứa total_pnl, n_bets, n_wins, win_rate, daily_pnl.
    """
    # Gom dữ liệu thành DataFrame để dễ xử lý theo ngày
    df = pd.DataFrame({
        "date": val_dates,
        "pred": val_preds,
        "label": pair_labels
    })
    # Chuyển tuple thành chuỗi '04-38' sạch sẽ, không dính np.int64
    df["pair"] = [_normalize_pair_str(x) for x in pair_indices]
    
    # Do list tuple không gán thẳng vào cột df dễ dàng, ta sẽ tính tổng pnl
    n_bets = 0
    n_wins = 0
    total_pnl = 0.0
    daily_pnl = {}
    trades_log = []
    
    # Group by date
    for date, group in df.groupby("date"):
        # Sắp xếp giảm dần theo điểm dự đoán
        sorted_group = group.sort_values(by="pred", ascending=False)
        
        # Chọn top-K vé
        top_k_group = sorted_group.head(top_k)
        
        bets_today = len(top_k_group)
        wins_today = int(top_k_group["label"].sum())
        
        n_bets += bets_today
        n_wins += wins_today
        
        pnl_today = float(wins_today * win_payout - bets_today * cost_per_ticket)
        total_pnl += pnl_today
        daily_pnl[str(date)] = pnl_today
        
        # Ghi log chi tiết
        for _, row in top_k_group.iterrows():
            is_win = bool(row["label"])
            pnl_trade = win_payout - cost_per_ticket if is_win else -cost_per_ticket
            trades_log.append({
                "date": str(row["date"]),
                "pair": row["pair"],
                "score": float(row["pred"]),
                "proba": float(row["pred"]),
                "prob": float(row["pred"]),
                "allocated": True,
                "hit": is_win,
                "pnl": float(pnl_trade)
            })
        
    win_rate = (n_wins / n_bets * 100.0) if n_bets > 0 else 0.0
    
    return {
        "total_pnl": total_pnl,
        "n_bets": n_bets,
        "n_wins": n_wins,
        "win_rate": round(win_rate, 2),
        "daily_pnl": daily_pnl,
        "trades": trades_log
    }
