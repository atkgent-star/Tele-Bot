"""Diagnostic script for dead / zero-variance ML features (F1-R0).

Kịch bản chẩn đoán các cột feature chết (zero-variance / constant) trong
cache regime 12D/16D và các bảng dữ liệu nền trong dinhsodb.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd


DEFAULT_PARQUET_PATH = Path("cache/regime_stats_12d_MB.parquet")
DEFAULT_DB_CANDIDATES = [Path("dinhso.db"), Path("data/dinhso.db")]


def _resolve_db_path(db_path: Optional[str] = None) -> Optional[Path]:
    """Locate SQLite database file (Tìm file cơ sở dữ liệu SQLite)."""
    if db_path:
        p = Path(db_path)
        return p if p.exists() else None
    for candidate in DEFAULT_DB_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def inspect_regime_parquet(parquet_path: Path) -> Dict[str, Any]:
    """Inspect variance of regime_dim_0..15 in cached parquet (Kiểm tra độ biến thiên regime_dim)."""
    if not parquet_path.exists():
        return {
            "exists": False,
            "path": str(parquet_path),
            "n_rows": 0,
            "dims": {},
            "regime_4_12_dead": [f"regime_dim_{i}" for i in range(4, 13)],
            "regime_4_12_nonzero": False,
        }

    df = pd.read_parquet(parquet_path)
    if "date" in df.columns:
        df = df.sort_values("date").reset_index(drop=True)

    tail60 = df.tail(60)
    dims_report: Dict[str, Dict[str, Any]] = {}
    dead_4_12: List[str] = []

    for idx in range(16):
        col = f"regime_dim_{idx}"
        if col not in df.columns:
            dims_report[col] = {
                "present": False,
                "overall_std": 0.0,
                "last60_std": 0.0,
                "nunique": 0,
            }
            if 4 <= idx <= 12:
                dead_4_12.append(col)
            continue

        s_all = pd.to_numeric(df[col], errors="coerce").dropna()
        s_60 = pd.to_numeric(tail60[col], errors="coerce").dropna()
        overall_std = float(s_all.std(ddof=0)) if len(s_all) > 0 else 0.0
        last60_std = float(s_60.std(ddof=0)) if len(s_60) > 0 else 0.0
        dims_report[col] = {
            "present": True,
            "overall_std": round(overall_std, 8),
            "last60_std": round(last60_std, 8),
            "nunique": int(s_all.nunique()),
            "last60_nunique": int(s_60.nunique()),
            "min": round(float(s_all.min()), 6) if len(s_all) > 0 else None,
            "max": round(float(s_all.max()), 6) if len(s_all) > 0 else None,
        }
        if 4 <= idx <= 12 and last60_std <= 0.0:
            dead_4_12.append(col)

    return {
        "exists": True,
        "path": str(parquet_path),
        "n_rows": int(len(df)),
        "date_min": str(df["date"].min()) if "date" in df.columns and len(df) > 0 else None,
        "date_max": str(df["date"].max()) if "date" in df.columns and len(df) > 0 else None,
        "dims": dims_report,
        "regime_4_12_dead": dead_4_12,
        "regime_4_12_nonzero": len(dead_4_12) == 0,
    }


def inspect_database_tables(db_path: Optional[Path]) -> Dict[str, Any]:
    """Inspect event_feature_cache and regional_astro_cache tables (Kiểm tra bảng astro/event trong DB)."""
    if db_path is None or not db_path.exists():
        return {"exists": False, "path": str(db_path) if db_path else None}

    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        tables = {
            row[0]
            for row in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        event_count = (
            int(cur.execute("SELECT COUNT(*) FROM event_feature_cache").fetchone()[0])
            if "event_feature_cache" in tables
            else None
        )

        astro_info: Dict[str, Any] = {
            "table_exists": "regional_astro_cache" in tables,
            "row_count": 0,
            "sample_bazi_keys": [],
            "has_jieqi_key": False,
            "has_solar_term_key": False,
        }
        if "regional_astro_cache" in tables:
            astro_info["row_count"] = int(
                cur.execute("SELECT COUNT(*) FROM regional_astro_cache").fetchone()[0]
            )
            cols = [
                r[1]
                for r in cur.execute("PRAGMA table_info(regional_astro_cache)").fetchall()
            ]
            astro_info["columns"] = cols
            if "bazi_features" in cols:
                sample_rows = cur.execute(
                    "SELECT bazi_features FROM regional_astro_cache "
                    "WHERE bazi_features IS NOT NULL LIMIT 25"
                ).fetchall()
                seen_keys = set()
                for (raw_val,) in sample_rows:
                    try:
                        parsed = json.loads(raw_val) if isinstance(raw_val, str) else raw_val
                        if isinstance(parsed, dict):
                            seen_keys.update(parsed.keys())
                    except Exception:
                        continue
                astro_info["sample_bazi_keys"] = sorted(seen_keys)
                astro_info["has_jieqi_key"] = "jieqi" in seen_keys
                astro_info["has_solar_term_key"] = "solar_term" in seen_keys

        return {
            "exists": True,
            "path": str(db_path),
            "event_feature_cache_count": event_count,
            "regional_astro_cache": astro_info,
        }
    finally:
        conn.close()


def diagnose_dead_features(
    parquet_path: str | Path = DEFAULT_PARQUET_PATH,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Run full F1-R0 diagnostic and return structured report (Chạy chẩn đoán F1-R0 đầy đủ)."""
    pq_report = inspect_regime_parquet(Path(parquet_path))
    db_report = inspect_database_tables(_resolve_db_path(db_path))
    passed = bool(pq_report.get("regime_4_12_nonzero", False))
    return {
        "passed": passed,
        "parquet": pq_report,
        "database": db_report,
    }


