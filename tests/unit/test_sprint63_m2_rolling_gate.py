# -*- coding: utf-8 -*-
"""
Sprint 63 Hermetic TDD Suite — M2 Revival, Causal Rolling Confidence Gate & Next-Gen M2 Fixes.
Phủ 27/27 Acceptance Criteria (AC-S63-01..AC-S63-27) cho E-63A, E-63B, E-63C, E-63D.
"""
import copy
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.getcwd())


# ---------------------------------------------------------------------------
# E-63A / US-631: M2 Legacy *-Time Compatibility Shim (AC-S63-01..03)
# ---------------------------------------------------------------------------

def _make_legacy_required_cols():
    hashes = (
        "071f337bdebd6ee8",
        "23f6e16e2ec119c5",
        "ec94ba6280733bdd",
        "134a4cdb3175ccf1",
        "e825e342c9d08364",
    )
    cols = ["freq_7", "freq_30"]
    for h in hashes:
        for eng in ("BZ-Time", "MH-Time", "QM-Time"):
            for suf in ("lag1", "lag2", "lag3", "hit_rate_3d", "sinh_count", "khac_count"):
                cols.append(f"m2_{h}_{eng}_{suf}")
    for i in range(5):
        cols.append(f"pca_dim_{i}")
    return cols


def _make_global_df(n_rows=100, include_global=True):
    data = {
        "date": ["2026-11-29"] * n_rows,
        "number": list(range(n_rows)),
        "freq_7": np.linspace(0.0, 1.0, n_rows),
        "freq_30": np.linspace(0.1, 0.9, n_rows),
    }
    if include_global:
        for eng in ("BZ-Time", "MH-Time", "QM-Time"):
            for suf in ("lag1", "lag2", "lag3", "hit_rate_3d"):
                data[f"m2_global_{eng}_{suf}"] = np.linspace(0.0, 2.0, n_rows)
    return pd.DataFrame(data)


def test_compat_shim_zero_missing():
    from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim

    req = _make_legacy_required_cols()  # 2 + 90 + 5 = 97 cols
    df = _make_global_df(n_rows=100, include_global=True)
    shimmed_df, shimmed_count = apply_m2_legacy_time_compat_shim(df, req)

    still_missing = [c for c in req if c not in shimmed_df.columns]
    assert still_missing == []
    assert shimmed_count == 95  # 90 legacy *-Time + 5 pca_dim_0..4
    # Verify exact value mapping for lag1 and zero-fill for sinh_count
    assert np.allclose(
        shimmed_df["m2_071f337bdebd6ee8_BZ-Time_lag1"].values,
        df["m2_global_BZ-Time_lag1"].values,
    )
    assert np.all(shimmed_df["m2_071f337bdebd6ee8_BZ-Time_sinh_count"].values == 0.0)
    assert np.all(shimmed_df["pca_dim_0"].values == 0.0)


def test_compat_shim_fail_closed_when_global_missing():
    from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim

    req = _make_legacy_required_cols()
    df_no_global = _make_global_df(n_rows=100, include_global=False)
    out_df, shimmed_count = apply_m2_legacy_time_compat_shim(df_no_global, req)

    # EC-1: Must NOT fabricate zeros for lag1..3/hit_rate_3d when m2_global_* is missing
    assert "m2_071f337bdebd6ee8_BZ-Time_lag1" not in out_df.columns
    still_missing = [c for c in req if c not in out_df.columns]
    assert len(still_missing) / len(req) > 0.25
    assert shimmed_count == 0


def test_compat_shim_noop_and_parity():
    from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim

    # Non-legacy model (m1/m3/new m2) must be strict no-op
    df = _make_global_df(n_rows=50, include_global=True)
    non_legacy_req = ["freq_7", "freq_30", "m2_global_BZ-Time_lag1", "pca_dim_0"]
    out_df, shimmed_count = apply_m2_legacy_time_compat_shim(df, non_legacy_req)
    assert shimmed_count == 0
    assert "pca_dim_0" not in out_df.columns
    assert list(out_df.columns) == list(df.columns)


# ---------------------------------------------------------------------------
# E-63A / US-632: Multi-Hit Settlement & Telemetry (AC-S63-04..06)
# ---------------------------------------------------------------------------

def test_multi_hit_settlement_and_audit_telemetry(tmp_path):
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    class DummyMultiHitBooster:
        feature_names = ["f1", "f2"]

        def predict(self, dmat):
            # 100 numbers per day: make number 05 highest on day 1 & day 2
            n = dmat.num_row()
            probs = np.full(n, 0.1, dtype=float)
            for i in range(0, n, 100):
                probs[i + 5] = 0.90  # pick "05"
            return probs

    ev = RealityGapEvaluator(db_path=str(tmp_path / "none.db"), staging_dir=str(tmp_path))
    # Day 1: "05" appears 2 times (2-nhay); Day 2: "05" appears 1 time (1-nhay)
    draws = [
        {"date": "2026-10-01", "numbers": ["05", "05", "12", "99"], "prize_counts": {"05": 2, "12": 1, "99": 1}, "special_2d": "99"},
        {"date": "2026-10-02", "numbers": ["05", "33"], "prize_counts": {"05": 1, "33": 1}, "special_2d": "33"},
    ]
    rows = []
    for d in ("2026-10-01", "2026-10-02"):
        for num in range(100):
            rows.append({"date": d, "number": num, "f1": float(num), "f2": 1.0})
    df = pd.DataFrame(rows)

    res_off = ev._run_real_inference_backtest(
        DummyMultiHitBooster(), df, draws, p_abs=0.0, cost=115.0, payout=400.0,
        stream="m2_match2", gene_data={"thr_pct": 99.0, "gate_mode": "none"},
    )
    # 2 bets -> 2 binary hits (100%), 3 total nhay (150%), payout = 3*400 - 2*115 = 970k
    assert res_off["trades"] == 2
    assert res_off["binary_hits"] == 2
    assert res_off["win_rate_binary"] == 100.0
    assert res_off["total_nhay"] == 3
    assert res_off["nhay_rate"] == 150.0
    assert abs(res_off["pnl_kvnd"] - 970.0) < 1e-6

    res_on = ev._run_real_inference_backtest(
        DummyMultiHitBooster(), df, draws, p_abs=0.0, cost=135.0, payout=495.0,
        stream="m2_match2", gene_data={"thr_pct": 99.0, "gate_mode": "none"},
    )
    # Online: 3*495 - 2*135 = 1215k
    assert abs(res_on["pnl_kvnd"] - 1215.0) < 1e-6


def test_audit_telemetry_and_combo_untouched(tmp_path):
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    # Verify clean len >= 2 parsing filters out malformed single-digit tokens in flat all_prizes
    import sqlite3
    db_p = tmp_path / "test_draws.db"
    conn = sqlite3.connect(db_p)
    conn.execute("CREATE TABLE daily_draws (date TEXT, special_prize TEXT, first_prize TEXT, all_prizes TEXT)")
    conn.execute(
        "INSERT INTO daily_draws VALUES (?, ?, ?, ?)",
        ("2023-05-01", "12345", "67812", json.dumps(["12345", "67812", "5", "05", "05", "9"])),
    )
    conn.commit()
    conn.close()

    ev = RealityGapEvaluator(db_path=str(db_p), staging_dir=str(tmp_path))
    draws = ev._load_draws_for_inference("MB", days=5)
    assert len(draws) == 1
    assert "05" in draws[0]["prize_counts"]
    assert draws[0]["prize_counts"]["05"] == 2
    assert "09" not in draws[0]["prize_counts"]  # single-digit "9" excluded
    assert "5" not in draws[0]["prize_counts"]   # single-digit "5" excluded

    # Combo2 ONCE_PER_DAY remains untouched
    class DummyComboBooster:
        feature_names = ["f1"]
        def predict(self, dmat):
            n = dmat.num_row()
            probs = np.full(n, 0.1)
            probs[5] = 0.95
            probs[12] = 0.90
            return probs

    df = pd.DataFrame([{"date": "2023-05-01", "number": i, "f1": float(i)} for i in range(100)])
    combo_res = ev._run_real_inference_backtest(
        DummyComboBooster(), df, draws, p_abs=0.0, cost=50.0, payout=500.0,
        stream="m2_combo2", gene_data={"thr_pct": 98.0, "gate_mode": "none"},
    )
    # 05 appears twice, 12 appears once -> combo2 is ONCE_PER_DAY -> 1 win (not 2)
    assert combo_res["hits"] == 1
    assert abs(combo_res["pnl_kvnd"] - 450.0) < 1e-6


def test_win15_extra_nhay_parity(tmp_path):
    # AC-S63-06: Re-settling win_15_0129 real audit tickets against dinhso.db captures multi-hit extra nhay
    import sqlite3
    q_audit = Path("models_champion/quarantine/MB_m2_match2_win_15_0129_m2_match2_audit.json")
    live_audit = Path("models_champion/MB_m2_match2_win_15_0129_m2_match2_audit.json")
    audit_path = q_audit if q_audit.exists() else live_audit
    db_path = Path("dinhso.db")
    if not audit_path.exists() or not db_path.exists():
        pytest.skip("win_15_0129 audit or dinhso.db not present")

    audit_obj = json.loads(audit_path.read_text(encoding="utf-8"))
    tickets = audit_obj["ledger"]["tickets"]
    max_t_date = max(str(t["date"])[:10] for t in tickets)

    # Copy relevant daily_draws read-only into tmp_path to respect global production DB guard
    tmp_db = tmp_path / "draws_ro_copy.db"
    src_conn = sqlite3.connect(f"file:{db_path.resolve().as_posix()}?mode=ro", uri=True)
    rows = src_conn.execute(
        "SELECT date, special_prize, first_prize, all_prizes FROM daily_draws WHERE date <= ?",
        (max_t_date,),
    ).fetchall()
    src_conn.close()
    dst_conn = sqlite3.connect(str(tmp_db))
    dst_conn.execute("CREATE TABLE daily_draws (date TEXT, special_prize TEXT, first_prize TEXT, all_prizes TEXT)")
    dst_conn.executemany("INSERT INTO daily_draws VALUES (?, ?, ?, ?)", rows)
    dst_conn.commit()
    dst_conn.close()

    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    ev = RealityGapEvaluator(db_path=str(tmp_db), staging_dir="models_champion")
    draws = ev._load_draws_for_inference("MB", days=150, as_of=max_t_date)
    pc_map = {str(d["date"])[:10]: d["prize_counts"] for d in draws}

    bin_hits = sum(1 for t in tickets if t["hit"])
    total_nhay = sum(int(pc_map[str(t["date"])[:10]].get(str(t["pair"][0]).zfill(2), 0)) for t in tickets)
    extra_nhay = total_nhay - bin_hits
    if audit_path == q_audit:
        assert len(tickets) == 414
        assert extra_nhay == 16
        assert extra_nhay * 400_000 == 6_400_000
    else:
        assert len(tickets) == int(audit_obj["sandbox_simulated"]["trades"])
        assert total_nhay == int(audit_obj["sandbox_simulated"]["total_nhay"])
        assert extra_nhay >= 1
        assert bin_hits == int(audit_obj["sandbox_simulated"]["binary_hits"])
        assert float(audit_obj["sandbox_simulated"]["nhay_rate"]) > float(audit_obj["sandbox_simulated"]["win_rate_binary"])


