import json
import os
import pickle
from datetime import datetime
from unittest.mock import patch

import joblib
import pytest

from src.mlops.live_publication import LivePublicationRepository
from src.mlops.pipeline_contracts import PromotionState
from src.mlops.promotion_service import (
    PromotionService,
    get_candidate_activation_state,
)


@pytest.fixture
def candidate_bundle(isolated_env):
    candidate_id = "MB_m1_match2_superseded_test"
    staging = isolated_env["staging_dir"]
    with open(os.path.join(staging, f"{candidate_id}_threshold.json"), "w", encoding="utf-8") as f:
        json.dump({"model_name": candidate_id, "thr_pct": 95, "p_abs": 0.05}, f)
    joblib.dump({"weights": [0.1, 0.2], "candidate_id": candidate_id}, os.path.join(staging, f"{candidate_id}.joblib"))
    from src.mlops.promotion_gate import resolve_candidate_bundle
    manifest = resolve_candidate_bundle(staging, candidate_id)
    with open(os.path.join(staging, f"{candidate_id}_audit.json"), "w", encoding="utf-8") as f:
        json.dump({
            "candidate_id": candidate_id,
            "bundle_hash": manifest.bundle_hash,
            "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY",
            "units": "VND",
            "net_pnl": 150000.0,
            "audited": {"pnl": 150000.0, "win_rate": 0.65},
            "sandbox_simulated": {"pnl": 150000.0},
            "as_of": datetime.now().strftime("%Y-%m-%d"),
            "status": "PASS",
            "production_safe": True,
            "created_at": datetime.now().isoformat(),
        }, f)
    return {"cand_id": candidate_id, "bundle_hash": manifest.bundle_hash}


