#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tools/migrate_combo_champions.py
================================
Migration Script: Chuyển đổi siêu tham số thr_pct trong các file Champion Combo
từ định nghĩa cũ (phân vị [0, 99]) sang định nghĩa mới (số vé combo/ngày: [1, 15] cho CB2, [1, 10] cho CB3).

An toàn 100%:
- Tự động tạo file sao lưu .bak trước khi ghi.
- Tính toán tương thích:
  + Nếu model có threshold_pct=95 (đã chạy 10 cặp) -> chuyển thành n_combos=10.
  + Nếu model kẹt thr_pct=99 (chọn 1 số -> 0 cặp) -> chuyển thành n_combos=1 (sniper 1 cặp).
- Gán cờ thr_pct_v2=True để đảm bảo tính lũy đẳng (idempotent).
"""

import os
import sys
import glob
import json
import math
import shutil
from typing import Dict, Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.strategy.trainers.base_stream_trainer import _inverse_comb, _n_combos_to_thr_pct

def migrate_combo_threshold_file(file_path: str, dry_run: bool = False) -> Dict[str, Any]:
    """Di trú một file threshold JSON của Combo."""
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    gene = data.get("gene") or data.get("best_gene") or {}
    if gene.get("thr_pct_v2"):
        return {"file": file_path, "status": "ALREADY_MIGRATED", "thr_pct": gene.get("thr_pct")}

    # Xác định k (k=2 cho Combo 2, k=3 cho Combo 3)
    lower_path = file_path.lower()
    k = 3 if ("combo3" in lower_path or "cb3" in lower_path) else 2
    max_cap = 15 if k == 2 else 10

    # Lấy phân vị cũ
    thr_pct_root = data.get("threshold_pct")
    thr_pct_gene = gene.get("thr_pct")
    
    # Quyết định n_combos_new
    if thr_pct_root is not None and 50.0 <= float(thr_pct_root) <= 98.0:
        # Nếu đã có threshold_pct thực tế (ví dụ 95.0 = 5 số = 10 cặp)
        n_numbers_old = max(k, int(round(100.0 - float(thr_pct_root))))
        n_combos_new = math.comb(n_numbers_old, k)
    elif thr_pct_gene is not None:
        p_val = float(thr_pct_gene)
        if p_val >= 99.0:
            # Lỗi chọn 1 số (0 vé) -> khôi phục sniper 1 vé (2 số)
            n_combos_new = 1
        else:
            n_numbers_old = max(k, int(round(100.0 - p_val)))
            n_combos_new = math.comb(n_numbers_old, k)
    else:
        n_combos_new = 6 if k == 2 else 4

    n_combos_new = max(1, min(n_combos_new, max_cap))
    new_threshold_pct = _n_combos_to_thr_pct(n_combos_new, k)

    result = {
        "file": file_path,
        "old_root_thr": thr_pct_root,
        "old_gene_thr": thr_pct_gene,
        "new_n_combos": n_combos_new,
        "new_threshold_pct": new_threshold_pct,
        "status": "MIGRATED" if not dry_run else "SIMULATED"
    }

    if dry_run:
        return result

    # Tạo file backup .bak nếu chưa tồn tại
    bak_path = f"{file_path}.bak"
    if not os.path.exists(bak_path):
        shutil.copy2(file_path, bak_path)

    # Cập nhật metadata
    data["threshold_pct"] = new_threshold_pct
    data["thr_pct"] = n_combos_new
    data["n_combos_target"] = n_combos_new
    data["is_combo"] = True

    if "gene" in data and isinstance(data["gene"], dict):
        data["gene"]["thr_pct"] = n_combos_new
        data["gene"]["thr_pct_v2"] = True
    if "best_gene" in data and isinstance(data["best_gene"], dict):
        data["best_gene"]["thr_pct"] = n_combos_new
        data["best_gene"]["thr_pct_v2"] = True

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    return result

def run_migration(models_dir: str = "models_champion", dry_run: bool = False):
    """Quét và di trú tất cả file combo threshold trong thư mục models_champion."""
    pattern = os.path.join(models_dir, "*combo*_threshold.json")
    files = glob.glob(pattern)
    pattern_cb = os.path.join(models_dir, "*cb*_threshold.json")
    files.extend([f for f in glob.glob(pattern_cb) if f not in files])

    print(f"\n=======================================================")
    print(f"🚀 MIGRATING COMBO CHAMPIONS ({len(files)} files found)")
    print(f"   Mode: {'DRY-RUN (Simulated)' if dry_run else 'LIVE EXECUTION'}")
    print(f"=======================================================\n")

    if not files:
        print("ℹ️ Không tìm thấy file combo threshold nào.")
        return []

    results = []
    for fp in files:
        res = migrate_combo_threshold_file(fp, dry_run=dry_run)
        results.append(res)
        if res["status"] == "ALREADY_MIGRATED":
            print(f"  ⏭️ {os.path.basename(fp)}: Đã migrate trước đó (thr_pct={res['thr_pct']}).")
        else:
            print(
                f"  ✅ {os.path.basename(fp)}: "
                f"Old (root={res.get('old_root_thr')}, gene={res.get('old_gene_thr')}) -> "
                f"New n_combos={res.get('new_n_combos')} (phân vị {res.get('new_threshold_pct')}%)"
            )

    print(f"\n✨ Hoàn tất di trú {len(results)} files.\n")
    return results

if __name__ == "__main__":
    import sys
    dry = "--dry-run" in sys.argv
    run_migration(dry_run=dry)
