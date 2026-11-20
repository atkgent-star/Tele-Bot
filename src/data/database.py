import os
import json
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Integer, Float, Boolean, DateTime, Text
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
import logging

from pathlib import Path

logger = logging.getLogger(__name__)

CORRUPT_LOG_FILE = Path(".abi_cache/tmp/corrupt_draws.jsonl")

class DataIntegrityError(Exception):
    """Ngoại lệ khi dữ liệu Match vi phạm nghiêm trọng tính toàn vẹn."""
    pass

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
    """Bảng lưu lịch sử dự đoán của AI và đối chiếu Hit/trượt"""
    __tablename__ = 'predictions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String) # Ngày dự đoán
    hexagram_main = Column(String) # Quẻ Chủ
    hexagram_mutual = Column(String) # Quẻ Hỗ
    hexagram_changed = Column(String) # Quẻ Biến
    predicted_numbers = Column(String) # Các số dự đoán (phân cách dấu phẩy)
    is_correct = Column(Boolean, default=False) # Kết quả Hit/trượt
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
    ziwei_features = Column(Text)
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
    actual_pnl = Column(Float, default=0.0) # Lợi nhuận thực tế (cập nhật sau khi lottery draw)
    status = Column(String, default="PENDING") # PENDING, WIN, LOSE
    tag = Column(String, default="") # Phục vụ M8 và các luồng mở rộng
    created_at = Column(DateTime, default=datetime.utcnow)
    # OPTION-B FIX: NULL = chưa gửi Telegram (có thể overwrite bởi champion mới)
    # NOT NULL = đã gửi Telegram → LOCK cứng, không overwrite
    telegram_sent_at = Column(DateTime, nullable=True, default=None)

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

class AuditLog(Base):
    """Bảng lưu sự kiện hệ thống cho báo cáo Ops/CIO (Epic 11)"""
    __tablename__ = 'audit_log'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    event_type = Column(String(30), index=True)  # PIPELINE_START, GENE_PROMOTED, INFERENCE_ERROR, MODEL_PROMOTED
    stream = Column(String(20), nullable=True)   # match2, top2...
    detail = Column(Text)                        # JSON string (arbitrary payload)

class UserAstroCache(Base):
    """Bảng cache lưu toàn bộ JSON dữ liệu thật từ Vanly (chưa chấm điểm) để AI tự học và tiến hóa"""
    __tablename__ = 'table_user_astro_cache'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id_hash = Column(String, index=True) # FK to SimulatedUser
    date = Column(String(10), index=True)     # YYYY-MM-DD
    raw_vanly_data = Column(Text)             # JSON string chứa data thật từ Vanly
    created_at = Column(DateTime, default=datetime.utcnow)

class VLTKSignal(Base):
    """Bảng lưu trữ tín hiệu Autoregressive Feedback từ 5 Engine Huyền học (Layer 1B)"""
    __tablename__ = 'table_vltk_signals'

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), index=True) # YYYY-MM-DD
    region = Column(String(10), default='MB', index=True) # MB, MT, MN
    engine = Column(String(15), index=True) # 'NUM', 'WX', 'MH', 'IC', 'LS'
    variant = Column(String(15)) # 'TiênThiên', 'HậuThiên', '5digit'
    
    signal_list = Column(Text) # Chuỗi JSON nén, VD: "[12, 34, 56]"
    confidence = Column(Float, default=0.0) # 0.0 đến 1.0 (Meta-Learner weight)
    hit_count = Column(Integer, default=-1) # Số lượng tín hiệu hội tụ với draw_result. -1 = Pending
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Ràng buộc Unique
    from sqlalchemy import UniqueConstraint
    __table_args__ = (
        UniqueConstraint('date', 'region', 'engine', 'variant', name='_date_region_engine_variant_uc'),
    )

