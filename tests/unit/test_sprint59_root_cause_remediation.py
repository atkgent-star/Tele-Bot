# -*- coding: utf-8 -*-
"""
Sprint 59 Root-Cause Remediation TDD & Regression Suite (T-59-11).
Covers Phase 1, Phase 2, Phase 2.5, and Phase 3 (T-59-01..T-59-18, E-59G, E-59H).
All tests run isolated in tmp_path / synthetic DataFrames / monkeypatch without mutating live state.
"""
from __future__ import annotations

import inspect
import json
import math
import pathlib
import sqlite3
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# 1. T-59-01: resolve_payout_mode precedence & get_payout_config (-k payout)
# ---------------------------------------------------------------------------
def test_payout_resolve_mode_precedence(tmp_path, monkeypatch):
    from src.strategy.evolutionary_gym import get_payout_config, resolve_payout_mode

    yaml_off = tmp_path / "evo_off.yaml"
    yaml_off.write_text('payout_mode: "offline"\n', encoding="utf-8")
    yaml_on = tmp_path / "evo_on.yaml"
    yaml_on.write_text('payout_mode: "online"\n', encoding="utf-8")
    yaml_empty = tmp_path / "evo_empty.yaml"
    yaml_empty.write_text("vault_days: 60\n", encoding="utf-8")

    monkeypatch.setenv("DINHSO_PAYOUT_MODE", "offline")
    assert resolve_payout_mode(explicit_mode="online", config_path=str(yaml_off)) == "online"

    monkeypatch.setenv("DINHSO_PAYOUT_MODE", "online")
    assert resolve_payout_mode(config_path=str(yaml_off)) == "online"

    monkeypatch.delenv("DINHSO_PAYOUT_MODE", raising=False)
    assert resolve_payout_mode(config_path=str(yaml_off)) == "offline"
    assert resolve_payout_mode(config_path=str(yaml_on)) == "online"
    assert resolve_payout_mode(config_path=str(yaml_empty)) == "offline"
    assert resolve_payout_mode(config_path=str(tmp_path / "missing.yaml")) == "offline"

    cfg_off = get_payout_config("MB", "offline")
    assert float(cfg_off["match2_cost"]) == 115.0
    assert float(cfg_off["match2_payout"]) == 400.0


# ---------------------------------------------------------------------------
# 2. T-59-02: Payout parity across trainers, portfolio_spec & grading (-k payout_parity)
# ---------------------------------------------------------------------------
def test_payout_parity_across_trainers_portfolio_grading(monkeypatch):
    from src.strategy import grading_engine
    from src.strategy.portfolio import portfolio_spec
    from src.strategy.trainers import base_stream_trainer, trainer_a_allocator, trainer_combo_meta

    monkeypatch.setenv("DINHSO_PAYOUT_MODE", "offline")
    assert portfolio_spec._resolve_match2_unit_payout() == (23000.0, 80000.0)
    gr_off = grading_engine.load_payout_config()
    assert float(gr_off["MB"]["match2_cost"]) == 115.0
    assert float(gr_off["MB"]["match2_payout"]) == 400.0

    monkeypatch.setenv("DINHSO_PAYOUT_MODE", "online")
    assert portfolio_spec._resolve_match2_unit_payout() == (27000.0, 99000.0)
    gr_on = grading_engine.load_payout_config()
    assert float(gr_on["MB"]["match2_cost"]) == 135.0
    assert float(gr_on["MB"]["match2_payout"]) == 495.0

    assert "resolve_payout_mode" in inspect.getsource(base_stream_trainer)
    assert "resolve_payout_mode" in inspect.getsource(trainer_combo_meta)
    assert "resolve_payout_mode" in inspect.getsource(trainer_a_allocator)


# ---------------------------------------------------------------------------
# 3. T-59-03: Single-stage match2 default & multi-hit relevance (-k single_stage)
# ---------------------------------------------------------------------------
def test_single_stage_hierarchical_off_and_relevance_labels(monkeypatch):
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
    from src.strategy.trainers.hierarchical_trainer import HierarchicalStreamTrainer

    monkeypatch.delenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", raising=False)
    tr_default = HierarchicalStreamTrainer(stream_name="match2", module_name="m1")
    assert tr_default.is_hierarchical is False

    monkeypatch.setenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", "1")
    tr_optin = HierarchicalStreamTrainer(stream_name="match2", module_name="m1")
    assert tr_optin.is_hierarchical is True

    bt_m2 = BaseStreamTrainer(stream_name="match2", module_name="m1")
    df_m2 = pd.DataFrame({"match_2_hits": [0, 1, 2, 3]})
    assert bt_m2._resolve_relevance_labels(df_m2, "match_2_hits", "rank_ndcg").tolist() == [0, 1, 2, 3]
    assert bt_m2._resolve_relevance_labels(df_m2, "match_2_hits", "rank_pairwise").tolist() == [0, 1, 2, 3]
    assert bt_m2._resolve_relevance_labels(df_m2, "match_2_hits", "binary").tolist() == [0, 1, 1, 1]

    bt_t2 = BaseStreamTrainer(stream_name="top2", module_name="m1")
    df_t2 = pd.DataFrame({"is_top_2": [0, 1, 2]})
    assert bt_t2._resolve_relevance_labels(df_t2, "is_top_2", "rank_ndcg").tolist() == [0, 1, 1]


# ---------------------------------------------------------------------------
# 4. T-59-04: VectorGeneEncoder StandardScaler + clip + legacy compat (-k pca)
# ---------------------------------------------------------------------------
def test_pca_standard_scaler_and_legacy_compat():
    from sklearn.preprocessing import StandardScaler
    from src.strategy.vector_gene_encoder import VectorGeneEncoder

    rng = np.random.default_rng(7)
    X = np.hstack([
        rng.normal(0.0, 1.0, size=(60, 6)),
        rng.normal(1000.0, 500.0, size=(60, 6)),
    ])
    X[0, 0] = 1e6  # Extreme outlier to exercise [-10, 10] clipping

    enc = VectorGeneEncoder(n_components=5)
    out_fit = enc.fit_transform(X)
    assert out_fit.shape == (60, 5)
    assert isinstance(enc.scaler, StandardScaler)
    assert np.all(np.isfinite(out_fit))

    scaled = np.clip(enc.scaler.transform(X), -10.0, 10.0)
    assert float(np.max(np.abs(scaled))) <= 10.0
    assert np.allclose(enc.pca.transform(scaled), out_fit, atol=1e-6)
    assert np.allclose(enc.transform(X[:15]), out_fit[:15], atol=1e-6)

    # Legacy .pkl bundle without scaler attribute
    enc_legacy = VectorGeneEncoder(n_components=5)
    enc_legacy.fit_transform(rng.normal(0.0, 1.0, size=(40, 8)))
    delattr(enc_legacy, "scaler")
    out_leg = enc_legacy.transform(rng.normal(0.0, 1.0, size=(10, 8)))
    assert out_leg.shape == (10, 5)
    assert np.all(np.isfinite(out_leg))


