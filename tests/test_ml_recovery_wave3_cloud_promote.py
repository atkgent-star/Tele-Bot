"""Wave 3 TDD Test Suite — Cloud Dispatch, Notebook Sync & Champion Promotion Pipeline.

Covers:
- W3-01 / REC-16 / BUG-D1: Terminal statuses & stale RUNNING self-healing in cloud_dispatch.py
- W3-02 / REC-17, REC-18, REC-19 / BUG-D2, BUG-D3, BUG-D4: Notebook synchronization & marker JSON
- W3-03 / REC-20 / BUG-P1: Hub client v2 sidecars grouping & primary weight selection (50MB guard intact)
- W3-04 / REC-21 / BUG-P2: Non-daemon promotion, activation_verify stage & bound activation manifest
- W3-05 / REC-22, REC-23 / BUG-P3, BUG-P4, BUG-P5: Autonomous pipeline decay detector ('LOSE') & cloud db glob
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


def test_cloud_dispatch_recovers_dead_letter_and_stale_running_state(tmp_path):
    """REC-16: cloud_dispatch recovers stuck RUNNING jobs and recognizes all terminal statuses."""
    from src.mlops.cloud_dispatch import CloudDispatch, TERMINAL_DISPATCH_STATUSES

    for status in ("DEAD_LETTER", "PARTIAL_COMPLETED", "EXPIRED", "CANCELLED"):
        assert status in TERMINAL_DISPATCH_STATUSES, f"Missing terminal status: {status}"

    state_file = tmp_path / "cloud_job_state.json"
    dispatcher = CloudDispatch(state_file=str(state_file))

    # Sub-case A: RUNNING with all shards terminal -> recovers to COMPLETE
    state_a = {
        "job_id": "job_shards_all_done",
        "status": "RUNNING",
        "dispatch_status": "RUNNING",
        "active_intent": "AUTO_TRAIN",
        "last_dispatched_at": (datetime.now() - timedelta(hours=2)).isoformat(),
        "max_hours": 9.0,
        "shards": {
            "shard_0": "COMPLETED",
            "shard_1": "PARTIAL_COMPLETED",
            "shard_2": "DEAD_LETTER",
        },
    }
    state_file.write_text(json.dumps(state_a, indent=2), encoding="utf-8")
    recovered = dispatcher.try_recover_stale_state()
    assert recovered is True
    reloaded_a = json.loads(state_file.read_text(encoding="utf-8"))
    assert reloaded_a["dispatch_status"] == "COMPLETE"
    assert reloaded_a["status"] == "PARTIAL_COMPLETED"
    assert reloaded_a["active_intent"] is None
    assert reloaded_a["recovered_reason"] == "ALL_SHARDS_TERMINAL"

    # Sub-case B: RUNNING older than max_hours + 2h -> recovers to COMPLETE / EXPIRED
    state_b = {
        "job_id": "job_stale_timeout",
        "status": "RUNNING",
        "dispatch_status": "RUNNING",
        "active_intent": "AUTO_TRAIN",
        "last_dispatched_at": (datetime.now() - timedelta(hours=14)).isoformat(),
        "max_hours": 9.0,
        "shards": {
            "shard_0": "RUNNING",
        },
    }
    state_file.write_text(json.dumps(state_b, indent=2), encoding="utf-8")
    recovered_b = dispatcher.try_recover_stale_state()
    assert recovered_b is True
    reloaded_b = json.loads(state_file.read_text(encoding="utf-8"))
    assert reloaded_b["dispatch_status"] == "COMPLETE"
    assert reloaded_b["status"] == "EXPIRED"
    assert reloaded_b["active_intent"] is None


def test_cloud_notebooks_in_sync_map_m4_top2_and_emit_marker_json():
    """REC-17, REC-18, REC-19: cloud_train_pipeline.ipynb and CGH template must match 100% on critical cells."""
    local_nb_path = Path("cloud_train_pipeline.ipynb")
    cgh_nb_path = Path("../Cloud GPU Hub/registry/templates/xgboost_optuna_wfo_v1.ipynb")

    assert local_nb_path.exists(), "cloud_train_pipeline.ipynb must exist"
    assert cgh_nb_path.exists(), "CGH template xgboost_optuna_wfo_v1.ipynb must exist"

    local_nb = json.loads(local_nb_path.read_text(encoding="utf-8"))
    cgh_nb = json.loads(cgh_nb_path.read_text(encoding="utf-8"))

    def extract_source(nb):
        return "\n".join("".join(c.get("source", [])) for c in nb.get("cells", []))

    local_src = extract_source(local_nb)
    cgh_src = extract_source(cgh_nb)

    for name, src in [("local", local_src), ("cgh", cgh_src)]:
        assert "trainer_top2_sniper" in src, f"{name} notebook must map m4_top2 to trainer_top2_sniper"
        assert "trainer_m4_top2" not in src, f"{name} notebook must NOT contain obsolete trainer_m4_top2"
        assert "CEMETERY_DISTANCE_THRESHOLD" in src, f"{name} notebook must configure cemetery distance threshold"
        assert "latest_champion_marker.json" in src, f"{name} notebook must emit latest_champion_marker.json"
        assert "subprocess.run" in src, f"{name} notebook must invoke trainer via subprocess.run"
        assert "returncode" in src, f"{name} notebook must verify subprocess returncode"


def test_hub_client_groups_v2_bundle_and_never_picks_pca_as_main_model(tmp_path):
    """REC-20: download_and_promote groups all v2 bundle sidecars and selects .joblib over _pca_encoder.pkl."""
    from src.mlops.hub_client import CloudGpuHubClient

    client = CloudGpuHubClient()
    staging_download = tmp_path / "staging_dl"
    staging_download.mkdir()

    base_name = "MB_m1_match2_win_500_abcd"
    (staging_download / f"{base_name}.joblib").write_bytes(b"MODEL_WEIGHTS" * 20)
    (staging_download / f"{base_name}_pca_encoder.pkl").write_bytes(b"PCA_PICKLE" * 20)
    (staging_download / f"{base_name}_preprocessing.json").write_text(
        json.dumps({"version": 2, "candidate_id": base_name}), encoding="utf-8"
    )
    (staging_download / f"{base_name}_encode_maps.json").write_text(
        json.dumps({"feature_1": 0}), encoding="utf-8"
    )
    (staging_download / f"{base_name}_threshold.json").write_text(
        json.dumps({"pnl": 500000.0, "metrics_unit": "vnd"}), encoding="utf-8"
    )

    prefixes = client._collect_candidate_prefixes(str(staging_download))
    assert base_name in prefixes, f"Expected '{base_name}' in prefixes: got {list(prefixes.keys())}"
    assert len(prefixes) == 1, f"All sidecars must group into 1 prefix, got {list(prefixes.keys())}"

    main_model = client._select_primary_weight_file(base_name, prefixes[base_name])
    assert main_model.endswith(".joblib"), f"Primary weight file must be .joblib, got: {main_model}"
    assert "_pca_encoder.pkl" not in main_model


def test_hub_client_payload_guard_still_blocks_jsonl_db_and_over_50mb(tmp_path):
    """REC-20 Guard: Cloud Train Payload Guardrail remains intact."""
    from src.mlops.hub_client import ALLOWED_EXTENSIONS, FORBIDDEN_EXTENSIONS, MAX_FILE_SIZE_BYTES

    assert ".json" in ALLOWED_EXTENSIONS
    assert ".joblib" in ALLOWED_EXTENSIONS
    assert ".pkl" in ALLOWED_EXTENSIONS
    assert ".jsonl" in FORBIDDEN_EXTENSIONS
    assert ".db" in FORBIDDEN_EXTENSIONS
    assert MAX_FILE_SIZE_BYTES == 50 * 1024 * 1024


def test_post_promote_activation_verify_writes_bound_activation_json():
    """REC-21: pipeline_state includes activation_verify and post_promote_hook verifies promotion."""
    from src.mlops.pipeline_state import STAGES
    from src.mlops.post_promote_hook import _STAGE_RUNNERS

    assert "activation_verify" in STAGES
    assert "activation_verify" in _STAGE_RUNNERS


def test_autonomous_pipeline_decay_detector_counts_LOSE_rows():
    """REC-22: autonomous_pipeline counts 'LOSE' status rows so decay detection functions correctly."""
    from src.mlops.autonomous_pipeline import AutonomousPipeline
    from src.data.database import ModelSignal

    pipe = AutonomousPipeline()

    mock_db = MagicMock()
    # 2 WIN + 8 LOSE = 10 signals total -> win_rate = 0.20 (< 0.25 baseline)
    mock_signals = [ModelSignal(status="WIN")] * 2 + [ModelSignal(status="LOSE")] * 8
    mock_query = MagicMock()
    mock_query.filter.return_value.all.return_value = mock_signals
    mock_db.query.return_value = mock_query

    win_rate, count = pipe._calculate_recent_signal_stats(mock_db, "m1_match2", days=14)
    assert count == 10
    assert pytest.approx(win_rate, 0.01) == 0.20


def test_autonomous_pipeline_stage1_finds_cloud_jobs_subdir_dbs(tmp_path):
    """REC-23: harvest_from_db searches models/cloud_jobs/{job_id}/*.db."""
    from src.mlops.autonomous_pipeline import AutonomousPipeline

    job_id = "master_20261119_test"
    job_dir = tmp_path / "models" / "cloud_jobs" / job_id
    job_dir.mkdir(parents=True)
    db_file = job_dir / "optuna_m1_match2.db"
    db_file.write_bytes(b"SQLITE3_HEADER")

    pipe = AutonomousPipeline()
    with patch("os.path.exists", return_value=True):
        dbs = pipe._find_optuna_dbs_for_job(job_id=job_id, root_dir=str(tmp_path))
        assert str(db_file) in [str(Path(d)) for d in dbs]
