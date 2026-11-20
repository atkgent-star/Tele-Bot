"""
Unit tests for PortfolioOptimizer (TASK-M3-19)
Verifies dynamic odds calculation from payout_config and regional unit pricing.
"""
import pytest
from src.strategy.vltk.portfolio_optimizer import PortfolioOptimizer


class TestM3PortfolioOptimizer:
    def test_dynamic_odds_from_payout_config(self):
        """Test that odds 'b' is dynamically derived from payout_config rather than hardcoded."""
        po_mb = PortfolioOptimizer(region="MB", bookmaker="offline")
        assert "match2_cost" in po_mb.payout_cfg
        assert "match2_payout" in po_mb.payout_cfg

        # Kelly size should be positive when confidence is high
        kelly_size = po_mb.calculate_fractional_kelly_size(confidence=90.0, win_rate_7d=0.45)
        assert kelly_size > 0.0, "High confidence should result in positive Kelly fraction"
        assert kelly_size <= 0.025, "Kelly fraction should be capped at 2.5%"

    def test_regional_unit_pricing(self):
        """Test unit cost is 23k for MB, 18k for MN."""
        po_mb = PortfolioOptimizer(region="MB")
        consensus_data = [
            {"number": "42", "confidence": 80.0, "voted_by": ["NUM", "WX"]}
        ]
        res_mb = po_mb.route_positions(consensus_data, capital=10000000.0)
        assert res_mb["action"] == "BET"
        assert res_mb["portfolio"][0]["bet_amount"] == 2 * 23000

        po_mn = PortfolioOptimizer(region="MN")
        res_mn = po_mn.route_positions(consensus_data, capital=10000000.0)
        assert res_mn["portfolio"][0]["bet_amount"] == 2 * 18000

