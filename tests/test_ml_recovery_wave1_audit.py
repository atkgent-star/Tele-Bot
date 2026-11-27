"""TDD tests for Wave 1: Audit Engine Integrity, Sandbox Truth & Quarantine Cleanup."""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


def test_parse_model_name_without_module_token_and_fail_closed_get_payout():
    """REC-03: Names without module token must resolve stream cleanly; unknown streams fail-closed."""
    from src.scripts.audit_champion_gene import get_payout, parse_model_name

    parsed = parse_model_name("MB_match2_win_320_114786_match2_threshold")
    assert parsed["region"] == "MB"
    assert parsed["module"] == "m1"
    assert parsed["stream"] == "match2"

    parsed_cb = parse_model_name("MB_m3_cb2_win_300_abc")
    assert parsed_cb["stream"] == "combo2"

    with pytest.raises(ValueError, match="refusing top2 fallback"):
        get_payout("MB", "")

    with pytest.raises(ValueError, match="refusing top2 fallback"):
        get_payout("MB", "unknown_stream_xyz")


def test_detect_pair_bet_mode_and_once_per_day_combo_settlement():
    """REC-01 & REC-06: Single-number legacy combo must NOT trigger is_pair_bet_mode=True and must use ONCE_PER_DAY."""
    from src.scripts.audit_champion_gene import _detect_pair_bet_mode, evaluate_gene_sandbox

    legacy_thr = {"settlement_version": "ONCE_PER_DAY"}
    single_num_rows = {"2026-10-01": [{"date": "2026-10-01", "number": 12, "bets": 1, "hit": True}]}
    assert _detect_pair_bet_mode(legacy_thr, {}, single_num_rows) is False

    pair_rows = {"2026-10-01": [{"date": "2026-10-01", "pair": ["12", "34"], "bets": 1, "hit": True}]}
    assert _detect_pair_bet_mode(legacy_thr, {"is_pair_bet_mode": True}, pair_rows) is True

    # Two selected numbers both hit 2 times in a day -> C(2,2) = 1 ONCE_PER_DAY combo win (500k - 50k = 450k, NOT min(2,2)=2 -> 950k)
    daily_res = {
        "2026-10-01": {"bets": 2, "hits": 2, "pnl": 0.0, "hit_counts": [2, 2]},
    }
    res = evaluate_gene_sandbox(
        daily_res,
        gene={"kelly_fraction": 0.0},
        stream="combo2",
        win_payout=500.0,
        cost=50.0,
        days=90,
        is_pair_bet_mode=False,
    )
    assert res["n_trades"] == 2
    assert res["pnl"] == 450_000.0


def test_normalize_recorded_vnd_handles_kvnd_over_1000():
    """REC-04: k-VND values >= 1000 must still multiply by 1000 when turnover ratio confirms k-VND."""
    from src.scripts.audit_champion_gene import _normalize_recorded_vnd

    pnl, max_dd, req_cap, turnover = _normalize_recorded_vnd(
        thr={},
        rec_pnl=1500.0,
        rec_max_dd=1230.0,
        rec_req_cap=2000.0,
        rec_turnover=45000.0,
        rec_n=400,
        cost_k_vnd=115.0,
    )
    assert pnl == 1_500_000.0
    assert max_dd == 1_230_000.0
    assert req_cap == 2_000_000.0
    assert turnover == 45_000_000.0


