"""Isolated contracts for Cloud artifact lifecycle and safe AutoTrain policy."""

import ast
import asyncio
import hashlib
import hmac
import io
import json
import os
import zipfile
import uuid
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest


ENGINE = Path(__file__).resolve().parents[2] / "src" / "dinhso_engine.py"


def _engine_functions(*names, **values):
    tree = ast.parse(ENGINE.read_text(encoding="utf-8"))
    nodes = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            node.decorator_list = []
            nodes.append(node)
    assert len(nodes) == len(names)
    ns = dict(values)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(ENGINE), "exec"), ns)
    return ns


def test_default_cycle_mode_defers_to_policy_resolver():
    tree = ast.parse(ENGINE.read_text(encoding="utf-8"))
    model = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "AutonomousCycleRequest")
    mode_default = model.body[0].value
    assert isinstance(mode_default, ast.Constant) and mode_default.value is None
    endpoint = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "run_autonomous_cycle_endpoint")
    source = ast.unparse(endpoint)
    assert "mode=req.mode" in source
    assert 'req.mode or "auto"' not in source


def test_cloud_status_get_is_read_only_snapshot():
    saved = []
    ns = _engine_functions(
        "_normalize_shard_status", "_compute_aggregate_cloud_status",
        "_cloud_display_status", "get_cloud_status",
        _load_cloud_state=lambda: {
            "shards": {"shard": "ARTIFACT_RETRY"},
            "dispatch_status": "DOWNLOADING",
            "active_intent": {"intent_id": "intent-1"},
            "artifact_status": {"shard": "RETRY"},
            "error": "temporary network error",
        },
        _save_cloud_state=lambda state: saved.append(state),
        _cloud_lifecycle_details=lambda _shards: ({"shard": "NOT_STARTED"}, {}),
        TERMINAL_STATES={"AUDIT_QUEUED", "COMPLETED_NO_CHAMP", "FAILED"},
    )
    result = ns["get_cloud_status"]()
    assert result["status"] == "ARTIFACT_PENDING"
    assert result["dispatch_status"] == "DOWNLOADING"
    assert result["intent_id"] == "intent-1"
    assert saved == []


def test_artifact_worker_retries_failure_then_marks_audit_queued(monkeypatch):
    saved = []
    state = {"shards": {"shard": "ARTIFACT_PENDING"}}
    result = {"path": None}

    def download(_):
        if result["path"] is None:
            raise OSError("temporary ZIP failure")
        return result["path"]

    def update(mutate):
        snapshot = {**state, "shards": dict(state["shards"])}
        if mutate(snapshot) is not False:
            saved.append(snapshot)
            state.update(snapshot)
        return snapshot

    monkeypatch.setitem(sys.modules, "src.mlops.hub_client",
                        SimpleNamespace(download_and_promote=download))
    ns = _engine_functions(
        "_compute_aggregate_cloud_status", "_process_cloud_artifact",
        _update_cloud_state=update,
        TERMINAL_STATES={"AUDIT_QUEUED", "COMPLETED_NO_CHAMP", "FAILED"},
        logger=SimpleNamespace(warning=lambda *a: None),
    )
    ns["_process_cloud_artifact"]("shard")
    assert state["shards"]["shard"] == "ARTIFACT_RETRY"
    assert state["dispatch_status"] == "DOWNLOADING"
    result["path"] = "isolated/artifact"
    ns["_process_cloud_artifact"]("shard")
    assert state["shards"]["shard"] == "AUDIT_QUEUED"
    assert state["dispatch_status"] == "COMPLETE"


