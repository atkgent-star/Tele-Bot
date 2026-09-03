"""
Champion Deduplication & Cluster Optimizer Tool
===============================================
Quét toàn bộ models_champion/, gom cụm theo (stream_type, thr_pct).
Trong mỗi cụm, giữ lại 1 Champion duy nhất có PnL cao nhất.
Chuyển toàn bộ các Champion trùng lặp yếu hơn vào models_champion/retired/dedup_redundant/.
"""

import os
import sys
import glob
import json
import shutil
from collections import defaultdict

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

def dedup_champions(dry_run: bool = True):
    champ_dir = "models_champion"
    retired_dir = os.path.join(champ_dir, "retired", "dedup_redundant")
    os.makedirs(retired_dir, exist_ok=True)

    files = glob.glob(os.path.join(champ_dir, "*_threshold.json"))
    groups = defaultdict(list)

    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                d = json.load(fp)
            name = os.path.basename(f)
            stream = d.get("stream", name.split("_win_")[0])
            thr = d.get("gene", {}).get("thr_pct", d.get("gene", {}).get("threshold_pct"))
            pnl_val = d.get("sandbox_pnl", d.get("audited_pnl", d.get("pnl", 0.0)))
            if pnl_val is not None and 0 < abs(float(pnl_val)) < 100_000:
                pnl_val = float(pnl_val) * 1000.0
            pnl_float = float(pnl_val or 0.0)

            key = (stream, str(thr))
            groups[key].append({
                "file": f,
                "name": name,
                "base_name": name.replace("_threshold.json", ""),
                "pnl": pnl_float,
                "raw_pnl": d.get("pnl", 0.0),
                "thr": thr
            })
        except Exception as e:
            print(f"Lỗi đọc {f}: {e}")

    print("=" * 80)
    print("BÁO CÁO KHỬ TRÙNG CHAMPION (SNIPER-1 PER STREAM/THR)")
    print("=" * 80)

    total_retired = 0

    for (stream, thr), items in sorted(groups.items()):
        if len(items) <= 1:
            print(f"\n[STREAM: {stream} | thr_pct={thr}] - 1 Champion duy nhất -> GIỮ: {items[0]['name']} (PnL: {items[0]['pnl']:,.0f} ₫)")
            continue

        # Sắp xếp theo PnL giảm dần
        items.sort(key=lambda x: x["pnl"], reverse=True)
        winner = items[0]
        losers = items[1:]

        print(f"\n[STREAM: {stream} | thr_pct={thr}] - Phát hiện {len(items)} Champions trùng phân vị:")
        print(f"  🏆 WINNER (Giữ lại): {winner['name']} (PnL: {winner['pnl']:,.0f} ₫)")
        for loser in losers:
            print(f"  🔻 RETIRE: {loser['name']} (PnL: {loser['pnl']:,.0f} ₫)")
            if not dry_run:
                # Di chuyển toàn bộ các file đi kèm của loser
                for match in glob.glob(os.path.join(champ_dir, f"{loser['base_name']}*")):
                    dst = os.path.join(retired_dir, os.path.basename(match))
                    shutil.move(match, dst)
            total_retired += 1

    print("\n" + "=" * 80)
    if dry_run:
        print(f"DRY RUN HOÀN TẤT: Có {total_retired} champions trùng lặp sẽ được chuyển vào retired/.")
        print("Chạy lại với --execute để thực thi.")
    else:
        print(f"THỰC THI THÀNH CÔNG: Đã chuyển {total_retired} champions trùng lặp vào retired/dedup_redundant/.")
    print("=" * 80)


if __name__ == "__main__":
    import sys
    execute = "--execute" in sys.argv
    dedup_champions(dry_run=not execute)
