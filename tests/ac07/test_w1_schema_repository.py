# -*- coding: utf-8 -*-
"""
tests/ac07/test_w1_schema_repository.py — Test suite for W1 Schema & Atomic Publication Repository.
===================================================================================================
Kiểm thử các invariant:
- I02: Single Source of Publication Truth
- I03: Monotonic Revision History
- I07: Freeze-Before-Transport
- I09: Failure-Induced Poisoning Isolation
- I10: Immutable Post-Lock Integrity
"""

import concurrent.futures
import json
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.data.database import (
    Base,
    LiveSignalCommit,
    LiveStreamRevision,
    SignalDayFreeze,
    TelegramDeliveryOutbox,
    ModelSignal,
)
from src.mlops.live_publication import (
    LivePublicationRepository,
    PublicationFreezeConflictError,
    PublicationIntegrityError,
)
from src.scripts.migrate_ac07_publication import check_schema


def _t01_process_worker(db_path: str, idemp_key: str, out_queue):
    import json
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from src.mlops.live_publication import LivePublicationRepository

    eng = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 30.0})
    sm = sessionmaker(bind=eng)
    repo = LivePublicationRepository(session_factory=sm)
    signal_rows = [
        {
            "date": "2026-10-04",
            "region": "MB",
            "model_name": "m1_match2",
            "predicted_numbers": json.dumps(["11", "22"]),
            "confidence_score": 0.85,
            "status": "PENDING",
        }
    ]
    try:
        res = repo.commit_atomic_publication(
            stream="m1_match2",
            date="2026-10-04",
            model_id="MB_m1_match2_champion",
            bundle_hash="hash_concurrent_001",
            signal_rows=signal_rows,
            idempotency_key=idemp_key,
        )
        out_queue.put({"success": True, "result": res})
    except Exception as e:
        out_queue.put({"success": False, "error": str(e)})


def test_t01_two_process_concurrency_same_idempotency_key(isolated_db):
    """
    T01 / I02: Hai TIẾN TRÌNH ĐỘC LẬP (OS Processes) cùng publish một idempotency key.
    Chỉ một commit thật sự được tạo, cả hai tiến trình nhận kết quả nhất quán.
    """
    import multiprocessing
    idemp_key = "idemp_t01_concurrency_key"
    db_path = isolated_db["db_path"]

    ctx = multiprocessing.get_context("spawn")
    q1 = ctx.Queue()
    q2 = ctx.Queue()

    p1 = ctx.Process(target=_t01_process_worker, args=(db_path, idemp_key, q1))
    p2 = ctx.Process(target=_t01_process_worker, args=(db_path, idemp_key, q2))

    p1.start()
    p2.start()

    r1 = q1.get(timeout=30)
    r2 = q2.get(timeout=30)

    p1.join(timeout=10)
    p2.join(timeout=10)

    assert r1["success"] is True, f"Worker 1 failed: {r1.get('error')}"
    assert r2["success"] is True, f"Worker 2 failed: {r2.get('error')}"

    res1 = r1["result"]
    res2 = r2["result"]

    # Cả hai đều báo commit thành công
    assert res1["db_committed"] is True
    assert res2["db_committed"] is True

    # Cùng commit_id và cùng revision_seq
    assert res1["commit_id"] == res2["commit_id"]
    assert res1["revision_seq"] == res2["revision_seq"] == 1

    # Một cái là COMMITTED, một cái là IDEMPOTENT_REPLAY (hoặc cả 2 đồng nhất)
    outcomes = {res1.get("outcome"), res2.get("outcome")}
    assert "COMMITTED" in outcomes

    # Kiểm tra DB chỉ có 1 commit duy nhất
    session = isolated_db["sessionmaker"]()
    try:
        commits = session.query(LiveSignalCommit).filter_by(idempotency_key=idemp_key).all()
        assert len(commits) == 1
        revs = session.query(LiveStreamRevision).filter_by(stream="m1_match2", date="2026-10-04").all()
        assert len(revs) == 1
    finally:
        session.close()


