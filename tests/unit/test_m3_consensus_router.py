"""
Unit tests for ConsensusRouter (TASK-M3-08)
Verifies region filtering, robust dict/list signal parsing, and multi-engine voting.
"""
import json
import pytest
from unittest.mock import MagicMock
from src.strategy.vltk.consensus_router import ConsensusRouter
from src.data.database import VLTKSignal, UserVLTKSignal


class MockSignal:
    def __init__(self, engine, signal_list, region="MB", date="2026-11-08"):
        self.engine = engine
        self.signal_list = json.dumps(signal_list) if not isinstance(signal_list, str) else signal_list
        self.region = region
        self.date = date


class TestConsensusRouter:
    def test_calculate_consensus_with_dict_and_list_signals(self):
        """Test consensus calculation parses dict and list signals properly and respects region."""
        # Base signals: one dict payload and one list payload
        base_mb = [
            MockSignal("NUM", {"05": {"s": "tag"}, "42": {"s": "tag"}}, region="MB"),
            MockSignal("WX", ["42", "88"], region="MB"),
            MockSignal("LS", ["99"], region="MT"),  # Different region
        ]
        user_mb = [
            MockSignal("BZ-Time", {"42": {"s": "bz"}, "11": {"s": "bz"}}, region="MB"),
        ]

        # Setup mock db query
        mock_db = MagicMock()
        mock_vltk_query = MagicMock()
        mock_user_query = MagicMock()

        def query_side_effect(model):
            if model == VLTKSignal:
                return mock_vltk_query
            elif model == UserVLTKSignal:
                return mock_user_query
            return MagicMock()

        mock_db.query.side_effect = query_side_effect
        mock_vltk_query.filter.return_value.filter.return_value.all.return_value = [base_mb[0], base_mb[1]]
        mock_user_query.filter.return_value.all.return_value = user_mb

        results = ConsensusRouter.calculate_consensus(
            db=mock_db,
            date_str="2026-11-08",
            region="MB",
            user_id_hash="test_user_123",
            top_k=5
        )

        assert len(results) > 0, "Results should not be empty"
        # Number 42 should have votes from NUM, WX, and BZ-Time
        item_42 = next((r for r in results if r["number"] == "42"), None)
        assert item_42 is not None, "Number 42 should be in results"
        assert item_42["votes"] == 3
        assert set(item_42["voted_by"]) == {"NUM", "WX", "BZ-Time"}
        assert item_42["confidence"] == 100.0  # 3 out of 3 active engines

        # Number 05 voted by NUM
        item_05 = next((r for r in results if r["number"] == "05"), None)
        assert item_05 is not None
        assert "NUM" in item_05["voted_by"]

        # Number 88 voted by WX
        item_88 = next((r for r in results if r["number"] == "88"), None)
        assert item_88 is not None
        assert "WX" in item_88["voted_by"]

        # Number 99 (from MT) should not be present
        item_99 = next((r for r in results if r["number"] == "99"), None)
        assert item_99 is None

