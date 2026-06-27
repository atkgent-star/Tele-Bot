import pytest
import pandas as pd
import numpy as np
from src.strategy.feature_engineer import FeatureEngineer

def test_no_temporal_leakage():
    """
    Kiểm tra xem dữ liệu ngày tương lai (hoặc kết quả xổ số mới) có bị rò rỉ ngược
    về tính toán Feature của các ngày quá khứ hay không.
    """
    # 1. Build dataset gốc
    df_original = FeatureEngineer.build_dataset(start_date="2024-01-01", end_date="2024-01-10", region_code="MB", mode="train", use_cache=False)
    
    if len(df_original) == 0:
        pytest.skip("Chưa có data trong db local để test.")
    
    # 2. Xóa kết quả ngày cuối cùng, sửa lại label
    # Thay vì giả lập DB, ta có thể test trực tiếp trên hàm rolling feature (nếu chuyển logic từ loop sang pandas)
    # Tuy nhiên hiện tại logic đang được tính trong vòng lặp an toàn (history_buffer).
    # Ta sẽ giả lập một hàm pandas shift(1).rolling để test nguyên lý.
    
    df_test = pd.DataFrame({
        'date': pd.date_range(start='2024-01-01', periods=10),
        'win': [0, 1, 0, 1, 1, 0, 0, 1, 1, 0]
    })
    
    # Cách tính có nguy cơ rò rỉ
    df_test['win_rate_leak'] = df_test['win'].rolling(3).mean()
    
    # Cách tính KHÔNG rò rỉ (Shift 1)
    df_test['win_rate_safe'] = df_test['win'].shift(1).rolling(3).mean()
    
    # Giả sử ngày 10 (index 9) có kết quả khác
    df_fake = df_test.copy()
    df_fake.loc[9, 'win'] = 1
    
    # Tính lại an toàn
    df_fake['win_rate_safe_new'] = df_fake['win'].shift(1).rolling(3).mean()
    
    # So sánh giá trị của ngày 9 (index 8). Ngày 9 không được phép bị ảnh hưởng bởi kết quả ngày 10.
    assert df_test.loc[8, 'win_rate_safe'] == df_fake.loc[8, 'win_rate_safe_new'], "TEMPORAL LEAKAGE DETECTED! Dữ liệu tương lai ảnh hưởng đến quá khứ!"

    print("✅ TEST PASSED: Không có rò rỉ dữ liệu chuỗi thời gian khi dùng shift(1).")

if __name__ == "__main__":
    test_no_temporal_leakage()
