# -*- coding: utf-8 -*-
"""
test_cloud_dispatch_coordinator.py — Unit tests for PR3a, PR3b (AC-08, AC-09)
=============================================================================
1. FileLock concurrency & single submission guarantee (AC-08)
2. Durable Intent Reservation & State Migration v1 -> v2 (T3.1, T3.2)
3. Hub Response Validation (T3.3)
4. SUBMIT_UNKNOWN state on Timeout / network uncertainty & Reconcile recovery (AC-09, T3.4)
5. Idempotent reservation with same slot/key, Conflict 409 with different key (T3.2)
"""

import os
import json
import pytest
import time
import requests
from unittest.mock import MagicMock

from src.mlops.pipeline_contracts import CloudDispatchStatus, ReasonCode
from src.mlops.cloud_dispatch import (
    CloudDispatchCoordinator,
    CloudDispatchConflictError,
    CloudDispatchValidationError,
)


@pytest.fixture
def coordinator_env(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir(parents=True)
    state_file = tmp_path / "cloud_job_state.json"
    lock_file = cache_dir / "cloud_dispatch.lock"

    coord = CloudDispatchCoordinator(
        state_file=str(state_file),
        lock_file=str(lock_file),
    )
    return coord, state_file, lock_file


def test_state_migration_from_v1(coordinator_env):
    """T3.1: Migrate an toàn state cũ v1 sang v2, bảo toàn processed_jobs và shards."""
    coord, state_file, _ = coordinator_env

    # Tạo state v1 cũ
    v1_data = {
        "last_job_id": "job_old_1",
        "master_job_id": "master_old",
        "shards": {"job_old_1": "COMPLETED"},
        "status": "COMPLETED",
        "last_dispatched_date": "2026-09-29",
        "processed_jobs": ["job_old_0", "job_old_1"]
    }
    state_file.write_text(json.dumps(v1_data), encoding="utf-8")

    state = coord.load_state()
    assert state.get("schema_version") == 2
    assert state.get("master_job_id") == "master_old"
    assert state.get("processed_jobs") == ["job_old_0", "job_old_1"]
    assert state.get("dispatch_status") == CloudDispatchStatus.COMPLETE.value


def test_legacy_new_champ_from_hub_is_not_live_eligible(coordinator_env):
    coord, state_file, _ = coordinator_env
    state_file.write_text(json.dumps({
        "schema_version": 2,
        "shards": {"legacy-shard": "COMPLETED_NEW_CHAMP"},
        "status": "COMPLETED_NEW_CHAMP",
        "dispatch_status": "COMPLETE",
    }), encoding="utf-8")
    state = coord.load_state()
    assert state["shards"]["legacy-shard"] == "LEGACY_UNVERIFIED"
    assert state["dispatch_status"] == "NEEDS_RECONCILIATION"
    with pytest.raises(CloudDispatchConflictError):
        coord.reserve_intent("new-slot", "new-key")


def test_reserve_intent_success(coordinator_env):
    """T3.2: Đặt chỗ ý định dispatch (RESERVED) thành công khi hệ thống rảnh."""
    coord, state_file, _ = coordinator_env

    intent = coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_123",
        payload={"n_trials": 100}
    )

    assert intent.status == CloudDispatchStatus.RESERVED
    assert intent.slot_key == "2026-10-01_23:00"

    # Kiểm tra state file đã được ghi atomic
    state = coord.load_state()
    assert state.get("dispatch_status") == CloudDispatchStatus.RESERVED.value
    assert state.get("active_intent", {}).get("intent_id") == intent.intent_id


def test_reserve_intent_idempotency(coordinator_env):
    """T3.2 / AC-08: Lặp cùng idempotency_key hoặc slot_key trả về cùng intent hiện tại."""
    coord, state_file, _ = coordinator_env

    intent1 = coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_123"
    )

    # Gọi lại cùng key
    intent2 = coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_123"
    )

    assert intent1.intent_id == intent2.intent_id


def test_reserve_intent_conflict_blocks_different_request(coordinator_env):
    """AC-08: Đang có intent active thì request khác key bị chặn với CloudDispatchConflictError."""
    coord, state_file, _ = coordinator_env

    coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_123"
    )

    with pytest.raises(CloudDispatchConflictError) as exc_info:
        coord.reserve_intent(
            slot_key="2026-10-01_23:00",
            idempotency_key="req_different_456"
        )
    assert "đang active" in str(exc_info.value)


