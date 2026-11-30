# -*- coding: utf-8 -*-
"""
Sprint 60 SOTA Multi-Family, Selective/Regime Gate, M2 5-Element Router & WFO/Audit Integrity TDD Suite.
Covers CP-0 (T-60-01..03 / AC-S60-01..06) and subsequent checkpoints.
"""
from __future__ import annotations

import ast
import inspect
import json
import os
import pathlib
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# CP-0 / T-60-01: Multi-Hit Preservation & Selection Parity (-k multihit)
# ---------------------------------------------------------------------------
def test_sprint60_multihit_prize_result_preserves_27_multiplicity():
    from src.data.prize_contract import PrizeContract, PrizeResult

    # Backward-compatible instantiation without prize_list_2d
    legacy_pr = PrizeResult(
        date="2026-09-25",
        region="MB",
        prizes_by_rank={"DB": ["12375"]},
        prize_set_2d=frozenset(["75"]),
        parser_version="v2.0.0",
        source="primary",
        provenance_hash="abc",
        is_complete=True,
    )
    assert legacy_pr.prize_list_2d == ()

    # Golden 27-prize MB draw where "75" hits 3x and "12" hits 2x
    raw_prizes = {
        "DB": ["10075"],
        "G1": ["20012"],
        "G2": ["30075", "30023"],
        "G3": ["40001", "40002", "40003", "40004", "40005", "40006"],
        "G4": ["5007", "5008", "5009", "5010"],
        "G5": ["6011", "6012", "6013", "6014", "6015", "6016"],
        "G6": ["717", "718", "719"],
        "G7": ["75", "21", "22", "24"],
    }
    parsed = PrizeContract.parse_draw("2026-09-25", region="MB", raw_prizes=raw_prizes)
    assert parsed.is_complete is True
    assert isinstance(parsed.prize_list_2d, tuple)
    assert len(parsed.prize_list_2d) == 27
    assert parsed.prize_list_2d.count("75") == 3
    assert parsed.prize_list_2d.count("12") == 2
    assert isinstance(parsed.prize_set_2d, frozenset)
    assert "75" in parsed.prize_set_2d

    # Flat token parsing preserves multiplicity too
    flat_tokens = [tok for lst in raw_prizes.values() for tok in lst]
    parsed_flat = PrizeContract.parse_flat_tokens("2026-09-25", region="MB", flat_tokens=flat_tokens)
    assert len(parsed_flat.prize_list_2d) == 27
    assert parsed_flat.prize_list_2d.count("75") == 3


def test_sprint60_multihit_reality_gap_load_draws_preserves_duplicates():
    from src.data.prize_contract import settle_match2_day
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    raw_prizes = {
        "DB": ["10075"],
        "G1": ["20012"],
        "G2": ["30075", "30023"],
        "G3": ["40001", "40002", "40003", "40004", "40005", "40006"],
        "G4": ["5007", "5008", "5009", "5010"],
        "G5": ["6011", "6012", "6013", "6014", "6015", "6016"],
        "G6": ["717", "718", "719"],
        "G7": ["75", "21", "22", "24"],
    }
    ev = RealityGapEvaluator.__new__(RealityGapEvaluator)
    ev.load_real_draws = MagicMock(
        return_value=[
            {
                "date": "2026-09-25",
                "special_prize": "10075",
                "first_prize": "20012",
                "all_prizes": json.dumps(raw_prizes),
            }
        ]
    )
    draws = ev._load_draws_for_inference(region="MB", days=1)
    assert len(draws) == 1
    assert isinstance(draws[0]["numbers"], list)
    assert len(draws[0]["numbers"]) == 27
    assert draws[0]["numbers"].count("75") == 3

    settled = settle_match2_day(["75"], draws[0]["numbers"], payout=400.0, cost=115.0)
    assert settled["hits"] == 3
    assert settled["net_pnl"] == pytest.approx(3 * 400.0 - 115.0)


def test_sprint60_multihit_reality_gap_select_mask_and_m2_fixture_positive():
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.strategy.trainers.base_stream_trainer import _select_daily_mask_by_thr_pct

    # Tie-capping parity at thr_pct=99 with flat ties at the top
    tie_probs = np.full(100, 0.20)
    tie_probs[:5] = 0.80
    mask, _ = _select_daily_mask_by_thr_pct(tie_probs, thr_pct=99.0, min_z_margin=0.0)
    assert int(mask.sum()) == 1

    # Frozen multi-hit fixture simulating MB_m2_match2_win_15_0129 (OFFLINE 115k/400k):
    # 10 days, 1 bet/day = 1,150k cost.
    # Day 0,1,2 hit 2x/3x (7 hits on 3 winning days => 7*400k - 10*115k = +1,650k VND > 0),
    # whereas single-hit set() truncation only gives 3 hits => 3*400k - 10*115k = +50k (or 2 wins = -350k).
    # Let's make 2 winning days with 2x and 2x hits = 4 hits -> +1600k - 1150k = +450k > 0,
    # while single-hit set() gives only 2 hits -> 800k - 1150k = -350k < 0!
    ev = RealityGapEvaluator.__new__(RealityGapEvaluator)
    ev.payout_mode = "offline"
    ev.payout_config = {"MB": {"match2_cost": 115.0, "match2_payout": 400.0}}

    dates = [f"2026-09-{d:02d}" for d in range(10, 20)]
    rows = []
    draws_data = []
    for d_idx, dt in enumerate(dates):
        # 27 prizes; on days 0 and 1, number 15 appears 2 times; on other days, number 15 does not appear
        base_27 = [f"{(20 + i):02d}" for i in range(27)]
        if d_idx in (0, 1):
            base_27[0] = "15"
            base_27[1] = "15"
        draws_data.append({"date": dt, "numbers": base_27, "special_2d": "99"})
        for num in range(100):
            rows.append({"date": dt, "number": num, "f0": 1.0 if num == 15 else 0.0})

    df_mat = pd.DataFrame(rows)

    class _DummyModel:
        feature_names_in_ = np.array(["f0"])

        def predict_proba(self, X):
            # Tie 5 numbers? No, give 15 unique top probability + test tie-capping on day 2
            p1 = np.where(X["f0"].values > 0.5, 0.90, 0.10)
            return np.column_stack([1.0 - p1, p1])

    res = ev._run_real_inference_backtest(
        booster=_DummyModel(),
        df=df_mat,
        draws_data=draws_data,
        p_abs=0.0,
        cost=115.0,
        payout=400.0,
        stream="m2_match2",
        gene_data={"best_gene": {"thr_pct": 99}},
        preprocessing_data={"selected_features": ["f0"]},
    )
    assert res["trades"] == 10
    assert res["hits"] == 4
    assert res["pnl_kvnd"] == pytest.approx(4 * 400.0 - 10 * 115.0)
    assert res["pnl_vnd"] > 0
    assert "_select_daily_mask_by_thr_pct" in inspect.getsource(RealityGapEvaluator._run_real_inference_backtest)


def test_sprint60_multihit_report_ml_analyze_is_training_active_guard(tmp_path, monkeypatch):
    from src.scripts import report_ml_analyze

    cfg_path = tmp_path / "autotrain_config.json"
    cfg_path.write_text(
        json.dumps(
            {
                "full_train": {"enabled": False, "cpu_limit_pct": 55},
                "background_train": {"enabled": False, "cpu_limit_pct": 20},
                "models": ["m1_match2", "m2_match2", "m3_match2"],
            }
        ),
        encoding="utf-8",
    )
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    fresh_db = models_dir / "optuna_wfo_m3_match2.db"
    fresh_db.write_bytes(b"sqlite")

    monkeypatch.setattr(report_ml_analyze, "MODELS_DIR", models_dir)
    monkeypatch.setattr(report_ml_analyze, "_has_live_trainer_process", lambda: False)

    state_off = report_ml_analyze.check_train_state(
        cloud_file=str(tmp_path / "missing_cloud.json"),
        autotrain_file=str(cfg_path),
    )
    assert state_off["local"]["recent_db_mtime"] is not None
    assert state_off["local"]["is_training_active"] is False

    monkeypatch.setattr(report_ml_analyze, "_has_live_trainer_process", lambda: True)
    state_on = report_ml_analyze.check_train_state(
        cloud_file=str(tmp_path / "missing_cloud.json"),
        autotrain_file=str(cfg_path),
    )
    assert state_on["local"]["is_training_active"] is True