# ---------------------------------------------------------------------------
# E-63B / US-633 & US-635: CausalRollingConfidenceGate (AC-S63-07..09, AC-S63-15)
# ---------------------------------------------------------------------------

def _make_synthetic_history(n_days=60, start_date="2026-07-01"):
    dates = pd.date_range(start_date, periods=n_days, freq="D").strftime("%Y-%m-%d").tolist()
    hist = []
    for i, d in enumerate(dates):
        p1 = 0.500 + (i % 10) * 0.001
        rg = 0.0005 + (i % 10) * 0.0002
        hist.append({"date": d, "p1": p1, "raw_gap12": rg})
    return hist


def test_rolling_gate_zero_leakage():
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate, compute_midrank_percentile

    # Direct midrank check with ties (EC-2)
    pct_tie = compute_midrank_percentile([1.0, 2.0, 2.0, 3.0], 2.0)
    # 1 strictly less + 0.5 * 2 equal = 2 / 4 = 50.0%
    assert abs(pct_tie - 50.0) < 1e-9

    hist_base = _make_synthetic_history(60, start_date="2026-07-01")
    # Append future dates >= infer_date with extreme outliers -> MUST have 0.0 effect
    hist_with_future = copy.deepcopy(hist_base) + [
        {"date": "2026-09-01", "p1": 99.0, "raw_gap12": 99.0},
        {"date": "2026-09-02", "p1": -99.0, "raw_gap12": -99.0},
    ]

    preds = np.linspace(0.48, 0.505, 100)
    preds[-1] = 0.5085
    preds[-2] = 0.5060  # raw_gap12 = 0.0025

    gate = CausalRollingConfidenceGate()
    cfg = {"submode": "sniper_2gate", "window_days": 60, "min_warmup_days": 20, "p1_min_pct": 40.0, "raw_gap12_min_pct": 50.0}
    res1 = gate.evaluate("2026-09-01", preds, cfg, history=hist_base)
    res2 = gate.evaluate("2026-09-01", preds, cfg, history=hist_with_future)

    assert res1["r_p1"] == res2["r_p1"]
    assert res1["r_raw_gap12"] == res2["r_raw_gap12"]
    assert res1["tier"] == res2["tier"]
    assert res1["allowed"] == res2["allowed"]
    assert res1["history_len"] == 60


def test_rolling_gate_modes_and_failclosed():
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate

    gate = CausalRollingConfidenceGate()
    hist = _make_synthetic_history(60, start_date="2026-07-01")  # p1 in [0.500..0.509], rg in [0.0005..0.0023]

    # Insufficient warmup (< 20d) -> fail closed
    short_hist = hist[:19]
    preds_hi = np.full(100, 0.49)
    preds_hi[0], preds_hi[1] = 0.510, 0.507
    res_short = gate.evaluate("2026-09-01", preds_hi, {"submode": "sniper_2gate", "min_warmup_days": 20}, history=short_hist)
    assert res_short["allowed"] is False
    assert res_short["reason"] == "INSUFFICIENT_ROLLING_WARMUP"
    assert res_short["stake_multiplier"] == 0.0

    # Invalid / flat distribution -> fail closed
    res_flat = gate.evaluate("2026-09-01", np.full(100, 0.5), {"submode": "sniper_2gate"}, history=hist)
    assert res_flat["allowed"] is False
    assert res_flat["reason"] == "INVALID_PRED_DISTRIBUTION"

    # Tier T1B: low p1 (r_p1 < 40) AND high raw_gap12 (r_rg >= 50)
    preds_t1b = np.full(100, 0.49)
    preds_t1b[0], preds_t1b[1] = 0.5015, 0.4990  # p1=0.5015 (low), rg=0.0025 (high!)
    r_sniper_t1b = gate.evaluate("2026-09-01", preds_t1b, {"submode": "sniper_2gate"}, history=hist)
    assert r_sniper_t1b["tier"] == "T1B"
    assert r_sniper_t1b["allowed"] is False
    assert r_sniper_t1b["stake_multiplier"] == 0.0

    r_smart_t1b = gate.evaluate("2026-09-01", preds_t1b, {"submode": "smart_tier_rg"}, history=hist)
    assert r_smart_t1b["tier"] == "T1B"
    assert r_smart_t1b["allowed"] is True
    assert r_smart_t1b["stake_multiplier"] == 1.0

    # Tier T2: high p1 AND high raw_gap12
    preds_t2 = np.full(100, 0.49)
    preds_t2[0], preds_t2[1] = 0.5095, 0.5065  # p1=0.5095 (high), rg=0.0030 (high)
    r_sniper_t2 = gate.evaluate("2026-09-01", preds_t2, {"submode": "sniper_2gate"}, history=hist)
    assert r_sniper_t2["tier"] == "T2"
    assert r_sniper_t2["allowed"] is True
    assert r_sniper_t2["stake_multiplier"] == 1.0

    r_smart_t2 = gate.evaluate("2026-09-01", preds_t2, {"submode": "smart_tier_rg"}, history=hist)
    assert r_smart_t2["tier"] == "T2"
    assert r_smart_t2["allowed"] is True
    assert r_smart_t2["stake_multiplier"] == 2.0


def test_rolling_history_persistence_and_backfill(tmp_path):
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate

    gate = CausalRollingConfidenceGate(history_dir=str(tmp_path))
    cid = "MB_m2_match2_test_champ"

    # Atomic upsert idempotency on duplicate date
    gate.upsert_history_record(cid, {"date": "2026-09-01", "p1": 0.505, "raw_gap12": 0.001})
    gate.upsert_history_record(cid, {"date": "2026-09-02", "p1": 0.506, "raw_gap12": 0.002})
    gate.upsert_history_record(cid, {"date": "2026-09-01", "p1": 0.508, "raw_gap12": 0.003})

    loaded = gate.load_history(cid)
    assert len(loaded) == 2
    assert loaded[0]["date"] == "2026-09-01"
    assert abs(loaded[0]["p1"] - 0.508) < 1e-9

    # Backfill using same model scorer
    dates = pd.date_range("2026-07-01", periods=65, freq="D").strftime("%Y-%m-%d").tolist()
    df_hist = pd.DataFrame([{"date": d, "number": i, "val": float(i) + k * 0.001} for k, d in enumerate(dates) for i in range(100)])

    def fake_scorer(day_df):
        vals = day_df["val"].values
        return 0.48 + 0.0003 * vals

    cid2 = "MB_m2_match2_backfill_champ"
    backfilled = gate.backfill_history_same_model(cid2, df_hist, fake_scorer, target_date="2026-09-04", window_days=60)
    assert len(backfilled) == 60
    assert all(r["date"] < "2026-09-04" for r in backfilled)


def test_pilot_circuit_breaker():
    from src.strategy.rolling_confidence_gate import check_pilot_circuit_breaker

    # Trigger on lose_streak >= 6
    cb_streak = check_pilot_circuit_breaker([400_000, -115_000, -115_000, -115_000, -115_000, -115_000, -115_000], max_dd_limit_vnd=2_500_000)
    assert cb_streak["triggered"] is True
    assert cb_streak["current_lose_streak"] == 6

    # Trigger on drawdown >= 1.5x MaxDD_OOS
    cb_dd = check_pilot_circuit_breaker([100_000, -1_200_000, -1_300_000], max_dd_limit_vnd=2_362_500, lose_streak_limit=6)
    assert cb_dd["triggered"] is True
    assert cb_dd["max_drawdown_vnd"] >= 2_362_500

    # Safe state
    cb_ok = check_pilot_circuit_breaker([285_000, -115_000, 285_000], max_dd_limit_vnd=2_362_500, lose_streak_limit=6)
    assert cb_ok["triggered"] is False


# ---------------------------------------------------------------------------
# E-63B / US-634 & E-63D / US-638: Inference, DB Persistence & Sandbox 90d Parity
# ---------------------------------------------------------------------------

def test_resolve_pabs_rolling_bypass(tmp_path, monkeypatch):
    from src.pipeline.model_inference import resolve_p_abs

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache", exist_ok=True)

    champ_file = tmp_path / "models_champion" / "MB_m2_match2_win_15_test.json"
    champ_file.write_text("{}", encoding="utf-8")
    thr_file = tmp_path / "models_champion" / "MB_m2_match2_win_15_test_threshold.json"
    thr_file.write_text(json.dumps({
        "thr_pct": 99.0,
        "gate_mode": "rolling_2gate",
        "p_abs": 0.5045,
        "rolling_gate": {"submode": "sniper_2gate", "window_days": 60},
    }), encoding="utf-8")
    # Stale/blocking CIO cache entry must NOT override rolling_2gate
    (tmp_path / "cache" / "cio_confidence_thresholds.json").write_text(
        json.dumps({"m2_match2": {"p_abs": 0.99, "method": "oos_audit_win_rate_scan", "champion_id": "MB_m2_match2_win_15_test"}}),
        encoding="utf-8",
    )
    monkeypatch.delenv("CIO_P_ABS_M2_MATCH2", raising=False)

    p_abs, src = resolve_p_abs("m2_match2", best_champion_file=str(champ_file))
    assert float(p_abs) == 0.0
    assert src == "rolling_2gate_managed"


