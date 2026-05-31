import json
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Integer, Float, Boolean, DateTime, Text
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
import logging

logger = logging.getLogger(__name__)

Base = declarative_base()

class DailyDraw(Base):
    """Bảng lưu kết quả dữ liệu chuỗi miền Bắc hàng ngày"""
    __tablename__ = 'daily_draws'
    
    date = Column(String, primary_key=True) # YYYY-MM-DD
    special_prize = Column(String)
    first_prize = Column(String)
    all_prizes = Column(Text) # JSON string
    metadata_json = Column(Text) # JSON string (Can Chi)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def set_all_prizes(self, data_dict):
        self.all_prizes = json.dumps(data_dict)
        
    def get_all_prizes(self):
        return json.loads(self.all_prizes) if self.all_prizes else {}

class DailyDrawMN(Base):
    """Bảng lưu kết quả dữ liệu Miền Nam hàng ngày (Gồm nhiều đài/tỉnh)"""
    __tablename__ = 'daily_draws_mn'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String) # YYYY-MM-DD
    province = Column(String) # Tên Đài (VD: TP.HCM, Đồng Tháp...)
    special_prize = Column(String)
    all_prizes = Column(Text) # JSON string chứa 18 giải
    created_at = Column(DateTime, default=datetime.utcnow)

class DailyDrawMT(Base):
    """Bảng lưu kết quả dữ liệu Miền Trung hàng ngày (Gồm nhiều đài/tỉnh)"""
    __tablename__ = 'daily_draws_mt'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String) # YYYY-MM-DD
    province = Column(String) # Tên Đài (VD: Đà Nẵng, Khánh Hòa...)
    special_prize = Column(String)
    all_prizes = Column(Text) # JSON string chứa 18 giải
    created_at = Column(DateTime, default=datetime.utcnow)

class Prediction(Base):
    """Bảng lưu lịch sử dự đoán của AI và đối chiếu trúng/trượt"""
    __tablename__ = 'predictions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String) # Ngày dự đoán
    hexagram_main = Column(String) # Quẻ Chủ
    hexagram_mutual = Column(String) # Quẻ Hỗ
    hexagram_changed = Column(String) # Quẻ Biến
    predicted_numbers = Column(String) # Các số dự đoán (phân cách dấu phẩy)
    is_correct = Column(Boolean, default=False) # Kết quả trúng/trượt
    confidence_score = Column(Float, default=0.0) # Độ tự tin của mô hình
    created_at = Column(DateTime, default=datetime.utcnow)

class MLWeight(Base):
    """Bảng lưu trọng số học máy sau mỗi đợt Backtest"""
    __tablename__ = 'ml_weights'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    model_version = Column(String)
    weights = Column(Text) # JSON string chứa trọng số
    win_rate_backtest = Column(Float, default=0.0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class AstroFeatureCache(Base):
    """Bảng lưu cấu hình Năng lượng Huyền học của 14 Engines (Vanly) cho ML"""
    __tablename__ = 'astro_feature_cache'
    
    date = Column(String, primary_key=True) # YYYY-MM-DD
    bazi_features = Column(Text)       # JSON string (Can Chi, Xung Hợp)
    qimen_features = Column(Text)      # JSON string (Cục số, Cửa, Trực phù)
    ziwei_features = Column(Text)      # JSON string (Cát tinh, Hung tinh)
    meihua_features = Column(Text)     # JSON string (Quẻ, Số lý)
    full_astro_matrix = Column(Text)   # JSON string (Đã Flatten thành Matrix cho XGBoost)
    created_at = Column(DateTime, default=datetime.utcnow)

class RegionalAstroCache(Base):
    """Bảng lưu năng lượng Huyền học đa vùng miền (MB, MN, MT)"""
    __tablename__ = 'regional_astro_cache'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), index=True) # YYYY-MM-DD
    region = Column(String(2), index=True) # MB, MN, MT
    bazi_features = Column(Text)
    qimen_features = Column(Text)
    full_astro_matrix = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class EventFeatureCache(Base):
    """Bảng lưu các sự kiện tin tức và con số trích xuất từ LLM"""
    __tablename__ = 'event_feature_cache'
    
    date = Column(String, primary_key=True) # YYYY-MM-DD
    top_news = Column(Text)            # JSON string chứa Top 5 tin tức
    extracted_numbers = Column(Text)   # JSON string chứa các số sự kiện (VD: {"45": "tuổi", "78": "biển số xe"})
    created_at = Column(DateTime, default=datetime.utcnow)

