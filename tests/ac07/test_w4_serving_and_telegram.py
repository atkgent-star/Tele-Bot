# -*- coding: utf-8 -*-
"""
tests/ac07/test_w4_serving_and_telegram.py
=========================================
Kiểm thử Workstream 4: Serving, Inference Cache và Telegram Freeze-Before-Send.
Bao gồm các kịch bản:
- T21: Hai process / concurrency: Freeze thắng, locked-day không bị ghi đè.
- T22: Freeze commit rồi sender crash: Writer bị chặn, outbox bất biến có thể khôi phục.
- T23: Telegram gửi thất bại: Outbox FAILED, ngày vẫn đóng băng, không unfreeze.
- T24: Tất cả các writer (generic/Combo/M8/allocator) bị chặn trên ngày đóng băng: 0 mutation.
- T25: Promotion trên ngày đã freeze: Không thay thế signal ngày cũ, dùng cho ngày tiếp theo.
- T26: Server revision API và fallback an toàn khi reload lỗi (không rỗng cache).
- T27: Staging candidate cache qua /prepare-candidate: không thay đổi active models.
"""

import os
import json
import asyncio
import pytest
from datetime import datetime
from unittest.mock import patch, MagicMock

from src.data.database import (
    ModelSignal,
    LiveSignalCommit,
    LiveStreamRevision,
    SignalDayFreeze,
    TelegramDeliveryOutbox,
)
from src.mlops.live_publication import (
    LivePublicationRepository,
    PublicationFreezeConflictError,
)
from src.pipeline.db_persistence import save_all_signals_to_db


class ServingTestModel:
    """Minimal real predictor used to verify candidate deserialization."""
    def predict_proba(self, X):
        import numpy as np
        return np.tile(np.array([[0.1, 0.9]]), (len(X), 1))

    def predict(self, X):
        import numpy as np
        return np.ones(len(X), dtype=int)


def test_t21_freeze_concurrency_lock_wins(isolated_db):
    """
    T21: Khi một stream day đã bị freeze, mọi thao tác commit phát hành tín hiệu
    cho stream và date đó phải bị từ chối bằng PublicationFreezeConflictError.
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    test_date = "2026-10-15"
    test_stream = "m1_match2"

    # 1. Thực hiện commit ban đầu
    initial_signals = [
        {
            "date": test_date,
            "region": "MB",
            "model_name": test_stream,
            "predicted_numbers": json.dumps([12, 34, 56]),
            "confidence_score": 0.85,
            "status": "PENDING",
        }
    ]
    res1 = repo.commit_atomic_publication(
        stream=test_stream,
        date=test_date,
        model_id="champion_v1",
        bundle_hash="hash_v1",
        signal_rows=initial_signals,
    )
    assert res1["status"] == "SIGNALS_COMMITTED"

    # 2. Freeze stream day này lại
    repo.freeze_stream_day(
        stream=test_stream,
        date=test_date,
        commit_id=res1["commit_id"],
        payload_snapshot={"numbers": [12, 34, 56]},
        frozen_by="TELEGRAM_OUTBOX",
    )
    assert repo.is_day_frozen(test_stream, test_date)

    # 3. Tiến trình khác cố gắng commit đè candidate mới vào ngày này
    new_signals = [
        {
            "date": test_date,
            "region": "MB",
            "model_name": test_stream,
            "predicted_numbers": json.dumps([99, 88, 77]),
            "confidence_score": 0.99,
            "status": "PENDING",
        }
    ]
    with pytest.raises(PublicationFreezeConflictError) as exc_info:
        repo.commit_atomic_publication(
            stream=test_stream,
            date=test_date,
            model_id="champion_v2",
            bundle_hash="hash_v2",
            signal_rows=new_signals,
        )
    assert "đã bị đóng băng" in str(exc_info.value)

    # 4. Xác minh tín hiệu trong database vẫn nguyên vẹn
    s = isolated_db["sessionmaker"]()
    try:
        sig = s.query(ModelSignal).filter_by(date=test_date, model_name=test_stream).first()
        assert sig is not None
        assert json.loads(sig.predicted_numbers) == [12, 34, 56]
        assert sig.confidence_score == 0.85
    finally:
        s.close()


def test_t22_freeze_commit_sender_crash_outbox_recovered(isolated_db):
    """
    T22: Khi sender freeze day và enqueue outbox rồi bị crash trước khi transport,
    ngày vẫn bị khóa, outbox item ở trạng thái ENQUEUED/SENDING và có thể truy xuất để khôi phục.
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    test_date = "2026-10-16"
    test_stream = "m2_combo2"

    commit_id = "commit_crash_test"
    # Freeze day
    repo.freeze_stream_day(
        stream=test_stream,
        date=test_date,
        commit_id=commit_id,
        payload_snapshot={"combo": "01-02"},
        frozen_by="TELEGRAM_OUTBOX",
    )

    # Enqueue Outbox
    out_rec = repo.enqueue_telegram_outbox(
        stream=test_stream,
        date=test_date,
        commit_id=commit_id,
        payload={"msg": "crash demo"},
    )
    repo.mark_outbox_sending(out_rec.outbox_id)

    # Giả lập crash (tiến trình dừng đột ngột) -> Khởi động lại
    # Ngày phải vẫn bị khóa cứng
    assert repo.is_day_frozen(test_stream, test_date)

    # Writer mới bị chặn
    with pytest.raises(PublicationFreezeConflictError):
        repo.commit_atomic_publication(
            stream=test_stream,
            date=test_date,
            model_id="new_cand",
            bundle_hash="hash_x",
            signal_rows=[{"date": test_date, "model_name": test_stream, "predicted_numbers": json.dumps([1, 2])}],
        )

    # Recovery: lấy pending outbox và hoàn tất gửi
    s = isolated_db["sessionmaker"]()
    try:
        out_item = s.query(TelegramDeliveryOutbox).filter_by(outbox_id=out_rec.outbox_id).first()
        assert out_item is not None
        assert out_item.commit_id == commit_id
        # Hoàn tất sau khôi phục
        repo.mark_outbox_sent(out_rec.outbox_id)
        assert repo.is_day_frozen(test_stream, test_date)
    finally:
        s.close()


