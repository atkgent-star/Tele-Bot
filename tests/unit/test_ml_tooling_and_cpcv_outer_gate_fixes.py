# -*- coding: utf-8 -*-
"""
TDD unit tests for:
- Item 1A: tools/merge_optuna_db.py preserving MAXIMIZE study direction + report_ml_analyze.py v2/v3 direction parsing
- Item 1B: src/scripts/audit_champion_gene.py routing --all to RealityGapEvaluator v2 & not false-failing micro-stake Kelly vs 5-HD flat bet
- Item 2: base_stream_trainer.py CPCV M_eff calibration, Fold ES date alignment (inner_val_kept), and evolution_engine.yaml full-day match2 search space
(Kiểm thử TDD cho Mục 1 và Mục 2.)
"""

import json
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import optuna
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Item 1A: merge_optuna_db preserves MAXIMIZE direction & report_ml_analyze parses v2/v3
# ---------------------------------------------------------------------------
def test_merge_optuna_db_preserves_maximize_direction(tmp_path):
    """merge_databases must create target study with src_study.directions (MAXIMIZE), never default MINIMIZE."""
    from tools.merge_optuna_db import merge_databases

    src_db = tmp_path / "src_optuna.db"
    tgt_db = tmp_path / "optuna_wfo_m1_match2.db"

    src_study = optuna.create_study(
        study_name="wfo_m1_match2_fold1",
        direction="maximize",
        storage=f"sqlite:///{src_db}",
    )
    src_study.add_trial(
        optuna.trial.create_trial(
            params={"lr": 0.05},
            distributions={"lr": optuna.distributions.FloatDistribution(0.01, 0.2)},
            value=133.48,
        )
    )
    src_study.add_trial(
        optuna.trial.create_trial(
            params={"lr": 0.15},
            distributions={"lr": optuna.distributions.FloatDistribution(0.01, 0.2)},
            value=-138.98,
        )
    )

    merge_databases(str(src_db), str(tgt_db))

    conn = sqlite3.connect(str(tgt_db))
    dirs = conn.execute("SELECT direction FROM study_directions").fetchall()
    conn.close()
    assert dirs and all("MAXIMIZE" in str(r[0]).upper() for r in dirs), f"Expected MAXIMIZE, got {dirs}"

    from src.scripts.report_ml_analyze import analyze_optuna_dbs

    # Verify report_ml_analyze reads MAX (+133.48) on merged optuna_wfo_*.db
    summary = analyze_optuna_dbs(models_dir=tmp_path)
    assert len(summary) == 1
    assert summary[0]["best_value"] == pytest.approx(133.48)


def test_report_ml_analyze_handles_optuna_v2_int_maximize_direction(tmp_path):
    """report_ml_analyze must recognize Optuna v2 integer direction=2 as MAXIMIZE."""
    from src.scripts.report_ml_analyze import analyze_optuna_dbs

    db_file = tmp_path / "optuna_wfo_test_v2.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE study_directions (direction INTEGER)")
    conn.execute("INSERT INTO study_directions VALUES (2)")
    conn.execute("CREATE TABLE trials (trial_id INTEGER PRIMARY KEY, state INTEGER)")
    conn.execute("INSERT INTO trials VALUES (1, 1), (2, 1)")
    conn.execute("CREATE TABLE trial_values (trial_id INTEGER, value REAL)")
    conn.execute("INSERT INTO trial_values VALUES (1, -120.0), (2, 245.5)")
    conn.commit()
    conn.close()

    res = analyze_optuna_dbs(models_dir=tmp_path)
    assert len(res) == 1
    assert res[0]["best_value"] == pytest.approx(245.5)


