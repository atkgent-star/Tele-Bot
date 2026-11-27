# -*- coding: utf-8 -*-
"""
TDD Suite for A_Allocator V2 Remediation (b77e_shard1 forensic fixes):
  1. Sparse OOS selected picks (calibrated ~0.244) MUST rank strictly ABOVE unselected background (never buried under 0.27!).
  2. signal_conf_pcts MUST reflect within-day cross-sectional z-score conviction (not stuck at 40.05 -> 0% activity).
  3. regime_scores MUST use causal market regime parquet (non-constant variance, zero lookahead).
  4. export_oos_audit_summary MUST merge newer strict OOS tickets from root *_audit.json to populate Vault dates.
  5. run_chronological_cpcv with storage_url MUST persist trials into Optuna SQLite DB (never 0 trials!).
"""
from __future__ import annotations

import json
import sqlite3
import numpy as np
import pandas as pd
import pytest


def test_a_allocator_v2_sparse_selected_picks_rank_above_background(tmp_path):
    from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2

    pq = tmp_path / "oos_summary.parquet"
    # Selected number 73 has calibrated proba 0.245 (< 0.27 legacy buggy fill!)
    pd.DataFrame([
        {"date": "2026-09-10", "stream_key": "m1_match2", "number": 73, "proba": 0.245},
        {"date": "2026-09-10", "stream_key": "m3_match2", "number": 73, "proba": 0.246},
    ]).to_parquet(pq, index=False)

    tr = AllocatorTrainerV2(region="MB", mode="offline")
    cache = tr._build_real_preds_cache(
        eval_dates=["2026-09-10"],
        active_dates=["2026-09-10"],
        draw_map={"2026-09-10": {"top2": 73, "top3": "173", "match2_list": [73]}},
        vault_cutoff="2026-09-28",
        summary_parquet_path=str(pq),
    )
    assert "2026-09-10" in cache
    m1_vec = cache["2026-09-10"]["m1_match2"]
    m3_vec = cache["2026-09-10"]["m3_match2"]
    # Selected pick #73 MUST be argmax (strictly greater than unselected background!)
    assert int(np.argmax(m1_vec)) == 73
    assert int(np.argmax(m3_vec)) == 73
    assert m1_vec[73] > float(np.median(m1_vec))
    assert m3_vec[73] > float(np.median(m3_vec))


def test_a_allocator_v2_signal_conf_and_regime_scores_non_degenerate(tmp_path):
    from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2

    # Build a causal regime parquet with genuine daily variation
    reg_pq = tmp_path / "regime.parquet"
    dates = pd.date_range("2026-08-01", periods=40, freq="D").strftime("%Y-%m-%d").tolist()
    rng = np.random.default_rng(42)
    pd.DataFrame({
        "date": dates,
        "regime_dim_0": rng.uniform(0.0024, 0.0032, len(dates)),
        "regime_dim_1": rng.uniform(0.9810, 0.9900, len(dates)),
    }).to_parquet(reg_pq, index=False)

    preds_cache = {}
    draw_map = {}
    for i, d in enumerate(dates):
        m1 = np.full(100, 0.16, dtype=np.float64)
        m3 = np.full(100, 0.16, dtype=np.float64)
        # Sharp pick on number i % 100
        m1[i % 100] = 0.25 + 0.01 * (i % 5)
        m3[i % 100] = 0.25 + 0.01 * ((i + 1) % 5)
        preds_cache[d] = {
            "m1_match2": m1,
            "m2_match2": np.full(100, 0.16, dtype=np.float64),
            "m3_match2": m3,
            "m1_top2": np.full(100, 0.005, dtype=np.float64),
            "m2_top2": np.full(100, 0.005, dtype=np.float64),
            "m3_top2": np.full(100, 0.005, dtype=np.float64),
        }
        draw_map[d] = {"top2": i % 100, "top3": f"1{i%100:02d}", "match2_list": [i % 100]}

    tr = AllocatorTrainerV2(region="MB", mode="offline")
    raw = tr._build_raw_daily_eval_cache(dates, preds_cache, draw_map, regime_parquet_path=str(reg_pq))
    # signal_conf_pcts MUST span genuinely across threshold_pct [40, 82] (neither stuck at 40.05 nor saturated at 99!)
    assert float(np.max(raw["signal_conf_pcts"])) > 75.0
    assert float(np.min(raw["signal_conf_pcts"][10:])) < 60.0
    assert float(np.std(raw["signal_conf_pcts"][10:])) > 10.0
    # regime_scores MUST vary across days (std > 0.05, not frozen constant 0.35!)
    assert float(np.std(raw["regime_scores"][10:])) > 0.05


