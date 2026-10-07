# -*- coding: utf-8 -*-
"""
src/scripts/migrate_ac07_publication.py — AC-07 Schema Migration Utility
========================================================================
Kiểm tra và tạo 4 bảng AC-07 (live_signal_commits, live_stream_revisions,
signal_day_freezes, telegram_delivery_outbox) theo chế độ an toàn.

Cách dùng:
  python src/scripts/migrate_ac07_publication.py --dry-run
  python src/scripts/migrate_ac07_publication.py --apply
"""

import os
import sys
import argparse
import sqlite3
from pathlib import Path

# Windows cp1252 safe handling
os.environ["PYTHONIOENCODING"] = "utf-8"
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

REQUIRED_TABLES = [
    "live_signal_commits",
    "live_stream_revisions",
    "signal_day_freezes",
    "telegram_delivery_outbox",
]


def check_schema(db_path: str) -> dict:
    """Kiểm tra sự tồn tại của các bảng cần thiết."""
    if not os.path.exists(db_path):
        return {tbl: False for tbl in REQUIRED_TABLES}

    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        existing = set(
            row[0]
            for row in cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        )
        return {tbl: (tbl in existing) for tbl in REQUIRED_TABLES}
    finally:
        conn.close()


def apply_migration(db_path: str):
    """Tạo các bảng AC-07 thông qua SQLAlchemy Base metadata."""
    from sqlalchemy import create_engine
    from src.data.database import Base

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )
    Base.metadata.create_all(bind=engine)
    engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="AC-07 Schema Migration")
    parser.add_argument("--dry-run", action="store_true", help="Kiểm tra schema không sửa đổi")
    parser.add_argument("--apply", action="store_true", help="Thực thi migration tạo bảng mới")
    parser.add_argument("--confirm-apply", action="store_true", help="Xác nhận tường minh áp dụng migration")
    parser.add_argument("--db-path", required=True, help="Đường dẫn file database bắt buộc (cấm fallback mặc định)")
    args = parser.parse_args()

    db_path = args.db_path
    if not db_path:
        print("🚨 [MIGRATION-ERROR] Bắt buộc chỉ định --db-path cụ thể! Cấm fallback ngầm vào dinhso.db.")
        sys.exit(1)

    print(f"🔍 [MIGRATION-AUDIT] Database Target: {db_path}")

    status = check_schema(db_path)
    all_exist = all(status.values())

    print("\n📋 Trạng thái bảng AC-07:")
    for tbl, exists in status.items():
        icon = "✅" if exists else "❌"
        print(f"   {icon} {tbl}: {'Đã tồn tại' if exists else 'Chưa có'}")

    if args.dry_run or (not args.apply):
        if all_exist:
            print("\n🎉 Tất cả 4 bảng AC-07 đã sẵn sàng!")
            sys.exit(0)
        else:
            missing = [tbl for tbl, ex in status.items() if not ex]
            print(f"\n⚠️ Cần migrate bổ sung {len(missing)} bảng: {missing}")
            sys.exit(1 if not args.dry_run else 0)

    if args.apply:
        if not args.confirm_apply:
            print("\n🚨 [MIGRATION-SAFETY] Cần thêm cờ --confirm-apply để xác nhận áp dụng migration.")
            sys.exit(1)

        print("\n⚙️ Đang áp dụng migration (Base.metadata.create_all)...")
        apply_migration(db_path)
        post_status = check_schema(db_path)
        if all(post_status.values()):
            print("✅ Migration hoàn tất thành công 100%!")
            sys.exit(0)
        else:
            print("❌ Migration thất bại, một số bảng vẫn chưa được tạo.")
            sys.exit(1)


if __name__ == "__main__":
    main()