def test_submit_success_transitions_to_pending(coordinator_env):
    """T3.2, T3.3: Submit thành công chuyển state sang PENDING và cập nhật shard map."""
    coord, state_file, _ = coordinator_env

    intent = coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_success"
    )

    fake_hub_response = {
        "master_job_id": "master_20261001_test",
        "job_id": "shard_1",
        "shards": ["shard_1", "shard_2"]
    }

    updated_intent = coord.submit_dispatched_job(
        intent_id=intent.intent_id,
        submit_fn=lambda: fake_hub_response
    )

    assert updated_intent.status == CloudDispatchStatus.PENDING
    assert updated_intent.master_job_id == "master_20261001_test"
    assert "shard_1" in updated_intent.shards
    assert "shard_2" in updated_intent.shards

    # Kiểm tra persistent state
    state = coord.load_state()
    assert state.get("dispatch_status") == CloudDispatchStatus.PENDING.value
    assert state.get("master_job_id") == "master_20261001_test"
    assert len(state.get("shards", {})) == 2


def test_submit_validates_hub_response_rejects_empty_ids(coordinator_env):
    """T3.3 / AC-08: Validate Hub response, cấm shard ID rỗng hoặc rỗng shards list."""
    coord, state_file, _ = coordinator_env

    intent = coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_bad_hub"
    )

    with pytest.raises(CloudDispatchValidationError):
        coord.submit_dispatched_job(
            intent_id=intent.intent_id,
            submit_fn=lambda: {"master_job_id": "master_1", "shards": [""]}  # Shard ID rỗng!
        )

    # Hub có thể đã nhận request trước khi gửi response lỗi: không retry mù.
    state = coord.load_state()
    assert state.get("dispatch_status") == CloudDispatchStatus.SUBMIT_UNKNOWN.value
    with pytest.raises(CloudDispatchConflictError):
        coord.reserve_intent("new-slot", "new-key")


@pytest.mark.parametrize("response", [
    {"master_job_id": 123, "shards": ["shard_1"]},
    {"master_job_id": "master_1", "job_id": "other", "shards": ["shard_1"]},
    {"master_job_id": "master_1", "shards": ["same", "same"]},
])
def test_ambiguous_hub_response_stays_unknown(coordinator_env, response):
    coord, _, _ = coordinator_env
    intent = coord.reserve_intent("slot", "key")
    with pytest.raises(CloudDispatchValidationError):
        coord.submit_dispatched_job(intent.intent_id, lambda: response)
    assert coord.load_state()["dispatch_status"] == CloudDispatchStatus.SUBMIT_UNKNOWN.value


def test_reconcile_crash_left_submittting_and_syncs_intent(coordinator_env):
    coord, _, _ = coordinator_env
    intent = coord.reserve_intent("slot", "key")
    state = coord.load_state()
    state["dispatch_status"] = CloudDispatchStatus.SUBMITTING.value
    state["active_intent"]["status"] = CloudDispatchStatus.SUBMITTING.value
    coord.save_state(state)
    assert coord.reconcile_active_jobs(lambda: {
        "exists": True, "master_job_id": "master", "shards": {"shard_1": "RUNNING"},
    })
    recovered = coord.load_state()
    assert recovered["dispatch_status"] == CloudDispatchStatus.RUNNING.value
    assert recovered["active_intent"]["status"] == CloudDispatchStatus.RUNNING.value
    assert recovered["active_intent"]["master_job_id"] == "master"


def test_submit_timeout_transitions_to_submit_unknown_and_blocks_new_dispatch(coordinator_env):
    """AC-09 / T3.4: Khi submit bị Timeout, chuyển sang SUBMIT_UNKNOWN và chặn dispatch mới."""
    coord, state_file, _ = coordinator_env

    intent = coord.reserve_intent(
        slot_key="2026-10-01_23:00",
        idempotency_key="req_timeout"
    )

    def timeout_submit():
        import requests
        raise requests.exceptions.Timeout("HTTP 408 Gateway Timeout")

    with pytest.raises(requests.exceptions.Timeout):
        coord.submit_dispatched_job(
            intent_id=intent.intent_id,
            submit_fn=timeout_submit
        )

    # Kiểm tra intent và state đã chuyển sang SUBMIT_UNKNOWN
    state = coord.load_state()
    assert state.get("dispatch_status") == CloudDispatchStatus.SUBMIT_UNKNOWN.value
    assert "Timeout" in (state.get("error") or "")

    # Cố gắng dispatch request mới khác key -> PHẢI BỊ CHẶN (Không blind retry!)
    with pytest.raises(CloudDispatchConflictError):
        coord.reserve_intent(
            slot_key="2026-10-01_23:00",
            idempotency_key="req_other"
        )