def test_processed_marker_write_failure_never_sets_ram(tmp_path, monkeypatch):
    from src.mlops import hub_client
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator

    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(hub_client, "_PROCESSED_JOBS", set())
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))

    def fail_save(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(CloudDispatchCoordinator, "save_state", fail_save)
    with pytest.raises(OSError, match="disk full"):
        hub_client._record_processed_job("job")
    assert not hub_client._is_job_already_processed("job")


def test_processed_outcome_survives_restart_without_redownload(tmp_path, monkeypatch):
    from src.mlops import hub_client

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(hub_client, "ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setattr(hub_client, "_PROCESSED_JOBS", set())

    hub_client._record_processed_job("shard-a", "AUDIT_QUEUED")
    hub_client._record_processed_job("shard-b", "NO_CANDIDATE")
    hub_client._PROCESSED_JOBS.clear()  # process restart
    monkeypatch.setattr(hub_client.requests, "get",
                        lambda *_a, **_k: pytest.fail("must not redownload processed job"))
    assert hub_client.download_and_promote("shard-a") == str(tmp_path / "artifacts" / "shard-a")
    assert hub_client.download_and_promote("shard-b") == ""


def test_artifact_enqueue_failure_keeps_job_retryable(tmp_path, monkeypatch):
    from src.mlops import hub_client

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(hub_client, "ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setattr(hub_client, "_PROCESSED_JOBS", set())

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("candidate.pkl", b"isolated-model-bytes")

    class Response:
        def raise_for_status(self):
            return None

        def iter_content(self, **_kwargs):
            yield archive.getvalue()

    monkeypatch.setattr(hub_client.requests, "get", lambda *_a, **_k: Response())
    monkeypatch.setitem(sys.modules, "src.mlops.candidate_harvester",
                        SimpleNamespace(CandidateHarvester=lambda **_k: SimpleNamespace(
                            harvest_from_all_dbs=lambda **_k: [])))
    monkeypatch.setitem(sys.modules, "src.quality_gate",
                        SimpleNamespace(evaluate_champion_candidate=lambda *_a, **_k:
                                        SimpleNamespace(passed=False, reason="isolated")))
    monkeypatch.setitem(sys.modules, "src.mlops.pipeline_state",
                        SimpleNamespace(resolve_auto_promote_policy=lambda: "review"))
    monkeypatch.setitem(sys.modules, "src.strategy.swarm_subchampion_extractor",
                        SimpleNamespace(SwarmSubchampionExtractor=lambda: SimpleNamespace(
                            extract_and_save=lambda: {"total_agents": 0})))
    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_pipeline",
                        SimpleNamespace(autonomous_orchestrator=object()))

    def fail_enqueue(**_kwargs):
        raise OSError("queue unavailable")

    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_queue",
                        SimpleNamespace(enqueue_autonomous_job=fail_enqueue))
    with pytest.raises(OSError, match="queue unavailable"):
        hub_client.download_and_promote("shard-a")
    assert (tmp_path / "models_staging" / "candidate.pkl").exists()
    assert not hub_client._is_job_already_processed("shard-a")


@pytest.mark.parametrize("member", [
    "../outside.pkl", "/absolute.pkl", "C:/windows/model.pkl",
    "nested/../../outside.pkl", "nested\\..\\outside.pkl",
])
def test_artifact_zip_rejects_escape_before_writing(tmp_path, member):
    from src.mlops.hub_client import _extract_verified_artifact
    archive = tmp_path / "artifact.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("safe.pkl", b"safe")
        zf.writestr(member, b"escape")
    with zipfile.ZipFile(archive) as zf:
        with pytest.raises(ValueError):
            _extract_verified_artifact(zf, tmp_path / "unpacked")
    assert not (tmp_path / "unpacked" / "safe.pkl").exists()
    assert not (tmp_path / "outside.pkl").exists()


def test_artifact_without_job_db_never_harvests_global_dbs(tmp_path, monkeypatch):
    from src.mlops import hub_client
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(hub_client, "ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setattr(hub_client, "_PROCESSED_JOBS", set())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("candidate.pkl", b"model")

    class Response:
        def raise_for_status(self):
            return None

        def iter_content(self, **_kwargs):
            yield archive.getvalue()

    monkeypatch.setattr(hub_client.requests, "get", lambda *_a, **_k: Response())
    monkeypatch.setitem(sys.modules, "src.mlops.candidate_harvester",
                        SimpleNamespace(CandidateHarvester=lambda **_k: SimpleNamespace(
                            harvest_from_all_dbs=lambda **_k: pytest.fail("global DB harvest forbidden"))))
    monkeypatch.setitem(sys.modules, "src.quality_gate",
                        SimpleNamespace(evaluate_champion_candidate=lambda *_a, **_k:
                                        SimpleNamespace(passed=False, reason="isolated")))
    monkeypatch.setitem(sys.modules, "src.strategy.swarm_subchampion_extractor",
                        SimpleNamespace(SwarmSubchampionExtractor=lambda: SimpleNamespace(
                            extract_and_save=lambda: {"total_agents": 0})))
    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_queue",
                        SimpleNamespace(enqueue_autonomous_job=lambda **_k: None))
    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_pipeline",
                        SimpleNamespace(autonomous_orchestrator=SimpleNamespace(
                            run_autonomous_cycle=lambda **_k: None)))
    hub_client.download_and_promote("shard-a")
    assert hub_client._is_job_already_processed("shard-a")


