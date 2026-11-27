# -*- coding: utf-8 -*-
"""
tests/unit/test_sprint61_autotrain_audit_hub.py
Comprehensive TDD suite for Sprint 61 — AutoTrain Manager & ML Audit Hub Hardening.
Covers CP-0 (T-61-01..06), CP-1 (T-61-07..09) and CP-2 contracts.
"""
import json
import os
import sqlite3
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


# ===========================================================================
# T-61-01: Stage 3 STRICT_OOS_ZERO_DAYS Death Trap Elimination
# ===========================================================================
def test_strict_oos_cutoff_prioritizes_data_split_over_trained_at(tmp_path):
    """Tier-1 data-split keys (vault_cutoff_date, train_end) beat Tier-2 trained_at=today."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    today_str = datetime.now().strftime("%Y-%m-%d")
    gene_data = {
        "vault_cutoff_date": "2026-09-25",
        "train_end": "2026-09-24",
        "trained_at": f"{today_str} 19:00:00",
        "harvested_at": f"{today_str}T19:05:00",
    }
    cutoff, ref = RealityGapEvaluator._resolve_strict_oos_cutoff_with_ref(gene_data)
    assert cutoff == "2026-09-25"
    assert ref.startswith("metadata:")
    assert "vault_cutoff_date" in ref


def test_strict_oos_cutoff_legacy_rescue_uses_max_with_vault_manifest(tmp_path, monkeypatch):
    """D1+R1-3: Active Sprint 60.1 bundle without vault_cutoff_date uses max(design_cutoff, manifest)."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    import src.data.partition_loader as pl

    monkeypatch.setattr(pl, "get_vault_cutoff_date", lambda *a, **kw: "2026-10-05")
    today_str = datetime.now().strftime("%Y-%m-%d")
    gene_data = {
        "trained_at": f"{today_str} 19:00:00",
        "promotion_evidence": {"design_cutoff_date": "2026-09-25"},
    }
    cutoff, ref = RealityGapEvaluator._resolve_strict_oos_cutoff_with_ref(gene_data)
    # Conservative max prevents leaking 2026-09-26..2026-10-05
    assert cutoff == "2026-10-05"
    assert ref == "metadata:legacy_vault_manifest"


def test_save_swarm_champion_persists_vault_cutoff_train_end_and_oos_daily_pnls(tmp_path, monkeypatch):
    """BaseStreamTrainer persists vault_cutoff_date, train_end, oos_daily_pnls, and _df_retrain_src lineage."""
    from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

    monkeypatch.chdir(tmp_path)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "cache" / "models").mkdir(parents=True)

    trainer = object.__new__(BaseStreamTrainer)
    trainer.module_name = "m3"
    trainer.stream_name = "match2"
    trainer.encode_maps = {}
    trainer.pca_encoder = None
    trainer.regime_scaler = None
    trainer.element_router = None
    trainer.feature_columns_before_pca = ["f1", "f2"]
    trainer._selected_features = ["f1", "f2"]
    trainer._date_constant_cols = []
    trainer._active_schema_profile = "v2.7_m3_pure"

    mock_model = MagicMock()
    mock_model.get_booster.return_value.save_model = lambda p: open(p, "w", encoding="utf-8").write("{}")
    trainer.model = mock_model

    df_full = pd.DataFrame({
        "date": ["2020-01-01", "2026-09-24", "2026-11-25"],
        "f1": [0.1, 0.2, 0.3],
        "f2": [0.4, 0.5, 0.6],
    })
    oos_log = [
        {"date": "2025-01-01", "allocated": True, "hit": True, "pnl": 285000.0, "proba": 0.42},
        {"date": "2025-01-01", "allocated": True, "hit": False, "pnl": -115000.0, "proba": 0.38},
        {"date": "2025-01-02", "allocated": True, "hit": False, "pnl": -115000.0, "proba": 0.35},
    ]
    gene = {"thr_pct": 95, "kelly_fraction": 0.05, "schema_profile": "v2.7_m3_pure"}
    gate_metrics = {
        "vault_cutoff_date": "2026-09-25",
        "train_end": "2026-09-24",
        "train_start": "2020-01-01",
        "cost_per_bet": 115.0,
        "win_payout": 400.0,
    }
    base, _ = trainer._save_swarm_champion_with_audit(
        oos_pnl=55000.0,
        oos_log=oos_log,
        gene=gene,
        df_full=df_full,
        n_folds=3,
        schema_hash="abc123",
        gene_hash="deadbeef1234",
        gate_metrics=gate_metrics,
    )
    thr_path = base.replace(".json", "") + "_threshold.json"
    saved = json.loads(open(thr_path, encoding="utf-8").read())
    assert saved["vault_cutoff_date"] == "2026-09-25"
    assert saved["train_end"] == "2026-09-24"
    assert saved["lineage"]["train_date_range"] == "2020-01-01 → 2026-09-24"
    # Computed BEFORE Kelly scaling mutates oos_log pnls!
    assert saved["oos_daily_pnls"] == [170000.0, -115000.0]
    assert saved["oos_daily_bets"] == [2, 1]
    assert len(saved["oos_daily_turnover_rois"]) == 2