# ---------------------------------------------------------------------------
# 5. T-59-05: Feature hygiene (uniform weights, drop year, std<1e-12, date_constant) (-k hygiene)
# ---------------------------------------------------------------------------
def test_hygiene_uniform_weights_drop_year_and_date_constant():
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    tr = BaseStreamTrainer(stream_name="match2", module_name="m1")
    cols = [
        "date", "number", "year", "draw_year", "calendar_year",
        "gan_days", "freq_14", "m2_sig", "m3_sig", "match_2_hits",
    ]
    feats = tr.get_features(cols)
    for y_col in ("year", "draw_year", "calendar_year"):
        assert y_col not in feats
    assert "gan_days" in feats and "freq_14" in feats
    assert "m2_sig" not in feats and "m3_sig" not in feats

    for mod in ("m1", "m2", "m3"):
        tr_m = BaseStreamTrainer(stream_name="match2", module_name=mod)
        w = tr_m._compute_module_feature_weights(["gan_days", "m2_sig", "m3_sig", "other"])
        assert np.allclose(w, np.ones(4, dtype=float))

    X_train = pd.DataFrame({
        "col_zero": [5.0] * 6,
        "col_date_const": [1.0, 1.0, 2.0, 2.0, 3.0, 3.0],
        "col_normal": [0.1, 0.9, 0.2, 0.8, 0.3, 0.7],
    })
    dates_train = pd.Series(["2026-01-01", "2026-01-01", "2026-01-02", "2026-01-02", "2026-01-03", "2026-01-03"])
    hyg = tr._fit_feature_hygiene(X_train, dates_train=dates_train, enable_top_k=False)
    assert hyg["zero_var_cols"] == ["col_zero"]
    assert hyg["date_constant_cols"] == ["col_date_const"]
    assert "col_zero" not in hyg["selected_features"]
    assert "col_normal" in hyg["selected_features"]


# ---------------------------------------------------------------------------
# 6. T-59-06: Cross-sectional cs_z_* zero lookahead (-k cross_sectional)
# ---------------------------------------------------------------------------
def test_cross_sectional_day_features_zero_lookahead():
    from src.strategy.trainers.base_stream_trainer import _append_cross_sectional_day_features

    df = pd.DataFrame({
        "date": ["2026-01-01"] * 5 + ["2026-01-02"] * 5,
        "number": list(range(5)) + list(range(5)),
    })
    X = pd.DataFrame({
        "gan_days": [1.0, 2.0, 3.0, 4.0, 5.0, 10.0, 20.0, 30.0, 40.0, 50.0],
        "const_day": [7.0, 7.0, 7.0, 7.0, 7.0, 1.0, 2.0, 3.0, 4.0, 5.0],
    })
    out_orig = _append_cross_sectional_day_features(df, X, cols=["gan_days", "const_day"])
    assert "cs_z_gan_days" in out_orig.columns
    assert "cs_z_const_day" in out_orig.columns
    assert np.allclose(out_orig.loc[:4, "cs_z_const_day"].values, 0.0)

    X_mut = X.copy()
    X_mut.loc[5:, "gan_days"] = [999.0, -500.0, 1234.0, 0.0, 8888.0]
    out_mut = _append_cross_sectional_day_features(df, X_mut, cols=["gan_days", "const_day"])
    assert np.allclose(out_orig.loc[:4, "cs_z_gan_days"].values, out_mut.loc[:4, "cs_z_gan_days"].values, atol=0.0)