# ---------------------------------------------------------------------------
# CP-0 / T-60-02: WFO Leak-Free ES, Post-Drop PCA, Vault Guard, Span, Cemetery (-k wfo_integrity)
# ---------------------------------------------------------------------------
def test_sprint60_wfo_integrity_hierarchical_inner_fold_es_no_val_leak(monkeypatch):
    from src.strategy.trainers.hierarchical_trainer import HierarchicalStreamTrainer

    sig = inspect.signature(HierarchicalStreamTrainer._fit_and_predict_inner_fold)
    for kw in ("X_es", "y_es", "df_inner_es", "es_kept_idx"):
        assert kw in sig.parameters

    # Non-hierarchical forwards X_es/y_es to super()
    monkeypatch.delenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", raising=False)
    tr_single = HierarchicalStreamTrainer(stream_name="match2", module_name="m1")
    X_tr = pd.DataFrame({"f1": [0.1, 0.2, 0.3, 0.4]}, index=[0, 1, 2, 3])
    y_tr = pd.Series([0, 1, 0, 1], index=[0, 1, 2, 3])
    X_es = pd.DataFrame({"f1": [0.5, 0.6]}, index=[4, 5])
    y_es = pd.Series([0, 1], index=[4, 5])
    X_v = pd.DataFrame({"f1": [0.7, 0.8]}, index=[6, 7])
    y_v = pd.Series([1, 0], index=[6, 7])

    with patch(
        "src.strategy.trainers.base_stream_trainer.BaseStreamTrainer._fit_and_predict_inner_fold",
        return_value=np.array([0.2, 0.8]),
    ) as mock_super:
        out = tr_single._fit_and_predict_inner_fold(
            X_tr, y_tr, X_v, y_v,
            pd.DataFrame({"date": ["2026-01-01"] * 4}, index=[0, 1, 2, 3]),
            pd.DataFrame({"date": ["2026-01-03"] * 2}, index=[6, 7]),
            pd.Index([6, 7]),
            {"objective_mode": "binary"},
            X_es=X_es, y_es=y_es,
            df_inner_es=pd.DataFrame({"date": ["2026-01-02"] * 2}, index=[4, 5]),
            es_kept_idx=pd.Index([4, 5]),
        )
        assert len(out) == 2
        assert mock_super.call_count == 1
        assert mock_super.call_args.kwargs["X_es"] is X_es
        assert mock_super.call_args.kwargs["y_es"] is y_es

    # Hierarchical uses X_es (not X_v) for _fit_inner_stage_model eval_set
    monkeypatch.setenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", "1")
    tr_hier = HierarchicalStreamTrainer(stream_name="match2", module_name="m1")
    df_tr_h = pd.DataFrame({"date": ["2026-01-01"] * 4, "number": [10, 20, 60, 70]}, index=[0, 1, 2, 3])
    df_es_h = pd.DataFrame({"date": ["2026-01-02"] * 2, "number": [15, 65]}, index=[4, 5])
    df_v_h = pd.DataFrame({"date": ["2026-01-03"] * 2, "number": [25, 75]}, index=[6, 7])
    seen_eval_lens = []

    class _FakeStageModel:
        def predict_proba(self, X):
            return np.column_stack([np.full(len(X), 0.4), np.full(len(X), 0.6)])

    def _fake_fit_stage(X_tr_f, y_tr_arr, X_ev_f, y_ev_arr, *args, **kwargs):
        seen_eval_lens.append(list(X_ev_f.index))
        return _FakeStageModel()

    with patch.object(tr_hier, "_fit_inner_stage_model", side_effect=_fake_fit_stage):
        preds_h = tr_hier._fit_and_predict_inner_fold(
            X_tr, y_tr, X_v, y_v, df_tr_h, df_v_h, pd.Index([6, 7]),
            {"objective_mode": "binary"},
            X_es=X_es, y_es=y_es, df_inner_es=df_es_h, es_kept_idx=pd.Index([4, 5]),
        )
    assert len(preds_h) == 2
    assert seen_eval_lens and all(idx_list == [4, 5] for idx_list in seen_eval_lens)