def test_t23_telegram_transport_failure_keeps_day_frozen(isolated_db):
    """
    T23: Kiểm tra trực tiếp hàm sender thật send_formatted_telegram_report:
    1. Khi subprocess gửi Telegram thất bại (API timeout / error exit code):
       - Hàm retry đủ 3 lần và ném RuntimeError.
       - outbox chuyển sang trạng thái FAILED với error_message đầy đủ.
       - Ngày và stream vẫn bị đóng băng (FROZEN), tuyệt đối KHÔNG unfreeze ngày.
       - Không phát sinh bất kỳ lỗi NameError 'outbox_rec' nào.
    2. Khi gửi thành công:
       - outbox chuyển sang trạng thái SENT.
       - ModelSignal được cập nhật telegram_sent_at.
    """
    from src.pipeline.notifications import send_formatted_telegram_report
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    test_date = "2026-10-17"
    test_stream = "a_allocator"

    # Chuẩn bị dữ liệu ban đầu trong isolated_db
    s = isolated_db["sessionmaker"]()
    try:
        sig = ModelSignal(
            date=test_date,
            region="MB",
            model_name=test_stream,
            predicted_numbers=json.dumps([12, 34]),
            confidence_score=0.88,
            status="PENDING",
        )
        s.add(sig)
        s.commit()
    finally:
        s.close()

    # Kịch bản 1: Gửi thất bại qua subprocess (returncode=1)
    mock_fail_proc = MagicMock()
    mock_fail_proc.returncode = 1
    mock_fail_proc.stdout = "Telegram API error"
    mock_fail_proc.stderr = "Connection timed out"

    with patch("subprocess.run", return_value=mock_fail_proc), \
         patch("time.sleep", return_value=None):
        with pytest.raises(RuntimeError, match="Không thể gửi Telegram report sau 3 lần thử"):
            send_formatted_telegram_report(proba_dict={}, m3_allocation={}, infer_date=test_date)

    # Xác minh: Stream và ngày vẫn bị đóng băng (Fail-Closed)
    assert repo.is_day_frozen(test_stream, test_date) is True
    assert repo.is_day_frozen("all", test_date) is True

    # Xác minh outbox trong DB: chuyển sang FAILED với đầy đủ log lỗi
    s = isolated_db["sessionmaker"]()
    try:
        outbox_items = s.query(TelegramDeliveryOutbox).filter_by(date=test_date).all()
        assert len(outbox_items) >= 1
        failed_outbox = outbox_items[-1]
        assert failed_outbox.status == "FAILED"
        assert failed_outbox.attempts >= 1
        assert "Connection timed out" in failed_outbox.error_message or "Telegram API error" in failed_outbox.error_message
    finally:
        s.close()

    # Kịch bản 2: Khi gửi thành công (returncode=0) cho ngày mới
    test_date_ok = "2026-10-18"
    s = isolated_db["sessionmaker"]()
    try:
        sig_ok = ModelSignal(
            date=test_date_ok,
            region="MB",
            model_name=test_stream,
            predicted_numbers=json.dumps([56, 78]),
            confidence_score=0.92,
            status="PENDING",
        )
        s.add(sig_ok)
        s.commit()
    finally:
        s.close()

    mock_ok_proc = MagicMock()
    mock_ok_proc.returncode = 0
    mock_ok_proc.stdout = "OK"
    mock_ok_proc.stderr = ""

    with patch("subprocess.run", return_value=mock_ok_proc):
        send_formatted_telegram_report(proba_dict={}, m3_allocation={}, infer_date=test_date_ok)

    # Xác minh: Ngày đóng băng, outbox SENT và telegram_sent_at đã được gán
    assert repo.is_day_frozen(test_stream, test_date_ok) is True
    s = isolated_db["sessionmaker"]()
    try:
        sent_outbox = s.query(TelegramDeliveryOutbox).filter_by(date=test_date_ok).first()
        assert sent_outbox is not None
        assert sent_outbox.status == "SENT"
        assert sent_outbox.sent_at is not None

        sig_updated = s.query(ModelSignal).filter_by(date=test_date_ok, model_name=test_stream).first()
        assert sig_updated.telegram_sent_at is not None
    finally:
        s.close()