def test_artifact_harvest_failure_remains_unprocessed(tmp_path, monkeypatch):
    from src.mlops import hub_client
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(hub_client, "ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setattr(hub_client, "_PROCESSED_JOBS", set())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("optuna_job.db", b"isolated-db")

    class Response:
        def raise_for_status(self):
            return None

        def iter_content(self, **_kwargs):
            yield archive.getvalue()

    monkeypatch.setattr(hub_client.requests, "get", lambda *_a, **_k: Response())
    monkeypatch.setitem(sys.modules, "src.mlops.candidate_harvester",
                        SimpleNamespace(CandidateHarvester=lambda **_k: SimpleNamespace(
                            harvest_from_job_dbs=lambda *_a, **_k:
                            (_ for _ in ()).throw(RuntimeError("harvest failed")))))
    monkeypatch.setitem(sys.modules, "src.quality_gate",
                        SimpleNamespace(evaluate_champion_candidate=lambda *_a, **_k:
                                        SimpleNamespace(passed=False, reason="isolated")))
    monkeypatch.setitem(sys.modules, "src.strategy.swarm_subchampion_extractor",
                        SimpleNamespace(SwarmSubchampionExtractor=lambda: SimpleNamespace(
                            extract_and_save=lambda: {"total_agents": 0})))
    with pytest.raises(RuntimeError, match="harvest failed"):
        hub_client.download_and_promote("shard-a")
    assert not hub_client._is_job_already_processed("shard-a")


def test_staging_collision_never_overwrites_other_shard(tmp_path):
    from src.mlops.hub_client import _copy_candidate_staging_file
    source = tmp_path / "new.pkl"
    target = tmp_path / "candidate.pkl"
    source.write_bytes(b"new-shard")
    target.write_bytes(b"existing-shard")
    with pytest.raises(ValueError, match="collision"):
        _copy_candidate_staging_file(source, target, tmp_path / "staging.lock")
    assert target.read_bytes() == b"existing-shard"
    source.write_bytes(b"existing-shard")
    _copy_candidate_staging_file(source, target, tmp_path / "staging.lock")
    assert target.read_bytes() == b"existing-shard"


def test_cloud_harvester_weights_must_come_from_own_artifact(tmp_path, monkeypatch):
    from src.mlops.candidate_harvester import CandidateHarvester
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "candidate.pkl").write_bytes(b"unrelated-old-weight")
    own = tmp_path / "own_artifact"
    own.mkdir()
    harvester = CandidateHarvester(
        staging_dir=str(tmp_path / "job_staging"), weight_source_dir=str(own)
    )
    assert harvester._find_weights_file("candidate", "genehash") is None
    (own / "candidate.pkl").write_bytes(b"own-weight")
    assert harvester._find_weights_file("candidate", "genehash") == str(own / "candidate.pkl")


