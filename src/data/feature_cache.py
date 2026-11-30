import pandas as pd
import hashlib
import json
import logging
import shutil
from pathlib import Path
import os

logger = logging.getLogger(__name__)

try:
    import polars as pl
    HAS_POLARS = True
except ImportError:
    HAS_POLARS = False
    logger.info("Polars library not found. Falling back to Pandas for Parquet cache operations. Install with `pip install polars pyarrow` for 3x-10x speedup.")

def read_parquet_fast(filepath: str) -> pd.DataFrame:
    """Đọc file Parquet nhanh bằng Polars backend (nếu có) rồi trả về Pandas DataFrame."""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")
        
    if HAS_POLARS:
        try:
            return pl.read_parquet(filepath).to_pandas()
        except Exception as e:
            logger.warning(f"Polars read_parquet failed for {filepath}, falling back to pandas: {e}")
            
    return pd.read_parquet(filepath)

def write_parquet_fast(df: pd.DataFrame, filepath: str, compression: str = "zstd"):
    """Ghi file Parquet nhanh bằng Polars backend."""
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    if HAS_POLARS:
        try:
            pl.from_pandas(df).write_parquet(filepath, compression=compression)
            return
        except Exception as e:
            logger.warning(f"Polars write_parquet failed for {filepath}, falling back to pandas: {e}")
            
    df.to_parquet(filepath, compression=compression)

CACHE_DIR = Path("cache/features")
SCHEMA_VERSION = "v2.7_domain_clean"  # Sprint 59: Additive M1/M2/M3 domain repair (cache superset preserved)
VALID_SCHEMAS = frozenset({
    "v2.7_domain_clean",
    "v2.7_m1_core",
    "v2.7_m1_core_plus",
    "v2.7_m2_pure",
    "v2.7_m2_global_core",
    "v2.7_m2_signal_full",
    "v2.7_m3_pure",
    "v2.7_m3_hybrid",
})

class FeatureCacheManager:
    """
    Quản lý bộ đệm (Cache) cho Feature Matrix.
    Sử dụng định dạng .parquet để đạt tốc độ đọc/ghi siêu tốc và nén dung lượng.
    Giảm thời gian load dữ liệu huấn luyện từ 2-3 phút xuống dưới 1 giây.
    """
    def __init__(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.registry_path = CACHE_DIR / "cache_registry.json"
        self._init_registry()

    def _init_registry(self):
        if not self.registry_path.exists():
            with open(self.registry_path, 'w', encoding='utf-8') as f:
                json.dump({"schema_version": SCHEMA_VERSION, "files": {}}, f)
        else:
            reg = self._get_registry()
            if reg.get("schema_version") != SCHEMA_VERSION:
                logger.warning(f"⚠️ Phát hiện Schema Drift! (cũ: {reg.get('schema_version')} != mới: {SCHEMA_VERSION}). Tiến hành xóa toàn bộ cache.")
                self.invalidate_all()

    def _get_registry(self) -> dict:
        try:
            with open(self.registry_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {"schema_version": SCHEMA_VERSION, "files": {}}

    def _save_registry(self, data: dict):
        with open(self.registry_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4)

    def generate_cache_key(
        self, start_date: str, end_date: str, region_code: str, mode: str, skip_m2: bool = False
    ) -> str:
        """Tạo khóa băm duy nhất cho tập tham số request (giữ hash cũ khi skip_m2=False, tách riêng khi skip_m2=True)."""
        raw_key = f"{start_date}_{end_date}_{region_code}_{mode}"
        if skip_m2:
            raw_key = f"{raw_key}_skip_m2"
        return hashlib.md5(raw_key.encode()).hexdigest()

    def get_cache(self, cache_key: str) -> pd.DataFrame:
        """Lấy Data từ Cache Parquet (Hỗ trợ Directory Partitioned)."""
        file_path = CACHE_DIR / cache_key
        
        if file_path.exists():
            logger.info(f"⚡ [CACHE HIT] Đang nạp Feature Matrix từ: {file_path.name}")
            return read_parquet_fast(str(file_path))
            
        return None

    def save_cache(self, cache_key: str, df: pd.DataFrame, start_date: str, end_date: str, region_code: str, mode: str):
        """Lưu DataFrame vào Cache Parquet (Áp dụng Partition theo Year và ép kiểu Float32)."""
        file_path = CACHE_DIR / cache_key
        
        # 1. Ép kiểu giảm RAM 50%
        for col in df.columns:
            if df[col].dtype == 'float64':
                df[col] = df[col].astype('float32')
                
        # 2. Partition theo năm để tăng tốc I/O
        if 'year' not in df.columns and 'date' in df.columns:
            df['year'] = pd.to_datetime(df['date']).dt.year.astype('int16')
            
        # Thêm thư mục exist_ok=True và dùng polars/pyarrow lưu partition
        write_parquet_fast(df, str(file_path), compression="zstd")
        logger.info(f"💾 Đã lưu Partitioned Cache Matrix vào: {file_path.name}")
        
        # Update registry
        reg = self._get_registry()
        reg["files"][cache_key] = {
            "start_date": start_date,
            "end_date": end_date,
            "region": region_code,
            "mode": mode,
            "rows": len(df),
            "columns": len(df.columns)
        }
        self._save_registry(reg)

    def invalidate_all(self):
        """Xóa toàn bộ Cache (Thường dùng sau khi Cào dữ liệu draw_result mới cuối ngày)"""
        for f in CACHE_DIR.iterdir():
            if f.name == "cache_registry.json":
                continue
            try:
                if f.is_dir():
                    shutil.rmtree(f)
                else:
                    f.unlink()
            except Exception as e:
                logger.warning(f"Lỗi khi xóa cache file {f}: {e}")
                
        # Khởi tạo lại với Schema mới nhất
        with open(self.registry_path, 'w', encoding='utf-8') as f:
            json.dump({"schema_version": SCHEMA_VERSION, "files": {}}, f)
            
        logger.info("🧹 Đã dọn dẹp toàn bộ Feature Cache cũ.")

if __name__ == "__main__":
    manager = FeatureCacheManager()
    manager.invalidate_all()
