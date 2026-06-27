import numpy as np
import pandas as pd
from src.strategy.combo_feature_engineer import ComboFeatureEngineer

def test_co_occur_leakage():
    # Tạo fake hit_df
    dates = pd.date_range("2026-06-01", "2026-06-10").strftime("%Y-%m-%d").tolist()
    # 10 ngày, cột 10 và 20 nổ cùng nhau vào ngày 2, 5, 8
    hit_data = np.zeros((10, 100), dtype=int)
    hit_data[1, 10] = 1; hit_data[1, 20] = 1  # 02-06
    hit_data[4, 10] = 1; hit_data[4, 20] = 1  # 05-06
    hit_data[7, 10] = 1; hit_data[7, 20] = 1  # 08-06
    
    hit_df = pd.DataFrame(hit_data, index=dates)
    
    cfe = ComboFeatureEngineer()
    series = cfe._compute_rolling_co_occur(hit_df, 10, 20, window=3)
    
    # Kiểm tra ngày 2: vì dùng shift(1), ngày 2 không đc nhìn thấy nổ của ngày 2
    assert series.loc["2026-06-02"] == 0
    # Ngày 3: nhìn thấy nổ của ngày 2
    assert series.loc["2026-06-03"] == 1
    # Ngày 5: Không nhìn thấy nổ ngày 5, chỉ nhìn thấy 4, 3, 2 (nổ ngày 2) -> sum=1
    assert series.loc["2026-06-05"] == 1
    # Ngày 6: nhìn thấy 5, 4, 3 (có nổ ngày 5) -> sum=1
    assert series.loc["2026-06-06"] == 1
    
    # Như vậy, shift(1) đảm bảo không leakage
    print("Co-occurrence leakage test passed!")
