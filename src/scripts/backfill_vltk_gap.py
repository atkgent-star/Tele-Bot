"""
Backfill VLTK Gap (Module M3 Autoregressive Engine)
Bù đắp khoảng trống dữ liệu từ 2026-06-15 đến ngày hiện tại cho table_vltk_signals.
"""

import os
import sys
import json
import logging
from datetime import datetime

# Đảm bảo đường dẫn workspace gốc
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.database import SessionLocal, VLTKSignal, DailyDraw, init_db
from src.scripts.generate_daily_vltk import generate_daily_vltk_signals, extract_special_prize, extract_2d_tokens

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("backfill_vltk_gap")

def backfill_m3_gap(start_date: str = "2026-06-15", region: str = "MB") -> int:
    init_db()
    db = SessionLocal()
    total_added = 0
    try:
        # Lấy toàn bộ lịch sử quay thưởng MB
        draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
        draw_dict = {d.date: d for d in draws}
        sorted_dates = sorted(draw_dict.keys())

        logger.info(f"Đã tải {len(draws)} kỳ quay thưởng từ DailyDraw ({region}).")

        # Lọc các ngày cần backfill (từ start_date)
        gap_dates = [d for d in sorted_dates if d >= start_date]
        logger.info(f"Phát hiện {len(gap_dates)} ngày cần kiểm tra và backfill (từ {start_date})...")

        for d_str in gap_dates:
            global_idx = sorted_dates.index(d_str)
            if global_idx == 0:
                continue

            prev_date_str = sorted_dates[global_idx - 1]
            prev_draw = draw_dict[prev_date_str]
            prev_special = extract_special_prize(prev_draw.all_prizes)

            if not prev_special:
                continue

            curr_draw = draw_dict[d_str]
            actual_2d = extract_2d_tokens(curr_draw.all_prizes)

            sigs = generate_daily_vltk_signals(
                target_date=d_str,
                prev_special=prev_special,
                region=region,
                actual_2d=actual_2d,
                db=db
            )
            total_added += len(sigs)

        db.commit()
        
        # Đếm tổng số bản ghi sau khi backfill
        total_rows = db.query(VLTKSignal).count()
        gap_rows = db.query(VLTKSignal).filter(VLTKSignal.date >= start_date).count()
        logger.info(f"✅ Hoàn tất Backfill: Thêm {total_added} bản ghi. Tổng số dòng trong table_vltk_signals: {total_rows} ({gap_rows} dòng từ {start_date}).")
        return total_rows
    finally:
        db.close()

if __name__ == "__main__":
    backfill_m3_gap()

