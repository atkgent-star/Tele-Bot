import os
import sys
import json
import logging
from datetime import datetime

# Setup path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.database import SessionLocal, DailyDraw, VLTKSignal, init_db
from src.strategy.vltk.numerology_engine import NumerologyEngine
from src.strategy.vltk.wuxing_engine import WuxingEngine
from src.strategy.vltk.luoshu_engine import LuoshuEngine
from src.strategy.vltk.meihua_engine import MeihuaEngine
from src.strategy.vltk.iching_engine import IchingEngine

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def generate_historical_signals():
    """
    Task 3.1 & 3.2 & 3.3: Chạy lặp 10 năm dữ liệu draw_result để sinh tín hiệu VLTK.
    Sử dụng Tín hiệu Top (Giải ĐB 5 số) của ngày T-1 để dự báo ngày T.
    Sau đó đối chiếu với draw_result ngày T để cập nhật hit_count.
    """
    # Khởi tạo bảng nếu chưa có (fix lỗi no such table)
    init_db()
    
    db = SessionLocal()
    try:
        # Xóa dữ liệu cũ nếu chạy lại
        db.query(VLTKSignal).delete()
        db.commit()
        logger.info("🗑️ Đã clear bảng table_vltk_signals cũ.")
        
        # Lấy toàn bộ lịch sử MB
        draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
        logger.info(f"📅 Tìm thấy {len(draws)} ngày draw_result MB trong DB.")
        
        engines = [NumerologyEngine, WuxingEngine, LuoshuEngine, MeihuaEngine, IchingEngine]
        signals_to_insert = []
        prev_special = None
        
        for i, draw in enumerate(draws):
            today = draw.date
            today_prizes = json.loads(draw.all_prizes) if draw.all_prizes else {}
            
            # Trích xuất tập hợp tất cả các số Match (2 số cuối) của ngày hôm nay để check Ground Truth
            today_2d = []
            for prize_list in today_prizes.values():
                for p in prize_list:
                    if len(p) >= 2:
                        today_2d.append(p[-2:])
            
            # Nếu ngày T-1 có Giải ĐB 5 số hợp lệ
            if prev_special and len(prev_special) == 5:
                for engine_cls in engines:
                    # Sinh tín hiệu từ T-1
                    res = engine_cls.generate_signals(prev_special)
                    signals = res.get("signals", [])
                    engine_name = res.get("engine")
                    variant = res.get("variant")
                    
                    # Task 3.3 + Sprint 59 T-59-D1: Đếm tổng số nháy (multi-hit parity với settle_vltk_signals.py)
                    sig_keys = list(signals.keys()) if isinstance(signals, dict) else list(signals)
                    hit_count = sum(today_2d.count(str(s).zfill(2)[-2:]) for s in sig_keys)
                    
                    sig_record = VLTKSignal(
                        date=today,
                        engine=engine_name,
                        variant=variant,
                        signal_list=json.dumps(signals),
                        confidence=0.0, # Meta-Learner sẽ cập nhật sau
                        hit_count=hit_count
                    )
                    signals_to_insert.append(sig_record)
            
            # Cập nhật T-1 cho vòng lặp tiếp theo
            prev_special = draw.special_prize
            
        # TẠO DỰ BÁO CHO NGÀY INFERENCE (NGÀY TIẾP THEO)
        if len(draws) > 0:
            last_draw = draws[-1]
            last_special = last_draw.special_prize
            if last_special and len(last_special) == 5:
                # Tính ngày inference (last_date + 1)
                from datetime import timedelta
                last_date_obj = datetime.strptime(last_draw.date, "%Y-%m-%d").date()
                inference_date = (last_date_obj + timedelta(days=1)).strftime("%Y-%m-%d")
                
                for engine_cls in engines:
                    res = engine_cls.generate_signals(last_special)
                    signals = res.get("signals", [])
                    engine_name = res.get("engine")
                    variant = res.get("variant")
                    
                    sig_record = VLTKSignal(
                        date=inference_date,
                        engine=engine_name,
                        variant=variant,
                        signal_list=json.dumps(signals),
                        confidence=0.0,
                        hit_count=-1 # Pending, chưa có draw_result
                    )
                    signals_to_insert.append(sig_record)
            
            # Batch Insert mỗi 1000 ngày (5000 records) để tối ưu RAM SQLite
            if len(signals_to_insert) >= 5000:
                db.bulk_save_objects(signals_to_insert)
                db.commit()
                logger.info(f"🔄 Đã insert {len(signals_to_insert)} records (tiến độ {i}/{len(draws)} ngày)...")
                signals_to_insert.clear()
                
        # Insert phần còn dư
        if signals_to_insert:
            db.bulk_save_objects(signals_to_insert)
            db.commit()
            logger.info(f"🔄 Đã insert {len(signals_to_insert)} records cuối cùng.")
            
        logger.info("✅ Hoàn tất Generate VLTK History. Sẵn sàng cho Layer 2 (Meta-Learner).")
        
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Lỗi Pipeline: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    generate_historical_signals()
