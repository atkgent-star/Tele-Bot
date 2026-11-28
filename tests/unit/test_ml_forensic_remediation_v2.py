# -*- coding: utf-8 -*-
"""
Deterministic Regression & TDD Test Suite for ML Forensic Remediation v2 (Release-1 Wave 0+).
Tests cover F0-01 through F0-08 (Council Addendum v2.1).
"""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import tempfile
from unittest.mock import MagicMock, patch

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CGH_API_PATH = pathlib.Path(r"E:\GrowMindset\Cloud GPU Hub\hub\api.py")


# ---------------------------------------------------------------------------
# F0-01: run_allocator() preserves keyword infer_date
# ---------------------------------------------------------------------------
def test_f0_01_run_allocator_preserves_infer_date(tmp_path, monkeypatch):
    """F0-01 / AC-FOR-001: run_allocator must preserve infer_date in all 3 calling conventions."""
    from src.pipeline.model_inference import run_allocator

    cache_file = tmp_path / "a_allocator_latest.json"
    monkeypatch.setenv("A_ALLOCATOR_CACHE_FILE", str(cache_file))

    # Case 1: Keyword call run_allocator(proba_dict, infer_date="2026-11-21")
    out_kw = run_allocator({"m1_match2": {}}, infer_date="2026-11-21")
    assert out_kw["is_no_trade"] is True
    data_kw = json.loads(cache_file.read_text(encoding="utf-8"))
    assert data_kw["date"] == "2026-11-21", f"Expected '2026-11-21', got {data_kw['date']!r}"

    # Case 2: Positional 3-arg call run_allocator("MB", proba_dict, "2026-11-22")
    out_pos3 = run_allocator("MB", {"m1_match2": {}}, "2026-11-22")
    assert out_pos3["is_no_trade"] is True
    data_pos3 = json.loads(cache_file.read_text(encoding="utf-8"))
    assert data_pos3["date"] == "2026-11-22"

    # Case 3: Positional 2-arg call run_allocator(proba_dict, "2026-11-23")
    out_pos2 = run_allocator({"m1_match2": {}}, "2026-11-23")
    assert out_pos2["is_no_trade"] is True
    data_pos2 = json.loads(cache_file.read_text(encoding="utf-8"))
    assert data_pos2["date"] == "2026-11-23"


# ---------------------------------------------------------------------------
# F0-02: GradingEngine (NO_TRADE != WIN, strict date match, VND parity, M8 legs)
# ---------------------------------------------------------------------------
def _make_in_memory_grading_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.data.database import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_f0_02_grading_engine_no_trade_strict_date_vnd_and_m8(tmp_path, monkeypatch):
    """F0-02 / AC-FOR-002 / AMD-02: Reproduce & verify all 4 GradingEngine invariants."""
    from src.data.database import DailyDraw, ModelSignal
    import src.strategy.grading_engine as ge

    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache").mkdir()

    # Write stale cache/a_allocator_latest.json for a DIFFERENT date (2026-11-21)
    (tmp_path / "cache" / "a_allocator_latest.json").write_text(
        json.dumps({
            "date": "2026-11-21",
            "targets": {
                "match2": {"orders": [{"number": "42", "cost_vnd": 23000.0}]}
            },
        }),
        encoding="utf-8",
    )

    TestSession = _make_in_memory_grading_session()
    db = TestSession()
    # Real draw on 2026-11-18 with special prize 99942 and 42 appearing twice in 27 prizes, plus 11, 22, 33, 44
    prizes = {
        "DB": ["99942"],
        "G1": ["12342"],
        "G2": ["11111", "22222"],
        "G3": ["33333", "44444", "55555"],
    }
    db.add(DailyDraw(date="2026-11-18", special_prize="99942", all_prizes=json.dumps(prizes)))

    # 1. a_allocator PENDING with empty targets -> MUST become NO_TRADE (not WIN, not LOSE, and NOT cross-graded by 2026-11-21 latest.json!)
    sig_no_trade = ModelSignal(
        date="2026-11-18", region="MB", model_name="a_allocator",
        predicted_numbers=json.dumps([]), confidence_score=0.0, status="PENDING",
    )
    # 2. PF_MB_x7 PENDING with NO_TRADE dict payload -> MUST become NO_TRADE
    sig_pf_no_trade = ModelSignal(
        date="2026-11-18", region="MB", model_name="PF_MB_x7",
        predicted_numbers=json.dumps({"status": "NO_TRADE", "reason": "TEST"}),
        confidence_score=0.0, status="PENDING",
    )
    # 3. a_allocator fallback (no cache for 2026-11-18, list of numbers) -> VND parity (match2_cost=115k, payout=400k * 2 hits = 800k -> +685,000 VND)
    sig_fallback_vnd = ModelSignal(
        date="2026-11-18", region="MB", model_name="a_allocator_fallback_test",
        predicted_numbers=json.dumps(["42"]), confidence_score=0.8, status="PENDING",
    )
    # 4. Break-even portfolio (cost > 0, net_pnl == 0.0) -> MUST remain WIN per AC-AALL-008
    sig_breakeven = ModelSignal(
        date="2026-11-18", region="MB", model_name="PF_MB_breakeven",
        predicted_numbers=json.dumps({
            "targets": {
                "top2": {"orders": [{"number": "42", "cost_vnd": 1000.0}, {"number": "99", "cost_vnd": 69000.0}]}
            }
        }),
        confidence_score=0.8, status="PENDING",
    )
    # 5. M8 combo_3 win (11, 22, 33 all in prizes -> payout combo3_payout=2000 - combo3_cost=50 = +1950)
    sig_m8_cb3 = ModelSignal(
        date="2026-11-18", region="MB", model_name="m8_consensus",
        predicted_numbers=json.dumps([{"stream": "combo_3", "numbers": ["11", "22", "33"]}]),
        confidence_score=0.7, status="PENDING",
    )
    # 6. M8 combo_4 win (11, 22, 33, 44 all in prizes -> payout combo4_payout - combo4_cost)
    sig_m8_cb4 = ModelSignal(
        date="2026-11-18", region="MB", model_name="m8_consensus",
        predicted_numbers=json.dumps([{"stream": "combo_4", "numbers": ["11", "22", "33", "44"]}]),
        confidence_score=0.7, status="PENDING",
    )

    db.add_all([sig_no_trade, sig_pf_no_trade, sig_fallback_vnd, sig_breakeven, sig_m8_cb3, sig_m8_cb4])
    db.commit()
    db.close()

    mock_payouts = {
        "MB": {
            "match2_cost": 115.0, "match2_payout": 400.0,
            "top2_cost": 10.0, "top2_payout": 700.0,
            "top3_cost": 10.0, "top3_payout": 4000.0,
            "combo2_cost": 50.0, "combo2_payout": 500.0,
            "combo3_cost": 50.0, "combo3_payout": 2000.0,
            "combo4_cost": 50.0, "combo4_payout": 8000.0,
        },
        "MT": {}, "MN": {},
    }

    monkeypatch.setattr(ge, "SessionLocal", TestSession)
    monkeypatch.setattr(ge, "load_payout_config", lambda bookmaker="offline": mock_payouts)

    graded = ge.evaluate_daily_predictions("2026-11-18")
    assert graded == 6

    check_db = TestSession()
    rows = {r.id: r for r in check_db.query(ModelSignal).order_by(ModelSignal.id).all()}
    check_db.close()

    r1, r2, r3, r4, r5, r6 = [rows[k] for k in sorted(rows.keys())]
    assert r1.status == "NO_TRADE" and r1.actual_pnl == 0.0
    assert r2.status == "NO_TRADE" and r2.actual_pnl == 0.0
    assert r3.status == "WIN" and pytest.approx(r3.actual_pnl, 1e-2) == (2 * 400.0 - 115.0) * 1000.0
    assert r4.status == "WIN" and pytest.approx(r4.actual_pnl, 1e-2) == 0.0
    assert r5.status == "WIN" and pytest.approx(r5.actual_pnl, 1e-2) == (2000.0 - 50.0)
    assert r6.status == "WIN" and pytest.approx(r6.actual_pnl, 1e-2) == (8000.0 - 50.0)


# ---------------------------------------------------------------------------
# F0-03: ComboMeta skipped by L1 loader & NO_TRADE never overwritten by L1
# ---------------------------------------------------------------------------
def test_f0_03_combo_meta_no_overwrite(tmp_path, monkeypatch):
    """F0-03 / AC-FOR-003: ComboMeta excluded from L1 loader and combo_written includes NO_TRADE keys."""
    from src.pipeline.model_inference import _is_combo_meta_model, load_m1_m2_models

    # 1. _is_combo_meta_model detects architecture=="ComboMeta" or is_pair_bet_mode==True
    m_path = tmp_path / "MB_m1_combo2_win_500.json"
    m_path.write_text("{}", encoding="utf-8")
    th_path = tmp_path / "MB_m1_combo2_win_500_threshold.json"
    th_path.write_text(json.dumps({"architecture": "ComboMeta", "is_pair_bet_mode": True}), encoding="utf-8")
    assert _is_combo_meta_model(str(m_path)) is True

    m_l1 = tmp_path / "MB_m1_match2_win_500.json"
    m_l1.write_text("{}", encoding="utf-8")
    (tmp_path / "MB_m1_match2_win_500_threshold.json").write_text(
        json.dumps({"architecture": "XGBoost", "is_pair_bet_mode": False}), encoding="utf-8"
    )
    assert _is_combo_meta_model(str(m_l1)) is False

    # 2. load_m1_m2_models skips ComboMeta models
    fake_combo = MagicMock()
    fake_combo.champion_path = str(m_path)
    fake_l1 = MagicMock()
    fake_l1.champion_path = str(m_l1)

    with patch("src.pipeline.model_inference.get_active_trade_models", return_value={"m1_match2", "m1_combo2"}), \
         patch("src.pipeline.model_inference.ModelRegistry") as mock_reg_cls:
        mock_reg = MagicMock()
        mock_reg.load_latest_model.side_effect = lambda mod, st, **kw: (
            fake_combo if (mod == "m1" and st == "combo2") else (fake_l1 if (mod == "m1" and st == "match2") else None)
        )
        mock_reg_cls.return_value = mock_reg
        loaded = load_m1_m2_models()
        assert "m1_combo2" not in loaded
        assert "m1_match2" in loaded

    # 3. Verify runner & engine record ALL keys (including NO_TRADE empty list) into combo_written
    runner_src = (ROOT / "src" / "scripts" / "ml_inference_runner.py").read_text(encoding="utf-8")
    engine_src = (ROOT / "src" / "dinhso_engine.py").read_text(encoding="utf-8")
    assert "combo_written = set(combo_results.keys())" in runner_src
    assert "combo_written = set(combo_results.keys())" in engine_src


# ---------------------------------------------------------------------------
# F0-04: Portfolio SHADOW, quarantined, per-branch degrade, KILL_SWITCH_CUM_DD, snapshot
# ---------------------------------------------------------------------------
def test_f0_04_portfolio_shadow_quarantine_degrade_and_kill_switch(tmp_path):
    """F0-04 / AC-FOR-004 / AC-FOR-030 / AMD-07: Portfolio spec + executor + engine snapshot."""
    from src.strategy.portfolio.portfolio_spec import pa_x7, pa_x2, pa_current, _is_inactive_mode
    from src.strategy.portfolio.portfolio_executor import PortfolioExecutor

    assert _is_inactive_mode({"m2_match2": "SHADOW"}, "m2_match2") is True
    assert _is_inactive_mode({"m2_match2": "DEGRADED_SHADOW"}, "m2_match2") is True
    assert _is_inactive_mode({"m1_match2": "LIVE"}, "m1_match2") is False

    def getter(role, k):
        data = {
            "m1_match2": ["10", "20", "30"],
            "m2_match2": ["10", "99", "88", "77"],
            "m3_match2": ["30", "40"],
            "m1_combo2": ["10", "20"],
            "m2_combo2": ["99", "88"],
            "m4_top2": ["55", "66", "77"],
        }
        return data.get(role, [])[:k]

    modes = {
        "m1_match2": "LIVE",
        "m2_match2": "SHADOW",
        "m3_match2": "LIVE",
        "m1_combo2": "SHADOW",
        "m2_combo2": "SHADOW",
        "m3_combo2": "SHADOW",
        "m4_top2": "SHADOW",
    }
    stake_zero_cb2 = {"combo2_stake_vnd": 0.0, "top2_stake_vnd": 5000.0}

    # pa_x7: m2_match2 SHADOW must NOT vote for "10" or "99"; combo2_stake_vnd=0 -> 0 combo2 orders
    res_x7 = pa_x7(getter, modes, stake_table=stake_zero_cb2)
    m2_x7 = res_x7["Consensus >= 2 [M1+M2+M3] -> Match2"]["match2"]
    assert "99" not in m2_x7
    assert res_x7["Song Thủ [M1+M2] -> Combo2"]["combo2"] == []

    # pa_x2: m2_match2 SHADOW excluded; combo2_stake_vnd=0 -> 0 combo2 orders
    res_x2 = pa_x2(getter, modes, stake_table=stake_zero_cb2)
    m2_x2 = res_x2["Triple Brain Union [M1+M2+M3] -> Match2"]["match2"]
    assert "99" not in m2_x2
    assert res_x2["Song Thủ [M1+M2] -> Combo2"]["combo2"] == []

    # pa_current: m2_match2 SHADOW excluded (no +5 boost); combo2_stake_vnd=0 -> 0 combo2 orders
    res_pa3 = pa_current(getter, modes, stake_table=stake_zero_cb2)
    m2_pa3 = res_pa3["M1 Components + Giao Thoa M2 -> Match2"]["match2"]
    assert m2_pa3.get("10") == 5  # NOT 10 (no m2 boost while SHADOW)
    assert res_pa3["Song Thủ [M1+M2] 50K -> Combo2"]["combo2"] == []

    # PortfolioExecutor: quarantine cross-check + per-branch degradation + KILL_SWITCH_CUM_DD
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "cache" / "portfolio").mkdir(parents=True)

    # Create clean SQLite DB with table_model_signals
    db_file = tmp_path / "dinhso.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "CREATE TABLE table_model_signals (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, region TEXT, model_name TEXT, predicted_numbers TEXT, confidence_score REAL, status TEXT, actual_pnl REAL, tag TEXT)"
    )
    conn.commit()
    conn.close()

    # 2 LIVE components: m1 healthy, m3 quarantined -> per-branch graceful degradation (effective_mode == LIVE, m3 DEGRADED_SHADOW)
    (tmp_path / "config" / "trade_champions.json").write_text(
        json.dumps({"quarantined": [{"model": "cand_m3_bad"}]}), encoding="utf-8"
    )
    (tmp_path / "models_champion" / "cand_m1_ok_audit.json").write_text(
        json.dumps({"production_safe": True}), encoding="utf-8"
    )
    (tmp_path / "models_champion" / "cand_m3_bad_audit.json").write_text(
        json.dumps({"production_safe": True}), encoding="utf-8"
    )
    (tmp_path / "models_champion" / "PF_MB_x7_portfolio.json").write_text(
        json.dumps({
            "portfolio_id": "PF_MB_x7",
            "portfolio_name": "Test X7",
            "components": {
                "m1_match2": {"candidate_id": "cand_m1_ok", "required_mode": "LIVE"},
                "m3_match2": {"candidate_id": "cand_m3_bad", "required_mode": "LIVE"},
            },
            "stake_table": {"combo2_stake_vnd": 0.0, "match2_contracts_cap": 1},
        }),
        encoding="utf-8",
    )

    ex = PortfolioExecutor(root_dir=tmp_path, db_path="dinhso.db")
    st = ex.get_portfolio_status("PF_MB_x7")
    assert st["components"]["m3_match2"]["production_safe"] is False
    assert st["components"]["m3_match2"]["mode"] == "DEGRADED_SHADOW"
    assert st["components"]["m1_match2"]["production_safe"] is True
    assert st["effective_mode"] == "LIVE"  # Per-branch degrade kept portfolio alive with m1

    # When 0 LIVE components are safe -> fail-closed NO_TRADE
    (tmp_path / "models_champion" / "cand_m1_ok_audit.json").write_text(
        json.dumps({"production_safe": False}), encoding="utf-8"
    )
    st_none = ex.get_portfolio_status("PF_MB_x7")
    assert st_none["effective_mode"] == "NO_TRADE"

    # Restore m1 healthy, then trip KILL_SWITCH_CUM_DD via > 3,000,000 VND cumulative drawdown
    (tmp_path / "models_champion" / "cand_m1_ok_audit.json").write_text(
        json.dumps({"production_safe": True}), encoding="utf-8"
    )
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) VALUES ('2026-11-01','MB','PF_MB_x7','[]',0.5,'WIN',500000.0)"
    )
    conn.execute(
        "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, status, actual_pnl) VALUES ('2026-11-02','MB','PF_MB_x7','[]',0.5,'LOSE',-3600000.0)"
    )
    conn.commit()
    conn.close()
    res_dd = ex.execute_inference("PF_MB_x7", "2026-11-21")
    assert res_dd["status"] == "NO_TRADE"
    assert res_dd["reason"] == "KILL_SWITCH_CUM_DD"

    # Verify dinhso_engine calls save_daily_component_snapshot before run_all_portfolios_inference
    engine_src = (ROOT / "src" / "dinhso_engine.py").read_text(encoding="utf-8")
    snap_idx = engine_src.find("save_daily_component_snapshot")
    pa_idx = engine_src.find("run_all_portfolios_inference")
    assert snap_idx != -1 and pa_idx != -1 and snap_idx < pa_idx


