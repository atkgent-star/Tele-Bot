import pandas as pd
import numpy as np
import sys
import os

# Đảm bảo đường dẫn module được add đúng cách
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer

def test_no_temporal_leakage():
    print("Testing temporal leakage in build_trending_matrix...")
    
    dates = pd.date_range(start='2024-01-01', periods=10, freq='D')
    prizes = {
        d.strftime('%Y-%m-%d'): [['12345'], ['67890']] for d in dates
    }
    
    series_original = pd.Series(prizes)
    
    # Thay đổi dữ liệu của ngày cuối cùng (giả lập data tương lai bị thay đổi)
    series_with_fake = series_original.copy()
    future_date = dates[-1].strftime('%Y-%m-%d')
    series_with_fake[future_date] = [['99999']]
    
    # Tính toán features
    trending_original = FeatureEngineer.build_trending_matrix(series_original, window=3)
    trending_fake = FeatureEngineer.build_trending_matrix(series_with_fake, window=3)
    
    # So sánh features của các ngày TRƯỚC ngày cuối cùng
    # Nếu có temporal leakage, việc thay đổi ngày cuối cùng sẽ làm thay đổi kết quả của các ngày trước đó
    past_dates = [d.strftime('%Y-%m-%d') for d in dates[:-1]]
    
    is_identical = trending_original.loc[past_dates].equals(trending_fake.loc[past_dates])
    
    if not is_identical:
        print("❌ TEMPORAL LEAKAGE DETECTED!")
        assert is_identical, "TEMPORAL LEAKAGE DETECTED in build_trending_matrix!"
    else:
        print("✅ test_no_temporal_leakage passed: Zero leakage detected.")

if __name__ == '__main__':
    test_no_temporal_leakage()
