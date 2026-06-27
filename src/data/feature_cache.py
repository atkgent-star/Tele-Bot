import pandas as pd
import hashlib
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

CACHE_DIR = Path("e:/GrowMindset/Dinh so/.abi_cache/features")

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
                json.dump({"files": {}}, f)

    def _get_registry(self) -> dict:
        try:
            with open(self.registry_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {"files": {}}

    def _save_registry(self, data: dict):
        with open(self.registry_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4)

    def generate_cache_key(self, start_date: str, end_date: str, region_code: str, mode: str) -> str:
        """Tạo khóa băm duy nhất cho tập tham số request"""
        raw_key = f"{start_date}_{end_date}_{region_code}_{mode}"
        return hashlib.md5(raw_key.encode()).hexdigest()

    def get_cache(self, cache_key: str) -> pd.DataFrame:
        """Lấy Data từ Cache Parquet."""
        file_path = CACHE_DIR / f"{cache_key}.parquet"
        
        if file_path.exists():
            logger.info(f"⚡ [CACHE HIT] Đang nạp Feature Matrix từ: {file_path.name}")
            return pd.read_parquet(file_path)
            
        return None

    def save_cache(self, cache_key: str, df: pd.DataFrame, start_date: str, end_date: str, region_code: str, mode: str):
        """Lưu DataFrame vào Cache Parquet."""
        file_path = CACHE_DIR / f"{cache_key}.parquet"
        df.to_parquet(file_path, index=False)
        logger.info(f"💾 Đã lưu Cache Matrix vào: {file_path.name}")
        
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
        """Xóa toàn bộ Cache (Thường dùng sau khi Cào dữ liệu KQXS mới cuối ngày)"""
        for f in CACHE_DIR.glob("*.parquet"):
            f.unlink()
        self._init_registry()
        logger.info("🧹 Đã dọn dẹp toàn bộ Feature Cache cũ.")

if __name__ == "__main__":
    manager = FeatureCacheManager()
    manager.invalidate_all()
