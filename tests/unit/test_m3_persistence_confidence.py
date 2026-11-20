"""
Unit tests for DB Persistence M3 Confidence Mapping (TASK-M3-11)
Verifies confidence_score is never clamped to 0.0000 when real probabilities exist.
"""
import json
import pytest
from src.pipeline.db_persistence import build_signal_rows


class TestM3PersistenceConfidence:
    def test_m3_match2_confidence_score_recorded(self):
        """Test that m3_match2 confidence score records real probability value."""
        proba_dict = {
            "m3_match2": {
                "05": 0.5342,
                "42": 0.5410,
                "88": 0.5210,
            }
        }
        infer_date = "2026-11-08"
        rows = build_signal_rows(proba_dict=proba_dict, m3_allocation=[], infer_date=infer_date)

        m3_m2_row = next((r for r in rows if r["model_name"] == "m3_match2"), None)
        assert m3_m2_row is not None, "m3_match2 row must exist"
        assert m3_m2_row["confidence_score"] > 0.50, f"Expected > 0.50, got {m3_m2_row['confidence_score']}"
        assert m3_m2_row["status"] in ("PENDING", "NO_TRADE")

    def test_m3_no_trade_sentinel_preserves_p_max(self):
        """Test that NO_TRADE rows preserve p_max from proba_dict rather than falling back to 0.0."""
        proba_dict = {
            "m3_top2": {
                "01": 0.0210,
                "02": 0.0450,  # below default p_abs threshold
            }
        }
        infer_date = "2026-11-08"
        rows = build_signal_rows(proba_dict=proba_dict, m3_allocation=[], infer_date=infer_date)

        m3_t2_row = next((r for r in rows if r["model_name"] == "m3_top2"), None)
        assert m3_t2_row is not None, "m3_top2 row must exist"
        assert m3_t2_row["status"] == "NO_TRADE"
        assert m3_t2_row["confidence_score"] == pytest.approx(0.0450, rel=1e-3)

    def test_legacy_m3_allocation_does_not_clobber_proba_dict_row(self):
        """Test that legacy m3_allocation cannot overwrite a valid row from proba_dict."""
        proba_dict = {
            "m3_match2": {
                "42": 0.6200,
            }
        }
        legacy_allocation = [
            {
                "stream": "match2",
                "numbers": ["42"],
                "confidence": 0.0,  # Legacy 0.0 confidence
            }
        ]
        infer_date = "2026-11-08"
        rows = build_signal_rows(proba_dict=proba_dict, m3_allocation=legacy_allocation, infer_date=infer_date)

        m3_rows = [r for r in rows if r["model_name"] == "m3_match2"]
        assert len(m3_rows) == 1, "There should only be 1 row for m3_match2, not duplicate"
        assert m3_rows[0]["confidence_score"] > 0.50, "Valid probability must be preserved"
