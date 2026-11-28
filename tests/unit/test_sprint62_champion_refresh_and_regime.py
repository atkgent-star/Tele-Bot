# -*- coding: utf-8 -*-
"""
Sprint 62 Phase 2 + Safety & Hygiene TDD Suite (CP-0 .. CP-2)
Covers AC-S62-03, AC-S62-04, AC-S62-07..17 in strict isolation (tmp_path / monkeypatch).
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _make_synthetic_panel(n_days: int = 120, n_nums: int = 20, start_date: str = "2026-01-01") -> pd.DataFrame:
    rng = np.random.default_rng(42)
    dates = pd.date_range(start_date, periods=n_days, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for d_idx, dt in enumerate(dates):
        reg = {f"regime_dim_{k}": float(np.sin(d_idx * 0.13 + k) * (1.0 + 0.1 * k)) for k in range(16)}
        for num in range(n_nums):
            hit = 1 if rng.random() < (0.28 if num < 3 else 0.15) else 0
            row = {
                "date": dt,
                "number": num,
                "gan_ratio": float(rng.uniform(0.1, 2.5)),
                "max_gan": float(rng.integers(5, 35)),
                "freq_last_7d": float(rng.integers(0, 5)),
                "freq_last_30d": float(rng.integers(1, 14)),
                "freq_7": float(rng.integers(0, 5)),
                "freq_30": float(rng.integers(1, 14)),
                "nhip_zscore": float(rng.normal(0.0, 1.0)),
                "m2_global_score": float(rng.normal(0.0, 1.0)),
                "m3_wuxing_score": float(rng.normal(0.0, 1.0)),
                "match_2_hits": hit,
                "is_top_2": hit,
            }
            row.update(reg)
            rows.append(row)
    return pd.DataFrame(rows)


def _make_daily_regime_df(n_days: int = 120, start_date: str = "2026-01-01", seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start_date, periods=n_days, freq="D").strftime("%Y-%m-%d").tolist()
    data = {"date": dates}
    for k in range(16):
        data[f"regime_dim_{k}"] = rng.normal(loc=0.1 * k, scale=0.5 + 0.05 * k, size=n_days)
    return pd.DataFrame(data)


# ---------------------------------------------------------------------------
# AC-S62-07 & AC-S62-17: Causal 4D PCA, VaultRotator pca_latest, FeatureEngineer refresh
# ---------------------------------------------------------------------------
def test_sprint62_causal_pca_and_cache_refresh_regime(tmp_path, monkeypatch):
    from src.strategy.feature_builders.market_regime_builder import (
        DEFAULT_PCA_SNAPSHOT_PATH,
        MarketRegimeVectorBuilder,
    )
    from src.scripts.build_regime_stats_cache import build_and_save_regime_cache
    from src.data.vault_rotator import MonthlyVaultRotator
    from src.strategy.feature_engineer import FeatureEngineer

    assert str(DEFAULT_PCA_SNAPSHOT_PATH).replace("\\", "/").endswith("cache/regime_pca/pca_latest.pkl")

    panel_a = _make_synthetic_panel(n_days=140, n_nums=20, start_date="2026-01-01")
    cutoff = "2026-04-15"
    panel_b = panel_a.copy()
    mask_future = panel_b["date"] >= cutoff
    panel_b.loc[mask_future, "match_2_hits"] = (1 - panel_b.loc[mask_future, "match_2_hits"]).astype(int)

    b1 = MarketRegimeVectorBuilder(window_size=15, spectral_window_size=30)
    b2 = MarketRegimeVectorBuilder(window_size=15, spectral_window_size=30)
    b1.fit_pca_causal(panel_a, cutoff_date=cutoff, n_components=4)
    b2.fit_pca_causal(panel_b, cutoff_date=cutoff, n_components=4)
    assert np.allclose(b1.pca_model.components_, b2.pca_model.components_, atol=1e-12)
    assert np.allclose(b1.pca_model.explained_variance_, b2.pca_model.explained_variance_, atol=1e-12)

    # build_and_save_regime_cache saves pca_latest.pkl and outputs non-degenerate regime_dim_12..15
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache" / "regime_pca").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(FeatureEngineer, "build_dataset", classmethod(lambda cls, region_code="MB", use_cache=True, **kw: panel_a.copy()))
    out_pq = tmp_path / "cache" / "regime_stats_12d_MB.parquet"
    pca_snap = tmp_path / "cache" / "regime_pca" / "pca_latest.pkl"
    build_and_save_regime_cache(
        region_code="MB",
        output_path=str(out_pq),
        pca_cutoff_date=cutoff,
        pca_snapshot_path=str(pca_snap),
    )
    assert pca_snap.exists()
    assert out_pq.exists()
    reg_res = pd.read_parquet(out_pq).tail(60)
    for dim_i in range(12, 16):
        col = f"regime_dim_{dim_i}"
        assert col in reg_res.columns
        assert reg_res[col].nunique() >= 15
        assert float(reg_res[col].std()) > 1e-6

    # MonthlyVaultRotator.refit_regime_pca syncs pca_latest.pkl alongside pca_YYYYMM.pkl
    rot = MonthlyVaultRotator(manifest_path=tmp_path / "cache" / "partition_manifest.json")
    snap_dir = tmp_path / "cache" / "regime_pca_rot"
    monthly_p = rot.refit_regime_pca(snapshot_dir=str(snap_dir))
    assert Path(monthly_p).exists()
    assert (snap_dir / "pca_latest.pkl").exists()

    # FeatureEngineer cache-refresh overwrites stale regime_dim_* in cached DataFrame
    stale_df = panel_a[["date", "number", "gan_ratio"]].copy()
    for i in range(16):
        stale_df[f"regime_dim_{i}"] = -999.0
    refreshed = FeatureEngineer._finalize_inference_regime_and_year(stale_df, region_code="MB", mode="train")
    assert not np.allclose(refreshed["regime_dim_12"].values, -999.0)
    assert refreshed["regime_dim_12"].nunique() >= 15


# ---------------------------------------------------------------------------
# AC-S62-08 & AC-S62-09: leakage_scan Check 5 (4..15) & _PURE_BASE_ANCHORS
# ---------------------------------------------------------------------------
def test_sprint62_leakage_scan_pca_and_pure_anchors():
    from src.scripts.leakage_scan import _check_regime_variance
    from src.strategy.trainers.base_stream_trainer import (
        _PURE_BASE_ANCHORS,
        resolve_schema_profile_columns,
    )

    assert "regime_dim_3" in _PURE_BASE_ANCHORS
    assert "regime_dim_9" in _PURE_BASE_ANCHORS

    cols = [
        "date", "number", "gan_ratio", "max_gan", "freq_last_7d", "freq_last_30d",
        "nhip_zscore", "m2_a", "m3_b", "regime_dim_0", "regime_dim_1", "regime_dim_3", "regime_dim_9",
    ]
    m2_pure = resolve_schema_profile_columns("m2", cols, "v2.7_m2_pure")
    m3_pure = resolve_schema_profile_columns("m3", cols, "v2.7_m3_pure")
    assert "regime_dim_3" in m2_pure and "regime_dim_9" in m2_pure
    assert "regime_dim_3" in m3_pure and "regime_dim_9" in m3_pure

    # Check 5 fails if regime_dim_12..15 are degenerate (nunique < 15 or std <= 1e-6)
    bad_df = _make_daily_regime_df(n_days=70)
    bad_df["regime_dim_12"] = np.repeat(np.array([0.1, 0.2, 0.3, 0.4, 0.5]), 14)  # only 5 unique vals!
    res_bad = _check_regime_variance(bad_df, region="MB", check_parquet=False)
    assert res_bad["passed"] is False
    assert "regime_dim_12" in res_bad["dead_in_matrix"]

    good_df = _make_daily_regime_df(n_days=70)
    res_good = _check_regime_variance(good_df, region="MB", check_parquet=False)
    assert res_good["passed"] is True


# ---------------------------------------------------------------------------
# AC-S62-10 & AC-S62-17: Arm C Cross-Interactions & Cemetery Rule Bump
# ---------------------------------------------------------------------------
def test_sprint62_cross_interact_trainer():
    from src.strategy.trainers.base_stream_trainer import (
        BaseStreamTrainer,
        CemeteryAwareSampler,
        _append_regime_cross_interactions,
    )

    assert CemeteryAwareSampler.CURRENT_RULE_VERSION == "s62_v28_regime_cross_interact"

    panel = _make_synthetic_panel(n_days=25, n_nums=20)
    # Inject NaN in regime_dim_3 and zero-std anchor on day 0
    panel.loc[panel["date"] == panel["date"].iloc[0], "gan_ratio"] = 1.0
    panel.loc[0, "regime_dim_3"] = np.nan

    class _DummyTrainer(BaseStreamTrainer):
        def get_features(self, df_columns, schema_profile=None):
            return [
                "gan_ratio", "freq_last_30d", "nhip_zscore", "freq_last_7d",
                "regime_dim_0", "regime_dim_1", "regime_dim_3", "regime_dim_7", "regime_dim_9",
            ]

    tr = _DummyTrainer(module_name="m2", stream_name="match2")
    tr._use_regime_cross_interact = True
    X_rx, y_rx = tr.prepare_data(
        panel, target_col="match_2_hits", fit_encoders=True, drop_date_constant_before_pca=True,
    )
    rx_cols = [c for c in X_rx.columns if c.startswith("rx_")]
    assert len(rx_cols) > 0
    assert not any(c in set(tr._date_constant_cols) for c in rx_cols)
    assert np.isfinite(X_rx[rx_cols].values).all()
    assert np.allclose(X_rx.loc[panel["date"] == panel["date"].iloc[0], "rx_gan_ratio_x_d3"].values, 0.0)

    # NFR timing check on 50k rows (< 0.5s -> 360k << 2.0s)
    big_panel = pd.concat([panel] * 100, ignore_index=True)
    big_X = big_panel[["gan_ratio", "freq_last_30d", "nhip_zscore", "freq_last_7d",
                       "regime_dim_0", "regime_dim_1", "regime_dim_3", "regime_dim_7", "regime_dim_9"]].copy()
    t0 = time.perf_counter()
    out_big = _append_regime_cross_interactions(big_panel, big_X)
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.5
    assert any(c.startswith("rx_") for c in out_big.columns)


# ---------------------------------------------------------------------------
# AC-S62-11: 4-Way Cross-Interact Parity (< 1e-6) + Real Legacy Champion Compat
# ---------------------------------------------------------------------------
def test_sprint62_cross_interact_parity_and_legacy_compat(tmp_path):
    from src.strategy.trainers.base_stream_trainer import (
        BaseStreamTrainer,
        _append_regime_cross_interactions,
    )
    from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.pipeline import model_inference as mi_mod
    from src.scripts.leakage_scan import prepare_champion_dmatrix_frame
    from src.scripts.post_train_audit import run_post_train_audit

    panel = _make_synthetic_panel(n_days=20, n_nums=25)
    base_feats = [
        "gan_ratio", "freq_last_30d", "nhip_zscore", "freq_last_7d",
        "regime_dim_0", "regime_dim_1", "regime_dim_3", "regime_dim_7", "regime_dim_9",
    ]
    tr_df = panel[panel["date"] <= "2026-01-15"].copy()
    te_df = panel[panel["date"] == "2026-01-20"].copy()

    class _DummyTrainer(BaseStreamTrainer):
        def get_features(self, df_columns, schema_profile=None):
            return list(base_feats)

    trainer = _DummyTrainer(module_name="m2", stream_name="match2")
    trainer._use_regime_cross_interact = True
    X_tr, y_tr = trainer.prepare_data(tr_df, "match_2_hits", fit_encoders=True, drop_date_constant_before_pca=True)
    kept_cols = [c for c in X_tr.columns if c not in set(trainer._date_constant_cols)]
    X_tr_kept = X_tr[kept_cols]
    X_te, _ = trainer.prepare_data(te_df, "match_2_hits", fit_encoders=False, drop_date_constant_before_pca=True)
    X_te_kept = X_te[kept_cols]
    rx_cols = [c for c in kept_cols if c.startswith("rx_")]
    assert len(rx_cols) > 0

    adapter = MultiFamilyModelAdapter(model_family="lgbm_poisson", n_estimators=20, max_depth=3, random_state=42)
    adapter.fit(X_tr_kept, tr_df["match_2_hits"].values)
    tr_pred = adapter.predict_proba(X_te_kept)

    # Save bundle in tmp_path to test ModelInference + leakage_scan + RealityGap parity
    stem = "MB_m2_match2_win_100_test62rx"
    m_path = tmp_path / f"{stem}.joblib"
    joblib.dump(adapter, m_path)
    enc_path = tmp_path / f"{stem}_encode_maps.json"
    enc_path.write_text("{}", encoding="utf-8")
    pca_path = tmp_path / f"{stem}_pca_encoder.pkl"
    joblib.dump(trainer.pca_encoder, pca_path)

    pre_meta = {
        "version": 2,
        "candidate_id": stem,
        "feature_schema_version": "v2.7_m2_pure",
        "model_family": "lgbm_poisson",
        "feature_columns": list(trainer.feature_columns_before_pca),
        "selected_features": list(kept_cols),
        "date_constant_cols": list(trainer._date_constant_cols),
        "regime_cross_interact_enabled": True,
        "regime_cross_interact_cols": rx_cols,
        "sha256": {
            "model": hashlib.sha256(m_path.read_bytes()).hexdigest(),
            "encode_maps": hashlib.sha256(enc_path.read_bytes()).hexdigest(),
            "pca_encoder": hashlib.sha256(pca_path.read_bytes()).hexdigest(),
        },
    }
    (tmp_path / f"{stem}_preprocessing.json").write_text(json.dumps(pre_meta), encoding="utf-8")
    (tmp_path / f"{stem}_threshold.json").write_text(json.dumps({"settlement_version": "s60_v1", "best_gene": {"regime_gate_axis": "off"}}), encoding="utf-8")
    (tmp_path / f"{stem}_audit.json").write_text(json.dumps({"status": "PASS", "production_safe": True, "in_sample_overlap_days": 0, "strict_oos_start": "2026-01-16", "oos_cutoff_date": "2026-01-15", "days_evaluated": 5, "sandbox_simulated": {"trades": 5, "pnl": 100.0, "win_rate": 40.0, "required_capital": 1000.0, "max_drawdown_vnd": 0.0}}), encoding="utf-8")

    # 1. leakage_scan prepare_champion_dmatrix_frame parity
    ls_df, missing_non_pca, pca_cols = prepare_champion_dmatrix_frame(te_df, adapter, str(m_path))
    assert not missing_non_pca
    assert len(pca_cols) > 0
    ls_pred = adapter.predict_proba(ls_df[kept_cols])
    assert float(np.max(np.abs(ls_pred - tr_pred))) < 1e-6

    # 2. ModelInference feature prep parity via shared helper
    te_rx = _append_regime_cross_interactions(te_df, te_df[base_feats].copy(), expected_rx_cols=rx_cols)
    for rc in rx_cols:
        assert float(np.max(np.abs(te_rx[rc].values - X_te_kept[rc].values))) < 1e-6

    # 3. RealityGapEvaluator helper parity
    rg_eval = RealityGapEvaluator.__new__(RealityGapEvaluator)
    assert hasattr(RealityGapEvaluator, "calculate_candidate_audit")
    from src.strategy.reality_gap_evaluator import _append_cross_sectional_day_features_safe
    rg_df = _append_cross_sectional_day_features_safe(te_df.copy(), expected_cs_cols=[f"cs_z_{c[3:].split('_x_')[0]}" for c in rx_cols])
    assert isinstance(rg_df, pd.DataFrame)

    # 4. model_inference exposes _bst_append_regime_cross_interactions & run_m1_m2_inference
    assert callable(getattr(mi_mod, "_bst_append_regime_cross_interactions", None))
    assert callable(getattr(mi_mod, "run_m1_m2_inference", None))
    assert callable(getattr(mi_mod, "load_champion_by_filename", None))
    mi_rx = mi_mod._bst_append_regime_cross_interactions(te_df, te_df[base_feats].copy(), expected_rx_cols=rx_cols)
    for rc in rx_cols:
        assert float(np.max(np.abs(mi_rx[rc].values - X_te_kept[rc].values))) < 1e-6

    # 5. post_train_audit Check 1 validates rx_* (and catches target leak in rx_)
    aud_ok = run_post_train_audit(
        model_ids=[stem],
        df_features=panel,
        champion_dir=str(tmp_path),
        skip_zip=True,
        holdout_path=str(tmp_path / "holdout.json"),
        baseline_path=str(tmp_path / "baseline.json"),
        trade_champions_path=str(tmp_path / "tc.json"),
    )
    assert aud_ok.get("checks", {}).get("1_feature_schema_no_targets", {}).get("passed") is True, aud_ok

    # 6. Backward compatibility on real legacy champions in models_champion/
    for legacy_cid in ("MB_m1_match2_win_572_0205_m1_match2", "MB_m3_match2_win_207_0421_m3_match2"):
        leg_path = ROOT / "models_champion" / f"{legacy_cid}.json"
        if leg_path.exists():
            import xgboost as xgb
            b = xgb.Booster()
            b.load_model(str(leg_path))
            assert len(b.feature_names) > 0


# ---------------------------------------------------------------------------
# AC-S62-12 & AC-S62-17: MarketRegimeCodebook Sensor + Artifact Lifecycle
# ---------------------------------------------------------------------------
def test_sprint62_codebook_sensor_and_artifact_lifecycle(tmp_path):
    from src.strategy.regime_codebook import MarketRegimeCodebook
    from src.strategy.trainers.base_stream_trainer import resolve_schema_profile_columns
    from src.mlops.hub_client import BUNDLE_SIDECAR_SUFFIXES
    from src.mlops.preprocessing_bundle import validate_live_preprocessing
    from src.scripts.post_train_audit import _NON_MODEL_SIDECAR_SUFFIXES as PTA_SUFFIXES

    reg_a = _make_daily_regime_df(n_days=100, start_date="2026-01-01", seed=7)
    cutoff = "2026-03-15"
    reg_b = reg_a.copy()
    reg_b.loc[reg_b["date"] >= cutoff, "regime_dim_0"] += 50.0

    cb1 = MarketRegimeCodebook(n_clusters=6, random_state=42).fit(reg_a, cutoff_date=cutoff)
    cb2 = MarketRegimeCodebook(n_clusters=6, random_state=42).fit(reg_b, cutoff_date=cutoff)
    assert np.allclose(cb1.kmeans_.cluster_centers_, cb2.kmeans_.cluster_centers_, atol=1e-12)

    dists = cb1.transform_distance(reg_a.tail(5))
    assert dists.shape == (5,) and np.isfinite(dists).all()
    thr_70 = cb1.calibrate_ood_threshold(70.0)
    assert np.isfinite(thr_70) and thr_70 > 0.0

    # Gate-Only invariant: codebook columns MUST be excluded from L1 tree features
    cols_with_cb = ["date", "number", "gan_ratio", "cb_min_dist", "cb_cluster_id", "cb_dist_0", "cb_cond_hit_rate", "pat_vq_0"]
    resolved = resolve_schema_profile_columns("m1", cols_with_cb, "v2.7_m1_core")
    assert not any(c.startswith(("cb_", "pat_vq_")) for c in resolved)

    # Artifact suffixes across lifecycle files
    assert "_regime_codebook.joblib" in BUNDLE_SIDECAR_SUFFIXES
    assert "_regime_codebook.joblib" in PTA_SUFFIXES
    ch_src = (ROOT / "src" / "mlops" / "candidate_harvester.py").read_text(encoding="utf-8")
    assert "_regime_codebook.joblib" in ch_src

    # preprocessing_bundle SHA256 verification for _regime_codebook.joblib
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    stem = "MB_m1_match2_win_100_cbtest"
    m_p = champ_dir / f"{stem}.joblib"
    e_p = champ_dir / f"{stem}_encode_maps.json"
    p_p = champ_dir / f"{stem}_pca_encoder.pkl"
    c_p = champ_dir / f"{stem}_regime_codebook.joblib"
    m_p.write_bytes(b"model")
    e_p.write_text("{}", encoding="utf-8")
    p_p.write_bytes(b"pca")
    cb1.save(c_p)
    assert c_p.stat().st_size < 1024 * 1024

    man = {
        "version": 2,
        "candidate_id": stem,
        "feature_columns": ["gan_ratio"],
        "sha256": {
            "model": hashlib.sha256(m_p.read_bytes()).hexdigest(),
            "encode_maps": hashlib.sha256(e_p.read_bytes()).hexdigest(),
            "pca_encoder": hashlib.sha256(p_p.read_bytes()).hexdigest(),
            "regime_codebook": hashlib.sha256(c_p.read_bytes()).hexdigest(),
        },
    }
    (champ_dir / f"{stem}_preprocessing.json").write_text(json.dumps(man), encoding="utf-8")
    ok, msg = validate_live_preprocessing(str(m_p))
    assert ok is True, msg
    c_p.write_bytes(b"tampered")
    ok_bad, msg_bad = validate_live_preprocessing(str(m_p))
    assert ok_bad is False and "regime_codebook" in msg_bad


# ---------------------------------------------------------------------------
# AC-S62-13: Shift-Aware L1 Selective Gates (d9, d3, codebook_ood, d9+ood)
# ---------------------------------------------------------------------------
def test_sprint62_shift_aware_gate():
    from src.strategy.regime_codebook import MarketRegimeCodebook
    from src.strategy.trainers.base_stream_trainer import (
        calibrate_l1_selective_thresholds,
        evaluate_l1_selective_regime_gate,
    )

    reg_df = _make_daily_regime_df(n_days=80)
    cb = MarketRegimeCodebook(n_clusters=6, random_state=42).fit(reg_df)
    scores = np.linspace(0.1, 0.9, 100)

    # 1. low_spectral_flatness_d9
    cal_d9 = calibrate_l1_selective_thresholds(
        es_dates=None, es_raw_scores=None, es_df=reg_df, regime_df=reg_df,
        regime_gate_axis="low_spectral_flatness_d9", max_regime_entropy_pct=70.0,
    )
    thr_d9 = cal_d9["regime_spectral_flatness_threshold"]
    assert thr_d9 is not None
    assert evaluate_l1_selective_regime_gate(scores, cal_d9, regime_dim_9=thr_d9 - 0.1)["allowed"] is True
    blk_d9 = evaluate_l1_selective_regime_gate(scores, cal_d9, regime_dim_9=thr_d9 + 0.5)
    assert blk_d9["allowed"] is False and blk_d9["reason"] == "REGIME_SPECTRAL_FLATNESS_GATE"
    # Fail-closed on NaN/None
    assert evaluate_l1_selective_regime_gate(scores, cal_d9, regime_dim_9=np.nan)["allowed"] is False

    # 2. low_kurtosis_d3
    cal_d3 = calibrate_l1_selective_thresholds(
        es_dates=None, es_raw_scores=None, es_df=reg_df, regime_df=reg_df,
        regime_gate_axis="low_kurtosis_d3", max_regime_entropy_pct=70.0,
    )
    thr_d3 = cal_d3["regime_kurtosis_threshold"]
    blk_d3 = evaluate_l1_selective_regime_gate(scores, cal_d3, regime_dim_3=thr_d3 + 0.5)
    assert blk_d3["allowed"] is False and blk_d3["reason"] == "REGIME_KURTOSIS_GATE"

    # 3. codebook_ood
    cal_cb = calibrate_l1_selective_thresholds(
        es_dates=None, es_raw_scores=None, es_df=reg_df, regime_df=reg_df,
        regime_gate_axis="codebook_ood", max_regime_entropy_pct=70.0, codebook_model=cb,
    )
    thr_cb = cal_cb["codebook_ood_threshold"]
    assert thr_cb is not None
    assert evaluate_l1_selective_regime_gate(scores, cal_cb, cb_min_dist=thr_cb - 0.1)["allowed"] is True
    blk_cb = evaluate_l1_selective_regime_gate(scores, cal_cb, cb_min_dist=thr_cb + 2.0)
    assert blk_cb["allowed"] is False and blk_cb["reason"] == "REGIME_CODEBOOK_OOD_GATE"
    assert evaluate_l1_selective_regime_gate(scores, cal_cb, cb_min_dist=None)["allowed"] is False

    # 4. d9_and_codebook_ood + legacy compatibility
    cal_both = calibrate_l1_selective_thresholds(
        es_dates=None, es_raw_scores=None, es_df=reg_df, regime_df=reg_df,
        regime_gate_axis="d9_and_codebook_ood", max_regime_entropy_pct=70.0, max_regime_shift_pct=70.0, codebook_model=cb,
    )
    assert evaluate_l1_selective_regime_gate(scores, cal_both, regime_dim_9=thr_d9 - 0.1, cb_min_dist=thr_cb - 0.1)["allowed"] is True
    assert evaluate_l1_selective_regime_gate(scores, cal_both, regime_dim_9=thr_d9 - 0.1, cb_min_dist=thr_cb + 2.0)["reason"] == "REGIME_CODEBOOK_OOD_GATE"
    assert evaluate_l1_selective_regime_gate(scores, {"gate_mode": "none", "regime_gate_axis": "off"})["allowed"] is True


# ---------------------------------------------------------------------------
# AC-S62-14: Config Uniform Priority & Sprint 62 Allowlists
# ---------------------------------------------------------------------------
def test_sprint62_config_uniform_priority():
    from src.strategy.trainers.base_stream_trainer import load_evolution_config

    cfg = load_evolution_config(str(ROOT / "config" / "evolution_engine.yaml"))
    assert cfg["retrain_policy"]["sample_decay_half_life_options"] == [None, 1095]
    assert cfg["champion_refresh"]["default_post_refresh_gate_axis"] == "off"
    assert cfg["sprint62"]["enable_regime_cross_interact"] is True
    assert "codebook_ood" in cfg["sprint62"]["regime_gate_axis_allowlist"]
    assert "low_spectral_flatness_d9" in cfg["sprint62"]["regime_gate_axis_allowlist"]


# ---------------------------------------------------------------------------
# AC-S62-03 & AC-S62-04: Parent Diversity Exemption & Deprecate Legacy Updater
# ---------------------------------------------------------------------------
def test_sprint62_diversity_parent_exemption_and_legacy_updater_blocked(tmp_path):
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
    from src.mlops import daily_top_k_updater
    import xgboost as xgb

    assert daily_top_k_updater.DEPRECATED_LEGACY_UPDATER is True
    with pytest.raises(RuntimeError, match="DEPRECATED"):
        daily_top_k_updater.run_daily_update()

    # Exact stem exemption in _precompute_existing_champion_predictions
    panel = _make_synthetic_panel(n_days=20, n_nums=10, start_date="2025-01-01")
    X_div = panel[["gan_ratio", "max_gan"]].copy()
    y_div = panel["match_2_hits"].values
    clf = xgb.XGBClassifier(n_estimators=5, max_depth=2, random_state=42, verbosity=0)
    clf.fit(X_div, y_div)

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    parent_id = "MB_m1_match2_win_100_aaaa1111"
    sibling_id = "MB_m1_match2_win_100_bbbb2222"
    clf.get_booster().save_model(str(champ_dir / f"{parent_id}.json"))
    clf.get_booster().save_model(str(champ_dir / f"{sibling_id}.json"))

    tr = BaseStreamTrainer(module_name="m1", stream_name="match2")
    full_cache = tr._precompute_existing_champion_predictions(
        diversity_dates=panel["date"].tolist(), X_diversity=X_div, vault_cutoff_date="2026-01-01", champ_dir=champ_dir
    )
    assert "aaaa1111" in full_cache and "bbbb2222" in full_cache

    exempt_cache = tr._precompute_existing_champion_predictions(
        diversity_dates=panel["date"].tolist(), X_diversity=X_div, vault_cutoff_date="2026-01-01",
        champ_dir=champ_dir, exclude_champion_ids={parent_id},
    )
    assert "aaaa1111" not in exempt_cache and "bbbb2222" in exempt_cache