# ===========================================================================
# T-61-02: Stage 4 HORIZON_NOT_EVALUABLE Fix & Equity Curve Unit Normalization
# ===========================================================================
def test_horizon_daily_pnls_resolved_from_equity_curve_and_passed_stage4(tmp_path):
    """Equity curve Kelly diffs normalize cleanly and Stage 4 passes both sides to check_horizon_alignment."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    staging_dir.mkdir()
    champion_dir.mkdir()

    cand_id = "MB_m3_match2_win_500_abcd1234"
    (staging_dir / f"{cand_id}.json").write_text("{}", encoding="utf-8")
    (staging_dir / f"{cand_id}_threshold.json").write_text(json.dumps({
        "candidate_id": cand_id,
        "stream": "m3_match2",
        "region": "MB",
        "vault_cutoff_date": "2026-09-25",
    }), encoding="utf-8")
    # Simulated equity curve (cumulative_pnl and cumulative_cost per day)
    eq = [
        {"date": "2025-01-01", "cumulative_pnl": 500.0, "cumulative_cost": 1000.0},
        {"date": "2025-01-02", "cumulative_pnl": 300.0, "cumulative_cost": 1500.0},
        {"date": "2025-01-03", "cumulative_pnl": 900.0, "cumulative_cost": 2500.0},
    ]
    (staging_dir / f"{cand_id}_equity_curve.json").write_text(json.dumps(eq), encoding="utf-8")

    ev = RealityGapEvaluator(staging_dir=str(staging_dir))
    res = ev._resolve_holdout_daily_series(cand_id, gene_data={}, search_dirs=[str(staging_dir)])
    assert res["source"] == "equity_curve"
    assert res["daily_pnls"] == [500.0, -200.0, 600.0]
    # Kelly-invariant turnover ROI: 500/1000=0.5, -200/500=-0.4, 600/1000=0.6
    assert res["daily_turnover_rois"] == pytest.approx([0.5, -0.4, 0.6], abs=1e-5)

    # Verify Stage 4 passes BOTH holdout and sandbox series into check_horizon_alignment
    orchestrator = AutonomousPipelineOrchestrator(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir),
    )
    orchestrator.cemetery_file = str(tmp_path / "cache" / "cemetery.jsonl")
    mock_audit = {
        "production_safe": True,
        "status": "PASS",
        "stream": "m3_match2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "daily_pnls": [100_000.0] * 10,
        "sandbox_daily_pnls": [100_000.0] * 10,
        "holdout_daily_turnover_rois": [0.1] * 10,
        "sandbox_daily_turnover_rois": [0.1] * 10,
        "ledger": {
            "tickets": [
                {"date": f"2026-10-0{i%9+1}", "cost_vnd": 115000.0, "payout_vnd": 400000.0, "pnl_vnd": 285000.0, "hit": True}
                for i in range(10)
            ]
        },
        "sandbox_simulated": {"pnl": 2850000.0, "win_rate": 30.0},
    }
    captured = {}
    orig_hz = RealityGapEvaluator.check_horizon_alignment

    def spy_hz(self, **kwargs):
        captured.update(kwargs)
        return orig_hz(self, **kwargs)

    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_candidate", return_value=mock_audit), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.strategy.reality_gap_evaluator.RealityGapEvaluator.check_horizon_alignment", autospec=True, side_effect=spy_hz), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):
        report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_hz_01")

    assert report["status"] == "COMPLETED"
    assert captured.get("holdout_daily_pnls") is not None and len(captured["holdout_daily_pnls"]) == 10
    assert captured.get("sandbox_daily_pnls") is not None and len(captured["sandbox_daily_pnls"]) == 10
    summaries = report["details"]["audit_summaries"]
    assert summaries[0]["classification"] == "🟢 PROMOTE"


# ===========================================================================
# T-61-03: M2ElementRouter Real Astro Parquet Parity
# ===========================================================================
def test_m2_astro_parity_loads_parquet_and_gracefully_falls_back(tmp_path):
    """load_daily_astro_records reads real parquet features and falls back cleanly if missing."""
    from src.strategy.trainers.m2_element_router import load_daily_astro_records

    pq_path = tmp_path / "astro.parquet"
    df_pq = pd.DataFrame([
        {
            "date": "2026-10-01",
            "region": "MB",
            "bazi_features": json.dumps({"pillars": {"day": "GiápTý", "month": "BínhDần"}}),
            "qimen_features": json.dumps({"juNumber": 3, "dunType": "yang", "palaces": {"1": {"jiXiongScore": 5.0}}}),
            "ziwei_features": json.dumps({"palaces": [{"majorStars": ["Tử Vi", "Thiên Cơ"]}]}),
        }
    ])
    df_pq.to_parquet(pq_path)

    rows = load_daily_astro_records(["2026-10-01", "2026-10-02"], region="MB", parquet_path=str(pq_path))
    assert len(rows) == 2
    assert rows[0]["date"] == "2026-10-01"
    assert rows[0]["bazi_features"]["pillars"]["day"] == "GiápTý"
    assert rows[0]["qimen_features"]["juNumber"] == 3
    assert rows[1]["bazi_features"] == {}

    # Missing parquet fallback
    stub_rows = load_daily_astro_records(["2026-10-01"], region="MB", parquet_path=str(tmp_path / "missing.parquet"))
    assert stub_rows == [{"date": "2026-10-01", "bazi_features": {}, "qimen_features": {}, "ziwei_features": {}}]


# ===========================================================================
# T-61-04: 8-Metric Audit SSoT, Payout Order, Downside Drift & Warmup
# ===========================================================================
def test_canonical_metrics_daily_dd_multihit_and_payout_order(tmp_path):
    """Daily aggregated MaxDD eliminates fake intraday drops; center_match3/top3 matched before match3/top3."""
    from src.mlops.canonical_metrics import compute_canonical_metrics
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    # Two tickets on the SAME date: ticket 1 loses -115k, ticket 2 wins +285k -> net day = +170k (0 drawdown!)
    tickets = [
        {"date": "2026-10-01", "cost_vnd": 115_000.0, "payout_vnd": 0.0, "pnl_vnd": -115_000.0, "hit": False, "raw_hit_count": 0},
        {"date": "2026-10-01", "cost_vnd": 115_000.0, "payout_vnd": 800_000.0, "pnl_vnd": 685_000.0, "hit": True, "raw_hit_count": 2},
    ]
    m = compute_canonical_metrics(tickets, unit="VND")
    assert m.win_rate_pct == pytest.approx(50.0, abs=0.01)
    assert m.multi_hit_rate_pct == pytest.approx(100.0, abs=0.01)
    assert m.max_drawdown_vnd == pytest.approx(0.0, abs=0.01)

    ev = RealityGapEvaluator(staging_dir=str(tmp_path))
    assert ev._get_stream_payout("MB", "m3_center_match3", "offline") == pytest.approx((10.0, 35.0))
    assert ev._get_stream_payout("MB", "m3_center_top3", "offline") == pytest.approx((10.0, 90.0))
    assert ev._get_stream_payout("MB", "m3_match3", "offline") == pytest.approx((115.0, 2000.0))


def test_downside_only_winrate_drift_does_not_fail_outperformance():
    """Sandbox outperforming Lab WinRate (+40%) gets WARN only (no FAIL), downside >25% still FAILS."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    # Test static/helper directly or via RealityGapEvaluator method
    delta_upside = RealityGapEvaluator._compute_downside_win_rate_drift(lab_win_rate=25.0, live_sim_win_rate=65.0)
    assert delta_upside == 0.0
    delta_down = RealityGapEvaluator._compute_downside_win_rate_drift(lab_win_rate=55.0, live_sim_win_rate=25.0)
    assert delta_down == pytest.approx(30.0)


