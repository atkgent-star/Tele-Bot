import sys
import os
import json
import logging
from datetime import datetime

# Setup PYTHONPATH internally so it runs correctly anywhere
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.database import (
    SessionLocal,
    SimulatedUser,
    RegionalAstroCache,
    VLTKSignal3D,
    UserVLTKSignal3D,
    DailyDraw,
    DailyDrawMT,
    DailyDrawMN,
    init_db
)
from src.strategy.vltk.bz_time_engine import BaziTimeEngine
from src.strategy.vltk.qm_time_engine import QimenTimeEngine
from src.strategy.vltk.mh_time_engine import MeihuaTimeEngine
from src.strategy.vltk.numerology_engine import NumerologyEngine
from src.strategy.vltk.wuxing_engine import WuxingEngine
from src.strategy.vltk.iching_engine import IchingEngine
from src.strategy.vltk.luoshu_engine import LuoshuEngine
from src.strategy.vltk.meihua_engine import MeihuaEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

def parse_draw_results_3d(prizes_dict):
    """Trích xuất mảng số đuôi 3 chữ số từ kết quả lottery draw"""
    if not prizes_dict:
        return []
    actual_3d = []
    for numbers in prizes_dict.values():
        for num in numbers:
            if len(num) >= 3:
                actual_3d.append(num[-3:])
    return actual_3d

def get_db_winner_5d(prizes_dict):
    """Trích xuất giải đặc biệt 5 chữ số"""
    if not prizes_dict:
        return None
    for prize_name, numbers in prizes_dict.items():
        if 'đặc' in prize_name.lower() or 'đb' in prize_name.lower() or 'db' in prize_name.lower():
            if numbers and len(numbers[0]) >= 5:
                return numbers[0][-5:]
    return None

