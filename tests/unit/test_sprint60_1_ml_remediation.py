# -*- coding: utf-8 -*-
"""
Sprint 60.1 ML Deep Remediation TDD Suite.
Covers:
  - Package 1: L1 Regime Gate physical axis fix (d0/d1/d7), full-train causal calibration, 3-tier parity (Train/Sandbox/Live)
  - Package 2: Inner-CV small-sample trap guard, reward-hacking lock, non-linear match2 thr_pct, Inner-CV prep cache, ES=40
  - Package 3: Effective trials M_eff, Bailey-LdP DSR sr_trials_std, un-short-circuited p_perm, Multi-Seed stability gate
  - Package 4: YAML zero-hardcode config contract
"""
from __future__ import annotations

import inspect
import json
import math
import pathlib
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Package 1: L1 Regime Gate Physical Axis & Full-Train Causal Calibration
# ---------------------------------------------------------------------------
def test_s60_1_calibrate_uses_full_regime_df_instead_of_short_es_df():
    from src.strategy.trainers.base_stream_trainer import calibrate_l1_selective_thresholds

    # 300 days of stationary train regime history vs a biased 30-day ES tail spike
    n_train = 300
    train_dates = pd.date_range("2024-01-01", periods=n_train, freq="D").strftime("%Y-%m-%d")
    rng = np.random.default_rng(42)
    train_df = pd.DataFrame({
        "date": train_dates,
        "regime_dim_0": np.linspace(0.0020, 0.0035, n_train),
        "regime_dim_1": np.linspace(0.9800, 0.9900, n_train),
        "regime_dim_7": np.linspace(2.0500, 2.1000, n_train),
    })
    # ES tail has extreme high values only (last 30 days)
    es_df = train_df.iloc[-30:].copy()
    es_scores = rng.uniform(0.1, 0.9, size=len(es_df))

    thrs = calibrate_l1_selective_thresholds(
        es_dates=es_df["date"].values,
        es_raw_scores=es_scores,
        es_df=es_df,
        regime_df=train_df,
        regime_gate_axis="low_entropy_d1_and_low_drift_d7",
        select_top_day_pct=50,
        max_regime_entropy_pct=30,
        max_regime_shift_pct=70,
    )
    assert thrs["regime_gate_axis"] == "low_entropy_d1_and_low_drift_d7"
    # Percentile must come from 300-day train_df (~0.9830), NOT 30-day es_df (~0.9893)
    expected_d1_q30 = float(np.percentile(train_df["regime_dim_1"].values, 30))
    expected_d7_q70 = float(np.percentile(train_df["regime_dim_7"].values, 70))
    assert thrs["regime_entropy_threshold"] == pytest.approx(expected_d1_q30, abs=1e-6)
    assert thrs["regime_shift_threshold"] == pytest.approx(expected_d7_q70, abs=1e-6)


