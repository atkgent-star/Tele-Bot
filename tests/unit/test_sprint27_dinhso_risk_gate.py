import unittest
from src.models.dinhso_risk_gate import DinhSoRiskGate, RiskAction

class TestDinhSoRiskGate(unittest.TestCase):
    def setUp(self):
        # Thiết lập Risk Gate với ngưỡng chuẩn
        self.gate = DinhSoRiskGate(gan_threshold=15, overbought_threshold=0.85, downgrade_penalty=0.5)

    def test_evaluate_signal_veto(self):
        # Tín hiệu có nhịp dormant = 16 (>= 15), phải bị VETO
        result = self.gate.evaluate_signal(
            signal_number="05", 
            original_weight=0.8, 
            days_since_last_hit=16, 
            cycle_pressure=0.5
        )
        self.assertEqual(result.action, RiskAction.VETO)
        self.assertEqual(result.final_weight, 0.0)

    def test_evaluate_signal_downgrade(self):
        # Tín hiệu có áp lực chu kỳ 0.9 (>= 0.85), phải bị DOWNGRADE giảm nửa vốn
        result = self.gate.evaluate_signal(
            signal_number="99", 
            original_weight=1.0, 
            days_since_last_hit=5, 
            cycle_pressure=0.9
        )
        self.assertEqual(result.action, RiskAction.DOWNGRADE)
        self.assertEqual(result.final_weight, 0.5)

    def test_evaluate_signal_approve(self):
        # Tín hiệu an toàn
        result = self.gate.evaluate_signal(
            signal_number="12", 
            original_weight=0.7, 
            days_since_last_hit=2, 
            cycle_pressure=0.4
        )
        self.assertEqual(result.action, RiskAction.APPROVE)
        self.assertEqual(result.final_weight, 0.7)

    def test_evaluate_signal_zero_weight(self):
        # Nếu vốn ban đầu đã bằng 0, gate phải veto ngay lập tức
        result = self.gate.evaluate_signal("00", 0.0, 1, 0.1)
        self.assertEqual(result.action, RiskAction.VETO)
        self.assertEqual(result.final_weight, 0.0)

    def test_process_portfolio(self):
        portfolio = {
            "10": 0.5,
            "20": 0.8,
            "30": 1.0
        }
        market_context = {
            "10": {"days_since_last_hit": 16, "cycle_pressure": 0.2},  # Dormant cực đại -> VETO
            "20": {"days_since_last_hit": 3, "cycle_pressure": 0.9},   # Quá mua -> DOWNGRADE
            "30": {"days_since_last_hit": 1, "cycle_pressure": 0.3}    # An toàn -> APPROVE
        }
        
        results = self.gate.process_portfolio(portfolio, market_context)
        
        self.assertEqual(results["10"].action, RiskAction.VETO)
        self.assertEqual(results["10"].final_weight, 0.0)
        
        self.assertEqual(results["20"].action, RiskAction.DOWNGRADE)
        self.assertEqual(results["20"].final_weight, 0.4) # 0.8 * 0.5
        
        self.assertEqual(results["30"].action, RiskAction.APPROVE)
        self.assertEqual(results["30"].final_weight, 1.0)

if __name__ == '__main__':
    unittest.main()