# ===========================================================================
# T-61-05: PromotionGate Gate 13 Scoped Config Enforcement
# ===========================================================================
def test_promotion_gate_gate13_scoped_to_wfo_v27_and_respects_exemptions(tmp_path):
    """Gate 13 blocks v2.7 m1/m2/m3 lacking promotion_evidence while exempting a_allocator & legacy fixtures."""
    from src.mlops.promotion_gate import PromotionGate, resolve_candidate_bundle
    from src.mlops.pipeline_contracts import ReasonCode
    from src.data.prize_contract import SETTLEMENT_MULTI_HIT

    stg = tmp_path / "staging"
    stg.mkdir()

    # 1. v2.7 m3 candidate missing promotion_evidence -> BLOCKED when policy omits override
    cand = "MB_m3_match2_win_500_abc123"
    (stg / f"{cand}.joblib").write_text("bin", encoding="utf-8")
    (stg / f"{cand}_threshold.json").write_text(json.dumps({
        "stream": "m3_match2",
        "wfo_certified": True,
        "feature_schema_version": "v2.7_m3_pure",
    }), encoding="utf-8")
    manifest = resolve_candidate_bundle(str(stg), cand)
    audit = {
        "candidate_id": cand,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": SETTLEMENT_MULTI_HIT,
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500_000.0,
        "feature_schema_version": "v2.7_m3_pure",
    }
    v_blocked = PromotionGate.validate(manifest, audit, policy={"staging_dir": str(stg)}, quarantine=set())
    assert v_blocked.eligible is False
    assert ReasonCode.BENCHMARK_UNDERPERFORM in v_blocked.reason_codes

    # 2. Same bundle WITH valid promotion_evidence -> ELIGIBLE
    audit_ok = {
        **audit,
        "promotion_evidence": {"roi_lcb": 0.03, "p_perm": 0.01, "vault_power": 0.7},
    }
    v_ok = PromotionGate.validate(manifest, audit_ok, policy={"staging_dir": str(stg)}, quarantine=set())
    assert v_ok.eligible is True

    # 3. Non-evidence stream (m8_consensus / a_allocator) exempted from evidence requirement
    alloc = "MB_a_allocator_v2_win_100_ffff"
    (stg / f"{alloc}_threshold.json").write_text(json.dumps({
        "stream": "a_allocator",
        "wfo_certified": True,
        "feature_schema_version": "v2.7_domain_clean",
    }), encoding="utf-8")
    m_alloc = resolve_candidate_bundle(str(stg), alloc)
    audit_alloc = {
        "candidate_id": alloc,
        "bundle_hash": m_alloc.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "ONCE_PER_DAY",
        "units": "VND",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 100_000.0,
    }
    v_alloc = PromotionGate.validate(m_alloc, audit_alloc, policy={"staging_dir": str(stg)}, quarantine=set())
    assert v_alloc.eligible is True


