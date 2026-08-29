"""
Diversity Index Tracker (v1.3)
ABI Research Council -- 2026-08-29
"""
import os, json, itertools, logging
import numpy as np
from typing import List, Dict, Any, Optional

logger = logging.getLogger("DiversityIndex")

def compute_diversity_index(active_champions: List[str], diversity_dates: List[str], predictions_map: Optional[Dict[str, np.ndarray]] = None) -> float:
    if not active_champions or len(active_champions) < 2:
        return 0.0
    preds = {}
    if predictions_map:
        for c in active_champions:
            if c in predictions_map and len(predictions_map[c]) > 1:
                preds[c] = np.array(predictions_map[c], dtype=float)
    valid_keys = [k for k in preds.keys() if len(preds[k]) > 5]
    if len(valid_keys) < 2:
        return 0.0
    corrs = []
    for a, b in itertools.combinations(valid_keys, 2):
        p_a, p_b = preds[a], preds[b]
        if len(p_a) == len(p_b):
            std_a, std_b = np.std(p_a), np.std(p_b)
            if std_a > 1e-9 and std_b > 1e-9:
                c_val = np.corrcoef(p_a, p_b)[0, 1]
                if not np.isnan(c_val):
                    corrs.append(abs(float(c_val)))
    if not corrs:
        return 0.0
    diversity_idx = float(np.mean(corrs))
    logger.info(f"[Diversity Index] Evaluated {len(valid_keys)} champions, {len(corrs)} pairs -> Mean |Corr| = {diversity_idx:.4f}")
    return round(diversity_idx, 4)
