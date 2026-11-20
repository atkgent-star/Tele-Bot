# -*- coding: utf-8 -*-
"""
freshness_guard.py — Pre-Inference Data Freshness & Pipeline Integrity Guard (Sprint 60 / REC-30).
=================================================================================================
Đảm bảo 100% tính tươi mới của dữ liệu trước khi bước vào quy trình suy luận (Inference):
1. Kiểm tra cache/regime_stats_12d_MB.parquet có tồn tại và khớp ngày quay mới nhất.
2. Kiểm tra table_vltk_signals và table_user_vltk_signals trong SignalDB / SQLite
   (cả MAX(date) lẫn các dòng chưa đối soát hit_count == -1 cho kỳ đã quay).
3. Tự động làm mới dữ liệu khi check_only=False và cung cấp CLI --check-only.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import subprocess
import sys
from datetime import datetime
from typing import List, Optional, Tuple

logger = logging.getLogger("FreshnessGuard")


def _get_latest_draw_date(db_path: str = "dinhso.db") -> Optional[str]:
    """Query MAX(date) from daily_draws (Bảng daily_draws lưu trữ kết quả MB chuẩn)."""
    if not os.path.exists(db_path):
        return None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='daily_draws'")
        if not cursor.fetchone():
            conn.close()
            return None
        cursor.execute("SELECT MAX(date) FROM daily_draws")
        row = cursor.fetchone()
        conn.close()
        return str(row[0]) if row and row[0] else None
    except Exception as e:
        logger.debug(f"[FRESHNESS] Lỗi truy vấn MAX(date) từ daily_draws: {e}")
        return None


def _table_columns(cursor: sqlite3.Cursor, table_name: str) -> set[str]:
    cursor.execute(f"PRAGMA table_info({table_name})")
    return {str(r[1]) for r in cursor.fetchall()}


def check_data_freshness(
    latest_draw_date: Optional[str] = None,
    cache_dir: str = "cache",
    db_path: str = "dinhso.db"
) -> Tuple[bool, List[str]]:
    """
    Kiểm tra tính tươi mới của dữ liệu trước khi chạy inference (REC-30).

    Args:
        latest_draw_date: Ngày quay mới nhất (YYYY-MM-DD). Nếu None sẽ tự đọc từ daily_draws.
        cache_dir: Thư mục cache chứa parquet.
        db_path: Đường dẫn SQLite database.

    Returns:
        (is_fresh: bool, missing_or_stale_artifacts: List[str])
    """
    if latest_draw_date is None:
        latest_draw_date = _get_latest_draw_date(db_path)

    missing: List[str] = []

    # 1. Kiểm tra file regime parquet
    regime_file = os.path.join(cache_dir, "regime_stats_12d_MB.parquet")
    if not os.path.exists(regime_file):
        logger.warning(f"[FRESHNESS] Thiếu file regime parquet: {regime_file}")
        missing.append("regime_stats_12d_MB.parquet")
    else:
        try:
            if os.path.getsize(regime_file) == 0:
                missing.append("regime_stats_12d_MB.parquet")
            else:
                import pandas as pd
                df_regime = pd.read_parquet(regime_file)
                if df_regime.empty:
                    missing.append("regime_stats_12d_MB.parquet")
                elif "date" in df_regime.columns and latest_draw_date:
                    max_date = str(df_regime["date"].max())
                    if max_date < latest_draw_date:
                        logger.warning(
                            f"[FRESHNESS] Regime parquet cũ: max_date={max_date} < latest={latest_draw_date}"
                        )
                        missing.append("regime_stats_12d_MB.parquet")
        except Exception as e:
            logger.warning(f"[FRESHNESS] Lỗi kiểm tra regime parquet: {e}")
            missing.append("regime_stats_12d_MB.parquet")

    # 2. Kiểm tra dữ liệu VLTK trong SQLite (MAX(date) và unsettled hit_count = -1)
    if os.path.exists(db_path) and latest_draw_date:
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cursor.fetchall()}
            has_daily_draws = "daily_draws" in tables

            for tbl in ["table_vltk_signals", "vltk_signals", "table_user_vltk_signals", "user_vltk_signals"]:
                if tbl not in tables:
                    continue
                cols = _table_columns(cursor, tbl)
                has_region = "region" in cols
                stale_found = False

                # Check MAX(date)
                try:
                    if has_region:
                        cursor.execute(f"SELECT MAX(date) FROM {tbl} WHERE region = 'MB'")
                    else:
                        cursor.execute(f"SELECT MAX(date) FROM {tbl}")
                    row = cursor.fetchone()
                    max_d = row[0] if row and row[0] else ""
                    if not max_d or str(max_d) < latest_draw_date:
                        stale_found = True
                except Exception:
                    pass

                # Check unsettled rows with hit_count = -1 for drawn dates in recent 30d window
                # (Kiểm tra các dòng chưa đối soát cho ngày đã quay trong 30 ngày gần nhất)
                if not stale_found and "hit_count" in cols:
                    try:
                        if has_daily_draws:
                            if has_region:
                                cursor.execute(
                                    f"SELECT COUNT(*) FROM {tbl} t "
                                    f"INNER JOIN daily_draws d ON t.date = d.date "
                                    f"WHERE t.region = 'MB' AND t.date <= ? "
                                    f"AND t.date >= date(?, '-30 days') AND t.hit_count = -1",
                                    (latest_draw_date, latest_draw_date),
                                )
                            else:
                                cursor.execute(
                                    f"SELECT COUNT(*) FROM {tbl} t "
                                    f"INNER JOIN daily_draws d ON t.date = d.date "
                                    f"WHERE t.date <= ? AND t.date >= date(?, '-30 days') AND t.hit_count = -1",
                                    (latest_draw_date, latest_draw_date),
                                )
                        else:
                            if has_region:
                                cursor.execute(
                                    f"SELECT COUNT(*) FROM {tbl} WHERE region = 'MB' AND date <= ? AND hit_count = -1",
                                    (latest_draw_date,),
                                )
                            else:
                                cursor.execute(
                                    f"SELECT COUNT(*) FROM {tbl} WHERE date <= ? AND hit_count = -1",
                                    (latest_draw_date,),
                                )
                        unsettled_cnt = int(cursor.fetchone()[0] or 0)
                        if unsettled_cnt > 0:
                            logger.warning(f"[FRESHNESS] {tbl} có {unsettled_cnt} dòng hit_count=-1 chưa đối soát.")
                            stale_found = True
                    except Exception as _u_err:
                        logger.debug(f"[FRESHNESS] Lỗi kiểm tra hit_count cho {tbl}: {_u_err}")

                if stale_found and tbl not in missing:
                    missing.append(tbl)

            conn.close()
        except Exception as db_err:
            logger.debug(f"[FRESHNESS] Kiểm tra DB SQLite gặp lỗi: {db_err}")

    is_fresh = len(missing) == 0
    return is_fresh, missing


def ensure_pre_inference_freshness(
    check_only: bool = False,
    latest_draw_date: Optional[str] = None,
    cache_dir: str = "cache",
    db_path: str = "dinhso.db"
) -> bool:
    """
    Người gác cổng tiền suy luận (Pre-Inference Gate).
    Nếu check_only=False và phát hiện dữ liệu stale, tự động gọi scripts làm mới.
    """
    if not latest_draw_date:
        latest_draw_date = _get_latest_draw_date(db_path) or datetime.now().strftime("%Y-%m-%d")

    is_fresh, missing = check_data_freshness(latest_draw_date, cache_dir, db_path)
    if not is_fresh:
        logger.warning(f"[FRESHNESS-GATE] Phát hiện dữ liệu chưa tươi mới ({latest_draw_date}): {missing}")
        if check_only:
            return False

        # Auto-refresh order: generate daily VLTK BEFORE settle_vltk_signals so new rows are settled too
        # (Sinh VLTK trước rồi mới chạy settle để không bỏ sót dòng hit_count=-1 vừa tạo)
        needs_vltk = any(m in missing for m in ("table_vltk_signals", "vltk_signals", "table_user_vltk_signals", "user_vltk_signals"))
        if needs_vltk:
            logger.info("[FRESHNESS-GATE] Tự động chạy generate_daily_vltk và settle_vltk_signals...")
            subprocess.run([sys.executable, "-m", "src.scripts.generate_daily_vltk", "--days", "7", "--region", "MB"], check=False)
            subprocess.run([sys.executable, "-m", "src.scripts.settle_vltk_signals", "--days", "30"], check=False)

        if "regime_stats_12d_MB.parquet" in missing:
            logger.info("[FRESHNESS-GATE] Tự động chạy build_regime_stats_cache...")
            subprocess.run([sys.executable, "-m", "src.scripts.build_regime_stats_cache"], check=False)

        is_fresh, remaining = check_data_freshness(latest_draw_date, cache_dir, db_path)
        if is_fresh:
            logger.info(f"✅ [FRESHNESS-GATE] Đã tự động làm mới xong cho ngày {latest_draw_date}.")
        else:
            logger.warning(f"⚠️ [FRESHNESS-GATE] Sau auto-refresh vẫn còn thiếu/stale: {remaining}")
        return is_fresh

    logger.info(f"✅ [FRESHNESS-GATE] Dữ liệu hoàn toàn tươi mới cho ngày {latest_draw_date}.")
    return True


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Pre-Inference Data Freshness Guard")
    parser.add_argument("--check-only", action="store_true", help="Chỉ kiểm tra, không tự động làm mới")
    parser.add_argument("--date", default=None, help="Ngày quay mới nhất cần đối chiếu (YYYY-MM-DD)")
    args = parser.parse_args()

    latest_d = args.date or _get_latest_draw_date("dinhso.db") or datetime.now().strftime("%Y-%m-%d")
    ok = ensure_pre_inference_freshness(check_only=args.check_only, latest_draw_date=latest_d)
    _, rem = check_data_freshness(latest_d)
    print(json.dumps({"is_fresh": ok, "latest_draw_date": latest_d, "missing": rem}, ensure_ascii=False))
    sys.exit(0 if ok else 1)
