from datetime import datetime
import pandas as pd
from src.strategy.feature_engineer import FeatureEngineer

def build_inference_features(target_date_str: str = None):
    """Trích xuất Feature Matrix cho suy luận"""
    print("\n⏳ Đang trích xuất Feature Matrix...")
    fe = FeatureEngineer()
    df_infer = fe.build_dataset(region_code="MB", mode="inference")
    
    if df_infer.empty:
        print("⚠️ Không có dữ liệu để suy luận.")
        return None, None, None, None, None, None
        
    if target_date_str:
        target_date = target_date_str
    else:
        target_date = datetime.now().strftime('%Y-%m-%d')
    # Filter 3D dataset by start_date to prevent OOM (only need today and recent days)
    # Get last 7 days as buffer for inference features
    import datetime as dt
    start_date_infer = (dt.datetime.now() - dt.timedelta(days=7)).strftime('%Y-%m-%d')
    df_infer_3d = fe.build_3digit_dataset(start_date=start_date_infer, region_code="MB", mode="inference")
        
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
    
    # Xử lý cho 3D
    if not df_infer_3d.empty:
        X_raw_3d = df_infer_3d.drop(columns=targets + ['date', 'number_3d', 'is_winner', 'is_inference'], errors='ignore')
        X_3d = pd.get_dummies(X_raw_3d).astype(float)
        day_data_X_3d = X_3d[df_infer_3d['date'] == infer_date]
        day_data_numbers_3d = df_infer_3d[df_infer_3d['date'] == infer_date]['number_3d'].values
    else:
        day_data_X_3d = None
        day_data_numbers_3d = None
    
    return df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d
