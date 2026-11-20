"""Archive corrupted float-overflow Optuna SQLite DBs (> 1e12 or non-finite values) (W2-05 / BUG-W4).

Usage:
  .venv/Scripts/python.exe -m src.scripts.cleanup_overflow_optuna_dbs --dry-run
  .venv/Scripts/python.exe -m src.scripts.cleanup_overflow_optuna_dbs --apply
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parents[2]


def scan_overflow_optuna_dbs(
    models_dir: Path | str = "models",
    archive_dir: Path | str = ".abi_cache/tmp/archived_overflow_dbs",
    threshold: float = 1e12,
    apply: bool = False,
) -> Dict[str, Any]:
    """Scan models/optuna_*.db for extreme float overflow values and archive corrupted DBs.
    (Quét các Optuna DB bị tràn số thực > 1e12/NaN/Inf và lưu trữ an toàn để tránh hỏng TPE.)
    """
    m_dir = Path(models_dir)
    a_dir = Path(archive_dir)
    if not m_dir.exists():
        return {"corrupted": [], "clean": [], "applied": apply}

    corrupted: List[Dict[str, Any]] = []
    clean: List[str] = []

    for db_file in sorted(m_dir.glob("optuna_*.db")):
        max_abs = 0.0
        has_bad = False
        try:
            conn = sqlite3.connect(str(db_file))
            cur = conn.cursor()
            rows = cur.execute("SELECT value FROM trial_values WHERE value IS NOT NULL").fetchall()
            conn.close()
            for (v,) in rows:
                try:
                    fv = float(v)
                except (TypeError, ValueError):
                    has_bad = True
                    continue
                if not math.isfinite(fv) or abs(fv) > threshold:
                    has_bad = True
                if math.isfinite(fv):
                    max_abs = max(max_abs, abs(fv))
        except Exception as exc:
            has_bad = True
            corrupted.append({"file": str(db_file), "reason": f"sqlite_error: {exc}", "max_abs": max_abs})
            continue

        if has_bad:
            corrupted.append({"file": str(db_file), "reason": f"overflow_or_nonfinite (max_abs={max_abs:.3e})", "max_abs": max_abs})
        else:
            clean.append(str(db_file))

    if apply and corrupted:
        a_dir.mkdir(parents=True, exist_ok=True)
        for item in corrupted:
            src = Path(item["file"])
            if src.exists():
                dest = a_dir / src.name
                shutil.move(str(src), str(dest))
                item["archived_to"] = str(dest)

    return {"corrupted": corrupted, "clean": clean, "applied": apply}


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Archive float-overflow Optuna DBs")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Inspect DBs without moving files (default)")
    group.add_argument("--apply", action="store_true", help="Move overflow DBs to .abi_cache/tmp/archived_overflow_dbs/")
    args = parser.parse_args(argv)

    res = scan_overflow_optuna_dbs(
        models_dir=ROOT / "models",
        archive_dir=ROOT / ".abi_cache" / "tmp" / "archived_overflow_dbs",
        apply=bool(args.apply),
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
