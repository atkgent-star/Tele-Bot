import os
import sys
import glob
import json
import pandas as pd
import xgboost as xgb

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.data.database import SessionLocal, DailyDraw
from src.strategy.feature_engineer import FeatureEngineer

def main():
    fe = FeatureEngineer()
    
    # Load today's inference dataset
    df_infer = fe.build_dataset(region_code="MB", mode="inference", use_cache=False)
    if df_infer.empty:
        print("❌ Lỗi: Dữ liệu inference rỗng.")
        return
        
    infer_date = df_infer['date'].iloc[0]
    print(f"\n--- INFERENCE DATE: {infer_date} ---")
    
    # Lấy hàng của số 89
    row_89 = df_infer[df_infer['number'] == 89]
    if row_89.empty:
        print("❌ Lỗi: Không tìm thấy số 89 trong dữ liệu inference.")
        return
        
    row_89 = row_89.iloc[0]
    
    print("\n--- FEATURES OF NUMBER 89 TODAY ---")
    print(f"Gan (Days since last hit): {row_89.get('gan', 'N/A')}")
    print(f"Max Gan: {row_89.get('max_gan', 'N/A')}")
    print(f"Gan Ratio: {row_89.get('gan_ratio', 'N/A')}")
    print(f"Freq 30: {row_89.get('freq_30', 'N/A')}")
    print(f"Freq 7: {row_89.get('freq_7', 'N/A')}")
    print(f"Trending Score: {row_89.get('trending_score', 'N/A')}")
    
    # In một số đặc trưng bát tự / kỳ môn hôm nay
    print("\n--- SAMPLE ASTRO FEATURES FOR TODAY ---")
    astro_cols = [c for c in df_infer.columns if 'stem' in c.lower() or 'branch' in c.lower() or 'qimen' in c.lower() or 'bazi' in c.lower()]
    for col in astro_cols[:5]:
        print(f"{col}: {row_89[col]}")

if __name__ == "__main__":
    main()