def test_sprint60_wfo_integrity_drop_date_constant_before_pca_parity():
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    tr = BaseStreamTrainer(stream_name="match2", module_name="m1")
    rows = []
    for d_i, dt in enumerate(["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]):
        for num in range(20):
            rows.append({
                "date": dt,
                "number": num,
                "match_2_hits": 1 if (num == (d_i % 5)) else 0,
                "mn_dau_0": float(d_i + 1),  # strictly date-constant!
                "gan": float((num + d_i) % 10),
                "freq_7": float((num * 2 + d_i) % 7),
                "nhip_mean": float(3.0 + (num % 4)),
                "regime_dim_0": float(0.5 + d_i * 0.1),  # also date-constant
                "trending_score": float((num % 6) * 0.25),
            })
    df_all = pd.DataFrame(rows)
    df_tr = df_all[df_all["date"] <= "2026-01-03"].copy()
    df_val = df_all[df_all["date"] == "2026-01-04"].copy()

    X_tr, _ = tr.prepare_data(df_tr, "match_2_hits", fit_encoders=True, drop_date_constant_before_pca=True)
    assert "mn_dau_0" not in X_tr.columns
    assert "mn_dau_0" not in tr.feature_columns_before_pca
    assert "regime_dim_0" not in tr.feature_columns_before_pca
    assert len(tr.feature_columns_before_pca) == int(tr.pca_encoder.pca.n_features_in_)

    X_val, _ = tr.prepare_data(df_val, "match_2_hits", fit_encoders=False)
    assert list(X_val.columns) == list(X_tr.columns)
    assert not X_val.isna().any().any()


def test_sprint60_wfo_integrity_vault_zero_trades_rejected_outer_and_prevault():
    from src.strategy.trainers import base_stream_trainer as bst

    zero_vault = {f"2026-10-{d:02d}": {"bets": 0, "hits": 0} for d in range(1, 31)}
    passed_zero, n_trades_zero = bst._evaluate_tier2_vault_gate(
        daily_vault_map=zero_vault,
        pnl_vault=0.0,
        max_dd_vault=0.0,
        max_l_streak_vault=0,
        vault_limit_dd=0.40,
        vault_limit_l_streak=10,
    )
    assert n_trades_zero == 0
    assert passed_zero is False

    active_vault = {"2026-10-01": {"bets": 2, "hits": 1}}
    passed_ok, n_trades_ok = bst._evaluate_tier2_vault_gate(
        daily_vault_map=active_vault,
        pnl_vault=170.0,
        max_dd_vault=0.05,
        max_l_streak_vault=1,
        vault_limit_dd=0.40,
        vault_limit_l_streak=10,
    )
    assert n_trades_ok == 2
    assert passed_ok is True

    src = pathlib.Path(bst.__file__).read_text(encoding="utf-8")
    assert src.count("_evaluate_tier2_vault_gate(") >= 3  # 1 def + >=2 call sites (Outer Gate & Pre-Vault)


def test_sprint60_wfo_integrity_n_trials_search_calendar_span():
    from src.strategy.trainers.base_stream_trainer import _resolve_n_trials_search

    # Selective strategy: 2771 calendar days stitched, 420 active days (>=60) -> NO raw_fold_trials**0.65 penalty
    n_eff = _resolve_n_trials_search(
        stitched_applied=True,
        stitched_calendar_days=2771,
        n_obs_active=420,
        min_active_days=60,
        n_filtered_candidates=14,
        raw_fold_trials=300,
    )
    assert n_eff == 14

    # Insufficient calendar span -> fallback penalty
    n_fallback = _resolve_n_trials_search(
        stitched_applied=True,
        stitched_calendar_days=500,
        n_obs_active=420,
        min_active_days=60,
        n_filtered_candidates=14,
        raw_fold_trials=300,
    )
    assert n_fallback == max(10, int(round(300 ** 0.65)))


def test_sprint60_wfo_integrity_cemetery_s60_version_and_model_family_key(tmp_path):
    from src.strategy.trainers.base_stream_trainer import CemeteryAwareSampler

    assert CemeteryAwareSampler.CURRENT_RULE_VERSION == "s63_v29_m2_rolling_gate"

    cem_file = tmp_path / "evolution_cemetery.jsonl"
    rows = [
        {"stream": "m3_match2", "rule_version": "s62_v28_regime_cross_interact", "model_family": "catboost_poisson", "objective_mode": "poisson", "params": {"max_depth": 3}},
        {"stream": "m3_match2", "rule_version": "s63_v29_m2_rolling_gate", "model_family": "catboost_poisson", "objective_mode": "poisson", "params": {"max_depth": 3}},
        {"stream": "m3_match2", "rule_version": "s63_v29_m2_rolling_gate", "model_family": "lgbm_poisson", "objective_mode": "poisson", "params": {"max_depth": 2}},
    ]
    cem_file.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    sampler = CemeteryAwareSampler(
        stream_name="m3_match2",
        cemetery_file=str(cem_file),
        objective_mode="poisson",
        model_family="catboost_poisson",
    )
    assert len(sampler.dead_genes) == 1
    assert sampler.dead_genes[0]["max_depth"] == 3

    # Candidate with different model_family must NOT be blocked by catboost_poisson dead record
    search_space = {"max_depth": {"low": 2, "high": 8, "log": False}}
    assert sampler._is_safe({"max_depth": 3, "model_family": "lgbm_poisson", "objective_mode": "poisson"}, search_space) is True
    assert sampler._is_safe({"max_depth": 3, "model_family": "catboost_poisson", "objective_mode": "poisson"}, search_space) is False


# ---------------------------------------------------------------------------
# CP-0 / T-60-03: VALID_SCHEMAS, 7 Causal M1 Features & Schema Profiles (-k schema)
# ---------------------------------------------------------------------------
def test_sprint60_schema_valid_schemas_and_cache_version_intact():
    from src.data.feature_cache import SCHEMA_VERSION, VALID_SCHEMAS
    from src.pipeline.model_inference import _validate_champion_promotion_evidence

    assert SCHEMA_VERSION == "v2.7_domain_clean"
    expected_schemas = frozenset({
        "v2.7_domain_clean",
        "v2.7_m1_core",
        "v2.7_m1_core_plus",
        "v2.7_m2_pure",
        "v2.7_m2_global_core",
        "v2.7_m2_signal_full",
        "v2.7_m3_pure",
        "v2.7_m3_hybrid",
    })
    assert VALID_SCHEMAS == expected_schemas

    # Legacy grandfathered champion with v2.6_causal still passes
    ok_leg, reason_leg = _validate_champion_promotion_evidence(
        champion_path="models_champion/MB_m1_match2_win_572_0205_m1_match2.json",
        thr_meta={"legacy_grandfathered": True, "feature_schema_version": "v2.6_causal"},
        pre_meta={"feature_schema_version": "v2.6_causal"},
    )
    assert ok_leg is True
    assert reason_leg == "legacy_grandfathered"

    # New Sprint 60 schema profile without promotion_evidence must NOT bypass via legacy exemption
    ok_new, reason_new = _validate_champion_promotion_evidence(
        champion_path="models_champion/MB_m3_match2_new_m3_match2.joblib",
        thr_meta={"legacy_grandfathered": True, "feature_schema_version": "v2.7_m3_pure"},
        pre_meta={"feature_schema_version": "v2.7_m3_pure"},
    )
    assert ok_new is False
    assert reason_new == "MISSING_PROMOTION_EVIDENCE"


def test_sprint60_schema_causal_markov_and_multihit_features_zero_leak_and_parity():
    from src.strategy.feature_builders.lottery_tech_builder import (
        M1_CAUSAL_EXTRA_FEATURES,
        LotteryTechBuilder,
    )

    assert len(M1_CAUSAL_EXTRA_FEATURES) == 7

    # Construct 4 days: D1 (DB=12, G1=34, 75 twice), D2 (DB=56, G1=78, 21 once), D3 (DB=12, G1=34), D4 (target day)
    def _mk_draw(db2: str, g12: str, extra: list[str]):
        return {"DB": [f"100{db2}"], "G1": [f"200{g12}"], "G2": [f"300{x}" for x in extra]}

    draws_train_a = [
        ("2026-09-20", _mk_draw("12", "34", ["75", "75", "10"])),
        ("2026-09-21", _mk_draw("56", "78", ["21", "45"])),
        ("2026-09-22", _mk_draw("12", "34", ["75", "75", "21"])),
        ("2026-09-23", _mk_draw("99", "88", ["01", "02", "03"])),
    ]
    draws_train_b = draws_train_a[:-1] + [("2026-09-23", _mk_draw("44", "55", ["75", "75", "75"]))]
    draws_infer = draws_train_a[:-1] + [("2026-09-23", {})]

    res_a = LotteryTechBuilder.build_causal_markov_and_multihit_features(draws_train_a)
    res_b = LotteryTechBuilder.build_causal_markov_and_multihit_features(draws_train_b)
    res_inf = LotteryTechBuilder.build_causal_markov_and_multihit_features(draws_infer)

    for col in M1_CAUSAL_EXTRA_FEATURES:
        arr_a = res_a["2026-09-23"][col]
        arr_b = res_b["2026-09-23"][col]
        arr_inf = res_inf["2026-09-23"][col]
        assert arr_a.shape == (100,)
        assert arr_a.dtype == np.float32
        # Zero leakage + Train/Inference exact parity
        assert np.allclose(arr_a, arr_b, atol=0.0)
        assert np.allclose(arr_a, arr_inf, atol=0.0)

    # Check exact causal values for 2026-09-23 based on 2026-09-22 (DB=12, G1=34, hits: 12,34,75x2,21):
    d4 = res_a["2026-09-23"]
    assert d4["is_rev_t1_db"][21] == pytest.approx(1.0)
    assert d4["is_rev_t1_db"][12] == pytest.approx(0.0)
    assert d4["is_rev_t1_any"][57] == pytest.approx(2.0)  # reverse of 75 (hit 2x on T-1)
    assert d4["t1_hit_count"][75] == pytest.approx(2.0)
    # After D1 (DB=12) -> D2 had 21, so trans_db_hits[12, 21] = 1, trans_db_n[12] = 1
    expected_mk_db_21 = (1.0 + 20.0 * 0.27) / (1.0 + 20.0)
    assert d4["mk_p_given_db"][21] == pytest.approx(expected_mk_db_21, abs=1e-5)
    # Multi-hit rate over prior 3 days for number 75: hit >=2 on D1 and D3 -> 2/3
    assert d4["multihit_rate_30d"][75] == pytest.approx(2.0 / 3.0, abs=1e-5)
    assert d4["multihit_rate_90d"][75] == pytest.approx(2.0 / 3.0, abs=1e-5)


def test_sprint60_schema_resolve_schema_profile_columns_all_7_profiles():
    from src.strategy.feature_builders.lottery_tech_builder import M1_CAUSAL_EXTRA_FEATURES
    from src.strategy.trainers.base_stream_trainer import resolve_schema_profile_columns

    all_cols = [
        "date", "number", "year", "draw_year", "match_2_hits", "is_top_2",
        # M1 core
        "gan", "max_gan", "gan_ratio", "freq_7", "freq_30", "freq_last_7d", "freq_last_30d",
        "nhip_zscore", "is_shadow_pos_top_2", "regime_dim_0", "regime_dim_1",
        # Legacy MN/MT date-constant
        "mn_dau_0", "mn_duoi_1", "mt_dau_2", "mt_duoi_3",
        # 7 new causal M1 cols
        *M1_CAUSAL_EXTRA_FEATURES,
        # M2 global vs 5-user hash
        "m2_num_rel_day_binhhoa", "m2_qm_in_zhifu_palace", "m2_ziwei_major_star_score",
        "m2_u_071f337bdebd6ee8_current", "m2_u_23f6e16e2ec119c5_lag1",
        # M3 cols
        "m3_WX_Bong_Duong", "m3_confluence_count", "m3_weighted_wr7",
    ]

    # Meta/target/year never appear in any schema
    forbidden = {"date", "number", "year", "draw_year", "match_2_hits", "is_top_2"}

    # 1. v2.7_m3_pure: only m3_* + minimal numeric base anchors (NO is_shadow_pos_top_2, NO mn_dau_*, NO m2_*)
    c_m3_pure = resolve_schema_profile_columns("m3", all_cols, "v2.7_m3_pure")
    assert not (set(c_m3_pure) & forbidden)
    assert "m3_WX_Bong_Duong" in c_m3_pure and "m3_confluence_count" in c_m3_pure
    assert "is_shadow_pos_top_2" not in c_m3_pure
    assert "mn_dau_0" not in c_m3_pure
    assert "m2_num_rel_day_binhhoa" not in c_m3_pure

    # 2. v2.7_m3_hybrid: clean M1 core + m3_* (no legacy MN/MT)
    c_m3_hyb = resolve_schema_profile_columns("m3", all_cols, "v2.7_m3_hybrid")
    assert "is_shadow_pos_top_2" in c_m3_hyb and "m3_WX_Bong_Duong" in c_m3_hyb
    assert "mn_dau_0" not in c_m3_hyb

    # 3. v2.7_m2_pure: non-user m2_* + minimal base anchors (no 5-user hash, no is_shadow_pos_top_2)
    c_m2_pure = resolve_schema_profile_columns("m2", all_cols, "v2.7_m2_pure")
    assert "m2_num_rel_day_binhhoa" in c_m2_pure
    assert "m2_u_071f337bdebd6ee8_current" not in c_m2_pure
    assert "is_shadow_pos_top_2" not in c_m2_pure
    assert "m3_WX_Bong_Duong" not in c_m2_pure

    # 4. v2.7_m2_global_core: clean M1 core + non-user m2_* (no 5-user hash, no legacy MN/MT)
    c_m2_glob = resolve_schema_profile_columns("m2", all_cols, "v2.7_m2_global_core")
    assert "is_shadow_pos_top_2" in c_m2_glob and "m2_num_rel_day_binhhoa" in c_m2_glob
    assert "m2_u_071f337bdebd6ee8_current" not in c_m2_glob
    assert "mn_dau_0" not in c_m2_glob

    # 5. v2.7_m1_core vs v2.7_m1_core_plus
    c_m1_core = resolve_schema_profile_columns("m1", all_cols, "v2.7_m1_core")
    assert "is_shadow_pos_top_2" in c_m1_core
    assert "mn_dau_0" not in c_m1_core
    assert "mk_p_given_db" not in c_m1_core

    c_m1_plus = resolve_schema_profile_columns("m1", all_cols, "v2.7_m1_core_plus")
    assert "mk_p_given_db" in c_m1_plus and "t1_hit_count" in c_m1_plus
    assert "mn_dau_0" not in c_m1_plus

    # 6. v2.7_domain_clean preserves full legacy superset
    c_dom = resolve_schema_profile_columns("m1", all_cols, "v2.7_domain_clean")
    assert "mn_dau_0" in c_dom and "mk_p_given_db" in c_dom


# ---------------------------------------------------------------------------
# CP-1 / T-60-04: SOTA MultiFamilyModelAdapter & Offline-Safe Config (-k adapter)
# ---------------------------------------------------------------------------
def test_sprint60_adapter_requirements_and_notebook_cell1():
    req_txt = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "lightgbm==4.7.0" in req_txt
    assert "catboost==1.2.10" in req_txt

    nb = json.loads((ROOT / "cloud_train_pipeline.ipynb").read_text(encoding="utf-8"))
    code_cells = [c for c in nb["cells"] if c.get("cell_type") == "code"]
    cell1_src = "".join(code_cells[0]["source"])
    assert "lightgbm" in cell1_src and "catboost" in cell1_src
    assert "try:" in cell1_src and "except" in cell1_src


def test_sprint60_adapter_all_families_fit_predict_and_joblib_parity(tmp_path, monkeypatch):
    import builtins
    import joblib
    from src.strategy.trainers.sota_model_adapter import (
        ALL_MODEL_FAMILIES,
        MultiFamilyModelAdapter,
        get_available_families,
        is_count_objective,
    )

    assert is_count_objective("catboost_poisson") is True
    assert is_count_objective("lgbm_poisson") is True
    assert is_count_objective("extra_trees") is True
    assert is_count_objective("xgb_poisson") is True
    assert is_count_objective("xgb_binary") is False

    avail = get_available_families()
    assert set(ALL_MODEL_FAMILIES).issubset(set(avail))

    # R4-9: Offline-safe fallback when catboost/lightgbm missing
    real_import = builtins.__import__

    def _mock_import(name, *args, **kwargs):
        if name in ("catboost", "lightgbm"):
            raise ImportError(f"Mock missing {name}")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=_mock_import):
        fallback_fams = get_available_families()
    assert "catboost_poisson" not in fallback_fams
    assert "lgbm_poisson" not in fallback_fams
    assert "xgb_binary" in fallback_fams

    # R4-4: Empty allowlist falls back to legacy xgb_* only
    assert get_available_families(allowlist=[]) == ["xgb_binary", "xgb_rankpair", "xgb_rankndcg"]

    rng = np.random.default_rng(42)
    n_rows = 400
    dates = np.repeat([f"2026-08-{(i + 1):02d}" for i in range(4)], 100)
    X_df = pd.DataFrame(
        {
            "f1": rng.normal(size=n_rows),
            "f2": rng.uniform(size=n_rows),
            "f3": rng.normal(size=n_rows),
        }
    )
    y_count = rng.choice([0, 1, 2, 3], size=n_rows, p=[0.74, 0.21, 0.04, 0.01])
    y_bin = (y_count > 0).astype(int)

    X_tr, X_ev = X_df.iloc[:300], X_df.iloc[300:]
    d_tr, d_ev = dates[:300], dates[300:]

    for fam in ALL_MODEL_FAMILIES:
        y_t = y_bin if fam == "xgb_binary" else y_count
        y_tr, y_ev = y_t[:300], y_t[300:]
        adapter = MultiFamilyModelAdapter(
            model_family=fam,
            max_depth=2,
            n_estimators=20,
            learning_rate=0.08,
            random_state=42,
        )
        adapter.fit(X_tr, y_tr, eval_set=[(X_ev, y_ev)], dates=d_tr, eval_dates=d_ev)
        assert adapter.feature_names == ["f1", "f2", "f3"]
        assert list(adapter.feature_names_in_) == ["f1", "f2", "f3"]
        assert isinstance(adapter.feature_importances_, dict)

        raw = adapter.predict_raw(X_ev)
        proba = adapter.predict_proba(X_ev)
        pred = adapter.predict(X_ev)

        assert raw.shape == (len(X_ev),)
        assert proba.shape == (len(X_ev), 2)
        assert np.all(proba > 0.0) and np.all(proba < 1.0)
        assert np.allclose(proba.sum(axis=1), 1.0, atol=1e-6)
        assert pred.shape == (len(X_ev),)

        if is_count_objective(fam):
            expected_p1 = np.clip(1.0 - np.exp(-np.clip(raw, 0.0, 20.0)), 1e-6, 1.0 - 1e-6)
            assert np.allclose(proba[:, 1], expected_p1, atol=1e-6)

        # R4-5: joblib roundtrip deterministic diff < 1e-6
        pkl_p = tmp_path / f"model_{fam}.joblib"
        joblib.dump(adapter, pkl_p, compress=3)
        reloaded = joblib.load(pkl_p)
        assert np.max(np.abs(reloaded.predict_raw(X_ev) - raw)) < 1e-6
        assert np.max(np.abs(reloaded.predict_proba(X_ev) - proba)) < 1e-6


# ---------------------------------------------------------------------------
# CP-1 / T-60-05: M2ElementRouter 5 Ngũ Hành (-k element_router)
# ---------------------------------------------------------------------------
def test_sprint60_element_router_hado_coverage_and_causal_context():
    from src.strategy.trainers.m2_element_router import (
        ELEMENTS,
        HADO_DIGIT_TO_ELEMENT,
        extract_daily_element_context,
    )

    assert tuple(ELEMENTS) == ("Kim", "Moc", "Thuy", "Hoa", "Tho")
    covered = {f"{n:02d}": HADO_DIGIT_TO_ELEMENT[n % 10] for n in range(100)}
    assert len(covered) == 100
    for el in ELEMENTS:
        assert sum(1 for v in covered.values() if v == el) == 20

    # Synthetic 15 days of astro + draws_vec + regime_df
    dates = [f"2026-08-{(i + 1):02d}" for i in range(15)]
    astro_rows = []
    draws_vec_a = {}
    draws_vec_b = {}
    reg_rows = []
    for i, d in enumerate(dates):
        qm = {
            "juNumber": (i % 9) + 1,
            "dunType": "yang" if i % 2 == 0 else "yin",
            "zhiFuGong": (i % 9) + 1,
            "zhiShiGong": ((i + 3) % 9) + 1,
            "palaces": {
                str(g): {
                    "jiXiongScore": float((g + i) % 5 - 2),
                    "jiXiongLevel": "da_ji" if g == 1 else ("da_xiong" if g == 9 else "ping"),
                    "isKongWang": (g == 3),
                    "hasMaStar": (g == 6),
                }
                for g in range(1, 10)
            },
        }
        bz = {"pillars": {"year": "甲子", "month": "丙寅", "day": "庚申", "hour": "壬午"}}
        zw = {"palaces": [{"majorStars": ["TuVi"] if k % 2 == 0 else []} for k in range(12)]}
        astro_rows.append({"date": d, "bazi_features": bz, "qimen_features": qm, "ziwei_features": zw})

        vec = np.zeros(100, dtype=np.int32)
        vec[(i * 7) % 100] = 2
        vec[(i * 11 + 4) % 100] = 1
        draws_vec_a[d] = vec
        if i < len(dates) - 1:
            draws_vec_b[d] = vec.copy()
        else:
            # Perturb final day T outcome completely -> features for Day T must be 100% invariant
            vec_alt = np.zeros(100, dtype=np.int32)
            vec_alt[99] = 5
            draws_vec_b[d] = vec_alt

        reg_rows.append({"date": d, **{f"regime_dim_{k}": float(k + i * 0.1) for k in range(6)}})

    reg_df = pd.DataFrame(reg_rows)
    ctx_a = extract_daily_element_context(astro_rows, draws_vec_a, regime_df=reg_df)
    ctx_b = extract_daily_element_context(astro_rows, draws_vec_b, regime_df=reg_df)

    assert len(ctx_a) == 15
    feat_cols = [c for c in ctx_a.columns if not c.startswith("y_") and c != "date"]
    last_a = ctx_a.iloc[-1][feat_cols].astype(float).values
    last_b = ctx_b.iloc[-1][feat_cols].astype(float).values
    assert np.allclose(last_a, last_b, atol=0.0)


def test_sprint60_element_router_obs_window_modes_and_joblib_roundtrip(tmp_path):
    from src.strategy.trainers.m2_element_router import (
        ELEMENTS,
        M2ElementRouter,
        extract_daily_element_context,
    )

    rng = np.random.default_rng(7)
    dates = pd.date_range("2025-01-01", periods=120, freq="D").strftime("%Y-%m-%d").tolist()
    astro_rows = []
    draws_vec = {}
    for i, d in enumerate(dates):
        qm = {"juNumber": (i % 9) + 1, "dunType": "yang", "zhiFuGong": 6, "zhiShiGong": 1, "palaces": {
            "6": {"jiXiongScore": 3.0 if i % 2 == 0 else -1.0, "jiXiongLevel": "da_ji", "isKongWang": False, "hasMaStar": True},
            "1": {"jiXiongScore": -2.0 if i % 2 == 0 else 3.0, "jiXiongLevel": "ping", "isKongWang": True, "hasMaStar": False},
        }}
        bz = {"pillars": {"year": "甲子", "month": "丙寅", "day": "庚申", "hour": "壬午"}}
        astro_rows.append({"date": d, "bazi_features": bz, "qimen_features": qm, "ziwei_features": {}})
        vec = np.zeros(100, dtype=np.int32)
        if i % 2 == 0:
            vec[4] = 3
        else:
            vec[1] = 3
        draws_vec[d] = vec

    ctx_df = extract_daily_element_context(astro_rows, draws_vec)
    cutoff = dates[90]

    for fam in ("ridge", "lgbm", "catboost"):
        router = M2ElementRouter(
            router_mode="agreement_gate",
            router_family=fam,
            obs_window_days=60,
            top_k=1,
            min_gap_pct=0,
            boost_alpha=0.20,
            random_state=42,
        )
        router.fit(ctx_df, cutoff_date=cutoff)
        assert router.train_row_count_ <= 60
        assert router.max_train_date_ < cutoff

        day_pred = router.predict_day(ctx_df.iloc[95])
        assert set(day_pred["scores_by_el"].keys()) == set(ELEMENTS)
        assert len(day_pred["top_elements"]) == 1
        assert isinstance(day_pred["element_gap12"], float)

        # Roundtrip joblib parity
        rp = tmp_path / f"router_{fam}.joblib"
        router.save(str(rp))
        loaded_r = M2ElementRouter.load(str(rp))
        day_pred_2 = loaded_r.predict_day(ctx_df.iloc[95])
        assert day_pred_2["top_elements"] == day_pred["top_elements"]
        assert abs(day_pred_2["element_gap12"] - day_pred["element_gap12"]) < 1e-6

    # Verify all 4 modes on apply_to_number_scores
    numbers = np.arange(100)
    raw_scores = rng.uniform(0.0, 1.0, size=100)
    top_el = day_pred["top_elements"][0]
    from src.strategy.trainers.m2_element_router import HADO_DIGIT_TO_ELEMENT
    matching_idx = [n for n in range(100) if HADO_DIGIT_TO_ELEMENT[n % 10] == top_el]
    non_matching_idx = [n for n in range(100) if HADO_DIGIT_TO_ELEMENT[n % 10] != top_el]

    # Put top1 on a non-matching number
    raw_mismatch = raw_scores.copy()
    raw_mismatch[non_matching_idx[0]] = 5.0
    raw_mismatch[matching_idx[0]] = 2.0

    r_off = M2ElementRouter(router_mode="off")
    _, ok_off, reason_off = r_off.apply_to_number_scores(numbers, raw_mismatch, day_pred)
    assert ok_off is True and reason_off == "OK"

    r_agree = M2ElementRouter(router_mode="agreement_gate", min_gap_pct=0)
    _, ok_ag, reason_ag = r_agree.apply_to_number_scores(numbers, raw_mismatch, day_pred)
    assert ok_ag is False and reason_ag == "ELEMENT_ROUTER_MISMATCH"

    r_boost = M2ElementRouter(router_mode="soft_boost", boost_alpha=0.25, min_gap_pct=0)
    boosted, ok_bo, _ = r_boost.apply_to_number_scores(numbers, raw_mismatch, day_pred)
    assert ok_bo is True and boosted[matching_idx[0]] > raw_mismatch[matching_idx[0]]

    r_hard = M2ElementRouter(router_mode="hard_filter", min_gap_pct=0)
    masked, ok_hf, _ = r_hard.apply_to_number_scores(numbers, raw_mismatch, day_pred)
    assert ok_hf is True and masked[non_matching_idx[0]] < -1e6


# ---------------------------------------------------------------------------
# CP-1 / T-60-06: BaseStreamTrainer SOTA Search Space, .joblib Save, R4-2/4/7 (-k poisson_trainer)
# ---------------------------------------------------------------------------
def test_sprint60_poisson_trainer_allowlist_and_relevance_labels():
    import yaml
    from src.strategy.trainers.base_stream_trainer import (
        BaseStreamTrainer,
        _resolve_sprint60_allowlists,
    )

    cfg = yaml.safe_load((ROOT / "config" / "evolution_engine.yaml").read_text(encoding="utf-8"))
    assert "sprint60" in cfg
    assert "model_family_allowlist" in cfg["sprint60"]
    assert "schema_profile_allowlist" in cfg["sprint60"]

    fams, schemas = _resolve_sprint60_allowlists({"sprint60": {"model_family_allowlist": [], "schema_profile_allowlist": []}})
    assert set(fams).issubset({"xgb_binary", "xgb_rankpair", "xgb_rankndcg"})
    assert schemas == ["v2.7_domain_clean"]

    bt = BaseStreamTrainer(stream_name="match2", module_name="m3")
    df_lbl = pd.DataFrame({"match_2_hits": [0, 1, 2, 3]})
    assert bt._resolve_relevance_labels(df_lbl, "match_2_hits", "poisson").tolist() == [0, 1, 2, 3]
    assert bt._resolve_relevance_labels(df_lbl, "match_2_hits", "catboost_poisson").tolist() == [0, 1, 2, 3]
    assert bt._resolve_relevance_labels(df_lbl, "match_2_hits", "lgbm_poisson").tolist() == [0, 1, 2, 3]
    assert bt._resolve_relevance_labels(df_lbl, "match_2_hits", "binary").tolist() == [0, 1, 1, 1]


def test_sprint60_poisson_trainer_adapter_save_joblib_no_get_booster_and_size_guard(tmp_path, monkeypatch):
    from src.strategy.trainers import base_stream_trainer as bst_mod
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
    from src.strategy.trainers.m2_element_router import M2ElementRouter, extract_daily_element_context
    from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache" / "models").mkdir(parents=True)

    # Synthetic training frame
    rng = np.random.default_rng(12)
    rows = []
    for d_i in range(6):
        dt = f"2026-08-{(d_i + 1):02d}"
        for num in range(20):
            rows.append({
                "date": dt,
                "number": num,
                "match_2_hits": int(rng.choice([0, 1, 2], p=[0.7, 0.25, 0.05])),
                "gan_ratio": float(rng.uniform()),
                "max_gan": float(rng.integers(5, 25)),
                "m3_WX_Bong_Duong": int(num % 3 == 0),
                "m3_confluence_count": int(num % 4),
                "regime_dim_0": float(d_i * 0.2),
                "regime_dim_1": float(d_i * 0.1),
            })
    df_full = pd.DataFrame(rows)

    for fam in ("catboost_poisson", "lgbm_poisson"):
        tr = BaseStreamTrainer(stream_name="match2", module_name="m3")
        tr._df_cache = df_full
        tr._active_schema_profile = "v2.7_m3_pure"
        orig_hp = tr.get_hyperparams
        tr.get_hyperparams = lambda fam=fam, orig=orig_hp: {
            **orig(),
            "model_family": fam,
            "objective_mode": "poisson",
            "n_estimators": 15,
            "max_depth": 2,
        }
        X_tr, y_tr = tr.prepare_data(df_full.iloc[:100], "match_2_hits", fit_encoders=True, schema_profile="v2.7_m3_pure")
        X_va, y_va, _ = tr.prepare_data_with_index(df_full.iloc[100:], "match_2_hits", fit_encoders=False, schema_profile="v2.7_m3_pure")
        metrics = tr.train(X_tr, y_tr, X_va, y_va, loop_id=0)
        assert isinstance(tr.model, MultiFamilyModelAdapter)
        assert tr.model.model_family == fam
        assert metrics["model_family"] == fam

        # Attach mock M2ElementRouter to verify sibling serialization & sha256 binding
        astro_rows = [{"date": f"2026-08-{(i + 1):02d}", "bazi_features": {}, "qimen_features": {}, "ziwei_features": {}} for i in range(6)]
        draws_vec = {f"2026-08-{(i + 1):02d}": np.ones(100, dtype=np.int32) for i in range(6)}
        ctx = extract_daily_element_context(astro_rows, draws_vec)
        router = M2ElementRouter(router_mode="agreement_gate", router_family="ridge", obs_window_days=None, random_state=42)
        router.fit(ctx)
        tr.element_router = router

        gene = {
            "model_family": fam,
            "schema_profile": "v2.7_m3_pure",
            "objective_mode": "poisson",
            "gate_mode": "raw_gap12",
            "select_top_day_pct": 50,
            "max_regime_entropy_pct": 30,
            "max_regime_shift_pct": 100,
            "thr_pct": 90,
            "kelly_fraction": 0.01,
        }
        oos_log = [
            {"date": "2026-08-06", "number": 5, "proba": 0.35, "allocated": True, "hit": True, "pnl": 285},
        ]
        c_path, _ = tr._save_swarm_champion_with_audit(
            oos_pnl=285.0,
            oos_log=oos_log,
            gene=gene,
            df_full=df_full,
            n_folds=3,
            schema_hash="abc",
            gene_hash=f"hash_{fam}",
            gate_metrics={
                "feature_schema_version": "v2.7_m3_pure",
                "gap_threshold": 0.02,
                "regime_entropy_threshold": 6.4,
                "regime_shift_threshold": None,
                "promotion_evidence": {"roi_lcb": 0.05, "dsr": 0.96, "p_perm": 0.01, "vault_power": 0.7, "n_trials_effective": 12},
            },
        )
        assert c_path.endswith(".joblib")
        assert pathlib.Path(c_path).exists()
        base = c_path[:-7]
        pre = json.loads(pathlib.Path(f"{base}_preprocessing.json").read_text(encoding="utf-8"))
        thr = json.loads(pathlib.Path(f"{base}_threshold.json").read_text(encoding="utf-8"))
        xai = json.loads(pathlib.Path(f"{base}_xai_importance.json").read_text(encoding="utf-8"))
        assert pre["model_family"] == fam
        assert pre["feature_schema_version"] == "v2.7_m3_pure"
        assert "element_router" in pre["sha256"]
        assert pathlib.Path(f"{base}_element_router.joblib").exists()
        assert thr["model_family"] == fam
        assert thr["l1_sizing_mode"] == "flat_1x"
        assert thr["gate_mode"] == "raw_gap12"
        assert len(xai["top_features"]) > 0

    # R4-2 grep-guard: every .get_booster() call in base_stream_trainer.py must be guarded away from MultiFamilyModelAdapter
    src_lines = pathlib.Path(bst_mod.__file__).read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(src_lines):
        if ".get_booster()" in line:
            window = "\n".join(src_lines[max(0, idx - 20): idx + 2])
            assert "MultiFamilyModelAdapter" in window, f"Unguarded .get_booster() at line {idx + 1}: {line}"

    # R4-7 size guard (> 50MB rejected)
    orig_getsize = os.path.getsize
    with patch("os.path.getsize", side_effect=lambda p: 55 * 1024 * 1024 if str(p).endswith(".joblib") else orig_getsize(p)):
        with pytest.raises(ValueError, match="MODEL_SIZE_EXCEEDS_50MB_CAP"):
            tr._save_swarm_champion_with_audit(
                oos_pnl=285.0,
                oos_log=oos_log,
                gene=gene,
                df_full=df_full,
                n_folds=3,
                schema_hash="abc",
                gene_hash="oversize",
                gate_metrics={"feature_schema_version": "v2.7_m3_pure"},
            )


# ---------------------------------------------------------------------------
# CP-2 / T-60-07: Shared 2D L1 Selective & Regime Gate (-k selective_gate)
# ---------------------------------------------------------------------------
def test_sprint60_selective_gate_2d_calibration_and_parity():
    from src.strategy.trainers.base_stream_trainer import (
        compute_raw_gap12,
        evaluate_l1_selective_regime_gate,
    )
    from src.strategy.trainers.m2_element_router import (
        M2ElementRouter,
        extract_daily_element_context,
    )

    scores = np.zeros(100, dtype=np.float64)
    scores[5] = 0.85
    scores[12] = 0.65
    scores[30] = 0.20
    assert compute_raw_gap12(scores) == pytest.approx(0.20, abs=1e-9)

    gate_cfg = {
        "gate_mode": "raw_gap12",
        "gap_threshold": 0.15,
        "regime_entropy_threshold": 5.5,
        "regime_shift_threshold": 1.2,
    }
    # 1. Entropy block
    res_ent = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg=gate_cfg,
        regime_dim_0=6.2,
        regime_dim_1=0.4,
    )
    assert res_ent["allowed"] is False
    assert res_ent["reason"] == "REGIME_ENTROPY_GATE"

    # 2. Shift block
    res_shift = evaluate_l1_selective_regime_gate(
        raw_scores=scores,
        gate_cfg=gate_cfg,
        regime_dim_0=4.0,
        regime_dim_1=1.8,
    )
    assert res_shift["allowed"] is False
    assert res_shift["reason"] == "REGIME_SHIFT_GATE"

    # 3. Low gap conviction block
    low_scores = scores.copy()
    low_scores[12] = 0.80  # gap12 = 0.05 < 0.15
    res_gap = evaluate_l1_selective_regime_gate(
        raw_scores=low_scores,
        gate_cfg=gate_cfg,
        regime_dim_0=4.0,
        regime_dim_1=0.4,
    )
    assert res_gap["allowed"] is False
    assert res_gap["reason"] == "LOW_GAP_CONVICTION"

    # 4. Agreement gate with M2ElementRouter
    astro_rows = [
        {"date": f"2026-08-{(i + 1):02d}", "bazi_features": {}, "qimen_features": {}, "ziwei_features": {}}
        for i in range(6)
    ]
    draws_vec = {}
    for i in range(6):
        vec = np.zeros(100, dtype=np.int32)
        vec[11] = 3  # digit 1 -> Thuy element dominates
        draws_vec[f"2026-08-{(i + 1):02d}"] = vec
    ctx = extract_daily_element_context(astro_rows, draws_vec)
    router = M2ElementRouter(
        router_mode="agreement_gate",
        router_family="ridge",
        obs_window_days=None,
        top_k=1,
        min_gap_pct=0.0,
        random_state=42,
    )
    router.fit(ctx)
    router_row = ctx.iloc[-1].to_dict()
    top_el = router.predict_day(ctx.iloc[[-1]])["top_elements"][0]

    # Pick a number NOT matching top_el so agreement_gate rejects
    from src.strategy.trainers.m2_element_router import HADO_DIGIT_TO_ELEMENT
    mismatch_num = next(n for n in range(100) if HADO_DIGIT_TO_ELEMENT[n % 10] != top_el)
    mismatch_scores = np.zeros(100, dtype=np.float64)
    mismatch_scores[mismatch_num] = 0.90
    mismatch_scores[(mismatch_num + 1) % 100] = 0.40
    res_router = evaluate_l1_selective_regime_gate(
        raw_scores=mismatch_scores,
        gate_cfg=gate_cfg,
        regime_dim_0=4.0,
        regime_dim_1=0.4,
        element_router=router,
        element_ctx_row=router_row,
    )
    assert res_router["allowed"] is False
    assert res_router["reason"] == "ELEMENT_ROUTER_MISMATCH"

    # Pick matching number -> passes cleanly
    match_num = next(n for n in range(100) if HADO_DIGIT_TO_ELEMENT[n % 10] == top_el)
    match_scores = np.zeros(100, dtype=np.float64)
    match_scores[match_num] = 0.90
    match_scores[(match_num + 1) % 100] = 0.40
    res_ok = evaluate_l1_selective_regime_gate(
        raw_scores=match_scores,
        gate_cfg=gate_cfg,
        regime_dim_0=4.0,
        regime_dim_1=0.4,
        element_router=router,
        element_ctx_row=router_row,
    )
    assert res_ok["allowed"] is True
    assert res_ok["reason"] == "OK"
    assert res_ok["raw_gap12"] == pytest.approx(0.50, abs=1e-9)