def _print_human_report(report: Dict[str, Any]) -> None:
    """Print readable summary table to stdout (In bảng tóm tắt ra màn hình)."""
    pq = report["parquet"]
    db = report["database"]
    print(f"[F1-R0] Parquet: {pq.get('path')} | rows={pq.get('n_rows')} | range={pq.get('date_min')}..{pq.get('date_max')}")
    print(f"{'Column':<16} {'Overall Std':>14} {'Last60 Std':>14} {'NUnique':>10} {'Last60 NUniq':>13}")
    print("-" * 72)
    for idx in range(16):
        col = f"regime_dim_{idx}"
        info = pq.get("dims", {}).get(col, {})
        print(
            f"{col:<16} "
            f"{info.get('overall_std', 0.0):>14.6f} "
            f"{info.get('last60_std', 0.0):>14.6f} "
            f"{info.get('nunique', 0):>10d} "
            f"{info.get('last60_nunique', 0):>13d}"
        )
    print("-" * 72)
    print(f"[F1-R0] Dead dims in regime_dim_4..12: {pq.get('regime_4_12_dead')}")
    if db.get("exists"):
        astro = db.get("regional_astro_cache", {})
        print(
            f"[F1-R0] DB: {db.get('path')} | event_feature_cache={db.get('event_feature_cache_count')} | "
            f"regional_astro_cache={astro.get('row_count')} | "
            f"has_jieqi={astro.get('has_jieqi_key')} | bazi_keys={astro.get('sample_bazi_keys')}"
        )
    else:
        print("[F1-R0] DB: not found")
    print(f"[F1-R0] STATUS: {'PASS' if report['passed'] else 'FAIL'}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Diagnose dead/constant features (F1-R0)")
    parser.add_argument("--parquet", default=str(DEFAULT_PARQUET_PATH), help="Path to regime parquet")
    parser.add_argument("--db", default=None, help="Path to dinhso.db")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    args = parser.parse_args(argv)

    report = diagnose_dead_features(parquet_path=args.parquet, db_path=args.db)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _print_human_report(report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
