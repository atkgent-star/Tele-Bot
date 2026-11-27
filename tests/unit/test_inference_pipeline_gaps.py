# -*- coding: utf-8 -*-
"""
Unit tests verifying GAP-1 through GAP-5 remediation across the inference pipeline.
(Kiểm thử đơn vị xác minh khắc phục GAP-1 đến GAP-5 trên pipeline suy luận.)
"""

import json
import os
from datetime import datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest


# ---------------------------------------------------------------------------
# GAP-1: Freshness Gate ordering & target latest_draw_date
# ---------------------------------------------------------------------------
def test_gap1_freshness_gate_runs_before_feature_building_without_tomorrow_date(tmp_path, monkeypatch):
    """Ensure Freshness Gate runs BEFORE build_inference_features and does not pass infer_date (T+1).
    (Đảm bảo Freshness Gate chạy TRƯỚC build_inference_features và không truyền infer_date T+1.)"""
    import src.scripts.ml_inference_runner as runner_mod

    monkeypatch.chdir(tmp_path)
    call_order = []
    captured_freshness_kwargs = []

    def fake_freshness(**kwargs):
        call_order.append("ensure_pre_inference_freshness")
        captured_freshness_kwargs.append(kwargs)
        return True

    def fake_load_models():
        call_order.append("load_m1_m2_models")
        return {"m1_match2": object()}

    def fake_m3():
        call_order.append("run_m3_on_the_fly")
        return {}

    def fake_build_features():
        call_order.append("build_inference_features")
        df_dummy = pd.DataFrame({"date": ["2099-01-02"], "number": ["49"]})
        return df_dummy, "2099-01-02", df_dummy.copy(), ["49"], None, None

    def fake_run_inf(*args, **kwargs):
        call_order.append("run_m1_m2_inference")
        return {"m1_match2": {"49": 0.5065}}

    fake_b3 = MagicMock()
    fake_b3.state = {"status": "ACTIVE"}

    with patch("src.strategy.b3_circuit_breaker.B3_CircuitBreaker", return_value=fake_b3), \
         patch("src.pipeline.freshness_guard.ensure_pre_inference_freshness", side_effect=fake_freshness), \
         patch.object(runner_mod, "load_m1_m2_models", side_effect=fake_load_models), \
         patch.object(runner_mod, "run_m3_on_the_fly", side_effect=fake_m3), \
         patch.object(runner_mod, "build_inference_features", side_effect=fake_build_features), \
         patch.object(runner_mod, "run_m1_m2_inference", side_effect=fake_run_inf), \
         patch.object(runner_mod, "run_allocator", side_effect=lambda p, infer_date=None: p), \
         patch.object(runner_mod, "run_kelly_allocation", return_value=({"match2": 0.05}, None)):
        res = runner_mod._run_main_body(force=True, send_telegram=False, dry_run=True)

    assert res.get("dry_run") is True
    assert "ensure_pre_inference_freshness" in call_order
    assert call_order.index("ensure_pre_inference_freshness") < call_order.index("build_inference_features")
    assert captured_freshness_kwargs, "Expected ensure_pre_inference_freshness to be invoked"
    assert captured_freshness_kwargs[0].get("latest_draw_date") is None


