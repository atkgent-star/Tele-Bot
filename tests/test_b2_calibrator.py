import os
import sys
import numpy as np
from sklearn.metrics import brier_score_loss

# Ensure module is accessible
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.strategy.b2_calibrator import B2_Calibrator

def test_brier_score_improvement():
    print("\n🧪 THỬ NGHIỆM: B2 Calibrator - Kiểm tra Brier Score (Un-weighting)")
    b2 = B2_Calibrator()
    
    # Giả lập tình huống: Mô hình dự báo True (1) và False (0)
    # Vì scale_pos_weight = 99, các xác suất sinh ra thường bị đẩy lên rất cao dù thực tế tỷ lệ trúng là 1%
    np.random.seed(42)
    
    # Tạo 1000 mẫu, tỷ lệ trúng thực tế là 1%
    y_true = np.zeros(1000)
    y_true[:10] = 1 
    np.random.shuffle(y_true)
    
    # Giả lập raw proba từ mô hình bị overconfidence do XGBoost scale_pos_weight=99
    # Khi dự báo sai (y=0), proba vẫn khá cao, vd 0.5-0.8
    # Khi dự báo đúng (y=1), proba rất cao, vd 0.8-0.99
    raw_probas = []
    for y in y_true:
        if y == 1:
            raw_probas.append(np.random.uniform(0.8, 0.99))
        else:
            raw_probas.append(np.random.uniform(0.1, 0.8))
    
    raw_probas = np.array(raw_probas)
    
    # Tính Brier Score cho Raw Proba (MSE giữa dự báo và thực tế)
    brier_raw = brier_score_loss(y_true, raw_probas)
    
    # Áp dụng B2 Calibrator (Un-weighting)
    b2.fit()
    
    mock_proba_dict = {
        "m1_match2": {str(i): float(p) for i, p in enumerate(raw_probas)}
    }
    
    calibrated_dict = b2.calibrate(mock_proba_dict)
    calibrated_probas = np.array(list(calibrated_dict["m1_match2"].values()))
    
    # Tính Brier Score cho Calibrated Proba
    brier_calibrated = brier_score_loss(y_true, calibrated_probas)
    
    print(f"📊 Brier Score (Raw)       : {brier_raw:.4f}")
    print(f"📊 Brier Score (Calibrated): {brier_calibrated:.4f}")
    
    if brier_calibrated < brier_raw:
        print("✅ THÀNH CÔNG: Brier Score đã GIẢM (Tốt hơn) sau khi nắn chỉnh qua B2!")
    else:
        print("❌ THẤT BẠI: Brier Score không cải thiện.")

    print("\n🧪 THỬ NGHIỆM: B2 Calibrator - Kiểm tra calibrate_array()")
    arr_calibrated = b2.calibrate_array("m1_match2", raw_probas)
    print(f"  - Sample raw: {raw_probas[:3]}")
    print(f"  - Sample cal: {arr_calibrated[:3]}")
    print("✅ THÀNH CÔNG: calibrate_array chạy không lỗi!")

if __name__ == "__main__":
    test_brier_score_improvement()