def test_s60_1_regime_gate_axes_prevent_neg_corr_collapse_and_support_d7():
    from src.strategy.trainers.base_stream_trainer import (
        calibrate_l1_selective_thresholds,
        evaluate_l1_selective_regime_gate,
    )

    scores = np.zeros(100, dtype=np.float64)
    scores[7] = 0.85
    scores[19] = 0.55

    # 1. axis="off" never blocks on regime even if thresholds exist
    res_off = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg={
            "gate_mode": "none",
            "regime_gate_axis": "off",
            "regime_entropy_threshold": 0.001,
            "regime_shift_threshold": 0.001,
        },
        regime_dim_0=9.9,
        regime_dim_1=9.9,
        regime_dim_7=9.9,
    )
    assert res_off["allowed"] is True

    # 2. axis="low_w1_d0" checks ONLY regime_dim_0 (ignores regime_dim_1)
    res_w1_pass = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg={
            "gate_mode": "none",
            "regime_gate_axis": "low_w1_d0",
            "regime_entropy_threshold": 0.0028,
            "regime_shift_threshold": 0.9850,  # must be ignored
        },
        regime_dim_0=0.0025,
        regime_dim_1=0.9999,
    )
    assert res_w1_pass["allowed"] is True

    res_w1_block = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg={
            "gate_mode": "none",
            "regime_gate_axis": "low_w1_d0",
            "regime_entropy_threshold": 0.0028,
        },
        regime_dim_0=0.0031,
        regime_dim_1=0.9800,
    )
    assert res_w1_block["allowed"] is False
    assert res_w1_block["reason"] == "REGIME_ENTROPY_GATE"

    # 3. axis="low_entropy_d1" checks ONLY regime_dim_1 (true Shannon Entropy H)
    res_h_pass = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg={
            "gate_mode": "none",
            "regime_gate_axis": "low_entropy_d1",
            "regime_entropy_threshold": 0.9860,
        },
        regime_dim_0=0.9999,  # ignored
        regime_dim_1=0.9840,
    )
    assert res_h_pass["allowed"] is True

    res_h_block = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg={
            "gate_mode": "none",
            "regime_gate_axis": "low_entropy_d1",
            "regime_entropy_threshold": 0.9860,
        },
        regime_dim_0=0.0001,
        regime_dim_1=0.9890,
    )
    assert res_h_block["allowed"] is False
    assert res_h_block["reason"] == "REGIME_ENTROPY_GATE"

    # 4. axis="low_entropy_d1_and_low_drift_d7" checks d1 and d7
    res_d7_block = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg={
            "gate_mode": "none",
            "regime_gate_axis": "low_entropy_d1_and_low_drift_d7",
            "regime_entropy_threshold": 0.9860,
            "regime_shift_threshold": 2.0800,
        },
        regime_dim_0=0.0025,
        regime_dim_1=0.9840,
        regime_dim_7=2.0950,
    )
    assert res_d7_block["allowed"] is False
    assert res_d7_block["reason"] == "REGIME_SHIFT_GATE"

    # Verify calibration for low_w1_d0 and low_entropy_d1 sets shift threshold to None
    df_syn = pd.DataFrame({
        "date": [f"2025-01-{i+1:02d}" for i in range(20)],
        "regime_dim_0": np.linspace(0.002, 0.004, 20),
        "regime_dim_1": np.linspace(0.980, 0.990, 20),
        "regime_dim_7": np.linspace(2.05, 2.10, 20),
    })
    th_w1 = calibrate_l1_selective_thresholds(
        [], [], regime_df=df_syn, regime_gate_axis="low_w1_d0", max_regime_entropy_pct=30, max_regime_shift_pct=70
    )
    assert th_w1["regime_entropy_threshold"] is not None
    assert th_w1["regime_shift_threshold"] is None

    th_off = calibrate_l1_selective_thresholds(
        [], [], regime_df=df_syn, regime_gate_axis="off", max_regime_entropy_pct=30, max_regime_shift_pct=70
    )
    assert th_off["regime_entropy_threshold"] is None
    assert th_off["regime_shift_threshold"] is None


def test_s60_1_three_tier_parity_wires_regime_gate_axis_and_dim7():
    # Verify trainer, reality_gap_evaluator, and model_inference all propagate regime_gate_axis & regime_dim_7
    base_src = (ROOT / "src/strategy/trainers/base_stream_trainer.py").read_text(encoding="utf-8")
    rge_src = (ROOT / "src/strategy/reality_gap_evaluator.py").read_text(encoding="utf-8")
    inf_src = (ROOT / "src/pipeline/model_inference.py").read_text(encoding="utf-8")

    for src_text in (base_src, rge_src, inf_src):
        assert "regime_gate_axis" in src_text
        assert "regime_dim_7" in src_text


