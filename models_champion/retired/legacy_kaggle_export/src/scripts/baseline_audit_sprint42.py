"""
Sprint 42 — Task 0: Baseline Audit
===================================
Mục đích: Đo đường cơ sở (baseline) trước khi các thay đổi Sprint 42 có hiệu lực.
Đọc toàn bộ OOS Audit JSONL hiện có và tính:
  - max_lose_streak  của mỗi stream
  - max_drawdown_pct giả định nếu dùng fixed bet = 100k/ngày
  - survival_rate    (% ngày có PnL > 0 trong số ngày có bet)

Output: cache/baseline_audit_sprint42.json

Chạy:
    python src/scripts/baseline_audit_sprint42.py
"""
import os
import sys
import json
import glob
import logging
from datetime import datetime
from collections import defaultdict

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# --- Constants (Acceptance Criteria) ---
INITIAL_BANKROLL_K = 10_000.0   # 10M VND (don vi: k VND)
FIXED_BET_K        = 100.0      # 100k VND / ngay (don vi: k VND)
COST_K             = 23.0       # Chi phi 1 ve (k VND)
WIN_PAYOUT_K       = 80.0       # Tien thuong neu trung (k VND)
OUTPUT_PATH        = "cache/baseline_audit_sprint42.json"


def load_oos_trades(audit_path: str, module: str, stream: str) -> list:
    """Doc file OOS audit JSONL, bo qua AUDIT_HEADER."""
    trades = []
    try:
        with open(audit_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    t = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if t.get("_type") == "AUDIT_HEADER":
                    continue
                if t.get("allocated"):
                    trades.append({
                        "date":    t.get("date", ""),
                        "pnl":     t.get("pnl", 0),       # don vi: k VND
                        "hit":     bool(t.get("hit", False)),
                        "module":  module,
                        "stream":  stream,
                    })
    except Exception as e:
        logger.warning(f"Khong the doc {audit_path}: {e}")
    return trades


def compute_stream_metrics(trades: list, stream_key: str) -> dict:
    """
    Tinh cac baseline metrics cho 1 stream:
      - max_lose_streak
      - max_drawdown_pct (fixed bet 100k/ngay)
      - survival_rate    (% ngay co bet va co PnL >= 0)
      - total_bet_days
      - total_pnl_k
    """
    # Nhom theo ngay (moi ngay 1 gia tri PnL tong hop)
    daily_pnl: dict = defaultdict(float)
    daily_bets: dict = defaultdict(int)

    for t in trades:
        d = t["date"]
        daily_bets[d] += 1
        # Tinh lai PnL theo fixed bet thay vi ly tuong
        if t["hit"]:
            daily_pnl[d] += (WIN_PAYOUT_K - COST_K)  # 57k per ticket
        else:
            daily_pnl[d] -= COST_K                    # -23k per ticket

    sorted_days = sorted(daily_pnl.keys())

    bankroll      = INITIAL_BANKROLL_K
    peak          = bankroll
    max_dd_pct    = 0.0
    current_l     = 0
    max_l_streak  = 0
    win_days      = 0
    total_bet_days= len(sorted_days)

    for d in sorted_days:
        pnl = daily_pnl[d]
        bankroll += pnl

        if pnl > 0:
            current_l = 0
            win_days += 1
        elif pnl < 0:
            current_l += 1
            if current_l > max_l_streak:
                max_l_streak = current_l

        if bankroll > peak:
            peak = bankroll
        elif peak > 0:
            dd = (peak - bankroll) / peak
            if dd > max_dd_pct:
                max_dd_pct = dd

    survival_rate = round(win_days / total_bet_days, 4) if total_bet_days > 0 else 0.0
    total_pnl_k   = round(sum(daily_pnl.values()), 2)

    return {
        "stream_key":      stream_key,
        "total_bet_days":  total_bet_days,
        "total_trades":    len(trades),
        "total_pnl_k":     total_pnl_k,
        "max_lose_streak": max_l_streak,
        "max_drawdown_pct": round(max_dd_pct, 4),
        "survival_rate":   survival_rate,
        "final_bankroll_k":round(bankroll, 2),
    }


def run_baseline_audit():
    """Chay baseline audit va luu ket qua vao OUTPUT_PATH."""
    os.makedirs("cache", exist_ok=True)

    # Tim tat ca file OOS audit hien co
    audit_files = sorted(glob.glob("models_champion/*_oos_audit.jsonl"))
    if not audit_files:
        logger.warning("Khong tim thay file OOS audit nao trong models_champion/.")
        logger.warning("Ket qua se tra ve rong. Hay chay training truoc de co du lieu.")

    results = {}
    total_trades = 0

    for audit_path in audit_files:
        basename = os.path.basename(audit_path)
        # Format: MB_m1_match2_win_362050_oos_audit.jsonl
        parts = basename.split("_")
        if len(parts) < 4:
            continue
        module = parts[1]   # m1, m2, m3
        stream = parts[2]   # match2, top2, ...

        if module not in ("m1", "m2", "m3"):
            continue

        stream_key = f"{module}_{stream}"
        logger.info(f"  Dang phan tich stream [{stream_key}] tu {basename}...")

        trades = load_oos_trades(audit_path, module, stream)
        if not trades:
            logger.warning(f"  [{stream_key}]: Khong co trade nao (allocated=True). Bo qua.")
            continue

        metrics = compute_stream_metrics(trades, stream_key)
        results[stream_key] = metrics
        total_trades += len(trades)

        logger.info(
            f"  [{stream_key}]: {metrics['total_bet_days']} ngay | "
            f"max_lose_streak={metrics['max_lose_streak']} | "
            f"max_dd={metrics['max_drawdown_pct']:.1%} | "
            f"survival={metrics['survival_rate']:.1%} | "
            f"PnL={metrics['total_pnl_k']:+,.0f}k VND"
        )

    output = {
        "_meta": {
            "sprint": "42",
            "purpose": "Baseline audit truoc khi ap dung Evolutionary Renaissance",
            "created_at": datetime.now().isoformat(),
            "total_streams": len(results),
            "total_trades": total_trades,
            "initial_bankroll_k": INITIAL_BANKROLL_K,
            "fixed_bet_k": FIXED_BET_K,
            "cost_k": COST_K,
            "win_payout_k": WIN_PAYOUT_K,
            "note": (
                "PnL tinh theo Fixed Bet (khong phai Kelly). "
                "Day chi la duong co so de so sanh TRUOC/SAU Sprint 42."
            ),
        },
        "streams": results,
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    logger.info(f"\n{'='*60}")
    logger.info(f"Baseline Audit hoan tat! Ket qua luu tai: {OUTPUT_PATH}")
    logger.info(f"Tong streams: {len(results)} | Tong trades: {total_trades}")
    logger.info(f"{'='*60}")

    if not results:
        logger.warning("CANH BAO: Ket qua rong vi chua co OOS audit. Chay trainer truoc.")
        sys.exit(1)

    return output


if __name__ == "__main__":
    run_baseline_audit()