# ---------------------------------------------------------------------------
# 7. T-59-07: Leak-free Inner CV ES split & Match3 no cross-fold booster reuse (-k leak_free)
# ---------------------------------------------------------------------------
def test_leak_free_inner_cv_es_split_and_match3(monkeypatch):
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
    from src.strategy.trainers.trainer_match3 import TrainerMatch3

    rng = np.random.default_rng(17)
    dates = pd.date_range("2026-01-01", periods=65, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for d in dates:
        for n in range(10):
            f1 = float(rng.normal())
            rows.append({
                "date": d,
                "number": n,
                "gan_days": f1,
                "freq_14": float(rng.uniform(0, 1)),
                "match_2_hits": 1 if f1 > 1.0 else 0,
            })
    df_train = pd.DataFrame(rows)

    bt = BaseStreamTrainer(stream_name="match2", module_name="m1")
    bt._df_cache = df_train
    bt.get_features = lambda _cols: ["gan_days", "freq_14"]

    captured_splits = []
    orig_fit = bt._fit_and_predict_inner_fold

    def spy_fit(
        X_tr, y_tr, X_v, y_v, df_inner_tr, df_inner_val, val_kept_idx, tmp_params,
        sample_weight_train=None, X_es=None, y_es=None, df_inner_es=None, es_kept_idx=None,
    ):
        captured_splits.append({
            "df_inner_fit": df_inner_tr,
            "df_inner_val": df_inner_val,
            "df_inner_es": df_inner_es,
        })
        return orig_fit(
            X_tr, y_tr, X_v, y_v, df_inner_tr, df_inner_val, val_kept_idx, tmp_params,
            sample_weight_train=sample_weight_train, X_es=X_es, y_es=y_es,
            df_inner_es=df_inner_es, es_kept_idx=es_kept_idx,
        )

    monkeypatch.setattr(bt, "_fit_and_predict_inner_fold", spy_fit)
    bt._inner_cv(
        df_train,
        "match_2_hits",
        params={
            "max_depth": 2, "min_child_weight": 5, "lr": 0.05,
            "sub": 0.8, "col": 0.8, "lambda": 1.0, "thr_pct": 80,
            "objective_mode": "binary",
        },
        cost=115.0,
        win_payout=400.0,
        n_inner=2,
    )

    assert len(captured_splits) >= 1
    for sp in captured_splits:
        assert sp["df_inner_es"] is not None and len(sp["df_inner_es"]) > 0
        max_fit_d = str(sp["df_inner_fit"]["date"].max())
        min_es_d = str(sp["df_inner_es"]["date"].min())
        max_es_d = str(sp["df_inner_es"]["date"].max())
        min_val_d = str(sp["df_inner_val"]["date"].min())
        assert max_fit_d < min_es_d
        assert max_es_d < min_val_d

    # Verify TrainerMatch3 trains fresh per fold without xgb_model reuse
    m3_src = inspect.getsource(TrainerMatch3.train)
    assert "xgb_model" not in m3_src

    tr3 = TrainerMatch3(module_name="m1")
    tr3.get_hyperparams = lambda: {
        "n_estimators": 10, "max_depth": 2, "learning_rate": 0.05,
        "subsample": 0.8, "colsample_bytree": 0.8, "reg_lambda": 1.0, "reg_alpha": 0.1,
    }
    X_m3 = pd.DataFrame({"f1": rng.normal(size=120), "f2": rng.normal(size=120)})
    y_m3 = pd.Series(rng.poisson(0.2, size=120).astype(float))
    tr3.train(X_m3.iloc[:80], y_m3.iloc[:80], X_m3.iloc[80:], y_m3.iloc[80:], loop_id=0)
    first_model = tr3.model
    tr3.train(X_m3.iloc[:80], y_m3.iloc[:80], X_m3.iloc[80:], y_m3.iloc[80:], loop_id=1)
    assert tr3.model is not first_model
    assert tr3.model.get_booster().num_boosted_rounds() == 10


# ---------------------------------------------------------------------------
# 8. T-59-08: Selective abstention min_daily_z_margin & CPCV_VAULT_DAYS=60 (-k abstention)
# ---------------------------------------------------------------------------
def test_abstention_min_daily_z_margin_and_vault60():
    import yaml
    from src.strategy.trainers.base_stream_trainer import _select_daily_mask_by_thr_pct

    flat = np.full(100, 0.35)
    mask_flat, _ = _select_daily_mask_by_thr_pct(flat, 90, min_z_margin=0.0)
    assert not np.any(mask_flat)

    low_margin = np.linspace(0.10, 0.20, 100)
    mask_low, _ = _select_daily_mask_by_thr_pct(low_margin, 90, min_z_margin=2.0)
    assert not np.any(mask_low)

    high_margin = np.full(100, 0.10)
    high_margin[42] = 0.95
    mask_high, _ = _select_daily_mask_by_thr_pct(high_margin, 90, min_z_margin=2.0)
    assert bool(mask_high[42]) is True
    assert int(np.sum(mask_high)) >= 1

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert 'os.environ.get("CPCV_VAULT_DAYS", str(_yaml_vault_days or 60))' in bst_src
    evo_cfg = yaml.safe_load((ROOT / "config" / "evolution_engine.yaml").read_text(encoding="utf-8"))
    assert int(evo_cfg["vault_days"]) == 60


# ---------------------------------------------------------------------------
# 9. T-59-09 & T-59-10: CemeteryAwareSampler v2 & reset_ml_memory (-k cemetery)
# ---------------------------------------------------------------------------
def test_cemetery_v2_versioned_and_reset_ml_memory(tmp_path):
    from src.scripts.reset_ml_memory import reset_ml_memory
    from src.strategy.trainers.base_stream_trainer import CemeteryAwareSampler

    assert CemeteryAwareSampler.CURRENT_RULE_VERSION == "s62_v28_regime_cross_interact"

    cem_file = tmp_path / "cemetery.jsonl"
    records = [
        {"stream": "match2", "rule_version": "s42_legacy", "objective_mode": "binary", "params": {"max_depth": 5}},
        {"stream": "match2", "rule_version": CemeteryAwareSampler.CURRENT_RULE_VERSION, "objective_mode": "binary", "params": {"max_depth": 3}},
        {"stream": "match2", "rule_version": CemeteryAwareSampler.CURRENT_RULE_VERSION, "objective_mode": "rank_ndcg", "params": {"max_depth": 2}},
    ]
    cem_file.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    sampler = CemeteryAwareSampler(
        stream_name="match2",
        cemetery_file=str(cem_file),
        objective_mode="rank_ndcg",
    )
    assert sampler.distance_threshold == pytest.approx(0.05)
    assert len(sampler.dead_genes) == 1
    assert sampler.dead_genes[0]["max_depth"] == 2

    # Warm-start trial exemption
    trial_ws = MagicMock()
    trial_ws.user_attrs = {"warm_start": True}
    with patch("optuna.samplers.TPESampler.sample_relative", return_value={"max_depth": 2}) as mock_parent:
        res_ws = sampler.sample_relative(MagicMock(), trial_ws, {})
        assert res_ws == {"max_depth": 2}
        assert mock_parent.call_count == 1

    # reset_ml_memory preserves protected paths and archives/resets ML memory
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    opt_db = models_dir / "optuna_wfo_m1_match2.db"
    opt_db.write_bytes(b"sqlite-dummy-bytes")
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    protected_champ = champ_dir / "keep.json"
    protected_champ.write_text('{"keep": true}', encoding="utf-8")
    protected_db = tmp_path / "dinhso.db"
    protected_db.write_bytes(b"live-db")
    archive_root = tmp_path / "archives"

    dry_res = reset_ml_memory(
        dry_run=True,
        cemetery_path=str(cem_file),
        models_dir=str(models_dir),
        archive_root=str(archive_root),
    )
    assert dry_res["dry_run"] is True
    assert opt_db.exists()
    assert cem_file.stat().st_size > 0

    exec_res = reset_ml_memory(
        dry_run=False,
        cemetery_path=str(cem_file),
        models_dir=str(models_dir),
        archive_root=str(archive_root),
    )
    assert exec_res["cemetery_reset"] is True
    assert str(opt_db) in exec_res["deleted_dbs"]
    assert not opt_db.exists()
    assert cem_file.read_text(encoding="utf-8") == ""
    assert pathlib.Path(exec_res["manifest_path"]).exists()
    assert protected_champ.exists() and protected_db.exists()


# ---------------------------------------------------------------------------
# 10. T-59-13: Promotion gate ROI LCB, within-day perm test, recency (-k promotion_gate)
# ---------------------------------------------------------------------------
def test_promotion_gate_roi_lcb_p_perm_and_recency():
    from src.mlops.promotion_gate import CandidateBundleManifest, PromotionGate
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    bt = BaseStreamTrainer(stream_name="match2", module_name="m1")
    dates = pd.date_range("2023-01-01", periods=80, freq="D").strftime("%Y-%m-%d").tolist()
    daily_map = {d: {"bets": 2, "hits": 1} for d in dates}
    stats = bt._compute_stitched_roi_stats(daily_map, win_payout=400.0, cost=115.0, n_trials_eff=5)
    assert stats["n_active_days"] == 80
    assert stats["roi_lcb"] > 0.0
    assert stats["recent_regime_roi"] > 0.0

    # Within-day permutation p-value: strong signal vs noise
    sig_log = []
    noise_log = []
    for d in dates[:30]:
        for idx in range(20):
            is_alloc = idx < 2
            sig_log.append({"date": d, "allocated": is_alloc, "raw_hit_count": 2 if is_alloc else 0})
            noise_log.append({"date": d, "allocated": is_alloc, "raw_hit_count": 0 if is_alloc else 1})

    p_sig = bt._compute_within_day_permutation_pvalue(sig_log, daily_map, 400.0, 115.0, n_perm=200)
    p_noise = bt._compute_within_day_permutation_pvalue(noise_log, daily_map, 400.0, 115.0, n_perm=200)
    assert p_sig < 0.05
    assert p_noise > 0.50

    manifest = CandidateBundleManifest(
        candidate_id="MB_m1_match2_win_test_v27",
        stream="match2",
        region="MB",
        bundle_hash="abc123",
        files={"MB_m1_match2_win_test_v27.pkl": "abc", "MB_m1_match2_win_test_v27_threshold.json": "def"},
        weights_file="MB_m1_match2_win_test_v27.pkl",
        threshold_file="MB_m1_match2_win_test_v27_threshold.json",
        staged_at=datetime.now().isoformat(),
    )
    base_audit = {
        "candidate_id": "MB_m1_match2_win_test_v27",
        "bundle_hash": "abc123",
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500000.0,
        "as_of": datetime.now().strftime("%Y-%m-%d"),
    }

    good_thr = {
        "promotion_evidence": {
            "roi_lcb": 0.05,
            "p_perm": 0.01,
            "vault_power": True,
            "recent_regime_roi": 0.04,
        }
    }
    v_ok = PromotionGate.validate(
        manifest, base_audit, policy={"require_promotion_evidence": True}, threshold_data=good_thr
    )
    assert v_ok.eligible is True

    bad_thr = {
        "promotion_evidence": {
            "roi_lcb": -0.02,
            "p_perm": 0.25,
            "vault_power": True,
            "recent_regime_roi": -0.01,
        }
    }
    v_bad = PromotionGate.validate(
        manifest, base_audit, policy={"require_promotion_evidence": True}, threshold_data=bad_thr
    )
    assert v_bad.eligible is False and v_bad.status == "BLOCKED"


# ---------------------------------------------------------------------------
# 11. T-59-14: Live guard grandfathering, CUSUM/z_live, RealityGap (-k live_guard)
# ---------------------------------------------------------------------------
def test_live_guard_grandfathering_cusum_and_reality_gap():
    from src.pipeline.model_inference import _validate_champion_promotion_evidence
    from src.scripts.quarantine_failed_champions import compute_z_live, cusum_kill_switch
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    # CUSUM & z_live
    res_bad = cusum_kill_switch([-100.0] * 15, baseline_mean=0.0, k_slack=0.5, h_threshold=4.0)
    res_good = cusum_kill_switch([50.0] * 15, baseline_mean=0.0, k_slack=0.5, h_threshold=4.0)
    assert res_bad["triggered"] is True
    assert res_good["triggered"] is False
    assert compute_z_live([0] * 40, baseline_rate=0.305) < -2.0
    assert compute_z_live([1] * 20 + [0] * 20, baseline_rate=0.305) > 0.0

    # Grandfathering for the 3 active legacy champions vs fail-closed v2.7
    for leg_name in (
        "MB_m1_match2_win_572_0205_m1_match2",
        "MB_m3_match2_win_207_0421_m3_match2",
        "MB_m3_match2_win_215_0120_m3_match2",
    ):
        ok, reason = _validate_champion_promotion_evidence(
            f"models_champion/{leg_name}.json",
            {"legacy_grandfathered": True},
            {"feature_schema_version": "v2.6_causal"},
        )
        assert ok is True and reason == "legacy_grandfathered"

    ok_v27_missing, reason_missing = _validate_champion_promotion_evidence(
        "models_champion/MB_m1_match2_win_999_v27.json",
        {"legacy_grandfathered": True},
        {"feature_schema_version": "v2.7_domain_clean"},
    )
    assert ok_v27_missing is False
    assert reason_missing == "MISSING_PROMOTION_EVIDENCE"

    # RealityGapEvaluator handles cs_z_* and min_daily_z_margin
    class DummyCSBooster:
        feature_names = ["gan_days", "cs_z_gan_days"]

        def predict(self, dm):
            n_rows = dm.num_row() if hasattr(dm, "num_row") else len(dm)
            return np.linspace(0.51, 0.60, n_rows)

    df = pd.DataFrame({
        "date": ["2026-11-18"] * 100,
        "number": list(range(100)),
        "gan_days": np.linspace(0.0, 10.0, 100),
    })
    draws = [{"date": "2026-11-18", "numbers": ["99"], "special_2d": "99", "special_prize": "00099"}]
    ev = RealityGapEvaluator()
    # Flat-ish spread (0.51..0.60 -> z_margin ~ 1.72 < 2.0) must be blocked by min_daily_z_margin=2.0
    sim_blocked = ev._run_real_inference_backtest(
        DummyCSBooster(),
        df,
        draws,
        p_abs=0.50,
        cost=115.0,
        payout=400.0,
        stream="match2",
        gene_data={"best_gene": {"thr_pct": 90, "min_daily_z_margin": 2.0}},
        preprocessing_data={"feature_schema_version": "v2.7_domain_clean", "selected_features": ["gan_days", "cs_z_gan_days"]},
    )
    assert sim_blocked["trades"] == 0
    assert sim_blocked["z_margin_blocked_days"] == 1


# ---------------------------------------------------------------------------
# 12. T-59-15: B1 regime_state_latest, UnifiedDriftMonitor, Top2 SHADOW_SKIPPED (-k regime_drift)
# ---------------------------------------------------------------------------
def test_regime_drift_unified_monitor_b1_sync_and_throttle(tmp_path, monkeypatch):
    from src.scripts.run_b1_radar import _write_regime_state_latest
    from src.strategy.m1_match2_drift_sentinel import M1Match2DriftSentinel, UnifiedDriftMonitor
    from src.strategy.top2_sniper_drift_sentinel import Top2SniperDriftSentinel

    assert UnifiedDriftMonitor is M1Match2DriftSentinel

    latest_path = tmp_path / "cache" / "regime_state_latest.json"
    p1 = _write_regime_state_latest({"state": "CHAOS", "cluster": 2, "n_states": 4, "confidence": 0.8}, latest_path=str(latest_path))
    p2 = _write_regime_state_latest({"state": "CHAOS", "cluster": 2, "n_states": 4, "confidence": 0.9}, latest_path=str(latest_path))
    assert p1["chaos_consecutive_days"] == 1
    assert p2["chaos_consecutive_days"] == 2
    p3 = _write_regime_state_latest({"state": "NORMAL", "cluster": 0, "n_states": 4, "confidence": 0.9}, latest_path=str(latest_path))
    assert p3["chaos_consecutive_days"] == 0

    db_file = tmp_path / "dinhso.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "CREATE TABLE table_model_signals (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, region TEXT, model_name TEXT, predicted_numbers TEXT, confidence_score REAL, status TEXT, actual_pnl REAL)"
    )
    for i in range(40):
        conn.execute(
            "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) VALUES (?, 'MB', 'm1_match2', '[]', 0.4, 'LOSE', -23000.0)",
            (f"2026-10-{(i % 28) + 1:02d}",),
        )
    conn.commit()
    conn.close()

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir(exist_ok=True)
    monitor = M1Match2DriftSentinel()
    res_drift = monitor.check_all([], db_path=str(db_file), streams=["m1_match2"])
    assert res_drift["graduated_throttle"]["level"] == "RED"
    assert res_drift["graduated_throttle"]["multiplier"] == 0.0
    assert res_drift["n_samples"] == 40

    t2_sentinel = Top2SniperDriftSentinel()
    res_t2 = t2_sentinel.check_all([])
    assert res_t2["drift_status"] == "SHADOW_SKIPPED"


