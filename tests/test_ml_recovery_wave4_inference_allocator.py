"""Wave 4 TDD Test Suite — Live Inference, Calibration, A_Allocator & Freshness Guard.

Covers:
- W4-01 / REC-24 / BUG-1: Sibling PCA resolution (.joblib) & zero cross-model PCA glob in model_inference.py
- W4-02 / REC-25, REC-26 / BUG-11, BUG-11b: ModelRegistry SSoT threshold & stale/provenance CIO guard
- W4-03 / REC-27, REC-28 / BUG-9, BUG-10: B2 unweighting, stream_probas isolation, strict EV > 0 & missing-policy guard
- W4-04 / REC-29 / BUG-12: Dynamic combo_written, n_combos_target, & non-hardcoded portfolio confidence
- W4-05 / REC-30 / BUG-2, BUG-8: Pre-inference freshness guard & orchestrator audit hook
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


def test_pca_resolution_supports_joblib_and_never_globs_other_champions(tmp_path):
    """REC-24: Sibling PCA resolution works for .joblib and never borrows other models' PCA."""
    from src.pipeline.model_inference import resolve_model_pca_encoder

    cand_dir = tmp_path / "models_champion"
    cand_dir.mkdir()

    # Model A: has sibling PCA
    model_a = cand_dir / "MB_m3_match2_win_300_aaaa.joblib"
    pca_a = cand_dir / "MB_m3_match2_win_300_aaaa_pca_encoder.pkl"
    model_a.write_bytes(b"MODEL_A")
    pca_a.write_bytes(b"PCA_A")

    # Model B: sibling PCA missing, but Model A's PCA exists in same folder
    model_b = cand_dir / "MB_m3_match2_win_500_bbbb.joblib"
    model_b.write_bytes(b"MODEL_B")

    # Quarantined Model C: has PCA
    quar_dir = cand_dir / "quarantine"
    quar_dir.mkdir()
    pca_c = quar_dir / "MB_m3_match2_win_999_cccc_pca_encoder.pkl"
    pca_c.write_bytes(b"PCA_C")

    # Model A must resolve its own PCA
    resolved_a = resolve_model_pca_encoder(str(model_a))
    assert resolved_a == str(pca_a)

    # Model B must return None and NEVER borrow Model A's or Model C's PCA
    resolved_b = resolve_model_pca_encoder(str(model_b))
    assert resolved_b is None, f"Cross-model PCA glob detected! Got: {resolved_b}"


def test_db_persistence_threshold_uses_model_registry_ssot_and_blocks_stale_cio(tmp_path, monkeypatch):
    """REC-25, REC-26: Threshold resolution uses ModelRegistry SSoT, supports .joblib, and blocks stale CIO."""
    from src.pipeline.db_persistence import _get_active_champion_threshold
    from src.pipeline.model_inference import resolve_p_abs

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache").mkdir()

    # Active champion in registry
    active_cand = tmp_path / "models_champion" / "MB_m1_match2_win_300_0344.joblib"
    active_cand.write_bytes(b"ACTIVE_MODEL")
    active_thr = tmp_path / "models_champion" / "MB_m1_match2_win_300_0344_threshold.json"
    active_thr.write_text(json.dumps({
        "threshold": 0.5746,
        "p_abs_oos_p10": 0.5746,
        "holdout_pnl": 300000.0,
        "n_combos_target": 3,
        "is_pair_bet_mode": False,
        "settlement_version": "ONCE_PER_DAY",
    }), encoding="utf-8")

    # Outdated / foreign CIO cache
    cio_cache = tmp_path / "cache" / "cio_confidence_thresholds.json"
    cio_cache.write_text(json.dumps({
        "m1_match2": {
            "p_abs": 0.5031,
            "champion_id": "MB_m1_match2_win_855_OLD_CHAMP",  # Mismatched provenance
            "computed_at": "2026-10-05T00:00:00",  # Stale > 14 days
        }
    }), encoding="utf-8")

    mock_reg = MagicMock()
    mock_reg.get_best_model_path.return_value = str(active_cand)

    with patch("src.mlops.model_registry.ModelRegistry", return_value=mock_reg):
        # 1. db_persistence._get_active_champion_threshold
        th_val, p_abs, pnl, meta = _get_active_champion_threshold("m1_match2")
        assert pytest.approx(p_abs, 0.001) == 0.5746
        assert pytest.approx(pnl, 1.0) == 300000.0

        # 2. model_inference.resolve_p_abs: stale/unmatched CIO must NOT override 0.5746
        resolved_p = resolve_p_abs("m1_match2", "MB", model_obj=None, best_champion_file=str(active_cand))
        assert pytest.approx(resolved_p, 0.001) == 0.5746


def test_b2_calibrator_unweights_match2_and_run_allocator_rejects_raw_probas():
    """REC-27: B2 Bayesian unweighting scales down prior logits and run_allocator enforces calibrated probas."""
    from src.strategy.b2_calibrator import B2Calibrator
    from src.pipeline.model_inference import run_allocator

    b2 = B2Calibrator()
    # Match2 base rate ~0.24, scale_pos_weight ~3.17
    # Raw logit ~0.52 should be unweighted down to ~0.24
    raw_dict = {
        "m1_match2": np.full(100, 0.52),
    }
    calibrated_dict = b2.calibrate_full_for_allocator(raw_dict)
    assert "m1_match2" in calibrated_dict
    cal_mean = float(np.mean(calibrated_dict["m1_match2"]))
    assert 0.20 <= cal_mean <= 0.30, f"Expected unweighted proba ~0.24, got: {cal_mean}"

    # run_allocator fail-closed test: missing _calibrated_probas -> NO_TRADE
    bad_proba_dict = {
        "_raw_probas": {"m1_match2": np.full(100, 0.52)},
    }
    result = run_allocator("MB", bad_proba_dict, "2026-11-19")
    assert result.get("is_no_trade") is True
    assert "CALIBRATED_PROBAS_MISSING" in result.get("reason", "")


