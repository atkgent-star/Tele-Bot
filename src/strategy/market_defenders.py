import math
import numpy as np
import pandas as pd
from collections import Counter
from typing import List, Tuple

class M5_RegimeDetector:
    """
    M5: Market Regime Detector (Máy dò trạng thái thị trường)
    Dùng Shannon Entropy để đo độ nhiễu loạn của các con số xuất hiện trong 14 ngày.
    """
    def __init__(self, window_days: int = 14):
        self.window_days = window_days
        
    def detect_regime(self, recent_numbers_2d: List[str]) -> Tuple[str, float]:
        """
        :param recent_numbers_2d: Danh sách các số Match (2 chữ số cuối) xuất hiện trong N ngày qua
        :return: (regime, entropy_score)
        """
        if not recent_numbers_2d:
            return "ranging", 0.0
            
        # Đếm tần suất xuất hiện của từng số từ 00 đến 99
        counts = Counter(recent_numbers_2d)
        total = len(recent_numbers_2d)
        
        # Tính Shannon Entropy H(X) = - sum(p * log2(p))
        entropy = 0.0
        for num in range(100):
            num_str = f"{num:02d}"
            p = counts.get(num_str, 0) / total
            if p > 0:
                entropy -= p * math.log2(p)
                
        # Max entropy của 100 trạng thái (00-99) là log2(100) ≈ 6.6438
        # Các ngưỡng do chuyên gia tinh chỉnh:
        # H < 6.4: Các số tập trung (Tụ cầu) -> Trending
        # H > 6.58: Các số phân tán ngẫu nhiên -> Chaos
        # Ở giữa -> Ranging
        
        regime = "ranging"
        if entropy < 6.40:
            regime = "trending"
        elif entropy > 6.58:
            regime = "chaos"
            
        return regime, round(entropy, 4)


class M7_CircuitBreaker:
    """
    M7: Structural Anomaly Detector (Cầu Dao Tổng)
    Dùng KL Divergence (Kullback-Leibler) để so sánh phân phối xác suất ngắn hạn (14 ngày)
    so với phân phối lịch sử dài hạn (365 ngày). Nếu vượt quá ngưỡng -> Tripped.
    """
    def __init__(self, kl_threshold: float = 0.15):
        self.kl_threshold = kl_threshold
        
    def _build_distribution(self, numbers_2d: List[str]) -> np.ndarray:
        counts = Counter(numbers_2d)
        total = max(1, len(numbers_2d))
        
        dist = np.zeros(100)
        for num in range(100):
            num_str = f"{num:02d}"
            # Thêm Laplace Smoothing (pseudocount) để tránh log(0) và chia cho 0
            # Giả định thêm 1 lần xuất hiện cho mỗi con số
            dist[num] = (counts.get(num_str, 0) + 1) / (total + 100)
            
        return dist

    def check_circuit_breaker(self, short_term_nums: List[str], long_term_nums: List[str]) -> Tuple[bool, float]:
        """
        :param short_term_nums: 14 ngày qua
        :param long_term_nums: 365 ngày qua
        :return: (is_tripped, kl_divergence_score)
        """
        if not short_term_nums or not long_term_nums:
            return False, 0.0
            
        P = self._build_distribution(short_term_nums)  # Phân phối ngắn hạn (Hiện tại)
        Q = self._build_distribution(long_term_nums)   # Phân phối dài hạn (Kỳ vọng)
        
        # KL Divergence: D_KL(P || Q) = sum(P * log(P / Q))
        # Đo lường việc phân phối hiện tại P đi chệch khỏi dài hạn Q nhiều đến mức nào.
        kl_div = np.sum(P * np.log(P / Q))
        
        is_tripped = bool(kl_div > self.kl_threshold)
        
        return is_tripped, round(float(kl_div), 4)
