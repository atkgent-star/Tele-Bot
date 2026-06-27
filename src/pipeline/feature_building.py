from datetime import datetime
import pandas as pd
from src.strategy.feature_engineer import FeatureEngineer

def build_inference_features():
    """Trích xuất Feature Matrix cho suy luận"""
    print("\n⏳ Đang trích xuất Feature Matrix...")
    fe = FeatureEngineer()
    df_infer = fe.build_dataset(region_code="MB", mode="inference")
    
    if df_infer.empty:
        print("⚠️ Không có dữ liệu để suy luận.")
        return None, None, None, None
        
    target_date = datetime.now().strftime('%Y-%m-%d')
    if target_date in df_infer['date'].values:
        infer_date = target_date
    else:
        infer_date = df_infer['date'].max()
        
    print(f"🗓️ Ngày dự báo: {infer_date}")
    
    targets = ['match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits']
    X_raw = df_infer.drop(columns=targets + ['date', 'number', 'is_winner', 'is_inference'], errors='ignore')
    
    # Sửa lỗi Data Leakage & Scrambled Categories: Không dùng factorize() mà dùng get_dummies()
    X = pd.get_dummies(X_raw).astype(float)
        
    day_data_X = X[df_infer['date'] == infer_date]
    day_data_numbers = df_infer[df_infer['date'] == infer_date]['number'].values
    
    return df_infer, infer_date, day_data_X, day_data_numbers
