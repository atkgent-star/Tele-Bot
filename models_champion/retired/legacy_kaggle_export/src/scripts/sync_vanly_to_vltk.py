import json
import logging
from datetime import datetime
from sqlalchemy.orm import Session
from src.data.database import SessionLocal, UserAstroCache, UserVLTKSignal, init_db

# Import 3 Time-based Engines
from src.strategy.vltk.bz_time_engine import BaziTimeEngine
from src.strategy.vltk.qm_time_engine import QimenTimeEngine
from src.strategy.vltk.mh_time_engine import MeihuaTimeEngine

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

def sync_all_records():
    init_db()
    db: Session = SessionLocal()
    
    # Lấy toàn bộ records từ UserAstroCache
    records = db.query(UserAstroCache).all()
    total_records = len(records)
    logger.info(f"🔄 Bắt đầu đồng bộ {total_records} records từ Vanly sang VLTK Signals (Layer 1A)...")
    
    if total_records == 0:
        logger.info("⚠️ Không có dữ liệu để đồng bộ. Hãy chạy prefetch_user_astro.py trước.")
        db.close()
        return

    signals_to_insert = []
    
    for idx, row in enumerate(records):
        try:
            raw_data = json.loads(row.raw_vanly_data)
        except:
            continue
            
        for region, region_data in raw_data.items():
            if "error" in region_data:
                continue
                
            # 1. Bát Tự Engine (BZ-Time)
            bz_result = BaziTimeEngine.generate_signals(region_data.get("siZhu", {}))
            if bz_result["signals"]:
                signals_to_insert.append(UserVLTKSignal(
                    user_id_hash=row.user_id_hash,
                    date=row.date,
                    region=region,
                    engine=bz_result["engine"],
                    variant=bz_result["variant"],
                    signal_list=json.dumps(bz_result["signals"])
                ))
                
            # 2. Kỳ Môn Engine (QM-Time)
            qm_result = QimenTimeEngine.generate_signals(region_data)
            if qm_result["signals"]:
                signals_to_insert.append(UserVLTKSignal(
                    user_id_hash=row.user_id_hash,
                    date=row.date,
                    region=region,
                    engine=qm_result["engine"],
                    variant=qm_result["variant"],
                    signal_list=json.dumps(qm_result["signals"])
                ))
                
            # 3. Mai Hoa Time Engine (MH-Time)
            # Mai Hoa lấy input là date string và region code (Không dùng data Vanly thô)
            mh_result = MeihuaTimeEngine.generate_signals(row.date, region)
            if mh_result["signals"]:
                signals_to_insert.append(UserVLTKSignal(
                    user_id_hash=row.user_id_hash,
                    date=row.date,
                    region=region,
                    engine=mh_result["engine"],
                    variant=mh_result["variant"],
                    signal_list=json.dumps(mh_result["signals"])
                ))
                
        # Commit theo batch để tối ưu tốc độ (100 ngày / 300 vùng / 900 signals 1 lần)
        if len(signals_to_insert) >= 1000:
            for s in signals_to_insert:
                db.merge(s) # Dùng merge để tự động bỏ qua nếu đã tồn tại UniqueConstraint
            db.commit()
            logger.info(f"  -> Đã đồng bộ {idx + 1}/{total_records} records...")
            signals_to_insert = []

    # Commit số còn sót lại
    if signals_to_insert:
        for s in signals_to_insert:
            db.merge(s)
        db.commit()

    logger.info("✅ HOÀN TẤT ĐỒNG BỘ VANLY -> VLTK!")
    db.close()

if __name__ == "__main__":
    sync_all_records()