# ---------------------------------------------------------------------------
# 13. T-59-16: Periodic retrain 14d, Vault 60d, Time-Decay sample weights (-k periodic_retrain)
# ---------------------------------------------------------------------------
def test_periodic_retrain_vault60_and_time_decay(tmp_path):
    from src.data.vault_rotator import MonthlyVaultRotator
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    manifest_path = tmp_path / "partition_manifest.json"
    manifest_path.write_text(
        json.dumps({"metadata": {"vault_days": 60}, "train_blocks": [], "holdout_blocks": [], "vault_holdout_blocks": [], "blocks_definition": {}}),
        encoding="utf-8",
    )
    rotator = MonthlyVaultRotator(manifest_path=manifest_path)
    new_manifest = rotator.shift_manifest_window(new_end_date="2026-09-15")
    assert new_manifest["metadata"]["vault_days"] == 60

    bt = BaseStreamTrainer(stream_name="match2", module_name="m1")
    df_td = pd.DataFrame({
        "date": ["2025-01-01", "2026-01-01"],
        "number": [1, 2],
    })
    w_decay = bt._compute_causal_sample_weights(df_td, df_td[["number"]], sample_decay_half_life_days=365)
    assert w_decay is not None
    assert float(w_decay[1]) == pytest.approx(1.0, abs=1e-6)
    assert float(w_decay[0]) == pytest.approx(0.5, abs=1e-4)

    w_uniform = bt._compute_causal_sample_weights(df_td, df_td[["number"]], sample_decay_half_life_days=None)
    assert np.allclose(w_uniform, [1.0, 1.0])

    at_cfg = json.loads((ROOT / "autotrain_config.json").read_text(encoding="utf-8"))
    ct = at_cfg["cloud_train"]
    assert ct["cadence_days"] == 14
    assert ct["drift_triggered"] is True
    assert ct["drift_cooldown_days"] == 7
    assert ct["selected_models"] == ["m1_match2", "m2_match2", "m3_match2"]


