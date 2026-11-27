"""
Vector Gene Encoder & Inference-Time Vector Amplifier (Sprint 52 - Epic 3)
Cung cấp các công cụ khai thác không gian Ma trận Tensor 100 số x 33 đặc trưng:
1. Khuếch đại điểm dự báo bằng Cosine Affinity với Alpha Centroid trong ngày.
2. Lọc ghép cặp Combo (CB2, CB3, CB4) dựa trên khoảng cách Cosine trong không gian vector.
3. Trích xuất PCA 5 chiều đưa vào không gian đặc trưng (Feature Space) khi huấn luyện.
"""

import numpy as np
import itertools
from typing import Dict, List, Tuple, Optional, Any
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler


class VectorGeneEncoder:
    """
    Trích xuất đặc trưng PCA từ Ma trận Tensor 100 số.
    Hỗ trợ auto-pad an toàn nếu số chiều đầu vào nhỏ hơn n_components.
    """
    def __init__(self, n_components: int = 5):
        self.n_components = n_components
        self.scaler = None
        self.pca = None
        self.actual_components = n_components

    def fit_transform(self, tensor_matrix: np.ndarray) -> np.ndarray:
        """
        Khớp PCA và chuyển đổi Ma trận (N, D) -> (N, n_components).
        """
        if tensor_matrix is None or len(tensor_matrix) == 0:
            return np.zeros((0, self.n_components))
            
        n_samples, n_features = tensor_matrix.shape
        self.actual_components = min(self.n_components, n_samples, n_features)
        
        if self.actual_components <= 0:
            return np.zeros((n_samples, self.n_components))
            
        # Standardize & clip outliers before PCA (Chuẩn hóa và cắt ngưỡng ngoại lai trước khi PCA)
        self.scaler = StandardScaler()
        scaled = np.clip(
            self.scaler.fit_transform(np.asarray(tensor_matrix, dtype=float)),
            -10.0,
            10.0,
        )
        self.pca = PCA(n_components=self.actual_components)
        transformed = self.pca.fit_transform(scaled)
        
        # Auto-pad với 0 nếu actual_components < n_components
        if self.actual_components < self.n_components:
            pad_width = self.n_components - self.actual_components
            padding = np.zeros((n_samples, pad_width))
            return np.hstack([transformed, padding])
            
        return transformed

    def transform(self, tensor_matrix: np.ndarray) -> np.ndarray:
        """
        Chuyển đổi ma trận theo PCA đã khớp.
        """
        if tensor_matrix is None or len(tensor_matrix) == 0:
            return np.zeros((0, self.n_components))
            
        n_samples = tensor_matrix.shape[0]
        if self.pca is None:
            return np.zeros((n_samples, self.n_components))
            
        # Backward-compatible with legacy .pkl bundles without scaler (Tương thích ngược file .pkl cũ chưa có scaler)
        scaler = getattr(self, "scaler", None)
        if scaler is not None:
            matrix_in = np.clip(
                scaler.transform(np.asarray(tensor_matrix, dtype=float)),
                -10.0,
                10.0,
            )
            transformed = self.pca.transform(matrix_in)
        else:
            transformed = self.pca.transform(tensor_matrix)
        
        if self.actual_components < self.n_components:
            pad_width = self.n_components - self.actual_components
            padding = np.zeros((n_samples, pad_width))
            return np.hstack([transformed, padding])
            
        return transformed


