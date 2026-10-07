# -*- coding: utf-8 -*-
"""
Script P1.1: Safe Backfill & Dry-Run Manifest Validator for Combo2 Draws
========================================================================
Kiểm kê 738 ngày OOS + 90 ngày audit (= 828 ngày) trong dinhso.db (MB).
Sử dụng PrizeContract để phân loại: clean, corrupt, unknown.

Rollback Gate: Nếu tỷ lệ unknown > 10% (> 83 ngày) -> DỪNG NGAY LẬP TỨC.
Chỉ được cập nhật DB khi user đã review manifest và chạy cờ --apply.
"""

import os
import sys
import json
import sqlite3
import hashlib
import logging
import argparse
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path

# Đảm bảo root workspace có trong sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Hỗ trợ UTF-8 output trên Windows console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

from src.data.prize_contract import PrizeContract, PrizeResult



logger = logging.getLogger("BackfillCombo2")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

ROLLBACK_UNKNOWN_THRESHOLD_RATIO = 0.10  # 10% trần an toàn
DEFAULT_MANIFEST_PATH = ".abi_cache/tmp/backfill_combo2_manifest.json"


def _compute_file_sha256(filepath: str) -> str:
    """Tính SHA256 checksum của file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


def inspect_draws_manifest(
    db_path: str = "dinhso.db",
    limit_days: int = 828,
    output_manifest_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Kiểm kê các kỳ mở thưởng MB trong DB (READ-ONLY).
    Sinh manifest phân loại: clean / corrupt / unknown.
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Không tìm thấy database tại {db_path}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    rows = c.execute(
        "SELECT date, special_prize, first_prize, all_prizes FROM daily_draws ORDER BY date DESC LIMIT ?",
        (limit_days,)
    ).fetchall()
    conn.close()

    records = []
    clean_count = 0
    corrupt_count = 0
    unknown_count = 0

    for r in reversed(rows):
        date_str = str(r["date"])
        all_p_raw = r["all_prizes"]

        if all_p_raw is None or str(all_p_raw).strip() in ("", "null", "None"):
            unknown_count += 1
            records.append({
                "date": date_str,
                "status": "unknown",
                "reason": "empty_or_null_draw_data",
                "prize_count": 0,
            })
            continue

        try:
            prizes_data = json.loads(all_p_raw) if isinstance(all_p_raw, str) else all_p_raw
        except Exception as e:
            unknown_count += 1
            records.append({
                "date": date_str,
                "status": "unknown",
                "reason": f"json_decode_error: {str(e)}",
                "prize_count": 0,
            })
            continue

        if not prizes_data or (isinstance(prizes_data, list) and len(prizes_data) == 0):
            unknown_count += 1
            records.append({
                "date": date_str,
                "status": "unknown",
                "reason": "empty_prize_list",
                "prize_count": 0,
            })
            continue

        # Parse qua PrizeContract
        if isinstance(prizes_data, dict):
            contract_res = PrizeContract.parse_draw(date_str, region="MB", raw_prizes=prizes_data)
        elif isinstance(prizes_data, list):
            contract_res = PrizeContract.parse_flat_tokens(date_str, region="MB", flat_tokens=prizes_data)
        else:
            contract_res = PrizeContract.parse_flat_tokens(date_str, region="MB", flat_tokens=[])

        if contract_res.is_complete:
            clean_count += 1
            records.append({
                "date": date_str,
                "status": "clean",
                "reason": "valid_27_prizes_mb",
                "prize_count": len(contract_res.prize_set_2d),
                "clean_prizes": contract_res.prizes_by_rank,
            })
        else:
            corrupt_count += 1
            records.append({
                "date": date_str,
                "status": "corrupt",
                "reason": "incomplete_mb_prize_structure",
                "prize_count": len(contract_res.prize_set_2d),
            })

    total_days = len(records)
    unknown_ratio = (unknown_count / total_days) if total_days > 0 else 0.0
    gate_passed = unknown_ratio <= ROLLBACK_UNKNOWN_THRESHOLD_RATIO

    manifest = {
        "as_of": datetime.now().isoformat(),
        "total_days": total_days,
        "clean_days_count": clean_count,
        "corrupt_days_count": corrupt_count,
        "unknown_days_count": unknown_count,
        "unknown_ratio": round(unknown_ratio, 4),
        "gate_passed": gate_passed,
        "rollback_gate_threshold": ROLLBACK_UNKNOWN_THRESHOLD_RATIO,
        "records": records,
    }

    if output_manifest_path:
        out_p = Path(output_manifest_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        logger.info(f"Manifest đã được ghi vào {output_manifest_path}")

    return manifest


def apply_backfill_with_backup(
    db_path: str,
    manifest: Dict[str, Any],
    backup_dir: str = "cache/db_backups"
) -> Dict[str, Any]:
    """
    Thực hiện cập nhật an toàn vào DB sau khi user đã duyệt manifest.
    BẮT BUỘC tạo bản backup có SHA256 trước khi bắt đầu transaction.
    """
    if not manifest.get("gate_passed", False):
        raise RuntimeError("Rollback gate FAILED: Không thể áp dụng backfill khi tỷ lệ unknown vượt ngưỡng an toàn!")

    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"dinhso_{timestamp}.db.bak")

    # Tạo backup file
    import shutil
    shutil.copy2(db_path, backup_path)
    backup_sha256 = _compute_file_sha256(backup_path)
    logger.info(f"💾 Đã tạo backup DB tại {backup_path} (SHA256: {backup_sha256})")

    # Mở transaction cập nhật
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    updated_count = 0

    try:
        c.execute("BEGIN TRANSACTION")
        for rec in manifest.get("records", []):
            if rec.get("status") == "clean" and "clean_prizes" in rec:
                date_str = rec["date"]
                clean_json_str = json.dumps(rec["clean_prizes"], ensure_ascii=False)
                c.execute(
                    "UPDATE daily_draws SET all_prizes = ? WHERE date = ?",
                    (clean_json_str, date_str)
                )
                updated_count += 1

        conn.commit()
        logger.info(f"✅ Đã cập nhật thành công {updated_count} ngày trong daily_draws.")
    except Exception as e:
        conn.rollback()
        logger.error(f"❌ Lỗi trong transaction: {e}. Đã rollback hoàn toàn.")
        raise
    finally:
        conn.close()

    return {
        "success": True,
        "backup_path": backup_path,
        "backup_sha256": backup_sha256,
        "updated_records": updated_count,
    }


def main():
    parser = argparse.ArgumentParser(description="P1.1 Safe Backfill & Dry-run Manifest Validator")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Chạy chế độ kiểm kê read-only, xuất manifest")
    parser.add_argument("--apply", action="store_true", help="Áp dụng thay đổi vào DB (yêu cầu đã duyệt manifest)")
    parser.add_argument("--days", type=int, default=828, help="Số ngày kiểm kê (mặc định 828 ngày = 738 OOS + 90 audit)")
    parser.add_argument("--db-path", type=str, default="dinhso.db", help="Đường dẫn file sqlite dinhso.db")
    parser.add_argument("--manifest-path", type=str, default=DEFAULT_MANIFEST_PATH, help="Đường dẫn xuất manifest JSON")
    args = parser.parse_args()

    manifest = inspect_draws_manifest(
        db_path=args.db_path,
        limit_days=args.days,
        output_manifest_path=args.manifest_path
    )

    print("\n================== MANIFEST SUMMARY ==================")
    print(f"Tổng số ngày kiểm kê: {manifest['total_days']}")
    print(f"  - Sạch (Clean):   {manifest['clean_days_count']} ngày")
    print(f"  - Hỏng (Corrupt): {manifest['corrupt_days_count']} ngày")
    print(f"  - Lạ (Unknown):   {manifest['unknown_days_count']} ngày ({manifest['unknown_ratio']*100:.2f}%)")
    print(f"Rollback Gate:      {'PASSED ✅' if manifest['gate_passed'] else 'FAILED 🚨'}")
    print(f"Chi tiết manifest:  {args.manifest_path}")
    print("=====================================================\n")

    if args.apply:
        if not manifest["gate_passed"]:
            print("🚨 KHÔNG THỂ APPLY: Tỷ lệ unknown vượt quá ngưỡng an toàn (> 10%)!")
            sys.exit(1)
        apply_backfill_with_backup(args.db_path, manifest)


if __name__ == "__main__":
    main()