def backfill_all():
    init_db()
    db = SessionLocal()
    
    logger.info("👥 Đang tải Simulated Users...")
    users = db.query(SimulatedUser).all()
    if not users:
        logger.error("❌ Không tìm thấy Simulated Users. Hãy chạy setup/sync user trước.")
        db.close()
        return
    
    logger.info(f"👥 Đã tìm thấy {len(users)} users.")
    
    # 1. Tải kết quả lottery draw để tính hit_count tự động
    logger.info("📊 Đang tải kết quả lottery draw lịch sử để tính hit_count...")
    draws_lookup_3d = {"MB": {}, "MT": {}, "MN": {}}
    draws_lookup_5d = {"MB": {}, "MT": {}, "MN": {}} # Để sinh base signals
    
    # MB
    mb_draws = db.query(DailyDraw).all()
    for d in mb_draws:
        try:
            p_dict = d.get_all_prizes() if hasattr(d, 'get_all_prizes') else json.loads(d.all_prizes)
            draws_lookup_3d["MB"][d.date] = parse_draw_results_3d(p_dict)
            draws_lookup_5d["MB"][d.date] = get_db_winner_5d(p_dict)
        except Exception as e:
            logger.debug(f"Lỗi parse MB draw {d.date}: {e}")
            
    # MT
    mt_draws = db.query(DailyDrawMT).all()
    for d in mt_draws:
        try:
            p_dict = json.loads(d.all_prizes)
            draws_lookup_3d["MT"][d.date] = parse_draw_results_3d(p_dict)
            draws_lookup_5d["MT"][d.date] = get_db_winner_5d(p_dict)
        except Exception as e:
            logger.debug(f"Lỗi parse MT draw {d.date}: {e}")
            
    # MN
    mn_draws = db.query(DailyDrawMN).all()
    for d in mn_draws:
        try:
            p_dict = json.loads(d.all_prizes)
            draws_lookup_3d["MN"][d.date] = parse_draw_results_3d(p_dict)
            draws_lookup_5d["MN"][d.date] = get_db_winner_5d(p_dict)
        except Exception as e:
            logger.debug(f"Lỗi parse MN draw {d.date}: {e}")
            
    logger.info(f"📊 Đã tải: MB={len(draws_lookup_3d['MB'])}, MT={len(draws_lookup_3d['MT'])}, MN={len(draws_lookup_3d['MN'])} ngày có draw_result.")

    # 2. Lấy danh sách các key đã tồn tại
    logger.info("🔍 Đang quét các signals đã tồn tại trong bảng 3D...")
    existing_user_records = db.query(
        UserVLTKSignal3D.user_id_hash,
        UserVLTKSignal3D.date,
        UserVLTKSignal3D.region,
        UserVLTKSignal3D.engine,
        UserVLTKSignal3D.variant
    ).all()
    existing_user_keys = set(existing_user_records)
    
    existing_base_records = db.query(
        VLTKSignal3D.date,
        VLTKSignal3D.engine,
        VLTKSignal3D.variant
    ).all()
    existing_base_keys = set(existing_base_records)
    
    logger.info(f"🔍 Đã tìm thấy {len(existing_user_keys)} user signals, {len(existing_base_keys)} base signals.")

    # 3. Quét RegionalAstroCache để backfill
    logger.info("⏳ Đang tải toàn bộ dữ liệu từ RegionalAstroCache (11 năm)...")
    astro_cache = db.query(RegionalAstroCache).all()
    total_cache = len(astro_cache)
    logger.info(f"⏳ Tìm thấy {total_cache} records ngày x miền.")

    new_user_signals = []
    new_base_signals = []
    skipped_count = 0
    processed_count = 0
    
    for idx, row in enumerate(astro_cache):
        processed_count += 1
        if processed_count % 1000 == 0:
            logger.info(f"⏳ Đang xử lý: {processed_count}/{total_cache}...")
            
        date_str = row.date
        region = row.region
        
        # Parse Bazi features
        try:
            bazi_data = json.loads(row.bazi_features) if row.bazi_features else {}
        except Exception:
            bazi_data = {}
            
        # Parse Qimen features
        try:
            qimen_data = json.loads(row.qimen_features) if row.qimen_features else {}
        except Exception:
            qimen_data = {}
            
        # 3.1 Bát Tự Engine (BZ-Time)
        bz_res = BaziTimeEngine.generate_signals_3d(bazi_data)
        
        # 3.2 Kỳ Môn Engine (QM-Time)
        qm_res = QimenTimeEngine.generate_signals_3d(qimen_data)
        
        # 3.3 Mai Hoa Engine (MH-Time)
        mh_res = MeihuaTimeEngine.generate_signals_3d(date_str, region)
        
        actual_3d = draws_lookup_3d[region].get(date_str, None)
        
        # User Signals (M2)
        for user in users:
            uid = user.user_id_hash
            
            # BZ-Time
            bz_key = (uid, date_str, region, "BZ-Time", "DayHour_3D")
            if bz_res.get("signals") and bz_key not in existing_user_keys:
                sig_list = bz_res["signals"]
                hit_count = sum(actual_3d.count(num) for num in sig_list) if actual_3d is not None else -1
                new_user_signals.append(UserVLTKSignal3D(
                    user_id_hash=uid, date=date_str, region=region,
                    engine="BZ-Time", variant="DayHour_3D",
                    signal_list=json.dumps(sig_list), hit_count=hit_count
                ))
            else:
                skipped_count += 1
                
            # QM-Time
            qm_key = (uid, date_str, region, "QM-Time", "DoorStar_3D")
            if qm_res.get("signals") and qm_key not in existing_user_keys:
                sig_list = qm_res["signals"]
                hit_count = sum(actual_3d.count(num) for num in sig_list) if actual_3d is not None else -1
                new_user_signals.append(UserVLTKSignal3D(
                    user_id_hash=uid, date=date_str, region=region,
                    engine="QM-Time", variant="DoorStar_3D",
                    signal_list=json.dumps(sig_list), hit_count=hit_count
                ))
            else:
                skipped_count += 1
                
            # MH-Time
            mh_key = (uid, date_str, region, "MH-Time", "TiênThiên_3D")
            if mh_res.get("signals") and mh_key not in existing_user_keys:
                sig_list = mh_res["signals"]
                hit_count = sum(actual_3d.count(num) for num in sig_list) if actual_3d is not None else -1
                new_user_signals.append(UserVLTKSignal3D(
                    user_id_hash=uid, date=date_str, region=region,
                    engine="MH-Time", variant="TiênThiên_3D",
                    signal_list=json.dumps(sig_list), hit_count=hit_count
                ))
            else:
                skipped_count += 1

        # -------------------------------------------------------------
        # Base Signals (M3) được xử lý sau, bên ngoài vòng lặp astro_cache
        # -------------------------------------------------------------
        if len(new_user_signals) >= 5000:
            db.bulk_save_objects(new_user_signals)
            db.commit()
            logger.info(f"📥 Đã lưu thêm {len(new_user_signals)} User Signals 3D mới vào DB...")
            new_user_signals = []

    if new_user_signals:
        db.bulk_save_objects(new_user_signals)
        db.commit()
        logger.info(f"📥 Đã lưu thêm {len(new_user_signals)} User Signals 3D mới cuối cùng vào DB.")
        
    logger.info("=" * 60)
    logger.info("🚀 BẮT ĐẦU BACKFILL BASE SIGNALS 3D (M3)...")
    
    # Tạo M3 Base Signals từ kết quả 5D của ngày T-1 (Chỉ dùng MB làm chuẩn hệ quy chiếu)
    region = "MB"
    dates = sorted(draws_lookup_5d[region].keys())
    for i in range(1, len(dates)):
        date_str = dates[i]
        prev_date = dates[i-1]
        seed_5d = draws_lookup_5d[region][prev_date]
        
        if not seed_5d or len(seed_5d) != 5:
            continue
            
        actual_3d = draws_lookup_3d[region].get(date_str, [])
        
        # Khởi tạo các engine
        engines_res = [
            NumerologyEngine.generate_signals_3d(seed_5d),
            WuxingEngine.generate_signals_3d(seed_5d),
            IchingEngine.generate_signals_3d(seed_5d),
            LuoshuEngine.generate_signals_3d(seed_5d),
            MeihuaEngine.generate_signals_3d(seed_5d)
        ]
        
        for res in engines_res:
            if not res.get("signals"):
                continue
            
            engine_name = res["engine"]
            variant = res["variant"]
            sig_dict = res["signals"]
            # Tính hit count 3D
            hit_count = 0
            if isinstance(sig_dict, dict):
                sig_list = list(sig_dict.keys())
            else:
                sig_list = sig_dict
            
            hit_count = sum(actual_3d.count(num) for num in sig_list) if actual_3d else 0
            
            key = (date_str, engine_name, variant)
            if key not in existing_base_keys:
                new_base_signals.append(VLTKSignal3D(
                    date=date_str,
                    engine=engine_name,
                    variant=variant,
                    signal_list=json.dumps(sig_dict),
                    hit_count=hit_count
                ))

        if len(new_base_signals) >= 5000:
            db.bulk_save_objects(new_base_signals)
            db.commit()
            logger.info(f"📥 Đã lưu thêm {len(new_base_signals)} Base Signals 3D (M3) mới vào DB...")
            new_base_signals = []

    if new_base_signals:
        db.bulk_save_objects(new_base_signals)
        db.commit()
        logger.info(f"📥 Đã lưu thêm {len(new_base_signals)} Base Signals 3D (M3) mới cuối cùng vào DB.")
        
    logger.info("=" * 60)
    logger.info(f"🎉 HOÀN THÀNH BACKFILL TÍN HIỆU VLTK 3D!")
    logger.info(f"Tổng số bản ghi cache quét qua: {processed_count}")
    logger.info(f"Số lượng bản ghi mới đã tạo thành công: {db.query(UserVLTKSignal3D).count()}")
    logger.info("=" * 60)
    
    db.close()

