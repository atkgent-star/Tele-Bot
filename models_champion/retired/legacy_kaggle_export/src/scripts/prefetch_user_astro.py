import os
import json
import asyncio
import datetime
from dotenv import load_dotenv
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session
from src.data.database import SessionLocal, SimulatedUser, UserAstroCache, init_db
from src.astro.vanly_client import fetch_all_vanly_engines

load_dotenv()

def get_key():
    key = os.getenv("SECRET_KEY")
    if not key:
        raise ValueError("SECRET_KEY không tồn tại. Hãy chạy setup_user_encryption.py trước.")
    return key.encode()

async def fetch_day_regions(current_date, REGIONS, semaphore):
    """Lấy dữ liệu thiên văn 3 miền của 1 ngày (Chỉ gọi API 1 lần duy nhất cho cả ngày)"""
    daily_vanly_data = {}
    tasks = []
    
    async def fetch_region(r_code, info):
        async with semaphore:
            try:
                res = await fetch_all_vanly_engines(
                    year=current_date.year,
                    month=current_date.month,
                    day=current_date.day,
                    hour=info["time"], minute=info["minute"],
                    lat=info["lat"], lng=info["lng"], tz=7.0,
                    gender="male", degree=0
                )
                return r_code, res
            except Exception as e:
                return r_code, {"error": str(e)}

    for r_code, info in REGIONS.items():
        tasks.append(fetch_region(r_code, info))
        
    results = await asyncio.gather(*tasks)
    for r_code, data in results:
        daily_vanly_data[r_code] = data
        
    return daily_vanly_data

async def prefetch_11_years_async():
    init_db()
    db: Session = SessionLocal()
    try:
        key = get_key()
        
        users = db.query(SimulatedUser).all()
        if not users:
            print("⚠️ Chưa có User giả lập. Chạy script tạo user trước.")
            return
            
        print(f"👥 Đã tải {len(users)} User Giả lập từ DB.")
        
        print("🗑️ Đang xóa cache cũ trong bảng UserAstroCache...")
        db.query(UserAstroCache).delete()
        db.commit()
        
        start_date = datetime.date.today() - datetime.timedelta(days=365)
        end_date = datetime.date.today() + datetime.timedelta(days=30)
        
        total_days = (end_date - start_date).days + 1
        print(f"⏳ Tiến hành Pre-fetch TỐI ƯU cho {total_days} ngày x 3 Miền...")
        
        REGIONS = {
            "MB": {"time": 18, "minute": 15, "lat": 21.0285, "lng": 105.8542}, # Hà Nội
            "MT": {"time": 17, "minute": 15, "lat": 16.0544, "lng": 108.2022}, # Đà Nẵng
            "MN": {"time": 16, "minute": 15, "lat": 10.8231, "lng": 106.6297}  # TP.HCM
        }
        
        # Vì tính toán thiên văn trên Node.js là CPU-bound (đơn luồng), 
        # nên ta giới hạn concurrency vừa phải (5 ngày = 15 requests cùng lúc) để Node.js xử lý tối ưu nhất.
        semaphore = asyncio.Semaphore(15) 
        
        # Gom nhóm 15 ngày để xử lý 1 lần
        chunk_size = 15 
        
        for chunk_start in range(0, total_days, chunk_size):
            chunk_end = min(chunk_start + chunk_size, total_days)
            tasks = []
            dates_in_chunk = []
            
            for i in range(chunk_start, chunk_end):
                current_date = start_date + datetime.timedelta(days=i)
                dates_in_chunk.append(current_date)
                # Chỉ tạo 1 task gọi API cho ngày này
                tasks.append(fetch_day_regions(current_date, REGIONS, semaphore))
                    
            # Chờ gọi API xong cho cả chunk
            chunk_results = await asyncio.gather(*tasks)
            
            # Nhân bản kết quả thu được cho tất cả 5 Users (Vì dữ liệu thiên văn 3 miền là như nhau)
            cache_entries = []
            for idx, daily_data in enumerate(chunk_results):
                current_date = dates_in_chunk[idx]
                date_str = current_date.strftime("%Y-%m-%d")
                raw_json = json.dumps(daily_data, ensure_ascii=False)
                
                for user in users:
                    cache_entries.append(
                        UserAstroCache(
                            user_id_hash=user.user_id_hash,
                            date=date_str,
                            raw_vanly_data=raw_json
                        )
                    )
            
            # Lưu hàng loạt vào DB
            db.bulk_save_objects(cache_entries)
            db.commit()
            
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] 🚀 Đã cào và lưu xong cho cả 5 Users từ ngày {start_date + datetime.timedelta(days=chunk_start)} đến {start_date + datetime.timedelta(days=chunk_end - 1)}...")
            
        print("✅ HOÀN TẤT PRE-FETCH 1 NĂM (3 MIỀN) CHO TẤT CẢ USER!")
    except Exception as e:
        db.rollback()
        print(f"❌ Lỗi: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(prefetch_11_years_async())