# ---------------------------------------------------------------------------
# 14. T-59-17: A_Allocator LOSE DD, B2_Calibrator NO_TRADE & dynamic weight, PA3, PortfolioExecutor (-k portfolio_live_safety)
# ---------------------------------------------------------------------------
def test_portfolio_live_safety_allocator_b2_pa3_executor(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.data.database import Base, ModelSignal
    from src.strategy.a_allocator import A_Allocator
    import src.strategy.b2_calibrator as b2_mod
    from src.strategy.b2_calibrator import B2_Calibrator
    from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
    from src.strategy.portfolio.portfolio_spec import pa_current

    # 1. A_Allocator._compute_recent_drawdown_pct detects 'LOSE' rows
    db_file = tmp_path / "dinhso.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "CREATE TABLE table_model_signals (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, region TEXT, model_name TEXT, predicted_numbers TEXT, confidence_score REAL, status TEXT, actual_pnl REAL)"
    )
    conn.execute(
        "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) VALUES ('2026-11-20', 'MB', 'a_allocator', '[]', 0.5, 'LOSE', -2000000.0)"
    )
    conn.commit()
    conn.close()

    monkeypatch.setenv("A_ALLOCATOR_CACHE_FILE", str(tmp_path / "a_alloc_cache.json"))
    alloc = A_Allocator(region="MB", mode="offline", bankroll_vnd=10_000_000.0)
    assert alloc._compute_recent_drawdown_pct(db_path=str(db_file)) == pytest.approx(0.20, abs=1e-4)

    # 2. B2_Calibrator ignores NO_TRADE and reads dynamic calibration_weight
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    sess = TestSession()
    for i in range(110):
        sess.add(ModelSignal(
            date=datetime.now().strftime("%Y-%m-%d"),
            region="MB",
            model_name="m1_match2",
            predicted_numbers="[]",
            confidence_score=0.5,
            status="NO_TRADE",
        ))
    sess.commit()
    sess.close()

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "models_champion" / "custom_m1_match2_threshold.json").write_text(
        json.dumps({"calibration_weight": 2.75}), encoding="utf-8"
    )
    monkeypatch.setattr(b2_mod, "SessionLocal", TestSession)
    b2 = B2_Calibrator(cache_path=str(tmp_path / "sys.json"))
    b2.fit()
    assert b2.calibrators == {}
    assert b2.method_used == "platt_unweighting"
    assert b2._resolve_weight("custom_m1_match2") == pytest.approx(2.75)

    # 3. pa_current boosts M1 ∩ M3 when m3_match2 is LIVE
    def getter(role, k):
        data = {
            "m1_match2": ["12", "34", "56"],
            "m2_match2": ["99"],
            "m3_match2": ["34", "78"],
        }
        return data.get(role, [])[:k]

    modes_pa3 = {
        "m1_match2": "LIVE",
        "m2_match2": "SHADOW",
        "m3_match2": "LIVE",
        "m1_combo2": "SHADOW",
        "m2_combo2": "SHADOW",
        "m3_combo2": "SHADOW",
        "m4_top2": "SHADOW",
    }
    res_pa3 = pa_current(getter, modes_pa3, stake_table={"combo2_stake_vnd": 0.0})
    m2_alloc = res_pa3["M1 Components + Giao Thoa M2 -> Match2"]["match2"]
    assert m2_alloc["34"] == 10  # 5 from M1 + 5 boost from M1 ∩ M3
    assert m2_alloc["12"] == 5

    # 4. PortfolioExecutor: UPSTREAM_L1_LOW_CONVICTION, DRIFT_THROTTLE_RED, Throttle-at-1HD on YELLOW
    (tmp_path / "config").mkdir()
    (tmp_path / "cache" / "portfolio").mkdir(parents=True)
    (tmp_path / "models_champion" / "cand_m1_ok_audit.json").write_text(json.dumps({"production_safe": True}), encoding="utf-8")
    (tmp_path / "models_champion" / "cand_m3_ok_audit.json").write_text(json.dumps({"production_safe": True}), encoding="utf-8")
    (tmp_path / "models_champion" / "PF_MB_pa3_portfolio.json").write_text(
        json.dumps({
            "portfolio_id": "PF_MB_pa3",
            "portfolio_name": "PA3 Recovery",
            "components": {
                "m1_match2": {"candidate_id": "cand_m1_ok", "required_mode": "LIVE"},
                "m3_match2": {"candidate_id": "cand_m3_ok", "required_mode": "LIVE"},
            },
            "stake_table": {"combo2_stake_vnd": 0.0, "match2_contracts_cap": 1},
        }),
        encoding="utf-8",
    )

    ex = PortfolioExecutor(root_dir=tmp_path, db_path="dinhso.db")
    # 4a. Empty L1 -> NO_TRADE (UPSTREAM_L1_LOW_CONVICTION)
    res_empty = ex.execute_inference("PF_MB_pa3", "2026-11-21")
    assert res_empty["status"] == "NO_TRADE"
    assert res_empty["reason"] == "UPSTREAM_L1_LOW_CONVICTION"

    # 4b. RED drift throttle -> DRIFT_THROTTLE_RED
    (tmp_path / "cache" / "m1_match2_drift_report.json").write_text(
        json.dumps({"drift_status": "RED", "z_live": -2.5, "n_samples": 40}), encoding="utf-8"
    )
    res_red = ex.execute_inference("PF_MB_pa3", "2026-11-21")
    assert res_red["status"] == "NO_TRADE"
    assert res_red["reason"] == "DRIFT_THROTTLE_RED"

    # 4c. YELLOW drift throttle with cap=1 -> Throttle-at-1HD keeps 1 contract on M1 ∩ M3 ("34")
    (tmp_path / "cache" / "m1_match2_drift_report.json").write_text(
        json.dumps({"drift_status": "YELLOW", "z_live": -1.3, "n_samples": 40}), encoding="utf-8"
    )
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status) VALUES ('2026-11-21', 'MB', 'm1_match2', ?, 0.65, 'PENDING')",
        (json.dumps(["12", "34", "56"]),),
    )
    conn.execute(
        "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status) VALUES ('2026-11-21', 'MB', 'm3_match2', ?, 0.60, 'PENDING')",
        (json.dumps(["34", "78"]),),
    )
    conn.commit()
    conn.close()

    res_yellow = ex.execute_inference("PF_MB_pa3", "2026-11-21")
    assert res_yellow["status"] == "TRADE"
    m2_orders = res_yellow["targets"]["match2"]["orders"]
    assert len(m2_orders) == 1
    assert m2_orders[0]["number"] == "34"
    assert m2_orders[0]["contracts"] == 1


