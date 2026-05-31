import os
import datetime
import random
from dotenv import load_dotenv
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session
from src.data.database import SessionLocal, SimulatedUser, UserAstroCache, DailyDraw
import json
from src.astro.vanly_client import get_vanly_engines_sync

env_path = ".env"
load_dotenv(env_path)

def get_key():
    key = os.getenv("SECRET_KEY")
    if not key:
        raise ValueError("SECRET_KEY không tồn tại. Hãy chạy setup_user_encryption.py trước.")
    return key.encode()

def prefetch_6_years():
    db: Session = SessionLocal()
    try:
        key = get_key()
        cipher_suite = Fernet(key)
        
        users = db.query(SimulatedUser).all()
        if not users:
            print("❌ Không tìm thấy User nào trong DB.")
            return
            
        print(f"👥 Đã tải {len(users)} User Giả lập từ DB. Bắt đầu giải mã tạm thời...")
        
        # Lấy ngày KQXS cũ nhất trong DB để đồng bộ hoàn toàn với dữ liệu cào
        first_draw = db.query(DailyDraw).order_by(DailyDraw.date.asc()).first()
        if first_draw:
            start_date = datetime.datetime.strptime(first_draw.date, "%Y-%m-%d").date()
        else:
            # Fallback nếu DB trống
            start_date = datetime.date(2021, 1, 1)
            
        # Dữ liệu tương lai: Hôm nay + 365 ngày (1 năm)
        end_date = datetime.date.today() + datetime.timedelta(days=365)

        
        total_days = (end_date - start_date).days + 1
        print(f"⏳ Tiến hành Pre-fetch dữ liệu Bát Tự cho {total_days} ngày...")
        
        records_to_insert = []
        
        for i in range(total_days):
            current_date = start_date + datetime.timedelta(days=i)
            date_str = current_date.strftime("%Y-%m-%d")
            
            for user in users:
                # 1. Giải mã Ngày sinh để làm Input (Mã hóa trên DB, Giải mã trên RAM)
                raw_dob_str = cipher_suite.decrypt(user.encrypted_dob.encode()).decode()
                dob_obj = datetime.datetime.strptime(raw_dob_str, "%Y-%m-%d %H:%M")
                
                # 2. Gọi API Vanly thực tế (Lấy data thật)
                # Chú ý: Cần Vanly API đang chạy ở localhost:5173
                try:
                    vanly_data = get_vanly_engines_sync(
                        year=current_date.year,
                        month=current_date.month,
                        day=current_date.day,
                        hour=18, minute=15, # Giờ xổ số
                        lat=21.0285, lng=105.8542, tz=7.0, # Tọa độ Hà Nội
                        gender="male", # Default
                        degree=0
                    )
                except Exception as api_err:
                    print(f"⚠️ Lỗi kết nối Vanly API: {api_err}. Đang dùng data rỗng.")
                    vanly_data = {"error": "API disconnected"}
                
                # 3. Ghi dữ liệu thô (JSON) vào Cache để Model tự học (Tiến hóa)
                cache_entry = UserAstroCache(
                    user_id_hash=user.user_id_hash,
                    date=date_str,
                    raw_vanly_data=json.dumps(vanly_data, ensure_ascii=False)
                )
                records_to_insert.append(cache_entry)
                
            # Cứ 100 ngày thì commit 1 lần cho nhẹ RAM
            if i > 0 and i % 100 == 0:
                db.bulk_save_objects(records_to_insert)
                db.commit()
                records_to_insert = []
                print(f"  -> Đã lưu dữ liệu đến ngày {date_str}")
                
        # Commit nốt phần còn dư
        if records_to_insert:
            db.bulk_save_objects(records_to_insert)
            db.commit()
            
        print("✅ HOÀN TẤT PRE-FETCH 6 NĂM CHO TẤT CẢ USER!")
    except Exception as e:
        db.rollback()
        print(f"❌ Lỗi: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    prefetch_6_years()