def test_inference_rolling_gate_dispatch(tmp_path, monkeypatch):
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache", exist_ok=True)
    hist_dir = tmp_path / "cache" / "rolling_gate_history"
    monkeypatch.setenv("ROLLING_GATE_HISTORY_DIR", str(hist_dir))
    monkeypatch.setenv("ROLLING_GATE_DISABLE_AUTO_BACKFILL", "1")

    cid = "MB_m2_match2_win_15_dummy"
    champ_path = tmp_path / "models_champion" / f"{cid}.json"
    champ_path.write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / f"{cid}_threshold.json").write_text(json.dumps({
        "thr_pct": 99.0,
        "gate_mode": "rolling_2gate",
        "legacy_grandfathered": True,
        "rolling_gate": {"submode": "sniper_2gate", "window_days": 60, "min_warmup_days": 20},
        "best_gene": {"thr_pct": 99.0, "gate_mode": "rolling_2gate"},
    }), encoding="utf-8")

    # Seed 60d history: p1 in [0.500..0.509], raw_gap12 in [0.0005..0.0023]
    gate = CausalRollingConfidenceGate(history_dir=str(hist_dir))
    for rec in _make_synthetic_history(60, start_date="2026-07-01"):
        gate.upsert_history_record(cid, rec)

    # Mock model using raw_preds + legacy *-Time feature names to verify compat shim in model_inference
    req_feats = _make_legacy_required_cols()

    class DummyInferenceModel:
        champion_path = str(champ_path)
        is_verification_model = True
        feature_names = req_feats
        _router_called = False

        def __init__(self, top_p1, top_p2):
            self.top_p1 = top_p1
            self.top_p2 = top_p2

        def predict_proba(self, X):
            # Assert compat shim reconstructed all 95 columns with 0 missing
            missing = [c for c in req_feats if c not in X.columns]
            assert missing == []
            n = len(X)
            p1 = np.full(n, 0.49, dtype=float)
            p1[7] = self.top_p1
            p1[19] = self.top_p2
            return np.column_stack([1.0 - p1, p1])

    class DummyRouter:
        router_mode = "soft_boost"
        def predict_day(self, ctx_row):
            return {"predicted_element": "Hoa"}
        def apply_to_number_scores(self, numbers, scores, day_pred):
            DummyInferenceModel._router_called = True
            return np.asarray(scores, dtype=np.float64), True, "OK"

    day_df = _make_global_df(n_rows=100, include_global=True)
    numbers = [f"{i:02d}" for i in range(100)]

    # Provide minimal astro context so evaluate_l1_selective_regime_gate invokes DummyRouter
    monkeypatch.setattr(
        "src.strategy.trainers.m2_element_router.load_daily_astro_records",
        lambda dates, region="MB": pd.DataFrame([{"date": d} for d in dates]),
    )
    monkeypatch.setattr(
        "src.strategy.trainers.m2_element_router.extract_daily_element_context",
        lambda astro_df, dvecs, regime_df=None: pd.DataFrame([{"date": "2026-09-01"}]),
    )

    # Case 1: T2 ACTIVE (high p1=0.5095, high gap=0.0030)
    m_active = DummyInferenceModel(0.5095, 0.5065)
    m_active._element_router = DummyRouter()
    out_active = run_m1_m2_inference({"m2_match2": m_active}, day_df, numbers, infer_date="2026-09-01")
    assert DummyInferenceModel._router_called is True  # GAP-04: ElementRouter ran inside rolling_2gate
    assert len(out_active["m2_match2"]) == 100
    assert len(out_active["_raw_probas"]["m2_match2"]) == 100
    assert out_active["_gate_metadata"]["m2_match2"]["tier"] == "T2"
    assert out_active["_gate_metadata"]["m2_match2"]["stake_multiplier"] == 1.0

    status_json = json.loads((tmp_path / "cache" / "today_confidence_status.json").read_text(encoding="utf-8"))
    assert status_json["m2_match2"]["status"] == "ACTIVE"
    assert status_json["m2_match2"]["tier"] == "T2"
    assert status_json["m2_match2"]["stake_multiplier"] == 1.0
    assert status_json["m2_match2"]["r_p1"] >= 40.0
    assert status_json["m2_match2"]["r_raw_gap12"] >= 50.0

    # Case 2: T1A PASS (high p1=0.5095, low gap=0.0001) -> clears proba_dict, keeps raw_proba_dict
    m_pass = DummyInferenceModel(0.5095, 0.5094)
    out_pass = run_m1_m2_inference({"m2_match2": m_pass}, day_df, numbers, infer_date="2026-09-02")
    assert out_pass["m2_match2"] == {}
    assert len(out_pass["_raw_probas"]["m2_match2"]) == 100
    assert out_pass["_gate_metadata"]["m2_match2"]["tier"] == "T1A"
    assert out_pass["_gate_metadata"]["m2_match2"]["stake_multiplier"] == 0.0


def test_db_persistence_top1_decoupled_and_m1_unchanged(tmp_path, monkeypatch):
    from src.pipeline.db_persistence import build_signal_rows

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache", exist_ok=True)

    # Setup M2 rolling_2gate threshold with thr_pct=99 and a deliberate high p_abs=0.90 that would block if not decoupled
    m2_thr = tmp_path / "models_champion" / "MB_m2_match2_win_15_test_threshold.json"
    m2_thr.write_text(json.dumps({
        "thr_pct": 99.0,
        "p_abs": 0.90,
        "gate_mode": "rolling_2gate",
        "rolling_gate": {"submode": "smart_tier_rg", "window_days": 60},
        "best_gene": {"thr_pct": 99.0, "gate_mode": "rolling_2gate"},
    }), encoding="utf-8")

    # Setup M1 legacy threshold with thr_pct=95 and p_abs=0.60
    m1_thr = tmp_path / "models_champion" / "MB_m1_match2_win_572_test_threshold.json"
    m1_thr.write_text(json.dumps({
        "thr_pct": 95.0,
        "p_abs": 0.60,
        "gate_mode": "daily_z",
        "best_gene": {"thr_pct": 95.0, "gate_mode": "daily_z"},
    }), encoding="utf-8")

    # Mock ModelRegistry to point to our temp champions
    def fake_best_path(self, mod, st):
        if mod == "m2" and st == "match2":
            return str(tmp_path / "models_champion" / "MB_m2_match2_win_15_test.json")
        if mod == "m1" and st == "match2":
            return str(tmp_path / "models_champion" / "MB_m1_match2_win_572_test.json")
        return None

    monkeypatch.setattr("src.mlops.model_registry.ModelRegistry.get_best_model_path", fake_best_path)

    # Exact tie on M2 Top-1 ("07" and "19" both = 0.5100) -> ascending deterministic tie-break must pick "07"
    m2_probas = {f"{i:02d}": 0.4900 for i in range(100)}
    m2_probas["07"] = 0.5100
    m2_probas["19"] = 0.5100

    # M1 probas: 3 numbers >= 0.60
    m1_probas = {f"{i:02d}": 0.40 for i in range(100)}
    m1_probas["10"] = 0.70
    m1_probas["20"] = 0.65
    m1_probas["30"] = 0.61

    proba_dict = {
        "m2_match2": m2_probas,
        "m1_match2": m1_probas,
        "_gate_metadata": {
            "m2_match2": {
                "gate_mode": "rolling_2gate",
                "submode": "smart_tier_rg",
                "tier": "T2",
                "stake_multiplier": 2.0,
                "r_p1": 85.0,
                "r_raw_gap12": 90.0,
            }
        },
    }

    rows = build_signal_rows(proba_dict=proba_dict, m3_allocation=None, infer_date="2026-09-01")
    by_model = {r["model_name"]: r for r in rows}

    # M2: decoupled from p_abs=0.90 -> PENDING with strictly 1 number ("07"), tag has tier & multiplier
    assert by_model["m2_match2"]["status"] == "PENDING"
    assert json.loads(by_model["m2_match2"]["predicted_numbers"]) == ["07"]
    assert "T2" in by_model["m2_match2"]["tag"] and "2.0x" in by_model["m2_match2"]["tag"]

    # M1: legacy p_abs=0.60 still filters strictly -> picks ["10", "20", "30"] unchanged
    assert by_model["m1_match2"]["status"] == "PENDING"
    assert json.loads(by_model["m1_match2"]["predicted_numbers"]) == ["10", "20", "30"]