def test_allocator_telegram_uses_atomic_repository_contract(monkeypatch):
    from src.pipeline.notifications import send_allocator_telegram_report

    calls = {}

    class FakeRepository:
        def freeze_day_and_enqueue(self, **kwargs):
            calls["freeze"] = kwargs
            return {"status": "FROZEN_AND_ENQUEUED", "outbox_id": "out_test_1"}

        def mark_outbox_sending(self, outbox_id):
            calls["sending"] = outbox_id
            return True

        def mark_outbox_sent(self, outbox_id):
            calls["sent"] = outbox_id

        def mark_outbox_failed(self, *args, **kwargs):
            calls["failed"] = True

    class FakeAllocator:
        def __init__(self, region):
            self.region = region

        def format_telegram_report(self, result):
            return "allocator test report"

    monkeypatch.setattr("src.mlops.live_publication.LivePublicationRepository", FakeRepository)
    monkeypatch.setattr("src.strategy.a_allocator.A_Allocator", FakeAllocator)
    monkeypatch.setattr("src.notifications.telegram_notifier.send_telegram_alert", lambda message: True)
    monkeypatch.setattr("src.data.database.SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("isolated")))

    assert send_allocator_telegram_report({"date": "1999-01-01"}, "1999-01-01") is True
    assert calls["freeze"]["streams"] == ["a_allocator", "all"]
    assert calls["sending"] == "out_test_1"
    assert calls["sent"] == "out_test_1"
    assert "failed" not in calls


@pytest.mark.parametrize("extension", [".joblib", ".pkl"])
def test_inference_loader_rejects_dict_artifacts(tmp_path, extension):
    from src.pipeline.inference_server import _load_weights_file

    artifact = tmp_path / f"not_a_model{extension}"
    payload = {"feature_names": ["x"], "metadata": "not serialized model"}
    if extension == ".joblib":
        joblib.dump(payload, artifact)
    else:
        artifact.write_bytes(pickle.dumps(payload))

    assert _load_weights_file(str(artifact)) is None


def test_candidate_inference_fails_closed_on_unresolved_manifest(tmp_path, monkeypatch):
    from src.mlops import promotion_gate
    from src.pipeline.inference_server import _resolve_and_load_candidate_weights

    champion = tmp_path / "champion"
    staging = tmp_path / "staging"
    champion.mkdir()
    staging.mkdir()
    # Under the old behavior this dict was wrapped in a synthetic constant predictor.
    joblib.dump({"metadata": "not weights"}, champion / "candidate_a.joblib")

    def broken_resolver(*args, **kwargs):
        raise ValueError("manifest is missing or corrupt")

    monkeypatch.setattr(promotion_gate, "resolve_candidate_bundle", broken_resolver)
    model, path, error = _resolve_and_load_candidate_weights(
        candidate_id="candidate_a",
        bundle_hash="expected_hash",
        champion_dir=str(champion),
        staging_dir=str(staging),
    )
    assert model is None
    assert path is None
    assert error.startswith("BUNDLE_MANIFEST_INVALID:")


def test_candidate_inference_rejects_missing_bundle_hash(tmp_path):
    from src.pipeline.inference_server import _resolve_and_load_candidate_weights

    champion = tmp_path / "champion"
    staging = tmp_path / "staging"
    champion.mkdir()
    staging.mkdir()
    joblib.dump({"metadata": "not weights"}, champion / "candidate_a.joblib")

    model, path, error = _resolve_and_load_candidate_weights(
        candidate_id="candidate_a",
        bundle_hash="",
        champion_dir=str(champion),
        staging_dir=str(staging),
    )
    assert (model, path, error) == (None, None, "MISSING_BUNDLE_HASH")


def test_candidate_inference_rejects_missing_candidate_id(tmp_path):
    from src.pipeline.inference_server import _resolve_and_load_candidate_weights

    champion = tmp_path / "champion"
    staging = tmp_path / "staging"
    champion.mkdir()
    staging.mkdir()
    model, path, error = _resolve_and_load_candidate_weights(
        candidate_id="",
        bundle_hash="expected_hash",
        champion_dir=str(champion),
        staging_dir=str(staging),
    )
    assert (model, path, error) == (None, None, "MISSING_CANDIDATE_ID")


def test_infer_does_not_fallback_to_stale_cache_when_active_weights_unavailable(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from src.pipeline import inference_server

    monkeypatch.setattr(
        "src.pipeline.feature_building.build_inference_features",
        lambda target_date_str=None: (
            __import__("pandas").DataFrame({"x": [1]}),
            "1999-01-01",
            None,
            None,
            None,
            None,
        ),
    )
    monkeypatch.setattr(
        "src.mlops.live_publication.LivePublicationRepository",
        lambda: SimpleNamespace(
            get_active_stream_revision=lambda stream, date: SimpleNamespace(
                bundle_hash="active_hash", model_id="active_candidate"
            )
        ),
    )
    monkeypatch.setattr(
        inference_server,
        "_resolve_and_load_candidate_weights",
        lambda **kwargs: (None, None, "BUNDLE_MANIFEST_INVALID"),
    )
    called = {"inference": False}
    def must_not_run(*args, **kwargs):
        called["inference"] = True
        return {}
    monkeypatch.setattr("src.pipeline.model_inference.run_m1_m2_inference", must_not_run)

    response = asyncio.run(inference_server.run_inference({"stream": "m1_match2"}))
    assert response["error"] == "ACTIVE_REVISION_WEIGHTS_UNAVAILABLE"
    assert response["proba_dict"] == {}
    assert called["inference"] is False


def test_autonomous_queue_does_not_claim_future_retry(tmp_path, monkeypatch):
    from datetime import datetime, timedelta
    from src.mlops import autonomous_queue

    monkeypatch.setattr(autonomous_queue, "QUEUE_FILE", str(tmp_path / "queue.json"))
    monkeypatch.setattr(autonomous_queue, "QUEUE_LOCK_FILE", str(tmp_path / "queue.lock"))
    job_id = "frozen_retry_test"
    due_at = (datetime.now() + timedelta(days=1)).replace(microsecond=0).isoformat()

    entry = autonomous_queue.enqueue_autonomous_job(
        job_id=job_id,
        mode="auto",
        champion_hash="retry_test",
        candidate_ids=["candidate_a"],
        not_before=due_at,
    )
    assert entry["status"] == "QUEUED"
    assert autonomous_queue.pop_next_queued_job() is None

    autonomous_queue.enqueue_autonomous_job(
        job_id=job_id,
        mode="auto",
        not_before=(datetime.now() - timedelta(seconds=1)).isoformat(),
    )
    claimed = autonomous_queue.pop_next_queued_job()
    assert claimed["job_id"] == job_id
    assert claimed["mode"] == "auto"
    assert claimed["candidate_ids"] == ["candidate_a"]


def test_finalize_superseded_replay_never_activates_candidate(
    isolated_env, isolated_db, candidate_bundle, monkeypatch
):
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )
    candidate_id = candidate_bundle["cand_id"]
    prepared = service.prepare_candidate(candidate_id)
    assert prepared.state == PromotionState.STAGED_PENDING_VERIFICATION

    def superseded_commit(self, **kwargs):
        return {
            "status": "SUPERSEDED",
            "outcome": "SUPERSEDED_REPLAY",
            "db_committed": True,
            "active": False,
            "revision_seq": 2,
        }

    monkeypatch.setattr(LivePublicationRepository, "commit_atomic_publication", superseded_commit)
    monkeypatch.setattr("src.mlops.promotion_service.prepare_inference_cache", lambda *_args, **_kwargs: True)
    monkeypatch.setattr("src.mlops.promotion_service.run_post_promote_hook_locked", lambda *_args, **_kwargs: {"status": "DONE"})
    receipt = {
        "candidate_id": candidate_id,
        "bundle_hash": prepared.bundle_hash,
        "run_id": "superseded_replay_test",
        "target_date": "1999-01-01",
        "stream": "m1_match2",
        "status": "SUCCESS_GENERATED",
        "signal_rows": [{
            "date": "1999-01-01",
            "region": "MB",
            "model_name": "m1_match2",
            "predicted_numbers": json.dumps([11, 22]),
            "confidence_score": 0.8,
            "status": "PENDING",
        }],
    }

    result = service.finalize_candidate(candidate_id, receipt=receipt, op=prepared)
    state = get_candidate_activation_state(isolated_env["champion_dir"], candidate_id)
    assert result.state == PromotionState.SUPERSEDED
    assert state["active"] is False
    assert state["pending_verification"] is False


def test_frozen_day_finalize_durably_queues_next_day_with_user_mode(
    isolated_env, isolated_db, candidate_bundle, monkeypatch
):
    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )
    candidate_id = candidate_bundle["cand_id"]
    prepared = service.prepare_candidate(candidate_id)
    captured = {}

    def frozen_commit(self, **kwargs):
        return {
            "status": "VERIFIED_LOCKED_DAY",
            "db_committed": False,
            "active": False,
            "revision_seq": 0,
        }

    def enqueue(**kwargs):
        captured.update(kwargs)
        return {"job_id": kwargs["job_id"], "status": "QUEUED"}

    monkeypatch.setattr(LivePublicationRepository, "commit_atomic_publication", frozen_commit)
    monkeypatch.setattr("src.mlops.promotion_service.prepare_inference_cache", lambda *_args, **_kwargs: True)
    monkeypatch.setattr("src.mlops.promotion_service.run_post_promote_hook_locked", lambda *_args, **_kwargs: {"status": "DONE"})
    monkeypatch.setattr("src.mlops.autonomous_queue.enqueue_autonomous_job", enqueue)
    receipt = {
        "candidate_id": candidate_id,
        "bundle_hash": prepared.bundle_hash,
        "run_id": "frozen_day_test",
        "target_date": "2026-10-04",
        "stream": "m1_match2",
        "promotion_mode": "auto",
        "status": "SUCCESS_GENERATED",
        "signal_rows": [{
            "date": "2026-10-04",
            "region": "MB",
            "model_name": "m1_match2",
            "predicted_numbers": json.dumps([11, 22]),
            "confidence_score": 0.8,
            "status": "PENDING",
        }],
    }

    result = service.finalize_candidate(candidate_id, receipt=receipt, op=prepared)
    state = get_candidate_activation_state(isolated_env["champion_dir"], candidate_id)
    assert result.state == PromotionState.DAY_FROZEN_QUEUED_NEXT_DAY
    assert result.error_message.startswith("DAY_FROZEN_QUEUED_NEXT_DAY:")
    assert captured["candidate_ids"] == [candidate_id]
    assert captured["mode"] == "auto"
    assert captured["not_before"].startswith("2026-10-05")
    assert state["active"] is False
    assert state["pending_verification"] is True


