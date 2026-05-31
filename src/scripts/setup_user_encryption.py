import os
import hashlib
from dotenv import load_dotenv, set_key
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session
from src.data.database import init_db, SessionLocal, SimulatedUser

env_path = ".env"
load_dotenv(env_path)

def get_or_create_key():
    key = os.getenv("SECRET_KEY")
    if not key:
        key = Fernet.generate_key().decode()
        set_key(env_path, "SECRET_KEY", key)
        print("🔑 Đã khởi tạo SECRET_KEY mới trong file .env")
    return key.encode()

def setup_users():
    init_db()
    
    key = get_or_create_key()
    cipher_suite = Fernet(key)
    
    # 5 Profile đại diện Ngũ Hành
    profiles = [
        {"name": "Lưu Ngọc Linh", "dob": "1999-01-04 12:55", "element": "Thổ"}, # Mậu Dần
        {"name": "Trần Kiên", "dob": "1982-12-21 06:45", "element": "Thủy"},    # Nhâm Tuất
        {"name": "Hoàng Kim", "dob": "1992-08-08 16:30", "element": "Kim"},     # Nhâm Thân
        {"name": "Lê Hỏa", "dob": "1995-06-20 12:15", "element": "Hỏa"},       # Ất Hợi
        {"name": "Lâm Mộc", "dob": "1988-03-15 08:30", "element": "Mộc"}       # Mậu Thìn
    ]
    
    db: Session = SessionLocal()
    try:
        for p in profiles:
            # Tạo Hash tĩnh (không thay đổi) từ tên + ngày sinh để làm Khóa Chính
            raw_id = f"{p['name']}_{p['dob']}"
            user_id_hash = hashlib.sha256(raw_id.encode()).hexdigest()[:16]
            
            # Mã hóa thông tin cá nhân
            enc_name = cipher_suite.encrypt(p['name'].encode()).decode()
            enc_dob = cipher_suite.encrypt(p['dob'].encode()).decode()
            
            # Upsert
            existing = db.query(SimulatedUser).filter(SimulatedUser.user_id_hash == user_id_hash).first()
            if not existing:
                new_user = SimulatedUser(
                    user_id_hash=user_id_hash,
                    encrypted_name=enc_name,
                    encrypted_dob=enc_dob,
                    element=p['element']
                )
                db.add(new_user)
                print(f"✅ Đã thêm và mã hóa an toàn Profile: {user_id_hash} ({p['element']})")
            else:
                existing.encrypted_name = enc_name
                existing.encrypted_dob = enc_dob
                print(f"🔄 Đã cập nhật mã hóa Profile: {user_id_hash} ({p['element']})")
                
        db.commit()
        print("🚀 Khởi tạo 5 User Giả lập HOÀN TẤT.")
    except Exception as e:
        db.rollback()
        print(f"❌ Lỗi: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    setup_users()
