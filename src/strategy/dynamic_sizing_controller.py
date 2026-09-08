"""
Dynamic Multi-Stream Sizing Engine (Sprint 49 Task S49-7).
Điều khiển quy mô lệnh động (Dynamic K) cho toàn bộ 15 models dựa trên
16-D Market Regime Vectors (Wasserstein Drift W1 & Shannon Entropy H tại T-1).
"""

import logging
from typing import Dict, Any, Optional
import numpy as np

from src.config.gene_schema import (
    DEFAULT_ALPHA_W1,
    DEFAULT_BETA_ENTROPY,
    DEFAULT_W1_MU,
    DEFAULT_W1_SIGMA,
    DEFAULT_ENTROPY_MU,
    DEFAULT_ENTROPY_SIGMA,
)

logger = logging.getLogger(__name__)

STREAM_PROFILES: Dict[str, Dict[str, Any]] = {
    "combo2":   {"k_base": 3, "k_min": 2, "k_max": 10, "type": "combo"},
    "combo3":   {"k_base": 2, "k_min": 1, "k_max": 6,  "type": "combo"},
    "match2":   {"k_base": 3, "k_min": 2, "k_max": 8,  "type": "density"},
    "match1":   {"k_base": 3, "k_min": 2, "k_max": 8,  "type": "density"},
    "top2":     {"k_base": 2, "k_min": 1, "k_max": 10, "type": "direct"},
    "top3":     {"k_base": 3, "k_min": 2, "k_max": 12, "type": "pool3d"},
    "match3":   {"k_base": 3, "k_min": 2, "k_max": 12, "type": "pool3d"},
    "allocator": {"k_base": 1, "k_min": 1, "k_max": 1,  "type": "allocator"},
    "m8":       {"k_base": 3, "k_min": 2, "k_max": 8,  "type": "consensus"},
}


class DynamicSizingController:
    """
    Bộ điều khiển quy mô vị thế và số lượng số/cặp vào lệnh mỗi ngày.
    """

    def __init__(
        self,
        w1_mu: float = DEFAULT_W1_MU,
        w1_sigma: float = DEFAULT_W1_SIGMA,
        entropy_mu: float = DEFAULT_ENTROPY_MU,
        entropy_sigma: float = DEFAULT_ENTROPY_SIGMA,
    ):
        self.w1_mu = w1_mu
        self.w1_sigma = max(1e-5, w1_sigma)
        self.entropy_mu = entropy_mu
        self.entropy_sigma = max(1e-5, entropy_sigma)

    def _get_stream_profile(self, stream_name: str) -> Dict[str, Any]:
        """Xác định cấu hình profile theo tên stream."""
        s_lower = stream_name.lower()
        for key, prof in STREAM_PROFILES.items():
            if key in s_lower:
                return prof
        # Default fallback
        return {"k_base": 3, "k_min": 2, "k_max": 8, "type": "generic"}

    def calculate_sizing(
        self,
        stream_name: str,
        regime_vector: Dict[str, float],
        confidence: float = 0.50,
        gene: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Tính toán số lượng lệnh động K_T và chế độ giao dịch.

        Args:
            stream_name   : Tên stream (vd: 'm2_combo2', 'm1_match2', 'a_allocator')
            regime_vector : Dict 16 chiều (regime_dim_0 -> W1, regime_dim_1 -> H)
            confidence    : Điểm tin cậy (0.0 -> 1.0) từ mô hình hoặc CIO Advisor
            gene          : Gene cấu hình (nếu có)

        Returns:
            Dict chứa k_recommended, mode, action, kelly_scale_factor, và metadata.
        """
        gene = gene or {}
        profile = self._get_stream_profile(stream_name)

        if "combo" in stream_name.lower():
            # Sprint 54: Ưu tiên n_combos_target hoặc thr_pct (số vé) thay vì chỉ top_k_pairs
            k_base = int(gene.get("n_combos_target", gene.get("top_k", gene.get("top_k_pairs", gene.get("thr_pct", profile["k_base"])))))
            k_min = int(min(profile["k_min"], k_base))
            k_max = int(max(profile["k_max"], k_base))
        else:
            k_base = int(gene.get("top_k_pairs", profile["k_base"]))
            k_min = int(profile["k_min"])
            k_max = int(profile["k_max"])

        alpha = float(gene.get("alpha_w1", DEFAULT_ALPHA_W1))
        beta = float(gene.get("beta_entropy", DEFAULT_BETA_ENTROPY))
        selective_gate_th = float(gene.get("selective_gate_threshold", 0.30))

        # Trích xuất W1 và Entropy H từ regime vector (dim_0 và dim_1)
        w1 = float(regime_vector.get("regime_dim_0", self.w1_mu))
        entropy_h = float(regime_vector.get("regime_dim_1", self.entropy_mu))

        z_w1 = (w1 - self.w1_mu) / self.w1_sigma
        z_h = (entropy_h - self.entropy_mu) / self.entropy_sigma

        # 1. Tính toán K_T theo công thức khoa học
        scaling_multiplier = 1.0 - alpha * z_w1 + beta * z_h
        raw_k = k_base * scaling_multiplier
        k_recommended = int(np.clip(round(raw_k), k_min, k_max))

        # 2. Xác định Mode và Selective Gate
        # Trường hợp 1: Thị trường hỗn loạn cực độ + Confidence thấp → ĐỨNG NGOÀI (PASS)
        if entropy_h > (self.entropy_mu + 1.2 * self.entropy_sigma) and confidence < selective_gate_th:
            mode = "SYSTEM_PASS"
            action = "PASS"
            k_recommended = 0
            kelly_scale_factor = 0.0
        # Trường hợp 2: Thị trường có Trend rõ ràng (W1 cao, Entropy thấp) → TẬP TRUNG ALPHA
        elif w1 > self.w1_mu and entropy_h <= self.entropy_mu:
            mode = "CONCENTRATED_ALPHA"
            action = "ALLOCATE"
            kelly_scale_factor = 1.0
            # Trong chế độ tập trung, co cụm về k_min -> k_base
            k_recommended = min(k_recommended, max(k_min, k_base))
        # Trường hợp 3: Thị trường bình thường hoặc nhiễu nhẹ → PHÒNG THỦ
        else:
            mode = "DEFENSIVE_SHIELD"
            action = "ALLOCATE"
            kelly_scale_factor = 0.5

        return {
            "stream": stream_name,
            "k_recommended": k_recommended,
            "mode": mode,
            "action": action,
            "kelly_scale_factor": kelly_scale_factor,
            "regime_metrics": {
                "wasserstein_w1": round(w1, 5),
                "entropy_h": round(entropy_h, 5),
                "z_w1": round(z_w1, 3),
                "z_h": round(z_h, 3),
                "confidence": round(confidence, 3),
            },
        }
