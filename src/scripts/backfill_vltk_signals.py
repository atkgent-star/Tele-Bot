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
    UserVLTKSignal,
    DailyDraw,
    DailyDrawMT,
    DailyDrawMN,
    init_db
)
from src.strategy.vltk.bz_time_engine import BaziTimeEngine
from src.strategy.vltk.qm_time_engine import QimenTimeEngine
from src.strategy.vltk.mh_time_engine import MeihuaTimeEngine
from src.strategy.vltk.bz_personal_engine import BaziPersonalEngine
from src.strategy.vltk.qm_personal_engine import QimenPersonalEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

def parse_draw_results(prizes_dict):
    """Trích xuất mảng số đuôi 2 chữ số từ kết quả lottery draw"""
    if not prizes_dict:
        return []
    actual_2d = []
    for numbers in prizes_dict.values():
        for num in numbers:
            if len(num) >= 2:
                actual_2d.append(num[-2:])
    return actual_2d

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
    draws_lookup = {"MB": {}, "MT": {}, "MN": {}}
    
    # MB
    mb_draws = db.query(DailyDraw).all()
    for d in mb_draws:
        try:
            p_dict = d.get_all_prizes() if hasattr(d, 'get_all_prizes') else json.loads(d.all_prizes)
            draws_lookup["MB"][d.date] = parse_draw_results(p_dict)
        except Exception as e:
            logger.debug(f"Lỗi parse MB draw {d.date}: {e}")
            
    # MT
    mt_draws = db.query(DailyDrawMT).all()
    for d in mt_draws:
        try:
            p_dict = json.loads(d.all_prizes)
            draws_lookup["MT"][d.date] = parse_draw_results(p_dict)
        except Exception as e:
            logger.debug(f"Lỗi parse MT draw {d.date}: {e}")
            
    # MN
    mn_draws = db.query(DailyDrawMN).all()
    for d in mn_draws:
        try:
            p_dict = json.loads(d.all_prizes)
            draws_lookup["MN"][d.date] = parse_draw_results(p_dict)
        except Exception as e:
            logger.debug(f"Lỗi parse MN draw {d.date}: {e}")
            
    logger.info(f"📊 Đã tải: MB={len(draws_lookup['MB'])}, MT={len(draws_lookup['MT'])}, MN={len(draws_lookup['MN'])} ngày có draw_result.")

    # 2. Lấy danh sách các key đã tồn tại trong table_user_vltk_signals
    logger.info("🔍 Đang quét các signals đã tồn tại trong table_user_vltk_signals...")
    existing_records = db.query(
        UserVLTKSignal.user_id_hash,
        UserVLTKSignal.date,
        UserVLTKSignal.region,
        UserVLTKSignal.engine,
        UserVLTKSignal.variant
    ).all()
    
    existing_keys = set(existing_records)
    logger.info(f"🔍 Đã tìm thấy {len(existing_keys)} signals đã tồn tại.")

    # 3. Quét RegionalAstroCache để backfill
    logger.info("⏳ Đang tải toàn bộ dữ liệu từ RegionalAstroCache (11 năm)...")
    astro_cache = db.query(RegionalAstroCache).all()
    total_cache = len(astro_cache)
    logger.info(f"⏳ Tìm thấy {total_cache} records ngày x miền.")

    new_signals = []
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
        bz_res = BaziTimeEngine.generate_signals(bazi_data)
        
        # 3.2 Kỳ Môn Engine (QM-Time)
        qm_res = QimenTimeEngine.generate_signals(qimen_data)
        
        # 3.3 Mai Hoa Engine (MH-Time)
        mh_res = MeihuaTimeEngine.generate_signals(date_str, region)
        
        # lottery draw thực tế của ngày/vùng này
        actual_2d = draws_lookup[region].get(date_str, None)
        
        for user in users:
            uid = user.user_id_hash
            
            # BZ-Time
            bz_key = (uid, date_str, region, "BZ-Time", "DayHour")
            if bz_res.get("signals") and bz_key not in existing_keys:
                sig_list = bz_res["signals"]
                hit_count = sum(actual_2d.count(num) for num in sig_list) if actual_2d is not None else -1
                new_signals.append(UserVLTKSignal(
                    user_id_hash=uid,
                    date=date_str,
                    region=region,
                    engine="BZ-Time",
                    variant="DayHour",
                    signal_list=json.dumps(sig_list),
                    hit_count=hit_count
                ))
            else:
                skipped_count += 1
                
            # QM-Time
            qm_key = (uid, date_str, region, "QM-Time", "DoorStar")
            if qm_res.get("signals") and qm_key not in existing_keys:
                sig_list = qm_res["signals"]
                hit_count = sum(actual_2d.count(num) for num in sig_list) if actual_2d is not None else -1
                new_signals.append(UserVLTKSignal(
                    user_id_hash=uid,
                    date=date_str,
                    region=region,
                    engine="QM-Time",
                    variant="DoorStar",
                    signal_list=json.dumps(sig_list),
                    hit_count=hit_count
                ))
            else:
                skipped_count += 1
                
            # MH-Time
            mh_key = (uid, date_str, region, "MH-Time", "TiênThiên")
            if mh_res.get("signals") and mh_key not in existing_keys:
                sig_list = mh_res["signals"]
                hit_count = sum(actual_2d.count(num) for num in sig_list) if actual_2d is not None else -1
                new_signals.append(UserVLTKSignal(
                    user_id_hash=uid,
                    date=date_str,
                    region=region,
                    engine="MH-Time",
                    variant="TiênThiên",
                    signal_list=json.dumps(sig_list),
                    hit_count=hit_count
                ))
            else:
                skipped_count += 1

            # BZ-Personal (Cá nhân hóa Bát Tự)
            bz_personal_key = (uid, date_str, region, "BZ-Personal", "DayHour")
            if bz_personal_key not in existing_keys:
                user_element = user.element
                bz_p_res = BaziPersonalEngine.generate_signals(bazi_data, user_element)
                sig_dict = bz_p_res.get("signals", {})
                if sig_dict:
                    sig_list_keys = sorted(sig_dict.keys())
                    hit_count = sum(actual_2d.count(num) for num in sig_list_keys) if actual_2d is not None else -1
                    new_signals.append(UserVLTKSignal(
                        user_id_hash=uid,
                        date=date_str,
                        region=region,
                        engine="BZ-Personal",
                        variant="DayHour",
                        signal_list=json.dumps(sig_dict),
                        hit_count=hit_count
                    ))
            else:
                skipped_count += 1
                
            # QM-Personal (Cá nhân hóa Kỳ Môn)
            qm_personal_key = (uid, date_str, region, "QM-Personal", "DoorStar")
            if qm_personal_key not in existing_keys:
                user_element = user.element
                qm_p_res = QimenPersonalEngine.generate_signals(qimen_data, user_element)
                sig_dict = qm_p_res.get("signals", {})
                if sig_dict:
                    sig_list_keys = sorted(sig_dict.keys())
                    hit_count = sum(actual_2d.count(num) for num in sig_list_keys) if actual_2d is not None else -1
                    new_signals.append(UserVLTKSignal(
                        user_id_hash=uid,
                        date=date_str,
                        region=region,
                        engine="QM-Personal",
                        variant="DoorStar",
                        signal_list=json.dumps(sig_dict),
                        hit_count=hit_count
                    ))
            else:
                skipped_count += 1

        # Bulk save định kỳ để tránh quá tải RAM
        if len(new_signals) >= 5000:
            db.bulk_save_objects(new_signals)
            db.commit()
            logger.info(f"📥 Đã lưu thêm {len(new_signals)} signals mới vào DB...")
            new_signals = []

    # Lưu số lượng còn lại
    if new_signals:
        db.bulk_save_objects(new_signals)
        db.commit()
        logger.info(f"📥 Đã lưu thêm {len(new_signals)} signals mới cuối cùng vào DB.")
        
    logger.info("=" * 60)
    logger.info(f"🎉 HOÀN THÀNH BACKFILL TÍN HIỆU VLTK LỊCH SỬ!")
    logger.info(f"Tổng số bản ghi cache quét qua: {processed_count}")
    logger.info(f"Số lượng bản ghi trùng đã bỏ qua: {skipped_count}")
    logger.info(f"Số lượng bản ghi mới đã tạo thành công: {db.query(UserVLTKSignal).count()}")
    logger.info("=" * 60)
    
    db.close()