def test_live_sandbox_90d_parity(tmp_path, monkeypatch):
    # AC-S63-12 + CR1-REC-QA1/QA2: 90-day LIVE (model_inference + db_persistence) vs Sandbox (RealityGapEvaluator) 0-mismatch parity
    from src.pipeline.db_persistence import build_signal_rows
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache", exist_ok=True)
    hist_dir = tmp_path / "cache" / "rolling_gate_history"
    monkeypatch.setenv("ROLLING_GATE_HISTORY_DIR", str(hist_dir))
    monkeypatch.setenv("ROLLING_GATE_DISABLE_AUTO_BACKFILL", "1")

    cid = "MB_m2_match2_win_15_parity90"
    champ_path = tmp_path / "models_champion" / f"{cid}.json"
    champ_path.write_text("{}", encoding="utf-8")
    gene_cfg = {
        "thr_pct": 99.0,
        "gate_mode": "rolling_2gate",
        "legacy_grandfathered": True,
        "rolling_gate": {"submode": "smart_tier_rg", "window_days": 60, "min_warmup_days": 20},
        "best_gene": {"thr_pct": 99.0, "gate_mode": "rolling_2gate"},
    }
    (tmp_path / "models_champion" / f"{cid}_threshold.json").write_text(json.dumps(gene_cfg), encoding="utf-8")
    monkeypatch.setattr(
        "src.mlops.model_registry.ModelRegistry.get_best_model_path",
        lambda self, mod, st: str(champ_path) if (mod == "m2" and st == "match2") else None,
    )

    # Build 150 days (60d warmup + 90d eval) with deterministic varying scores & ties
    all_dates = pd.date_range("2026-07-01", periods=150, freq="D").strftime("%Y-%m-%d").tolist()
    warmup_dates, eval_dates = all_dates[:60], all_dates[60:]

    class ParityDeterministicBooster:
        feature_names = ["sig", "bias"]
        champion_path = str(champ_path)
        is_verification_model = True

        def _score(self, X):
            s = pd.to_numeric(X["sig"], errors="coerce").fillna(0.0).values
            b = pd.to_numeric(X["bias"], errors="coerce").fillna(0.0).values
            p1 = np.clip(0.48 + s * 0.01 + b * 0.001, 0.01, 0.99)
            return p1

        def predict(self, dmat):
            # Support both XGB DMatrix (in RealityGapEvaluator) and DataFrame
            if hasattr(dmat, "num_row"):
                raise AssertionError("Use predict_proba path in test")
            return self._score(dmat)

        def predict_proba(self, X):
            p1 = self._score(X)
            return np.column_stack([1.0 - p1, p1])

    booster = ParityDeterministicBooster()

    # Build 150d DataFrame and draws
    rng = np.random.default_rng(7)
    df_rows = []
    draws_eval = []
    warmup_hist = []
    for d_idx, d_str in enumerate(all_dates):
        top_num = (d_idx * 7) % 100
        second_num = (top_num + 13) % 100
        # Vary both top level and gap across days so T0/T1A/T1B/T2 all appear
        top_sig = 2.0 + float(rng.uniform(0.0, 1.5))
        gap_sig = 0.02 if (d_idx % 3 == 0) else 0.65
        day_sigs = np.linspace(0.0, 0.5, 100)
        day_sigs[top_num] = top_sig
        day_sigs[second_num] = top_sig - gap_sig
        # Add occasional exact tie on top-1 to test deterministic tie-break parity
        if d_idx % 17 == 0 and d_idx >= 60:
            tie_num = (top_num + 1) % 100
            day_sigs[tie_num] = top_sig
        for num in range(100):
            df_rows.append({"date": d_str, "number": num, "sig": float(day_sigs[num]), "bias": 1.0})

        if d_idx < 60:
            day_df_w = pd.DataFrame(df_rows[-100:]).astype({"sig": "float32", "bias": "float32"})
            p_arr = booster.predict_proba(day_df_w)[:, 1]
            desc = np.sort(p_arr)[::-1]
            warmup_hist.append({"date": d_str, "p1": float(desc[0]), "raw_gap12": float(desc[0] - desc[1])})
        else:
            hit_num = f"{top_num:02d}" if d_idx % 2 == 0 else "99"
            draws_eval.append({
                "date": d_str,
                "numbers": [hit_num, "88"],
                "prize_counts": {hit_num: 1, "88": 1},
                "special_2d": hit_num,
            })

    df_all = pd.DataFrame(df_rows)
    df_eval = df_all[df_all["date"].isin(set(eval_dates))].copy().reset_index(drop=True)

    # 1. Seed LIVE rolling history with exact 60d warmup
    rg_live = CausalRollingConfidenceGate(history_dir=str(hist_dir))
    for rec in warmup_hist:
        rg_live.upsert_history_record(cid, rec)

    live_decisions = {}
    for d_str in eval_dates:
        day_df = df_eval[df_eval["date"] == d_str].copy().reset_index(drop=True)
        nums = [f"{int(n):02d}" for n in day_df["number"].values]
        proba_dict = run_m1_m2_inference({"m2_match2": booster}, day_df, nums, infer_date=d_str)
        sig_rows = build_signal_rows(proba_dict=proba_dict, m3_allocation=None, infer_date=d_str)
        m2_row = [r for r in sig_rows if r["model_name"] == "m2_match2"][0]
        picks = json.loads(m2_row["predicted_numbers"])
        g_meta = proba_dict["_gate_metadata"]["m2_match2"]
        live_decisions[d_str] = {
            "active": m2_row["status"] == "PENDING",
            "picks": picks,
            "tier": g_meta["tier"],
            "stake_multiplier": float(g_meta["stake_multiplier"]),
        }

    # 2. Run Sandbox (RealityGapEvaluator) with same 60d warmup
    ev = RealityGapEvaluator(db_path=str(tmp_path / "none.db"), staging_dir=str(tmp_path / "models_champion"))
    sb_res = ev._run_real_inference_backtest(
        booster, df_eval, draws_eval, p_abs=0.0, cost=115.0, payout=400.0,
        stream="m2_match2", gene_data=gene_cfg, warmup_history=warmup_hist,
    )
    sb_by_date = {}
    for tk in sb_res["trade_log"]:
        sb_by_date.setdefault(tk["date"], []).append(tk)

    mismatches = []
    for d_str in eval_dates:
        lv = live_decisions[d_str]
        sb_tks = sb_by_date.get(d_str, [])
        sb_active = len(sb_tks) > 0
        sb_picks = [t["pair"][0] for t in sb_tks]
        if lv["active"] != sb_active or lv["picks"] != sb_picks:
            mismatches.append((d_str, lv, sb_tks))
        if sb_active:
            assert abs(sb_tks[0]["cost_vnd"] - 115_000.0 * lv["stake_multiplier"]) < 1e-6

    assert mismatches == []
    assert sb_res["days_with_action"] > 0
    assert any(d["tier"] == "T1B" and d["active"] for d in live_decisions.values())
    assert any(d["tier"] == "T2" and d["active"] and d["stake_multiplier"] == 2.0 for d in live_decisions.values())


def test_m2_win15_audit_pass():
    # AC-S63-13 + GAP-02 + CR1-REC-QA4: win_15_0129 promoted out of quarantine with thr_pct=99 across all 3 levels and PASS multi-hit audit
    champ_dir = Path("models_champion")
    model_path = champ_dir / "MB_m2_match2_win_15_0129_m2_match2.json"
    thr_path = champ_dir / "MB_m2_match2_win_15_0129_m2_match2_threshold.json"
    audit_path = champ_dir / "MB_m2_match2_win_15_0129_m2_match2_audit.json"

    assert model_path.exists(), "win_15_0129 model missing from models_champion/"
    assert thr_path.exists(), "win_15_0129 threshold.json missing from models_champion/"
    assert audit_path.exists(), "win_15_0129 audit.json missing from models_champion/"

    thr_data = json.loads(thr_path.read_text(encoding="utf-8"))
    assert float(thr_data["thr_pct"]) == 99.0
    assert float(thr_data["threshold_pct"]) == 99.0
    assert float(thr_data["gene"]["thr_pct"]) == 99.0
    assert float(thr_data["best_gene"]["thr_pct"]) == 99.0
    assert thr_data.get("gate_mode") == "rolling_2gate"
    assert thr_data.get("legacy_grandfathered") is True
    rg = thr_data.get("rolling_gate") or {}
    assert rg.get("submode") == "sniper_2gate"
    assert int(rg.get("window_days", 0)) == 60
    assert int(rg.get("min_warmup_days", 0)) == 20
    assert float(rg.get("p1_min_pct", 0.0)) == 40.0
    assert float(rg.get("raw_gap12_min_pct", 0.0)) == 50.0
    assert int((rg.get("pilot_guard") or {}).get("lose_streak_limit", 0)) == 6

    audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
    assert audit_data.get("status") == "PASS"
    assert audit_data.get("production_safe") is True
    assert audit_data.get("audit_version") in ("v2", "v2.0")
    issues_joined = " ".join(str(x) for x in (audit_data.get("issues") or []))
    assert "SCHEMA_DRIFT" not in issues_joined
    assert "MISSING" not in issues_joined
    sb = audit_data.get("sandbox_simulated") or {}
    assert float(sb.get("pnl", 0.0)) > 0.0
    assert float(sb.get("nhay_rate", 0.0)) >= 1.0
    assert int(sb.get("trades", 0)) > 0
    # CR1-REC-QA4: verify streak <= 9 and DD <= 2*MaxDD_OOS via ledger tickets
    tickets = (audit_data.get("ledger") or {}).get("tickets") or []
    assert len(tickets) == int(sb.get("trades", 0))
    cur_streak, max_streak = 0, 0
    for tk in tickets:
        if tk.get("hit"):
            cur_streak = 0
        else:
            cur_streak += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
    assert max_streak <= 9


def test_m2_trade_champions_active():
    # AC-S63-14: m2_match2 enabled in trade_champions.json and ModelRegistry resolves win_15_0129
    from src.mlops.model_registry import ModelRegistry

    cfg_path = Path("config/trade_champions.json")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    selected = cfg.get("selected_models") or []
    assert "m2_match2" in selected
    assert "m1_match2" in selected
    assert "m3_match2" in selected

    quarantined_ids = {q.get("model") for q in (cfg.get("quarantined") or []) if isinstance(q, dict)}
    assert "MB_m2_match2_win_15_0129_m2_match2" not in quarantined_ids

    reg = ModelRegistry()
    best_m2 = reg.get_best_model_path("m2", "match2")
    assert best_m2 is not None
    assert Path(best_m2).stem == "MB_m2_match2_win_15_0129_m2_match2"
    assert "quarantine" not in best_m2.replace("\\", "/")