def export_to_parquet_3d():
    """Dump toàn bộ Signals 3D từ SQLite ra Parquet cho ML."""
    import pandas as pd
    from src.data.database import UserVLTKSignal3D, VLTKSignal3D
    db = SessionLocal()
    
    os.makedirs("docs/data", exist_ok=True)
    
    m2_records = db.query(UserVLTKSignal3D).all()
    m2_data = [{
        "user_id_hash": r.user_id_hash,
        "date": r.date,
        "region": r.region,
        "engine": r.engine,
        "variant": r.variant,
        "signal_list": r.signal_list,
        "hit_count": r.hit_count
    } for r in m2_records]
    if m2_data:
        pd.DataFrame(m2_data).to_parquet("docs/data/m2_signals_3d.parquet", index=False)
    
    m3_records = db.query(VLTKSignal3D).all()
    m3_data = [{
        "date": r.date,
        "engine": r.engine,
        "variant": r.variant,
        "signal_list": r.signal_list,
        "hit_count": r.hit_count
    } for r in m3_records]
    if m3_data:
        pd.DataFrame(m3_data).to_parquet("docs/data/m3_signals_3d.parquet", index=False)
    
    db.close()
    logger.info("✅ Đã export Parquet 3D thành công.")

if __name__ == "__main__":
    backfill_all()
    export_to_parquet_3d()