def export_to_parquet():
    """Dump toàn bộ Signals từ SQLite ra Parquet cho ML."""
    import pandas as pd
    import os
    from src.data.database import VLTKSignal
    db = SessionLocal()
    
    os.makedirs("docs/data", exist_ok=True)
    
    # M2 Signals
    m2_records = db.query(UserVLTKSignal).all()
    m2_data = [{
        "user_id_hash": r.user_id_hash,
        "date": r.date,
        "region": r.region,
        "engine": r.engine,
        "variant": r.variant,
        "signal_list": r.signal_list,
        "hit_count": r.hit_count
    } for r in m2_records]
    pd.DataFrame(m2_data).to_parquet("docs/data/m2_signals.parquet", index=False)
    
    # M3 Signals
    m3_records = db.query(VLTKSignal).all()
    m3_data = [{
        "date": r.date,
        "engine": r.engine,
        "variant": r.variant,
        "signal_list": r.signal_list,
        "confidence": r.confidence,
        "hit_count": r.hit_count
    } for r in m3_records]
    pd.DataFrame(m3_data).to_parquet("docs/data/m3_signals.parquet", index=False)
    
    db.close()
    logger.info("✅ Đã export Parquet thành công.")

if __name__ == "__main__":
    backfill_all()
    export_to_parquet()