class UserVLTKSignal(Base):
    """Bảng lưu trữ tín hiệu cá nhân hóa VLTK (Layer 1A) cho từng User và Miền"""
    __tablename__ = 'table_user_vltk_signals'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id_hash = Column(String, index=True) # Hash UUID
    date = Column(String(10), index=True) # YYYY-MM-DD
    region = Column(String(2), index=True) # MB, MT, MN
    engine = Column(String(15), index=True) # 'BZ-Time', 'QM-Time', 'MH-Time'
    variant = Column(String(15)) 
    
    signal_list = Column(Text) # Chuỗi JSON nén siêu nhẹ
    confidence = Column(Float, default=0.0)
    hit_count = Column(Integer, default=-1) # -1 = Pending
    created_at = Column(DateTime, default=datetime.utcnow)
    
    from sqlalchemy import UniqueConstraint
    __table_args__ = (
        UniqueConstraint('user_id_hash', 'date', 'region', 'engine', 'variant', name='_user_date_region_engine_variant_uc'),
    )

class VLTKSignal3D(Base):
    """Bảng lưu trữ tín hiệu Autoregressive Feedback từ 5 Engine Huyền học nhưng ở dạng 3D (000-999)"""
    __tablename__ = 'table_vltk_signals_3d'

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), index=True) # YYYY-MM-DD
    engine = Column(String(15), index=True) # 'NUM', 'WX', 'MH', 'IC', 'LS'
    variant = Column(String(15)) # 'TiênThiên', 'HậuThiên', '5digit'
    
    signal_list = Column(Text) # Chuỗi JSON, VD: '["012", "345", "678"]'
    hit_count = Column(Integer, default=-1) # -1 = Pending
    created_at = Column(DateTime, default=datetime.utcnow)
    
    from sqlalchemy import UniqueConstraint
    __table_args__ = (
        UniqueConstraint('date', 'engine', 'variant', name='_date_engine_variant_3d_uc'),
    )

class UserVLTKSignal3D(Base):
    """Bảng lưu trữ tín hiệu cá nhân hóa VLTK (Layer 1A) dạng 3D (000-999)"""
    __tablename__ = 'table_user_vltk_signals_3d'

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id_hash = Column(String, index=True) # Hash UUID
    date = Column(String(10), index=True) # YYYY-MM-DD
    region = Column(String(2), index=True) # MB, MT, MN
    engine = Column(String(15), index=True) # 'BZ-Time', 'QM-Time', 'MH-Time', 'BZ-Personal', 'QM-Personal'
    variant = Column(String(15)) 
    
    signal_list = Column(Text) # Chuỗi JSON, VD: '["012", "345", "678"]'
    hit_count = Column(Integer, default=-1) # -1 = Pending
    created_at = Column(DateTime, default=datetime.utcnow)
    
    from sqlalchemy import UniqueConstraint
    __table_args__ = (
        UniqueConstraint('user_id_hash', 'date', 'region', 'engine', 'variant', name='_user_date_region_engine_variant_3d_uc'),
    )


# ==============================================================================
# AC-07: ATOMIC PUBLICATION & GOVERNANCE MODELS (W1)
# ==============================================================================

class LiveSignalCommit(Base):
    """
    AC-07: Bản ghi cam kết phát hành tín hiệu nguyên tử (Single Source of Publication Commit).
    Mỗi đợt commit tín hiệu (qua promotion hoặc standalone inference) tạo ra một bản ghi bất biến.
    """
    __tablename__ = 'live_signal_commits'

    commit_id = Column(String(64), primary_key=True)  # UUID hoặc hash định danh đợt commit
    idempotency_key = Column(String(128), unique=True, index=True, nullable=True)  # Canonical key idempotency
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    published_date = Column(String(10), index=True, nullable=False)  # YYYY-MM-DD
    region = Column(String(10), default="MB", nullable=False)  # Miền (MB, MT, MN)
    stream = Column(String(50), index=True, nullable=False)  # VD: m1_match2, m2_combo2, a_allocator
    model_id = Column(String(100), nullable=False)  # Tên định danh model / champion
    bundle_hash = Column(String(64), nullable=False)  # Hash gói bundle đã ký
    source_operation_id = Column(String(100), nullable=True)  # Liên kết với PromotionOperation
    payload_hash = Column(String(64), nullable=True)  # SHA-256 của tập tín hiệu phát hành
    previous_revision = Column(Integer, default=0)  # Sequence revision trước đó
    publication_revision = Column(Integer, default=1)  # Sequence revision mới được gán
    signal_rows_count = Column(Integer, default=0)  # Số dòng signal được commit
    status = Column(String(20), default="COMMITTED")  # COMMITTED, SUPERSEDED, ROLLED_BACK
    outcome = Column(String(30), default="COMMITTED")  # COMMITTED, SUPERSEDED, VERIFIED_LOCKED_DAY
    canonical_rows_json = Column(Text, nullable=True)  # Dữ liệu rows chuẩn hóa lưu trữ phục vụ đối soát
    metadata_json = Column(Text, default="{}")  # Dữ liệu bổ trợ dạng JSON


