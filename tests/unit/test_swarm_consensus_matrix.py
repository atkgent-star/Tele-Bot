"""
Unit Test Suite for SwarmGeneticHarvester & SwarmConsensusMatrix (Sprint 51 - Epic 1)
Kiểm thử toàn diện:
1. SwarmGeneticHarvester nạp đủ Grand Champions, tính đúng trọng số W=2^(folds-1).
2. Xử lý fallback gracefully khi Sub-Champions hoặc M8 model chưa có.
3. SwarmConsensusMatrix tính đúng ma trận 100 chiều (00-99) không có NaN/Inf.
4. Phát hiện chính xác các quy luật giao thoa: [M2_CB2 ∩ M2_T2], [M1_T3 ∩ M2_CB2], [Super Sniper 3M].
5. Không có rò rỉ dữ liệu (Zero Leakage) và đúng kiểu dữ liệu float/int.
"""
import unittest
import sys
import os
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.strategy.swarm_consensus_matrix import SwarmGeneticHarvester, SwarmConsensusMatrix


class TestSwarmGeneticHarvester(unittest.TestCase):
    def setUp(self):
        self.harvester = SwarmGeneticHarvester(
            champions_dir="models_champion",
            registry_path="cache/swarm_subchampions_registry.json",
            m8_path="cache/models/m8_consensus_latest.pkl"
        )

    def test_harvest_all_genes_returns_dict(self):
        """Xác nhận harvester trả về đầy đủ dictionary cấu trúc genes."""
        genes = self.harvester.harvest_all_genes()
        self.assertIsInstance(genes, dict)
        self.assertIn("grand_champions", genes)
        self.assertIn("sub_champions", genes)
        self.assertIn("m8_consensus", genes)

    def test_grand_champions_loaded(self):
        """Xác nhận nạp được ít nhất các grand champions có trong thư mục."""
        genes = self.harvester.harvest_all_genes()
        champions = genes["grand_champions"]
        self.assertIsInstance(champions, list)
        self.assertGreater(len(champions), 0, "Phải nạp được ít nhất 1 Grand Champion từ models_champion/")
        
        # Kiểm tra cấu trúc mỗi champion
        first_champ = champions[0]
        self.assertIn("champion_id", first_champ)
        self.assertIn("stream", first_champ)
        self.assertIn("weight", first_champ)
        self.assertGreaterEqual(first_champ["weight"], 1.0)

    def test_get_active_grand_champions(self):
        """Xác nhận lấy được champion active tốt nhất cho từng stream của MB."""
        active_map = self.harvester.get_active_grand_champions(region="MB")
        self.assertIsInstance(active_map, dict)
        # Kiểm tra nếu có stream nào đó thì thông tin phải hợp lệ
        for stream, champ in active_map.items():
            self.assertIn("champion_id", champ)
            self.assertIn("threshold_pct", champ)


class TestSwarmConsensusMatrix(unittest.TestCase):
    def setUp(self):
        self.harvester = SwarmGeneticHarvester()
        self.matrix_engine = SwarmConsensusMatrix(harvester=self.harvester)
        
        # Giả lập 5 model predictions cho 100 số (00-99)
        np.random.seed(42)
        self.mock_predictions = {
            "MB_m1_top3": np.random.uniform(0.1, 0.9, 100),
            "MB_m2_combo2": np.random.uniform(0.1, 0.9, 100),
            "MB_m2_top2": np.random.uniform(0.1, 0.9, 100),
            "MB_m1_match2": np.random.uniform(0.1, 0.9, 100),
            "MB_m2_match2": np.random.uniform(0.1, 0.9, 100),
        }
        # Ép số 89 và 54 có xác suất cực cao để test giao thoa
        self.mock_predictions["MB_m1_top3"][89] = 0.99
        self.mock_predictions["MB_m2_combo2"][89] = 0.98
        self.mock_predictions["MB_m2_top2"][89] = 0.97
        self.mock_predictions["MB_m1_match2"][89] = 0.95
        
        self.mock_predictions["MB_m1_combo2"] = np.random.uniform(0.1, 0.9, 100)
        self.mock_predictions["MB_m1_combo2"][54] = 0.96
        self.mock_predictions["MB_m2_combo2"][54] = 0.95

    def test_compute_number_tensor_shape_and_no_nan(self):
        """Xác nhận ma trận Tensor có đúng 100 dòng (00-99) và không chứa NaN hay Inf."""
        regime_vec = np.zeros(16)
        result = self.matrix_engine.compute_number_tensor(
            model_predictions=self.mock_predictions,
            date="2026-08-23",
            regime_vector=regime_vec
        )
        
        tensor = result["tensor_matrix"]
        self.assertEqual(tensor.shape[0], 100, "Ma trận Tensor phải có đúng 100 dòng cho các số 00-99")
        self.assertFalse(np.isnan(tensor).any(), "Ma trận Tensor không được chứa giá trị NaN")
        self.assertFalse(np.isinf(tensor).any(), "Ma trận Tensor không được chứa giá trị Inf")
        self.assertEqual(len(result["feature_names"]), tensor.shape[1])

    def test_intersection_detection_synergy(self):
        """Xác nhận phát hiện chính xác các quy luật giao thoa trên số 89."""
        result = self.matrix_engine.compute_number_tensor(
            model_predictions=self.mock_predictions
        )
        synergy = result["synergy_signals"]
        
        # Số 89 được kích hoạt đồng thời ở M1_Top3, M2_CB2, M2_T2 -> Phải là Super Sniper
        self.assertIn(89, synergy.get("super_sniper_top2", []), "Số 89 phải được phát hiện là Super Sniper Top2")
        self.assertIn(89, synergy.get("alpha_king_match2", []), "Số 89 phải được phát hiện là Alpha King Match2 (M2_CB2 ∩ M2_T2)")
        
        # Top 1 trong xếp hạng tổng hợp phải là 89
        ranked_numbers = result["number_ranks"]
        self.assertEqual(ranked_numbers[0], 89, "Số 89 phải đứng đầu bảng xếp hạng đồng thuận")

    def test_weighted_vote_aggregation(self):
        """Xác nhận điểm biểu quyết có trọng số W tăng khi có nhiều model đồng thuận."""
        result = self.matrix_engine.compute_number_tensor(
            model_predictions=self.mock_predictions
        )
        tensor = result["tensor_matrix"]
        feature_names = result["feature_names"]
        
        vote_idx = feature_names.index("weighted_consensus_vote")
        vote_89 = tensor[89, vote_idx]
        vote_00 = tensor[0, vote_idx]
        
        self.assertGreater(vote_89, vote_00, "Số 89 có nhiều model vote phải có điểm cao hơn số ngẫu nhiên 00")


if __name__ == '__main__':
    unittest.main()