# ---------------------------------------------------------------------------
# CP-2 / T-60-08: Full Loader, Sidecar, ONNX & Audit Parity (-k compat_loader)
# ---------------------------------------------------------------------------
def test_sprint60_compat_loader_joblib_audit_and_harvester(tmp_path, monkeypatch):
    import hashlib
    import joblib
    import src.mlops.model_registry as reg_mod
    import src.mlops.preprocessing_bundle as pb_mod
    from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
    from src.strategy.trainers.m2_element_router import M2ElementRouter, extract_daily_element_context
    from src.pipeline.model_inference import load_champion_by_filename
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.mlops.onnx_exporter import export_champion_to_onnx
    from src.mlops.candidate_harvester import CandidateHarvester
    from src.mlops.preprocessing_bundle import validate_live_preprocessing
    from src.mlops.model_registry import ModelRegistry
    from src.scripts.post_train_audit import _resolve_target_models, run_post_train_audit

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir(parents=True, exist_ok=True)
    stem = "MB_m2_match2_win_999_0801_m2_match2"
    model_path = champ_dir / f"{stem}.joblib"
    router_path = champ_dir / f"{stem}_element_router.joblib"

    rng = np.random.RandomState(42)
    X_tr = pd.DataFrame(rng.randn(60, 3), columns=["f1", "cs_z_f1", "f2"])
    y_tr = rng.randint(0, 3, size=60)
    adapter = MultiFamilyModelAdapter(model_family="lgbm_poisson", n_estimators=12, max_depth=2, random_state=42)
    adapter.fit(X_tr, y_tr)
    joblib.dump(adapter, model_path, compress=3)

    astro_rows = [{"date": f"2026-08-{(i + 1):02d}", "bazi_features": {}, "qimen_features": {}, "ziwei_features": {}} for i in range(6)]
    draws_vec = {f"2026-08-{(i + 1):02d}": np.ones(100, dtype=np.int32) for i in range(6)}
    router = M2ElementRouter(router_mode="soft_boost", router_family="ridge", obs_window_days=None, random_state=42)
    router.fit(extract_daily_element_context(astro_rows, draws_vec))
    router.save(str(router_path))

    # Registry ignores sidecars & selects .joblib model (requires *_audit.json v2 + recent as_of)
    import datetime as _dt_mod
    audit_p = champ_dir / f"{stem}_audit.json"
    audit_p.write_text(json.dumps({
        "stream": "m2_match2",
        "production_safe": True,
        "audit_version": "v2",
        "as_of": str(_dt_mod.date.today()),
        "sandbox_simulated": {"pnl": 999.0, "trades": 25},
    }), encoding="utf-8")
    monkeypatch.setattr(reg_mod, "CHAMPION_DIR", str(champ_dir))
    reg = ModelRegistry()
    picked = reg.select_champion_path("m2", "match2")
    assert picked is not None and pathlib.Path(picked).name == f"{stem}.joblib"

    # CandidateHarvester finds .joblib weights and ignores _element_router.joblib
    harv = CandidateHarvester(staging_dir=str(tmp_path / "staging"), champion_dir=str(champ_dir), weight_source_dir=str(champ_dir))
    found_w = harv._find_weights_file(stem, "0801_m2_match2")
    assert found_w is not None and pathlib.Path(found_w).name == f"{stem}.joblib"

    # ModelInference loader loads .joblib + sibling _element_router.joblib
    loaded = load_champion_by_filename(str(model_path))
    assert isinstance(loaded, MultiFamilyModelAdapter)
    assert getattr(loaded, "_element_router", None) is not None

    # RealityGapEvaluator loader returns adapter without calling get_booster()
    rge = RealityGapEvaluator.__new__(RealityGapEvaluator)
    rge_model = RealityGapEvaluator._load_xgb_booster(rge, str(model_path))
    assert hasattr(rge_model, "predict_raw") and hasattr(rge_model, "predict_proba")

    # Preprocessing bundle checks optional element_router sha256
    monkeypatch.setattr(pb_mod, "LIVE_DIRECTORY", champ_dir)
    pre_p = champ_dir / f"{stem}_preprocessing.json"
    pca_p = champ_dir / f"{stem}_pca_encoder.pkl"
    enc_p = champ_dir / f"{stem}_encode_maps.json"
    pca_p.write_bytes(b"pca")
    enc_p.write_text("{}", encoding="utf-8")

    def _sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    pre_p.write_text(json.dumps({
        "version": 2,
        "candidate_id": stem,
        "feature_columns": ["f1", "cs_z_f1", "f2"],
        "element_router_path": router_path.name,
        "sha256": {
            "model": _sha(model_path),
            "pca_encoder": _sha(pca_p),
            "encode_maps": _sha(enc_p),
            "element_router": _sha(router_path),
        },
    }), encoding="utf-8")
    ok_bundle, msg_bundle = validate_live_preprocessing(str(model_path))
    assert ok_bundle is True, msg_bundle

    # Corrupt router -> FAIL sha256
    router_path.write_bytes(b"tampered")
    bad_ok, _ = validate_live_preprocessing(str(model_path))
    assert bad_ok is False

    # ONNX exporter returns False cleanly with SKIPPED_NON_XGBOOST state
    assert export_champion_to_onnx(str(model_path), str(tmp_path / "out.onnx"), n_features=3) is False
    onnx_status = json.loads(pathlib.Path("cache/onnx_export_status.json").read_text(encoding="utf-8"))
    assert onnx_status[model_path.name]["state"] == "SKIPPED_NON_XGBOOST"

    # post_train_audit discovers & audits mock .joblib champion cleanly (Check 1 + Check 6)
    (champ_dir / f"{stem}_threshold.json").write_text(json.dumps({
        "stream": "m2_match2",
        "region": "MB",
        "gate_mode": "raw_gap12",
        "model_family": "lgbm_poisson",
        "feature_schema_version": "v2.7_m2_global_core",
    }), encoding="utf-8")
    hp_p = tmp_path / "holdout.json"
    hp_p.write_text(json.dumps({"champions": [{"name": stem, "net_pnl": 999.0}]}), encoding="utf-8")
    tp_p = tmp_path / "tc.json"
    tp_p.write_text("{}", encoding="utf-8")
    models = _resolve_target_models(
        model_ids=None, job=None, all_active=True,
        holdout_path=str(hp_p), trade_champions_path=str(tp_p), champion_dir=str(champ_dir),
    )
    assert stem in models

    df_rep = pd.DataFrame({
        "date": ["2026-08-01"] * 30 + ["2026-08-02"] * 30,
        "number": list(range(30)) * 2,
        "f1": rng.randn(60),
        "f2": rng.randn(60),
        "match_2_hits": rng.randint(0, 2, size=60),
    })
    from src.scripts.leakage_scan import prepare_champion_dmatrix_frame
    X_rep, missing_np, _ = prepare_champion_dmatrix_frame(df_rep, loaded, str(model_path))
    assert missing_np == []
    assert list(X_rep.columns) == ["f1", "cs_z_f1", "f2"]
    assert X_rep.shape == (60, 3)

    rep_audit = run_post_train_audit(
        model_ids=[stem],
        skip_zip=True,
        holdout_path=str(hp_p),
        trade_champions_path=str(tp_p),
        champion_dir=str(champ_dir),
        df_features=df_rep,
    )
    assert rep_audit["checks"]["1_feature_schema_no_targets"]["passed"] is True
    assert rep_audit["checks"]["6_deterministic_5d_replay"]["passed"] is True
    assert rep_audit["checks"]["6_deterministic_5d_replay"]["models"][0]["max_abs_diff"] < 1e-6


