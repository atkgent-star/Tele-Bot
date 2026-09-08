import sys
import os
import logging
from pathlib import Path

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

def main():
    print("="*60)
    print("🚀 BẮT ĐẦU SINH FEATURE MATRIX (ZERO-LEAKAGE)")
    print("="*60)
    
    fe = FeatureEngineer()
    
    print("1. Sinh dữ liệu cho MB (Miền Bắc) - Chế độ Train...")
    df_mb_train = fe.build_dataset(region_code="MB", mode="train", use_cache=True)
    print(f"✅ Đã tạo/cache thành công MB Train: {len(df_mb_train)} dòng.")
    
    print("2. Sinh dữ liệu cho MB (Miền Bắc) - Chế độ Inference...")
    df_mb_inf = fe.build_dataset(region_code="MB", mode="inference", use_cache=True)
    print(f"✅ Đã tạo/cache thành công MB Inference: {len(df_mb_inf)} dòng.")

    print("\n🎉 TOÀN BỘ CACHE ĐÃ ĐƯỢC TẠO THÀNH CÔNG VỚI SHIFT(1)!")
    print("="*60)

if __name__ == "__main__":
    main()