# ---------------------------------------------------------------------------
# GAP-2: Drift stream selection (PF_MB_pa3 GREEN vs L1 RED) & false CIRCUIT_BREAKER
# ---------------------------------------------------------------------------
def test_gap2_notifications_and_telemetry_prefer_primary_vehicle_stream(tmp_path, monkeypatch):
    """When streams[primary_vehicle] has active samples, both telemetry & Telegram must use it
    and avoid false CIRCUIT_BREAKER / NO_TRADE when primary portfolio is PENDING."""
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
            "drift_status": "RED",
            "n_samples": 1,
            "graduated_throttle": {"level": "RED", "multiplier": 0.0, "retrain_recommended": True, "reason": "legacy L1 stale"},
            "streams": {
                "PF_MB_pa3": {"level": "GREEN", "multiplier": 1.0, "n_samples": 12, "retrain_recommended": False, "reason": ""},
            },
        }),
        encoding="utf-8",
    )
    (tmp_path / "cache" / "regime_state_latest.json").write_text(
        json.dumps({"regime_state": "STABLE", "chaos_consecutive_days": 0}),
        encoding="utf-8",
    )
    (tmp_path / "cache" / "system_state.json").write_text(
        json.dumps({"b3": {"status": "ACTIVE"}}),
        encoding="utf-8",
    )

    tel = dinhso_engine._load_v53_live_telemetry()
    assert tel["graduated_throttle"]["level"] == "GREEN"
    assert tel["graduated_throttle"]["multiplier"] == pytest.approx(1.0)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    sess = TestSession()
    sess.add(ModelSignal(
        date="2026-11-27",
        region="MB",
        model_name="PF_MB_pa3",
        predicted_numbers=json.dumps({"targets": {"match2": {"orders": [{"number": "49", "contracts": 1, "cost_vnd": 23000.0}]}}}),
        confidence_score=0.5065,
        status="PENDING",
    ))
    sess.add(ModelSignal(
        date="2026-11-27",
        region="MB",
        model_name="PF_MB_x7",
        predicted_numbers=json.dumps({"targets": {}, "status": "NO_TRADE"}),
        confidence_score=0.0,
        status="NO_TRADE",
    ))
    sess.commit()
    sess.close()

    sent_reports = []

    class FakeRepo:
        def _get_session(self):
            return TestSession()

        def freeze_day_and_enqueue(self, **kwargs):
            snap = kwargs.get("payload_snapshot") or {}
            if "report" in snap:
                sent_reports.append(snap["report"])
            return {"outbox_id": "out_test_gap2"}

        def mark_outbox_sending(self, _oid):
            return True

        def mark_outbox_sent(self, _oid):
            return True

        def mark_outbox_failed(self, _oid, error_message="", force_failed=False):
            return True

    ok_proc = MagicMock()
    ok_proc.returncode = 0
    ok_proc.stdout = "OK"
    ok_proc.stderr = ""

    with patch("src.mlops.live_publication.LivePublicationRepository", return_value=FakeRepo()), \
         patch("src.data.database.SessionLocal", TestSession), \
         patch("subprocess.run", return_value=ok_proc):
        notif_mod.send_formatted_telegram_report(
            proba_dict={"m1_match2": {"49": 0.5065}},
            m3_allocation={},
            infer_date="2026-11-27",
            kelly_allocations={"match2": 0.05},
            drawdown_warnings={"m1_match2": "kelly reduced notice"},
        )

    assert len(sent_reports) == 1
    msg = sent_reports[0]
    assert "🟢 1.0x" in msg
    assert "🔴 0x (SHADOW)" not in msg
    assert "CIRCUIT_BREAKER" not in msg
    assert "🛑 NO_TRADE:" not in msg


# ---------------------------------------------------------------------------
# GAP-3: FeatureEngineer.build_dataset(mode="inference", use_cache=False)
# ---------------------------------------------------------------------------
def test_gap3_feature_engineer_inference_helper_sets_year_and_ffills_regime(tmp_path, monkeypatch):
    """When mode='inference' filters df to inference_date (> max regime parquet date),
    both 'year' and T-1 regime_dim_* values must be populated without NaNs."""
    from src.strategy.feature_engineer import FeatureEngineer

    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache").mkdir()
    regime_path = tmp_path / "cache" / "regime_stats_12d_MB.parquet"
    regime_df = pd.DataFrame({
        "date": ["2026-11-25", "2026-11-26"],
        "regime_dim_0": [0.11, 0.22],
        "regime_dim_1": [0.33, 0.44],
    })
    regime_df.to_parquet(regime_path, index=False)

    df_infer = pd.DataFrame({
        "date": ["2026-11-27", "2026-11-27"],
        "number": ["49", "50"],
        "is_inference": [1, 1],
    })

    out = FeatureEngineer._finalize_inference_regime_and_year(
        df_infer,
        region_code="MB",
        mode="inference",
    )

    assert "year" in out.columns
    assert list(out["year"]) == [2026, 2026]
    assert "regime_dim_0" in out.columns and "regime_dim_1" in out.columns
    assert not out[["regime_dim_0", "regime_dim_1"]].isna().any().any()
    assert out["regime_dim_0"].iloc[0] == pytest.approx(0.22)
    assert out["regime_dim_1"].iloc[0] == pytest.approx(0.44)


