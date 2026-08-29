import sys
import os
import logging
import time
import pandas as pd

sys.path.append('.')
from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder
from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def build_and_save_regime_cache(region_code: str = "MB", output_path: str = "cache/regime_stats_12d_MB.parquet"):
    """
    Trích xuất và lưu cache 16-D Market Regime Vectors cho toàn bộ lịch sử.
    Đảm bảo 100% Zero Data Leakage: Mỗi ngày T chỉ tính dựa trên cửa sổ [T - max_window -> T-1].
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    logger.info(f"⏳ Đang nạp Feature Matrix cơ sở cho vùng '{region_code}'...")
    
    fe = FeatureEngineer()
    # Nạp dataset thô từ cache nếu có
    df_raw = fe.build_dataset(region_code=region_code, use_cache=True)
    
    logger.info(f"📊 Đã nạp {len(df_raw)} dòng dữ liệu ({df_raw['date'].nunique()} ngày).")
    logger.info("⚙️ Bắt đầu trích xuất Regime Vectors (100% Point-in-Time T-1)...")
    
    t0 = time.time()
    builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
    regime_df = builder.compute_batch(df_raw)
    elapsed = time.time() - t0
    
    logger.info(f"✅ Hoàn tất tính toán trong {elapsed:.2f} giây.")
    logger.info(f"💾 Đang lưu cache vào '{output_path}'...")
    
    regime_df.to_parquet(output_path, index=False)
    logger.info(f"🎉 Đã lưu thành công cache Regime Vectors ({len(regime_df)} ngày, {len(regime_df.columns)} cột).")
    
    # In một vài dòng kiểm tra
    print("\nKiểm tra 5 dòng gần nhất:")
    print(regime_df.tail(5)[['date', 'regime_dim_0', 'regime_dim_1', 'regime_dim_4', 'regime_dim_8', 'regime_dim_11']])

if __name__ == '__main__':
    build_and_save_regime_cache()
