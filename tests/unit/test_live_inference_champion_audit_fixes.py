# -*- coding: utf-8 -*-
"""
TDD Regression Suite for Live Inference & Champion Audit Fixes (2026-11-27).
Covers:
  1. BUG-1: M1Match2DriftSentinel no cross-portfolio DD summing + PortfolioExecutor per-portfolio throttle
  2. BUG-2: component_snapshot.save_daily_component_snapshot respects active Champion Gene thr_pct (k=1) & skips _metadata
  3. BUG-3: CIOConfidenceAdvisor single-active-champion provenance + resolve_p_abs strict provenance guard
  4. BUG-4: run_m1_m2_inference accepts infer_date & sets _causal_regime_context without silent NameError
  5. BUG-5: db_persistence & reality_gap_evaluator prioritize best_gene/gene thr_pct over corrupt root threshold_pct
  6. BUG-6: feature_building Polars 2D Fast Path validates target_date presence before returning cached parquet
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


def test_bug1_drift_sentinel_no_cross_portfolio_dd_summing_and_per_portfolio_throttle(tmp_path, monkeypatch):
    """M1Match2DriftSentinel must not sum overlapping VND drawdowns across parallel portfolios;
    PortfolioExecutor must evaluate per-portfolio throttle from streams[portfolio_id] when available.
    """
    from src.strategy.m1_match2_drift_sentinel import M1Match2DriftSentinel
    from src.strategy.portfolio.portfolio_executor import PortfolioExecutor

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "cache" / "portfolio").mkdir(parents=True)
    (tmp_path / "models_champion").mkdir()

    db_file = tmp_path / "dinhso.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "CREATE TABLE table_model_signals (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, region TEXT, "
        "model_name TEXT, predicted_numbers TEXT, confidence_score REAL, status TEXT, actual_pnl REAL)"
    )
    # Each of the 3 portfolios has 20W/20L with max_cum_dd = 1,800,000 VND (< 3,000,000 RED cap).
    # Summing all 3 on overlapping dates would falsely produce 5,400,000 > 3,000,000!
    for pf in ("PF_MB_pa3", "PF_MB_x2", "PF_MB_x7"):
        for d in range(1, 21):
            conn.execute(
                "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) "
                "VALUES (?, 'MB', ?, '[]', 0.6, 'WIN', 100000.0)",
                (f"2026-10-{d:02d}", pf),
            )
        for d in range(21, 30):
            conn.execute(
                "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) "
                "VALUES (?, 'MB', ?, '[]', 0.6, 'LOSE', -200000.0)",
                (f"2026-10-{d:02d}", pf),
            )
        for d in range(1, 12):
            conn.execute(
                "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) "
                "VALUES (?, 'MB', ?, '[]', 0.6, 'WIN', 100000.0)",
                (f"2026-11-{d:02d}", pf),
            )
    # Unrelated L1 stream m3_match2 has old RED history
    for d in range(1, 35):
        conn.execute(
            "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) "
            "VALUES (?, 'MB', 'm3_match2', '[]', 0.5, 'LOSE', -115.0)",
            (f"2026-09-{(d % 28) + 1:02d}",),
        )
    conn.commit()
    conn.close()

    sentinel = M1Match2DriftSentinel()
    report = sentinel.check_all(
        [],
        db_path=str(db_file),
        streams=["PF_MB_pa3", "PF_MB_x2", "PF_MB_x7", "m3_match2"],
    )
    # Max DD must NOT be 3x summed (5,400,000); must be max(per-stream DD) = 1,800,000
    assert report["max_cum_dd_vnd"] <= 2_000_000.0
    assert report["streams"]["PF_MB_pa3"]["level"] == "GREEN"
    assert report["streams"]["PF_MB_x2"]["level"] == "GREEN"
    assert report["streams"]["PF_MB_x7"]["level"] == "GREEN"

    # Persist drift report where top-level is RED (due to m3_match2) but PF_MB_pa3 is GREEN
    (tmp_path / "cache" / "m1_match2_drift_report.json").write_text(
        json.dumps(report), encoding="utf-8"
    )
    ex = PortfolioExecutor(root_dir=tmp_path, db_path="dinhso.db")
    thr_pa3 = ex._resolve_graduated_throttle(portfolio_id="PF_MB_pa3")
    assert thr_pa3["level"] == "GREEN"
    assert thr_pa3["multiplier"] == 1.0


def test_bug2_component_snapshot_respects_gene_thr_pct_and_skips_metadata(tmp_path, monkeypatch):
    """save_daily_component_snapshot must respect active Champion thr_pct (e.g. 99 -> top-1)
    instead of dumping all 100 unfiltered numbers into the portfolio snapshot.
    """
    from src.strategy.portfolio.component_snapshot import (
        ComponentSnapshotStore,
        save_daily_component_snapshot,
    )

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache" / "models").mkdir(parents=True)

    # Create active m1_match2 champion with thr_pct=99.0 (k=1)
    champ_json = tmp_path / "models_champion" / "MB_m1_match2_win_572_0205_m1_match2.json"
    champ_json.write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / "MB_m1_match2_win_572_0205_m1_match2_threshold.json").write_text(
        json.dumps({"thr_pct": 99.0, "best_gene": {"thr_pct": 99.0}, "p_abs": 0.506}),
        encoding="utf-8",
    )

    # Full 100-number distribution + internal metadata keys
    full_100 = {f"{i:02d}": 0.2400 + (0.0050 if i == 49 else (0.0040 if i == 24 else i * 1e-6)) for i in range(100)}
    proba_dict = {
        "m1_match2": full_100,
        "_raw_probas": {"m1_match2": full_100},
        "_causal_regime_context": {"infer_date": "2026-11-27", "regime_vector": [0.1, 0.2]},
    }

    with patch("src.mlops.model_registry.ModelRegistry.get_best_model_path", return_value=str(champ_json)):
        snap_path = save_daily_component_snapshot(
            infer_date="2026-11-27",
            proba_dict=proba_dict,
            db_path=str(tmp_path / "missing.db"),
            snapshot_dir=str(tmp_path / "snaps"),
        )

    snap = ComponentSnapshotStore(str(tmp_path / "snaps")).load("2026-11-27")
    assert snap is not None
    assert "_raw_probas" not in snap.components
    assert "_causal_regime_context" not in snap.components
    assert "m1_match2" in snap.components
    # Must be gene-filtered to k=1 ("49"), NEVER all 100 numbers!
    assert len(snap.components["m1_match2"].predictions) == 1
    assert snap.get_component_top_k("m1_match2", 3) == ["49"]


def test_bug3_cio_advisor_single_active_champion_and_strict_provenance_guard(tmp_path, monkeypatch):
    """CIOConfidenceAdvisor must calibrate ONLY from active champion's OOS audit & stamp champion_id;
    resolve_p_abs must reject un-provenanced CIO cache when active champion has calibrated p_abs_oos_p10.
    """
    from src.pipeline.model_inference import resolve_p_abs
    from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CIO_P_ABS_M3_MATCH2", raising=False)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache").mkdir()

    # Two champions with DIFFERENT probability scales in models_champion/
    c1 = tmp_path / "models_champion" / "MB_m3_match2_win_207_0421_m3_match2.json"
    c2 = tmp_path / "models_champion" / "MB_m3_match2_win_215_0120_m3_match2.json"
    c1.write_text("{}", encoding="utf-8")
    c2.write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / "MB_m3_match2_win_207_0421_m3_match2_threshold.json").write_text(
        json.dumps({"p_abs_oos_p10": 0.5025, "p_abs": 0.5025}), encoding="utf-8"
    )
    for stem in ("MB_m3_match2_win_207_0421_m3_match2", "MB_m3_match2_win_215_0120_m3_match2"):
        (tmp_path / "models_champion" / f"{stem}_audit.json").write_text(
            json.dumps({"production_safe": True, "status": "PASS", "audit_version": "v2"}),
            encoding="utf-8",
        )

    # c1 has proba ~0.502..0.506, c2 has proba ~0.550..0.590
    header = json.dumps({"_type": "AUDIT_HEADER", "settlement_version": "MULTI_HIT_PER_NUMBER"})
    c1_lines = [header] + [
        json.dumps({"date": f"2026-10-{(i % 20) + 1:02d}", "allocated": True, "proba": 0.5020 + i * 0.0001, "hit": (i % 2 == 0), "pnl": 285.0 if (i % 2 == 0) else -115.0})
        for i in range(40)
    ]
    c2_lines = [header] + [
        json.dumps({"date": f"2026-10-{(i % 20) + 1:02d}", "allocated": True, "proba": 0.5500 + i * 0.001, "hit": (i % 2 == 0), "pnl": 285.0 if (i % 2 == 0) else -115.0})
        for i in range(40)
    ]
    (tmp_path / "models_champion" / "MB_m3_match2_win_207_0421_m3_match2_oos_audit.jsonl").write_text(
        "\n".join(c1_lines) + "\n", encoding="utf-8"
    )
    (tmp_path / "models_champion" / "MB_m3_match2_win_215_0120_m3_match2_oos_audit.jsonl").write_text(
        "\n".join(c2_lines) + "\n", encoding="utf-8"
    )

    # 3a. CIOConfidenceAdvisor isolates active champion c1 (does NOT pool c2's 0.55..0.59 scale!)
    advisor = CIOConfidenceAdvisor(cache_path=str(tmp_path / "cache" / "cio_confidence_thresholds.json"))
    with patch("src.mlops.model_registry.ModelRegistry.get_best_model_path", return_value=str(c1)):
        res = advisor.compute_p_abs("m3_match2", eval_holdout_days=0)
    assert res["champion_id"] == "MB_m3_match2_win_207_0421_m3_match2"
    assert res["n_trades"] == 40
    assert res["p_abs"] < 0.5100

    # 3b. Un-provenanced (legacy pooled, no champion_id) CIO cache MUST NOT override calibrated champion p_abs
    (tmp_path / "cache" / "cio_confidence_thresholds.json").write_text(
        json.dumps({
            "m3_match2": {
                "p_abs": 0.5099,
                "method": "oos_audit_win_rate_scan",
                "n_trades": 110,
                "computed_at": pd.Timestamp.now().isoformat(),
            }
        }),
        encoding="utf-8",
    )
    p_val, p_src = resolve_p_abs("m3_match2", best_champion_file=str(c1))
    assert p_src == "threshold_json_p10_fallback"
    assert pytest.approx(p_val, 1e-4) == 0.5025


def test_bug4_run_m1_m2_inference_sets_causal_regime_context_with_infer_date(tmp_path, monkeypatch):
    """run_m1_m2_inference must accept infer_date and populate _causal_regime_context without NameError."""
    from src.pipeline.model_inference import run_m1_m2_inference

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CIO_P_ABS_M1_MATCH2", "0.10")

    mock_model = MagicMock()
    mock_model.predict_proba.return_value = np.array([[0.4, 0.6], [0.7, 0.3]])
    mock_model.feature_names_in_ = ["regime_dim_0", "regime_dim_1"]

    day_X = pd.DataFrame({
        "regime_dim_0": [0.11, 0.11],
        "regime_dim_1": [0.92, 0.92],
    })
    out = run_m1_m2_inference(
        {"m1_match2": mock_model},
        day_X,
        ["01", "02"],
        infer_date="2026-11-27",
    )
    assert "_causal_regime_context" in out
    assert out["_causal_regime_context"]["infer_date"] == "2026-11-27"
    assert len(out["_causal_regime_context"]["regime_vector"]) == 2


def test_bug5_db_persistence_gene_thr_pct_priority_over_corrupt_root(tmp_path, monkeypatch):
    """_get_active_champion_threshold must prioritize gene.thr_pct (99.0) over corrupt root thr_pct (95.0)."""
    from src.pipeline.db_persistence import _get_active_champion_threshold

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CIO_P_ABS_M1_MATCH2", raising=False)
    (tmp_path / "models_champion").mkdir()
    champ = tmp_path / "models_champion" / "MB_m1_match2_win_538_0202_m1_match2.json"
    champ.write_text("{}", encoding="utf-8")
    # Legacy schema: only "gene" (no "best_gene"), corrupt root 95.0
    (tmp_path / "models_champion" / "MB_m1_match2_win_538_0202_m1_match2_threshold.json").write_text(
        json.dumps({
            "threshold_pct": 95.0,
            "thr_pct": 95.0,
            "p_abs": 0.5037,
            "p_abs_oos_p10": 0.5037,
            "gene": {"thr_pct": 99.0, "kelly_fraction": 0.0016},
        }),
        encoding="utf-8",
    )
    with patch("src.mlops.model_registry.ModelRegistry.get_best_model_path", return_value=str(champ)):
        thr_pct, p_abs, _, _ = _get_active_champion_threshold("m1_match2")
    assert thr_pct == 99
    assert pytest.approx(p_abs, 1e-4) == 0.5037


def test_bug6_feature_building_polars_fast_path_rejects_stale_2d_cache(tmp_path, monkeypatch):
    """build_inference_features Polars 2D Fast Path must reject cached parquet missing target_date."""
    import polars as pl
    from src.data import feature_cache as fc_mod
    from src.pipeline import feature_building as fb_mod

    cache_dir = tmp_path / "cache" / "features"
    cache_dir.mkdir(parents=True)
    monkeypatch.setattr(fc_mod, "CACHE_DIR", cache_dir)

    target_date = "2026-11-27"
    start_date = "2026-10-28"
    mgr = fc_mod.FeatureCacheManager()
    key = mgr.generate_cache_key(start_date, None, "MB", "inference")
    # Stale cache contains only yesterday's date (2026-11-26), NOT target_date (2026-11-27)
    stale_df = pd.DataFrame({
        "date": ["2026-11-26"] * 2,
        "number": [0, 1],
        "feat_1": [1.0, 2.0],
        "is_inference": [1, 1],
    })
    pl.from_pandas(stale_df).write_parquet(str(cache_dir / key))

    fresh_df = pd.DataFrame({
        "date": [target_date] * 2,
        "number": [0, 1],
        "feat_1": [3.0, 4.0],
        "is_inference": [1, 1],
    })
    fallback_called = []

    class FakeFE:
        def build_dataset(self, **kwargs):
            fallback_called.append(kwargs)
            return fresh_df

        def build_3digit_dataset(self, **kwargs):
            return pd.DataFrame()

    monkeypatch.setattr(fb_mod, "FeatureEngineer", FakeFE)
    df_out, inf_date, day_X, _, _, _ = fb_mod.build_inference_features(target_date_str=target_date)
    assert len(fallback_called) == 1
    assert inf_date == target_date
    assert float(day_X["feat_1"].iloc[0]) == pytest.approx(3.0)