# ---------------------------------------------------------------------------
# 15. T-59-18: 3-tier observability (API telemetry, Telegram, UI) (-k observability)
# ---------------------------------------------------------------------------
def test_observability_3tier_api_ui_telegram(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src import dinhso_engine
    from src.data.database import Base, ModelSignal
    import src.pipeline.notifications as notif_mod

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DINHSO_PAYOUT_MODE", raising=False)
    (tmp_path / "config").mkdir()
    (tmp_path / "cache").mkdir()
    (tmp_path / "config" / "evolution_engine.yaml").write_text(
        "payout_mode: offline\n"
        "retrain_policy:\n  cadence_days: 14\n  drift_triggered: true\n  drift_cooldown_days: 7\n  vault_rotation_days: 60\n"
        "portfolio_execution:\n  primary_vehicle: PF_MB_pa3\n",
        encoding="utf-8",
    )
    (tmp_path / "cache" / "m1_match2_drift_report.json").write_text(
        json.dumps({
            "drift_status": "YELLOW",
            "n_samples": 35,
            "z_live": -1.4,
            "graduated_throttle": {"level": "YELLOW", "multiplier": 0.5, "retrain_recommended": True, "reason": "z_live < -1.0"},
        }),
        encoding="utf-8",
    )
    (tmp_path / "cache" / "regime_state_latest.json").write_text(
        json.dumps({"regime_state": "STABLE", "chaos_consecutive_days": 0}),
        encoding="utf-8",
    )

    tel = dinhso_engine._load_v53_live_telemetry()
    assert tel["payout_mode"] == "offline"
    assert tel["primary_vehicle"] == "PF_MB_pa3"
    assert tel["retrain_policy"]["cadence_days"] == 14
    assert tel["graduated_throttle"]["level"] == "YELLOW"
    assert tel["unified_drift"]["drift_status"] == "YELLOW"

    # Telegram notifications formatting with graduated_throttle, OFFLINE, PF_MB_pa3
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    sess = TestSession()
    sess.add(ModelSignal(
        date="2026-11-22",
        region="MB",
        model_name="PF_MB_pa3",
        predicted_numbers=json.dumps({"targets": {"match2": {"orders": [{"number": "34", "contracts": 1, "cost_vnd": 23000.0}]}}}),
        confidence_score=0.65,
        status="PENDING",
    ))
    sess.commit()
    sess.close()

    sent_messages = []

    class FakeRepo:
        def _get_session(self):
            return TestSession()

        def freeze_day_and_enqueue(self, **kwargs):
            snap = kwargs.get("payload_snapshot") or {}
            if "report" in snap:
                sent_messages.append(snap["report"])
            return {"outbox_id": "outbox_test_1"}

        def mark_outbox_sending(self, _oid):
            return True

        def mark_outbox_sent(self, _oid):
            return True

        def mark_outbox_failed(self, _oid, **_kw):
            return True

    monkeypatch.setattr("src.data.database.SessionLocal", TestSession)
    with patch("src.mlops.live_publication.LivePublicationRepository", return_value=FakeRepo()), \
         patch("src.mlops.model_registry.ModelRegistry") as mock_reg_cls, \
         patch.object(notif_mod.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")):
        mock_reg = MagicMock()
        mock_reg.get_best_model_path.return_value = None
        mock_reg_cls.return_value = mock_reg
        notif_mod.send_formatted_telegram_report({}, None, "2026-11-22", force=True)

    assert len(sent_messages) == 1
    msg = sent_messages[0]
    assert "OFFLINE" in msg
    assert "0.5x" in msg
    assert "PF_MB_pa3" in msg

    # Verify UI JSX components contain Sprint 59 v5.3 observability patterns
    overview_src = (ROOT / "src" / "frontend_app" / "src" / "components" / "Overview.jsx").read_text(encoding="utf-8")
    for pat in ("graduated_throttle", "unified_drift", "payout_mode", "primary_vehicle"):
        assert pat in overview_src

    autotrain_src = (ROOT / "src" / "frontend_app" / "src" / "components" / "AutoTrainManager.jsx").read_text(encoding="utf-8")
    for pat in ("cadence_days", "drift_triggered", "drift_cooldown_days"):
        assert pat in autotrain_src


# ---------------------------------------------------------------------------
# 16. Smoke Hotfix Guard: AST + Runtime execution of Outer/Promotion Gate (-k outer_gate_no_unbound)
# ---------------------------------------------------------------------------
def test_run_infinite_loop_outer_gate_no_unbound_locals(tmp_path, monkeypatch):
    import ast
    import shutil
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    # Part A: Static AST check on BaseStreamTrainer.run_infinite_loop
    trainer_path = ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py"
    src_text = trainer_path.read_text(encoding="utf-8")
    tree = ast.parse(src_text, filename=str(trainer_path))

    run_fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "run_infinite_loop"
    )
    assigned_first = {}
    used_first = {}
    for arg in (run_fn.args.posonlyargs + run_fn.args.args + run_fn.args.kwonlyargs):
        assigned_first[arg.arg] = run_fn.lineno

    local_math_imports = []

    def _walk_scope(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            if node is not run_fn:
                if hasattr(node, "name"):
                    assigned_first.setdefault(node.name, node.lineno)
                return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            for idx, gen in enumerate(node.generators):
                if idx == 0:
                    _walk_scope(gen.iter)
            return
        if isinstance(node, ast.ExceptHandler) and node.name:
            assigned_first.setdefault(node.name, node.lineno)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                nm = alias.asname or alias.name.split(".")[0]
                assigned_first.setdefault(nm, node.lineno)
                if nm == "math":
                    local_math_imports.append(node.lineno)
            return
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                if node.id not in assigned_first or node.lineno < assigned_first[node.id]:
                    assigned_first[node.id] = node.lineno
            elif isinstance(node.ctx, ast.Load):
                if node.id not in used_first or node.lineno < used_first[node.id]:
                    used_first[node.id] = node.lineno
        for child in ast.iter_child_nodes(node):
            _walk_scope(child)

    _walk_scope(run_fn)
    assert not local_math_imports, f"Unexpected local 'import math' shadowing module math at lines: {local_math_imports}"
    unbound_risks = [
        (var, uline, assigned_first[var])
        for var, uline in sorted(used_first.items(), key=lambda x: x[1])
        if var in assigned_first and uline < assigned_first[var]
    ]
    assert not unbound_risks, f"Potential use-before-assign in run_infinite_loop: {unbound_risks}"

    # Part B: Runtime execution through Two-Tier Outer Gate & Selection-Bias Promotion Gate
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "cache" / "models").mkdir(parents=True, exist_ok=True)
    (tmp_path / "models").mkdir(parents=True, exist_ok=True)
    (tmp_path / "models_champion").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "config" / "evolution_engine.yaml", tmp_path / "config" / "evolution_engine.yaml")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DISABLE_POST_PROMOTE_HOOK", "1")
    monkeypatch.setenv("CPCV_VAULT_DAYS", "60")
    monkeypatch.setenv("EMBARGO_DAYS", "30")
    monkeypatch.setenv("HUB_RUN_SEED", "42")

    n_days = 1250
    dates = pd.date_range("2023-01-01", periods=n_days, freq="D").strftime("%Y-%m-%d")
    rows = []
    for d_idx, d_str in enumerate(dates):
        for num in range(10):
            # Alternating win/loss pattern so std(daily_rois) > 0 triggers math.sqrt(_n_vault_pow)
            is_hit = 1 if (num == 9 and d_idx % 2 == 0) else 0
            rows.append({
                "date": d_str,
                "number": num,
                "f1": float(num) / 9.0,
                "f2": float((d_idx + num) % 7) / 6.0,
                "match_2_hits": is_hit,
            })
    df_synth = pd.DataFrame(rows)

    class _DummyBooster:
        def save_model(self, path):
            pathlib.Path(path).write_text("{}", encoding="utf-8")

    class _DummyModel:
        def get_booster(self):
            return _DummyBooster()

    trainer = BaseStreamTrainer(stream_name="match2", module_name="m1")
    saved_gate_metrics = []
    monkeypatch.setattr(trainer, "_get_dataframe", lambda: df_synth)
    monkeypatch.setattr(trainer, "get_features", lambda cols: ["f1", "f2"])
    monkeypatch.setattr(
        trainer,
        "prepare_data",
        lambda df, target_col, fit_encoders=True: (
            df[["f1", "f2"]].copy(),
            (df[target_col] > 0).astype(int),
        ),
    )
    monkeypatch.setattr(
        trainer,
        "prepare_data_with_index",
        lambda df, target_col, fit_encoders=False: (
            df[["f1", "f2"]].copy(),
            df[target_col].copy(),
            list(df.index),
        ),
    )
    monkeypatch.setattr(
        trainer,
        "_inner_cv",
        lambda *args, **kwargs: [{"net_pnl": 50000.0, "kelly_pnl": 50000.0, "fitness": 1.0, "win_rate": 0.5}] * 3,
    )
    monkeypatch.setattr(
        trainer,
        "train",
        lambda X_tr, y_tr, X_val, y_val, loop_id=None, sample_weight_train=None: setattr(trainer, "model", _DummyModel()),
    )
    monkeypatch.setattr(
        trainer,
        "predict_proba",
        lambda X: np.clip(0.2 + 0.6 * X["f1"].to_numpy(dtype=np.float64), 0.01, 0.99),
    )
    trainer.predict_proba_safe = trainer.predict_proba
    monkeypatch.setattr(
        trainer,
        "_save_swarm_champion_with_audit",
        lambda oos_pnl, oos_log, gene, df_full, n_folds, schema_hash, gene_hash, gate_metrics=None: (
            saved_gate_metrics.append(gate_metrics) or ("models_champion/dummy.json", "abc12345")
        ),
    )

    trainer.run_infinite_loop(
        loops=1,
        time_budget_seconds=0,
        enable_post_promote=False,
        cpcv_folds=3,
        max_trials_per_fold=1,
        swarm_top_k=1,
        fold_strategy="forward",
    )

    # Either promoted (with valid promotion_evidence) or cleanly rejected to cemetery without UnboundLocalError
    assert saved_gate_metrics or (tmp_path / "cache" / "evolution_cemetery.jsonl").exists()
    if saved_gate_metrics:
        ev = saved_gate_metrics[0]["promotion_evidence"]
        assert 0.0 <= float(ev["vault_power"]) <= 1.0