# ---------------------------------------------------------------------------
# Package 2: Inner-CV Small-Sample Guard, Reward-Hacking Lock, Non-linear thr_pct, ES=40
# ---------------------------------------------------------------------------
def test_s60_1_inner_cv_small_sample_guard_blocks_4day_lottery_trap():
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    class _DummyTrainer(BaseStreamTrainer):
        def get_target_col(self):
            return "match_2_hits"
        def get_hyperparams(self):
            return {}
        def get_min_pnl_to_promote(self):
            return 0.0
        def _get_dataframe(self):
            return pd.DataFrame()
        def prepare_data(self, df, target_col, fit_encoders=False):
            return df, pd.Series(dtype=float)

    tr = _DummyTrainer(stream_name="match2", module_name="m3")
    # 200 calendar days, but only 4 active days where ALL 4 days hit 100%!
    daily_4 = {f"2025-01-{i+1:02d}": {"bets": 0, "hits": 0} for i in range(200)}
    for k in list(daily_4.keys())[:4]:
        daily_4[k] = {"bets": 1, "hits": 1}

    params = {
        "kelly_fraction": 0.01,
        "max_dd_limit": 0.40,
        "max_l_streak_limit": 30,
        "dd_penalty_mult": 0.50,
    }
    res_guarded = tr._evaluate_gene_on_daily_results(
        daily_4, params, win_payout=400.0, cost=115.0, min_active_days_inner=40
    )
    # 4/40 active days MUST be heavily penalized (negative fitness), NEVER +300 lottery score!
    assert res_guarded["fitness"] < 0.0

    # Meanwhile a genuine 60-day active strategy with 35% hit rate gets strong positive fitness
    daily_60 = {f"2025-02-{i+1:03d}": {"bets": 1, "hits": (1 if i % 3 == 0 else 0)} for i in range(60)}
    res_healthy = tr._evaluate_gene_on_daily_results(
        daily_60, params, win_payout=400.0, cost=115.0, min_active_days_inner=40
    )
    assert res_healthy["fitness"] > 0.0
    assert res_healthy["fitness"] > res_guarded["fitness"]


def test_s60_1_sota_adapter_default_es_rounds_and_n_estimators():
    from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter

    src_text = (ROOT / "src/strategy/trainers/sota_model_adapter.py").read_text(encoding="utf-8")
    # Default ES rounds for count/Poisson models raised from 20 -> 40 to prevent premature stopping on low-SNR
    assert "40" in src_text
    adapter = MultiFamilyModelAdapter(model_family="lgbm_poisson", n_estimators=180, max_depth=3)
    assert adapter.params["n_estimators"] == 180


def test_s60_1_optuna_space_clean_no_reward_hacking_and_nonlinear_thr_pct():
    from src.strategy.trainers.base_stream_trainer import (
        DEFAULT_MATCH2_THR_PCT_CHOICES,
        L1_FIXED_EVAL_PARAMS,
    )

    assert DEFAULT_MATCH2_THR_PCT_CHOICES == (99, 98, 97, 96, 95, 93, 90, 88, 85, 80, 75)
    assert L1_FIXED_EVAL_PARAMS["kelly_fraction"] == pytest.approx(0.01)
    assert L1_FIXED_EVAL_PARAMS["dd_penalty_mult"] == pytest.approx(0.50)
    assert L1_FIXED_EVAL_PARAMS["max_dd_limit"] == pytest.approx(0.40)
    assert L1_FIXED_EVAL_PARAMS["max_l_streak_limit"] == 30

    # Verify optuna_objective does NOT free-sample dd_penalty_mult or unused min_daily_z_margin
    base_src = (ROOT / "src/strategy/trainers/base_stream_trainer.py").read_text(encoding="utf-8")
    assert 'trial.suggest_float("dd_penalty_mult"' not in base_src
    assert 'trial.suggest_categorical("regime_gate_axis"' in base_src
    assert "_inner_prep_cache" in base_src


# ---------------------------------------------------------------------------
# Package 3: Effective Trials M_eff, Bailey-LdP DSR, Always-on p_perm, Multi-Seed
# ---------------------------------------------------------------------------
def test_s60_1_resolve_effective_outer_trials_avoids_597_sum_bug():
    from src.strategy.trainers.base_stream_trainer import _resolve_effective_outer_trials

    # 5 folds with 597 total correlated TPE trials -> avg ~119/fold -> sqrt(119)=11, max(12 stitched, 11) = 12!
    m_eff = _resolve_effective_outer_trials(
        stitched_applied=True,
        stitched_calendar_days=2880,
        n_obs_active=833,
        min_active_days=120,
        n_filtered_candidates=12,
        total_session_completed_trials=597,
        n_folds=5,
        raw_fold_trials=141,
    )
    assert 10 <= m_eff <= 25
    assert m_eff < 50  # Never explodes to 597!

    # Single-fold fallback still penalizes appropriately
    m_eff_fb = _resolve_effective_outer_trials(
        stitched_applied=False,
        stitched_calendar_days=330,
        n_obs_active=42,
        min_active_days=120,
        n_filtered_candidates=12,
        total_session_completed_trials=597,
        n_folds=5,
        raw_fold_trials=141,
    )
    assert m_eff_fb >= 20