# ---------------------------------------------------------------------------
# CP-2 / T-60-09: Tier-2 Causal Regime Wiring + Observability (-k regime_wiring)
# ---------------------------------------------------------------------------
def test_sprint60_regime_wiring_allocator_executor_and_api(tmp_path, monkeypatch):
    monkeypatch.setenv("DINHSO_DRIFT_REPORT_PATH", str(tmp_path / "no_drift.json"))
    from src.strategy.a_allocator import A_Allocator, compute_causal_regime_score
    from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
    from src.pipeline.notifications import format_l1_gate_summary

    train_dist = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
    low_ent_score = compute_causal_regime_score(np.array([1.5, 0.2]), train_dist)
    high_ent_score = compute_causal_regime_score(np.array([9.5, 0.2]), train_dist)
    assert 0.0 <= high_ent_score < low_ent_score <= 1.0

    # A_Allocator honors causal regime_vector & _regime_gate (< _regime_gate => NO_TRADE)
    alloc = A_Allocator(region="MB", bankroll_vnd=10_000_000.0)
    alloc.using_default_policy = False
    preds = {
        "m1_match2": np.linspace(0.1, 0.4, 100),
        "m2_match2": np.linspace(0.1, 0.4, 100),
        "m3_match2": np.linspace(0.1, 0.4, 100),
    }
    blocked_alloc = alloc.allocate(
        model_predictions=preds,
        date="2026-08-10",
        bankroll_vnd=10_000_000.0,
        regime_vector=np.array([9.5, 0.5]),
        regime_train_dist=train_dist,
    )
    assert blocked_alloc["stance"]["mode"] == "NO_TRADE"
    assert "REGIME_GATE_BLOCKED" in blocked_alloc["stance"]["reason"]

    # Executor preserves all Sprint 60 L1 NO_TRADE gate reasons cleanly (not rewritten to UPSTREAM_L1_LOW_CONVICTION)
    root = tmp_path / "ws"
    (root / "models_champion").mkdir(parents=True)
    (root / "cache").mkdir(parents=True)
    (root / "models_champion" / "PF_MB_pa3_portfolio.json").write_text(json.dumps({
        "portfolio_id": "PF_MB_pa3",
        "components": {
            "m1_match2": {"candidate_id": "c1", "required_mode": "LIVE"},
            "m2_match2": {"candidate_id": "c2", "required_mode": "LIVE"},
            "m3_match2": {"candidate_id": "c3", "required_mode": "LIVE"},
        },
        "stake_table": {"m1_match2_stake_vnd": 23000.0, "m2_match2_stake_vnd": 23000.0, "m3_match2_stake_vnd": 23000.0},
    }), encoding="utf-8")
    for cid in ("c1", "c2", "c3"):
        (root / "models_champion" / f"{cid}_audit.json").write_text(json.dumps({"production_safe": True}), encoding="utf-8")

    ex = PortfolioExecutor(root_dir=root, db_path="nonexistent.db")
    for reason in ("REGIME_ENTROPY_GATE", "REGIME_SHIFT_GATE", "LOW_GAP_CONVICTION", "ELEMENT_ROUTER_MISMATCH"):
        (root / "cache" / "today_confidence_status.json").write_text(json.dumps({
            "m1_match2": {"status": "PASS", "reason": reason, "l1_gate_reason": reason, "model_family": "lgbm_poisson"},
            "m2_match2": {"status": "PASS", "reason": reason, "l1_gate_reason": reason, "model_family": "catboost_poisson"},
            "m3_match2": {"status": "PASS", "reason": reason, "l1_gate_reason": reason, "model_family": "xgb_binary"},
        }), encoding="utf-8")
        res = ex.execute_inference("PF_MB_pa3", "2026-08-10")
        assert res["status"] == "NO_TRADE"
        assert reason in str(res.get("reason", ""))

    summary = format_l1_gate_summary({
        "l1_gate_reason": "REGIME_ENTROPY_GATE",
        "model_family": "lgbm_poisson",
        "schema_profile": "v2.7_m2_global_core",
        "element_router_mode": "agreement_gate",
    })
    assert "REGIME_ENTROPY_GATE" in summary
    assert "lgbm_poisson" in summary