def test_combinatorial_engine_never_feeds_match2_into_top2_and_blocks_negative_ev():
    """REC-28: Combinatorial engine isolates stream tensors and enforces strictly positive EV."""
    from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine

    engine = CombinatorialPortfolioEngine()

    # Case A: No top2 stream in tensor_result -> solve_top2 returns NO_TRADE
    tensor_no_top2 = {
        "stream_probas": {
            "match2": np.full(100, 0.25),
            "top2": None,
        }
    }
    top2_res = engine.solve_top2(tensor_no_top2, bankroll=1_000_000.0)
    assert top2_res.orders == []
    assert top2_res.metadata.get("reason") in ("NO_CALIBRATED_TOP2_MODEL", "NO_POSITIVE_EV")

    # Case B: Match2 calibrated p = 0.25. Unit cost = 23.0, unit payout = 80.0.
    # EV = 0.25 * 80.0 - 23.0 = -3.0 < 0 -> STRICT FILTER -> 0 orders
    tensor_match2_sub_breakeven = {
        "stream_probas": {
            "match2": np.full(100, 0.25),
        }
    }
    m2_res = engine.solve_match2(tensor_match2_sub_breakeven, bankroll=1_000_000.0)
    assert m2_res.orders == [], "Sub-breakeven EV must NOT emit orders"

    # Case C: Match2 calibrated p = 0.35. EV = 0.35 * 80.0 - 23.0 = +5.0 > 0 -> EMITS orders
    tensor_match2_positive_ev = {
        "stream_probas": {
            "match2": np.array([0.35 if i < 3 else 0.20 for i in range(100)]),
        }
    }
    m2_pos = engine.solve_match2(tensor_match2_positive_ev, bankroll=1_000_000.0)
    assert len(m2_pos.orders) > 0
    assert all(o["expected_value"] > 0 for o in m2_pos.orders)


def test_allocator_missing_policy_enforces_conservative_guard(tmp_path, monkeypatch):
    """REC-28 Guard: A_Allocator fail-closed conservative guard when threshold policy missing."""
    from src.strategy.a_allocator import AAllocator

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()

    allocator = AAllocator()
    assert allocator.using_default_policy is True

    # When missing policy, with < 2 active audited streams, must emit NO_TRADE
    signals = {"m1_match2": [{"number": 15, "proba": 0.35}]}
    orders, meta = allocator.allocate(signals, bankroll=1_000_000.0)
    assert orders == []
    assert meta.get("reason") == "MISSING_ALLOCATOR_V2_POLICY"


def test_combo_written_records_only_actual_emitted_streams_and_respects_n_combos_target(tmp_path, monkeypatch):
    """REC-29: Combo meta inference respects n_combos_target and returns stream-keyed dict."""
    from src.pipeline.model_inference import run_combo_meta_inference

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()

    # Create dummy combo threshold with n_combos_target = 5
    thr_file = tmp_path / "models_champion" / "MB_m1_combo2_win_100_dummy_threshold.json"
    thr_file.write_text(json.dumps({
        "n_combos_target": 5,
        "p_abs_oos_p10": 0.40,
        "is_pair_bet_mode": True,
        "settlement_version": "ONCE_PER_DAY",
    }), encoding="utf-8")

    with patch("src.pipeline.model_inference.ModelRegistry") as mock_reg_cls:
        mock_reg = MagicMock()
        mock_reg.get_best_model_path.return_value = str(tmp_path / "models_champion" / "MB_m1_combo2_win_100_dummy.json")
        mock_reg_cls.return_value = mock_reg
        with patch("src.pipeline.model_inference._predict_combo_meta_pairs", return_value=[{"pair": (10, 20), "proba": 0.45}] * 5):
            res = run_combo_meta_inference("2026-11-19")
            assert isinstance(res, dict)
            assert "m1_combo2" in res
            assert len(res["m1_combo2"]) <= 5


def test_portfolio_executor_never_hardcodes_095_confidence():
    """REC-29 Guard: portfolio_executor computes weighted confidence from constituents, never static 0.95."""
    from src.strategy.portfolio.portfolio_executor import compute_portfolio_confidence

    # Empty components -> 0.0
    assert compute_portfolio_confidence([]) == 0.0

    # Constituent components with confidence 0.70 and 0.80 -> average 0.75 != 0.95
    components = [
        {"model_name": "m1_match2", "confidence": 0.70, "weight": 1.0},
        {"model_name": "m2_match2", "confidence": 0.80, "weight": 1.0},
    ]
    conf = compute_portfolio_confidence(components)
    assert pytest.approx(conf, 0.01) == 0.75
    assert conf != 0.95


def test_freshness_guard_detects_stale_vltk_and_regime_parquet(tmp_path, monkeypatch):
    """REC-30: freshness_guard checks VLTK and regime parquet against latest daily draw."""
    from src.pipeline.freshness_guard import check_data_freshness

    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache").mkdir()

    # Stale scenario: regime parquet missing
    is_fresh, missing = check_data_freshness(latest_draw_date="2026-11-18")
    assert is_fresh is False
    assert "regime_stats_12d_MB.parquet" in missing
