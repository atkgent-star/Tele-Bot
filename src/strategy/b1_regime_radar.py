import os
import json
import math
import numpy as np
import pandas as pd
from typing import List, Tuple, Dict, Any
import warnings

# Suppress sklearn/hmmlearn warnings
warnings.filterwarnings("ignore")

try:
    from hmmlearn import hmm
except ImportError:
    hmm = None


class B1_RegimeRadar:
    """
    B1: Regime Radar (Máy quét Trạng thái thị trường)
    Sử dụng Hidden Markov Model (HMM) với Gaussian Emissions 
    để xác định trạng thái thị trường (Trending, Ranging, Chaos) từ dữ liệu lịch sử.
    Tự động chọn số trạng thái tối ưu (2-4) bằng Bayesian Information Criterion (BIC).
    """
    def __init__(self, cache_path="cache/system_state.json"):
        self.cache_path = cache_path
        self.best_hmm = None
        self.n_states = None
        self.state_names = {}
    
    def calculate_bic(self, model, X):
        """Tính Bayesian Information Criterion (BIC)"""
        n_features = X.shape[1]
        n_states = model.n_components
        
        # Số tham số tự do trong Gaussian HMM (covariance_type="diag"):
        # - Transitions: n_states * (n_states - 1)
        # - Means: n_states * n_features
        # - Covariances: n_states * n_features
        n_params = n_states * (n_states - 1) + 2 * n_states * n_features
        
        log_likelihood = model.score(X)
        n_samples = X.shape[0]
        
        # BIC = -2 * log_likelihood + n_params * ln(n_samples)
        bic = -2 * log_likelihood + n_params * np.log(n_samples)
        return bic
        
    def fit_and_select(self, feature_data: pd.DataFrame, max_states: int = 4):
        """
        Tìm HMM model tốt nhất từ 2 đến max_states dựa trên BIC.
        feature_data cần chứa các chuỗi thời gian liên tục (ví dụ: entropy, độ phân tán...)
        """
        if hmm is None:
            print("⚠️ hmmlearn is not installed! Vui lòng cài đặt: pip install hmmlearn")
            return False
            
        X = feature_data.values
        if len(X) < 10:
            print("⚠️ Không đủ dữ liệu để train HMM (cần ít nhất 10 samples)")
            return False
            
        best_bic = float("inf")
        best_model = None
        
        for n in range(2, max_states + 1):
            try:
                model = hmm.GaussianHMM(n_components=n, covariance_type="diag", n_iter=1000, random_state=42)
                model.fit(X)
                
                # Check if model has converged
                if not model.monitor_.converged:
                    continue
                    
                bic = self.calculate_bic(model, X)
                if bic < best_bic:
                    best_bic = bic
                    best_model = model
            except Exception as e:
                continue
                
        if best_model:
            self.best_hmm = best_model
            self.n_states = best_model.n_components
            self._name_states(X)
            return True
        return False
        
    def _name_states(self, X):
        """
        Gắn nhãn (label) cho các state ẩn của HMM dựa trên đặc trưng phân phối (means)
        Giả định feature đầu tiên là 'Entropy' (Giá trị thấp = Tụ cầu = Trending)
        """
        means = self.best_hmm.means_[:, 0]  # lấy feature đầu tiên làm mốc (Entropy)
        # Sắp xếp index theo mean (thấp đến cao)
        sorted_idx = np.argsort(means)
        
        # Entropy thấp = Trending (Tụ cầu), Entropy trung bình = Ranging, Entropy cao = Chaos
        labels = ["Trending", "Ranging", "Chaos", "Extreme"]
        
        for i, original_idx in enumerate(sorted_idx):
            if i < len(labels):
                self.state_names[original_idx] = labels[i]
            else:
                self.state_names[original_idx] = f"State_{i}"
                
    def detect_regime(self, recent_features: np.ndarray) -> Tuple[str, Dict[str, Any]]:
        """
        Dự báo trạng thái hiện tại từ features mới nhất.
        Lưu vào cache/system_state.json theo yêu cầu DoD.
        """
        if self.best_hmm is None:
            return "Unknown", {}
            
        if len(recent_features.shape) == 1:
            recent_features = recent_features.reshape(1, -1)
            
        # Predict the sequence of states
        state_sequence = self.best_hmm.predict(recent_features)
        current_state_idx = state_sequence[-1]
        
        # Get probabilities of being in each state for the latest sample
        probs = self.best_hmm.predict_proba(recent_features)
        current_probs = probs[-1]
        
        regime_name = self.state_names.get(current_state_idx, "Unknown")
        
        regime_info = {
            "state": regime_name,
            "cluster": int(current_state_idx),
            "n_states": int(self.n_states),
            "confidence": round(float(np.max(current_probs)), 4),
            "description": f"HMM Detected {regime_name} Market"
        }
        
        # Ghi vào cache/system_state.json theo yêu cầu DoD
        self._save_to_cache(regime_info)
        
        return regime_name, regime_info
        
    def _save_to_cache(self, regime_info: Dict[str, Any]):
        """Lưu trạng thái vào cache/system_state.json"""
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        
        state_data = {}
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, "r", encoding="utf-8") as f:
                    state_data = json.load(f)
            except json.JSONDecodeError:
                pass
                
        if "regime" not in state_data:
            state_data["regime"] = {}
            
        # Lưu vào dict dưới dạng state["regime"]["current"]
        state_data["regime"]["current"] = regime_info
        
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(state_data, f, indent=4, ensure_ascii=False)


# =====================================================================
# Tiện ích xây dựng Feature (Dành cho việc tích hợp vào inference)
# =====================================================================
def calculate_daily_entropy(numbers_2d: List[str]) -> float:
    """Tính toán Entropy cho danh sách các số (Tụ cầu hay phân tán)"""
    if not numbers_2d:
        return 0.0
    counts = {}
    for n in numbers_2d:
        counts[n] = counts.get(n, 0) + 1
        
    total = len(numbers_2d)
    entropy = 0.0
    for n, count in counts.items():
        p = count / total
        entropy -= p * math.log2(p)
    return entropy

def build_features_from_history(daily_numbers: List[List[str]]) -> pd.DataFrame:
    """
    Biến đổi lịch sử kết quả thành chuỗi thời gian các feature (Entropy, Volatility)
    :param daily_numbers: Mỗi phần tử là danh sách các số về trong 1 ngày (VD: 27 số kết quả)
    """
    features = []
    
    for i in range(len(daily_numbers)):
        entropy = calculate_daily_entropy(daily_numbers[i])
        unique_nums = len(set(daily_numbers[i]))
        duplicates = len(daily_numbers[i]) - unique_nums
        
        features.append({
            "entropy": entropy,
            "unique_nums": unique_nums,
            "duplicates": duplicates
        })
        
    return pd.DataFrame(features)
