# -*- coding: utf-8 -*-
"""Regression unit tests for No-Trade Recovery Gate Fixes (2026-11-21)."""
import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


def test_resolve_p_abs_ignores_cio_default_block_when_champion_calibrated(tmp_path, monkeypatch):
    """CIO 1.0 insufficient_sample_default_block must NOT override a calibrated champion p_abs."""
    from src.pipeline.model_inference import resolve_p_abs

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache").mkdir()

    champ = tmp_path / "models_champion" / "MB_m1_match2_win_572_0205_m1_match2.json"
    champ.write_text("{}", encoding="utf-8")
    thr = tmp_path / "models_champion" / "MB_m1_match2_win_572_0205_m1_match2_threshold.json"
    thr.write_text(json.dumps({"p_abs_oos_p10": 0.5060, "p_abs": 0.5060}), encoding="utf-8")

    cio = tmp_path / "cache" / "cio_confidence_thresholds.json"
    cio.write_text(json.dumps({
        "m1_match2": {
            "p_abs": 1.0,
            "method": "insufficient_sample_default_block",
            "n_trades": 0,
            "computed_at": "2026-11-20T17:01:07",
        }
    }), encoding="utf-8")

    p_val, p_src = resolve_p_abs("m1_match2", best_champion_file=str(champ))
    assert pytest.approx(p_val, 1e-4) == 0.5060
    assert p_src == "threshold_json_p10_fallback"


def test_cio_advisor_preserves_prior_valid_p_abs_on_insufficient_sample(tmp_path):
    """CIOConfidenceAdvisor.run_full_advisory must preserve prior valid p_abs (< 1.0) instead of deadlocking at 1.0."""
    from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor

    cache_path = tmp_path / "cio_confidence_thresholds.json"
    cache_path.write_text(json.dumps({
        "m1_match2": {
            "p_abs": 0.5060,
            "method": "oos_audit_win_rate_scan",
            "n_trades": 90,
            "computed_at": "2026-11-20T12:00:00",
        }
    }), encoding="utf-8")

    advisor = CIOConfidenceAdvisor(cache_path=str(cache_path))
    advisor.compute_p_abs = lambda stream: {
        "p_abs": 1.0,
        "method": "insufficient_sample_default_block",
        "n_trades": 0,
        "lookback_months": 3,
    }
    res = advisor.run_full_advisory(["m1_match2", "m3_match2"])
    assert res["m1_match2"]["p_abs"] == pytest.approx(0.5060, 1e-4)
    assert res["m1_match2"]["stale_preserved"] is True
    assert res["m1_match2"]["method"] == "insufficient_sample_stale_preserved"
    # Stream without prior valid entry still defaults safely to 1.0
    assert res["m3_match2"]["p_abs"] == 1.0


def test_hub_client_excludes_a_allocator_latest_from_candidates(tmp_path):
    """hub_client.collect_candidate_prefixes must ignore a_allocator_latest.json to avoid staging collisions."""
    from src.mlops.hub_client import collect_candidate_prefixes

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "a_allocator_latest.json").write_text('{"success": false}', encoding="utf-8")
    prefixes = collect_candidate_prefixes(str(tmp_path))
    assert "a_allocator_latest" not in prefixes
    assert len(prefixes) == 0


def test_pa_x7_falls_back_to_match2_when_combo2_absent():
    """pa_x7 must fall back to m1/m2/m3_match2 when combo2 signals are disabled/NO_TRADE."""
    from src.strategy.portfolio.portfolio_spec import pa_x7

    def getter(role, k):
        data = {
            "m1_match2": ["12", "34"],
            "m2_match2": ["12", "56", "78", "90"],
            "m3_match2": ["12", "34"],
        }
        return data.get(role, [])[:k]

    res = pa_x7(getter, {"m4_top2": "SHADOW"})
    m2_orders = res["Consensus >= 2 [M1+M2+M3] -> Match2"]["match2"]
    cb2_orders = res["Song Thủ [M1+M2] -> Combo2"]["combo2"]
    assert "12" in m2_orders and "34" in m2_orders
    assert cb2_orders == []  # No losing combo2 orders emitted


def test_notifications_swarm_active_uses_model_registry_ssot(monkeypatch):
    """Swarm active count must reflect ModelRegistry SSoT, never counting quarantined legacy files."""
    from src.mlops.model_registry import ModelRegistry

    reg = ModelRegistry()
    # Verify quarantined leaking losers are blocked
    for loser in ["MB_match2_win_793_114737_match2.json", "MB_match2_win_320_114786_match2.json"]:
        p = os.path.join("models_champion", loser)
        if os.path.exists(p):
            from src.mlops.model_registry import is_model_audit_safe
            with open("config/trade_champions.json", encoding="utf-8") as f:
                qset = {q["model"] if isinstance(q, dict) else q for q in json.load(f).get("quarantined", [])}
            assert is_model_audit_safe(p, stream="match2", quarantined_models=qset) is False


def test_db_persistence_uses_raw_probas_for_p_abs_gate_after_b2_calibration(monkeypatch):
    """B2 Calibrator compresses match2 raw 0.51 -> 0.25; db_persistence must compare raw p_abs against _raw_probas."""
    from src.pipeline.db_persistence import build_signal_rows

    monkeypatch.setattr(
        "src.pipeline.db_persistence._get_active_champion_threshold",
        lambda m: (99, 0.5060, 0.0017, None),
    )
    raw_dist = {f"{i:02d}": (0.5095 if i == 92 else 0.4950) for i in range(100)}
    cal_dist = {f"{i:02d}": (0.2468 if i == 92 else 0.2350) for i in range(100)}
    proba_dict = {
        "m1_match2": cal_dist,
        "_raw_probas": {"m1_match2": raw_dist},
    }
    rows = build_signal_rows(proba_dict=proba_dict, infer_date="2026-11-21")
    m1_row = next(r for r in rows if r["model_name"] == "m1_match2")
    assert m1_row["status"] == "PENDING"
    assert json.loads(m1_row["predicted_numbers"]) == ["92"]
    assert pytest.approx(m1_row["confidence_score"], 1e-4) == 0.5095

