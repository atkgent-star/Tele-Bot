import pytest
from src.models.dinhso_risk_gate import DinhSoRiskGate, RiskAction

def test_risk_gate_veto_gan():
    gate = DinhSoRiskGate(gan_threshold=15)
    
    # 16 ngày chưa về -> VETO
    res = gate.evaluate_signal("05", 1.0, 16, 0.5)
    assert res.action == RiskAction.VETO
    assert res.final_weight == 0.0
    assert "Dormant Match" in res.reason

def test_risk_gate_downgrade_overbought():
    gate = DinhSoRiskGate(overbought_threshold=0.85, downgrade_penalty=0.5)
    
    # Chu kỳ quá mua 0.90 -> DOWNGRADE
    res = gate.evaluate_signal("99", 0.8, 5, 0.90)
    assert res.action == RiskAction.DOWNGRADE
    assert res.final_weight == 0.4  # 0.8 * 0.5
    assert "Quá Mua" in res.reason

def test_risk_gate_approve_safe():
    gate = DinhSoRiskGate(gan_threshold=15, overbought_threshold=0.85)
    
    # An toàn -> APPROVE
    res = gate.evaluate_signal("10", 0.5, 2, 0.4)
    assert res.action == RiskAction.APPROVE
    assert res.final_weight == 0.5

def test_risk_gate_process_portfolio():
    gate = DinhSoRiskGate()
    
    portfolio = {
        "01": 0.5,
        "02": 0.3,
        "03": 0.2
    }
    
    context = {
        "01": {"days_since_last_hit": 16, "cycle_pressure": 0.5}, # Gan -> VETO
        "02": {"days_since_last_hit": 5, "cycle_pressure": 0.9},  # Overbought -> DOWNGRADE
        "03": {"days_since_last_hit": 2, "cycle_pressure": 0.2}   # Safe -> APPROVE
    }
    
    results = gate.process_portfolio(portfolio, context)
    
    assert results["01"].action == RiskAction.VETO
    assert results["01"].final_weight == 0.0
    
    assert results["02"].action == RiskAction.DOWNGRADE
    assert results["02"].final_weight == 0.15 # 0.3 * 0.5
    
    assert results["03"].action == RiskAction.APPROVE
    assert results["03"].final_weight == 0.2