class LiveStreamRevision(Base):
    """
    AC-07: Con trỏ phiên bản hiện hành duy nhất của từng luồng theo ngày (Revision Pointer).
    Đảm bảo tính nhất quán đọc (Read Consistency) cho Inference Server và Dashboard.
    """
    __tablename__ = 'live_stream_revisions'

    stream = Column(String(50), primary_key=True)  # PK composite 1
    date = Column(String(10), primary_key=True)  # PK composite 2 (YYYY-MM-DD)
    region = Column(String(10), default="MB")  # Miền
    active_commit_id = Column(String(64), nullable=False)  # FK logic trỏ tới LiveSignalCommit
    model_id = Column(String(100), nullable=False)
    bundle_hash = Column(String(64), nullable=False)
    revision_seq = Column(Integer, default=1)  # Số thứ tự revision (tự tăng 1, 2, 3...)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SignalDayFreeze(Base):
    """
    AC-07: Khóa ngày tín hiệu (Immutable Day Freeze).
    Khi ngày đã freeze (VD: sau khi chuẩn bị gửi Telegram), cấm tuyệt đối mọi thao tác ghi đè.
    """
    __tablename__ = 'signal_day_freezes'

    stream = Column(String(50), primary_key=True)  # PK composite 1
    date = Column(String(10), primary_key=True)  # PK composite 2 (YYYY-MM-DD)
    region = Column(String(10), default="MB")
    frozen_at = Column(DateTime, default=datetime.utcnow)
    frozen_by = Column(String(50), default="TELEGRAM_OUTBOX")  # Tác nhân freeze
    commit_id = Column(String(64), nullable=False)  # Commit ID được snapshot khóa
    payload_snapshot = Column(Text, nullable=False)  # Snapshot JSON bất biến của các số dự báo
    snapshot_hash = Column(String(64), nullable=True)  # SHA-256 của snapshot


class TelegramDeliveryOutbox(Base):
    """
    AC-07: Hàng đợi gửi tin Telegram bảo đảm độ tin cậy giao dịch (Transactional Outbox).
    Payload được snapshot và lưu trữ trước khi transport thực tế.
    """
    __tablename__ = 'telegram_delivery_outbox'

    outbox_id = Column(String(64), primary_key=True)  # UUID định danh tin nhắn
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    date = Column(String(10), index=True, nullable=False)  # YYYY-MM-DD
    region = Column(String(10), default="MB")
    stream = Column(String(50), nullable=False)
    commit_id = Column(String(64), nullable=False)
    payload_json = Column(Text, nullable=False)  # Nội dung tin nhắn / dữ liệu cần gửi
    snapshot_hash = Column(String(64), nullable=True)  # Hash tương ứng với snapshot ngày
    status = Column(String(20), default="ENQUEUED", index=True)  # ENQUEUED, SENDING, SENT, FAILED
    attempts = Column(Integer, default=0)
    sent_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)