def test_reconcile_recovers_submit_unknown_state(coordinator_env):
    """AC-09 / T3.4: Reconcile query Hub để phục hồi SUBMIT_UNKNOWN."""
    coord, state_file, _ = coordinator_env

    # Giả lập state đang ở SUBMIT_UNKNOWN
    intent = coord.reserve_intent(slot_key="slot_1", idempotency_key="req_rec")
    try:
        coord.submit_dispatched_job(
            intent_id=intent.intent_id,
            submit_fn=lambda: (_ for _ in ()).throw(TimeoutError("Timeout"))
        )
    except TimeoutError:
        pass

    state = coord.load_state()
    assert state.get("dispatch_status") == CloudDispatchStatus.SUBMIT_UNKNOWN.value

    # Trường hợp 1: Query Hub thấy Job thực sự tồn tại -> Reconcile thành PENDING
    reconciled = coord.reconcile_active_jobs(
        hub_query_fn=lambda: {"exists": True, "master_job_id": "master_found", "shards": {"shard_1": "RUNNING"}}
    )
    assert reconciled is True
    st_recovered = coord.load_state()
    assert st_recovered.get("dispatch_status") in (CloudDispatchStatus.RUNNING.value, CloudDispatchStatus.PENDING.value)
    assert st_recovered.get("master_job_id") == "master_found"


def test_same_intent_can_only_submit_once(coordinator_env):
    coord, _, _ = coordinator_env
    intent = coord.reserve_intent("slot", "same-key")
    calls = []
    coord.submit_dispatched_job(intent.intent_id, lambda: calls.append(1) or {"job_id": "shard_1"})
    with pytest.raises(CloudDispatchConflictError):
        coord.submit_dispatched_job(intent.intent_id, lambda: calls.append(2) or {"job_id": "shard_2"})
    assert calls == [1]


def test_wrong_intent_cannot_submit(coordinator_env):
    coord, _, _ = coordinator_env
    coord.reserve_intent("slot", "key")
    with pytest.raises(CloudDispatchConflictError):
        coord.submit_dispatched_job("wrong-intent", lambda: pytest.fail("Hub must not be called"))


def test_connection_drop_after_submit_remains_unknown(coordinator_env):
    coord, _, _ = coordinator_env
    intent = coord.reserve_intent("slot", "key")
    def lost_connection():
        raise requests.exceptions.ConnectionError("connection reset")
    with pytest.raises(requests.exceptions.ConnectionError):
        coord.submit_dispatched_job(intent.intent_id, lost_connection)
    assert coord.load_state()["dispatch_status"] == CloudDispatchStatus.SUBMIT_UNKNOWN.value


def test_duplicate_hub_shards_rejected(coordinator_env):
    coord, _, _ = coordinator_env
    intent = coord.reserve_intent("slot", "key")
    with pytest.raises(CloudDispatchValidationError):
        coord.submit_dispatched_job(intent.intent_id, lambda: {"shards": ["same", "same"]})


def test_atomic_update_preserves_two_shards(coordinator_env):
    from concurrent.futures import ThreadPoolExecutor

    coord, _, _ = coordinator_env
    coord.save_state({**coord.load_state(), "shards": {"a": "RUNNING", "b": "RUNNING"}})

    def complete(shard):
        def mutate(state):
            state["shards"][shard] = "AUDIT_QUEUED"
        coord.update_state(mutate)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(complete, ("a", "b")))
    assert coord.load_state()["shards"] == {"a": "AUDIT_QUEUED", "b": "AUDIT_QUEUED"}


def test_try_recover_stale_submit_unknown_state(coordinator_env):
    """Self-Healing: Kiểm tra tự giải phóng stale intent bị kẹt ở SUBMIT_UNKNOWN."""
    from datetime import datetime, timedelta
    coord, _, _ = coordinator_env
    old_time = (datetime.now() - timedelta(hours=3)).isoformat()
    state = coord.load_state()
    state["dispatch_status"] = CloudDispatchStatus.SUBMIT_UNKNOWN.value
    state["status"] = "SUBMIT_UNKNOWN"
    state["active_intent"] = {
        "intent_id": "stale_intent_123",
        "created_at": old_time,
        "updated_at": old_time,
        "master_job_id": None,
        "shards": {},
    }
    coord.save_state(state)

    # Chạy recovery
    recovered = coord.try_recover_stale_state()
    assert recovered is True

    new_state = coord.load_state()
    assert new_state["dispatch_status"] == CloudDispatchStatus.COMPLETE.value
    assert new_state["active_intent"] is None


def test_force_reset_lock(coordinator_env):
    """Manual Unlock: Kiểm tra mở khóa cưỡng bức Cloud Train lock."""
    coord, _, _ = coordinator_env
    state = coord.load_state()
    state["dispatch_status"] = CloudDispatchStatus.SUBMIT_UNKNOWN.value
    state["active_intent"] = {"intent_id": "locked_intent"}
    coord.save_state(state)

    result = coord.force_reset_lock(reason="Test Reset")
    assert result["previous_status"] == CloudDispatchStatus.SUBMIT_UNKNOWN.value
    assert result["current_status"] == CloudDispatchStatus.COMPLETE.value

    new_state = coord.load_state()
    assert new_state["dispatch_status"] == CloudDispatchStatus.COMPLETE.value
    assert new_state["active_intent"] is None