def test_t02_a_b_retry_a_superseded(isolated_db):
    """
    T02 / I08: Publish A -> Publish B -> Retry A.
    Retry A phải giữ nguyên trạng thái của B (superseded result, không đưa Live quay lại A).
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])

    # 1. Publish A
    res_a = repo.commit_atomic_publication(
        stream="m1_match2",
        date="2026-10-05",
        model_id="cand_A",
        bundle_hash="hash_A",
        signal_rows=[
            {
                "date": "2026-10-05",
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps(["11"]),
                "confidence_score": 0.8,
                "status": "PENDING",
            }
        ],
        idempotency_key="idemp_key_A",
    )
    assert res_a["revision_seq"] == 1
    assert res_a["active"] is True

    # 2. Publish B
    res_b = repo.commit_atomic_publication(
        stream="m1_match2",
        date="2026-10-05",
        model_id="cand_B",
        bundle_hash="hash_B",
        signal_rows=[
            {
                "date": "2026-10-05",
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps(["22"]),
                "confidence_score": 0.9,
                "status": "PENDING",
            }
        ],
        idempotency_key="idemp_key_B",
    )
    assert res_b["revision_seq"] == 2
    assert res_b["active"] is True

    # 3. Retry A
    retry_a = repo.commit_atomic_publication(
        stream="m1_match2",
        date="2026-10-05",
        model_id="cand_A",
        bundle_hash="hash_A",
        signal_rows=[
            {
                "date": "2026-10-05",
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps(["11"]),
                "confidence_score": 0.8,
                "status": "PENDING",
            }
        ],
        idempotency_key="idemp_key_A",
    )

    # Retry A phải trả về SUPERSEDED và active=False
    assert retry_a["status"] == "SUPERSEDED"
    assert retry_a["outcome"] == "SUPERSEDED_REPLAY"
    assert retry_a["active"] is False
    assert retry_a["revision_seq"] == 2
    assert retry_a["active_commit_id"] == res_b["commit_id"]

    # 4. Kiểm tra Database: Con trỏ LiveStreamRevision VẪN LÀ B!
    session = isolated_db["sessionmaker"]()
    try:
        rev = session.query(LiveStreamRevision).filter_by(stream="m1_match2", date="2026-10-05").first()
        assert rev is not None
        assert rev.active_commit_id == res_b["commit_id"]
        assert rev.model_id == "cand_B"
        assert rev.bundle_hash == "hash_B"
        assert rev.revision_seq == 2

        # ModelSignal vẫn giữ nguyên tín hiệu của B (['22']), không quay lại A!
        sig = session.query(ModelSignal).filter_by(date="2026-10-05", model_name="m1_match2").first()
        assert sig is not None
        assert json.loads(sig.predicted_numbers) == ["22"]
    finally:
        session.close()


def test_t03_day_freeze_prevents_overwrite(isolated_db):
    """T03 / I10: Khi một ngày đã bị freeze, cấm tuyệt đối mọi commit đè lên."""
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])

    # Đóng băng ngày 2026-10-04 cho stream m1_match2
    repo.freeze_stream_day(
        stream="m1_match2",
        date="2026-10-04",
        commit_id="cmt_initial_001",
        payload_snapshot={"numbers": ["99", "88"]},
        frozen_by="TELEGRAM_OUTBOX",
    )

    assert repo.is_day_frozen(stream="m1_match2", date="2026-10-04") is True

    # Cố gắng commit đè phải bị từ chối và raise PublicationFreezeConflictError
    with pytest.raises(PublicationFreezeConflictError):
        repo.commit_atomic_publication(
            stream="m1_match2",
            date="2026-10-04",
            model_id="MB_m1_match2_new",
            bundle_hash="hash_new_999",
            signal_rows=[
                {
                    "date": "2026-10-04",
                    "region": "MB",
                    "model_name": "m1_match2",
                    "predicted_numbers": json.dumps(["00"]),
                    "confidence_score": 0.9,
                    "status": "PENDING",
                }
            ],
        )


def test_t04_freeze_snapshot_immutability(isolated_db):
    """T04 / I07: Snapshot được lưu bất biến và không bị ghi đè khi gọi freeze lần 2."""
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])

    frz1 = repo.freeze_stream_day(
        stream="m2_combo2",
        date="2026-10-05",
        commit_id="cmt_cb2_111",
        payload_snapshot={"pairs": ["12-34", "56-78"]},
    )

    frz2 = repo.freeze_stream_day(
        stream="m2_combo2",
        date="2026-10-05",
        commit_id="cmt_cb2_222_IGNORED",
        payload_snapshot={"pairs": ["00-01"]},
    )

    assert frz1.commit_id == frz2.commit_id == "cmt_cb2_111"
    snap = json.loads(frz2.payload_snapshot)
    assert snap == {"pairs": ["12-34", "56-78"]}


def test_t05_same_key_different_payload_conflict(isolated_db):
    """T05 / I04: Cùng idempotency key nhưng khác payload hash phải báo lỗi xung đột."""
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    idemp_key = "idemp_conflict_key_001"

    # Lần 1: Payload A
    repo.commit_atomic_publication(
        stream="m1_match2",
        date="2026-10-06",
        model_id="model_v1",
        bundle_hash="hash_v1",
        signal_rows=[
            {"date": "2026-10-06", "region": "MB", "model_name": "m1_match2", "predicted_numbers": "['10']", "confidence_score": 0.7, "status": "PENDING"}
        ],
        idempotency_key=idemp_key,
    )

    # Lần 2: Cùng key nhưng payload khác (['99']) -> IDEMPOTENCY_PAYLOAD_CONFLICT
    with pytest.raises(PublicationIntegrityError) as exc_info:
        repo.commit_atomic_publication(
            stream="m1_match2",
            date="2026-10-06",
            model_id="model_v1",
            bundle_hash="hash_v1",
            signal_rows=[
                {"date": "2026-10-06", "region": "MB", "model_name": "m1_match2", "predicted_numbers": "['99']", "confidence_score": 0.7, "status": "PENDING"}
            ],
            idempotency_key=idemp_key,
        )
    assert "IDEMPOTENCY_PAYLOAD_CONFLICT" in str(exc_info.value)


def test_t06_expected_revision_stale_cas_conflict(isolated_db):
    """T06 / CAS Guard: Khi expected_revision không khớp với revision hiện hành, raise lỗi xung đột."""
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])

    # Tạo revision 1
    repo.commit_atomic_publication(
        stream="m1_top2",
        date="2026-10-07",
        model_id="model_top2_v1",
        bundle_hash="hash_v1",
        signal_rows=[
            {"date": "2026-10-07", "region": "MB", "model_name": "m1_top2", "predicted_numbers": "['11']", "confidence_score": 0.6, "status": "PENDING"}
        ],
    )

    # Commit tiếp theo yêu cầu expected_revision=0 (nhưng hiện tại là 1) -> Conflict!
    with pytest.raises(PublicationIntegrityError) as exc_info:
        repo.commit_atomic_publication(
            stream="m1_top2",
            date="2026-10-07",
            model_id="model_top2_v2",
            bundle_hash="hash_v2",
            signal_rows=[
                {"date": "2026-10-07", "region": "MB", "model_name": "m1_top2", "predicted_numbers": "['22']", "confidence_score": 0.8, "status": "PENDING"}
            ],
            expected_revision=0,
        )
    assert "REVISION_CONFLICT" in str(exc_info.value)


def test_t07_monotonic_revision_sequence(isolated_db):
    """T07 / I03: revision_seq tự động tăng đơn điệu khi commit mới được áp dụng."""
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])

    # Commit 1
    res1 = repo.commit_atomic_publication(
        stream="m1_top2",
        date="2026-10-08",
        model_id="m1_top2_v1",
        bundle_hash="hash_v1",
        signal_rows=[
            {"date": "2026-10-08", "region": "MB", "model_name": "m1_top2", "predicted_numbers": "['11']", "confidence_score": 0.5, "status": "PENDING"}
        ],
    )
    assert res1["revision_seq"] == 1

    # Commit 2 (cùng stream, cùng ngày)
    res2 = repo.commit_atomic_publication(
        stream="m1_top2",
        date="2026-10-08",
        model_id="m1_top2_v2",
        bundle_hash="hash_v2",
        signal_rows=[
            {"date": "2026-10-08", "region": "MB", "model_name": "m1_top2", "predicted_numbers": "['22']", "confidence_score": 0.7, "status": "PENDING"}
        ],
    )
    assert res2["revision_seq"] == 2
    assert res2["commit_id"] != res1["commit_id"]

    # Kiểm tra commit 1 đã bị SUPERSEDED
    session = isolated_db["sessionmaker"]()
    try:
        c1 = session.query(LiveSignalCommit).filter_by(commit_id=res1["commit_id"]).first()
        assert c1.status == "SUPERSEDED"
        c2 = session.query(LiveSignalCommit).filter_by(commit_id=res2["commit_id"]).first()
        assert c2.status == "COMMITTED"
    finally:
        session.close()


def test_t08_db_persist_failure_marks_pending_failed(isolated_db, monkeypatch):
    """
    T08 / I09: Lỗi kết nối / transaction / persist DB thất bại.
    Toàn bộ transaction bị rollback, không để lại bản ghi rác và không tự unlock.
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])

    # Giả lập lỗi trong write_signal_rows
    from src.pipeline import db_persistence

    def fake_write_signal_rows(session, rows, publication_context=None):
        raise IOError("SIMULATED_DB_IO_ERROR_DURING_COMMIT")

    monkeypatch.setattr(db_persistence, "write_signal_rows", fake_write_signal_rows)

    with pytest.raises(IOError):
        repo.commit_atomic_publication(
            stream="m3_match2",
            date="2026-10-09",
            model_id="MB_m3_match2",
            bundle_hash="hash_fail_t08",
            signal_rows=[
                {"date": "2026-10-09", "region": "MB", "model_name": "m3_match2", "predicted_numbers": "['33']", "confidence_score": 0.5, "status": "PENDING"}
            ],
        )

    # Đảm bảo rollback sạch sẽ: Không có commit hay revision nào được lưu
    session = isolated_db["sessionmaker"]()
    try:
        cmt = session.query(LiveSignalCommit).filter_by(stream="m3_match2", published_date="2026-10-09").first()
        assert cmt is None
        rev = session.query(LiveStreamRevision).filter_by(stream="m3_match2", date="2026-10-09").first()
        assert rev is None
        sig = session.query(ModelSignal).filter_by(date="2026-10-09", model_name="m3_match2").first()
        assert sig is None
    finally:
        session.close()
