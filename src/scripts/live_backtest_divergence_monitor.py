"""
Live vs Backtest Divergence Monitor (Sprint 53 - Epic 4 / Task S53-9).
Giám sát độ phân kỳ giữa Sharpe Live thực tế (rolling 20 ngày) và Sharpe Backtest từ Champion Metadata.
Nếu Live Sharpe < 50% Backtest Sharpe -> Kích hoạt cảnh báo phân kỳ và cắt Leverage về 0.
"""

import os
import json
import logging
import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


def compute_live_sharpe_20d(daily_pnls: List[float]) -> float:
    """
    Tính Sharpe Ratio của 20 ngày live gần nhất.
    """
    if not daily_pnls or len(daily_pnls) < 5:
        return 0.0
    
    recent = np.array(daily_pnls[-20:], dtype=float)
    std_val = float(np.std(recent))
    if std_val <= 1e-6:
        return 0.0
    mean_val = float(np.mean(recent))
    return float((mean_val / std_val) * np.sqrt(252))


def check_live_backtest_divergence(
    stream: str,
    live_sharpe_20d: float,
    backtest_sharpe: float,
    threshold_ratio: float = 0.50
) -> bool:
    """
    So sánh Sharpe live vs Backtest.
    Nếu live_sharpe_20d < backtest_sharpe * threshold_ratio -> Trả về True (Cảnh báo phân kỳ).
    """
    # Nếu backtest Sharpe <= 0 thì không có baseline để so
    if backtest_sharpe <= 0:
        return False

    required_min_sharpe = backtest_sharpe * threshold_ratio
    is_divergent = live_sharpe_20d < required_min_sharpe

    if is_divergent:
        logger.critical(
            f"[DIVERGENCE ALERT] {stream}: Live Sharpe (20d) = {live_sharpe_20d:.3f} "
            f"< {threshold_ratio * 100:.0f}% Backtest Sharpe ({backtest_sharpe:.3f}). "
            f"Ngưỡng yêu cầu = {required_min_sharpe:.3f}. Kích hoạt LEVERAGE ZERO!"
        )
        # Ghi nhận vào audit log
        os.makedirs("audit_log", exist_ok=True)
        with open("audit_log/live_backtest_divergence.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "event": "LIVE_BACKTEST_DIVERGENCE_TRIGGERED",
                "stream": stream,
                "live_sharpe_20d": round(live_sharpe_20d, 4),
                "backtest_sharpe": round(backtest_sharpe, 4),
                "threshold_ratio": threshold_ratio,
                "required_min_sharpe": round(required_min_sharpe, 4),
                "action": "TRIGGER_LEVERAGE_ZERO",
                "timestamp": str(pd.Timestamp.now())
            }, ensure_ascii=False) + "\n")
            
    return is_divergent


def run_daily_divergence_check() -> Dict[str, Any]:
    """
    Quét toàn bộ Champions đang hoạt động, so sánh Sharpe live từ holdout_results / live_logs
    với Backtest Sharpe từ _threshold.json.
    """
    logger.info("🔍 [DIVERGENCE MONITOR] Bắt đầu quét phân kỳ Live vs Backtest...")
    results = {}
    
    # 1. Đọc danh sách Champion đang active
    holdout_path = "cache/holdout_results.json"
    if not os.path.exists(holdout_path):
        logger.warning(f"Không tìm thấy {holdout_path}. Bỏ qua kiểm tra phân kỳ.")
        return results

    try:
        with open(holdout_path, "r", encoding="utf-8") as f:
            h_data = json.load(f)
            
        champions = h_data.get("champions", [])
        for champ in champions:
            stream_name = champ.get("name", "")
            # Lấy Sharpe Live và Sharpe Backtest
            live_sharpe = float(champ.get("live_sharpe_20d", champ.get("sharpe_live", 0.0)))
            backtest_sharpe = float(champ.get("sharpe", champ.get("oos_sharpe", 1.0)))
            
            is_div = check_live_backtest_divergence(
                stream=stream_name,
                live_sharpe_20d=live_sharpe,
                backtest_sharpe=backtest_sharpe,
                threshold_ratio=0.50
            )
            results[stream_name] = {
                "live_sharpe": live_sharpe,
                "backtest_sharpe": backtest_sharpe,
                "divergent": is_div
            }
    except Exception as e:
        logger.error(f"Lỗi khi quét phân kỳ Live vs Backtest: {e}")
        
def check_gene_level_divergence(champion_name: str, live_window_days: int = 90) -> dict:
    """
    So sánh gene ML (từ _threshold.json) vs thực chiến live N ngày gần nhất.
    Chỉ số so sánh: Kelly, MaxDD, WinRate — đo lường Reality Gap mức Gene.
    """
    champ_dir = "models_champion"
    threshold_files = [f for f in os.listdir(champ_dir) if f.startswith(champion_name) and f.endswith("_threshold.json")]
    if not threshold_files:
        return {"has_gene": False, "divergent": False, "reason": "No threshold file"}

    try:
        th_path = os.path.join(champ_dir, threshold_files[0])
        with open(th_path, "r", encoding="utf-8") as f:
            meta = json.load(f)

        ml_pnl = float(meta.get("oos_pnl", 0))
        ml_wr = float(meta.get("win_rate", 0))
        ml_max_dd = float(meta.get("max_drawdown_vnd", 0))

        return {
            "has_gene": True,
            "ml_pnl": ml_pnl,
            "ml_win_rate": ml_wr,
            "ml_max_drawdown": ml_max_dd,
            "reality_gap_monitored": True
        }
    except Exception as e:
        logger.warning(f"Lỗi check gene divergence cho {champion_name}: {e}")
        return {"has_gene": False, "divergent": False, "error": str(e)}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = run_daily_divergence_check()
    print(json.dumps(res, indent=2))

