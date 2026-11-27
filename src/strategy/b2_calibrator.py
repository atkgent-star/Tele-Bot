import os
import glob
import json
import logging
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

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
    
    def __init__(
        self,
        cache_path: str = "cache/system_state.json",
        calibration_weights: Optional[Dict[str, float]] = None,
    ):
        self.cache_path = cache_path
        self.lookback_days = 30
        self.calibrators = {} # Chứa mô hình IsotonicRegression cho từng model_name
        self.calibration_weights: Dict[str, float] = dict(calibration_weights) if calibration_weights else {}
        self._threshold_weight_cache: Dict[str, float] = {}
        self.method_used = "platt_unweighting"

    def _resolve_weight(self, model_key: str) -> float:
        """Resolve per-model unweighting prior from explicit overrides, *_threshold.json, or stream defaults.
        (Phân giải trọng số calibration theo override, *_threshold.json hoặc mặc định stream.)
        """
        key_str = str(model_key)
        if key_str in self.calibration_weights:
            return float(self.calibration_weights[key_str])
        for k, v in self.calibration_weights.items():
            if k and k in key_str:
                return float(v)

        if key_str in self._threshold_weight_cache:
            return self._threshold_weight_cache[key_str]

        champ_dir = "models_champion"
        if os.path.isdir(champ_dir):
            candidate_files = []
            exact_thr = os.path.join(champ_dir, f"{key_str}_threshold.json")
            if os.path.isfile(exact_thr):
                candidate_files.append(exact_thr)
            else:
                candidate_files.extend(sorted(glob.glob(os.path.join(champ_dir, f"*{key_str}*_threshold.json"))))
            for thr_path in candidate_files:
                try:
                    with open(thr_path, "r", encoding="utf-8") as jf:
                        meta = json.load(jf)
                    cw = meta.get("calibration_weight")
                    if cw is not None and float(cw) > 0.0:
                        val = float(cw)
                        self._threshold_weight_cache[key_str] = val
                        return val
                except Exception:
                    continue

        if "match2" in key_str:
            w = 3.17
        elif "top2" in key_str:
            w = 99.0
        elif "top3" in key_str:
            w = 999.0
        elif "match3" in key_str:
            w = 36.0
        elif "combo2" in key_str:
            w = 15.0
        else:
            w = 999.0 if "3" in key_str else 99.0
        self._threshold_weight_cache[key_str] = w
        return w
        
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
            # Strictly fit only on settled WIN/LOSE signals; never feed NO_TRADE rows as label 0
            # (Chỉ học từ các lệnh đã kết toán WIN/LOSE, tuyệt đối không nạp NO_TRADE làm nhãn 0)
            signals = db.query(ModelSignal).filter(
                ModelSignal.date >= cutoff_date,
                ModelSignal.status.in_(["WIN", "LOSE", "LOSS"]),
            ).all()
            
            # Phân loại theo model_name
            data_by_model = {}
            for s in signals:
                if s.confidence_score is None:
                    continue
                if s.model_name not in data_by_model:
                    data_by_model[s.model_name] = {'probas': [], 'labels': []}
                data_by_model[s.model_name]['probas'].append(float(s.confidence_score))
                data_by_model[s.model_name]['labels'].append(1 if s.status == "WIN" else 0)
                
            trained_count = 0
            for m_name, data in data_by_model.items():
                X = np.array(data['probas'])
                y = np.array(data['labels'])
                
                # Cần ít nhất 100 mẫu và ít nhất 5 mẫu dương để huấn luyện Isotonic an toàn
                if len(X) >= 100 and np.sum(y == 1) >= 5:
                    ir = IsotonicRegression(out_of_bounds='clip')
                    ir.fit(X, y)
                    self.calibrators[m_name] = ir
                    trained_count += 1
                    
            if trained_count > 0:
                self.method_used = "isotonic_regression"
                print(f"✅ B2 Calibrator: Đã huấn luyện Isotonic Regression cho {trained_count} models.")
            else:
                print("ℹ️ B2 Calibrator: Dữ liệu chưa đủ 100 mẫu, dùng Platt Scaling Un-weighting chuẩn từng Stream.")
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
            
        w = self._resolve_weight(model_key)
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
            # Pass-through internal metadata keys (Giữ nguyên các key metadata như _raw_probas, _calibrated_probas)
            if str(model_key).startswith("_"):
                calibrated_dict[model_key] = preds
                continue
            w = self._resolve_weight(model_key)
            
            calibrated_preds = {}
            if isinstance(preds, dict):
                items = preds.items()
            elif isinstance(preds, (list, tuple)) or (hasattr(preds, "__iter__") and hasattr(preds, "tolist")):
                items = [(str(i).zfill(2), float(p)) for i, p in enumerate(preds)]
            else:
                items = [(str(0).zfill(2), float(preds))]

            for num, p in items:
                if not isinstance(p, (int, float)):
                    calibrated_preds[num] = p
                    continue
                if "top" in model_key or "match" in model_key:
                    # Nắn chỉnh xác suất
                    if p <= 1.0:
                        if model_key in self.calibrators:
                            # Dùng Isotonic Regression
                            base_calib = float(self.calibrators[model_key].predict([p])[0])
                            calibrated_preds[num] = min(1.0, base_calib + (p * 1e-4))
                        else:
                            # Platt Unweighting
                            calibrated_preds[num] = self._unweight_probability(p, w) if w != 1.0 else p
                    else:
                        calibrated_preds[num] = p
                else:
                    calibrated_preds[num] = p
            
            calibrated_dict[model_key] = calibrated_preds
            
            # Tính toán thông số để debug (chỉ lọc các giá trị số thực)
            numeric_raw = [v for v in (preds.values() if isinstance(preds, dict) else [x[1] for x in items]) if isinstance(v, (int, float))]
            numeric_calib = [v for v in calibrated_preds.values() if isinstance(v, (int, float))]
            if numeric_raw:
                raw_max = max(numeric_raw)
                calib_max = max(numeric_calib) if numeric_calib else raw_max
                # In vài trường hợp điển hình
                if raw_max > 0.01:
                    print(f"  - {model_key}: Max Raw = {raw_max*100:.1f}% -> Calibrated = {calib_max*100:.1f}%")
        
        self._save_to_cache()
        return calibrated_dict


    def calibrate_full_for_allocator(self, raw_proba_dict: Dict[str, Any]) -> Dict[str, np.ndarray]:
        """
        Nắn chỉnh mảng xác suất 100 số cho từng model trước khi đưa vào A_Allocator.
        Áp dụng Bayesian unweighting với prior weights:
        - match2: w = 3.17 (base rate ~0.24)
        - combo2: w = 15.0
        - top2: w = 99.0
        - top3: w = 999.0
        - match3: w = 36.0
        """
        calibrated_dict = {}
        for model_key, preds in raw_proba_dict.items():
            if model_key.startswith("_"):
                continue
            if isinstance(preds, dict):
                arr = np.zeros(100, dtype=float)
                for k, v in preds.items():
                    try:
                        idx = int(k)
                        if 0 <= idx < 100:
                            arr[idx] = float(v)
                    except Exception:
                        pass
            elif isinstance(preds, (list, tuple, np.ndarray)):
                arr = np.asarray(preds, dtype=float)
                if len(arr) != 100:
                    new_arr = np.zeros(100, dtype=float)
                    limit = min(len(arr), 100)
                    new_arr[:limit] = arr[:limit]
                    arr = new_arr
            else:
                arr = np.full(100, float(preds), dtype=float)

            w = self._resolve_weight(model_key)

            if model_key in self.calibrators:
                calib_arr = self.calibrators[model_key].predict(arr)
            else:
                v_unweight = np.vectorize(lambda p: self._unweight_probability(p, w))
                calib_arr = v_unweight(arr)

            calibrated_dict[model_key] = calib_arr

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

B2Calibrator = B2_Calibrator