class ModelSignal(Base):
    """Tầng 3: Bảng lưu toàn bộ tín hiệu dự báo từ các Luồng (Trainer) để Meta-Optimizer đánh giá"""
    __tablename__ = 'table_model_signals'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), index=True) # YYYY-MM-DD
    region = Column(String(2), index=True, default="MB") # MB, MN, MT
    model_name = Column(String, index=True) # VD: de_intraday, lo_xien_2, event_news, ensemble_v2
    predicted_numbers = Column(Text) # JSON string (Các con số dự báo)
    confidence_score = Column(Float, default=0.0) # Xác suất (probability) do Model xuất ra
    actual_pnl = Column(Float, default=0.0) # Lợi nhuận thực tế (cập nhật sau khi xổ số)
    status = Column(String, default="PENDING") # PENDING, WIN, LOSE
    created_at = Column(DateTime, default=datetime.utcnow)

class UserAvatar(Base):
    """Tầng 5: Bảng lưu các Avatar Bát tự người chơi để chạy Backtest Cá nhân hóa"""
    __tablename__ = 'table_user_avatars'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    avatar_name = Column(String, unique=True) # VD: "Người Khuyết Hỏa", "Người Khuyết Thủy"
    bazi_missing_element = Column(String) # Dụng thần / Ngũ hành khuyết (Hỏa, Thủy, Mộc, Kim, Thổ)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class SimulatedUser(Base):
    """Bảng lưu thông tin 5 người dùng giả lập để A/B Testing, dữ liệu cá nhân bị mã hóa"""
    __tablename__ = 'table_simulated_users'
    
    user_id_hash = Column(String, primary_key=True) # Hash UUID
    encrypted_name = Column(Text) # Tên đã mã hóa
    encrypted_dob = Column(Text)  # Ngày sinh đã mã hóa (Dương lịch: YYYY-MM-DD HH:MM)
    element = Column(String)      # Ngũ hành bản mệnh (Text rõ để dễ filter: Kim, Mộc, Thủy, Hỏa, Thổ)
    created_at = Column(DateTime, default=datetime.utcnow)

class UserAstroCache(Base):
    """Bảng cache lưu toàn bộ JSON dữ liệu thật từ Vanly (chưa chấm điểm) để AI tự học và tiến hóa"""
    __tablename__ = 'table_user_astro_cache'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id_hash = Column(String, index=True) # FK to SimulatedUser
    date = Column(String(10), index=True)     # YYYY-MM-DD
    raw_vanly_data = Column(Text)             # JSON string chứa data thật từ Vanly
    created_at = Column(DateTime, default=datetime.utcnow)


# Tạo connection (Dùng SQLite cục bộ siêu tốc độ)
engine = create_engine('sqlite:///dinhso.db', connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """Tạo bảng nếu chưa tồn tại"""
    Base.metadata.create_all(bind=engine)
    logger.info("🗄️ Database SQLite (dinhso.db) initialized successfully.")

def get_db():
    """Generator để lấy session DB"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def save_daily_draw(date_str: str, results: dict, region_code: str = "MB"):
    """
    Lưu kết quả xổ số của một ngày vào Database (Upsert). Hỗ trợ 3 miền.
    """
    db = SessionLocal()
    try:
        # Lấy số giải đặc biệt và giải nhất
        db_prize = results.get("DB", [""])[0] if results.get("DB") else ""
        g1_prize = results.get("G1", [""])[0] if results.get("G1") else ""
        
        if region_code == "MB":
            draw = db.query(DailyDraw).filter(DailyDraw.date == date_str).first()
            if not draw:
                draw = DailyDraw(date=date_str)
                db.add(draw)
                
            draw.special_prize = db_prize
            draw.first_prize = g1_prize
            draw.set_all_prizes(results)
            
        elif region_code == "MT":
            draw = db.query(DailyDrawMT).filter(DailyDrawMT.date == date_str).first()
            if not draw:
                draw = DailyDrawMT(date=date_str, province="ALL")
                db.add(draw)
            draw.special_prize = db_prize
            draw.all_prizes = json.dumps(results)
            
        elif region_code == "MN":
            draw = db.query(DailyDrawMN).filter(DailyDrawMN.date == date_str).first()
            if not draw:
                draw = DailyDrawMN(date=date_str, province="ALL")
                db.add(draw)
            draw.special_prize = db_prize
            draw.all_prizes = json.dumps(results)
        
        db.commit()
        logger.info(f"✅ Đã lưu kết quả {region_code} ngày {date_str} vào DB.")
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Lỗi khi lưu kết quả ngày {date_str}: {e}")
    finally:
        db.close()