def test_m2_pure_astro_restored():
    # AC-S63-16: resolve_schema_profile_columns('m2', cols, 'v2.7_m2_pure') restores all 10 ASTRO_CORE cols (>= 43 cols total)
    from src.strategy.trainers.base_stream_trainer import (
        _META_AND_TARGET_COLS,
        _PURE_BASE_ANCHORS,
        resolve_schema_profile_columns,
    )

    m2_global_stub = [
        f"m2_global_{sub}"
        for sub in (
            "BZ-Time_current", "BZ-Time_lag1", "BZ-Time_lag2", "BZ-Time_lag3", "BZ-Time_hit_rate_3d",
            "MH-Time_current", "MH-Time_lag1", "MH-Time_lag2", "MH-Time_lag3", "MH-Time_hit_rate_3d",
            "QM-Time_current", "QM-Time_lag1", "QM-Time_lag2", "QM-Time_lag3", "QM-Time_hit_rate_3d",
            "num_rel_day_binhhoa", "num_rel_day_sinhnhap", "num_rel_day_sinhxuat",
            "num_rel_day_khacnhap", "num_rel_day_khacxuat",
            "qm_in_zhifu_palace", "qm_in_zhishi_palace", "qm_in_kongwang",
        )
    ] + ["m2_ziwei_major_star_score"]
    astro_10 = [
        "bazi_day_stem", "bazi_day_branch", "bazi_hour_stem", "bazi_hour_branch",
        "bazi_day_element", "tiet_khi_sin", "tiet_khi_cos",
        "qimen_ju", "qimen_duty_star", "qimen_duty_door",
    ]
    sample_cols = (
        ["date", "number", "match_2_hits", "m2_071f337bdebd6ee8_BZ-Time_current"]
        + m2_global_stub
        + astro_10
        + ["gan_ratio", "max_gan", "freq_7", "freq_30", "nhip_zscore", "regime_dim_0", "regime_dim_1", "regime_dim_3", "regime_dim_9"]
    )
    res = resolve_schema_profile_columns("m2", sample_cols, schema_profile="v2.7_m2_pure")
    assert len(res) >= 43
    for col in astro_10:
        assert col in res, f"Missing ASTRO_CORE col {col} in v2.7_m2_pure"
    assert "m2_071f337bdebd6ee8_BZ-Time_current" not in res
    assert not any(c in _META_AND_TARGET_COLS for c in res)


def test_m2_signal_full_and_cemetery_bump():
    # AC-S63-17 + GAP-01: v2.7_m2_signal_full registered in VALID_SCHEMAS + resolve_schema_profile_columns + Cemetery s63_v29
    from src.data.feature_cache import VALID_SCHEMAS
    from src.strategy.trainers.base_stream_trainer import (
        CemeteryAwareSampler,
        _META_AND_TARGET_COLS,
        _resolve_sprint60_allowlists,
        resolve_schema_profile_columns,
    )

    assert "v2.7_m2_signal_full" in VALID_SCHEMAS
    assert CemeteryAwareSampler.CURRENT_RULE_VERSION == "s63_v29_m2_rolling_gate"

    _, allowed_schemas = _resolve_sprint60_allowlists({
        "sprint60": {
            "model_family_allowlist": ["xgb_binary"],
            "schema_profile_allowlist": ["v2.7_m2_pure", "v2.7_m2_signal_full"],
        }
    })
    assert "v2.7_m2_signal_full" in allowed_schemas

    astro_10 = [
        "bazi_day_stem", "bazi_day_branch", "bazi_hour_stem", "bazi_hour_branch",
        "bazi_day_element", "tiet_khi_sin", "tiet_khi_cos",
        "qimen_ju", "qimen_duty_star", "qimen_duty_door",
    ]
    sample_cols = (
        ["date", "number", "match_2_hits", "m2_global_BZ-Time_current", "m2_071f337bdebd6ee8_BZ-Time_current"]
        + astro_10
        + [f"regime_dim_{i}" for i in range(16)]
        + ["gan_ratio", "max_gan", "freq_7", "freq_30", "nhip_zscore", "cs_z_gan_ratio", "rx_dim0_x_cs_z_gan_ratio"]
    )
    res_full = resolve_schema_profile_columns("m2", sample_cols, schema_profile="v2.7_m2_signal_full")
    for expected in ("m2_global_BZ-Time_current", "m2_071f337bdebd6ee8_BZ-Time_current", "bazi_day_stem", "qimen_duty_door", "regime_dim_15", "gan_ratio", "cs_z_gan_ratio", "rx_dim0_x_cs_z_gan_ratio"):
        assert expected in res_full
    assert not any(c in _META_AND_TARGET_COLS for c in res_full)


def test_m2_optuna_search_space_lock():
    # AC-S63-19 + GAP-04: evolution_engine.yaml sprint63.m2_match2 + rolling_2gate allowed in gate choices
    import yaml
    from src.strategy.trainers.base_stream_trainer import (
        _resolve_sprint60_gate_search_choices,
        _resolve_sprint63_stream_overrides,
    )

    cfg = yaml.safe_load(Path("config/evolution_engine.yaml").read_text(encoding="utf-8"))
    s63 = cfg.get("sprint63") or {}
    m2_ov = s63.get("m2_match2") or {}
    assert [int(x) for x in (m2_ov.get("thr_pct_choices") or [])] == [99]
    g_modes = list(m2_ov.get("gate_mode_allowlist") or [])
    assert "rolling_2gate" in g_modes
    assert "daily_z" not in g_modes
    fam_prio = list(m2_ov.get("model_family_priority") or m2_ov.get("model_family_allowlist") or [])
    assert fam_prio[0] == "catboost_poisson"
    er_choices = list(m2_ov.get("element_router_mode_choices") or [])
    assert er_choices[0] == "soft_boost"

    # GAP-04: _resolve_sprint60_gate_search_choices accepts rolling_2gate
    g_res = _resolve_sprint60_gate_search_choices({"sprint60": {"gate_mode_allowlist": ["rolling_2gate", "raw_gap12"]}})
    assert "rolling_2gate" in g_res["gate_mode_allowlist"]

    # Stream override helper scoped strictly to m2_match2 (M1/M3 untouched)
    ov_m2 = _resolve_sprint63_stream_overrides(cfg, module_name="m2", stream_name="match2")
    assert ov_m2.get("thr_pct_choices") == [99]
    assert "rolling_2gate" in ov_m2.get("gate_mode_allowlist", [])
    assert _resolve_sprint63_stream_overrides(cfg, module_name="m1", stream_name="match2") == {}
    assert _resolve_sprint63_stream_overrides(cfg, module_name="m3", stream_name="match2") == {}


