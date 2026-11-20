"""
Daily VLTK Signal Generator (Module M3 Autoregressive Engine)
Tự động sinh tín hiệu cho 5 Base Engines (NUM, WX, LS, MH, IC) từ Giải Đặc Biệt ngày T-1.
Hỗ trợ cả hàm gọi nội bộ và chạy CLI trong Orchestrator hàng ngày.
"""

import os
import sys
import json
import logging
import argparse
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

# Đảm bảo đường dẫn workspace gốc
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.database import SessionLocal, VLTKSignal, DailyDraw, DailyDrawMT, DailyDrawMN, init_db
from src.strategy.vltk.numerology_engine import NumerologyEngine
from src.strategy.vltk.wuxing_engine import WuxingEngine
from src.strategy.vltk.luoshu_engine import LuoshuEngine
from src.strategy.vltk.meihua_engine import MeihuaEngine
from src.strategy.vltk.iching_engine import IchingEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("generate_daily_vltk")

ENGINES = [
    NumerologyEngine,
    WuxingEngine,
    LuoshuEngine,
    MeihuaEngine,
    IchingEngine
]

def extract_special_prize(all_prizes_raw: Any) -> Optional[str]:
    """Trích xuất chuỗi 5 chữ số Giải Đặc Biệt từ raw prizes"""
    if not all_prizes_raw:
        return None
    try:
        p_dict = json.loads(all_prizes_raw) if isinstance(all_prizes_raw, str) else all_prizes_raw
        if isinstance(p_dict, dict):
            # Format MB: {"db": ["12345"], ...}
            for k in ["db", "gdb", "special", "DB", "GDB"]:
                if k in p_dict and p_dict[k]:
                    val = str(p_dict[k][0]).strip()
                    if len(val) >= 5:
                        return val[-5:]
            # Format MT/MN hoặc key số
            if "0" in p_dict and p_dict["0"]:
                val = str(p_dict["0"][0]).strip()
                if len(val) >= 5:
                    return val[-5:]
        elif isinstance(p_dict, list) and p_dict:
            val = str(p_dict[0]).strip()
            if len(val) >= 5:
                return val[-5:]
    except Exception as e:
        logger.debug(f"Không thể trích xuất Giải ĐB: {e}")
    return None

def extract_2d_tokens(all_prizes_raw: Any) -> List[str]:
    """Trích xuất danh sách số 2D đuôi từ bảng kết quả quay thưởng"""
    tokens = []
    if not all_prizes_raw:
        return tokens
    try:
        p_dict = json.loads(all_prizes_raw) if isinstance(all_prizes_raw, str) else all_prizes_raw
        if isinstance(p_dict, dict):
            for nums in p_dict.values():
                for n in nums:
                    n_str = str(n).strip()
                    if len(n_str) >= 2:
                        tokens.append(n_str[-2:])
        elif isinstance(p_dict, list):
            for n in p_dict:
                n_str = str(n).strip()
                if len(n_str) >= 2:
                    tokens.append(n_str[-2:])
    except Exception:
        pass
    return tokens

def generate_daily_vltk_signals(
    target_date: str,
    prev_special: str,
    region: str = "MB",
    actual_2d: Optional[List[str]] = None,
    db: Optional[Any] = None
) -> List[Dict[str, Any]]:
    """
    Hàm lõi sinh tín hiệu M3 cho 5 Base Engines.
    Trả về danh sách 5 bản ghi và tự động lưu vào DB nếu có session.
    """
    results = []
    if not prev_special or len(prev_special) < 5:
        logger.warning(f"Giải ĐB không hợp lệ ({prev_special}) cho ngày {target_date} ({region})")
        return results

    seed_5d = prev_special[-5:]
    
    for engine_cls in ENGINES:
        res = engine_cls.generate_signals(seed_5d)
        engine_name = res.get("engine")
        variant = res.get("variant", "default")
        signals_dict = res.get("signals", {})
        
        # Tính toán hit_count nếu đã có kết quả ngày target_date
        if actual_2d is not None and len(actual_2d) > 0:
            sigs = list(signals_dict.keys()) if isinstance(signals_dict, dict) else list(signals_dict)
            hit_count = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs)
        else:
            hit_count = -1 # Pending settlement

        record_data = {
            "date": target_date,
            "region": region,
            "engine": engine_name,
            "variant": variant,
            "signals": signals_dict,
            "signal_list": json.dumps(signals_dict),
            "confidence": 0.0,
            "hit_count": hit_count
        }
        results.append(record_data)

    if db is not None:
        save_signals_to_db(db, results)

    return results