# Tạo connection (Dùng SQLite cục bộ siêu tốc độ)
# FIX HIGH: Thêm timeout=30.0 để tránh "database is locked" khi concurrent access
engine = create_engine(
    f"sqlite:///{os.environ.get('DINHSO_DB_PATH', 'dinhso.db')}",
    connect_args={"check_same_thread": False, "timeout": 30.0},
    pool_timeout=30
)

# FIX HIGH: Bật WAL mode + busy_timeout để tăng hiệu năng đọc/ghi đồng thời (Concurrent Read/Write)
# WAL cho phép nhiều reader song song với 1 writer mà không bị lock lẫn nhau
from sqlalchemy import event as _sa_event

@_sa_event.listens_for(engine, "connect")
def _set_sqlite_wal_mode(dbapi_conn, connection_record):
    dbapi_conn.execute("PRAGMA journal_mode=WAL")        # Write-Ahead Logging: cho phép đọc/ghi đồng thời
    dbapi_conn.execute("PRAGMA busy_timeout=30000")       # 30s busy timeout (ms) thay vì mặc định 5s
    sync_mode = os.environ.get("SQLITE_SYNCHRONOUS", "FULL").upper()
    dbapi_conn.execute(f"PRAGMA synchronous={sync_mode}")       # FULL (mặc định AC-07 cho an toàn giao dịch tối đa)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    """Tạo bảng nếu chưa tồn tại. Chạy migration an toàn cho column mới."""
    Base.metadata.create_all(bind=engine)
    # OPTION-B MIGRATION: Thêm telegram_sent_at nếu chưa có (SQLite không auto-migrate)
    # BUG-1 FIX: Dùng absolute path từ engine.url thay vì relative "dinhso.db"
    # Đảm bảo migration chạy đúng dù init_db() được gọi từ thư mục bất kỳ
    try:
        import sqlite3 as _sqlite3
        _db_path = str(engine.url).replace("sqlite:///", "")
        _conn = _sqlite3.connect(_db_path)
        _cols = [row[1] for row in _conn.execute("PRAGMA table_info(table_model_signals)").fetchall()]
        if "telegram_sent_at" not in _cols:
            _conn.execute("ALTER TABLE table_model_signals ADD COLUMN telegram_sent_at TEXT")
            _conn.commit()
            logger.info("✅ [Migration] Đã thêm column telegram_sent_at vào table_model_signals.")
        _vltk_cols = [row[1] for row in _conn.execute("PRAGMA table_info(table_vltk_signals)").fetchall()]
        if "region" not in _vltk_cols:
            _conn.execute("ALTER TABLE table_vltk_signals ADD COLUMN region VARCHAR(10) DEFAULT 'MB'")
            _conn.commit()
            logger.info("✅ [Migration] Đã thêm column region vào table_vltk_signals.")
        _conn.close()
    except Exception as _mig_err:
        logger.warning(f"⚠️ [Migration] Không thể chạy auto-migration: {_mig_err} — bỏ qua.")
    logger.info("🗄️ Database SQLite (dinhso.db) initialized successfully.")

def write_audit_event(event_type: str, stream: str = None, detail: dict = None):
    """Ghi log sự kiện hệ thống (Ops)"""
    db = SessionLocal()
    try:
        detail_json = json.dumps(detail) if detail else "{}"
        log = AuditLog(
            event_type=event_type,
            stream=stream,
            detail=detail_json
        )
        db.add(log)
        db.commit()
    except Exception as e:
        logger.error(f"Lỗi khi ghi AuditLog: {e}")
        db.rollback()
    finally:
        db.close()

