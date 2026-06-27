import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
import os
import pandas as pd
import logging
from pathlib import Path
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.ml_brain import MLBrain

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

def generate_m3_top_parquet(region: str = "MB"):
    """
    Trích xuất và Cache một Feature Matrix thu gọn, CHỈ CHỨA các cột cần thiết cho M3_Top.
    Mục tiêu: Đưa dung lượng từ ~200MB (Full Matrix) xuống còn <20MB để Optuna chạy siêu tốc.
    """
    logger.info("="*60)
    logger.info(f"📦 BẮT ĐẦU CACHE PARQUET CHO M3_TOP ({region})")
    logger.info("="*60)

    # 1. Gọi Feature Engineer (Tự động ăn ké bộ Cache siêu tốc của feature_cache.py)
    fe = FeatureEngineer()
    logger.info("Đang nạp Full Feature Matrix...")
    from datetime import datetime, timedelta
    start_dt = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
    df_full = fe.build_dataset(start_date=start_dt, region_code=region, mode="train", use_cache=False, skip_m2=True)
    
    if df_full is None or len(df_full) == 0:
        logger.error("Không có dữ liệu! Hãy kiểm tra Database.")
        return

    logger.info(f"✅ Đã nạp thành công Full Matrix: {df_full.shape[0]} dòng, {df_full.shape[1]} cột.")

    # 2. Lọc Cột (Feature Selection) dành riêng cho M3_Top
    # Chúng ta chỉ giữ lại:
    # - Meta: date, number
    # - Label: is_top_2, match_2_hits (Dùng cho PnL tính toán)
    # - VLTK M3_Top Features: Các cột bắt đầu bằng m3_ và kết thúc bằng _lag1
    # - Bazi / Qimen: bazi_, qimen_, tiet_khi_
    # - Stats: gan, freq, trending_score
    
    selected_cols = ['date', 'number', 'is_top_2', 'match_2_hits']
    
    # Quét tất cả các cột để nhặt feature
    feature_cols = []
    for col in df_full.columns:
        if col.startswith('m3_') and col.endswith('_lag1'):
            feature_cols.append(col)
        elif col.startswith('bazi_') or col.startswith('qimen_') or col.startswith('tiet_khi_'):
            feature_cols.append(col)
        elif col in ['gan', 'max_gan', 'gan_ratio', 'freq_30', 'freq_7', 'is_drop', 'trending_score']:
            feature_cols.append(col)
        elif col.startswith('mn_') or col.startswith('mt_'): # Bleed-over features
            feature_cols.append(col)

    # Đảm bảo không trùng lặp cột
    final_cols = list(set(selected_cols + feature_cols))
    
    # Lọc DataFrame
    logger.info("Đang lọc cột (Feature Selection) dành riêng cho M3_Top...")
    df_m3 = df_full[[c for c in final_cols if c in df_full.columns]].copy()
    
    # Ép kiểu dữ liệu (Downcasting) để tiết kiệm RAM tối đa cho Optuna
    for col in df_m3.columns:
        if df_m3[col].dtype == 'float64':
            df_m3[col] = df_m3[col].astype('float32')
        elif df_m3[col].dtype == 'int64':
            df_m3[col] = df_m3[col].astype('int32')
            
    logger.info(f"✅ Đã thu gọn Matrix: Còn {df_m3.shape[1]} cột (Giảm từ {df_full.shape[1]} cột).")

    # 3. Lưu ra file Parquet siêu tốc
    data_dir = Path(__file__).resolve().parent.parent.parent / "docs" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    parquet_path = data_dir / f"m3_top_training_matrix_{region}.parquet"
    
    df_m3.to_parquet(parquet_path, index=False)
    file_size_mb = parquet_path.stat().st_size / (1024 * 1024)
    logger.info(f"💾 Đã xuất file Parquet thành công: {parquet_path.name} ({file_size_mb:.2f} MB)")

    # 4. Cập nhật ML Brain
    brain = MLBrain()
    brain.update_m3_top_cache_status(True)
    logger.info("🧠 ML Brain đã ghi nhớ trạng thái Cache.")

if __name__ == "__main__":
    generate_m3_top_parquet()