def save_signals_to_db(db, signals_data: List[Dict[str, Any]]):
    """Lưu danh sách signals vào table_vltk_signals (Upsert chuẩn xác)"""
    for sig in signals_data:
        existing = db.query(VLTKSignal).filter(
            VLTKSignal.date == sig["date"],
            VLTKSignal.region == sig["region"],
            VLTKSignal.engine == sig["engine"],
            VLTKSignal.variant == sig["variant"]
        ).first()

        if existing:
            existing.signal_list = sig["signal_list"]
            if sig["hit_count"] != -1:
                existing.hit_count = sig["hit_count"]
        else:
            new_record = VLTKSignal(
                date=sig["date"],
                region=sig["region"],
                engine=sig["engine"],
                variant=sig["variant"],
                signal_list=sig["signal_list"],
                confidence=sig["confidence"],
                hit_count=sig["hit_count"]
            )
            db.add(new_record)
    db.commit()

def generate_recent_vltk(days: int = 7, region: str = "MB") -> int:
    """Quét các ngày gần nhất để sinh tín hiệu VLTK tự động"""
    init_db()
    db = SessionLocal()
    total_generated = 0
    try:
        # Chọn bảng DailyDraw theo vùng
        if region == "MT":
            draw_model = DailyDrawMT
        elif region == "MN":
            draw_model = DailyDrawMN
        else:
            draw_model = DailyDraw

        # Lấy lịch sử quay thưởng được sắp xếp theo ngày tăng dần
        draws = db.query(draw_model).order_by(draw_model.date.asc()).all()
        if not draws:
            logger.warning(f"Không có dữ liệu quay thưởng trong DB cho vùng {region}.")
            return 0

        draw_dict = {d.date: d for d in draws}
        sorted_dates = sorted(draw_dict.keys())

        # Lấy N ngày gần nhất
        if days > 0 and len(sorted_dates) > days:
            process_dates = sorted_dates[-days:]
        else:
            process_dates = sorted_dates

        logger.info(f"🔄 Đang sinh VLTK cho {len(process_dates)} ngày gần nhất ({region})...")

        for idx, d_str in enumerate(process_dates):
            # Tìm ngày T-1 tương ứng trong toàn bộ lịch sử
            global_idx = sorted_dates.index(d_str)
            if global_idx == 0:
                continue

            prev_date_str = sorted_dates[global_idx - 1]
            prev_draw = draw_dict[prev_date_str]
            prev_special = extract_special_prize(prev_draw.all_prizes)

            if not prev_special:
                continue

            # Kết quả thực tế ngày hôm nay (nếu có)
            curr_draw = draw_dict[d_str]
            actual_2d = extract_2d_tokens(curr_draw.all_prizes)

            sigs = generate_daily_vltk_signals(
                target_date=d_str,
                prev_special=prev_special,
                region=region,
                actual_2d=actual_2d,
                db=db
            )
            total_generated += len(sigs)

        # Sinh tín hiệu cho ngày mai (Inference Date) nếu hôm nay đã có kết quả
        latest_date_str = sorted_dates[-1]
        latest_draw = draw_dict[latest_date_str]
        latest_special = extract_special_prize(latest_draw.all_prizes)
        
        if latest_special:
            try:
                dt_latest = datetime.strptime(latest_date_str, "%Y-%m-%d")
                tomorrow_str = (dt_latest + timedelta(days=1)).strftime("%Y-%m-%d")
                sigs_tomorrow = generate_daily_vltk_signals(
                    target_date=tomorrow_str,
                    prev_special=latest_special,
                    region=region,
                    actual_2d=None,
                    db=db
                )
                total_generated += len(sigs_tomorrow)
                logger.info(f"🔮 Đã sinh sẵn tín hiệu M3 cho ngày mai ({tomorrow_str}, {region})!")
            except Exception as e:
                logger.warning(f"Lỗi sinh tín hiệu ngày mai: {e}")

        logger.info(f"✅ Hoàn tất sinh {total_generated} bản ghi VLTK cho vùng {region}.")
    finally:
        db.close()

    return total_generated

def main():
    parser = argparse.ArgumentParser(description="Daily VLTK Generator (Module M3)")
    parser.add_argument("--days", type=int, default=7, help="Số ngày gần nhất cần sinh (default 7)")
    parser.add_argument("--region", type=str, default="MB", help="Mã vùng: MB, MT, MN (default MB)")
    parser.add_argument("--test", action="store_true", help="Chạy thử nghiệm kiểm tra không ghi DB")
    args = parser.parse_args()

    if args.test:
        test_res = generate_daily_vltk_signals("2026-11-08", "82934", region="MB")
        print(f"Test generated {len(test_res)} signals successfully:")
        for r in test_res:
            print(f"  - {r['engine']} ({r['variant']}): {len(r['signals'])} tokens")
        return

    generate_recent_vltk(days=args.days, region=args.region)

if __name__ == "__main__":
    main()