# ---------------------------------------------------------------------------
# Item 1B: audit_champion_gene --all uses RealityGapEvaluator v2 (no false FAIL overwrite)
# ---------------------------------------------------------------------------
def test_audit_champion_gene_all_routes_to_reality_gap_evaluator(tmp_path, monkeypatch):
    """Running audit_champion_gene --all must route to RealityGapEvaluator v2 instead of legacy false-FAIL diff."""
    import src.scripts.audit_champion_gene as acg

    monkeypatch.chdir(tmp_path)
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "cache").mkdir()
    (tmp_path / "config" / "trade_champions.json").write_text(
        json.dumps({"selected_models": ["m1_match2"], "quarantined": []}), encoding="utf-8"
    )
    thr_file = champ_dir / "MB_m1_match2_win_572_0205_m1_match2_threshold.json"
    thr_file.write_text(
        json.dumps({"pnl": 572060.0, "best_gene": {"kelly_fraction": 0.002, "thr_pct": 99.0}}),
        encoding="utf-8",
    )

    monkeypatch.setattr(acg, "ROOT", tmp_path)
    monkeypatch.setattr(acg, "CHAMPION_DIR", champ_dir)

    mock_eval = MagicMock()
    mock_eval.evaluate_candidate.return_value = {
        "candidate_id": "MB_m1_match2_win_572_0205_m1_match2",
        "status": "PASS",
        "production_safe": True,
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "strict_oos_start": "2026-09-08",
        "window_end": "2026-11-26",
        "in_sample_overlap_days": 0,
        "sandbox_simulated": {"pnl": 6120000.0, "win_rate": 37.5, "trades": 72, "max_drawdown_vnd": 575000.0},
        "issues": [],
    }

    with patch("sys.argv", ["audit_champion_gene.py", "--all"]), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator", return_value=mock_eval), \
         patch("src.scripts.report_mlops_v2_top10.run", return_value=None), \
         patch.object(acg, "audit_one_champion", side_effect=AssertionError("Legacy audit_one_champion must not run for --all")):
        acg.main()

    mock_eval.evaluate_candidate.assert_called_once()


# ---------------------------------------------------------------------------
# Item 2: CPCV M_eff calibration, Fold ES index alignment & full-day match2 search space
# ---------------------------------------------------------------------------
def test_cpcv_full_fold_outer_trials_calibrated_and_fold_es_aligned():
    """CPCV full validation fold (>=1500 calendar days) must receive calibrated M_eff, and fold ES must keep inner_val_kept."""
    from src.strategy.trainers.base_stream_trainer import _resolve_effective_outer_trials

    m_eff_cpcv = _resolve_effective_outer_trials(
        stitched_applied=False,
        stitched_calendar_days=1800,
        n_obs_active=1750,
        min_active_days=120,
        n_filtered_candidates=13,
        total_session_completed_trials=747,
        n_folds=5,
        raw_fold_trials=166,
    )
    assert 10 <= m_eff_cpcv <= 18, f"Expected calibrated M_eff for 1800d CPCV fold, got {m_eff_cpcv}"

    bst_src = (ROOT / "src" / "strategy" / "trainers" / "base_stream_trainer.py").read_text(encoding="utf-8")
    assert "X_inner_val, y_inner_val, inner_val_kept = self._prepare_data_with_index_compat(" in bst_src
    assert "df_inner_val.loc[inner_val_kept" in bst_src


def test_evolution_engine_match2_removes_sparse_l1_day_filtering():
    """Match2 Sprint 60 config must keep mild anti-starvation L1 day filtering (min>=50%) and exclude ultra-sparse regimes."""
    cfg = yaml.safe_load((ROOT / "config" / "evolution_engine.yaml").read_text(encoding="utf-8"))
    s60 = cfg["sprint60"]
    assert s60["gate_mode_allowlist"] == ["raw_gap12", "none"]
    assert s60["regime_gate_axis_allowlist"] == ["off", "low_w1_d0", "low_entropy_d1"]
    assert "low_entropy_d1_and_low_drift_d7" not in s60["regime_gate_axis_allowlist"]
    assert min(s60["select_top_day_pct_choices"]) >= 50
    assert 100 in s60["select_top_day_pct_choices"]
    assert min(s60["max_regime_entropy_pct_choices"]) >= 50
    assert 100 in s60["max_regime_entropy_pct_choices"]
    assert cfg["survival_gate"]["min_dsr"] == pytest.approx(0.80)
