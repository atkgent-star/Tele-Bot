"""
Settlement Updater for VLTK Signals (table_user_vltk_signals and table_vltk_signals)
Đối soát tín hiệu VLTK với kết quả quay thưởng thực tế (DailyDraw) và cập nhật hit_count.

Usage:
    python -m src.scripts.settle_vltk_signals --all
    python -m src.scripts.settle_vltk_signals --days 30
    python -m src.scripts.settle_vltk_signals --today
"""

import os
import sys
import json
import logging
import argparse
from datetime import datetime
from sqlalchemy import text

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.data.database import SessionLocal, DailyDraw, DailyDrawMT, DailyDrawMN

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def parse_draw_2d(prizes_dict):
    """Trích xuất danh sách các số 2 chữ số từ kết quả mở thưởng."""
    if not prizes_dict:
        return []
    actual_2d = []
    if isinstance(prizes_dict, str):
        try:
            prizes_dict = json.loads(prizes_dict)
        except Exception:
            return []
    for numbers in prizes_dict.values():
        if isinstance(numbers, list):
            for num in numbers:
                s = str(num).strip()
                if len(s) >= 2:
                    actual_2d.append(s[-2:])
        elif isinstance(numbers, str):
            s = numbers.strip()
            if len(s) >= 2:
                actual_2d.append(s[-2:])
    return actual_2d


def build_draws_lookup(db):
    """Nạp kết quả Match từ DailyDraw (MB, MT, MN) vào bộ nhớ để tra cứu nhanh."""
    lookup = {"MB": {}, "MT": {}, "MN": {}}

    # MB
    for d in db.query(DailyDraw).all():
        try:
            p_dict = d.get_all_prizes() if hasattr(d, 'get_all_prizes') else json.loads(d.all_prizes)
            lookup["MB"][d.date] = parse_draw_2d(p_dict)
        except Exception:
            pass

    # MT
    for d in db.query(DailyDrawMT).all():
        try:
            p_dict = json.loads(d.all_prizes) if isinstance(d.all_prizes, str) else d.all_prizes
            lookup["MT"][d.date] = parse_draw_2d(p_dict)
        except Exception:
            pass

    # MN
    for d in db.query(DailyDrawMN).all():
        try:
            p_dict = json.loads(d.all_prizes) if isinstance(d.all_prizes, str) else d.all_prizes
            lookup["MN"][d.date] = parse_draw_2d(p_dict)
        except Exception:
            pass

    logger.info(f"📊 Đã nạp draws lookup: MB={len(lookup['MB'])}, MT={len(lookup['MT'])}, MN={len(lookup['MN'])} ngày.")
    return lookup


def settle_table(db, table_name: str, draws_lookup: dict, date_filter: str = ""):
    """Đối soát và cập nhật hit_count cho bảng chỉ định."""
    from sqlalchemy import inspect
    insp = inspect(db.bind)
    cols = [c['name'] for c in insp.get_columns(table_name)]
    has_region = 'region' in cols

    if has_region:
        query_str = f"SELECT id, date, region, signal_list FROM {table_name} WHERE hit_count = -1"
    else:
        query_str = f"SELECT id, date, 'MB' AS region, signal_list FROM {table_name} WHERE hit_count = -1"

    if date_filter:
        query_str += f" AND {date_filter}"

    unsettled = db.execute(text(query_str)).fetchall()
    logger.info(f"🔍 [{table_name}] Tìm thấy {len(unsettled)} dòng chưa đối soát (hit_count = -1).")

    if not unsettled:
        return 0

    updates = []
    settled_count = 0
    skipped_no_draw = 0

    max_dates = {reg: max(draws_lookup[reg].keys()) for reg in draws_lookup if draws_lookup[reg]}

    for row in unsettled:
        row_id, date_str, region, sig_json = row
        actual_2d = draws_lookup.get(region, {}).get(date_str)
        max_draw_date = max_dates.get(region, "")

        if actual_2d is None:
            if max_draw_date and date_str <= max_draw_date:
                # Ngày quá khứ nhưng không có kỳ quay thưởng (nghỉ Tết, giãn cách xã hội Covid-19) -> hits = 0
                hits = 0
            else:
                skipped_no_draw += 1
                continue
        else:
            try:
                signals = json.loads(sig_json) if isinstance(sig_json, str) else (sig_json or [])
                if isinstance(signals, dict):
                    sigs = list(signals.keys())
                elif isinstance(signals, list):
                    sigs = signals
                else:
                    sigs = []
                # Đếm số nháy Hit (Combo tô 2 số)
                hits = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs)
            except Exception:
                hits = 0

        updates.append({"row_id": row_id, "hits": hits})
        settled_count += 1

        if len(updates) >= 5000:
            _execute_batch_update(db, table_name, updates)
            logger.info(f"  -> Đã cập nhật {settled_count}/{len(unsettled)} dòng...")
            updates = []

    if updates:
        _execute_batch_update(db, table_name, updates)

    logger.info(
        f"✅ [{table_name}] Hoàn tất: đã đối soát {settled_count} dòng | "
        f"Bỏ qua {skipped_no_draw} dòng chưa có kết quả quay thưởng."
    )
    return settled_count


def _execute_batch_update(db, table_name: str, updates: list):
    """Thực thi cập nhật theo Combo bằng transaction nhanh."""
    update_sql = text(f"UPDATE {table_name} SET hit_count = :hits WHERE id = :row_id")
    db.execute(update_sql, updates)
    db.commit()


def main():
    parser = argparse.ArgumentParser(description="VLTK Signals Settlement Updater")
    parser.add_argument("--days", type=int, default=0, help="Số ngày gần nhất cần đối soát (0 = toàn bộ)")
    parser.add_argument("--all", action="store_true", help="Đối soát toàn bộ lịch sử có kết quả mở thưởng")
    parser.add_argument("--today", action="store_true", help="Chỉ đối soát ngày hôm nay")
    args = parser.parse_args()

    date_filter = "date <= date('now')"
    if args.today:
        today_str = datetime.now().strftime("%Y-%m-%d")
        date_filter = f"date = '{today_str}'"
    elif args.days > 0:
        date_filter = f"date >= date('now', '-{args.days} days') AND date <= date('now')"
    elif args.all:
        date_filter = "date <= date('now')"

    db = SessionLocal()
    try:
        draws = build_draws_lookup(db)
        # Settle table_user_vltk_signals
        settle_table(db, "table_user_vltk_signals", draws, date_filter)
        # Settle table_vltk_signals
        settle_table(db, "table_vltk_signals", draws, date_filter)
    finally:
        db.close()


if __name__ == "__main__":
    main()
