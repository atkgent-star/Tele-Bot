import os
import json
import logging
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Any

from sklearn.calibration import IsotonicRegression
from src.data.database import SessionLocal, ModelSignal

logger = logging.getLogger(__name__)

class B2_Calibrator:
    """
    B2: Calibrator (Bộ Nắn Chỉnh Xác Suất)
    Có 2 nhiệm vụ:
    1. Un-weighting (Khử lạm phát xác suất do scale_pos_weight).
    2. (Tương lai) Walk-Forward Calibration dùng Isotonic Regression.
    """
    
    def __init__(self, cache_path="cache/system_state.json"):
        self.cache_path = cache_path
        self.lookback_days = 30
        self.calibrators = {} # Chứa mô hình IsotonicRegression cho từng model_name
        self.method_used = "platt_unweighting"
        
    def _unweight_probability(self, p: float, w: float) -> float:
        """
        Khử lạm phát xác suất dùng biến thể Platt Scaling.
        p_calibrated = p / (p + w * (1 - p))
        """
        # Tránh division by zero hoặc p = 1.0 (sẽ làm mẫu số = 1)
        p = max(1e-9, min(1.0 - 1e-9, p))
        return p / (p + w * (1 - p))

    def fit(self):
        """
        [GAP 1 & 3 FIXED] Học từ lịch sử 30 ngày qua Isotonic Regression.
        """
        print(" B2 Calibrator: Đang thu thập dữ liệu lịch sử (30 days)...")
        db = SessionLocal()
        try:
            cutoff_date = (datetime.now() - timedelta(days=self.lookback_days)).strftime('%Y-%m-%d')
            signals = db.query(ModelSignal).filter(
                ModelSignal.date >= cutoff_date,
                ModelSignal.status != "PENDING"
            ).all()
            
            # Phân loại theo model_name
            data_by_model = {}
            for s in signals:
                if s.model_name not in data_by_model:
                    data_by_model[s.model_name] = {'probas': [], 'labels': []}
                data_by_model[s.model_name]['probas'].append(s.confidence_score)
                data_by_model[s.model_name]['labels'].append(1 if s.status == "WIN" else 0)
                
            trained_count = 0
            for m_name, data in data_by_model.items():
                X = np.array(data['probas'])
                y = np.array(data['labels'])
                
                # Cần ít nhất 10 mẫu có cả 2 class để huấn luyện Isotonic
                if len(X) >= 10 and len(np.unique(y)) > 1:
                    ir = IsotonicRegression(out_of_bounds='clip')
                    ir.fit(X, y)
                    self.calibrators[m_name] = ir
                    trained_count += 1
                    
            if trained_count > 0:
                self.method_used = "isotonic_regression"
                print(f"✅ B2 Calibrator: Đã huấn luyện Isotonic Regression cho {trained_count} models.")
            else:
                print("⚠️ B2 Calibrator: Không đủ dữ liệu 30 ngày, Fallback về Platt Scaling.")
        except Exception as e:
            print(f"❌ B2 Calibrator (Lỗi truy xuất DB): {e}")
        finally:
            db.close()

    def calibrate_array(self, model_key: str, proba_array: np.ndarray) -> np.ndarray:
        """
        [GAP 2 FIXED] Nắn chỉnh mảng xác suất OOF dùng cho Train Time (A_Allocator).
        """
        if model_key in self.calibrators:
            return self.calibrators[model_key].predict(proba_array)
            
        is_3d = "3" in model_key
        w = 999.0 if is_3d else 99.0
        v_unweight = np.vectorize(lambda p: self._unweight_probability(p, w))
        return v_unweight(proba_array)

    def calibrate(self, proba_dict: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, float]]:
        """
        Nhận vào proba_dict chứa xác suất thô từ M1, M2, M3.
        Sử dụng Isotonic Regression (nếu có) hoặc Fallback về Platt Scaling.
        """
        print(" B2 Calibrator: Đang nắn chỉnh xác suất (Un-weighting)...")
        calibrated_dict = {}
        
        for model_key, preds in proba_dict.items():
            # Xác định trọng số dựa trên loại model (2D hay 3D)
            # 2D: scale_pos_weight = 99 (do tỷ lệ 1/100)
            # 3D: scale_pos_weight = 999 (do tỷ lệ 1/1000)
            is_3d = "3" in model_key
            w = 999.0 if is_3d else 99.0
            
            calibrated_preds = {}
            for num, p in preds.items():
                if "top" in model_key or "match" in model_key:
                    # Nắn chỉnh xác suất
                    if p <= 1.0:
                        if model_key in self.calibrators:
                            # Dùng Isotonic Regression
                            # [BUG FIX]: Isotonic Regression với 30 days data tạo ra các bậc thang phẳng (flat steps),
                            # khiến hàng chục số có cùng xác suất -> A_Allocator bốc bừa theo thứ tự [32, 33, 34].
                            # Fix: Cộng thêm một epsilon rất nhỏ từ p gốc để giữ lại độ phân giải ranking (Tie-breaker)
                            base_calib = float(self.calibrators[model_key].predict([p])[0])
                            calibrated_preds[num] = min(1.0, base_calib + (p * 1e-4))
                        else:
                            # Fallback
                            calibrated_preds[num] = self._unweight_probability(p, w)
                    else:
                        calibrated_preds[num] = p
                else:
                    calibrated_preds[num] = p
            
            calibrated_dict[model_key] = calibrated_preds
            
            # Tính toán thông số để debug
            if len(preds) > 0:
                raw_max = max(preds.values())
                calib_max = max(calibrated_preds.values())
                # In vài trường hợp điển hình
                if raw_max > 0.01:
                    print(f"  - {model_key}: Max Raw = {raw_max*100:.1f}% -> Calibrated = {calib_max*100:.1f}%")
        
        self._save_to_cache()
        return calibrated_dict

    def _save_to_cache(self):
        """Lưu trạng thái vào cache/system_state.json"""
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        
        state_data = {}
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, "r", encoding="utf-8") as f:
                    state_data = json.load(f)
            except json.JSONDecodeError:
                pass
                
        if "calibrator" not in state_data:
            state_data["calibrator"] = {}
            
        state_data["calibrator"]["current"] = {
            "status": "active",
            "lookback_days": self.lookback_days,
            "method": self.method_used,
            "description": f"B2 {self.method_used} applied"
        }
        
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(state_data, f, indent=4, ensure_ascii=False)