def get_db():
    """Generator để lấy session DB"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def save_daily_draw(date_str: str, results: dict, region_code: str = "MB", invalidate_cache: bool = True):
    """
    Lưu kết quả lottery draw của một ngày vào Database (Upsert). Hỗ trợ 3 miền.
    P0.3 Ingest Guard: Xác thực cấu trúc giải qua PrizeContract trước khi upsert.
    """
    db = SessionLocal()
    try:
        if region_code == "MB":
            from src.data.prize_contract import PrizeContract
            contract_res = PrizeContract.parse_draw(date_str, region="MB", raw_prizes=results)

            if not contract_res.is_complete:
                # Ghi corrupt log
                try:
                    CORRUPT_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                    log_entry = {
                        "date": date_str,
                        "region": "MB",
                        "reason": "incomplete_or_invalid_prizes",
                        "prize_counts": {r: len(v) for r, v in contract_res.prizes_by_rank.items()},
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    with open(CORRUPT_LOG_FILE, "a", encoding="utf-8") as clf:
                        clf.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
                except Exception as log_err:
                    logger.debug(f"Không thể ghi corrupt log: {log_err}")

                logger.warning(
                    f"❌ [IngestGuard] Kết quả MB ngày {date_str} không hoàn chỉnh (is_complete=False) -> "
                    f"Từ chối upsert để bảo vệ Database sạch."
                )
                return False

            clean_results = contract_res.prizes_by_rank
            db_prize = clean_results.get("DB", [""])[0] if clean_results.get("DB") else ""
            g1_prize = clean_results.get("G1", [""])[0] if clean_results.get("G1") else ""

            draw = db.query(DailyDraw).filter(DailyDraw.date == date_str).first()
            if not draw:
                draw = DailyDraw(date=date_str)
                db.add(draw)

            draw.special_prize = db_prize
            draw.first_prize = g1_prize
            draw.set_all_prizes(clean_results)

        elif region_code == "MT":
            db_prize = results.get("DB", [""])[0] if results.get("DB") else ""
            draw = db.query(DailyDrawMT).filter(DailyDrawMT.date == date_str).first()
            if not draw:
                draw = DailyDrawMT(date=date_str, province="ALL")
                db.add(draw)
            draw.special_prize = db_prize
            draw.all_prizes = json.dumps(results)

        elif region_code == "MN":
            db_prize = results.get("DB", [""])[0] if results.get("DB") else ""
            draw = db.query(DailyDrawMN).filter(DailyDrawMN.date == date_str).first()
            if not draw:
                draw = DailyDrawMN(date=date_str, province="ALL")
                db.add(draw)
            draw.special_prize = db_prize
            draw.all_prizes = json.dumps(results)

        db.commit()
        logger.info(f"✅ Đã lưu kết quả {region_code} ngày {date_str} vào DB.")

        # AUTO-INVALIDATE FEATURE CACHE: Xóa cache cũ ngay khi có dữ liệu mới
        # Đảm bảo mọi caller (bulk_scrape, query_draw, scheduler) đều "dắt theo" cache reset
        if invalidate_cache:
            try:
                from src.data.feature_cache import FeatureCacheManager
                FeatureCacheManager().invalidate_all()
                logger.info(f"🧹 Feature Cache đã được xóa sau khi cập nhật dữ liệu {region_code} ngày {date_str}.")
            except Exception as cache_err:
                logger.warning(f"⚠️ Không thể xóa Feature Cache (sẽ tự làm mới lần train tiếp theo): {cache_err}")

    except Exception as e:
        db.rollback()
        logger.error(f"❌ Lỗi khi lưu kết quả ngày {date_str}: {e}")
    finally:
        db.close()

def cleanup_old_vltk_signals(days: int = 3):
    """
    Garbage Collection: Xóa các tín hiệu nháp (hit_count = -1) cũ hơn X ngày
    để tránh phình to database (Task 1.2).
    """
    db = SessionLocal()
    try:
        from datetime import datetime, timedelta
        cutoff_date = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
        
        deleted = db.query(VLTKSignal).filter(
            VLTKSignal.hit_count == -1,
            VLTKSignal.date < cutoff_date
        ).delete()
        
        db.commit()
        if deleted > 0:
            logger.info(f"🧹 Đã xóa {deleted} tín hiệu VLTK nháp quá hạn ({days} ngày).")
    except Exception as e:
        db.rollback()
        logger.error(f"❌ Lỗi khi dọn dẹp VLTK Signals: {e}")
    finally:
        db.close()