# ---------------------------------------------------------------------------
# GAP-4: Single-active-module Kelly Allocation & holdout_results list schema
# ---------------------------------------------------------------------------
def test_gap4_single_active_stream_kelly_not_vetoed_and_list_holdout_supported(tmp_path, monkeypatch):
    """With only m1_match2 active (m2 disabled, m3 empty), Module1Allocator must not
    treat missing 0.0 streams as 1.4142 divergence veto, and scanner parses list holdout JSON."""
    from src.pipeline.allocation import run_kelly_allocation
    from src.strategy.expert_divergence_scanner import ExpertDivergenceScanner

    monkeypatch.chdir(tmp_path)
    (tmp_path / "cache").mkdir()
    (tmp_path / "models_champion").mkdir()

    (tmp_path / "cache" / "holdout_results.json").write_text(
        json.dumps({
            "champions": [
                {"name": "MB_m1_match2_win_572_0205_m1_match2", "val_pr_auc": 0.42, "net_pnl": 572000.0}
            ]
        }),
        encoding="utf-8",
    )
    (tmp_path / "models_champion" / "MB_m1_match2_win_572_0205_m1_match2_threshold.json").write_text(
        json.dumps({"kelly_fraction": 0.12}),
        encoding="utf-8",
    )

    scanner = ExpertDivergenceScanner("cache")
    assert abs(sum(scanner.weights.values()) - 1.0) < 0.05

    kelly_alloc, warnings = run_kelly_allocation({"m1_match2": {"49": 0.5065}})
    assert kelly_alloc is not None
    assert kelly_alloc["match2"] > 0.0
    assert warnings is None


# ---------------------------------------------------------------------------
# GAP-5: Skip ComboScoreExporter when 0 combo champions + force Telegram lock refresh
# ---------------------------------------------------------------------------
def test_gap5_combo_skips_exporter_without_champions_and_force_updates_telegram_sent_at(tmp_path, monkeypatch):
    """1) run_combo_meta_inference skips ComboScoreExporter when no active combo champions exist.
    2) send_formatted_telegram_report(force=True) updates existing telegram_sent_at."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.data.database import Base, ModelSignal
    from src.pipeline.model_inference import run_combo_meta_inference
    import src.pipeline.notifications as notif_mod

    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "cache").mkdir()
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "config" / "trade_champions.json").write_text(
        json.dumps({"selected_models": ["m1_match2"], "quarantined_models": []}),
        encoding="utf-8",
    )

    with patch("src.strategy.combo_score_exporter.ComboScoreExporter") as mock_cse, \
         patch("src.strategy.combo_feature_engineer.ComboFeatureEngineer") as mock_cfe:
        res = run_combo_meta_inference("2026-11-27")

    assert list(res) == []
    mock_cse.assert_not_called()
    mock_cfe.assert_not_called()

    # Part 2: force=True updates pre-existing telegram_sent_at
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    old_ts = datetime(2026, 11, 1, 0, 0, 0)
    sess = TestSession()
    sess.add(ModelSignal(
        date="2026-11-27",
        region="MB",
        model_name="PF_MB_pa3",
        predicted_numbers=json.dumps({"targets": {}}),
        confidence_score=0.5,
        status="PENDING",
        telegram_sent_at=old_ts,
    ))
    sess.commit()
    sess.close()

    class FakeRepo:
        def _get_session(self):
            return TestSession()

        def freeze_day_and_enqueue(self, **kwargs):
            return {"outbox_id": "out_test_force"}

        def mark_outbox_sending(self, _oid):
            return True

        def mark_outbox_sent(self, _oid):
            return True

        def mark_outbox_failed(self, _oid, error_message="", force_failed=False):
            return True

    ok_proc = MagicMock()
    ok_proc.returncode = 0
    ok_proc.stdout = "OK"
    ok_proc.stderr = ""

    with patch("src.mlops.live_publication.LivePublicationRepository", return_value=FakeRepo()), \
         patch("src.data.database.SessionLocal", TestSession), \
         patch("subprocess.run", return_value=ok_proc):
        notif_mod.send_formatted_telegram_report({}, {}, "2026-11-27", force=True)

    sess_chk = TestSession()
    try:
        sig = sess_chk.query(ModelSignal).filter_by(date="2026-11-27", model_name="PF_MB_pa3").first()
        assert sig is not None
        assert sig.telegram_sent_at > old_ts
    finally:
        sess_chk.close()