def test_db_only_cloud_harvested_candidate_is_queued(tmp_path, monkeypatch):
    from src.mlops import hub_client
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    monkeypatch.setattr(hub_client, "ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setattr(hub_client, "_PROCESSED_JOBS", set())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("optuna_job.db", b"isolated-db")

    class Response:
        def raise_for_status(self):
            return None

        def iter_content(self, **_kwargs):
            yield archive.getvalue()

    monkeypatch.setattr(hub_client.requests, "get", lambda *_a, **_k: Response())
    captured = []

    def make_harvester(**kwargs):
        staging = Path(kwargs["staging_dir"])
        def harvest(*_a, **_k):
            staging.mkdir(parents=True, exist_ok=True)
            (staging / "candidate.pkl").write_bytes(b"own-weight")
            threshold = staging / "candidate_threshold.json"
            threshold.write_text('{"candidate_id":"candidate"}', encoding="utf-8")
            return [str(threshold)]
        return SimpleNamespace(harvest_from_job_dbs=harvest)

    monkeypatch.setitem(sys.modules, "src.mlops.candidate_harvester",
                        SimpleNamespace(CandidateHarvester=make_harvester))
    monkeypatch.setitem(sys.modules, "src.quality_gate",
                        SimpleNamespace(evaluate_champion_candidate=lambda *_a, **_k:
                                        SimpleNamespace(passed=True, reason="isolated")))
    monkeypatch.setitem(sys.modules, "src.strategy.swarm_subchampion_extractor",
                        SimpleNamespace(SwarmSubchampionExtractor=lambda: SimpleNamespace(
                            extract_and_save=lambda: {"total_agents": 0})))
    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_queue",
                        SimpleNamespace(enqueue_autonomous_job=lambda **kw: captured.append(kw)))
    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_pipeline",
                        SimpleNamespace(autonomous_orchestrator=SimpleNamespace(
                            run_autonomous_cycle=lambda **_k: None)))
    monkeypatch.setattr(hub_client.threading, "Thread",
                        lambda **_k: SimpleNamespace(start=lambda: None))
    hub_client.download_and_promote("shard-a")
    assert captured[0]["candidate_ids"] == ["candidate"]
    assert (tmp_path / "models_staging" / "candidate.pkl").read_bytes() == b"own-weight"


@pytest.mark.parametrize("holdout_entry", [False, True])
def test_live_best_model_never_loads_pending_candidate(tmp_path, monkeypatch, holdout_entry):
    from src.pipeline import model_inference
    monkeypatch.chdir(tmp_path)
    champion_dir = tmp_path / "models_champion"
    champion_dir.mkdir()
    model_path = champion_dir / "MB_m1_match2_win_100_test.json"
    model_path.write_text("{}", encoding="utf-8")
    (champion_dir / "MB_m1_match2_win_100_test_audit.json").write_text(json.dumps({
        "candidate_id": "MB_m1_match2_win_100_test",
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "production_safe": True,
        "status": "PASS",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "audited": {"pnl": 100},
    }), encoding="utf-8")
    (champion_dir / "MB_m1_match2_win_100_test_activation.json").write_text(json.dumps({
        "candidate_id": "MB_m1_match2_win_100_test",
        "active": False,
        "pending_verification": True,
        "bundle_hash": "pending-hash",
    }), encoding="utf-8")
    if holdout_entry:
        cache = tmp_path / "cache"
        cache.mkdir()
        (cache / "holdout_results.json").write_text(json.dumps({
            "champions": [{"name": model_path.name, "pnl": 100}],
        }), encoding="utf-8")
    loaded = []
    monkeypatch.setattr(model_inference.xgb, "Booster",
                        lambda: SimpleNamespace(load_model=lambda *_a: loaded.append(True)))
    assert model_inference.load_best_model("m1_match2", min_pnl=0) is None
    assert loaded == []