def test_s60_1_dsr_bailey_ldp_with_sr_trials_std_and_golden_winner():
    from src.strategy.trainers.base_stream_trainer import compute_deflated_sharpe_ratio

    # Legacy signature still works unchanged
    dsr_legacy = compute_deflated_sharpe_ratio(1.05, n_trials=12, n_obs=2880, skew=0.3, kurtosis=3.5)
    assert dsr_legacy >= 0.95

    # Sprint 60 Golden Winner (M3_PURE CatBoost_Poisson + Low-W1 T30):
    # n_obs=833, HR=33.01% -> TurnROI=+14.83%, mu_d=0.1482, sd_d=1.9984 -> SR_ann=1.177, skew=1.74, kurt=6.03
    # When cross-candidate sr_trials_std is observed (e.g., 0.025 per-period across 12 stitched candidates)
    dsr_golden = compute_deflated_sharpe_ratio(
        sharpe_observed=1.177,
        n_trials=12,
        n_obs=833,
        skew=1.74,
        kurtosis=6.03,
        sr_trials_std=0.025,
    )
    # Must achieve strong DSR (>= 0.80 even at wide spread 0.025, >= 0.85 at typical spread 0.020)
    assert dsr_golden >= 0.80
    dsr_golden_typical = compute_deflated_sharpe_ratio(
        sharpe_observed=1.177,
        n_trials=12,
        n_obs=833,
        skew=1.74,
        kurtosis=6.03,
        sr_trials_std=0.020,
    )
    assert dsr_golden_typical >= 0.85

    # Pure noise (SR_ann=0.15) MUST still fail DSR even with small sr_trials_std (floor guard!)
    dsr_noise = compute_deflated_sharpe_ratio(
        sharpe_observed=0.15,
        n_trials=12,
        n_obs=833,
        skew=1.8,
        kurtosis=6.2,
        sr_trials_std=0.001,  # tiny variance must be floored safely!
    )
    assert dsr_noise < 0.50


def test_s60_1_multiseed_stability_helper_passes_and_rejects():
    from src.strategy.trainers.base_stream_trainer import _evaluate_multiseed_verdict

    # 3/3 positive -> PASS
    ok, meta = _evaluate_multiseed_verdict(
        seed_pnls={42: 250.0, 137: 180.0, 2026: 120.0},
        min_positive_ratio=0.66,
    )
    assert ok is True
    assert meta["positive_seeds"] == 3
    assert meta["mean_pnl"] == pytest.approx(183.3333, abs=0.01)

    # 2/3 positive with positive mean -> PASS
    ok2, meta2 = _evaluate_multiseed_verdict(
        seed_pnls={42: 250.0, 137: 90.0, 2026: -40.0},
        min_positive_ratio=0.66,
    )
    assert ok2 is True
    assert meta2["positive_seeds"] == 2

    # 1/3 positive (1-seed fluke!) -> REJECT
    ok3, meta3 = _evaluate_multiseed_verdict(
        seed_pnls={42: 500.0, 137: -120.0, 2026: -80.0},
        min_positive_ratio=0.66,
    )
    assert ok3 is False
    assert meta3["positive_seeds"] == 1

    # 2/3 slightly positive but 1 catastrophic negative (negative mean) -> REJECT
    ok4, _ = _evaluate_multiseed_verdict(
        seed_pnls={42: 10.0, 137: 10.0, 2026: -500.0},
        min_positive_ratio=0.66,
    )
    assert ok4 is False


def test_s60_1_evolution_config_yaml_updated_contract():
    import yaml

    cfg = yaml.safe_load((ROOT / "config/evolution_engine.yaml").read_text(encoding="utf-8"))
    assert cfg["survival_gate"]["min_dsr"] == pytest.approx(0.80)
    assert cfg["promotion_gate"]["min_active_days"] >= 120
    assert cfg["promotion_gate"]["multiseed_check_enabled"] is True
    assert len(cfg["promotion_gate"]["multiseed_seeds"]) >= 3
    assert "regime_gate_axis_allowlist" in cfg["sprint60"]
    assert "match2_thr_pct_choices" in cfg["sprint60"]