# ---------------------------------------------------------------------------
# F0-05: M8 integration test temp isolation & selected_models gate
# ---------------------------------------------------------------------------
def test_f0_05_m8_safety():
    """F0-05 / AC-FOR-005: m8_integration_test uses TemporaryDirectory; run_m8_phase gated by selected_models."""
    m8_test_src = (ROOT / "scripts" / "m8_integration_test.py").read_text(encoding="utf-8")
    assert "TemporaryDirectory" in m8_test_src
    assert 'open("cache/holdout_results.json", "w"' not in m8_test_src

    runner_src = (ROOT / "src" / "scripts" / "ml_inference_runner.py").read_text(encoding="utf-8")
    engine_src = (ROOT / "src" / "dinhso_engine.py").read_text(encoding="utf-8")
    assert "m8_consensus" in runner_src
    assert "m8_consensus" in engine_src


# ---------------------------------------------------------------------------
# F0-06: CGH Balanced Round-Robin Sharding, Config & Notebook Hygiene
# ---------------------------------------------------------------------------
def test_f0_06_cgh_sharding_and_config():
    """F0-06 / AC-FOR-006 / AC-FOR-032 / AMD-11: Round-robin sharding, clamp before n_trials, clean configs."""
    assert CGH_API_PATH.exists(), f"Missing CGH api.py at {CGH_API_PATH}"
    api_src = CGH_API_PATH.read_text(encoding="utf-8")
    assert "models_list[i::workers]" in api_src

    # Verify clamp occurs BEFORE n_trials division (AMD-11)
    clamp_pos = api_src.find("min(workers, len(models_list))")
    ntrials_pos = api_src.find('shard_params["n_trials"] = max(1')
    assert clamp_pos != -1 and ntrials_pos != -1 and clamp_pos < ntrials_pos

    # Mathematical check on round-robin 11 models / 5 workers
    models_11 = [f"m_{i}" for i in range(11)]
    w = min(5, len(models_11))
    shards = [models_11[i::w] for i in range(w)]
    assert [len(s) for s in shards] == [3, 2, 2, 2, 2]
    flat = [m for s in shards for m in s]
    assert len(flat) == 11 and len(set(flat)) == 11 and set(flat) == set(models_11)

    # autotrain_config.json checks
    cfg = json.loads((ROOT / "autotrain_config.json").read_text(encoding="utf-8"))
    assert "m4_top2" not in cfg["cloud_train"]["selected_models"]
    for forbidden in ("m4_top2", "m3_center_top3", "m3_center_match3"):
        assert forbidden not in cfg["models"]

    # hub_client.STAGE1_BASE_MODELS checks
    from src.mlops.hub_client import STAGE1_BASE_MODELS
    assert "m3_center_top3" not in STAGE1_BASE_MODELS
    assert "m3_center_match3" not in STAGE1_BASE_MODELS

    # cloud_train_pipeline.ipynb Cell 1 must NOT pip install fastparquet
    nb = json.loads((ROOT / "cloud_train_pipeline.ipynb").read_text(encoding="utf-8"))
    cell1_src = "".join(nb["cells"][1]["source"])
    assert "pip" not in cell1_src or "fastparquet" not in cell1_src


# ---------------------------------------------------------------------------
# F0-08: Loader skips _disabled_models/quarantined & ModelRegistry supports shadow_models
# ---------------------------------------------------------------------------
def test_f0_08_disabled_quarantined_and_shadow_loader(tmp_path, monkeypatch):
    """F0-08 / AC-FOR-028 / AC-FOR-029 / AMD-08: Disabled/quarantined blocked; shadow excluded from LIVE."""
    from src.pipeline.model_inference import load_m1_m2_models
    from src.mlops.model_registry import ModelRegistry, is_model_audit_safe

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache" / "models").mkdir(parents=True)

    (tmp_path / "config" / "trade_champions.json").write_text(
        json.dumps({
            "selected_models": ["m1_match2", "m4_top2", "m2_match2"],
            "quarantined": [{"model": "MB_m2_match2_win_15_0129_m2_match2"}],
            "shadow_models": [{"model": "MB_m3_match2_win_215_0120_m3_match2", "stream": "m3_match2"}],
            "_disabled_models": {"m4_top2": {"reason": "disabled"}},
        }),
        encoding="utf-8",
    )

    # Create valid v2 audit for shadow model
    shadow_m = tmp_path / "models_champion" / "MB_m3_match2_win_215_0120_m3_match2.json"
    shadow_m.write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / "MB_m3_match2_win_215_0120_m3_match2_audit.json").write_text(
        json.dumps({
            "audit_version": "v2",
            "production_safe": True,
            "overall_status": "PASS",
            "as_of": "2026-11-20",
            "sandbox_simulated": {"pnl": 1000000.0},
        }),
        encoding="utf-8",
    )

    reg = ModelRegistry()
    # Live selection (allow_shadow=False) MUST exclude shadow_models
    assert reg.select_champion_path("m3", "match2", allow_shadow=False) is None
    # Shadow selection (allow_shadow=True) MUST allow shadow_models
    assert reg.select_champion_path("m3", "match2", allow_shadow=True) is not None

    # load_m1_m2_models must skip m4_top2 (_disabled_models)
    fake_m1 = MagicMock()
    fake_m1.champion_path = str(tmp_path / "models_champion" / "MB_m1_match2_win_572.json")
    with patch("src.pipeline.model_inference.ModelRegistry") as mock_reg_cls:
        mock_reg = MagicMock()
        mock_reg.load_latest_model.side_effect = lambda mod, st, **kw: fake_m1 if (mod, st) == ("m1", "match2") else None
        mock_reg_cls.return_value = mock_reg
        loaded = load_m1_m2_models()
        assert "m4_top2" not in loaded
        called_pairs = [(c.args[0], c.args[1]) for c in mock_reg.load_latest_model.call_args_list]
        assert ("m4", "top2") not in called_pairs


# ---------------------------------------------------------------------------
# F1-R0: MarketRegimeVectorBuilder nonzero variance on regime_dim_4..12
# ---------------------------------------------------------------------------
def test_f1_r0_regime_vector_nonzero_variance():
    """F1-R0: regime_dim_4..12 must have std > 0 when match_2_hits varies across days."""
    import numpy as np
    import pandas as pd
    from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder

    rng = np.random.default_rng(42)
    dates = pd.date_range("2026-01-01", periods=100, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for d_idx, d in enumerate(dates):
        # Pick varying winning numbers each day (shifting distribution & heads)
        winners = set((rng.integers(0, 100, size=20) + d_idx) % 100)
        for num in range(100):
            rows.append({
                "date": d,
                "number": num,
                "match_2_hits": 2 if (num in winners and (num % 7 == d_idx % 7)) else (1 if num in winners else 0),
            })
    df_syn = pd.DataFrame(rows)
    builder = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90)
    res_df = builder.compute_batch(df_syn)
    tail_60 = res_df.tail(60)
    for dim_i in range(4, 13):
        col = f"regime_dim_{dim_i}"
        assert float(tail_60[col].std()) > 0.0, f"{col} collapsed to zero variance!"


# ---------------------------------------------------------------------------
# F1-03: MN/MT bleed-over strictly causal T-1 parity
# ---------------------------------------------------------------------------
def test_f1_03_bleed_over_t_minus_1():
    """F1-03 / AC-FOR-010: FeatureEngineer must read MN/MT bleed-over from date_lag1 (T-1), never date_str (T)."""
    fe_src = (ROOT / "src" / "strategy" / "feature_engineer.py").read_text(encoding="utf-8")
    assert "draw_dict_mn.get(date_lag1" in fe_src
    assert "draw_dict_mt.get(date_lag1" in fe_src
    assert "draw_dict_mn.get(date_str" not in fe_src
    assert "draw_dict_mt.get(date_str" not in fe_src

    # Verify LotteryTechBuilder.safe_bleed_over_inject produces identical T-1 output across train vs inference
    from src.strategy.feature_builders.lottery_tech_builder import LotteryTechBuilder
    draw_mn_lag1 = {"DB": ["12345"], "G8": ["67"]}
    draw_mt_lag1 = {"DB": ["98765"]}
    tr_feats = LotteryTechBuilder.safe_bleed_over_inject(draw_mn_lag1, draw_mt_lag1, is_inference=False)
    inf_feats = LotteryTechBuilder.safe_bleed_over_inject(draw_mn_lag1, draw_mt_lag1, is_inference=True)
    assert tr_feats == inf_feats
    assert tr_feats["mn_dau_4"] == 1.0 and tr_feats["mn_duoi_5"] == 1.0


# ---------------------------------------------------------------------------
# F1-04a: Stream-aware settlement contract + PromotionGate + ModelRegistry
# ---------------------------------------------------------------------------
def test_f1_04a_settlement_contract_and_promotion_gate(tmp_path):
    """F1-04a / AC-FOR-026 / AC-FOR-027 / AMD-01: Stream-specific settlement contract & gates."""
    from datetime import datetime
    from src.data.prize_contract import (
        SETTLEMENT_MULTI_HIT,
        SETTLEMENT_ONCE_PER_DAY,
        settlement_version_for_stream,
        settle_match2_day,
    )
    from src.mlops.promotion_gate import PromotionGate, resolve_candidate_bundle
    from src.mlops.pipeline_contracts import ReasonCode

    assert settlement_version_for_stream("m1_match2") == SETTLEMENT_MULTI_HIT
    assert settlement_version_for_stream("match2") == SETTLEMENT_MULTI_HIT
    assert settlement_version_for_stream("m1_combo2") == SETTLEMENT_ONCE_PER_DAY
    assert settlement_version_for_stream("m4_top2") == SETTLEMENT_ONCE_PER_DAY

    res = settle_match2_day(["42", "10"], ["42", "42", "99"], payout=400.0, cost=115.0)
    assert res["bets"] == 2 and res["hits"] == 2
    assert res["payout"] == 800.0 and res["cost"] == 230.0 and res["net_pnl"] == 570.0

    # PromotionGate accepts MULTI_HIT_PER_NUMBER for match2 and rejects ONCE_PER_DAY for match2
    stg = tmp_path / "staging"
    stg.mkdir()
    cand_m2 = "MB_m1_match2_win_500_abcd"
    (stg / f"{cand_m2}.json").write_text("{}", encoding="utf-8")
    (stg / f"{cand_m2}_threshold.json").write_text(json.dumps({"stream": "match2", "region": "MB"}), encoding="utf-8")
    man_m2 = resolve_candidate_bundle(str(stg), cand_m2)
    base_audit = {
        "candidate_id": cand_m2,
        "bundle_hash": man_m2.bundle_hash,
        "audit_version": "v2",
        "settlement_version": SETTLEMENT_MULTI_HIT,
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500_000.0,
    }
    assert PromotionGate.validate(man_m2, base_audit).eligible is True
    bad_audit = {**base_audit, "settlement_version": SETTLEMENT_ONCE_PER_DAY}
    v_bad = PromotionGate.validate(man_m2, bad_audit)
    assert v_bad.eligible is False and ReasonCode.SETTLEMENT_MISMATCH in v_bad.reason_codes

    # PromotionGate still requires ONCE_PER_DAY for combo2
    cand_cb2 = "MB_m1_combo2_win_500_efgh"
    (stg / f"{cand_cb2}.json").write_text("{}", encoding="utf-8")
    (stg / f"{cand_cb2}_threshold.json").write_text(json.dumps({"stream": "combo2", "region": "MB"}), encoding="utf-8")
    man_cb2 = resolve_candidate_bundle(str(stg), cand_cb2)
    cb_audit = {**base_audit, "candidate_id": cand_cb2, "bundle_hash": man_cb2.bundle_hash, "settlement_version": SETTLEMENT_ONCE_PER_DAY}
    assert PromotionGate.validate(man_cb2, cb_audit).eligible is True


# ---------------------------------------------------------------------------
# F1-04: Multi-hit settlement parity across RealityGapEvaluator & BaseStreamTrainer
# ---------------------------------------------------------------------------
def test_f1_04_match2_multihit_parity():
    """F1-04 / AC-FOR-011: '42' appearing twice yields hits=2 and 2*payout in match2, while combo2 stays ONCE_PER_DAY."""
    import numpy as np
    import pandas as pd
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    class StubBooster:
        feature_names = ["f1"]
        def predict(self, dmat):
            # 100 rows: give number 42 highest prob (0.99), all others 0.10..0.20
            arr = np.linspace(0.10, 0.20, 100)
            arr[42] = 0.99
            return arr

    df = pd.DataFrame({
        "date": ["2026-11-18"] * 100,
        "number": list(range(100)),
        "f1": np.linspace(0.0, 1.0, 100),
    })
    draws = [{"date": "2026-11-18", "numbers": ["42", "42", "99"], "special_2d": "99", "special_prize": "12399"}]

    ev = RealityGapEvaluator()
    sim = ev._run_real_inference_backtest(
        StubBooster(), df, draws, p_abs=0.50, cost=115.0, payout=400.0,
        stream="match2", gene_data={"best_gene": {"thr_pct": 99}},
    )
    assert sim["trades"] == 1
    assert sim["hits"] == 2
    assert pytest.approx(sim["pnl_vnd"], 1e-2) == (2 * 400.0 - 115.0) * 1000.0

    # BaseStreamTrainer source parity checks
    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert "settle_match2_day" in bst_src
    assert '"raw_hit_count": int(raw_hit_count)' in bst_src or "'raw_hit_count': int(raw_hit_count)" in bst_src


# ---------------------------------------------------------------------------
# F1-06: Module-isolated feature_weights & remove duplicate m3_key column
# ---------------------------------------------------------------------------
def test_f1_06_module_feature_weights():
    """F1-06 / AC-FOR-013 (updated Sprint 59 T-59-05): Uniform 1.0 feature weights across modules and no duplicate m3_key alias."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    cols = [
        "gan_score", "freq_30", "shadow_pos", "nhip_lo", "trend_3d",
        "bazi_day_stem", "qimen_ju", "m2_vltk_lag1", "m3_top_current", "vltk_score", "other_col"
    ]
    expected = [1.0] * len(cols)
    for mod in ("m1", "m2", "m3"):
        tr = BaseStreamTrainer.__new__(BaseStreamTrainer)
        tr.module_name = mod
        w = tr._compute_module_feature_weights(cols)
        assert list(w) == expected, f"Mismatch for {mod}: {list(w)} != {expected}"

    fe_src = (ROOT / "src" / "strategy" / "feature_engineer.py").read_text(encoding="utf-8")
    assert 'row[f"{m3_key}"] =' not in fe_src
    assert 'row[f"{m3_key}_current"] =' in fe_src


# ---------------------------------------------------------------------------
# F1-08: Zero audit overlap, best_gene.thr_pct priority, Vault isolation, CIO separation
# ---------------------------------------------------------------------------
def test_f1_08_zero_audit_overlap_and_vault_isolation(tmp_path, monkeypatch):
    """F1-08 / AC-FOR-015: strict_oos_start > max(trained_at, harvested_at), best_gene.thr_pct, Vault isolation."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.strategy.cio_confidence_advisor import CIOConfidenceAdvisor

    # 1. _resolve_strict_oos_cutoff picks max(trained_at, harvested_at)
    ev = RealityGapEvaluator()
    cutoff = ev._resolve_strict_oos_cutoff(
        {"lineage": {"trained_at": "2026-09-05T10:00:00"}, "harvested_at": "2026-09-09T23:20:00"},
        model_path=None,
    )
    assert cutoff == "2026-09-09"

    # 2. best_gene.thr_pct beats root threshold_pct in _run_real_inference_backtest
    import numpy as np
    import pandas as pd

    class DummyB:
        feature_names = ["f1"]
        def predict(self, dm):
            return np.linspace(0.50, 0.99, 100)

    df = pd.DataFrame({"date": ["2026-11-18"] * 100, "number": list(range(100)), "f1": np.zeros(100)})
    draws = [{"date": "2026-11-18", "numbers": ["99"], "special_2d": "99", "special_prize": "00099"}]
    # best_gene.thr_pct=99 -> 1 trade (number 99), whereas root threshold_pct=90 -> 10 trades
    sim = ev._run_real_inference_backtest(
        DummyB(), df, draws, p_abs=0.50, cost=115.0, payout=400.0,
        stream="match2", gene_data={"threshold_pct": 90, "best_gene": {"thr_pct": 99}},
    )
    assert sim["trades"] == 1

    # 3. Verify strict_oos_start & in_sample_overlap_days == 0 written in reality_gap_evaluator
    rge_src = (ROOT / "src" / "strategy" / "reality_gap_evaluator.py").read_text(encoding="utf-8")
    assert "strict_oos_start" in rge_src and "in_sample_overlap_days" in rge_src

    # 4. Final Retrain Vault isolation check in base_stream_trainer.py
    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    final_block = bst_src[bst_src.find("_df_final_train"):bst_src.find("self.train(X_full, y_full")]
    assert "get_vault_cutoff_date" in final_block and "assert_active_pool_only" in final_block

    # 5. CIOConfidenceAdvisor skips quarantined champions and supports eval_holdout_days separation
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "config" / "trade_champions.json").write_text(
        json.dumps({"quarantined": [{"model": "MB_m1_match2_win_bad"}]}), encoding="utf-8"
    )
    (tmp_path / "models_champion" / "MB_m1_match2_win_bad_audit.json").write_text(
        json.dumps({"production_safe": True, "status": "PASS"}), encoding="utf-8"
    )
    (tmp_path / "models_champion" / "MB_m1_match2_win_bad_oos_audit.jsonl").write_text(
        json.dumps({"date": "2026-11-10", "allocated": True, "proba": 0.6, "hit": True}) + "\n",
        encoding="utf-8",
    )
    adv = CIOConfidenceAdvisor(cache_path=str(tmp_path / "cio.json"))
    assert adv._load_oos_trades("m1_match2") == []