@pytest.mark.parametrize("extension", [".json", ".pkl", ".joblib"])
def test_audit_gate_accepts_active_sidecar_for_supported_model_extension(tmp_path, extension):
    from src.mlops.model_registry import is_model_audit_safe
    candidate_id = "MB_m1_match2_win_100_test"
    model_path = tmp_path / f"{candidate_id}{extension}"
    model_path.write_bytes(b"isolated-weights")
    (tmp_path / f"{candidate_id}_audit.json").write_text(json.dumps({
        "candidate_id": candidate_id,
        "bundle_hash": "valid-hash",
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "production_safe": True,
        "status": "PASS",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "audited": {"pnl": 100},
    }), encoding="utf-8")
    (tmp_path / f"{candidate_id}_activation.json").write_text(json.dumps({
        "candidate_id": candidate_id,
        "active": True,
        "pending_verification": False,
        "bundle_hash": "valid-hash",
    }), encoding="utf-8")
    assert is_model_audit_safe(str(model_path), stream="m1_match2")


@pytest.mark.parametrize("audit_hash", [None, "wrong-hash"])
def test_live_audit_gate_rejects_missing_or_mismatched_activation_hash(tmp_path, audit_hash):
    from src.mlops.model_registry import is_model_audit_safe
    candidate_id = "MB_m1_match2_win_100_test"
    model_path = tmp_path / f"{candidate_id}.json"
    model_path.write_text("{}", encoding="utf-8")
    audit = {
        "candidate_id": candidate_id,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "production_safe": True,
        "status": "PASS",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "audited": {"pnl": 100},
    }
    if audit_hash is not None:
        audit["bundle_hash"] = audit_hash
    (tmp_path / f"{candidate_id}_audit.json").write_text(json.dumps(audit), encoding="utf-8")
    (tmp_path / f"{candidate_id}_activation.json").write_text(json.dumps({
        "candidate_id": candidate_id,
        "active": True,
        "pending_verification": False,
        "bundle_hash": "valid-hash",
    }), encoding="utf-8")
    assert not is_model_audit_safe(str(model_path), stream="m1_match2")


def test_five_cloud_shards_get_distinct_audit_run_ids():
    from src.mlops.hub_client import _cloud_audit_run_id

    common = "job_20261004_170041_xgboost_optuna_wfo_v1_"
    run_ids = {_cloud_audit_run_id(common + f"shard{i}") for i in range(1, 6)}
    assert len(run_ids) == 5
    assert all(run_id.startswith("cloud_job_20261004_170041") for run_id in run_ids)
    with pytest.raises(ValueError):
        _cloud_audit_run_id("../escape")


def test_cloud_job_uses_dispatch_time_mode_not_current_toggle(tmp_path, monkeypatch):
    from src.mlops import hub_client
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator

    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(tmp_path / "state.json"))
    coord = CloudDispatchCoordinator(state_file=str(tmp_path / "state.json"))
    state = coord.load_state()
    state["active_intent"] = {
        "shards": {"job-1": "PENDING"},
        "payload": {"promotion_mode": "auto"},
    }
    coord.save_state(state)
    assert hub_client._resolve_cloud_job_mode("job-1") == "auto"
    assert hub_client._resolve_cloud_job_mode("different-job") == "review"
    state["active_intent"]["payload"].pop("promotion_mode")
    coord.save_state(state)
    assert hub_client._resolve_cloud_job_mode("job-1") == "review"


