"""
Unit Tests for Sprint 52 Epic 3: Vector Gene Encoder & Inference-Time Vector Amplifier
Kiểm tra tính năng khuếch đại điểm số bằng Cosine Affinity và lọc tổ hợp Combo CB2/CB3 bằng không gian Vector.
"""

import unittest
import numpy as np
from src.strategy.vector_gene_encoder import (
    VectorGeneEncoder,
    amplify_scores_with_vector_affinity,
    filter_combos_by_cosine_similarity
)


class TestVectorGeneEncoder(unittest.TestCase):
    """Test suite cho Vector Gene Encoder."""

    def setUp(self):
        # Tạo ma trận Tensor 100 số x 33 đặc trưng giả lập
        np.random.seed(42)
        self.tensor_matrix = np.random.randn(100, 33)
        # Giả lập số 23 và số 47 có vector cực kỳ tương đồng (cùng Alpha Cluster)
        self.tensor_matrix[47] = self.tensor_matrix[23] + np.random.normal(0, 0.01, 33)
        # Số 99 có vector hoàn toàn ngược hướng / ngẫu nhiên
        self.tensor_matrix[99] = -self.tensor_matrix[23]

        self.raw_scores = {f"{i:02d}": 0.5 for i in range(100)}
        self.raw_scores["23"] = 0.85
        self.raw_scores["47"] = 0.80
        self.raw_scores["99"] = 0.80

    def test_amplify_scores_boosts_aligned_vectors(self):
        """Số có vector cùng hướng với Alpha Leader (23 & 47) được khuếch đại mạnh hơn số ngược hướng (99)."""
        amplified = amplify_scores_with_vector_affinity(
            raw_scores=self.raw_scores,
            tensor_matrix=self.tensor_matrix,
            top_k_leaders=["23"],
            regime_label="NORMAL_REGIME"
        )
        
        # Điểm của 47 (tương đồng với 23) phải cao hơn điểm của 99 (ngược hướng với 23)
        self.assertGreater(amplified["47"], amplified["99"])
        self.assertGreater(amplified["23"], self.raw_scores["23"])

    def test_regime_scaling_noise_vs_clustering(self):
        """NOISE_REGIME giảm tỷ lệ Allocate (scale 0.5), CLUSTERING_REGIME tăng tỷ trọng (scale 1.3)."""
        noise_scores = amplify_scores_with_vector_affinity(
            raw_scores=self.raw_scores,
            tensor_matrix=self.tensor_matrix,
            top_k_leaders=["23"],
            regime_label="NOISE_REGIME"
        )
        cluster_scores = amplify_scores_with_vector_affinity(
            raw_scores=self.raw_scores,
            tensor_matrix=self.tensor_matrix,
            top_k_leaders=["23"],
            regime_label="CLUSTERING_REGIME"
        )
        
        self.assertLess(noise_scores["23"], self.raw_scores["23"])
        self.assertGreater(cluster_scores["23"], self.raw_scores["23"])

    def test_filter_combos_by_cosine_similarity(self):
        """Chỉ giữ lại các cặp số có Cosine Similarity >= threshold."""
        candidate_numbers = ["23", "47", "99"]
        valid_pairs = filter_combos_by_cosine_similarity(
            candidate_numbers=candidate_numbers,
            tensor_matrix=self.tensor_matrix,
            combo_size=2,
            min_similarity=0.70
        )
        
        # Cặp (23, 47) phải được giữ lại, cặp (23, 99) phải bị loại bỏ
        pair_tuples = [tuple(sorted(p)) for p in valid_pairs]
        self.assertIn(("23", "47"), pair_tuples)
        self.assertNotIn(("23", "99"), pair_tuples)
        self.assertNotIn(("47", "99"), pair_tuples)

    def test_pca_feature_extraction(self):
        """Encoder trích xuất đúng 5 chiều PCA từ tensor matrix."""
        encoder = VectorGeneEncoder(n_components=5)
        pca_feats = encoder.fit_transform(self.tensor_matrix)
        self.assertEqual(pca_feats.shape, (100, 5))


if __name__ == "__main__":
    unittest.main()