def test_finalize_sidecar_write_failure_after_db_commit_needs_reconciliation(
    isolated_env, isolated_db, candidate_bundle, monkeypatch
):
    from src.mlops import promotion_service

    service = PromotionService(
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
        quarantine_config=isolated_env["quarantine_cfg"],
    )
    candidate_id = candidate_bundle["cand_id"]
    prepared = service.prepare_candidate(candidate_id)
    assert prepared.state == PromotionState.STAGED_PENDING_VERIFICATION
    committed = []
    reloads = []
    real_set = promotion_service.set_candidate_activation_state

    def fail_only_activation(*args, **kwargs):
        if kwargs.get("active") is True:
            return False
        return real_set(*args, **kwargs)

    monkeypatch.setattr(
        LivePublicationRepository, "commit_atomic_publication",
        lambda self, **kwargs: committed.append(kwargs) or {
            "status": "SIGNALS_COMMITTED", "db_committed": True, "active": True,
        },
    )
    monkeypatch.setattr(promotion_service, "set_candidate_activation_state", fail_only_activation)
    monkeypatch.setattr(promotion_service, "prepare_inference_cache", lambda *_a, **_k: True)
    monkeypatch.setattr(
        promotion_service, "run_post_promote_hook_locked",
        lambda *_a, **_k: {"status": "DONE"},
    )
    monkeypatch.setattr(
        "src.mlops.post_promote_hook.notify_inference_server_reload",
        lambda: reloads.append(True),
    )
    receipt = {
        "candidate_id": candidate_id,
        "bundle_hash": prepared.bundle_hash,
        "run_id": "sidecar_failure_test",
        "target_date": "1999-01-01",
        "stream": "m1_match2",
        "status": "SUCCESS_GENERATED",
        "signal_rows": [{
            "date": "1999-01-01",
            "region": "MB",
            "model_name": "m1_match2",
            "predicted_numbers": json.dumps([11, 22]),
            "confidence_score": 0.8,
            "status": "PENDING",
        }],
    }

    result = service.finalize_candidate(candidate_id, receipt=receipt, op=prepared)
    assert len(committed) == 1
    assert result.state == PromotionState.NEEDS_RECONCILIATION
    assert result.error_message == "ACTIVATION_SIDECAR_WRITE_FAILED_AFTER_DB_COMMIT"
    assert reloads == []
    assert get_candidate_activation_state(isolated_env["champion_dir"], candidate_id)["active"] is False