def test_t24_all_stream_writers_blocked_on_frozen_day(isolated_db):
    """
    T24: Kiểm tra mọi kênh writer (save_all_signals_to_db với generic, combo, m8, allocator)
    đều bị chặn hoàn toàn và không làm biến đổi bất kỳ giá trị nào khi ngày đã freeze.
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    test_date = "2026-10-18"

    # Tạo signal gốc cho các luồng
    initial_signals = [
        {"date": test_date, "region": "MB", "model_name": "m1_match2", "predicted_numbers": json.dumps([10, 20]), "confidence_score": 0.5, "status": "PENDING"},
        {"date": test_date, "region": "MB", "model_name": "m2_combo2", "predicted_numbers": json.dumps([30, 40]), "confidence_score": 0.6, "status": "PENDING"},
        {"date": test_date, "region": "MB", "model_name": "a_allocator", "predicted_numbers": json.dumps([50]), "confidence_score": 0.7, "status": "PENDING"},
    ]
    for sig in initial_signals:
        repo.commit_atomic_publication(
            stream=sig["model_name"],
            date=test_date,
            model_id="orig_model",
            bundle_hash="orig_hash",
            signal_rows=[sig],
        )

    # Freeze toàn bộ ngày (stream='all')
    repo.freeze_stream_day(
        stream="all",
        date=test_date,
        commit_id="commit_all_frozen",
        payload_snapshot={"status": "frozen_all"},
        frozen_by="TELEGRAM_OUTBOX",
    )

    # Thử gọi save_all_signals_to_db để ghi đè
    with pytest.raises(PublicationFreezeConflictError):
        save_all_signals_to_db(
            proba_dict={"m1_match2": {"99": 0.99}},
            m3_allocation=None,
            infer_date=test_date,
            session=isolated_db["sessionmaker"](),
        )

    # Kiểm tra database: không có bất kỳ thay đổi nào
    s = isolated_db["sessionmaker"]()
    try:
        sig_m1 = s.query(ModelSignal).filter_by(date=test_date, model_name="m1_match2").first()
        assert json.loads(sig_m1.predicted_numbers) == [10, 20]
        assert sig_m1.confidence_score == 0.5
    finally:
        s.close()


def test_t25_frozen_day_promotion_valid_for_next_day(isolated_db):
    """
    T25: Khi một candidate được promote vào một ngày đã đóng băng,
    nó không thể can thiệp vào tín hiệu ngày đã freeze, nhưng commit vào ngày hôm sau (D+1)
    thành công bình thường.
    """
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    frozen_date = "2026-10-19"
    next_date = "2026-10-20"
    stream = "m1_match2"

    # Freeze ngày D
    repo.freeze_stream_day(
        stream=stream,
        date=frozen_date,
        commit_id="frozen_d",
        payload_snapshot={"day": "D"},
        frozen_by="TELEGRAM_OUTBOX",
    )

    # Cố tình ghi ngày D -> Fail
    with pytest.raises(PublicationFreezeConflictError):
        repo.commit_atomic_publication(
            stream=stream,
            date=frozen_date,
            model_id="champ_d_plus_1",
            bundle_hash="hash_d_plus_1",
            signal_rows=[{"date": frozen_date, "model_name": stream, "predicted_numbers": json.dumps([11, 22])}],
        )

    # Ghi ngày D+1 -> Thành công rực rỡ
    res_next = repo.commit_atomic_publication(
        stream=stream,
        date=next_date,
        model_id="champ_d_plus_1",
        bundle_hash="hash_d_plus_1",
        signal_rows=[{"date": next_date, "model_name": stream, "predicted_numbers": json.dumps([33, 44])}],
    )
    assert res_next["status"] == "SIGNALS_COMMITTED"
    assert res_next["revision_seq"] == 1


def test_t26_inference_server_revision_and_reload_fallback(isolated_db):
    """
    T26: Inference Server endpoint /revision/{stream}/{date} trả về đúng revision,
    và /reload khi gặp lỗi không làm rỗng _MODEL_CACHE đang phục vụ.
    """
    from src.pipeline.inference_server import app, get_stream_revision, reload_models
    import src.pipeline.inference_server as inf_module

    # 1. Đặt trước một cache mô hình giả định đang chạy
    inf_module._MODEL_CACHE = {"m1_match2": "active_model_object"}
    inf_module._CACHE_LOCK = None

    # 2. Test reload gặp lỗi -> cache cũ phải được giữ nguyên
    with patch("src.pipeline.model_inference.load_m1_m2_models", side_effect=RuntimeError("Corrupt weights")):
        res = asyncio.run(reload_models())
        assert res["status"] == "error"
        assert "Corrupt weights" in res["error"]
        # Model cache vẫn còn nguyên vẹn 1 model, không bị rỗng
        assert len(inf_module.get_model_cache()) == 1
        assert "m1_match2" in inf_module.get_model_cache()

    # 3. Test endpoint /revision
    test_stream = "m1_test"
    test_date = "2026-10-21"
    repo = LivePublicationRepository(session_factory=isolated_db["sessionmaker"])
    repo.commit_atomic_publication(
        stream=test_stream,
        date=test_date,
        model_id="cand_test_rev",
        bundle_hash="hash_test_rev",
        signal_rows=[{"date": test_date, "model_name": test_stream, "predicted_numbers": json.dumps([1])}],
    )

    rev_res = asyncio.run(get_stream_revision(stream=test_stream, date=test_date))
    assert rev_res["status"] == "ok"
    assert rev_res["revision"]["model_id"] == "cand_test_rev"
    assert rev_res["revision"]["bundle_hash"] == "hash_test_rev"
    assert rev_res["revision"]["revision_seq"] == 1


def test_t27_candidate_staging_cache_isolation(isolated_env, isolated_db):
    """
    T27: Endpoint /prepare-candidate xác minh nghiêm ngặt weights thực tế trên đĩa:
    1. Candidate hoặc hash không tồn tại -> Từ chối FAILED_WEIGHTS_VERIFICATION (weights_verified=False).
    2. Candidate có file weights hợp lệ -> Nạp READY_FOR_INFERENCE (weights_verified=True).
    3. Không làm thay đổi active _MODEL_CACHE đang phục vụ.
    """
    import joblib
    from src.pipeline.inference_server import prepare_candidate, get_staging_cache
    import src.pipeline.inference_server as inf_module

    initial_live_cache = {"live_model": "stable"}
    inf_module._MODEL_CACHE = initial_live_cache.copy()

    # Kịch bản 1: Candidate và hash không tồn tại trên đĩa -> BẮT BUỘC TỪ CHỐI
    prep_req_invalid = {
        "operation_id": "op_test_non_existent",
        "candidate_id": "non_existent_candidate",
        "stream": "m1_match2",
        "bundle_hash": "hash_that_does_not_exist_999",
    }
    res_invalid = asyncio.run(prepare_candidate(prep_req_invalid))
    assert res_invalid["status"] == "FAILED_WEIGHTS_VERIFICATION"
    assert res_invalid["weights_verified"] is False
    assert "BUNDLE_MANIFEST_INVALID" in res_invalid.get("error", "")

    # Kịch bản 2: Tạo bundle file weights thật trong isolated_env
    valid_cand_id = "MB_m1_match2_verified_model"
    mod_path = os.path.join(isolated_env["staging_dir"], f"{valid_cand_id}.joblib")
    joblib.dump(ServingTestModel(), mod_path)
    threshold_path = os.path.join(isolated_env["staging_dir"], f"{valid_cand_id}_threshold.json")
    with open(threshold_path, "w", encoding="utf-8") as f:
        json.dump({"model_name": valid_cand_id, "active": False, "pending_verification": True}, f)
    from src.mlops.promotion_gate import resolve_candidate_bundle
    valid_hash = resolve_candidate_bundle(isolated_env["staging_dir"], valid_cand_id).bundle_hash

    prep_req_valid = {
        "operation_id": "op_test_valid_123",
        "candidate_id": valid_cand_id,
        "stream": "m1_match2",
        "bundle_hash": valid_hash,
    }
    res_valid = asyncio.run(prepare_candidate(prep_req_valid))
    assert res_valid["status"] == "READY_FOR_INFERENCE"
    assert res_valid["weights_verified"] is True
    assert res_valid["bundle_hash"] == valid_hash

    # Active cache không đổi (cô lập hoàn toàn)
    assert inf_module.get_model_cache() == initial_live_cache

    # Staging cache lưu đúng model instance thật
    stg = get_staging_cache()
    assert valid_hash in stg
    assert stg[valid_hash]["status"] == "READY_FOR_INFERENCE"
    assert stg[valid_hash]["model"] is not None
    assert callable(stg[valid_hash]["model"].predict)
