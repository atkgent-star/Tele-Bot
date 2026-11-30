# -*- coding: utf-8 -*-
"""
TDD unit tests for Match2 Retrain Step-1 hardening:
- Random Block CPCV dispatch for match2 in cloud_train_pipeline.ipynb (with env override)
- Focused Sprint 60 search space in config/evolution_engine.yaml (preventing Vault trades=0 collapse)
- Pre-Vault Retrain ES date index alignment in base_stream_trainer.py
- Clean Optuna DB reset/archive before switching match2 from forward -> cpcv
(Kiểm thử TDD cho Bước 1 chuẩn hóa retrain Match2.)
"""

import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _build_cell5_tasks(env_override=None, m2_env_override=None):
    nb = json.loads((ROOT / "cloud_train_pipeline.ipynb").read_text(encoding="utf-8"))
    cell5_src = "".join(nb["cells"][4]["source"])
    split_marker = "\nbudget_per_model"
    assert split_marker in cell5_src
    prep_src = cell5_src.split(split_marker, maxsplit=1)[0]

    old_env = os.environ.get("MATCH2_FOLD_STRATEGY")
    old_m2_env = os.environ.get("M2_MATCH2_FOLD_STRATEGY")
    try:
        if env_override is None:
            os.environ.pop("MATCH2_FOLD_STRATEGY", None)
        else:
            os.environ["MATCH2_FOLD_STRATEGY"] = env_override
        if m2_env_override is None:
            os.environ.pop("M2_MATCH2_FOLD_STRATEGY", None)
        else:
            os.environ["M2_MATCH2_FOLD_STRATEGY"] = m2_env_override
        ns = {"SELECTED_MODELS": None, "os": os, "subprocess": subprocess, "shlex": shlex}
        exec(prep_src, ns)
        return dict(ns["valid_tasks"]), cell5_src
    finally:
        if old_env is None:
            os.environ.pop("MATCH2_FOLD_STRATEGY", None)
        else:
            os.environ["MATCH2_FOLD_STRATEGY"] = old_env
        if old_m2_env is None:
            os.environ.pop("M2_MATCH2_FOLD_STRATEGY", None)
        else:
            os.environ["M2_MATCH2_FOLD_STRATEGY"] = old_m2_env


def test_match2_notebook_dispatches_cpcv_while_preserving_forward_for_other_streams():
    """m1_match2/m3_match2 default to cpcv, while rolling_2gate m2_match2 & non-match2 default to forward (both env-overridable)."""
    tasks_default, cell5_src = _build_cell5_tasks(env_override=None, m2_env_override=None)

    assert "--fold-strategy forward" in cell5_src
    for m2_cpcv_target in ("m1_match2", "m3_match2"):
        assert "--fold-strategy cpcv" in tasks_default[m2_cpcv_target], (
            f"Expected {m2_cpcv_target} to use --fold-strategy cpcv, got: {tasks_default[m2_cpcv_target]}"
        )
    assert "--fold-strategy forward" in tasks_default["m2_match2"], (
        f"Expected rolling_2gate m2_match2 to default to --fold-strategy forward, got: {tasks_default['m2_match2']}"
    )

    for non_m2 in ("m4_top2", "m1_top2", "m3_top2", "m1_match3"):
        assert "--fold-strategy forward" in tasks_default[non_m2], (
            f"Expected {non_m2} to keep --fold-strategy forward, got: {tasks_default[non_m2]}"
        )

    tasks_override, _ = _build_cell5_tasks(env_override="forward", m2_env_override="cpcv")
    assert "--fold-strategy forward" in tasks_override["m1_match2"]
    assert "--fold-strategy cpcv" in tasks_override["m2_match2"]


def test_sprint60_match2_search_space_prevents_ultra_sparse_vault_collapse():
    """evolution_engine.yaml & BaseStreamTrainer gate choices must block ultra-sparse ent=25/top_day=20 & rank_* noise."""
    from src.strategy.trainers.base_stream_trainer import _resolve_sprint60_gate_search_choices

    cfg = yaml.safe_load((ROOT / "config" / "evolution_engine.yaml").read_text(encoding="utf-8"))
    s60 = cfg["sprint60"]

    # Focused probability/count families (no noisy rank_pairwise / rank_ndcg / extra_trees)
    fams = set(s60["model_family_allowlist"])
    assert {"xgb_binary", "xgb_poisson", "lgbm_poisson"}.issubset(fams)
    assert "xgb_rankpair" not in fams
    assert "xgb_rankndcg" not in fams
    assert "extra_trees" not in fams

    # Sniper threshold zone (95..99)
    thrs = s60["match2_thr_pct_choices"]
    assert 99 in thrs
    assert min(thrs) >= 95

    # Anti-starvation gate choices (prevent Vault trades=0)
    gate_choices = _resolve_sprint60_gate_search_choices(cfg)
    assert min(gate_choices["select_top_day_pct_choices"]) >= 50
    assert min(gate_choices["max_regime_entropy_pct_choices"]) >= 50
    assert "off" in s60["regime_gate_axis_allowlist"]
    assert "low_entropy_d1_and_low_drift_d7" not in s60["regime_gate_axis_allowlist"]

    # Backward-compatible fallback when keys are omitted
    default_choices = _resolve_sprint60_gate_search_choices({})
    assert default_choices["select_top_day_pct_choices"] == [20, 30, 40, 50, 70, 100]
    assert default_choices["max_regime_entropy_pct_choices"] == [25, 30, 40, 50, 70]


def test_pre_vault_retrain_aligns_es_dates_using_kept_index():
    """Pre-Vault Retrain must keep pv_iv_kept from _prepare_data_with_index_compat so ES dates align safely."""
    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert "X_pv_iv, y_pv_iv, pv_iv_kept = self._prepare_data_with_index_compat(" in bst_src
    assert "_df_pv_iv.loc[pv_iv_kept" in bst_src


def test_legacy_forward_match2_optuna_dbs_archived():
    """Legacy forward/rank_* match2 Optuna DBs (MINIMIZE direction) must not be active in models/."""
    import sqlite3
    for mod in ("m1", "m2", "m3"):
        active_db = ROOT / "models" / f"optuna_wfo_{mod}_match2.db"
        if not active_db.exists():
            continue
        with sqlite3.connect(str(active_db)) as conn:
            dirs = {
                str(r[0]).upper()
                for r in conn.execute("SELECT direction FROM study_directions").fetchall()
            }
        assert "MINIMIZE" not in dirs, f"Legacy MINIMIZE study still present in {active_db}: {dirs}"