def test_manual_push_same_key_returns_existing_job_without_resubmit(tmp_path, monkeypatch):
    from fastapi.responses import JSONResponse

    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))
    calls = []
    def submit(**_kwargs):
        calls.append(1)
        return {"job_id": "shard-a", "shards": ["shard-a"]}
    monkeypatch.setitem(sys.modules, "src.mlops.hub_client",
                        SimpleNamespace(submit_ml_job=submit))
    ns = _engine_functions(
        "trigger_cloud_train",
        CloudTrainRequest=object, BackgroundTasks=object,
        CLOUD_STATE_FILE=str(tmp_path / "state.json"),
        JSONResponse=JSONResponse, uuid=uuid, datetime=datetime,
        logger=SimpleNamespace(info=lambda *a: None, warning=lambda *a: None,
                               error=lambda *a: None),
    )
    request = SimpleNamespace(
        idempotency_key="manual-key", n_trials=10, timeout_seconds=3600,
        selected_models=["m1_match2"], promotion_mode="review",
        model_dump=lambda: {"n_trials": 10},
    )
    first = ns["trigger_cloud_train"](request, None)
    second = ns["trigger_cloud_train"](request, None)
    assert first.status_code == second.status_code == 202
    assert calls == [1]
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    state = CloudDispatchCoordinator(state_file=str(tmp_path / "state.json")).load_state()
    assert state["active_intent"]["payload"]["promotion_mode"] == "review"


def test_poller_merges_hub_result_without_erasing_other_shard(monkeypatch):
    import copy
    import threading

    state = {"shards": {"a": "RUNNING", "b": "RUNNING"}, "dispatch_status": "RUNNING"}
    processed = threading.Event()
    def query(*_args, **_kwargs):
        # Another artifact worker finishes shard b while Hub query for a is in flight.
        state["shards"]["b"] = "AUDIT_QUEUED"
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: {"status": "COMPLETED"})
    monkeypatch.setitem(sys.modules, "src.mlops.hub_client",
                        SimpleNamespace(HUB_URL="isolated://hub", API_KEY="test"))
    monkeypatch.setitem(sys.modules, "requests", SimpleNamespace(get=query))

    def update(mutate):
        mutate(state)
        return state

    ns = _engine_functions(
        "_compute_aggregate_cloud_status", "cloud_polling_job",
        _load_cloud_state=lambda: copy.deepcopy(state),
        _update_cloud_state=update,
        _process_cloud_artifact=lambda _sid: processed.set(),
        TERMINAL_STATES={"AUDIT_QUEUED", "COMPLETED_NO_CHAMP", "FAILED"},
        logger=SimpleNamespace(info=lambda *a: None, warning=lambda *a: None),
    )
    ns["cloud_polling_job"]()
    assert processed.wait(2)
    assert state["shards"] == {"a": "ARTIFACT_PENDING", "b": "AUDIT_QUEUED"}