def test_a_allocator_v2_export_summary_ingests_audit_json_vault_tickets(tmp_path):
    from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    # Legacy JSONL ends on 2026-09-20 (before vault_cutoff=2026-09-28)
    jsonl_p = champ_dir / "MB_m1_match2_win_572_0205_m1_match2_oos_audit.jsonl"
    jsonl_p.write_text(
        json.dumps({"date": "2026-09-20", "number": 15, "proba": 0.51, "allocated": True}) + "\n",
        encoding="utf-8",
    )
    # Audit JSON has newer strict OOS tickets inside Vault window (2026-10-05..2026-10-15)
    audit_p = champ_dir / "MB_m1_match2_win_572_0205_m1_match2_audit.json"
    audit_p.write_text(
        json.dumps({
            "model_name": "MB_m1_match2_win_572_0205_m1_match2",
            "status": "PASS",
            "ledger": {
                "tickets": [
                    {"date": "2026-10-05", "pair": ["93"], "proba": 0.512, "hit": True},
                    {"date": "2026-10-06", "pair": ["62"], "proba": 0.511, "hit": False},
                ]
            },
        }),
        encoding="utf-8",
    )
    out_pq = tmp_path / "oos_audit_summary.parquet"
    tr = AllocatorTrainerV2(region="MB", mode="offline")
    res_p = tr.export_oos_audit_summary(
        output_path=str(out_pq),
        audit_dir=str(champ_dir),
        apply_calibration=False,
    )
    assert res_p is not None
    df = pd.read_parquet(out_pq)
    dates_out = set(df["date"].astype(str).tolist())
    assert "2026-09-20" in dates_out
    assert "2026-10-05" in dates_out
    assert "2026-10-06" in dates_out


def test_a_allocator_v2_cpcv_persists_trials_to_sqlite_storage(tmp_path):
    from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2

    db_file = tmp_path / "optuna_a_allocator_v2.db"
    storage_url = f"sqlite:///{db_file.as_posix()}"
    N = 40
    syn_cache = {
        "div_vals": np.full(N, 0.10, dtype=np.float64),
        "has_synergies": np.ones(N, dtype=bool),
        "n_aks": np.ones(N, dtype=np.int32),
        "raw_costs": np.full(N, 115_000.0, dtype=np.float64),
        "raw_pnls": np.where(np.arange(N) % 2 == 0, 285_000.0, -115_000.0).astype(np.float64),
        "regime_scores": np.full(N, 0.80, dtype=np.float64),
        "anti_sniper_penalties": np.ones(N, dtype=np.float64),
        "signal_conf_pcts": np.full(N, 85.0, dtype=np.float64),
    }
    tr = AllocatorTrainerV2(region="MB", mode="offline")
    res = tr.run_chronological_cpcv(
        syn_cache,
        n_folds=3,
        n_trials_per_fold=4,
        purge_days=2,
        storage_url=storage_url,
    )
    assert res["total_trials"] == 12
    assert db_file.exists()
    con = sqlite3.connect(str(db_file))
    n_saved = con.execute("SELECT COUNT(*) FROM trials WHERE state='COMPLETE'").fetchone()[0]
    con.close()
    assert n_saved == 12