# ===========================================================================
# T-61-06: Staging Cleanup, Re-audit CLI, Audit Hub APIs & Stage 4 Guard
# ===========================================================================
def test_stage4_infra_fail_does_not_quarantine_or_cemetery(tmp_path):
    """Decision A: HORIZON_NOT_EVALUABLE or STRICT_OOS_ZERO_DAYS keeps bundle in models_staging/."""
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"
    staging_dir.mkdir()
    champion_dir.mkdir()
    cache_dir.mkdir()

    cand_base = "MB_m2_match2_win_200_cafe01"
    (staging_dir / f"{cand_base}_threshold.json").write_text(json.dumps({"stream": "m2_match2"}), encoding="utf-8")
    (staging_dir / f"{cand_base}.joblib").write_text("stub", encoding="utf-8")

    orchestrator = AutonomousPipelineOrchestrator(staging_dir=str(staging_dir), champion_dir=str(champion_dir))
    orchestrator.cemetery_file = str(cache_dir / "cemetery.jsonl")

    mock_audit = {
        "production_safe": False,
        "status": "FAIL",
        "stream": "m2_match2",
        "bug_patterns": ["STRICT_OOS_ZERO_DAYS: 0 draws"],
        "sandbox_simulated": {"pnl": 0.0, "win_rate": 0.0},
    }
    with patch.object(orchestrator.harvester, "harvest_from_all_dbs", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_all_staging_candidates", return_value=[]), \
         patch.object(orchestrator.evaluator, "evaluate_candidate", return_value=mock_audit), \
         patch("src.mlops.autonomous_pipeline.run_pre_promote_audit", return_value=mock_audit), \
         patch("src.notifications.telegram_notifier.send_telegram_alert"), \
         patch("src.notifications.telegram_notifier.send_telegram_document"):
        report = orchestrator.run_autonomous_cycle(mode="review", champion_hash="test_infra_hold_01")

    assert report["details"]["audit_summaries"][0]["classification"] == "🟡 AUDIT_INCONCLUSIVE"
    assert (staging_dir / f"{cand_base}_threshold.json").exists()
    assert not (champion_dir / "quarantine" / f"{cand_base}_threshold.json").exists()
    assert not (cache_dir / "cemetery.jsonl").exists()


def test_clean_models_staging_deletes_kaggle_and_archives_junk(tmp_path):
    """clean_models_staging permanently deletes kaggle.json, archives junk, and preserves valid bundles."""
    from src.scripts.clean_models_staging import clean_staging_directory

    stg = tmp_path / "models_staging"
    arch = tmp_path / "archive"
    stg.mkdir()

    # Valid bundle
    (stg / "MB_m3_match2_win_100_a1b2_threshold.json").write_text("{}", encoding="utf-8")
    (stg / "MB_m3_match2_win_100_a1b2.joblib").write_text("weights", encoding="utf-8")
    (stg / "MB_m3_match2_win_100_a1b2_equity_curve.json").write_text("[]", encoding="utf-8")
    # Sensitive & junk
    (stg / "kaggle.json").write_text('{"username":"u","key":"k"}', encoding="utf-8")
    (stg / "package-lock.json").write_text("{}", encoding="utf-8")
    (stg / "orphan_audit.json").write_text("{}", encoding="utf-8")

    summary = clean_staging_directory(
        staging_dir=str(stg),
        archive_dir=str(arch),
        lock_file=str(tmp_path / "stg.lock"),
        apply=True,
    )
    assert not (stg / "kaggle.json").exists()
    assert not any(arch.glob("**/kaggle.json"))
    assert (stg / "MB_m3_match2_win_100_a1b2_threshold.json").exists()
    assert (stg / "MB_m3_match2_win_100_a1b2.joblib").exists()
    assert (stg / "MB_m3_match2_win_100_a1b2_equity_curve.json").exists()
    assert not (stg / "package-lock.json").exists()
    assert (arch / "package-lock.json").exists()
    assert (arch / "orphan_audit.json").exists()
    assert summary["deleted_secrets"] == 1
    assert summary["archived_files"] == 2


def test_api_hygiene_audit_hub_excludes_portfolios_orphans_and_uses_full_flag(tmp_path, monkeypatch):
    """AC-S61-08: mlops-pipeline-status filters PF_* & orphan staging; staging-candidates ignores sidecars; run-audit calls --full."""
    from src.dinhso_engine import get_mlops_pipeline_status, get_staging_candidates
    from src.mlops.audit_hub_service import run_daily_champion_audit

    monkeypatch.chdir(tmp_path)
    champ = tmp_path / "models_champion"
    stg = tmp_path / "models_staging"
    (tmp_path / "config").mkdir()
    (tmp_path / "cache").mkdir()
    champ.mkdir()
    stg.mkdir()
    (tmp_path / "config" / "trade_champions.json").write_text(json.dumps({"selected_models": [], "quarantined": []}), encoding="utf-8")

    # Portfolio & orphan staging audits should be excluded; real champion kept
    (champ / "PF_MB_pa3_audit.json").write_text(json.dumps({"portfolio_id": "PF_MB_pa3", "status": "PASS", "reality_gap": {}, "sandbox_simulated": {"pnl": 0}}), encoding="utf-8")
    (champ / "MB_m3_match2_win_500_ok_audit.json").write_text(json.dumps({"status": "PASS", "sandbox_simulated": {"pnl": 100000, "win_rate": 32.0}, "reality_gap": {}}), encoding="utf-8")
    (stg / "MB_orphan_audit.json").write_text(json.dumps({"status": "FAIL", "reality_gap": {}, "sandbox_simulated": {"pnl": 0}}), encoding="utf-8")
    # Candidate with ONLY sidecars (_preprocessing.json, _pca_encoder.pkl, _element_router.joblib) -> has_weights must be False!
    (stg / "MB_m2_match2_win_100_side_threshold.json").write_text(json.dumps({"stream": "m2_match2"}), encoding="utf-8")
    (stg / "MB_m2_match2_win_100_side_preprocessing.json").write_text("{}", encoding="utf-8")
    (stg / "MB_m2_match2_win_100_side_pca_encoder.pkl").write_text("p", encoding="utf-8")
    (stg / "MB_m2_match2_win_100_side_element_router.joblib").write_text("e", encoding="utf-8")

    status_res = get_mlops_pipeline_status()
    report_names = [r["model_name"] for r in status_res["audit_reports"]]
    assert "PF_MB_pa3" not in report_names
    assert "MB_m3_match2_win_500_ok" in report_names
    rg_names = [r["model_name"] for r in status_res["reality_gap_results"]]
    assert "PF_MB_pa3" not in rg_names
    assert "MB_orphan" not in rg_names

    cand_res = get_staging_candidates()
    c_item = next(c for c in cand_res["candidates"] if c["candidate_id"] == "MB_m2_match2_win_100_side")
    assert c_item["has_weights"] is False

    with patch("src.mlops.audit_hub_service.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="OK", stderr="")
        res = run_daily_champion_audit()
        assert res["success"] is True
        cmd = mock_run.call_args[0][0]
        assert "--full" in cmd and "--daily" not in cmd


def test_reaudit_staging_candidates_rescues_quarantined_infra_traps(tmp_path):
    """R1-7: reaudit_staging_candidates restores HORIZON_NOT_EVALUABLE from quarantine, removes _audit.json & prunes cemetery."""
    from src.scripts.reaudit_staging_candidates import prepare_reaudit_candidates

    stg = tmp_path / "models_staging"
    champ = tmp_path / "models_champion"
    q_dir = champ / "quarantine"
    cache = tmp_path / "cache"
    stg.mkdir()
    q_dir.mkdir(parents=True)
    cache.mkdir()

    cid = "MB_m3_match2_win_900_r17rescue"
    (q_dir / f"{cid}_threshold.json").write_text("{}", encoding="utf-8")
    (q_dir / f"{cid}.joblib").write_text("w", encoding="utf-8")
    (q_dir / f"{cid}_audit.json").write_text(json.dumps({"bug_patterns": ["HORIZON_NOT_EVALUABLE"]}), encoding="utf-8")
    cem = cache / "evolution_cemetery.jsonl"
    cem.write_text(json.dumps({"candidate_id": cid}) + "\n" + json.dumps({"candidate_id": "other_cand"}) + "\n", encoding="utf-8")

    prep = prepare_reaudit_candidates(
        staging_dir=str(stg),
        champion_dir=str(champ),
        cemetery_file=str(cem),
        lock_file=str(cache / "stg.lock"),
    )
    assert cid in prep["candidates"]
    assert cid in prep["restored_from_quarantine"]
    assert prep["pruned_cemetery"] == 1
    assert (stg / f"{cid}_threshold.json").exists()
    assert (stg / f"{cid}.joblib").exists()
    assert not (stg / f"{cid}_audit.json").exists()
    assert not (q_dir / f"{cid}_threshold.json").exists()
    assert cid not in cem.read_text(encoding="utf-8")
    assert "other_cand" in cem.read_text(encoding="utf-8")


# ===========================================================================
# CP-1 (T-61-07..09): AutoTrain Backend Hardening
# ===========================================================================
def test_cloud_dispatch_rlock_abort_reserved_and_stale_recovery(tmp_path):
    """AC-S61-10 & AC-S61-11: RLock re-entrancy, abort_reserved_intent, and try_recover_stale_state fixes."""
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    import threading

    # Must be an RLock (re-entrant) so nested load_state/save_state never deadlocks
    assert type(CloudDispatchCoordinator._THREADING_LOCK_FALLBACK) is type(threading.RLock())
    assert CloudDispatchCoordinator._THREADING_LOCK_FALLBACK.acquire(blocking=False)
    assert CloudDispatchCoordinator._THREADING_LOCK_FALLBACK.acquire(blocking=False)
    CloudDispatchCoordinator._THREADING_LOCK_FALLBACK.release()
    CloudDispatchCoordinator._THREADING_LOCK_FALLBACK.release()

    state_file = tmp_path / "cloud_job_state.json"
    lock_file = tmp_path / "cloud_dispatch.lock"
    coord = CloudDispatchCoordinator(state_file=str(state_file), lock_file=str(lock_file))
    intent = coord.reserve_intent("slot1", "idem1", payload={"timeout_seconds": 7200})
    aborted = coord.abort_reserved_intent(intent.intent_id, "thread spawn failed")
    assert aborted["dispatch_status"] == "RETRYABLE_FAILED"
    assert aborted["active_intent"] is None
    assert "thread spawn failed" in aborted["error"]

    # Case 3: all shards terminal FAILED -> status must be FAILED (NOT PARTIAL_COMPLETED)
    huge_processed = [f"job_{i}" for i in range(150)]
    state_file.write_text(json.dumps({
        "schema_version": 2,
        "dispatch_status": "RUNNING",
        "status": "RUNNING",
        "last_dispatched_at": "2026-11-26T01:00:00",
        "active_intent": {"intent_id": "int1", "payload": {"timeout_seconds": 3600}},
        "shards": {"s1": "FAILED", "s2": "DEAD_LETTER"},
        "processed_jobs": huge_processed,
    }), encoding="utf-8")
    assert coord.try_recover_stale_state() is True
    st_after = coord.load_state()
    assert st_after["status"] == "FAILED"
    assert st_after["dispatch_status"] == "COMPLETE"
    assert len(st_after["processed_jobs"]) <= 100


def test_webhook_callback_closes_terminal_failed_and_triggers_artifact_on_completed(tmp_path, monkeypatch):
    """AC-S61-11: webhook closes active_intent on terminal FAILED and kicks off artifact download on COMPLETED."""
    import src.dinhso_engine as eng

    state_file = tmp_path / "cloud_job_state.json"
    lock_file = tmp_path / "cloud_dispatch.lock"
    monkeypatch.setattr(eng, "CLOUD_STATE_FILE", str(state_file))
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(lock_file))

    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    coord = CloudDispatchCoordinator(state_file=str(state_file), lock_file=str(lock_file))
    coord.save_state({
        "schema_version": 2,
        "dispatch_status": "RUNNING",
        "status": "RUNNING",
        "shards": {"s1": "RUNNING"},
        "active_intent": {"intent_id": "i1", "shards": {"s1": "RUNNING"}},
    })

    # 1. Terminal FAILED closes dispatch_status=COMPLETE & active_intent=None
    import asyncio, hmac, hashlib
    from src.mlops.hub_client import WEBHOOK_SECRET

    def _make_req(payload_obj):
        raw_bytes = json.dumps(payload_obj).encode("utf-8")
        sig = "sha256=" + hmac.new(WEBHOOK_SECRET.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()
        req = MagicMock()
        async def _body():
            return raw_bytes
        req.body = _body
        req.headers = {"X-Hub-Signature-256": sig}
        return req

    asyncio.run(eng.training_callback(_make_req({"job_id": "s1", "status": "FAILED"})))
    st1 = coord.load_state()
    assert st1["dispatch_status"] == "COMPLETE"
    assert st1["active_intent"] is None

    # 2. COMPLETED triggers _process_cloud_artifact immediately
    coord.save_state({
        "schema_version": 2,
        "dispatch_status": "RUNNING",
        "status": "RUNNING",
        "shards": {"s2": "RUNNING"},
        "active_intent": {"intent_id": "i2", "shards": {"s2": "RUNNING"}},
    })
    called_jobs = []
    monkeypatch.setattr(eng, "_process_cloud_artifact", lambda jid: called_jobs.append(jid), raising=False)
    res = asyncio.run(eng.training_callback(_make_req({"job_id": "s2", "status": "COMPLETED"})))
    assert res["status"] == "ok"
    # Give daemon thread brief moment to invoke
    import time
    for _ in range(20):
        if called_jobs:
            break
        time.sleep(0.02)
    assert "s2" in called_jobs


def test_cloud_selected_models_fail_closed_and_quick_train_validation(tmp_path, monkeypatch):
    """AC-S61-12: submit_ml_job fails closed on [], quick train validates model_id & uses shell=False --module."""
    from src.mlops.hub_client import submit_ml_job, DEFAULT_CLOUD_MODELS
    import src.dinhso_engine as eng
    from fastapi import HTTPException

    assert DEFAULT_CLOUD_MODELS == ["m1_match2", "m2_match2", "m3_match2"]
    with pytest.raises(ValueError):
        submit_ml_job(selected_models=[])

    # Unknown model rejected with HTTP 400
    req_bad = eng.TrainRequest(stream="unknown_xyz", optuna_loops=10)
    with pytest.raises(HTTPException) as exc:
        eng.trigger_train(req_bad, MagicMock())
    assert exc.value.status_code == 400

    # Deprecated ALL rejected
    req_all = eng.TrainRequest(stream="ALL", optuna_loops=10)
    with pytest.raises(HTTPException) as exc2:
        eng.trigger_train(req_all, MagicMock())
    assert exc2.value.status_code == 400

    # Valid m2_combo2 builds shell=False list args with --module m2 --stream cb2
    cmd = eng._build_quick_train_cmd("m2_combo2", optuna_loops=50)
    assert isinstance(cmd, list)
    assert "--module" in cmd and "m2" in cmd
    assert "--stream" in cmd and "cb2" in cmd
    assert "--loops" in cmd and "50" in cmd

    cmd_l2 = eng._build_quick_train_cmd("l2_khung3", optuna_loops=50)
    assert "--loops" not in cmd_l2


def test_is_trainer_running_module_filter_and_pipeline_state_namespace(tmp_path, monkeypatch):
    """AC-S61-13 & AC-S61-14: is_trainer_running filters --module m1/m2/m3; pipeline_state namespaces files."""
    import src.dinhso_engine as eng
    from src.mlops import pipeline_state

    fake_proc = MagicMock()
    fake_proc.poll.return_value = None
    fake_proc.pid = 99999
    monkeypatch.setattr(eng, "RUNNING_PROCESSES", [fake_proc])

    mock_ps = MagicMock()
    mock_ps.cmdline.return_value = ["python", "-m", "src.strategy.trainers.trainer_match2", "--module", "m1"]
    with patch("psutil.Process", return_value=mock_ps):
        assert eng.is_trainer_running("src/strategy/trainers/trainer_match2.py", model_id="m1_match2") is True
        assert eng.is_trainer_running("src/strategy/trainers/trainer_match2.py", model_id="m2_match2") is False

    monkeypatch.setattr(pipeline_state, "STATE_DIR", str(tmp_path))
    p_post = pipeline_state._state_path("hash1", namespace="post_promote")
    p_auto = pipeline_state._state_path("hash1", namespace="autonomous")
    assert p_post != p_auto
    assert "post_promote_hash1" in os.path.basename(p_post)
    assert "autonomous_hash1" in os.path.basename(p_auto)