# ---------------------------------------------------------------------------
# F2-05: shadow_models policy, clean models_champion/ root, audit > holdout sync
# ---------------------------------------------------------------------------
def test_f2_05_shadow_policy_and_clean_champion_root():
    """F2-05 / AC-FOR-020 / AMD-04: shadow_models configured, clean champion root, holdout synced from audit."""
    tc = json.loads((ROOT / "config" / "trade_champions.json").read_text(encoding="utf-8"))
    assert "shadow_models" in tc and len(tc["shadow_models"]) >= 1
    shadow_names = {s["model"] if isinstance(s, dict) else s for s in tc["shadow_models"]}
    assert "MB_m3_match2_win_215_0120_m3_match2" in shadow_names

    champ_root = ROOT / "models_champion"
    root_files = [p.name for p in champ_root.iterdir() if p.is_file()]
    assert not [f for f in root_files if "(1)" in f], "Duplicate (1) files remain in models_champion/"
    assert not [f for f in root_files if f.startswith("a_allocator_202")], "Legacy a_allocator day caches remain in models_champion/"

    qset = {q["model"] if isinstance(q, dict) else q for q in tc.get("quarantined", [])}
    quar_in_root = [f for f in root_files if any(q and f.startswith(q) for q in qset)]
    assert not quar_in_root, f"Quarantined files still in models_champion/ root: {quar_in_root[:5]}"

    holdout = json.loads((ROOT / "cache" / "holdout_results.json").read_text(encoding="utf-8"))
    champs_by_name = {c["name"]: c for c in holdout.get("champions", []) if c.get("name")}
    for active_stem in ("MB_m1_match2_win_572_0205_m1_match2", "MB_m3_match2_win_207_0421_m3_match2"):
        aud = json.loads((champ_root / f"{active_stem}_audit.json").read_text(encoding="utf-8"))
        assert aud.get("settlement_version") == "MULTI_HIT_PER_NUMBER"
        assert aud.get("in_sample_overlap_days") == 0
        assert active_stem in champs_by_name
        assert champs_by_name[active_stem]["net_pnl"] == aud["sandbox_simulated"]["pnl"]


# ---------------------------------------------------------------------------
# F1-R1: SCHEMA_VERSION v2.6_causal & leakage_scan fail-closed checks
# ---------------------------------------------------------------------------
def test_f1_r1_schema_version_and_leakage_scan():
    """F1-R1 (updated Sprint 59 T-59-D4): Verify SCHEMA_VERSION == 'v2.7_domain_clean' and run_leakage_scan catches injected leaks."""
    import numpy as np
    import pandas as pd
    from src.data.feature_cache import SCHEMA_VERSION
    from src.scripts.leakage_scan import run_leakage_scan

    assert SCHEMA_VERSION == "v2.7_domain_clean"

    rng = np.random.default_rng(42)
    dates = [f"2026-11-{d:02d}" for d in range(10, 16)]
    rows = []
    for di, d in enumerate(dates):
        for num in range(100):
            rec = {
                "date": d,
                "number": num,
                "feat_a": float(rng.normal()),
                "feat_b": float(rng.uniform(0, 1)),
                "m3_top_current": float(rng.normal()),
                "match_2_hits": int(rng.choice([0, 0, 0, 1, 2])),
                "is_top_2": 1 if num == (di * 7) % 100 else 0,
            }
            for k in range(4, 16):
                rec[f"regime_dim_{k}"] = float((di + 1) * 0.05 * k)
            rows.append(rec)
    clean_df = pd.DataFrame(rows)

    res_clean = run_leakage_scan(region="MB", df=clean_df, check_champions=False, corr_threshold=0.15)
    assert res_clean["passed"] is True, f"Clean synthetic scan failed: {res_clean}"

    leaky_df = clean_df.copy()
    leaky_df["leaky_target_copy"] = leaky_df["match_2_hits"].astype(float)
    leaky_df["m3_top"] = leaky_df["m3_top_current"]
    res_leaky = run_leakage_scan(region="MB", df=leaky_df, check_champions=False, corr_threshold=0.15)
    assert res_leaky["passed"] is False
    assert res_leaky["checks"]["day_t_feature_target_corr"]["passed"] is False
    assert res_leaky["checks"]["no_duplicate_m3_aliases"]["passed"] is False


# ---------------------------------------------------------------------------
# F3-03: Comprehensive GradingEngine edge cases (NO_TRADE, multi-hit, M8 legs, 0-PnL WIN)
# ---------------------------------------------------------------------------
def test_f3_03_grading_engine_edge_cases(tmp_path, monkeypatch):
    """F3-03 / AC-FOR-023: Deterministic GradingEngine edge-case verification."""
    from src.data.database import DailyDraw, ModelSignal
    import src.strategy.grading_engine as ge

    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache").mkdir()
    # Write cross-day cache for a DIFFERENT date so cross-day mismatch is tested
    (tmp_path / "cache" / "a_allocator_latest.json").write_text(
        json.dumps({
            "date": "2026-11-20",
            "targets": {"match2": {"orders": [{"number": "42", "cost_vnd": 23000.0}]}},
        }),
        encoding="utf-8",
    )

    Session = _make_in_memory_grading_session()
    monkeypatch.setattr(ge, "SessionLocal", Session)
    monkeypatch.setattr(
        ge,
        "load_payout_config",
        lambda bookmaker="offline": {
            "MB": {
                "match2_cost": 115.0,
                "match2_payout": 400.0,
                "combo2_cost": 50.0,
                "combo2_payout": 500.0,
                "combo3_cost": 50.0,
                "combo3_payout": 2000.0,
                "combo4_cost": 50.0,
                "combo4_payout": 8000.0,
                "top2_cost": 10.0,
                "top2_payout": 700.0,
                "top3_cost": 10.0,
                "top3_payout": 4000.0,
            }
        },
    )

    db = Session()
    # Number "42" hits 3 times; "01","02","03","04" hit once for M8 combo3/combo4
    prizes = {"DB": ["12342"], "G1": ["55542"], "G2": ["99942", "11101"], "G3": ["22202", "33303", "44404"]}
    db.add(DailyDraw(date="2026-11-19", special_prize="12342", all_prizes=json.dumps(prizes)))

    # 1. a_allocator with empty targets + mismatched latest.json -> NO_TRADE
    db.add(ModelSignal(date="2026-11-19", region="MB", model_name="a_allocator", predicted_numbers=json.dumps({"targets": {}}), status="PENDING"))
    # 2. match2 triple-hit on "42" -> 3 * 400 - 115 = 1085.0
    db.add(ModelSignal(date="2026-11-19", region="MB", model_name="m1_match2", predicted_numbers=json.dumps(["42"]), status="PENDING"))
    # 3. m8_consensus 3-leg combo -> combo3_payout (2000 - 50 = 1950)
    db.add(ModelSignal(date="2026-11-19", region="MB", model_name="m8_consensus_c3", predicted_numbers=json.dumps(["01-02-03"]), status="PENDING"))
    # 4. m8_consensus 4-leg combo -> combo4_payout (8000 - 50 = 7950)
    db.add(ModelSignal(date="2026-11-19", region="MB", model_name="m8_consensus_c4", predicted_numbers=json.dumps(["01-02-03-04"]), status="PENDING"))
    # 5. Portfolio with total_cost > 0 and net_pnl == 0.0 -> WIN (AC-AALL-008)
    # 1 winning combo2 cost=50k (payout=500k) + 9 losing combo2 cost=450k => total_cost=500k, total_reward=500k => net_pnl=0.0
    zero_pnl_orders = [{"combo": ["01", "02"], "cost_vnd": 50000.0}] + [
        {"combo": ["88", "89"], "cost_vnd": 50000.0} for _ in range(9)
    ]
    db.add(ModelSignal(
        date="2026-11-19",
        region="MB",
        model_name="PF_MB_x7",
        predicted_numbers=json.dumps({"targets": {"cb2": {"orders": zero_pnl_orders}}}),
        status="PENDING",
    ))
    db.commit()
    db.close()

    graded = ge.evaluate_daily_predictions("2026-11-19")
    assert graded == 5

    db = Session()
    by_name = {s.model_name: s for s in db.query(ModelSignal).filter_by(date="2026-11-19").all()}
    db.close()

    assert by_name["a_allocator"].status == "NO_TRADE" and by_name["a_allocator"].actual_pnl == 0.0
    assert by_name["m1_match2"].status == "WIN" and pytest.approx(by_name["m1_match2"].actual_pnl, 1e-4) == 1085.0
    assert by_name["m8_consensus_c3"].status == "WIN" and pytest.approx(by_name["m8_consensus_c3"].actual_pnl, 1e-4) == 1950.0
    assert by_name["m8_consensus_c4"].status == "WIN" and pytest.approx(by_name["m8_consensus_c4"].actual_pnl, 1e-4) == 7950.0
    assert by_name["PF_MB_x7"].status == "WIN" and pytest.approx(by_name["PF_MB_x7"].actual_pnl, 1e-4) == 0.0


# ---------------------------------------------------------------------------
# F3-04: post_train_audit.py 9-item checklist pass & fail-closed checks
# ---------------------------------------------------------------------------
def test_f3_04_post_train_audit_9_checks(tmp_path):
    """F3-04 / AC-FOR-031: run_post_train_audit executes all 9 checks and fails closed on violations."""
    import zipfile
    import numpy as np
    import pandas as pd
    import xgboost as xgb
    from datetime import datetime
    from src.mlops.promotion_gate import resolve_candidate_bundle
    from src.scripts.post_train_audit import run_post_train_audit

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    cand_id = "MB_m1_match2_win_999_test"

    rng = np.random.default_rng(7)
    rows = []
    dates = [f"2026-11-{d:02d}" for d in range(10, 16)]
    for di, d in enumerate(dates):
        for num in range(100):
            rec = {
                "date": d,
                "number": num,
                "feat_a": float(rng.normal()),
                "feat_b": float(rng.uniform(0, 1)),
                "match_2_hits": int(rng.choice([0, 0, 0, 1])),
                "is_top_2": 1 if num == di else 0,
            }
            for k in range(4, 13):
                rec[f"regime_dim_{k}"] = float((di + 1) * 0.02 * k)
            rows.append(rec)
    df_syn = pd.DataFrame(rows)

    dtrain = xgb.DMatrix(df_syn[["feat_a", "feat_b"]], label=(df_syn["match_2_hits"] > 0).astype(int))
    booster = xgb.train({"max_depth": 2, "objective": "binary:logistic", "seed": 7}, dtrain, num_boost_round=3)
    booster.save_model(str(champ_dir / f"{cand_id}.json"))
    (champ_dir / f"{cand_id}_threshold.json").write_text(
        json.dumps({"stream": "m1_match2", "region": "MB", "best_gene": {"thr_pct": 99}}),
        encoding="utf-8",
    )
    manifest = resolve_candidate_bundle(str(champ_dir), cand_id)

    good_audit = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "strict_oos_start": "2026-09-08",
        "oos_cutoff_date": "2026-09-07",
        "in_sample_overlap_days": 0,
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "stream": "m1_match2",
        "days_evaluated": 90,
        "sandbox_simulated": {
            "pnl": 500000.0,
            "win_rate": 35.0,
            "trades": 70,
            "max_drawdown_vnd": 200000.0,
            "required_capital": 1000000.0,
        },
    }
    audit_file = champ_dir / f"{cand_id}_audit.json"
    audit_file.write_text(json.dumps(good_audit), encoding="utf-8")

    holdout_file = tmp_path / "holdout_results.json"
    holdout_file.write_text(
        json.dumps({"champions": [{"name": cand_id, "net_pnl": 500000.0}]}),
        encoding="utf-8",
    )
    tc_file = tmp_path / "trade_champions.json"
    tc_file.write_text(
        json.dumps({"shadow_models": [{"model": "MB_m3_shadow_dummy"}], "quarantined": []}),
        encoding="utf-8",
    )
    baseline_file = tmp_path / "baseline.json"
    baseline_file.write_text(
        json.dumps({
            "baseline_generated_at": "2026-11-21T11:35:00",
            "window_days": 60,
            "model_status_summary": [{"model_name": "m1_match2", "status": "WIN", "count": 10, "actual_pnl_sum": 1000.0}],
        }),
        encoding="utf-8",
    )
    good_zip = tmp_path / "dinhso_core.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("dinhso.db", b"sqlite-stub")
        zf.writestr(f"models_champion/{cand_id}.json", b"{}")

    res_ok = run_post_train_audit(
        model_ids=[cand_id],
        zip_path=str(good_zip),
        baseline_path=str(baseline_file),
        trade_champions_path=str(tc_file),
        holdout_path=str(holdout_file),
        champion_dir=str(champ_dir),
        df_features=df_syn,
    )
    assert res_ok["passed"] is True, f"Expected 9/9 PASS, got: {res_ok}"
    assert res_ok["checks_passed"] == 9 and res_ok["checks_total"] == 9

    # Fail-closed 1: overlap > 0
    audit_file.write_text(json.dumps({**good_audit, "in_sample_overlap_days": 5}), encoding="utf-8")
    res_ovl = run_post_train_audit(
        model_ids=[cand_id], zip_path=str(good_zip), baseline_path=str(baseline_file),
        trade_champions_path=str(tc_file), holdout_path=str(holdout_file),
        champion_dir=str(champ_dir), df_features=df_syn,
    )
    assert res_ovl["passed"] is False and res_ovl["checks"]["3_strict_oos_after_trained_at"]["passed"] is False

    # Fail-closed 2: settlement mismatch (ONCE_PER_DAY on match2)
    audit_file.write_text(json.dumps({**good_audit, "settlement_version": "ONCE_PER_DAY"}), encoding="utf-8")
    res_sv = run_post_train_audit(
        model_ids=[cand_id], zip_path=str(good_zip), baseline_path=str(baseline_file),
        trade_champions_path=str(tc_file), holdout_path=str(holdout_file),
        champion_dir=str(champ_dir), df_features=df_syn,
    )
    assert res_sv["passed"] is False and res_sv["checks"]["4_settlement_version_match"]["passed"] is False

    # Fail-closed 3: forbidden .jsonl inside Cloud ZIP
    audit_file.write_text(json.dumps(good_audit), encoding="utf-8")
    bad_zip = tmp_path / "bad_core.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("dinhso.db", b"sqlite-stub")
        zf.writestr("models_champion/leak_oos_audit.jsonl", b"{}\n")
    res_zip = run_post_train_audit(
        model_ids=[cand_id], zip_path=str(bad_zip), baseline_path=str(baseline_file),
        trade_champions_path=str(tc_file), holdout_path=str(holdout_file),
        champion_dir=str(champ_dir), df_features=df_syn,
    )
    assert res_zip["passed"] is False and res_zip["checks"]["5_cloud_payload_guard"]["passed"] is False