def amplify_scores_with_vector_affinity(
    raw_scores: Dict[str, float],
    tensor_matrix: np.ndarray,
    top_k_leaders: Optional[List[str]] = None,
    regime_label: str = "NORMAL_REGIME",
    blend_ratio: float = 0.30
) -> Dict[str, float]:
    """
    Inference-Time Vector Amplifier:
    Điều chỉnh điểm số dự đoán của mô hình bằng Cosine Affinity với Alpha Cluster trong ngày.
    
    Công thức:
      score_final[s] = raw_score[s] * ( (1 - blend_ratio) + blend_ratio * affinity[s] ) * regime_scale
    """
    if tensor_matrix is None or len(tensor_matrix) < 100:
        return raw_scores.copy()

    # Xác định Top-K Leaders nếu chưa có (lấy theo top raw_scores)
    if not top_k_leaders:
        sorted_candidates = sorted(raw_scores.items(), key=lambda x: x[1], reverse=True)
        top_k_leaders = [k for k, v in sorted_candidates[:3]]

    # Tính Centroid Vector của các Alpha Leaders
    leader_indices = []
    for l in top_k_leaders:
        try:
            idx = int(l)
            if 0 <= idx < 100:
                leader_indices.append(idx)
        except Exception:
            pass

    if not leader_indices:
        return raw_scores.copy()

    centroid = np.mean(tensor_matrix[leader_indices], axis=0)
    centroid_norm = np.linalg.norm(centroid)
    if centroid_norm < 1e-9:
        centroid_norm = 1.0

    # Tính Cosine Affinity cho tất cả 100 số
    matrix_norms = np.linalg.norm(tensor_matrix, axis=1)
    matrix_norms[matrix_norms < 1e-9] = 1.0

    dot_products = np.dot(tensor_matrix, centroid)
    cosine_sims = dot_products / (matrix_norms * centroid_norm)  # [-1.0, 1.0]

    # Chuẩn hóa về [0.0, 1.0] cho affinity
    affinities = 0.5 * (cosine_sims + 1.0)

    # Hệ số điều chỉnh theo Regime
    regime_scales = {
        "NOISE_REGIME": 0.50,         # Thị trường nhiễu cao -> co size, phòng thủ
        "NORMAL_REGIME": 1.00,        # Thị trường trung tính
        "CLUSTERING_REGIME": 1.30     # Thị trường có sóng tụ -> tối ưu tấn công
    }
    scale = regime_scales.get(regime_label, 1.00)

    amplified_scores = {}
    for i in range(100):
        s_key = f"{i:02d}"
        raw = raw_scores.get(s_key, 0.0)
        aff = affinities[i]
        
        # Blending logic: aff=1.0 -> boost +15%, aff=0.5 -> 1.0 (giữ nguyên), aff=0.0 -> giảm 15%
        affinity_multiplier = (1.0 - blend_ratio / 2.0) + blend_ratio * aff
        modulated = raw * affinity_multiplier * scale
        amplified_scores[s_key] = float(np.clip(modulated, 0.0, 10.0))

    return amplified_scores


def filter_combos_by_cosine_similarity(
    candidate_numbers: List[str],
    tensor_matrix: np.ndarray,
    combo_size: int = 2,
    min_similarity: float = 0.70
) -> List[List[str]]:
    """
    Lọc các tổ hợp Combo (CB2, CB3, CB4) dựa trên độ tương đồng Cosine giữa các số trong không gian Vector.
    Chỉ giữ lại các tổ hợp mà tất cả các cặp số bên trong đều có Cosine Similarity >= min_similarity.
    """
    if tensor_matrix is None or len(tensor_matrix) < 100 or len(candidate_numbers) < combo_size:
        return [list(c) for c in itertools.combinations(candidate_numbers, combo_size)]

    # Chuẩn hóa ma trận
    norms = np.linalg.norm(tensor_matrix, axis=1, keepdims=True)
    norms[norms < 1e-9] = 1.0
    norm_matrix = tensor_matrix / norms

    valid_combos = []
    for combo in itertools.combinations(candidate_numbers, combo_size):
        try:
            indices = [int(x) for x in combo]
            if not all(0 <= idx < 100 for idx in indices):
                continue
        except Exception:
            continue

        # Kiểm tra tính tương đồng giữa tất cả các cặp trong tổ hợp
        is_valid = True
        for i, j in itertools.combinations(indices, 2):
            sim = float(np.dot(norm_matrix[i], norm_matrix[j]))
            if sim < min_similarity:
                is_valid = False
                break

        if is_valid:
            valid_combos.append(list(combo))

    return valid_combos
