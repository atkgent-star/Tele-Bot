import json
import os
import numpy as np
import logging
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

class ExpertDivergenceScanner:
    """
    Quét Phân Kỳ (Divergence Scanner).
    Đo lường độ bất đồng ý kiến giữa các chuyên gia (M1, M2, M3).
    """
    
    def __init__(self, cache_dir: str = "cache"):
        self.holdout_file = os.path.join(cache_dir, "holdout_results.json")
        self.weights = self._load_and_compute_pr_auc_weights()
        
    def _load_and_compute_pr_auc_weights(self) -> Dict[str, float]:
        """COMP-B: PR-AUC-weighted Ensemble (Softmax)"""
        if not os.path.exists(self.holdout_file):
            logger.warning("Không tìm thấy holdout_results.json, dùng equal weights.")
            return {"m1": 0.33, "m2": 0.33, "m3": 0.33}
            
        with open(self.holdout_file, "r", encoding="utf-8") as f:
            holdout_data = json.load(f)
            
        scores = {}
        for k, v in holdout_data.items():
            if "m1_" in k: scores["m1"] = v.get("val_pr_auc", 0)
            elif "m2_" in k: scores["m2"] = v.get("val_pr_auc", 0)
            elif "m3_" in k: scores["m3"] = v.get("val_pr_auc", 0)
            
        # Tính Softmax để ra trọng số
        values = list(scores.values())
        if not values or sum(values) == 0:
            return {"m1": 0.33, "m2": 0.33, "m3": 0.33}
            
        exp_vals = np.exp(values - np.max(values)) # Tránh tràn số
        softmax_probs = exp_vals / exp_vals.sum()
        
        weights = dict(zip(scores.keys(), softmax_probs))
        logger.info(f"Đã load trọng số M1/M2/M3 dựa trên PR-AUC: {weights}")
        return weights

    def compute_divergence_score(self, proba_m1: float, proba_m2: float, proba_m3: float) -> float:
        """
        COMP-A: DivergenceScore = StdDev / Mean
        Score cao -> Sự bất đồng lớn.
        """
        probas = np.array([proba_m1, proba_m2, proba_m3])
        # Áp dụng trọng số vào xác suất (Weighted Variance/Mean)
        w = np.array([self.weights.get("m1", 0.33), self.weights.get("m2", 0.33), self.weights.get("m3", 0.33)])
        
        weighted_mean = np.average(probas, weights=w)
        if weighted_mean == 0:
            return 0.0
            
        weighted_variance = np.average((probas - weighted_mean)**2, weights=w)
        weighted_std = np.sqrt(weighted_variance)
        
        divergence = weighted_std / weighted_mean
        return divergence
