# -*- coding: utf-8 -*-
"""
Top2Marginalizer — Công cụ gộp phân phối xác suất 3-Digit (1000 số) về Top2 (100 số).
Marginalizes 3-digit probabilities across center digits (0-9) to produce 2-digit predictions.
"""

from typing import List, Tuple, Union, Dict
import numpy as np
import pandas as pd


class Top2Marginalizer:
    """
    Module tổng hợp xác suất từ không gian 1000 số (000-999) về 100 số (00-99).
    Hỗ trợ 2 phương pháp:
      1. 'noisy_or': P(xy) = 1 - prod_{c=0..9} (1 - P(c, xy))
      2. 'max':      P(xy) = max_{c=0..9} P(c, xy)
    """

    @staticmethod
    def combine_probabilities(
        probs: Union[np.ndarray, List[float]], method: str = "noisy_or"
    ) -> float:
        """
        Gộp mảng xác suất của các center digits thành 1 xác suất duy nhất.
        Combine probability array of center digits into a single scalar.
        """
        arr = np.asarray(probs, dtype=float)
        if len(arr) == 0:
            return 0.0

        # Xử lý an toàn NaN / Inf cho Negative Path
        arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=0.0)

        # Giới hạn trong khoảng [0, 1]
        arr = np.clip(arr, 0.0, 1.0)

        if method == "max":
            return float(np.max(arr))
        elif method == "noisy_or":
            # P(A or B) = 1 - (1 - P(A))*(1 - P(B))
            prod_complement = np.prod(1.0 - arr)
            return float(1.0 - prod_complement)
        elif method in ("sum", "sum_normalized"):
            return float(np.sum(arr))
        else:
            raise ValueError(f"Unknown marginalization method: {method}. Use 'sum_normalized', 'sum', 'noisy_or', or 'max'.")

    def marginalize(
        self,
        df: pd.DataFrame,
        proba_col: str = "proba",
        last2_col: str = "last2",
        method: str = "noisy_or",
    ) -> List[Tuple[str, float]]:
        """
        Gộp các dòng trong DataFrame theo 2 chữ số cuối (00-99).
        Trả về danh sách sắp xếp giảm dần: [(number_str, proba), ...]
        
        Args:
            df: DataFrame chứa các dự đoán 3-digit
            proba_col: Tên cột chứa xác suất dự đoán
            last2_col: Tên cột chứa 2 chữ số cuối (str hoặc int)
            method: 'noisy_or' hoặc 'max'
            
        Returns:
            List of (number_str, combined_prob), sorted descending by proba.
        """
        if df.empty or proba_col not in df.columns:
            return []

        results = {}
        if method in ("sum_normalized", "softmax_sum", "sum"):
            raw_sums = {}
            for num2, group in df.groupby(last2_col):
                num2_str = f"{int(num2):02d}"
                probs = group[proba_col].values
                raw_sums[num2_str] = float(np.sum(np.nan_to_num(probs, nan=0.0)))

            for i in range(100):
                s = f"{i:02d}"
                if s not in raw_sums:
                    raw_sums[s] = 0.0

            if method == "softmax_sum":
                keys = list(raw_sums.keys())
                vals = np.array([raw_sums[k] for k in keys], dtype=float)
                exp_vals = np.exp(vals - np.max(vals))
                probs_sm = exp_vals / np.sum(exp_vals)
                results = {k: float(p) for k, p in zip(keys, probs_sm)}
            else: # sum_normalized or sum
                total_sum = sum(raw_sums.values())
                if total_sum > 0:
                    results = {k: v / total_sum for k, v in raw_sums.items()}
                else:
                    results = {k: 0.01 for k in raw_sums.keys()}
        else:
            for num2, group in df.groupby(last2_col):
                # Format số thành 2 chữ số chuẩn '00'..'99'
                num2_str = f"{int(num2):02d}"
                probs = group[proba_col].values
                comb_prob = self.combine_probabilities(probs, method=method)
                results[num2_str] = comb_prob

            # Đảm bảo đủ 100 số (nếu có số nào thiếu trong df thì gán 0.0)
            for i in range(100):
                s = f"{i:02d}"
                if s not in results:
                    results[s] = 0.0

        sorted_results = sorted(results.items(), key=lambda x: x[1], reverse=True)
        return sorted_results

    @staticmethod
    def get_top_k(ranked_list: List[Tuple[str, float]], k: int = 1) -> List[str]:
        """
        Trích xuất danh sách k số có xác suất cao nhất.
        Extract top-k numbers by probability.
        """
        sorted_items = sorted(ranked_list, key=lambda x: x[1], reverse=True)
        return [item[0] for item in sorted_items[:k]]
