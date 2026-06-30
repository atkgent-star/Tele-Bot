import pandas as pd
import numpy as np
from scipy.stats import chisquare
from statsmodels.stats.diagnostic import acorr_ljungbox
import os

from src.data.data_loader import load_kqxs_history

def test_uniformity(draws_3digit, n_bins=1000):
    """
    Chi-squared goodness-of-fit test.
    H0: Distribution of 3-digit draws is Uniform(0, 999)
    """
    from collections import Counter
    counts = Counter(draws_3digit)
    observed = [counts.get(i, 0) for i in range(n_bins)]
    n_total = sum(observed)
    expected = [n_total / n_bins] * n_bins
    
    chi2, p_value = chisquare(observed, expected)
    print(f"--- CHI-SQUARE TEST FOR UNIFORMITY ---")
    print(f"Tổng số mẫu (draws): {n_total}")
    print(f"Chi² = {chi2:.2f}, p-value = {p_value:.6f}")
    
    if p_value < 0.05:
        print(f"✅ KẾT LUẬN: CÓ bias đáng kể (Reject H0). Có thể khai thác ML!")
    else:
        print(f"❌ KẾT LUẬN: KHÔNG thể phân biệt với Random (Accept H0). Khả năng cao ML chỉ học nhiễu.")
    print("-" * 40)
    return p_value

def test_autocorrelation(draws_sequence, lags=[1, 2, 3, 7]):
    """Ljung-Box test: H0 = no autocorrelation (independent over time)"""
    print(f"--- LJUNG-BOX TEST FOR AUTOCORRELATION ---")
    try:
        result = acorr_ljungbox(draws_sequence, lags=lags, return_df=True)
        print(result)
        
        has_autocorr = any(result['lb_pvalue'] < 0.05)
        if has_autocorr:
            print("✅ KẾT LUẬN: Có sự phụ thuộc theo thời gian (Autocorrelation). Các số hôm qua ảnh hưởng hôm nay!")
        else:
            print("❌ KẾT LUẬN: Các ngày độc lập với nhau hoàn toàn (IID). Các feature Lag không có tác dụng.")
    except Exception as e:
        print(f"Lỗi khi chạy Ljung-Box: {e}")
    print("-" * 40)

if __name__ == "__main__":
    print("🚀 Đang tải toàn bộ lịch sử Draw History Miền Bắc để test bias...")
    raw = load_kqxs_history(region_code="MB")
    
    # Lấy các giải >= 3 chữ số
    valid_prizes = raw[raw["value_len"] >= 3].copy()
    valid_prizes["last3"] = valid_prizes["value"].astype(str).str.zfill(5).str[-3:].astype(int)
    
    # 1. Test Uniformity (Tất cả giải có >= 3 số)
    draws_3d = valid_prizes["last3"].tolist()
    test_uniformity(draws_3d, n_bins=1000)
    
    # 2. Test Autocorrelation (Chỉ lấy giải Đặc Biệt để tạo time series đơn)
    db_draws = valid_prizes[valid_prizes["prize_name"] == "ĐB"].sort_values("date")
    db_sequence = db_draws["last3"].tolist()
    test_autocorrelation(db_sequence, lags=[1, 2, 3, 7, 30])
