import json
import glob
import numpy as np
from collections import defaultdict


def diagnose_basket_dilution(stream: str) -> dict:
    """
    Đọc oos_log của stream, nhóm theo thr_pct thực tế đã dùng,
    tính hit-rate thực tế theo từng nhóm để xác nhận giả thuyết.
    """
    audit_files = glob.glob(f"models_champion/*{stream}*_oos_audit.jsonl")
    if not audit_files:
        return {"error": f"Không tìm thấy audit log cho {stream}"}

    results = defaultdict(lambda: {"days": 0, "days_with_hit": 0, "total_bets": 0})

    for f in audit_files:
        with open(f) as fh:
            lines = fh.readlines()[1:]  # Bỏ header
        by_date = defaultdict(list)
        for line in lines:
            t = json.loads(line)
            by_date[t["date"]].append(t)

        for date, trades in by_date.items():
            gene = trades[0].get("gene_used", {})
            thr_pct = gene.get("thr_pct", gene.get("threshold_pct", "unknown"))
            bucket = f"thr_{thr_pct}"

            results[bucket]["days"] += 1
            results[bucket]["total_bets"] += len(trades)
            if any(t["hit"] for t in trades):
                results[bucket]["days_with_hit"] += 1

    # Tính hit-rate theo ngày cho từng bucket
    summary = {}
    for bucket, stats in results.items():
        if stats["days"] > 0:
            summary[bucket] = {
                "days_observed":       stats["days"],
                "avg_bets_per_day":    round(stats["total_bets"] / stats["days"], 1),
                "day_hit_rate_pct":    round(stats["days_with_hit"] / stats["days"] * 100, 2),
                "breakeven_needed_pct": 28.7,  # Từ công thức Section 2
                "verdict": (
                    "CÓ EDGE — trên breakeven"
                    if stats["days_with_hit"] / stats["days"] > 0.287
                    else "DƯỚI BREAKEVEN — pha loãng đang thắng"
                ),
            }

    return summary


def verify_payout_config(streams: list):
    """
    QUAN TRỌNG: Xác nhận payout_cfg thực tế cho từng stream KHÔNG bị
    nhầm lẫn (vd top2 vô tình dùng payout của match2).
    """
    # Import payout module từ file mới của cấu trúc
    from src.strategy.evolutionary_gym import get_payout_config
    cfg = get_payout_config("MB", "offline")

    print("=== VERIFY PAYOUT CONFIG ===")
    for stream in streams:
        cost = cfg.get(f"{stream}_cost")
        payout = cfg.get(f"{stream}_payout")
        ratio = payout / cost if cost else None
        print(f"  {stream}: cost={cost}, payout={payout}, ratio={ratio}")
        if stream in ("top2", "top3") and ratio and ratio < 20:
            print(f"    ⚠️ CẢNH BÁO: ratio={ratio:.1f}x quá thấp cho target "
                  f"'1-trong-100'. Lô đề thực tế thường ~70-99x. "
                  f"KIỂM TRA XEM CÓ NHẦM CONFIG VỚI match2 KHÔNG.")


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    for stream in ["m1_match2", "m2_match2", "m1_top2", "m2_top2", "m3_top2"]:
        print(f"\n=== {stream} ===")
        result = diagnose_basket_dilution(stream)
        if "error" in result:
            print(" ", result["error"])
        else:
            for bucket, stats in sorted(result.items()):
                print(f"  {bucket}: hit_rate={stats['day_hit_rate_pct']}% "
                      f"(cần {stats['breakeven_needed_pct']}%) → {stats['verdict']} | Bets/day: {stats['avg_bets_per_day']}")

    verify_payout_config(["match2", "top2", "top3", "combo2", "combo3"])