# ---------------------------------------------------------------------------
# CP-2 / AC-S60-12..13: End-to-End Train <-> Sandbox <-> Live Parity (< 1e-6)
# ---------------------------------------------------------------------------
def test_sprint60_train_sandbox_live_parity_and_legacy_compat(tmp_path):
    import joblib
    from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
    from src.strategy.trainers.m2_element_router import M2ElementRouter, extract_daily_element_context
    from src.strategy.trainers.base_stream_trainer import (
        calibrate_l1_selective_thresholds,
        evaluate_l1_selective_regime_gate,
        _select_daily_mask_by_thr_pct,
    )
    from src.pipeline.model_inference import load_champion_by_filename
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    rng = np.random.RandomState(7)
    cols = ["f1", "f2", "regime_dim_0", "regime_dim_1"]
    X_tr = pd.DataFrame(rng.randn(200, len(cols)), columns=cols)
    y_tr = rng.randint(0, 3, size=200)
    X_day = pd.DataFrame(rng.randn(100, len(cols)), columns=cols)
    X_day["regime_dim_0"] = 4.2
    X_day["regime_dim_1"] = 0.3

    for fam in ("catboost_poisson", "lgbm_poisson", "xgb_poisson"):
        adp = MultiFamilyModelAdapter(model_family=fam, n_estimators=15, max_depth=2, random_state=42)
        adp.fit(X_tr, y_tr)
        train_raw = adp.predict_raw(X_day)

        astro_rows = [{"date": f"2026-08-{(i + 1):02d}", "bazi_features": {}, "qimen_features": {}, "ziwei_features": {}} for i in range(6)]
        draws_vec = {f"2026-08-{(i + 1):02d}": np.ones(100, dtype=np.int32) for i in range(6)}
        ctx = extract_daily_element_context(astro_rows, draws_vec)
        router = M2ElementRouter(router_mode="soft_boost", router_family="ridge", obs_window_days=None, random_state=42)
        router.fit(ctx)
        row_ctx = ctx.iloc[-1].to_dict()

        gate_thrs = calibrate_l1_selective_thresholds(
            es_dates=["2026-08-05"] * 100,
            es_raw_scores=train_raw,
            es_df=X_day.assign(date="2026-08-05"),
            select_top_day_pct=100,
            max_regime_entropy_pct=100,
            max_regime_shift_pct=100,
        )
        gate_thrs["gate_mode"] = "raw_gap12"
        train_gate = evaluate_l1_selective_regime_gate(
            train_raw, gate_thrs, regime_dim_0=4.2, regime_dim_1=0.3, element_router=router, element_ctx_row=row_ctx
        )

        # Save bundle and reload via Sandbox & Live loaders
        stem = f"MB_m2_match2_win_500_0901_{fam}"
        m_path = tmp_path / f"{stem}.joblib"
        r_path = tmp_path / f"{stem}_element_router.joblib"
        joblib.dump(adp, m_path, compress=3)
        router.save(str(r_path))

        live_m = load_champion_by_filename(str(m_path))
        rge = RealityGapEvaluator.__new__(RealityGapEvaluator)
        sbox_m = RealityGapEvaluator._load_xgb_booster(rge, str(m_path))

        live_raw = live_m.predict_raw(X_day)
        sbox_raw = sbox_m.predict_raw(X_day)
        assert np.max(np.abs(train_raw - live_raw)) < 1e-6
        assert np.max(np.abs(train_raw - sbox_raw)) < 1e-6

        live_gate = evaluate_l1_selective_regime_gate(
            live_raw, gate_thrs, regime_dim_0=4.2, regime_dim_1=0.3,
            element_router=getattr(live_m, "_element_router", None), element_ctx_row=row_ctx,
        )
        sbox_gate = evaluate_l1_selective_regime_gate(
            sbox_raw, gate_thrs, regime_dim_0=4.2, regime_dim_1=0.3,
            element_router=getattr(sbox_m, "_element_router", None), element_ctx_row=row_ctx,
        )
        assert train_gate["allowed"] == live_gate["allowed"] == sbox_gate["allowed"]
        m_tr, _ = _select_daily_mask_by_thr_pct(train_gate["scores"], 90)
        m_lv, _ = _select_daily_mask_by_thr_pct(live_gate["scores"], 90)
        m_sb, _ = _select_daily_mask_by_thr_pct(sbox_gate["scores"], 90)
        assert np.array_equal(m_tr, m_lv) and np.array_equal(m_tr, m_sb)