def test_reality_gap_cb2_routes_to_combo_and_fails_closed_on_schema_drift(tmp_path):
    """REC-02: stream='cb2' missing pair features (>25%) must fail-closed with SCHEMA_DRIFT_MISSING_."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    evaluator = RealityGapEvaluator(staging_dir=str(tmp_path))

    booster = MagicMock()
    booster.feature_names = [
        "p_num1", "p_num2", "p_prod", "p_min",
        "p_max", "p_diff", "co_occur_30d", "co_occur_90d",
    ]
    booster.predict_proba.return_value = np.tile([0.4, 0.6], (100, 1))

    df_2d = pd.DataFrame({
        "date": ["2026-11-18"] * 100,
        "number": list(range(100)),
        "gan_days": np.arange(100, dtype=float),
    })
    draws = [{"date": "2026-11-18", "numbers": ["01", "02"], "special_2d": "01", "special_prize": "12301"}]

    res = evaluator._run_real_inference_backtest(
        booster=booster,
        df=df_2d,
        draws_data=draws,
        p_abs=0.5,
        cost=50.0,
        payout=500.0,
        stream="cb2",
        gene_data={"threshold_pct": 95},
    )
    assert res["trades"] == 0
    assert res["pnl_vnd"] == 0.0
    assert str(res.get("schema_drift_reason", "")).startswith("SCHEMA_DRIFT_MISSING_")

    # Degenerate constant proba test (never select all 100/100 numbers)
    booster2 = MagicMock()
    booster2.feature_names = ["gan_days"]
    booster2.predict_proba.return_value = np.tile([0.45, 0.55], (100, 1))
    res2 = evaluator._run_real_inference_backtest(
        booster=booster2,
        df=df_2d,
        draws_data=draws,
        p_abs=0.5,
        cost=50.0,
        payout=500.0,
        stream="cb2",
        gene_data={"threshold_pct": 95},
    )
    assert res2["trades"] == 0


def test_reality_gap_dry_run_and_v2_bundle_hash_provenance(tmp_path):
    """REC-05, REC-07, REC-32: dry_run skips disk writes; missing PCA fails closed; v2 provenance matches PromotionGate."""
    from src.mlops.promotion_gate import resolve_candidate_bundle
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator

    staging = tmp_path / "models_staging"
    staging.mkdir()
    cand_id = "MB_m1_match2_win_100_abcd"
    (staging / f"{cand_id}.joblib").write_bytes(b"mock_xgb_weights_" + b"x" * 100)
    (staging / f"{cand_id}_encode_maps.json").write_text("{}", encoding="utf-8")
    (staging / f"{cand_id}_preprocessing.json").write_text(
        json.dumps({"version": 2, "candidate_id": cand_id, "feature_columns": ["gan_days", "pca_dim_0"], "sha256": {}}),
        encoding="utf-8",
    )
    (staging / f"{cand_id}_threshold.json").write_text(
        json.dumps({"stream": "match2", "region": "MB", "oos_pnl": 100.0, "oos_win_rate": 32.0, "oos_trades": 50, "p_abs": 0.4}),
        encoding="utf-8",
    )

    booster = MagicMock()
    booster.feature_names = ["gan_days", "pca_dim_0"]
    df_feat = pd.DataFrame({
        "date": ["2026-11-18"] * 100,
        "number": list(range(100)),
        "gan_days": np.linspace(0, 10, 100),
    })
    draws = [{"date": "2026-11-18", "numbers": ["01", "02"], "special_2d": "01", "special_prize": "12301"}]

    evaluator = RealityGapEvaluator(staging_dir=str(staging))
    with patch.object(evaluator, "_load_xgb_booster", return_value=booster), \
         patch.object(evaluator, "_load_draws_for_inference", return_value=draws), \
         patch.object(evaluator, "_build_feature_matrix_90d", return_value=df_feat), \
         patch.object(evaluator, "_run_real_inference_backtest", return_value={
             "trades": 30, "hits": 12, "pnl_kvnd": 200.0, "pnl_vnd": 200_000.0,
             "win_rate": 40.0, "max_drawdown_kvnd": 50.0, "max_drawdown_vnd": 50_000.0,
             "total_wagered_kvnd": 3450.0, "total_wagered_vnd": 3_450_000.0,
             "days_with_action": 15, "inference_mode": "REAL_XGBOOST", "trade_log": [],
         }):
        res_dry = evaluator.evaluate_candidate(cand_id, days=90, dry_run=True)

    assert not (staging / f"{cand_id}_audit.json").exists(), "dry_run=True must NOT write _audit.json"
    assert res_dry["status"] == "FAIL"
    assert res_dry["production_safe"] is False
    assert any("MISSING_MODEL_PCA_ENCODER" in i for i in res_dry["issues"])

    # Now add sibling _pca_encoder.pkl and persist audit (dry_run=False)
    mock_pca = MagicMock()
    mock_pca.transform.return_value = np.zeros((100, 1))
    (staging / f"{cand_id}_pca_encoder.pkl").write_bytes(b"pca_placeholder")

    expected_manifest = resolve_candidate_bundle(str(staging), cand_id)
    fake_tickets = [{"date": "2026-11-18", "pair": ["01"], "proba": 0.55, "hit": True, "cost_vnd": 200_000.0, "payout_vnd": 400_000.0, "pnl_vnd": 200_000.0}]
    orig_joblib_load = __import__("joblib").load

    def _mock_joblib_load(path, *a, **kw):
        if str(path).endswith("_pca_encoder.pkl"):
            return mock_pca
        return orig_joblib_load(path, *a, **kw)

    with patch.object(evaluator, "_load_xgb_booster", return_value=booster), \
         patch.object(evaluator, "_load_draws_for_inference", return_value=draws), \
         patch.object(evaluator, "_build_feature_matrix_90d", return_value=df_feat), \
         patch("joblib.load", side_effect=_mock_joblib_load), \
         patch.object(evaluator, "_run_real_inference_backtest", return_value={
             "trades": 1, "hits": 1, "pnl_kvnd": 200.0, "pnl_vnd": 200_000.0,
             "win_rate": 40.0, "max_drawdown_kvnd": 50.0, "max_drawdown_vnd": 50_000.0,
             "total_wagered_kvnd": 200.0, "total_wagered_vnd": 200_000.0,
             "days_with_action": 1, "inference_mode": "REAL_XGBOOST", "trade_log": fake_tickets,
         }):
        res_live = evaluator.evaluate_candidate(cand_id, days=90, dry_run=False)

    assert (staging / f"{cand_id}_audit.json").exists()
    assert res_live["audit_version"] == "v2"
    assert res_live["settlement_version"] == "MULTI_HIT_PER_NUMBER"
    assert res_live["units"] == "VND"
    assert res_live["candidate_id"] == cand_id
    assert res_live["bundle_hash"] == expected_manifest.bundle_hash


def test_daily_auditor_flags_stale_active_champion_and_quarantines_corrupt_file(tmp_path, monkeypatch):
    """REC-06: Stale active champions must be flagged for re-audit; <64B corrupt artifacts auto-quarantined."""
    from src.pipeline import daily_champion_auditor as dca

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()

    # Corrupt 35B artifact
    corrupt_name = "MB_m1_match2_e2e_champion"
    (champ_dir / f"{corrupt_name}.joblib").write_bytes(b"corrupt_35_bytes")
    (champ_dir / f"{corrupt_name}_threshold.json").write_text("{}", encoding="utf-8")

    # Stale active champion (as_of 20 days ago)
    stale_name = "MB_m1_match2_win_100_0001"
    (champ_dir / f"{stale_name}.joblib").write_bytes(b"valid_bytes_" + b"a" * 100)
    (champ_dir / f"{stale_name}_threshold.json").write_text("{}", encoding="utf-8")
    old_date = (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d")
    (champ_dir / f"{stale_name}_audit.json").write_text(
        json.dumps({"status": "PASS", "production_safe": True, "as_of": old_date}),
        encoding="utf-8",
    )

    cfg_path = cfg_dir / "trade_champions.json"
    cfg_path.write_text(json.dumps({"selected_models": [stale_name], "quarantined": []}), encoding="utf-8")

    monkeypatch.setattr(dca, "CHAMPION_DIR", champ_dir)
    monkeypatch.setattr(dca, "ROOT", tmp_path)

    found = dca.find_new_champions(datetime.now(), audited_set={corrupt_name, stale_name})
    found_names = [m for m, _ in found]
    assert stale_name in found_names
    assert corrupt_name not in found_names

    updated_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    q_models = {q["model"] for q in updated_cfg.get("quarantined", [])}
    assert corrupt_name in q_models


def test_quarantine_failed_champions_script_dry_run_and_apply(tmp_path):
    """W1-05: Quarantine moves corrupt e2e test & FAIL models without touching PASS or PF_* files."""
    from src.scripts.quarantine_failed_champions import run_quarantine_cleanup

    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    cfg_path = cfg_dir / "trade_champions.json"
    cfg_path.write_text(json.dumps({"selected_models": ["m1_match2"], "quarantined": []}), encoding="utf-8")

    # Corrupt e2e test artifact
    (champ_dir / "MB_m1_match2_e2e_champion.joblib").write_bytes(b"short")
    (champ_dir / "MB_m1_match2_e2e_champion_threshold.json").write_text("{}", encoding="utf-8")
    # FAIL model (>= 64 bytes weight so it is classified by FAIL audit, not corrupt <64B)
    (champ_dir / "MB_m2_match2_win_15_0129.json").write_text("{" + " " * 70 + "}", encoding="utf-8")
    (champ_dir / "MB_m2_match2_win_15_0129_threshold.json").write_text("{}", encoding="utf-8")
    (champ_dir / "MB_m2_match2_win_15_0129_audit.json").write_text(
        json.dumps({"status": "FAIL", "production_safe": False}), encoding="utf-8"
    )
    # PASS model (>= 64 bytes so it is not treated as corrupt <64B; must remain)
    (champ_dir / "MB_m1_match2_win_500_abcd.json").write_text("{" + " " * 70 + "}", encoding="utf-8")
    (champ_dir / "MB_m1_match2_win_500_abcd_threshold.json").write_text("{}", encoding="utf-8")
    (champ_dir / "MB_m1_match2_win_500_abcd_audit.json").write_text(
        json.dumps({"status": "PASS", "production_safe": True}), encoding="utf-8"
    )
    # Portfolio audit (must remain)
    (champ_dir / "PF_MB_pa3_audit.json").write_text(json.dumps({"production_safe": True}), encoding="utf-8")

    dry_report = run_quarantine_cleanup(champion_dir=champ_dir, config_path=cfg_path, apply=False)
    assert "MB_m1_match2_e2e_champion" in dry_report["corrupt_targets"]
    assert "MB_m2_match2_win_15_0129" in dry_report["fail_targets"]
    assert "MB_m1_match2_win_500_abcd" not in dry_report["fail_targets"]
    assert (champ_dir / "MB_m2_match2_win_15_0129_audit.json").exists()

    run_quarantine_cleanup(champion_dir=champ_dir, config_path=cfg_path, apply=True)
    assert not (champ_dir / "MB_m1_match2_e2e_champion.joblib").exists()
    assert not (champ_dir / "MB_m2_match2_win_15_0129.json").exists()
    assert (champ_dir / "quarantine" / "MB_m2_match2_win_15_0129.json").exists()
    assert (champ_dir / "MB_m1_match2_win_500_abcd.json").exists()
    assert (champ_dir / "PF_MB_pa3_audit.json").exists()