# ---------------------------------------------------------------------------
# 17. QA Pro Stability Guards: AST-isolated scheduler, 60d manifest, 1-row exporter, PCA mock, entropy (-k qa_pro_fixes)
# ---------------------------------------------------------------------------
def test_qa_pro_fixes_scheduler_manifest_exporter_pca_and_entropy(tmp_path, monkeypatch):
    import ast
    from datetime import datetime as real_datetime
    from src.data.data_loader import get_vault_cutoff_date
    from src.strategy.combo_score_exporter import ComboScoreExporter
    from src.strategy.a_allocator import A_Allocator

    # 1. _check_cloud_train_schedule works in AST-isolated namespace without module globals
    src_engine = (ROOT / "src" / "dinhso_engine.py").read_text(encoding="utf-8")
    tree = ast.parse(src_engine)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_check_cloud_train_schedule")
    ns = {
        "datetime": real_datetime,
        "LAST_CLOUD_TRAIN_DATE": None,
        "CLOUD_DISPATCH_IN_PROGRESS": False,
        "CLOUD_STATE_FILE": str(tmp_path / "cloud_job_state.json"),
        "_threading": SimpleNamespace(Thread=lambda *a, **kw: SimpleNamespace(start=lambda: None)),
        "logger": SimpleNamespace(info=lambda *a: None, warning=lambda *a: None, error=lambda *a: None),
    }
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "dinhso_engine.py", "exec"), ns)
    ns["_check_cloud_train_schedule"]({"cloud_train": {"enabled": True, "schedule_time": "23:59", "max_hours": 1}})

    # 2. partition_manifest.json synchronized to vault_days=60 and valid get_vault_cutoff_date()
    manifest = json.loads((ROOT / "src" / "data" / "partition_manifest.json").read_text(encoding="utf-8"))
    assert manifest["metadata"]["vault_days"] == 60
    assert manifest["metadata"]["vault_blocks_count"] == 2
    assert get_vault_cutoff_date() == manifest["blocks_definition"][str(manifest["vault_holdout_blocks"][0])]["start"]

    # 3. Single-row ComboScoreExporter prediction is not dropped as collapsed variance
    exporter = ComboScoreExporter(region="MB")
    exporter.cache_dir = str(tmp_path)
    df_one = pd.DataFrame({"date": ["2026-11-24"], "number": [15], "feat_num_1": [0.5]})
    mock_booster = MagicMock()
    mock_booster.feature_names = ["feat_num_1"]
    mock_booster.predict.return_value = [0.42]
    model_file = tmp_path / "MB_m2_combo2_win_100.json"
    with patch("xgboost.Booster", return_value=mock_booster), \
         patch("xgboost.DMatrix"), \
         patch.object(exporter, "_find_base_models", return_value=[str(model_file)]), \
         patch.object(exporter.fe, "build_dataset", return_value=df_one):
        scores = exporter.export_historical_scores("2026-11-24")
        assert not scores.empty and float(scores["score_m2_combo2"].iloc[0]) == pytest.approx(0.42)

    # 4. A_Allocator single-stream early NO_TRADE preserves mathematical entropy_score (~6.6438)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache").mkdir(exist_ok=True)
    alloc = A_Allocator(region="MB")
    alloc.using_default_policy = True
    res_single = alloc.allocate(model_predictions={"m1_match2": np.full(100, 0.27)}, date="1999-01-01")
    assert res_single["stance"]["mode"] == "NO_TRADE"
    assert 6.50 <= float(res_single["entropy_score"]) <= 6.70