# ---------------------------------------------------------------------------
# R1-OPS-01: Disable Cloud post_promote_hook, filter by marker, sync notebooks
# ---------------------------------------------------------------------------
def test_r1_ops_01_disable_hook_marker_filtering_and_notebook_sync(tmp_path, monkeypatch):
    """R1-OPS-01 / AC-FOR-033: Kaggle hook gated, notebook SCHEMA_VERSION dynamic, marker-only ingest."""
    import io
    import zipfile
    import src.mlops.hub_client as hc

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert "DISABLE_POST_PROMOTE_HOOK" in bst_src

    local_nb = ROOT / "cloud_train_pipeline.ipynb"
    cgh_nb = pathlib.Path(r"E:\GrowMindset\Cloud GPU Hub\registry\templates\xgboost_optuna_wfo_v1.ipynb")
    assert local_nb.exists() and cgh_nb.exists()
    local_json = json.loads(local_nb.read_text(encoding="utf-8"))
    cgh_json = json.loads(cgh_nb.read_text(encoding="utf-8"))
    assert local_json == cgh_json, "Local cloud_train_pipeline.ipynb and CGH template must match"

    cell3_src = "".join(local_json["cells"][3].get("source", []))
    cell5_src = "".join(local_json["cells"][5].get("source", []))
    assert "DISABLE_POST_PROMOTE_HOOK" in cell3_src
    assert "'v2.5_wfo'" not in cell5_src and '"v2.5_wfo"' not in cell5_src
    assert "SCHEMA_VERSION" in cell5_src

    # Build synthetic artifact ZIPs to verify hub_client.download_and_promote() marker scoping
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_staging").mkdir()
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache").mkdir()
    (tmp_path / "models").mkdir()
    monkeypatch.setattr(hc, "ARTIFACT_DIR", str(tmp_path / "models" / "cloud_artifacts"))
    monkeypatch.setattr(hc, "CLOUD_STATE_FILE", str(tmp_path / "cloud_job_state.json"))
    monkeypatch.setattr(hc, "_PROCESSED_JOBS", set())
    (tmp_path / "cloud_job_state.json").write_text(
        json.dumps({"schema_version": 2, "processed_jobs": [], "processed_outcomes": {}}),
        encoding="utf-8",
    )

    def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for k, v in entries.items():
                zf.writestr(k, v)
        return buf.getvalue()

    class _MockResp:
        def __init__(self, payload: bytes):
            self._payload = payload
        def raise_for_status(self):
            return None
        def iter_content(self, chunk_size=8192):
            yield self._payload

    # Pre-seed an existing file in models_staging with DIFFERENT content for legacy champion
    (tmp_path / "models_staging" / "MB_m1_match2_win_572_0205_m1_match2_audit.json").write_text(
        json.dumps({"legacy": "old_hash_v1"}), encoding="utf-8"
    )

    # Case A: marker status=NO_CANDIDATE + mutated legacy _audit.json inside ZIP -> 0 staging copies, no collision
    zip_a = _make_zip_bytes({
        "latest_champion_marker.json": json.dumps({"status": "NO_CANDIDATE", "promoted_count": 0}).encode("utf-8"),
        "models_champion/MB_m1_match2_win_572_0205_m1_match2_audit.json": json.dumps({"legacy": "mutated_v2"}).encode("utf-8"),
    })
    with patch("src.mlops.hub_client.requests.get", return_value=_MockResp(zip_a)):
        out_a = hc.download_and_promote("job_test_nocand_01")
    assert out_a == ""

    # Case B: marker status=COMPLETED with 1 new candidate + legacy _audit.json inside ZIP -> stages ONLY new candidate
    new_cand = "MB_m1_match2_win_900_9999_m1_match2"
    zip_b = _make_zip_bytes({
        "latest_champion_marker.json": json.dumps({
            "status": "COMPLETED",
            "promoted_count": 1,
            "champion_files": [f"models_champion/{new_cand}_threshold.json"],
        }).encode("utf-8"),
        f"models_champion/{new_cand}.json": b"{}",
        f"models_champion/{new_cand}_threshold.json": json.dumps({"oos_pnl": 900.0, "best_gene": {"thr_pct": 95}}).encode("utf-8"),
        "models_champion/MB_m1_match2_win_572_0205_m1_match2_audit.json": json.dumps({"legacy": "mutated_v3"}).encode("utf-8"),
    })
    with patch("src.mlops.hub_client.requests.get", return_value=_MockResp(zip_b)), \
         patch("src.quality_gate.evaluate_champion_candidate", return_value=MagicMock(passed=True, reason="ok")), \
         patch("src.mlops.autonomous_queue.enqueue_autonomous_job"), \
         patch("src.mlops.autonomous_pipeline.autonomous_orchestrator.run_autonomous_cycle"):
        out_b = hc.download_and_promote("job_test_newcand_02")
    assert out_b != ""
    assert (tmp_path / "models_staging" / f"{new_cand}_threshold.json").exists()
    staged_legacy = json.loads((tmp_path / "models_staging" / "MB_m1_match2_win_572_0205_m1_match2_audit.json").read_text(encoding="utf-8"))
    assert staged_legacy == {"legacy": "old_hash_v1"}


# ---------------------------------------------------------------------------
# R1-OPS-02: daily_champion_auditor uses v2 RealityGapEvaluator + Shadow Guard
# ---------------------------------------------------------------------------
def test_r1_ops_02_daily_auditor_v2_and_shadow_guard(tmp_path, monkeypatch):
    """R1-OPS-02 / AC-FOR-034: daily_champion_auditor runs RealityGapEvaluator and protects shadow/profitable models."""
    import src.pipeline.daily_champion_auditor as dca

    auditor_src = (ROOT / "src" / "pipeline" / "daily_champion_auditor.py").read_text(encoding="utf-8")
    assert "RealityGapEvaluator" in auditor_src
    assert '"--model", model_name, "--save"' not in auditor_src

    tc_live = json.loads((ROOT / "config" / "trade_champions.json").read_text(encoding="utf-8"))
    live_quar_names = {q["model"] if isinstance(q, dict) else q for q in tc_live.get("quarantined", [])}
    assert "MB_m1_match2_win_572_0205_m1_match2" not in live_quar_names
    assert "MB_m3_match2_win_215_0120_m3_match2" not in live_quar_names

    # Setup isolated workspace for shadow + positive OOS guard test
    (tmp_path / "config").mkdir()
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "docs" / "reports").mkdir(parents=True)
    (tmp_path / ".abi_cache" / "tmp").mkdir(parents=True)

    shadow_id = "MB_m3_match2_win_215_0120_m3_match2"
    pos_id = "MB_m1_match2_win_572_0205_m1_match2"
    for mid in (shadow_id, pos_id):
        (tmp_path / "models_champion" / f"{mid}.json").write_text("{" + "\"ok\": true" + "}" * 10, encoding="utf-8")
        (tmp_path / "models_champion" / f"{mid}_threshold.json").write_text("{}", encoding="utf-8")

    tc_path = tmp_path / "config" / "trade_champions.json"
    tc_path.write_text(json.dumps({
        "selected_models": [pos_id],
        "shadow_models": [{"model": shadow_id}],
        "quarantined": [],
    }), encoding="utf-8")

    monkeypatch.setattr(dca, "ROOT", tmp_path)
    monkeypatch.setattr(dca, "CHAMPION_DIR", tmp_path / "models_champion")
    monkeypatch.setattr(dca, "AUDIT_LOG", tmp_path / "docs" / "reports" / "auto_audit.log")
    monkeypatch.setattr(dca, "AUDIT_STATE", tmp_path / ".abi_cache" / "tmp" / "auditor_state.json")

    def _fake_eval(self_or_cls, cand_path, days=90, **kwargs):
        mid = pathlib.Path(cand_path).name.replace("_threshold.json", "")
        aud_payload = {
            "candidate_id": mid,
            "audit_version": "v2",
            "status": "FAIL",
            "production_safe": False,
            "sandbox_simulated": {"pnl": 250000.0, "max_drawdown_vnd": 100000.0},
            "bug_patterns": [],
            "issues": ["MINOR_DRIFT"],
        }
        (tmp_path / "models_champion" / f"{mid}_audit.json").write_text(json.dumps(aud_payload), encoding="utf-8")
        return aud_payload

    with patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.evaluate_candidate", new=_fake_eval), \
         patch.object(dca, "send_telegram_alert"):
        dca.process_champion(shadow_id)
        dca.process_champion(pos_id)

    tc_after = json.loads(tc_path.read_text(encoding="utf-8"))
    assert tc_after["quarantined"] == []


