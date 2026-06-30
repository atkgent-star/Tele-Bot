import pytest
import pandas as pd
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.inference_m3_top import run_top3_inference

def test_build_3digit_dataset():
    df = FeatureEngineer.build_3digit_dataset(mode="train", start_date="2026-06-01", end_date="2026-06-02", use_cache=False)
    
    # 2 ngày * 1000 = 2000 dòng
    assert len(df) == 2000, f"Phải có đúng 2000 dòng, nhận được {len(df)}"
    assert "number_3d" in df.columns
    assert "center" in df.columns
    assert "last2" in df.columns
    assert "is_top3" in df.columns
    
    # Check 1 winner per day for Top3
    assert df["is_top3"].sum() == 2, f"Mỗi ngày chỉ có đúng 1 winner Top3, nhận được {df['is_top3'].sum()}"
    
    # Đảm bảo format số đúng 3 ký tự (000-999)
    assert (df["number_3d"] >= 0).all() and (df["number_3d"] <= 999).all(), "number_3d phải trong khoảng 0-999"
    
    # Kiểm tra tính toàn vẹn kiểu dữ liệu để chống OOM
    for col in df.select_dtypes(include=['float64']).columns:
        assert False, f"Cột {col} vẫn là float64! Phải ép về float32 để chống OOM."
        
def test_payout_logic():
    # Unit test nhỏ cho payout Kelly
    from src.strategy.inference_m3_top import compute_fractional_kelly
    
    # Lãi dương (edge > 0)
    # Win prob = 0.003, payout = 400x -> edge = 0.003*400 - 0.997 = 1.2 - 0.997 = +0.203
    kelly_positive = compute_fractional_kelly(0.003, 400.0, 0.25)
    assert kelly_positive > 0.0, "Edge dương phải có Kelly > 0"
    
    # Lãi âm (edge < 0)
    # Win prob = 0.001, payout = 400x -> edge = 0.001*400 - 0.999 = 0.4 - 0.999 = -0.599
    kelly_negative = compute_fractional_kelly(0.001, 400.0, 0.25)
    assert kelly_negative == 0.0, "Edge âm Kelly phải bằng 0 (không vào tiền)"