def test_cloud_status_uses_queue_and_matching_report_before_promotion_label(tmp_path, monkeypatch):
    from src.mlops import autonomous_queue, hub_client

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(autonomous_queue, "QUEUE_FILE", str(tmp_path / "queue.json"))
    monkeypatch.setattr(autonomous_queue, "QUEUE_LOCK_FILE", str(tmp_path / "queue.lock"))
    shard = "job_same_prefix_shard1"
    (tmp_path / "queue.json").write_text(
        json.dumps([{"job_id": shard, "status": "DONE"}]), encoding="utf-8"
    )
    run_id = hub_client._cloud_audit_run_id(shard)
    reports = tmp_path / "docs" / "reports"
    reports.mkdir(parents=True)
    champion_dir = tmp_path / "models_champion"
    champion_dir.mkdir()
    candidate_id = "MB_m1_match2_win_100_test"
    bundle_hash = "verified-bundle-hash"
    activation = champion_dir / f"{candidate_id}_activation.json"
    activation.write_text(json.dumps({
        "candidate_id": candidate_id, "bundle_hash": bundle_hash,
        "active": True, "pending_verification": False,
    }), encoding="utf-8")
    report_path = reports / f"autonomous_cycle_{run_id}.json"
    report_path.write_text(json.dumps({
        "job_id": shard, "run_id": run_id, "status": "COMPLETED",
        "details": {
            "promotion_status": "AUTO_PROMOTED", "live_inference": "EXECUTED",
            "activated_candidates": [{"candidate_id": candidate_id, "bundle_hash": bundle_hash}],
        },
    }), encoding="utf-8")
    ns = _engine_functions(
        "_compute_aggregate_cloud_status", "_cloud_display_status", "_cloud_lifecycle_details",
        os=os, json=json, logger=SimpleNamespace(warning=lambda *a: None),
        TERMINAL_STATES={"AUDIT_QUEUED", "COMPLETED_NO_CHAMP", "FAILED"},
    )
    shards = {shard: "AUDIT_QUEUED"}
    audit, promotion = ns["_cloud_lifecycle_details"](shards)
    assert audit[shard] == "DONE"
    assert promotion[shard] == "AUTO_PROMOTED"
    assert ns["_cloud_display_status"](shards, audit, promotion) == "AUDIT_COMPLETED"

    activation.write_text(json.dumps({
        "candidate_id": candidate_id, "bundle_hash": bundle_hash,
        "active": False, "pending_verification": True,
    }), encoding="utf-8")
    _, promotion = ns["_cloud_lifecycle_details"](shards)
    assert promotion[shard] == "UNVERIFIED"

    report_path.write_text(json.dumps({
        "job_id": "different-job", "run_id": run_id, "status": "COMPLETED",
        "details": {"promotion_status": "AUTO_PROMOTED", "live_inference": "EXECUTED"},
    }), encoding="utf-8")
    _, promotion = ns["_cloud_lifecycle_details"](shards)
    assert shard not in promotion


def test_backend_schedules_durable_audit_queue_worker(monkeypatch):
    source = ENGINE.read_text(encoding="utf-8")
    assert "id='autonomous_queue_drain'" in source
    assert "max_instances=1" in source
    called = []
    monkeypatch.setitem(sys.modules, "src.mlops.autonomous_queue",
                        SimpleNamespace(run_autonomous_queue_worker=lambda: called.append(1) or 1))
    ns = _engine_functions(
        "autonomous_queue_drain_job",
        logger=SimpleNamespace(exception=lambda *a: None),
    )
    assert ns["autonomous_queue_drain_job"]() == 1
    assert called == [1]


def test_webhook_hub_promoted_hint_cannot_publish_champion(monkeypatch):
    from fastapi import HTTPException

    secret = "isolated-secret"
    payload = b'{"job_id":"shard","status":"COMPLETED","promoted":true}'
    signature = "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    saved = []
    state = {"shards": {"shard": "RUNNING"}}
    def atomic_update(mutate):
        if mutate(state) is not False:
            saved.append(dict(state))
    monkeypatch.setitem(sys.modules, "src.mlops.hub_client",
                        SimpleNamespace(WEBHOOK_SECRET=secret))
    logger = SimpleNamespace(info=lambda *a: None, warning=lambda *a: None,
                             error=lambda *a: None)
    ns = _engine_functions(
        "_compute_aggregate_cloud_status", "training_callback",
        Request=object, HTTPException=HTTPException, hmac=hmac, hashlib=hashlib,
        logger=logger,
        _update_cloud_state=atomic_update,
        TERMINAL_STATES={"AUDIT_QUEUED", "COMPLETED_NO_CHAMP", "FAILED"},
    )

    class RequestStub:
        headers = {"X-Hub-Signature-256": signature}

        async def body(self):
            return payload

    assert asyncio.run(ns["training_callback"](RequestStub())) == {"status": "ok"}
    assert saved[0]["shards"]["shard"] == "ARTIFACT_PENDING"
    assert saved[0]["dispatch_status"] == "DOWNLOADING"
    assert "COMPLETED_NEW_CHAMP" not in str(saved[0])