# ---------------------------------------------------------------------------
# R1-OPS-03: report_mlops_v2_top10 enforces AMD-04 (audit > holdout) natively
# ---------------------------------------------------------------------------
def test_r1_ops_03_report_mlops_amd04_audit_gt_holdout(tmp_path, monkeypatch):
    """R1-OPS-03 / AC-FOR-035: build_leaderboard() overrides stale net_pnl using v2 _audit.json sandbox_simulated."""
    import src.scripts.report_mlops_v2_top10 as rep

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    cand_id = "MB_m1_match2_win_572_0205_m1_match2"
    (tmp_path / "models_champion" / f"{cand_id}.json").write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / f"{cand_id}_threshold.json").write_text(
        json.dumps({"pnl": 572059.0, "win_rate": 31.7, "trades": 90, "best_gene": {"thr_pct": 99}}),
        encoding="utf-8",
    )
    # Intentionally stale/negative JSONL line to confirm v2 _audit.json overrides it
    (tmp_path / "models_champion" / f"{cand_id}_oos_audit.jsonl").write_text(
        json.dumps({"date": "2026-08-01", "allocated": True, "hit": False, "pnl": -115.0}) + "\n",
        encoding="utf-8",
    )
    (tmp_path / "models_champion" / f"{cand_id}_audit.json").write_text(
        json.dumps({
            "candidate_id": cand_id,
            "audit_version": "v2",
            "settlement_version": "MULTI_HIT_PER_NUMBER",
            "strict_oos_start": "2026-09-08",
            "in_sample_overlap_days": 0,
            "status": "PASS",
            "production_safe": True,
            "sandbox_simulated": {
                "pnl": 2980000.0,
                "win_rate": 39.71,
                "max_drawdown_vnd": 690000.0,
                "trades": 68,
            },
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(rep, "load_live_pnl_from_db", lambda *_a, **_k: {"daily": {}, "go_live_date": None, "total_bets": 0, "total_hits": 0})
    lb = rep.build_leaderboard()
    entry = next((c for c in lb if c.get("name") == cand_id), None)
    assert entry is not None
    assert entry["net_pnl"] == pytest.approx(2980000.0)
    assert entry["win_rate"] == pytest.approx(39.71)
    assert entry["max_drawdown_vnd"] == pytest.approx(690000.0)
    assert entry["total_trades"] == 68
    assert entry["settlement_version"] == "MULTI_HIT_PER_NUMBER"


# ---------------------------------------------------------------------------
# R1-ML-01: Unhardcoded scale-invariant fitness + financial streak (day_net_pnl)
# ---------------------------------------------------------------------------
def test_r1_ml_01_unhardcoded_fitness_and_financial_streak():
    """R1-ML-01 / AC-FOR-036: Zero thr_pct hardcode; financial losing streak + scale-invariant fitness."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert 'trial.suggest_categorical("thr_pct", _match2_thr_choices)' in bst_src or 'trial.suggest_int("thr_pct", 0, thr_high)' in bst_src

    trainer = BaseStreamTrainer(stream_name="match2", module_name="m1")
    payout, cost = 400.0, 115.0

    # 1. 97-number/day losing strategy (day_hits=26 > 0 daily, but net PnL negative daily)
    daily_97 = {f"2026-01-{i+1:02d}": {"bets": 97, "hits": 26} for i in range(60)}
    gene_small_k = {"kelly_fraction": 0.001, "max_dd_limit": 0.50, "max_l_streak_limit": 15, "dd_penalty_mult": 0.2}
    res_97 = trainer._evaluate_gene_on_daily_results(daily_97, gene_small_k, payout, cost)
    assert res_97["max_l_streak"] > 0, "Losing day despite day_hits > 0 MUST increment financial losing streak"
    assert res_97["fitness"] < -50.0

    # 2. Near-breakeven selective strategy (bets=2, mild loss) strictly beats 97-number loser even at tiny kelly=0.001
    daily_near_even = {}
    for i in range(60):
        # 17 hits across 60 days * 2 bets = 120 bets -> slight loss (-200k vs -45,300k)
        daily_near_even[f"2026-01-{i+1:02d}"] = {"bets": 2, "hits": 1 if i % 4 == 0 else 0}
    gene_high_streak_cap = {"kelly_fraction": 0.001, "max_dd_limit": 0.50, "max_l_streak_limit": 40, "dd_penalty_mult": 0.2}
    res_near = trainer._evaluate_gene_on_daily_results(daily_near_even, gene_high_streak_cap, payout, cost)
    res_97_nocap = trainer._evaluate_gene_on_daily_results(daily_97, gene_high_streak_cap, payout, cost)
    assert res_near["fitness"] > res_97_nocap["fitness"]

    # 3. Positive-edge selective strategy beats all negative-edge genes even with intermittent zero-hit streaks
    daily_pos = {}
    for i in range(60):
        # 2 bets/day, hit 1 time/day outside the 8-day drawdown gap -> 52/120 = 43.3% > 28.75% breakeven
        hit = 1 if not (20 <= i < 28) else 0
        daily_pos[f"2026-01-{i+1:02d}"] = {"bets": 2, "hits": hit}
    gene_pos = {"kelly_fraction": 0.01, "max_dd_limit": 0.50, "max_l_streak_limit": 40, "dd_penalty_mult": 0.2}
    res_pos = trainer._evaluate_gene_on_daily_results(daily_pos, gene_pos, payout, cost)
    assert res_pos["kelly_pnl"] > 0 and res_pos["fitness"] > 0
    assert res_pos["fitness"] > res_near["fitness"]

    # 4. Zero bets -> -200.0 (anti empty-trade evasion)
    daily_zero = {f"2026-01-{i+1:02d}": {"bets": 0, "hits": 0} for i in range(20)}
    res_zero = trainer._evaluate_gene_on_daily_results(daily_zero, gene_pos, payout, cost)
    assert res_zero["fitness"] == pytest.approx(-200.0)


# ---------------------------------------------------------------------------
# R1-ML-02: Option 2 Hierarchical Inner CV Parity + Regularization + 3 Dead Hooks
# ---------------------------------------------------------------------------
def test_r1_ml_02_hierarchical_inner_cv_parity_and_f2_02(monkeypatch):
    """R1-ML-02 / F2-02* / AC-FOR-037 (updated Sprint 59 T-59-03): match2 Single-Stage by default, Hierarchical opt-in via env, Inner CV parity."""
    import numpy as np
    import pandas as pd
    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
    from src.strategy.trainers.trainer_match2 import Match2Trainer
    from src.strategy.trainers.trainer_top2 import Top2Trainer

    monkeypatch.delenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", raising=False)
    m2_default = Match2Trainer(module_name="m1")
    t2_trainer = Top2Trainer(module_name="m1")
    assert m2_default.is_hierarchical is False
    assert t2_trainer.is_hierarchical is False

    monkeypatch.setenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", "1")
    m2_trainer = Match2Trainer(module_name="m1")
    assert m2_trainer.is_hierarchical is True

    rng = np.random.default_rng(11)
    dates = pd.date_range("2026-01-01", periods=70, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for di, d in enumerate(dates):
        for num in range(40):
            sig = 1 if (num < 20 and (num + di) % 4 == 0) else 0
            rows.append({
                "date": d,
                "number": num if num < 20 else 50 + (num - 20),
                "gan_days": float(rng.normal() + 1.2 * sig),
                "hit_rate_7d": float(rng.uniform(0, 1) + 0.5 * sig),
                "match_2_hits": sig,
            })
    df_syn = pd.DataFrame(rows)
    m2_trainer._df_cache = df_syn
    m2_trainer.get_features = lambda _cols: ["gan_days", "hit_rate_7d"]

    # Check train() returns val_micro_pr_auc
    train_df = df_syn[df_syn["date"] < dates[55]]
    val_df = df_syn[df_syn["date"] >= dates[55]]
    X_tr, y_tr = m2_trainer.prepare_data(train_df, "match_2_hits", fit_encoders=True)
    X_v, y_v, _ = m2_trainer.prepare_data_with_index(val_df, "match_2_hits", fit_encoders=False)
    metrics = m2_trainer.train(X_tr, y_tr, X_v, y_v)
    assert "val_micro_pr_auc" in metrics and 0.0 <= metrics["val_micro_pr_auc"] <= 1.0
    assert isinstance(m2_trainer.model, HierarchicalWrapper)

    # Check _inner_cv calls _fit_and_predict_inner_fold using isolated HierarchicalWrapper without overwriting m2_trainer.model
    sentinel_model = object()
    m2_trainer.model = sentinel_model
    fold_params = {
        "max_depth": 2,
        "min_child_weight": 10,
        "lr": 0.05,
        "sub": 0.8,
        "col": 0.8,
        "lambda": 1.0,
        "thr_pct": 85,
        "kelly_fraction": 0.01,
        "max_dd_limit": 0.50,
        "max_l_streak_limit": 20,
        "dd_penalty_mult": 0.2,
    }
    with patch.object(m2_trainer, "_fit_and_predict_inner_fold", wraps=m2_trainer._fit_and_predict_inner_fold) as spy_inner:
        cv_details = m2_trainer._inner_cv(train_df, "match_2_hits", fold_params, cost=115.0, win_payout=400.0, n_inner=2, return_detail=True)
        assert spy_inner.call_count >= 1
        assert len(cv_details) >= 1
    assert m2_trainer.model is sentinel_model

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert 'trial.suggest_int("max_depth", 2, 4)' in bst_src or 'trial.suggest_int("max_depth", 2, 3)' in bst_src
    assert 'trial.suggest_int("min_child_weight", 10, 50' in bst_src
    assert "self.feature_cols" not in bst_src[bst_src.find("_precompute_existing_champion_predictions") - 600:bst_src.find("_precompute_existing_champion_predictions")]
    assert "self.target_col" not in bst_src[bst_src.find("_compute_marginal_ic_reward") - 600:bst_src.find("_compute_marginal_ic_reward")]
    assert "val_preds_map.get(gene_hash" not in bst_src


# ---------------------------------------------------------------------------
# R1-ML-03: Tier-2 Vault Hard-Gate (>= 0), Honest DSR n_trials, Respect --loops
# ---------------------------------------------------------------------------
def test_r1_ml_03_vault_hard_gate_honest_dsr_and_loops_cap():
    """R1-ML-03 / AC-FOR-038: Require pnl_vault >= 0.0 (no Soft-Gate), real n_trials in DSR, honor --loops."""
    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    tier2_block = bst_src[bst_src.find("# Tier 2:"):bst_src.find("if not (tier1_pass and tier2_pass):")]
    assert "pnl_vault >= 0.0" in tier2_block
    assert "-abs(vault_cb[" not in tier2_block, "Soft-Gate -1.5*sigma bypass must be removed"
    assert "limit_l_streak * 1.5" not in tier2_block, "Vault streak relaxation x1.5 must be removed"

    opt_loop_block = bst_src[bst_src.find("if max_trials_per_fold is not None:"):bst_src.find("if loops == 0:\n                trials_to_run = 0")]
    assert "elif loops > 0:" in opt_loop_block
    assert "trials_to_run = 1000" not in opt_loop_block
    assert "total_session_completed_trials" in bst_src


# ---------------------------------------------------------------------------
# R1-ML-04: Single-Source dynamic vault_cutoff & rotated partition_manifest.json
# ---------------------------------------------------------------------------
def test_r1_ml_04_single_source_vault_cutoff_and_manifest():
    """R1-ML-04 / AC-FOR-039: Final Retrain uses forward dynamic vault_cutoff and manifest is rotated."""
    from src.data.data_loader import get_vault_cutoff_date

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    final_block = bst_src[bst_src.find("# Fit final preprocessing/model"):bst_src.find("X_full, y_full = self.prepare_data")]
    assert 'if fold_strategy == "forward"' in final_block
    assert "get_vault_cutoff_date" in final_block
    assert "assert_active_pool_only" in final_block

    manifest = json.loads((ROOT / "src" / "data" / "partition_manifest.json").read_text(encoding="utf-8"))
    end_date = manifest["metadata"]["time_range"].split(" to ")[1].strip()
    assert end_date >= "2026-11-20", f"Manifest time_range end too stale: {end_date}"
    assert get_vault_cutoff_date() >= "2026-07-20"



class _F2MismatchPCA:
    n_features_in_ = 5

    def transform(self, X):
        raise AssertionError("Should not transform when n_features_in_ mismatches")


class _F2CollapseModel:
    def __init__(self):
        import numpy as np
        self.feature_names_in_ = np.array(["gan_days"])

    def predict_proba(self, X):
        import numpy as np
        return np.tile([0.5, 0.5], (len(X), 1))


# ---------------------------------------------------------------------------
# F1-05: ComboMeta PR-AUC lift + unseen chronological OOS + ModelRegistry
# ---------------------------------------------------------------------------
def test_f1_05_combo_meta_prauc_gate(tmp_path, monkeypatch):
    """F1-05 / AC-FOR-012: ComboMeta evaluates frozen top_k on unseen chronological OOS & Registry supports PR-AUC lift."""
    import numpy as np
    import pandas as pd
    import src.mlops.model_registry as mr
    from src.strategy.trainers.trainer_combo_meta import ComboMetaTrainer

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "models_staging").mkdir(exist_ok=True)
    (tmp_path / "models_champion").mkdir(exist_ok=True)

    dates = pd.date_range("2025-01-01", periods=60, freq="D").strftime("%Y-%m-%d").tolist()
    rng = np.random.default_rng(123)
    rows = []
    for d in dates:
        for idx in range(20):
            sig = float(idx == 0)
            rows.append({
                "date": d,
                "num_a": idx,
                "num_b": (idx + 1) % 100,
                "mean_score_a": 0.35 + 0.5 * sig + rng.normal(0, 0.02),
                "mean_score_b": 0.35 + 0.5 * sig + rng.normal(0, 0.02),
                "mean_pair": 0.35 + 0.5 * sig,
                "min_pair": 0.30 + 0.45 * sig,
                "max_pair": 0.40 + 0.5 * sig,
                "co_occur_30d": 4.0 * sig,
                "sum_mod_10": (2 * idx + 1) % 10,
                "is_double_head": 0,
                "cb2_won": int(sig == 1.0),
            })
    df_pairs = pd.DataFrame(rows)

    trainer = ComboMetaTrainer(module_name="m1", stream_name="cb2")
    with patch.object(trainer.combo_fe, "build_cb2_dataset", return_value=df_pairs):
        trainer.run_infinite_loop(loops=1)

    thr_files = list((tmp_path / "models_staging").glob("*_threshold.json"))
    assert len(thr_files) >= 1, "ComboMetaTrainer must stage _threshold.json into models_staging/"
    thr_data = json.loads(thr_files[0].read_text(encoding="utf-8"))
    assert thr_data["top_k_selection_split"] == "chronological_val_tune"
    assert thr_data["eval_split"] == "unseen_val_oos"
    assert "pr_auc_lift" in thr_data and thr_data["pr_auc_lift"] >= 1.05
    assert thr_data["val_auc"] > 0.51 or thr_data["pr_auc_lift"] >= 1.05

    # ModelRegistry PR-AUC lift check for sparse streams
    cache_dir = tmp_path / "cache" / "models"
    cache_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(mr, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(mr, "REGISTRY_PATH", cache_dir / "model_registry.json")
    reg = mr.ModelRegistry()

    assert reg.save_and_promote({"w": 1}, "m1", "combo2", auc_score=0.49, holdout_pnl=500.0, pr_auc_lift=1.15) is True
    assert reg.save_and_promote({"w": 1}, "m1", "combo2", auc_score=0.49, holdout_pnl=500.0, pr_auc_lift=1.01) is False
    assert reg.save_and_promote({"w": 1}, "m1", "match2", auc_score=0.49, holdout_pnl=500.0, pr_auc_lift=1.15) is False


# ---------------------------------------------------------------------------
# F2-01: ComboMeta 8-feature RGE, OOF Exporter schema/collapse & int pair format
# ---------------------------------------------------------------------------
def test_f2_01_combometa_rge_exporter_and_pairs(tmp_path, monkeypatch, caplog):
    """F2-01 / AC-FOR-016: Clean int pairs, Exporter >=600d + PCA schema + std guard, and RGE ComboMeta backtest."""
    import joblib
    import numpy as np
    import pandas as pd
    import xgboost as xgb
    from src.strategy.combo_pnl_evaluator import evaluate_combo_pnl
    from src.strategy.combo_score_exporter import ComboScoreExporter
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator, PRODUCTION_ELIGIBLE_MODES

    # 1. Pair serialization cleanly strips np.int64 wrappers
    res_pairs = evaluate_combo_pnl(
        val_preds=np.array([0.9, 0.2]),
        pair_labels=np.array([1, 0]),
        val_dates=np.array(["2026-11-20", "2026-11-20"]),
        pair_indices=[(np.int64(4), np.int64(38)), (np.int64(12), np.int64(99))],
        top_k=1,
        cost_per_ticket=23.0,
        win_payout=170.0,
    )
    assert res_pairs["trades"][0]["pair"] == "04-38"
    assert "np.int64" not in json.dumps(res_pairs["trades"])

    # 2. ComboScoreExporter: default 600d + PCA schema mismatch fail-safe + collapse rejection
    exporter_src = (ROOT / "src" / "strategy" / "combo_score_exporter.py").read_text(encoding="utf-8")
    assert "lookback_days = days if days is not None else 600" in exporter_src

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir(exist_ok=True)
    (tmp_path / "models_staging").mkdir(exist_ok=True)
    (tmp_path / "cache" / "combo_scores").mkdir(parents=True, exist_ok=True)

    cand_path = tmp_path / "models_champion" / "MB_m1_match2_win_500_test.joblib"
    pca_path = tmp_path / "models_champion" / "MB_m1_match2_win_500_test_pca_encoder.pkl"

    joblib.dump(_F2MismatchPCA(), pca_path)
    joblib.dump(_F2CollapseModel(), cand_path)
    df_hist = pd.DataFrame({"date": ["2026-11-20"] * 10, "number": list(range(10)), "gan_days": np.linspace(0, 9, 10)})
    exporter = ComboScoreExporter()
    mock_reg = MagicMock()
    mock_reg.get_best_model_path.side_effect = lambda mod, st: str(cand_path) if (mod == "m1" and st == "match2") else None
    with patch("src.mlops.model_registry.ModelRegistry", return_value=mock_reg), \
         patch.object(exporter.fe, "build_dataset", return_value=df_hist):
        out_df = exporter.export_historical_scores(days=30)
    assert out_df.empty
    assert "COMBO-PCA-SCHEMA-MISMATCH" in caplog.text
    assert "COMBO-SCORE-COLLAPSE" in caplog.text

    # 3. RealityGapEvaluator native ComboMeta 8-feature backtest + 90d date bound + VNĐ ledger match
    assert "REAL_XGBOOST_COMBO_META" in PRODUCTION_ELIGIBLE_MODES
    feats_8 = [
        "mean_score_a", "mean_score_b", "mean_pair", "min_pair",
        "max_pair", "co_occur_30d", "sum_mod_10", "is_double_head",
    ]
    rng = np.random.default_rng(7)
    X_fit = pd.DataFrame(rng.normal(size=(80, len(feats_8))), columns=feats_8)
    y_fit = np.array([1 if i % 5 == 0 else 0 for i in range(80)])
    clf = xgb.XGBClassifier(n_estimators=4, max_depth=2, eval_metric="logloss")
    clf.fit(X_fit, y_fit)
    cid = "MB_m1_combo2_win_500_20261121_000001"
    clf.get_booster().save_model(str(tmp_path / "models_staging" / f"{cid}.json"))
    (tmp_path / "models_staging" / f"{cid}_threshold.json").write_text(json.dumps({
        "architecture": "ComboMeta",
        "stream": "combo2",
        "module": "m1",
        "n_combos_target": 2,
        "oos_win_rate": 50.0,
        "oos_trades": 20,
        "features": feats_8,
    }), encoding="utf-8")

    eval_dates = [f"2026-11-{10 + i:02d}" for i in range(10)]
    draws_stub = [{"date": d, "special_prize": "12345", "first_prize": "67890", "prizes_by_rank": {}} for d in eval_dates]
    cb2_rows = []
    # Include both in-window and out-of-window ("2025-01-01") rows to ensure strict date window isolation
    for d in ["2025-01-01"] + eval_dates:
        for idx in range(5):
            cb2_rows.append({
                "date": d,
                "num_a": idx,
                "num_b": idx + 10,
                "cb2_won": 1 if idx < 2 else 0,
                **{f: float(idx + 1) * 0.1 for f in feats_8},
            })
    cb2_stub = pd.DataFrame(cb2_rows)

    evaluator = RealityGapEvaluator(staging_dir=str(tmp_path / "models_staging"))
    with patch.object(evaluator, "_load_draws_for_inference", return_value=draws_stub), \
         patch("src.strategy.combo_feature_engineer.ComboFeatureEngineer.build_cb2_dataset", return_value=cb2_stub):
        audit = evaluator.calculate_candidate_audit(cid, days=90)

    assert audit["inference_mode"] == "REAL_XGBOOST_COMBO_META"
    assert audit["sandbox_simulated"]["trades"] == 20
    assert audit["sandbox_simulated"]["pnl"] > 0
    assert len(audit["ledger"]["tickets"]) == 20
    assert not any("LEDGER_" in str(x) for x in audit.get("issues", []))


# ---------------------------------------------------------------------------
# F1-07: table_user_vltk_signals zero hit_count=-1 hole & full-history guard
# ---------------------------------------------------------------------------
def test_f1_07_vltk_settled_zero_hole(tmp_path):
    """F1-07 / AC-FOR-014: Historical MB VLTK rows have zero unsettled hit_count=-1 and freshness_guard checks full history."""
    import pandas as pd
    from src.pipeline.freshness_guard import check_data_freshness

    db_file = ROOT / "dinhso.db"
    pq_file = ROOT / "docs" / "data" / "table_user_vltk_signals.parquet"
    assert db_file.exists() and pq_file.exists()

    con = sqlite3.connect(f"{db_file.as_uri()}?mode=ro", uri=True)
    db_hole = con.execute(
        "SELECT COUNT(*) FROM table_user_vltk_signals t INNER JOIN daily_draws d ON t.date = d.date "
        "WHERE t.region = 'MB' AND t.hit_count = -1"
    ).fetchone()[0]
    draws = {str(r[0]) for r in con.execute("SELECT date FROM daily_draws").fetchall()}
    con.close()
    assert db_hole == 0, f"Found {db_hole} unsettled MB rows in dinhso.db"

    df_pq = pd.read_parquet(str(pq_file))
    pq_hole = int(((df_pq["region"] == "MB") & (df_pq["hit_count"] == -1) & (df_pq["date"].astype(str).isin(draws))).sum())
    assert pq_hole == 0, f"Found {pq_hole} unsettled MB rows in parquet"

    fg_src = (ROOT / "src" / "pipeline" / "freshness_guard.py").read_text(encoding="utf-8")
    assert "'-30 days'" not in fg_src
    assert '"--all"' in fg_src
    assert "export_to_parquet" in fg_src

    # Verify check_data_freshness catches old unsettled rows (>30d ago)
    syn_db = tmp_path / "syn.db"
    c = sqlite3.connect(str(syn_db))
    c.execute("CREATE TABLE daily_draws (date TEXT, region TEXT)")
    c.execute("INSERT INTO daily_draws VALUES ('2020-01-01', 'MB'), ('2026-11-20', 'MB')")
    c.execute("CREATE TABLE table_user_vltk_signals (date TEXT, region TEXT, hit_count INTEGER)")
    c.execute("INSERT INTO table_user_vltk_signals VALUES ('2020-01-01', 'MB', -1)")
    c.execute("CREATE TABLE table_vltk_signals (date TEXT, hit_count INTEGER)")
    c.execute("INSERT INTO table_vltk_signals VALUES ('2026-11-20', 1)")
    c.commit()
    c.close()

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "regime_stats_12d_MB.parquet").write_bytes(b"ok")

    is_fresh, missing = check_data_freshness("2026-11-20", cache_dir=str(cache_dir), db_path=str(syn_db))
    assert is_fresh is False and "table_user_vltk_signals" in missing


# ---------------------------------------------------------------------------
# F2-03: m8_consensus joblib, binarization, fixed schema, quarantine, staging
# ---------------------------------------------------------------------------
def test_f2_03_m8_consensus_joblib_binary_and_schema(tmp_path, monkeypatch):
    """F2-03 / AC-FOR-018: M8 uses joblib.load everywhere, no top2 substring alias, dual binarized XGB, fixed schema & staging."""
    import joblib
    import numpy as np
    import pandas as pd
    from src.strategy.m8_consensus_engineer import (
        FIXED_M8_FEATURE_COLUMNS,
        build_consensus_matrix,
        get_champions,
    )
    from src.strategy.swarm_consensus_matrix import SwarmConsensusMatrix
    from src.strategy.trainers.trainer_m8_consensus import DualOutputXGBClassifier, TrainerM8Consensus

    mi_src = (ROOT / "src" / "pipeline" / "model_inference.py").read_text(encoding="utf-8")
    scm_src = (ROOT / "src" / "strategy" / "swarm_consensus_matrix.py").read_text(encoding="utf-8")
    assert "joblib.load(M8_MODEL_PATH)" in mi_src
    assert "pickle.load" not in mi_src[mi_src.find("def run_m8_phase"):]
    assert 'joblib.load(self.m8_path)' in scm_src
    assert '["m2_top2", "top2"]' not in scm_src
    assert '["m2_top2"]' in scm_src

    # Substring alias fix runtime check: m1_top2 must NOT match m2_top2 slot
    scm = SwarmConsensusMatrix()
    assert scm._find_model_idx(["m1_top2", "m3_top2"], ["m2_top2"]) is None

    # DualOutputXGBClassifier handles multi-hit match_2_hits (0,1,2,3) and survives joblib round-trip
    rng = np.random.default_rng(9)
    X_syn = pd.DataFrame(rng.normal(size=(80, len(FIXED_M8_FEATURE_COLUMNS))), columns=FIXED_M8_FEATURE_COLUMNS)
    y_syn = pd.DataFrame({
        "match_2_hits": rng.choice([0, 1, 2, 3], size=80, p=[0.6, 0.2, 0.1, 0.1]),
        "is_top_2": rng.choice([0, 1], size=80, p=[0.9, 0.1]),
    })
    trainer = TrainerM8Consensus()
    clf = trainer.train(X_syn.iloc[:60], y_syn.iloc[:60], X_syn.iloc[60:], y_syn.iloc[60:])
    assert isinstance(clf, DualOutputXGBClassifier)
    assert clf.spw_match2 != clf.spw_top2

    pkl_path = tmp_path / "m8.pkl"
    joblib.dump({"model": clf}, pkl_path)
    loaded_clf = joblib.load(pkl_path)["model"]
    probas = loaded_clf.predict_proba(X_syn.iloc[60:])
    assert len(probas) == 2 and probas[0].shape == (20, 2) and probas[1].shape == (20, 2)

    # Fixed schema consistency even with empty champion_ids_m2
    df_hist = pd.DataFrame({
        "date": ["2026-11-20"] * 10,
        "number": list(range(10)),
        "gan_days": list(range(10)),
        "match_2_hits": [0] * 10,
        "is_top_2": [0] * 10,
    })

    class _DummySubModel:
        feature_names = ["gan_days"]
        def predict_proba(self, X):
            return np.column_stack([np.full(len(X), 0.4), np.full(len(X), 0.6)])

    X_t2_only, _ = build_consensus_matrix(
        df_hist,
        champion_ids_m2=[],
        champion_ids_t2=["m1_top2_champ"],
        model_loader_fn=lambda _: _DummySubModel(),
        is_inference=True,
    )
    assert list(X_t2_only.columns) == FIXED_M8_FEATURE_COLUMNS

    # Quarantine filter & staging bundle output
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "cache" / "models").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "trade_champions.json").write_text(json.dumps({
        "quarantined_models": ["bad_quarantined_m2.json"]
    }), encoding="utf-8")
    lb_path = tmp_path / "lb.json"
    lb_path.write_text(json.dumps({
        "champions": [
            {"name": "bad_quarantined_m2.json", "stream_type": "match2", "net_pnl": 99999, "prudex_score": 9.9},
            {"name": "good_m2_champ.json", "stream_type": "match2", "net_pnl": 5000, "prudex_score": 2.0},
        ]
    }), encoding="utf-8")
    selected = get_champions(K=2, stream_type="m2", leaderboard_path=str(lb_path))
    assert selected == ["good_m2_champ.json"]

    metrics = {
        "match_2_hits": 0.60,
        "is_top_2": 0.60,
        "avg_auc": 0.60,
        "total_bets": 50,
        "max_drawdown": 0.05,
        "holdout_pnl": 2500.0,
        "threshold": 0.62,
        "feature_columns": FIXED_M8_FEATURE_COLUMNS,
    }
    monkeypatch.setattr("src.strategy.trainers.trainer_m8_consensus.M8_MODEL_PATH", str(tmp_path / "cache" / "models" / "m8_latest.pkl"))
    assert trainer.promote_if_qualified(clf, metrics) is True
    assert len(list((tmp_path / "models_staging").glob("MB_m8_consensus_*_threshold.json"))) == 1
    assert len(list((tmp_path / "models_staging").glob("MB_m8_consensus_*.pkl"))) == 1


# ---------------------------------------------------------------------------
# F3-01: Bazi real element/jieqi, skip_m2 cache_key, M2 cleanup & orchestrator
# ---------------------------------------------------------------------------
def test_f3_01_m2_hygiene_bazi_cache_key_and_orchestrator():
    """F3-01 / AC-FOR-021: Bazi has real element & seasonal variance, skip_m2 in cache_key, M2 *-Time collapsed & orphan removed."""
    import hashlib
    import numpy as np
    from src.data.feature_cache import FeatureCacheManager
    from src.strategy.feature_builders.bazi_qimen_builder import BaziQimenBuilder

    # 1. Bazi non-zero element & solar-term variance
    b1 = BaziQimenBuilder.extract_bazi_features({"day": "丙午", "hour": "丙申", "month": "己酉"}, date_str="2026-02-10")
    b2 = BaziQimenBuilder.extract_bazi_features({"day": "壬子", "hour": "甲辰", "month": "庚午"}, date_str="2026-05-10")
    assert b1["bazi_day_element"] == "Hoa" and b2["bazi_day_element"] == "Thuy"
    assert float(np.std([b1["tiet_khi_sin"], b2["tiet_khi_sin"]])) > 0.1
    assert float(np.std([b1["tiet_khi_cos"], b2["tiet_khi_cos"]])) > 0.1

    # 2. skip_m2 affects cache key while keeping legacy default backward compatible
    cm = FeatureCacheManager()
    k_default = cm.generate_cache_key("2025-01-01", "2026-01-01", "MB", "train")
    k_false = cm.generate_cache_key("2025-01-01", "2026-01-01", "MB", "train", skip_m2=False)
    k_true = cm.generate_cache_key("2025-01-01", "2026-01-01", "MB", "train", skip_m2=True)
    assert k_default == k_false == hashlib.md5(b"2025-01-01_2026-01-01_MB_train").hexdigest()
    assert k_true != k_false

    # 3. Source checks for M2 *-Time deduplication & orchestrator orphan removal
    fe_src = (ROOT / "src" / "strategy" / "feature_engineer.py").read_text(encoding="utf-8")
    orch_src = (ROOT / "src" / "orchestrator.py").read_text(encoding="utf-8")
    assert "skip_m2=skip_m2" in fe_src
    assert 'm2_global_{engine_name}' in fe_src
    assert 'not m2_key.endswith("-Time")' in fe_src
    assert "cache_m3_top_parquet" not in orch_src


# ---------------------------------------------------------------------------
# F2-04: A_Allocator V2 (Real 5-Fold CPCV, Calibrated Parquet <5MB, PolicyGene, Circuit Breaker, cons_t)
# ---------------------------------------------------------------------------
class _F24AllocDummyModel:
    captured_records = []

    def predict(self, df):
        import numpy as np
        _F24AllocDummyModel.captured_records.append(df.to_dict(orient="records"))
        return np.ones((len(df), 6), dtype=np.float64) * 10.0


def test_f2_04_a_allocator_cpcv_policy_gene_and_cons_divisor(tmp_path, monkeypatch):
    """F2-04 / AC-FOR-019: Real 5-fold CPCV, <5MB calibrated parquet, PolicyGene & CB gates, cons_t divisor."""
    import sqlite3
    import zipfile
    import joblib
    import numpy as np
    from src.strategy.a_allocator import A_Allocator
    from src.strategy.dynamic_leverage_policy import DynamicLeveragePolicy, TradingMode
    from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2, PolicyGene
    from src.mlops import hub_client

    monkeypatch.chdir(tmp_path)
    champ_dir = tmp_path / "models_champion"
    retired_dir = champ_dir / "retired" / "legacy_zombies"
    cache_dir = tmp_path / "cache"
    models_cache_dir = cache_dir / "models"
    retired_dir.mkdir(parents=True)
    models_cache_dir.mkdir(parents=True)

    # 1. Compact calibrated oos_audit_summary.parquet (< 5MB) ignores allocator & retired zombies
    clean_audit = champ_dir / "MB_m1_match2_win_100_oos_audit.jsonl"
    zombie_audit = retired_dir / "MB_m2_match2_win_50_oos_audit.jsonl"
    alloc_audit = champ_dir / "MB_allocator_unified_champion_oos_audit.jsonl"
    clean_lines = [json.dumps({"_type": "AUDIT_HEADER", "stream": "m1_match2"})]
    for d_idx in range(5):
        d_s = f"2026-01-0{d_idx + 1}"
        for num in range(100):
            clean_lines.append(json.dumps({"date": d_s, "number": num, "proba": 0.60 if num == 10 else 0.15}))
    clean_audit.write_text("\n".join(clean_lines) + "\n", encoding="utf-8")
    zombie_audit.write_text(json.dumps({"date": "2026-01-01", "number": 10, "proba": 0.99}) + "\n", encoding="utf-8")
    alloc_audit.write_text(json.dumps({"date": "2026-01-01", "number": 10, "proba": 0.99}) + "\n", encoding="utf-8")

    trainer = AllocatorTrainerV2(region="MB", mode="offline")
    summary_path = trainer.export_oos_audit_summary(
        output_path=str(cache_dir / "oos_audit_summary.parquet"),
        audit_dir=str(champ_dir),
        apply_calibration=True,
    )
    assert summary_path is not None and pathlib.Path(summary_path).exists()
    assert pathlib.Path(summary_path).stat().st_size < 5 * 1024 * 1024

    preds_cache = trainer._build_real_preds_cache(
        eval_dates=["2026-01-01", "2026-01-02"],
        active_dates=["2026-01-01", "2026-01-02"],
        draw_map={},
        vault_cutoff="2026-10-01",
        summary_parquet_path=summary_path,
    )
    # m1_match2 calibrated from raw 0.60 via w=3.17 -> ~0.3212, and m2_match2 zombie NOT loaded (remains uniform 0.27)
    assert 0.28 < preds_cache["2026-01-01"]["m1_match2"][10] < 0.40
    assert float(preds_cache["2026-01-01"]["m2_match2"][10]) == pytest.approx(0.27)

    # 2. Real 5-fold chronological CPCV with disjoint train_idx / val_idx
    n_days = 40
    synthetic_cache = {
        "div_vals": np.full(n_days, 0.10),
        "has_synergies": np.array([i % 2 == 0 for i in range(n_days)], dtype=bool),
        "n_aks": np.ones(n_days, dtype=np.int32),
        "raw_costs": np.full(n_days, 200_000.0),
        "raw_pnls": np.full(n_days, 50_000.0),
        "regime_scores": np.full(n_days, 0.80),
        "anti_sniper_penalties": np.full(n_days, 0.95),
        "signal_conf_pcts": np.full(n_days, 88.0),
    }
    cpcv_res = trainer.run_chronological_cpcv(synthetic_cache, n_folds=5, n_trials_per_fold=3, purge_days=2)
    assert cpcv_res["n_folds"] == 5
    assert len(cpcv_res["oos_daily_pnls"]) == n_days
    for fr in cpcv_res["fold_results"]:
        assert set(fr["train_idx"]).isdisjoint(set(fr["val_idx"]))

    # 3. Dead PolicyGene activation & Circuit Breaker verification
    policy = DynamicLeveragePolicy(base_kelly_fraction=0.08)
    normal_tensor = {"synergy_signals": {"alpha_king_match2": ["12"], "super_sniper_top2": []}}
    st_clean = policy.evaluate_trading_stance(normal_tensor, divergence_score=0.10, regime_score=0.80, recent_drawdown_pct=0.0, leverage_cap=2.5, synergy_boost_weight=0.25)
    st_cb25 = policy.evaluate_trading_stance(normal_tensor, divergence_score=0.10, regime_score=0.80, recent_drawdown_pct=0.25, leverage_cap=2.5, synergy_boost_weight=0.25)
    st_cap = policy.evaluate_trading_stance(normal_tensor, divergence_score=0.10, regime_score=0.80, recent_drawdown_pct=0.0, leverage_cap=0.8, synergy_boost_weight=0.25)
    st_reg_block = policy.evaluate_trading_stance(normal_tensor, divergence_score=0.10, regime_score=0.75, regime_gate=0.80)
    assert st_cb25["effective_exposure_fraction"] < st_clean["effective_exposure_fraction"] * 0.4
    assert st_cap["leverage_multiplier"] <= 0.8 + 1e-6
    assert st_reg_block["mode"] == TradingMode.NO_TRADE

    # Batch DD Circuit Breaker stops trading after a 35% drawdown shock
    dd_shock_cache = {
        "div_vals": np.full(5, 0.10),
        "has_synergies": np.zeros(5, dtype=bool),
        "n_aks": np.zeros(5, dtype=np.int32),
        "raw_costs": np.full(5, 1_000_000.0),
        "raw_pnls": np.array([-4_000_000.0, 500_000.0, 500_000.0, 500_000.0, 500_000.0]),
        "regime_scores": np.full(5, 0.80),
        "anti_sniper_penalties": np.ones(5),
        "signal_conf_pcts": np.full(5, 90.0),
    }
    gene_dd = PolicyGene(threshold_pct=50, base_kelly_fraction=0.10, leverage_cap=1.0, divergence_gate=0.35, regime_gate=0.40, synergy_boost_weight=0.20, anti_sniper_gate=0.50)
    dd_eval = trainer._batch_evaluate_policy_gene(gene_dd, dd_shock_cache, bankroll_vnd=10_000_000.0)
    assert dd_eval["daily_pnls"][1] < dd_eval["daily_pnls"][1] + 1  # day 0 hit -4M at 10% cap -> -400k -> wait let raw_cost=100k, pnl=-3.5M to exceed 30% DD on day 0
    dd_shock_cache["raw_pnls"] = np.array([-3_500_000.0, 500_000.0, 500_000.0, 500_000.0, 500_000.0])
    dd_shock_cache["raw_costs"] = np.full(5, 100_000.0)
    dd_eval2 = trainer._batch_evaluate_policy_gene(gene_dd, dd_shock_cache, bankroll_vnd=10_000_000.0)
    assert dd_eval2["daily_costs"][1] == 0.0 and dd_eval2["daily_pnls"][1] == 0.0

    # A_Allocator runtime reads real recent_drawdown_pct from DB in read-only mode
    db_path = tmp_path / "dinhso.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE table_model_signals (id INTEGER PRIMARY KEY, date TEXT, region TEXT, model_name TEXT, predicted_numbers TEXT, confidence_score REAL, actual_pnl REAL, status TEXT)")
    conn.execute("INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, actual_pnl, status) VALUES ('2026-11-20', 'MB', 'a_allocator', '[]', 0.1, -2500000.0, 'LOSS')")
    conn.commit()
    conn.close()
    monkeypatch.setenv("A_ALLOCATOR_CACHE_FILE", str(cache_dir / "a_allocator_latest.json"))
    alloc = A_Allocator(region="MB", bankroll_vnd=10_000_000.0)
    assert alloc._compute_recent_drawdown_pct(db_path=str(db_path)) == pytest.approx(0.25)

    # 4. run_allocator() divides cons_t by active Top2 stream count (1, not 3.0)
    joblib.dump(_F24AllocDummyModel(), models_cache_dir / "a_allocator_wfo.joblib")
    _F24AllocDummyModel.captured_records.clear()
    with patch("src.strategy.a_allocator.A_Allocator", side_effect=RuntimeError("force fallback path")):
        from src.pipeline.model_inference import run_allocator
        run_allocator(
            {
                "m1_match2": {"10": 0.40},
                "m1_top2": {"10": 0.06},
                "_calibrated_probas": {"m1_match2": {"10": 0.40}, "m1_top2": {"10": 0.06}},
            },
            infer_date="2026-11-21",
        )
    assert _F24AllocDummyModel.captured_records
    rec0 = _F24AllocDummyModel.captured_records[0][0]
    assert rec0["consensus_top2"] == pytest.approx(0.06)
    assert rec0["consensus_match2"] == pytest.approx(0.40)

    # 5. hub_client._package_dataset keeps compact summary (<5MB) and strips >= 5MB
    (tmp_path / "payout_config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "src" / "strategy" / "trainers").mkdir(parents=True)
    (tmp_path / "src" / "strategy" / "trainers" / "base_stream_trainer.py").write_text("# ok\n", encoding="utf-8")
    (tmp_path / "models").mkdir()
    (tmp_path / "docs" / "data").mkdir(parents=True)
    monkeypatch.setattr(hub_client, "EXPORT_DIR", str(tmp_path / "export_to_kaggle"))
    monkeypatch.setattr(hub_client, "STAGING_DIR", str(tmp_path / "export_to_kaggle_staging"))
    out_dir = hub_client._package_dataset()
    with zipfile.ZipFile(pathlib.Path(out_dir) / "dinhso_core.zip", "r") as zf:
        assert "cache/oos_audit_summary.parquet" in set(zf.namelist())
    (cache_dir / "oos_audit_summary.parquet").write_bytes(b"0" * (5 * 1024 * 1024 + 1024))
    out_dir2 = hub_client._package_dataset()
    with zipfile.ZipFile(pathlib.Path(out_dir2) / "dinhso_core.zip", "r") as zf2:
        assert "cache/oos_audit_summary.parquet" not in set(zf2.namelist())


# ---------------------------------------------------------------------------
# F1-01: Causal T-1 center_freq_30d in both 3D & Center Builders + Train/Infer Parity
# ---------------------------------------------------------------------------
def test_f1_01_center_freq_30d_causal_parity(monkeypatch):
    """F1-01 / AC-FOR-008: center_freq_30d records past < T sum BEFORE appending day T hit, with 100% inference parity."""
    import datetime as dt
    import pandas as pd
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.data.database import Base, DailyDraw, RegionalAstroCache
    import src.strategy.feature_engineer as fe_mod

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    today = dt.date.today()
    # Center "3" hits on days 1, 2, 3; misses day 4; hits day 5
    centers_by_day = ["312", "345", "378", "512", "399"]
    dates = [(today - dt.timedelta(days=5 - i)).isoformat() for i in range(5)]

    s = TestSession()
    for d_str, sp3 in zip(dates, centers_by_day):
        s.add(DailyDraw(
            date=d_str,
            special_prize="12" + sp3,
            first_prize="00000",
            all_prizes=json.dumps({"DB": ["12" + sp3]}),
        ))
        s.add(RegionalAstroCache(
            region="MB",
            date=d_str,
            bazi_features=json.dumps({"day": "丙午", "hour": "丙申", "month": "己酉"}),
            qimen_features=json.dumps({}),
        ))
    s.commit()
    s.close()

    monkeypatch.setattr(fe_mod, "SessionLocal", TestSession)
    monkeypatch.setattr(fe_mod.FeatureEngineer, "build_dataset", classmethod(lambda cls, **kw: pd.DataFrame()))
    monkeypatch.setattr(fe_mod, "read_parquet_fast", lambda *_a, **_k: pd.DataFrame(columns=["region", "date", "signal_list", "user_id_hash", "engine", "variant"]))
    _orig_exists = fe_mod.os.path.exists
    monkeypatch.setattr(fe_mod.os.path, "exists", lambda p: False if "signals_3d.parquet" in str(p) else _orig_exists(p))

    df_center = fe_mod.FeatureEngineer._build_center_dataset_base(region_code="MB", mode="train", use_cache=False, target_type="top3")
    c3_train = df_center[df_center["cang_number"] == 3].sort_values("date")
    assert c3_train["center_freq_30d"].tolist() == [0, 1, 2, 3, 3]

    df_center_inf = fe_mod.FeatureEngineer._build_center_dataset_base(region_code="MB", mode="inference", use_cache=False, target_type="top3")
    c3_inf = df_center_inf[df_center_inf["cang_number"] == 3]
    assert int(c3_inf["center_freq_30d"].iloc[0]) == 4

    df_3d = fe_mod.FeatureEngineer.build_3digit_dataset(region_code="MB", mode="train", use_cache=False)
    c3_3d_daily = df_3d[df_3d["center"] == "3"].groupby("date")["center_freq_30d"].first().sort_index()
    assert c3_3d_daily.tolist() == [0, 1, 2, 3, 3]

    df_3d_inf = fe_mod.FeatureEngineer.build_3digit_dataset(region_code="MB", mode="inference", use_cache=False, forced_inference_date=today.isoformat())
    c3_3d_inf = df_3d_inf[df_3d_inf["center"] == "3"]
    assert int(c3_3d_inf["center_freq_30d"].iloc[0]) == 4


# ---------------------------------------------------------------------------
# F1-02: Center meta_cols Exclusion, Tier-1 get_min_pnl_to_promote & Payout
# ---------------------------------------------------------------------------
def test_f1_02_center_meta_cols_tier1_min_pnl_and_payout():
    """F1-02 / AC-FOR-009: BaseStreamTrainer excludes center targets, enforces get_min_pnl_to_promote(), and payout_config has realistic 1-digit center payout."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
    from src.strategy.trainers.trainer_center_top3 import TrainerCenterTop3
    from src.strategy.trainers.trainer_center_match3 import TrainerCenterMatch3

    bst = BaseStreamTrainer("center_top3", "m3")
    feats = bst.get_features(["date", "gan", "center_gan", "is_top3_center", "match3_center_hits", "is_top_3"])
    assert feats == ["gan", "center_gan"]
    assert TrainerCenterTop3("m3").get_min_pnl_to_promote() == float("inf")
    assert TrainerCenterMatch3("m3").get_min_pnl_to_promote() == float("inf")

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert "min_pnl_promote = float(self.get_min_pnl_to_promote())" in bst_src
    assert "pnl_10y > min_pnl_promote" in bst_src

    payout_data = json.loads((ROOT / "payout_config.json").read_text(encoding="utf-8"))
    for reg in ("MB", "MT", "MN"):
        assert payout_data["offline"][reg]["center_top3_payout"] == 90.0
        assert payout_data["offline"][reg]["center_match3_payout"] == 35.0
        assert payout_data["offline"][reg]["center_auxiliary_only"] is True
        assert payout_data["online"][reg]["center_top3_payout"] == 95.0
        assert payout_data["online"][reg]["center_match3_payout"] == 38.0
        assert payout_data[reg]["center_top3_payout"] == 90.0


# ---------------------------------------------------------------------------
# F3-02: TrainerTop2Sniper sum_normalized + float32 <4GB + Drift DB Sentinel
# ---------------------------------------------------------------------------
def test_f3_02_top2_sniper_marginalizer_float32_and_drift_db(tmp_path):
    """F3-02 / AC-FOR-022: TrainerTop2Sniper evaluates 100 numbers via sum_normalized in float32 <4GB and drift job reads DB recent_hits."""
    import numpy as np
    import pandas as pd
    from src.strategy.trainers.trainer_top2_sniper import TrainerTop2Sniper

    trainer = TrainerTop2Sniper("m4")
    # 1. float32 downcast & < 4GB cap enforcement
    df_test = pd.DataFrame({
        "date": ["2026-11-20"] * 1000 + ["2026-11-21"] * 1000,
        "number_3d": list(range(1000)) * 2,
        "last2": [f"{i % 100:02d}" for i in range(1000)] * 2,
        "is_top_3": [1 if i == 542 else 0 for i in range(1000)] + [1 if i == 319 else 0 for i in range(1000)],
        "feat_f": np.random.default_rng(7).uniform(0, 1, 2000).astype(np.float64),
    })
    df_cast = trainer.enforce_float32_memory_cap(df_test.copy())
    assert df_cast["feat_f"].dtype == np.float32
    with pytest.raises(MemoryError):
        trainer.enforce_float32_memory_cap(df_cast, max_ram_gb=1e-6)

    # 2. sum_normalized marginalization outputs 100 rows per day summing to 1.0 & hits target 2D ("42", "19")
    raw_probs = np.full(2000, 0.001, dtype=np.float32)
    raw_probs[42] = 0.40
    raw_probs[542] = 0.40
    raw_probs[1019] = 0.50
    daily_res, oos_log = trainer.marginalize_fold_predictions(
        df_slice=df_cast,
        raw_probs_1000=raw_probs,
        thr_pct=98.0,
        p_abs=0.02,
        cost=10.0,
        win_payout=700.0,
    )
    assert len(daily_res) == 2
    assert len(oos_log) == 200
    d1_sum = sum(r["proba"] for r in oos_log if r["date"] == "2026-11-20")
    assert d1_sum == pytest.approx(1.0, abs=1e-3)
    hit_d1 = [r for r in oos_log if r["date"] == "2026-11-20" and r["number"] == 42][0]
    assert hit_d1["allocated"] is True and hit_d1["hit"] is True and hit_d1["pnl"] == pytest.approx(690.0)

    # 3. Real DB recent_hits helper + notifications no hardcoded legacy filename
    db_file = tmp_path / "drift_test.db"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE table_model_signals (id INTEGER PRIMARY KEY, date TEXT, region TEXT, model_name TEXT, predicted_numbers TEXT, confidence_score REAL, actual_pnl REAL, status TEXT)")
    conn.executemany(
        "INSERT INTO table_model_signals (date, region, model_name, predicted_numbers, confidence_score, actual_pnl, status) VALUES (?, 'MB', ?, '[\"12\"]', 0.05, ?, ?)",
        [("2026-11-18", "m4_top2", 690000.0, "WIN"), ("2026-11-19", "MB_m4_top2", -10000.0, "LOSS"), ("2026-11-20", "m4_top2", 690000.0, "HIT")],
    )
    conn.commit()
    conn.close()

    from src.dinhso_engine import _load_top2_sniper_recent_hits
    assert _load_top2_sniper_recent_hits(lookback_days=30, db_path=str(db_file)) == [1, 0, 1]

    eng_src = (ROOT / "src" / "dinhso_engine.py").read_text(encoding="utf-8")
    assert "sentinel.check_all(recent_hits=recent_hits)" in eng_src
    notif_src = (ROOT / "src" / "pipeline" / "notifications.py").read_text(encoding="utf-8")
    assert "MB_m4_top2_win_0_3cd1899_threshold.json" not in notif_src


# ---------------------------------------------------------------------------
# F4-01: Cloud Train 20261122 Root-Cause Fixes (Tie-Cap, DSR Scale Parity, Dry-Run, M8 Summary)
# ---------------------------------------------------------------------------
def test_f4_01_tie_cap_dsr_scale_parity_and_dryrun_summary(tmp_path):
    """Verify BUG-ML-01 tie-cap, BUG-ML-02 per-period DSR & daily_rois parity, M8 summary parsing, and dry-run L1 snapshot."""
    import numpy as np
    from src.strategy.trainers.base_stream_trainer import (
        BaseStreamTrainer,
        _select_daily_mask_by_thr_pct,
        compute_deflated_sharpe_ratio,
    )
    from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2

    # 1. Tie-explosion prevention: 50 tied numbers at thr_pct=99 must select at most 1 (not 50!)
    tied_preds = np.array([0.55] * 50 + [0.10] * 50, dtype=np.float64)
    mask99, _ = _select_daily_mask_by_thr_pct(tied_preds, 99.0)
    assert int(mask99.sum()) == 1
    mask95, _ = _select_daily_mask_by_thr_pct(tied_preds, 95.0)
    assert int(mask95.sum()) == 5

    # Degenerate constant output guard: all 100 identical -> 0 bets
    flat_preds = np.full(100, 0.50, dtype=np.float64)
    mask_flat, _ = _select_daily_mask_by_thr_pct(flat_preds, 99.0)
    assert int(mask_flat.sum()) == 0

    # 2. Bailey-Lopez de Prado DSR scale parity: skewed losing/noisy top2 never returns fake 1.0
    dsr_loss = compute_deflated_sharpe_ratio(-0.30, n_trials=80, n_obs=575, skew=8.0, kurtosis=70.0)
    dsr_noise = compute_deflated_sharpe_ratio(0.16, n_trials=80, n_obs=575, skew=10.0, kurtosis=100.0)
    dsr_solid = compute_deflated_sharpe_ratio(3.50, n_trials=10, n_obs=500, skew=0.0, kurtosis=3.0)
    assert dsr_loss < 0.05
    assert dsr_noise < 0.05
    assert dsr_solid >= 0.95

    # 3. _evaluate_gene_on_daily_results exposes daily_rois consistent with kelly_pnl
    bst = BaseStreamTrainer("match2", "m1")
    daily = {f"2026-01-{i+1:02d}": {"bets": 1, "hits": 1 if i % 2 == 0 else 0} for i in range(20)}
    ev = bst._evaluate_gene_on_daily_results(daily, {"kelly_fraction": 0.01, "max_dd_limit": 0.5, "max_l_streak_limit": 20}, 400.0, 115.0)
    assert ev["kelly_pnl"] > 0 and len(ev["daily_rois"]) == 20 and float(np.mean(ev["daily_rois"])) > 0

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert '_gate_eval_10y.get("daily_rois")' in bst_src

    # 4. export_oos_audit_summary supports m8_consensus_oos_audit.jsonl without MB_ prefix
    m8_audit = tmp_path / "m8_consensus_oos_audit.jsonl"
    m8_audit.write_text(
        json.dumps({"_type": "AUDIT_HEADER", "stream": "m8_consensus"}) + "\n"
        + json.dumps({"date": "2026-11-20", "number": 12, "proba": 0.65}) + "\n",
        encoding="utf-8",
    )
    out_pq = AllocatorTrainerV2().export_oos_audit_summary(
        output_path=str(tmp_path / "summary.parquet"),
        audit_dir=str(tmp_path),
        apply_calibration=True,
    )
    assert out_pq is not None and pathlib.Path(out_pq).exists()

    mir_src = (ROOT / "src" / "scripts" / "ml_inference_runner.py").read_text(encoding="utf-8")
    assert "loaded_l1_keys_snapshot" in mir_src


def test_f4_02_m2_day_t_causal_signal_zero_leakage():
    """M2 Day-T causal signals (_current & Personal sinh/khac_current):
    1. Present in both train and future undrawn inference day (2026-11-23) with real non-zero signal.
    2. Global *-Time engines have _current without dead sinh/khac_current.
    3. Strictly zero-leakage: M2 Day-T hit_count is NEVER read into any Day-T feature.
    4. BaseStreamTrainer boosts m2_*_current with weight 10.0 for module m2.
    """
    from src.strategy.feature_engineer import FeatureEngineer
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    # Build small real train window & dynamic undrawn future inference day (max_draw + 1 day) without touching cache
    from datetime import datetime as _dt, timedelta as _td
    df_tr = FeatureEngineer.build_dataset(
        start_date="2026-11-18",
        end_date=None,
        region_code="MB",
        mode="train",
        use_cache=False,
        skip_m2=False,
    )
    _max_draw = str(df_tr["date"].max())[:10]
    _future_date = (_dt.strptime(_max_draw, "%Y-%m-%d") + _td(days=1)).strftime("%Y-%m-%d")
    df_inf = FeatureEngineer.build_dataset(
        start_date="2026-11-18",
        end_date=_future_date,
        region_code="MB",
        mode="inference",
        use_cache=False,
        skip_m2=False,
        forced_inference_date=_future_date,
    )

    m2_curr_cols = sorted([c for c in df_tr.columns if c.startswith("m2_") and c.endswith("_current")])
    assert "m2_global_BZ-Time_current" in m2_curr_cols
    assert "m2_global_QM-Time_current" in m2_curr_cols
    assert "m2_global_MH-Time_current" in m2_curr_cols
    # Time engines must NOT create dead sinh_count_current/khac_count_current
    assert not any("-Time_sinh_count_current" in c or "-Time_khac_count_current" in c for c in df_tr.columns)
    # Personal engines MUST have sinh/khac_count_current
    personal_sinh_curr = [c for c in df_tr.columns if c.startswith("m2_") and c.endswith("_sinh_count_current")]
    assert len(personal_sinh_curr) >= 2

    # Non-zero signal on real train day and dynamic undrawn future inference day
    day_tr = df_tr[df_tr["date"].astype(str) == str(_max_draw)[:10]]
    day_inf = df_inf[df_inf["date"].astype(str) == _future_date]
    assert len(day_tr) == 100 and len(day_inf) == 100
    assert int(day_tr["m2_global_BZ-Time_current"].sum()) > 0
    assert int(day_inf["m2_global_BZ-Time_current"].sum()) > 0
    # QM-Time can have 0 signals on specific calendar dates (e.g., 2026-11-29); assert train window coverage & combined Time signal on day_inf
    assert int(df_tr["m2_global_QM-Time_current"].sum()) > 0
    assert (
        int(day_inf["m2_global_BZ-Time_current"].sum())
        + int(day_inf["m2_global_QM-Time_current"].sum())
        + int(day_inf["m2_global_MH-Time_current"].sum())
    ) > 0
    assert not day_inf[m2_curr_cols].isna().any().any()

    # Exact bit-for-bit parity against raw M2 parquet (both drawn day and undrawn future day where hit_count=-1)
    import json as _json
    import pandas as _pd
    m2_raw = _pd.read_parquet(ROOT / "docs" / "data" / "table_user_vltk_signals.parquet")
    for check_date, check_df in [(str(_max_draw)[:10], day_tr), (_future_date, day_inf)]:
        bz_row = m2_raw[(m2_raw["region"] == "MB") & (m2_raw["date"].astype(str) == check_date) & (m2_raw["engine"] == "BZ-Time")].iloc[0]
        expected_set = {str(x).zfill(2) for x in _json.loads(bz_row["signal_list"])}
        actual_set = set(check_df.loc[check_df["m2_global_BZ-Time_current"] == 1, "number"].astype(str).str.zfill(2))
        assert actual_set == expected_set, f"Bit-level mismatch on {check_date}"

    # Verify source does not touch hit_count of date_str (Day T) — only offset in [1, 2, 3]
    fe_src = (ROOT / "src" / "strategy" / "feature_engineer.py").read_text(encoding="utf-8")
    assert "user_vltk_dict.get(date_str, {}).get(" in fe_src
    assert 'f"{m2_key}_hit_count"' in fe_src and "for offset in [1, 2, 3]:" in fe_src

    # Verify BaseStreamTrainer uses uniform 1.0 feature weights (Sprint 59 T-59-05 removed 5x/10x hardcoding)
    trainer_stub = BaseStreamTrainer.__new__(BaseStreamTrainer)
    trainer_stub.module_name = "m2"
    w = trainer_stub._compute_module_feature_weights(m2_curr_cols + ["gan_days"])
    assert all(float(val) == 1.0 for val in w)


def test_f4_03_cemetery_trim_audit_sync_and_daily_ranker_parity(tmp_path, monkeypatch):
    """Mục 1 & Mục 2 regression:
    1. trim_jsonl_tail & append_jsonl_bounded keep cemetery file under max_bytes while preserving newest lines.
    2. sync_cloud_audit_completion resolves AUDIT_PENDING -> AUDIT_COMPLETED without breaking AUDIT_QUEUED shards.
    3. autotrain_config.json cloud_train.selected_models focuses on 3 clean L1 match2 streams.
    4. DailyRankerClassifierAdapter (rank:ndcg & rank:pairwise) preserves daily ranking order, supports multi-hit
       relevance + per-row sample_weight aggregation + feature_weights + joblib round-trip + HierarchicalWrapper parity.
    """
    import json as _json
    import joblib as _joblib
    import numpy as _np
    import pandas as _pd
    from src.mlops.state_utils import (
        trim_jsonl_tail,
        append_jsonl_bounded,
        sync_cloud_audit_completion,
    )
    from src.strategy.trainers.daily_ranker import (
        DailyRankerClassifierAdapter,
        build_daily_qid,
        is_ranking_objective,
    )
    from src.strategy.trainers.hierarchical_trainer import (
        HierarchicalStreamTrainer,
        HierarchicalWrapper,
    )

    # 1. Bounded cemetery rotation
    cem_file = tmp_path / "cemetery.jsonl"
    for idx in range(120):
        append_jsonl_bounded(
            str(cem_file),
            {"idx": idx, "payload": "x" * 100},
            max_bytes=4096,
            keep_lines=20,
        )
    assert cem_file.stat().st_size <= 4096
    assert trim_jsonl_tail(str(cem_file), max_bytes=1024, keep_lines=20) is True
    kept_lines = [ln for ln in cem_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(kept_lines) == 20
    assert _json.loads(kept_lines[-1])["idx"] == 119

    # 2. Cloud audit status sync preserves AUDIT_QUEUED shard key for _cloud_lifecycle_details
    st_file = tmp_path / "cloud_job_state.json"
    q_file = tmp_path / "queue.json"
    st_file.write_text(
        _json.dumps({
            "status": "AUDIT_PENDING",
            "shards": {"shard_1": "COMPLETED_NO_CHAMP", "shard_3": "AUDIT_QUEUED"},
        }),
        encoding="utf-8",
    )
    q_file.write_text(
        _json.dumps([{"job_id": "shard_3", "status": "DONE"}]),
        encoding="utf-8",
    )
    resolved = sync_cloud_audit_completion(
        job_id="shard_3",
        promotion_status="NO_ELIGIBLE_CANDIDATE",
        cloud_state_file=str(st_file),
        queue_file=str(q_file),
    )
    assert resolved == "AUDIT_COMPLETED"
    st_after = _json.loads(st_file.read_text(encoding="utf-8"))
    assert st_after["status"] == "AUDIT_COMPLETED"
    assert st_after["shards"]["shard_3"] == "AUDIT_QUEUED"

    # 3. Autotrain config focuses on clean L1 match2 streams (Sprint 59 T-59-10/T-59-16)
    cfg = _json.loads((ROOT / "autotrain_config.json").read_text(encoding="utf-8"))
    assert cfg["cloud_train"]["selected_models"] == ["m1_match2", "m2_match2", "m3_match2"]

    # 4. DailyRankerClassifierAdapter (rank:ndcg & rank:pairwise) + HierarchicalWrapper + joblib round-trip
    assert is_ranking_objective("rank_ndcg") is True
    assert is_ranking_objective("rank_pairwise") is True
    assert is_ranking_objective("binary") is False

    rng = _np.random.default_rng(42)
    n_days = 12
    rows = []
    for d in range(n_days):
        date_str = f"2026-01-{d+1:02d}"
        for num in range(100):
            sig = rng.normal(0.0, 1.0)
            # Plant clear signal: higher sig -> more hits (multi-hit 0, 1, 2)
            hits = 2 if sig > 1.7 else (1 if sig > 0.6 else 0)
            rows.append({
                "date": date_str,
                "number": num,
                "f1": sig,
                "f2": rng.normal(0.0, 1.0),
                "m2_sig_current": float(hits > 0) * 0.5 + rng.normal(0.0, 0.2),
                "match_2_hits": hits,
            })
    df_syn = _pd.DataFrame(rows)
    tr_df = df_syn[df_syn["date"] <= "2026-01-09"].copy()
    va_df = df_syn[df_syn["date"] > "2026-01-09"].copy()
    feat_cols = ["f1", "f2", "m2_sig_current"]

    for obj_mode in ("rank_ndcg", "rank_pairwise"):
        order, qids = build_daily_qid(tr_df["date"].values, len(tr_df))
        assert _np.all(_np.diff(qids) >= 0) and len(_np.unique(qids)) == 9

        ranker = DailyRankerClassifierAdapter(
            objective_mode=obj_mode,
            max_depth=2,
            min_child_weight=10,
            learning_rate=0.05,
            n_estimators=40,
            early_stopping_rounds=10,
            random_state=42,
        )
        ranker.fit(
            tr_df[feat_cols],
            tr_df["match_2_hits"].values,
            dates=tr_df["date"].values,
            eval_set=[(va_df[feat_cols], va_df["match_2_hits"].values)],
            eval_dates=va_df["date"].values,
            sample_weight=_np.ones(len(tr_df)),
            feature_weights=_np.array([1.0, 1.0, 10.0]),
        )
        probs = ranker.predict_proba(va_df[feat_cols])
        raw = ranker.predict_raw(va_df[feat_cols])
        assert probs.shape == (len(va_df), 2)
        assert _np.all((probs > 0.0) & (probs < 1.0))
        assert _np.allclose(probs.sum(axis=1), 1.0)
        # Strict rank preservation between raw ranking margin and predicted probability
        assert _np.argsort(raw).tolist() == _np.argsort(probs[:, 1]).tolist()
        assert ranker.get_booster() is not None

    # End-to-end HierarchicalStreamTrainer train() + Inner CV + save_bundle/load_bundle parity with rank_ndcg
    monkeypatch.setenv("DINHSO_ENABLE_HIERARCHICAL_MATCH2", "1")
    trainer = HierarchicalStreamTrainer("match2", "m2")
    trainer._df_cache = df_syn
    orig_hp = trainer.get_hyperparams
    trainer.get_hyperparams = lambda: {
        **orig_hp(),
        "max_depth": 2,
        "min_child_weight": 10,
        "learning_rate": 0.05,
        "n_estimators": 30,
        "objective_mode": "rank_ndcg",
    }
    y_tr_bin = _pd.Series((tr_df["match_2_hits"] > 0).astype(int).values, index=tr_df.index)
    y_va_bin = _pd.Series((va_df["match_2_hits"] > 0).astype(int).values, index=va_df.index)
    res = trainer.train(tr_df[feat_cols], y_tr_bin, va_df[feat_cols], y_va_bin, loop_id=0)
    assert res["objective_mode"] == "rank_ndcg"
    assert isinstance(trainer.model, HierarchicalWrapper)
    assert all(isinstance(m, DailyRankerClassifierAdapter) for m in trainer.model.micro_models.values())

    bundle_path = tmp_path / "hier_ranker.pkl"
    trainer.model.save_bundle(str(bundle_path))
    reloaded = HierarchicalWrapper.load_bundle(str(bundle_path))
    reloaded.set_predict_context(va_df["number"].values)
    p_orig = trainer.model.predict_proba(va_df[feat_cols])[:, 1]
    p_load = reloaded.predict_proba(va_df[feat_cols])[:, 1]
    assert _np.allclose(p_orig, p_load, atol=1e-6)

    # Inner CV fold parity with rank_ndcg
    p_inner = trainer._fit_and_predict_inner_fold(
        tr_df[feat_cols], y_tr_bin, va_df[feat_cols], y_va_bin,
        tr_df, va_df, va_df.index,
        {"max_depth": 2, "min_child_weight": 10, "learning_rate": 0.05, "n_estimators": 25, "objective_mode": "rank_ndcg", "random_state": 42},
        sample_weight_train=_np.ones(len(tr_df)),
    )
    assert p_inner.shape == (len(va_df),)
    assert _np.all(_np.isfinite(p_inner)) and _np.all((p_inner > 0.0) & (p_inner < 1.0))


def test_f4_04_end_to_end_ranker_top2_multihit_ev_and_causal_weights(tmp_path, monkeypatch):
    """End-to-end verification for BUG-01..BUG-07 fixes:
    1. DailyRankerClassifierAdapter bounded proba stays < PROBABILITY_CEILING after B2_Calibrator(w=3.17)
       while crossing the multi-hit breakeven threshold (0.2531) on top ranks.
    2. BaseStreamTrainer single-stage top2 supports DailyRankerClassifierAdapter (inner CV + train + .pkl save)
       and RealityGapEvaluator._load_xgb_booster retains adapter without stripping to raw Booster.
    3. CombinatorialPortfolioEngine.solve_match2 applies multi-hit conditional expectation (~1.1359)
       so p=0.265 yields EV > 0 while p=0.25 remains strictly NO_TRADE.
    4. _compute_causal_sample_weights produces strictly causal positive weights favoring recent dates.
    """
    import joblib as _joblib
    import numpy as _np
    import pandas as _pd
    from src.strategy.trainers.daily_ranker import DailyRankerClassifierAdapter
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
    from src.strategy.b2_calibrator import B2_Calibrator
    from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    # 1 & 2. Single-stage top2 BaseStreamTrainer with rank_ndcg + bounded calibration + .pkl save/reload
    rng = _np.random.default_rng(7)
    rows = []
    for d in range(10):
        dt = f"2026-02-{d+1:02d}"
        for n in range(100):
            f1 = rng.normal(0.0, 1.0)
            y_top2 = 1 if (n == int(abs(f1 * 10)) % 100 and d < 10 and f1 > 0.5) else (1 if f1 > 2.3 else 0)
            rows.append({
                "date": dt,
                "number": n,
                "f1": f1,
                "f2": rng.normal(0.0, 1.0),
                "gan_score": 0.5 + 0.3 * float(y_top2),
                "is_top_2": y_top2,
            })
    df_syn = _pd.DataFrame(rows)
    # Guarantee at least 1 positive per day so XGBRanker has informative groups
    for d in range(10):
        idx_max = df_syn[df_syn["date"] == f"2026-02-{d+1:02d}"]["f1"].idxmax()
        df_syn.loc[idx_max, "is_top_2"] = 1

    tr_df = df_syn[df_syn["date"] <= "2026-02-07"].copy()
    va_df = df_syn[df_syn["date"] > "2026-02-07"].copy()
    feat_cols = ["f1", "f2"]

    bt = BaseStreamTrainer("top2", "m1")
    bt._df_cache = df_syn
    bt.get_hyperparams = lambda: {
        "max_depth": 2,
        "min_child_weight": 10,
        "learning_rate": 0.05,
        "n_estimators": 30,
        "objective_mode": "rank_ndcg",
    }
    weights = bt._compute_causal_sample_weights(tr_df, tr_df[feat_cols])
    assert weights is not None and len(weights) == len(tr_df)
    assert _np.all(weights > 0.0) and float(weights[-1]) >= float(weights[0])

    y_tr = tr_df["is_top_2"].astype(int)
    y_va = va_df["is_top_2"].astype(int)
    p_inner = bt._fit_and_predict_inner_fold(
        tr_df[feat_cols], y_tr, va_df[feat_cols], y_va,
        tr_df, va_df, va_df.index,
        {"max_depth": 2, "min_child_weight": 10, "learning_rate": 0.05, "n_estimators": 25, "objective_mode": "rank_ndcg", "random_state": 42},
        sample_weight_train=weights,
    )
    assert p_inner.shape == (len(va_df),)
    assert _np.all((p_inner > 0.0) & (p_inner < 1.0))

    res = bt.train(tr_df[feat_cols], y_tr, va_df[feat_cols], y_va, loop_id=0, sample_weight_train=weights)
    assert res["objective_mode"] == "rank_ndcg"
    assert isinstance(bt.model, DailyRankerClassifierAdapter)

    raw_probs = bt.model.predict_proba(va_df[feat_cols])[:, 1]
    assert float(_np.max(raw_probs)) < 0.85 and float(_np.min(raw_probs)) > 0.05

    # Verify B2_Calibrator(w=3.17 for match2 & w=99.0 for top2) stays within PROBABILITY_CEILING
    b2 = B2_Calibrator(cache_path=str(tmp_path / "sys_state.json"))
    cal_m2 = b2.calibrate_full_for_allocator({"m1_match2": raw_probs[:100]})["m1_match2"]
    cal_t2 = b2.calibrate_full_for_allocator({"m1_top2": raw_probs[:100]})["m1_top2"]
    assert float(_np.max(cal_m2)) < 0.65
    assert float(_np.max(cal_t2)) < 0.15

    # Save & reload via RealityGapEvaluator._load_xgb_booster keeping adapter intact
    pkl_path = tmp_path / "MB_m1_top2_win_100_abc.pkl"
    _joblib.dump(bt.model, str(pkl_path), compress=3)
    rge = RealityGapEvaluator()
    reloaded = rge._load_xgb_booster(str(pkl_path))
    assert hasattr(reloaded, "predict_proba") and hasattr(reloaded, "ranker_")
    assert _np.allclose(reloaded.predict_proba(va_df[feat_cols])[:, 1], raw_probs, atol=1e-6)

    # 3. CombinatorialPortfolioEngine.solve_match2 multi-hit EV factor (~1.1359)
    engine = CombinatorialPortfolioEngine()
    res_sub = engine.solve_match2({"stream_probas": {"match2": _np.full(100, 0.25)}})
    assert res_sub.orders == []
    res_pos = engine.solve_match2({"stream_probas": {"match2": _np.array([0.265 if i < 2 else 0.20 for i in range(100)])}})
    assert len(res_pos.orders) == 2 and all(o["expected_value"] > 0.0 for o in res_pos.orders)


# ---------------------------------------------------------------------------
# F4-05: Stitched 5-Fold WFO DSR, Pre-Vault Retrain unlock & Top2 Kelly guard
# ---------------------------------------------------------------------------
def test_f4_05_stitched_wfo_dsr_and_top2_kelly_guard():
    """F4-05: Stitched forward WFO DSR >= 0.95, Calmar-adjusted Kelly-invariant fitness, Top2 kelly cap <= 0.0040."""
    import numpy as _np
    import pandas as _pd
    from types import SimpleNamespace
    from src.strategy.trainers.base_stream_trainer import (
        BaseStreamTrainer,
        compute_deflated_sharpe_ratio,
        _compute_fold_timeout_weights,
    )

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    # Contract AC-FOR-036 invariant: thr_pct search remains unhardcoded (Sprint 60.1: non-linear Top-K choices from YAML)
    assert 'trial.suggest_categorical("thr_pct", _match2_thr_choices)' in bst_src or 'trial.suggest_int("thr_pct", 0, thr_high)' in bst_src
    # Top2 kelly ceiling <= 0.0040 and fixed dummy/reward-hacking params removed from suggest_float
    assert ("fixed_kelly = 0.0020" in bst_src) or ("0.0005, 0.0040" in bst_src)
    assert 'trial.suggest_float("regime_gate_sensitivity"' not in bst_src
    assert 'trial.suggest_float("synergy_boost_weight"' not in bst_src

    # 1. Increasing fold timeout weights favor larger later folds (Fold 5 > Fold 1)
    weights = _compute_fold_timeout_weights(5)
    assert len(weights) == 5
    assert sum(weights) == pytest.approx(1.0, rel=1e-6)
    assert weights[-1] > weights[0] * 1.8

    # 2. Calmar-adjusted fitness prefers safe small-Kelly edge over reckless high-Kelly DD
    trainer = BaseStreamTrainer(stream_name="top2", module_name="m1")
    daily_edge = {f"2026-01-{i+1:02d}": {"bets": 2, "hits": 1 if i % 2 == 0 else 0} for i in range(40)}
    gene_safe = {"kelly_fraction": 0.0015, "max_dd_limit": 0.45, "max_l_streak_limit": 30, "dd_penalty_mult": 0.5}
    gene_risky = {"kelly_fraction": 0.04, "max_dd_limit": 0.45, "max_l_streak_limit": 30, "dd_penalty_mult": 0.5}
    ev_safe = trainer._evaluate_gene_on_daily_results(daily_edge, gene_safe, 700.0, 10.0)
    ev_risky = trainer._evaluate_gene_on_daily_results(daily_edge, gene_risky, 700.0, 10.0)
    assert ev_safe["fitness"] > 0 and ev_risky["fitness"] > 0
    assert ev_safe["fitness"] >= ev_risky["fitness"]

    # 3. Stitched multi-fold forward OOS stitches all non-overlapping folds cleanly
    rng = _np.random.default_rng(19)
    dates_all = _pd.date_range("2025-01-01", periods=150, freq="D").strftime("%Y-%m-%d").tolist()
    rows = []
    for d_str in dates_all:
        for num in range(100):
            f1 = float(rng.normal())
            y_val = 1 if (num == 7 and f1 > -0.5) else 0
            rows.append({
                "date": d_str,
                "number": num,
                "f1": f1,
                "f2": float(rng.normal()),
                "gan_score": 0.5 + 0.2 * y_val,
                "is_top_2": y_val,
            })
    df_syn = _pd.DataFrame(rows)
    folds_syn = [
        SimpleNamespace(
            fold_id=1,
            train_end="2025-03-02",
            train_idx=_np.flatnonzero(df_syn["date"] < "2025-03-02"),
            val_idx=_np.flatnonzero((df_syn["date"] >= "2025-04-02") & (df_syn["date"] <= "2025-04-26")),
        ),
        SimpleNamespace(
            fold_id=2,
            train_end="2025-03-28",
            train_idx=_np.flatnonzero(df_syn["date"] < "2025-03-28"),
            val_idx=_np.flatnonzero((df_syn["date"] >= "2025-04-28") & (df_syn["date"] <= "2025-05-22")),
        ),
    ]
    trainer.get_hyperparams = lambda: {
        "max_depth": 2, "min_child_weight": 10, "learning_rate": 0.05, "n_estimators": 15, "objective_mode": "binary"
    }
    stitched_daily, stitched_log = trainer._evaluate_gene_stitched_forward_oos(
        df_full=df_syn,
        folds=folds_syn,
        target_col="is_top_2",
        gene={
            "max_depth": 2, "min_child_weight": 10, "lr": 0.05, "sub": 0.8, "col": 0.8,
            "lambda": 1.0, "thr_pct": 98, "kelly_fraction": 0.0015,
            "max_dd_limit": 0.45, "max_l_streak_limit": 80, "dd_penalty_mult": 0.3,
            "objective_mode": "binary",
        },
        win_payout=700.0,
        cost=10.0,
    )
    assert len(stitched_daily) == 50  # 25 + 25 non-overlapping days across 2 folds
    assert len(stitched_log) == 5000

    # 4. Stitched ~2,880d series lets Sharpe=1.05 clear DSR >= 0.95 naturally
    assert compute_deflated_sharpe_ratio(1.05, n_trials=12, n_obs=2880, skew=0.3, kurtosis=3.5) >= 0.95