def test_trainer_rolling_2gate_wfo(tmp_path, monkeypatch):
    # AC-S63-20 + GAP-03 + GAP-04: BaseStreamTrainer uses unscaled raw scores & causal warmup in WFO/Vault and persists rolling_gate metadata
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("models", exist_ok=True)

    # Create tiny trainer subclass with synthetic raw Poisson scores (predict_proba scaled to 1.0, raw in 2..8)
    class _PoissonRankingMockModel:
        objective_mode = "poisson"
        model_family = "catboost_poisson"
        feature_names = ["sig"]

        def predict_raw(self, X):
            return np.asarray(pd.to_numeric(X["sig"], errors="coerce").fillna(0.0).values, dtype=np.float64)

        def get_booster(self):
            class _Bst:
                def save_model(self, path):
                    Path(path).write_text("{}", encoding="utf-8")
                def get_score(self, importance_type="gain"):
                    return {"sig": 1.0}
            return _Bst()

        def predict_proba(self, X):
            # Simulate min-max per-day scaled probs where top1 is always 1.0 (GAP-03 trap!)
            raw = self.predict_raw(X)
            mn, mx = float(np.min(raw)), float(np.max(raw))
            p1 = np.ones_like(raw) if mx <= mn else (raw - mn) / (mx - mn)
            return np.column_stack([1.0 - p1, p1])

    class _DummyM2Trainer(BaseStreamTrainer):
        def __init__(self):
            self.module_name = "m2"
            self.stream_name = "match2"
            self.region = "MB"
            self.model = _PoissonRankingMockModel()
            self.feature_cols = ["sig"]
            self.encode_maps = {}
            self.scaler = None

        def prepare_data(self, df, target_col, fit_encoders=False, schema_profile=None):
            X = df[["sig"]].copy()
            y = pd.Series(df["match_2_hits"].values, index=df.index)
            return X, y

        def prepare_data_with_index(self, df, target_col, fit_encoders=False, schema_profile=None):
            X = df[["sig"]].copy()
            y = pd.Series(df["match_2_hits"].values, index=df.index)
            return X, y, df.index

    dates_all = pd.date_range("2026-08-01", periods=35, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for di, ds in enumerate(dates_all):
        top_sig = 3.0 + (di % 7) * 0.6
        gap_val = 0.05 if (di % 3 == 0) else 1.2
        sigs = np.linspace(0.1, 0.5, 100)
        sigs[10] = top_sig
        sigs[20] = top_sig - gap_val
        for num in range(100):
            rows.append({
                "date": ds, "number": num, "sig": float(sigs[num]),
                "match_2_hits": 1 if (num == 10 and gap_val > 0.5) else 0,
                "regime_dim_0": 0.1, "regime_dim_1": 0.2, "regime_dim_3": 0.1, "regime_dim_7": 0.1, "regime_dim_9": 0.2,
            })
    df_all = pd.DataFrame(rows)

    class _MockSoftRouter:
        router_mode = "soft_boost"

        def apply_to_number_scores(self, numbers, raw_scores, day_pred):
            s = np.asarray(raw_scores, dtype=np.float64).copy()
            s[0] += 0.01  # Slight adjustment preserves gradient
            return s, True, "OK"

    trainer = _DummyM2Trainer()
    params = {
        "thr_pct": 99,
        "gate_mode": "rolling_2gate",
        "regime_gate_axis": "off",
        "rolling_gate": {"submode": "sniper_2gate", "window_days": 60, "min_warmup_days": 20},
    }
    cutoff = dates_all[25]
    rg_gate, rg_cfg, rg_hist = trainer._create_rolling_gate_session(
        df_src=df_all[df_all["date"] < cutoff],
        cutoff_date=cutoff,
        params=params,
        element_router=_MockSoftRouter(),
        schema_profile="v2.7_m2_pure",
    )
    assert rg_gate is not None
    assert len(rg_hist) == 25
    # Verify GAP-03: p1 in warmup history is unscaled raw score (> 1.0), NOT clamped 1.0!
    assert max(r["p1"] for r in rg_hist) > 2.5

    # Now evaluate a high-conviction day (di=26: gap_val=1.2) vs low-conviction day (di=27: gap_val=0.05)
    eval_pass_df = df_all[df_all["date"] == dates_all[26]].copy()
    raw_pass = trainer.predict_raw_safe(eval_pass_df[["sig"]])
    probs_pass = trainer.predict_proba_safe(eval_pass_df[["sig"]])
    mask_pass, _ = trainer._apply_daily_l1_selection(
        day_preds=probs_pass,
        day_raw_preds=raw_pass,
        day_df_slice=eval_pass_df,
        params=params,
        gate_thresholds={},
        thr_pct=99.0,
        element_router=_MockSoftRouter(),
        element_ctx_row={"date": dates_all[26]},
        rolling_gate=rg_gate,
        rolling_cfg=rg_cfg,
        rolling_history=rg_hist,
        day_date_str=dates_all[26],
    )
    assert len(rg_hist) == 26

    # Check _save_swarm_champion_with_audit persists rolling_gate metadata block
    trainer.save_model = lambda path: Path(path).write_text("{}", encoding="utf-8")
    save_gene = dict(params)
    trainer._save_swarm_champion_with_audit(
        oos_pnl=100.0,
        oos_log=[{"date": dates_all[26], "number": "10", "proba": 0.99, "hit": True, "cost": 115.0, "pnl": 285.0}],
        gene=save_gene,
        df_full=df_all.iloc[:30],
        n_folds=2,
        schema_hash="sh63",
        gene_hash="gh63",
        gate_metrics={"gate_mode": "rolling_2gate", "regime_gate_axis": "off", "feature_schema_version": "v2.7_m2_pure"},
    )
    thr_files = list(Path("models_champion").glob("*_threshold.json"))
    assert len(thr_files) == 1
    saved_meta = json.loads(thr_files[0].read_text(encoding="utf-8"))
    assert saved_meta.get("gate_mode") == "rolling_2gate"
    assert isinstance(saved_meta.get("rolling_gate"), dict)
    assert saved_meta["rolling_gate"].get("submode") == "sniper_2gate"
    assert len(mask_pass) == 100


def test_cloud_payload_guard(tmp_path, monkeypatch):
    # AC-S63-21 + CR1-REC-QA1: HubClient _package_dataset < 500MB, 0 forbidden files, excludes cache/rolling_gate_history/
    import sqlite3
    import zipfile
    from src.mlops.hub_client import _package_dataset

    monkeypatch.chdir(tmp_path)
    os.makedirs("config", exist_ok=True)
    os.makedirs("src/strategy/trainers", exist_ok=True)
    os.makedirs("docs/data", exist_ok=True)
    os.makedirs("cache/rolling_gate_history", exist_ok=True)
    os.makedirs("cache/features", exist_ok=True)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("models", exist_ok=True)

    conn = sqlite3.connect("dinhso.db")
    conn.execute("CREATE TABLE draws (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()

    Path("payout_config.json").write_text("{}", encoding="utf-8")
    Path("config/evolution_engine.yaml").write_text("sprint63: {}", encoding="utf-8")
    Path("src/strategy/trainers/base_stream_trainer.py").write_text("# stub", encoding="utf-8")

    # Populate forbidden files + rolling_gate_history buffer
    Path("cache/rolling_gate_history/MB_m2_match2_win_15_0129_m2_match2.jsonl").write_text('{"date":"2026-11-29"}\n', encoding="utf-8")
    Path("cache/features/big.parquet").write_bytes(b"parquet")
    Path("models_champion/valid_model.json").write_text("{}", encoding="utf-8")
    Path("models_champion/valid_model.joblib").write_bytes(b"jb")
    Path("models_champion/valid_model.pkl").write_bytes(b"pkl")
    Path("models_champion/bad_oos_audit.jsonl").write_text('{"x":1}\n', encoding="utf-8")
    Path("models_champion/bad_cache.db").write_bytes(b"db")
    Path("models_champion/bad_notes.txt").write_text("txt", encoding="utf-8")
    with open("models_champion/huge_55mb.json", "wb") as hf:
        hf.seek(55 * 1024 * 1024)
        hf.write(b" ")

    export_dir = _package_dataset()
    zip_path = Path(export_dir) / "dinhso_core.zip"
    assert zip_path.exists()
    assert zip_path.stat().st_size < 500 * 1024 * 1024

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = [n.replace("\\", "/") for n in zf.namelist()]
        champ_entries = [n for n in names if n.startswith("models_champion/")]
        assert "models_champion/valid_model.json" in champ_entries
        assert "models_champion/valid_model.joblib" in champ_entries
        assert "models_champion/valid_model.pkl" in champ_entries
        assert not any(n.endswith((".jsonl", ".db", ".sqlite", ".txt", ".log", ".zip")) for n in champ_entries)
        assert not any("huge_55mb" in n for n in champ_entries)
        assert not any("rolling_gate_history" in n for n in names)
        assert not any(n.startswith("cache/features/") for n in names)


def test_cio_multi_hit_ev_scan(tmp_path):
    # AC-S63-22: compute_p_abs scans percentiles 5..90 maximizing multi-hit EV/Sharpe rather than early breaking at P5
    from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor

    advisor = CIOConfidenceAdvisor(cache_path=str(tmp_path / "cio.json"))

    trades = []
    # 70 low-conviction trades (~30% binary win -> passes P5 breakeven=0.29, small EV=+5)
    for i in range(70):
        p = 0.5000 + i * 0.0001
        hit = (i % 10 in (0, 3, 6))  # 30% win
        pnl = 285.0 if hit else -115.0
        trades.append({"hit": hit, "raw_hit_count": 1 if hit else 0, "pnl": pnl, "proba": p, "allocated": True, "date": "2026-10-01"})

    # 30 high-conviction multi-hit trades (2-3 nhay bursts -> much higher EV/Sharpe above p >= 0.515)
    for i in range(30):
        p = 0.5150 + i * 0.0005
        if i % 2 == 0:
            nhay = 2 if i % 4 == 0 else 1
            pnl = nhay * 400.0 - 115.0
            trades.append({"hit": True, "raw_hit_count": nhay, "pnl": pnl, "proba": p, "allocated": True, "date": "2026-10-15"})
        else:
            trades.append({"hit": False, "raw_hit_count": 0, "pnl": -115.0, "proba": p, "allocated": True, "date": "2026-10-15"})

    advisor._load_oos_trades = lambda stream, lookback_months=3, eval_holdout_days=30, active_champion_id=None: trades
    res = advisor.compute_p_abs("m2_match2", min_sample_size=20, eval_holdout_days=0)
    assert res["method"] == "oos_multi_hit_ev_scan"
    # Verify pct=70 EV/Sharpe optimum cleanly excludes all 70 low-EV trades (<=0.5069), rejecting P5 (~0.5005)
    assert res["p_abs"] > 0.5069, f"Expected threshold excluding low-EV regime (>0.5069), got {res['p_abs']}"
    assert sum(1 for t in trades if t["proba"] >= res["p_abs"]) == 30
    assert res["p_abs"] < 0.99


def test_cio_non_regression(tmp_path, monkeypatch):
    # AC-S63-24: run_full_advisory preserves valid m1_match2 & m3_match2 cache entries and respects rolling_2gate
    from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor

    cache_path = tmp_path / "cio_confidence_thresholds.json"
    seed_cache = {
        "m1_match2": {"p_abs": 0.5043, "method": "oos_multi_hit_ev_scan", "n_trades": 120, "champion_id": "MB_m1_match2_win_572_0205_m1_match2"},
        "m3_match2": {"p_abs": 0.5032, "method": "oos_multi_hit_ev_scan", "n_trades": 95, "champion_id": "MB_m3_match2_win_207_0421_m3_match2"},
    }
    cache_path.write_text(json.dumps(seed_cache), encoding="utf-8")

    advisor = CIOConfidenceAdvisor(cache_path=str(cache_path))
    monkeypatch.setattr(advisor, "_load_oos_trades", lambda *a, **kw: [])
    monkeypatch.setattr(advisor, "_resolve_active_champion_id", lambda st: {
        "m1_match2": "MB_m1_match2_win_572_0205_m1_match2",
        "m3_match2": "MB_m3_match2_win_207_0421_m3_match2",
        "m2_match2": "MB_m2_match2_win_15_0129_m2_match2",
    }.get(st))

    res = advisor.run_full_advisory(["m1_match2", "m3_match2", "m2_match2"])
    assert res["m1_match2"]["p_abs"] == pytest.approx(0.5043, abs=1e-6)
    assert res["m1_match2"]["stale_preserved"] is True
    assert res["m3_match2"]["p_abs"] == pytest.approx(0.5032, abs=1e-6)
    assert res["m3_match2"]["stale_preserved"] is True

    # Saved JSON retains both M1 and M3 without regression
    on_disk = json.loads(cache_path.read_text(encoding="utf-8"))
    assert on_disk["m1_match2"]["p_abs"] == pytest.approx(0.5043, abs=1e-6)
    assert on_disk["m3_match2"]["p_abs"] == pytest.approx(0.5032, abs=1e-6)


class FakeCausalRollingGate:
    """Hermetic fake gate confirming decoupled contract between inference and gate engine."""

    def __init__(self, forced_allowed: bool, tier: str, mult: float):
        self.forced_allowed = forced_allowed
        self.tier = tier
        self.mult = mult
        self.calls = []

    def load_history(self, champion_id: str):
        return [{"date": f"2026-09-{i + 1:02d}", "p1": 0.50 + i * 0.001, "raw_gap12": 0.01} for i in range(25)]

    def evaluate(self, infer_date: str, preds_arr, cfg=None, history=None, champion_id=None, auto_upsert=True):
        self.calls.append((infer_date, champion_id, auto_upsert))
        return {
            "allowed": self.forced_allowed,
            "tier": self.tier,
            "stake_multiplier": self.mult if self.forced_allowed else 0.0,
            "reason": "OK" if self.forced_allowed else f"ROLLING_2GATE_{self.tier}_BLOCKED",
            "p1": 0.65,
            "raw_gap12": 0.05,
            "r_p1": 80.0 if self.forced_allowed else 10.0,
            "r_raw_gap12": 75.0 if self.forced_allowed else 10.0,
            "warmup_days": 25,
            "submode": "sniper_2gate",
        }


def test_fake_causal_rolling_gate_interface(tmp_path, monkeypatch):
    # CR1-REC-QA1: FakeCausalRollingGate validates clean decoupled inference->db contract
    from src.pipeline.db_persistence import build_signal_rows
    from src.pipeline.model_inference import run_m1_m2_inference

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    cid = "MB_m2_match2_win_15_fakegate"
    m_path = tmp_path / "models_champion" / f"{cid}.json"
    m_path.write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / f"{cid}_threshold.json").write_text(
        json.dumps({"thr_pct": 99.0, "gate_mode": "rolling_2gate", "legacy_grandfathered": True}),
        encoding="utf-8",
    )

    class _MockM2:
        feature_names = ["f1"]
        champion_path = str(m_path)
        is_verification_model = True

        def predict_proba(self, X):
            n = len(X)
            p1 = np.linspace(0.40, 0.70, n)
            return np.column_stack([1.0 - p1, p1])

    day_df = pd.DataFrame({"date": ["2026-11-29"] * 100, "number": list(range(100)), "f1": np.linspace(0.0, 1.0, 100)})
    nums = [f"{i:02d}" for i in range(100)]

    # 1. Fake allow T2
    fake_allow = FakeCausalRollingGate(True, "T2", 1.0)
    monkeypatch.setattr("src.strategy.rolling_confidence_gate.CausalRollingConfidenceGate", lambda *a, **kw: fake_allow)
    p_allow = run_m1_m2_inference({"m2_match2": _MockM2()}, day_df, nums, infer_date="2026-11-29")
    rows_allow = build_signal_rows(p_allow, infer_date="2026-11-29")
    m2_allow = [r for r in rows_allow if r["model_name"] == "m2_match2"][0]
    assert m2_allow["status"] == "PENDING"
    assert len(json.loads(m2_allow["predicted_numbers"])) == 1
    assert len(fake_allow.calls) == 1

    # 2. Fake block T0
    fake_block = FakeCausalRollingGate(False, "T0", 0.0)
    monkeypatch.setattr("src.strategy.rolling_confidence_gate.CausalRollingConfidenceGate", lambda *a, **kw: fake_block)
    p_blk = run_m1_m2_inference({"m2_match2": _MockM2()}, day_df, nums, infer_date="2026-11-29")
    rows_blk = build_signal_rows(p_blk, infer_date="2026-11-29")
    m2_blk = [r for r in rows_blk if r["model_name"] == "m2_match2"][0]
    assert m2_blk["status"] == "NO_TRADE"
    assert json.loads(m2_blk["predicted_numbers"]) == []


def test_m1_m3_byte_identical_with_rolling_gate_enabled(tmp_path, monkeypatch):
    # AC-S63-12 / Non-Regression [CR1-REC-M3]: Enabling M2 rolling_2gate leaves m1_match2 and m3_match2 byte-identical
    from src.pipeline.db_persistence import build_signal_rows
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.strategy.rolling_confidence_gate import CausalRollingConfidenceGate

    monkeypatch.chdir(tmp_path)
    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache", exist_ok=True)
    hist_dir = tmp_path / "cache" / "rolling_gate_history"
    monkeypatch.setenv("ROLLING_GATE_HISTORY_DIR", str(hist_dir))
    monkeypatch.setenv("ROLLING_GATE_DISABLE_AUTO_BACKFILL", "1")
    monkeypatch.setenv("CONFIDENCE_DISABLE_FALLBACK", "1")

    # Setup static M1 and M3 champions plus rolling M2 champion
    specs = {
        "m1_match2": ("MB_m1_match2_win_572_test", {"thr_pct": 99.0, "p_abs": 0.5043, "best_gene": {"thr_pct": 99.0}, "legacy_grandfathered": True}),
        "m3_match2": ("MB_m3_match2_win_207_test", {"thr_pct": 99.0, "p_abs": 0.5032, "best_gene": {"thr_pct": 99.0}, "legacy_grandfathered": True}),
        "m2_match2": ("MB_m2_match2_win_15_test", {"thr_pct": 99.0, "gate_mode": "rolling_2gate", "rolling_gate": {"submode": "sniper_2gate", "window_days": 60, "min_warmup_days": 20}, "best_gene": {"thr_pct": 99.0}, "legacy_grandfathered": True}),
    }
    models = {}
    for sk, (cid, meta) in specs.items():
        mp = tmp_path / "models_champion" / f"{cid}.json"
        mp.write_text("{}", encoding="utf-8")
        (tmp_path / "models_champion" / f"{cid}_threshold.json").write_text(json.dumps(meta), encoding="utf-8")
        (tmp_path / "models_champion" / f"{cid}_audit.json").write_text(json.dumps({"production_safe": True, "status": "PASS", "audit_version": "v2", "ledger": {"total_pnl": 1000}}), encoding="utf-8")

        class _Det:
            def __init__(self, cp, seed_off):
                self.champion_path = cp
                self.feature_names = ["f1"]
                self.is_verification_model = True
                self.seed_off = seed_off

            def predict_proba(self, X):
                v = pd.to_numeric(X["f1"], errors="coerce").fillna(0.0).values
                p1 = np.clip(0.45 + 0.08 * v + self.seed_off, 0.01, 0.99)
                return np.column_stack([1.0 - p1, p1])

        models[sk] = _Det(str(mp), 0.01 if sk == "m1_match2" else (0.02 if sk == "m3_match2" else 0.03))

    rg = CausalRollingConfidenceGate(history_dir=str(hist_dir))
    for i in range(30):
        rg.upsert_history_record("MB_m2_match2_win_15_test", {"date": f"2026-10-{i + 1:02d}", "p1": 0.49 + i * 0.002, "raw_gap12": 0.002})

    day_df = pd.DataFrame({"date": ["2026-11-29"] * 100, "number": list(range(100)), "f1": np.linspace(0.0, 1.0, 100)})
    nums = [f"{i:02d}" for i in range(100)]

    def _run_pair(active_dict):
        pd_res = run_m1_m2_inference(active_dict, day_df.copy(), nums, infer_date="2026-11-29")
        rows = build_signal_rows(pd_res, infer_date="2026-11-29")
        return {
            r["model_name"]: {k: v for k, v in r.items() if k != "created_at"}
            for r in rows
            if r["model_name"] in ("m1_match2", "m3_match2")
        }

    base_out = _run_pair({"m1_match2": models["m1_match2"], "m3_match2": models["m3_match2"]})
    with_m2_out = _run_pair(models)
    assert json.dumps(base_out, sort_keys=True) == json.dumps(with_m2_out, sort_keys=True)


def test_leakage_scan_legacy_m2_compat_shim(tmp_path):
    """QA-Pro fix: leakage_scan.prepare_champion_dmatrix_frame applies SSoT M2 compat shim without hiding real missing columns."""
    from src.scripts.leakage_scan import prepare_champion_dmatrix_frame

    class _FakeLegacyM2Booster:
        def __init__(self, fnames):
            self.feature_names = fnames

    day_df = pd.DataFrame(
        {
            "date": ["2026-11-29", "2026-11-29"],
            "number": ["00", "01"],
            "m2_global_BZ-Time_lag1": [1.0, 0.0],
            "m2_global_BZ-Time_lag2": [0.5, 0.25],
            "m2_global_BZ-Time_lag3": [0.0, 1.0],
            "m2_global_BZ-Time_hit_rate_3d": [0.5, 0.4],
        }
    )
    booster_ok = _FakeLegacyM2Booster([
        "m2_134a4cdb3175ccf1_BZ-Time_lag1",
        "m2_134a4cdb3175ccf1_BZ-Time_hit_rate_3d",
        "m2_134a4cdb3175ccf1_BZ-Time_sinh_count",
        "pca_dim_0",
    ])
    X_ok, missing_ok, pca_ok = prepare_champion_dmatrix_frame(
        day_df, booster_ok, str(tmp_path / "MB_m2_match2_win_15_test.json")
    )
    assert missing_ok == []
    assert pca_ok == ["pca_dim_0"]
    assert list(X_ok["m2_134a4cdb3175ccf1_BZ-Time_lag1"]) == [1.0, 0.0]

    booster_bad = _FakeLegacyM2Booster([
        "m2_134a4cdb3175ccf1_BZ-Time_lag1",
        "genuinely_missing_feature",
    ])
    _, missing_bad, _ = prepare_champion_dmatrix_frame(
        day_df, booster_bad, str(tmp_path / "MB_m2_match2_win_15_bad.json")
    )
    assert missing_bad == ["genuinely_missing_feature"]


def test_inner_cv_rolling_2gate_with_none_self_model(tmp_path, monkeypatch):
    """Cloud Kaggle regression fix: _inner_cv with self.model=None & rolling_2gate scores warmup using _last_inner_model without AttributeError."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    monkeypatch.chdir(tmp_path)
    dates_all = pd.date_range("2026-06-01", periods=105, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for di, ds in enumerate(dates_all):
        for num in range(12):
            sig = 0.9 if num == (di % 12) else 0.1 + 0.02 * num
            rows.append({
                "date": ds,
                "number": f"{num:02d}",
                "sig": sig,
                "sig_dc": float(di % 5),
                "match_2_hits": 1 if num == (di % 12) else 0,
                "regime_dim_0": 0.1,
                "regime_dim_1": 0.2,
                "regime_dim_3": 0.1,
                "regime_dim_7": 0.1,
                "regime_dim_9": 0.2,
            })
    df_all = pd.DataFrame(rows)

    class _InnerTrainer(BaseStreamTrainer):
        def __init__(self):
            self.module_name = "m2"
            self.stream_name = "match2"
            self.region = "MB"
            self.model = None
            self.feature_cols = ["sig", "sig_dc"]
            self.encode_maps = {}
            self.scaler = None
            self._date_constant_cols = ["sig_dc"]

        def get_hyperparams(self):
            return {"n_estimators": 8, "max_depth": 2}

        def prepare_data(self, df, target_col, fit_encoders=False, schema_profile=None):
            return df[["sig", "sig_dc"]].copy(), pd.Series(df["match_2_hits"].values, index=df.index)

        def prepare_data_with_index(self, df, target_col, fit_encoders=False, schema_profile=None):
            return df[["sig", "sig_dc"]].copy(), pd.Series(df["match_2_hits"].values, index=df.index), df.index

    trainer = _InnerTrainer()
    # 1. Fail-closed when both self.model and model_override are None
    _, _, empty_hist = trainer._create_rolling_gate_session(
        df_src=df_all,
        cutoff_date="2026-08-15",
        params={"gate_mode": "rolling_2gate"},
        target_col="match_2_hits",
        model_override=None,
    )
    assert empty_hist == []

    # 2. _inner_cv succeeds with xgb_poisson (count objective drops sig_dc) and binary fallback
    for fam in ("xgb_poisson", None):
        params = {
            "thr_pct": 90,
            "gate_mode": "rolling_2gate",
            "regime_gate_axis": "off",
            "element_router_mode": "off",
            "model_family": fam,
            "n_estimators": 8,
            "max_depth": 2,
            "min_child_weight": 1,
            "lr": 0.1,
            "sub": 0.9,
            "col": 0.9,
            "lambda": 1.0,
        }
        res = trainer._inner_cv(
            df_all, "match_2_hits", params, cost=23000.0, win_payout=80000.0, n_inner=2, return_detail=True
        )
        assert isinstance(res, list) and len(res) >= 1
        assert trainer.model is None


def test_component_snapshot_respects_rolling_2gate_no_trade(tmp_path, monkeypatch):
    """Ensure rolling_2gate NO_TRADE blocks raw proba leak into LIVE portfolio snapshot, while T2 allows Top-1."""
    from src.strategy.portfolio.component_snapshot import (
        ComponentSnapshotStore,
        save_daily_component_snapshot,
    )

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    full_100 = {f"{i:02d}": 0.50 + (0.01 if i == 51 else i * 1e-5) for i in range(100)}

    snap_no_trade = save_daily_component_snapshot(
        infer_date="2026-11-30",
        proba_dict={
            "m2_match2": full_100,
            "_gate_metadata": {
                "m2_match2": {"gate_mode": "rolling_2gate", "tier": "T0", "stake_multiplier": 0.0}
            },
        },
        db_path=str(tmp_path / "missing.db"),
        snapshot_dir=str(tmp_path / "snaps_nt"),
    )
    loaded_nt = ComponentSnapshotStore(str(tmp_path / "snaps_nt")).load("2026-11-30")
    assert loaded_nt.components["m2_match2"].mode == "NO_TRADE"
    assert loaded_nt.components["m2_match2"].predictions == []
    assert loaded_nt.get_component_top_k("m2_match2", 4) == []

    snap_t2 = save_daily_component_snapshot(
        infer_date="2026-11-30",
        proba_dict={
            "m2_match2": full_100,
            "_gate_metadata": {
                "m2_match2": {"gate_mode": "rolling_2gate", "tier": "T2", "stake_multiplier": 1.0}
            },
        },
        db_path=str(tmp_path / "missing.db"),
        snapshot_dir=str(tmp_path / "snaps_t2"),
    )
    loaded_t2 = ComponentSnapshotStore(str(tmp_path / "snaps_t2")).load("2026-11-30")
    assert loaded_t2.components["m2_match2"].mode == "LIVE"
    assert loaded_t2.get_component_top_k("m2_match2", 1) == ["51"]


def test_resolve_p_abs_and_cio_respect_cio_override_disabled(tmp_path, monkeypatch):
    """When champion *_threshold.json sets cio_override_disabled=True (e.g. M1/M3 grandfathered),
    resolve_p_abs preserves the champion's calibrated threshold even when CIO cache has a matching champion_id override.
    """
    from src.pipeline.model_inference import resolve_p_abs

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CIO_P_ABS_M3_MATCH2", raising=False)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache").mkdir()

    c_path = tmp_path / "models_champion" / "MB_m3_match2_win_207_0421_m3_match2.json"
    c_path.write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / "MB_m3_match2_win_207_0421_m3_match2_threshold.json").write_text(
        json.dumps({"p_abs_oos_p10": 0.5025, "p_abs": 0.5025, "cio_override_disabled": True}),
        encoding="utf-8",
    )
    (tmp_path / "cache" / "cio_confidence_thresholds.json").write_text(
        json.dumps({
            "m3_match2": {
                "p_abs": 0.5044,
                "champion_id": "MB_m3_match2_win_207_0421_m3_match2",
                "computed_at": pd.Timestamp.now().isoformat(),
            }
        }),
        encoding="utf-8",
    )

    p_val, p_src = resolve_p_abs("m3_match2", best_champion_file=str(c_path))
    assert p_src == "champion_threshold_locked"
    assert pytest.approx(p_val, abs=1e-6) == 0.5025


def test_element_ctx_cache_does_not_poison_cross_fold_or_vault_dates(monkeypatch):
    """_resolve_element_ctx_map must prefer continuous _df_cache and invalidate when date coverage changes."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    dates_full = pd.date_range("2026-08-01", periods=15, freq="D").strftime("%Y-%m-%d").tolist()
    df_full = pd.DataFrame([{"date": d, "number": 10, "match_2_hits": 1} for d in dates_full])
    df_fold1_tr = df_full.iloc[:5].copy()
    df_fold1_va = df_full.iloc[5:10].copy()
    df_vault = df_full.iloc[10:].copy()

    build_calls = []

    def _fake_build(df_src):
        ds = sorted(df_src["date"].astype(str).str.slice(0, 10).unique())
        build_calls.append(ds)
        return {d: {"date": d} for d in ds}

    trainer_cached = BaseStreamTrainer.__new__(BaseStreamTrainer)
    trainer_cached.module_name = "m2"
    trainer_cached._df_cache = df_full
    monkeypatch.setattr(trainer_cached, "_build_element_ctx_map_for_df", _fake_build)

    # First call passes Fold-1 train slice, but _resolve_element_ctx_map promotes to continuous _df_cache
    ctx1 = trainer_cached._resolve_element_ctx_map(df_fold1_tr)
    assert len(build_calls) == 1
    assert build_calls[0] == dates_full
    assert set(df_vault["date"]).issubset(set(ctx1.keys()))

    # Subsequent Outer Val / Vault calls hit the valid continuous cache without extra rebuilds
    ctx_va = trainer_cached._resolve_element_ctx_map(df_fold1_va)
    ctx_vt = trainer_cached._resolve_element_ctx_map(df_vault)
    assert len(build_calls) == 1
    assert dates_full[-1] in ctx_vt and dates_full[6] in ctx_va

    # Without _df_cache, switching to disjoint Outer Val/Vault dates invalidates the old cache cleanly
    build_calls.clear()
    trainer_nocache = BaseStreamTrainer.__new__(BaseStreamTrainer)
    trainer_nocache.module_name = "m2"
    trainer_nocache._df_cache = None
    monkeypatch.setattr(trainer_nocache, "_build_element_ctx_map_for_df", _fake_build)

    ctx_tr_only = trainer_nocache._resolve_element_ctx_map(df_fold1_tr)
    assert len(build_calls) == 1
    assert set(ctx_tr_only.keys()) == set(df_fold1_tr["date"])

    ctx_va_only = trainer_nocache._resolve_element_ctx_map(df_fold1_va)
    assert len(build_calls) == 2
    assert set(ctx_va_only.keys()) == set(df_fold1_va["date"])


def test_inner_cv_and_outer_train_early_stopping_rounds_parity(monkeypatch):
    """Inner CV and Outer/Final train() must resolve identical early_stopping_rounds per family."""
    import src.strategy.trainers.sota_model_adapter as sma
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    assert sma.resolve_early_stopping_rounds("lgbm_poisson") == 40
    assert sma.resolve_early_stopping_rounds("catboost_poisson") == 40
    assert sma.resolve_early_stopping_rounds("xgb_binary") == 25
    assert sma.resolve_early_stopping_rounds("lgbm_poisson", 15) == 15

    recorded = []

    class _FakeAdapter:
        def __init__(self, model_family="xgb_binary", **kwargs):
            recorded.append(("adapter", model_family, kwargs.get("early_stopping_rounds")))
            self.objective_mode = sma.objective_mode_for_family(model_family)
            self.best_iteration = 10

        def fit(self, *args, **kwargs):
            return self

        def predict_raw(self, X):
            return np.full(len(X), 0.5, dtype=np.float64)

        def predict_proba(self, X):
            p = np.full(len(X), 0.5, dtype=np.float64)
            return np.column_stack([1.0 - p, p])

    monkeypatch.setattr(sma, "MultiFamilyModelAdapter", _FakeAdapter)

    X_tr = pd.DataFrame({"f1": [0.1, 0.2, 0.3, 0.4]}, index=[0, 1, 2, 3])
    y_tr = pd.Series([0, 1, 0, 1], index=[0, 1, 2, 3])
    X_ev = pd.DataFrame({"f1": [0.2, 0.3]}, index=[4, 5])
    y_ev = pd.Series([0, 1], index=[4, 5])
    df_tr = pd.DataFrame({"date": ["2026-08-01"] * 4, "match_2_hits": y_tr.values}, index=X_tr.index)
    df_ev = pd.DataFrame({"date": ["2026-08-02"] * 2, "match_2_hits": y_ev.values}, index=X_ev.index)

    for fam, expected_es in (("lgbm_poisson", 40), ("xgb_binary", 25)):
        recorded.clear()
        trainer = BaseStreamTrainer.__new__(BaseStreamTrainer)
        trainer.module_name = "m2"
        trainer.stream_name = "match2"
        trainer.is_hierarchical = False
        trainer._df_cache = None
        trainer._date_constant_cols = []
        trainer._compute_module_feature_weights = lambda cols: np.ones(len(cols), dtype=float)
        trainer.get_target_col = lambda: "match_2_hits"
        trainer.get_hyperparams = lambda f=fam: {"model_family": f, "objective_mode": sma.objective_mode_for_family(f)}
        trainer._save_encode_maps_snapshot = lambda: None

        trainer.train(X_tr, y_tr, X_ev, y_ev, loop_id=1)
        trainer._fit_and_predict_inner_fold(
            X_tr, y_tr, X_ev, y_ev,
            df_tr, df_ev, X_ev.index,
            {"model_family": fam, "objective_mode": sma.objective_mode_for_family(fam)},
            X_es=X_ev, y_es=y_ev, df_inner_es=df_ev, es_kept_idx=X_ev.index,
        )
        assert recorded == [("adapter", fam, expected_es), ("adapter", fam, expected_es)]
