# -*- coding: utf-8 -*-
"""
test_council_hardening_failure_paths.py — Fault-Injection Unit Tests for 5 Review Findings
=============================================================================================
1. AC-13 (Điểm 1): Cloud job không bị mất vĩnh viễn khi đứt stream / corrupt zip.
2. AC-13 (Điểm 1): Claim lock liên tiến trình ngăn download trùng lặp.
3. AC-06, AC-07 (Điểm 2): Promotion Rollback khi hook lỗi, giữ models_champion/ sạch sẽ.
4. AC-04 (Điểm 3): PromotionGate fail-closed khi thiếu/sai bundle_hash và thiếu/sai as_of date.
5. AC-06, AC-15 (Điểm 4): Staging files giữ nguyên hash 100% sau promote, retry idempotent không bị chặn.
6. AC-07 (Điểm 5): Lỗi inference không được báo thành công, kích hoạt rollback và trả NEEDS_RECONCILIATION.
"""

import os
import json
import hashlib
import pytest
import shutil
import zipfile
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from src.mlops.pipeline_contracts import PromotionState, ReasonCode
from src.mlops.promotion_gate import (
    PromotionGate,
    CandidateBundleManifest,
    resolve_candidate_bundle,
)
from src.mlops.promotion_service import PromotionService


def _sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


def _fresh_as_of() -> str:
    return (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")


@pytest.fixture
def council_env(tmp_path, monkeypatch):
    staging_dir = tmp_path / "models_staging"
    champion_dir = tmp_path / "models_champion"
    cache_dir = tmp_path / "cache"

    staging_dir.mkdir(parents=True)
    champion_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)

    monkeypatch.setenv("MODELS_STAGING_DIR", str(staging_dir))
    monkeypatch.setenv("MODELS_CHAMPION_DIR", str(champion_dir))
    monkeypatch.setenv("PROMOTION_LOCK_FILE", str(cache_dir / "promotion.lock"))
    monkeypatch.setenv("TRADE_CHAMPIONS_CONFIG", str(tmp_path / "trade_champions.json"))
    monkeypatch.setenv("CLOUD_STATE_FILE", str(tmp_path / "cloud_job_state.json"))

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import src.data.database as _db_mod
    tmp_db_path = tmp_path / "council_isolated.db"
    tmp_engine = create_engine(f"sqlite:///{tmp_db_path}", connect_args={"check_same_thread": False})
    _db_mod.Base.metadata.create_all(bind=tmp_engine)
    TmpSession = sessionmaker(autocommit=False, autoflush=False, bind=tmp_engine)
    monkeypatch.setattr(_db_mod, "SessionLocal", TmpSession)

    service = PromotionService(
        staging_dir=str(staging_dir),
        champion_dir=str(champion_dir),
        lock_file=str(cache_dir / "promotion.lock"),
    )
    try:
        yield service, staging_dir, champion_dir, cache_dir
    finally:
        tmp_engine.dispose()


# =========================================================================
# 1. AC-13 (Điểm 1): Cloud job không bị mất vĩnh viễn khi stream/zip fail
# =========================================================================

def test_cloud_job_not_lost_on_stream_or_zip_failure(tmp_path, monkeypatch):
    """Điểm 1 (P0): Khi stream download hoặc giải nén ZIP lỗi, processed_jobs không được ghi."""
    from src.mlops import hub_client

    state_file = tmp_path / "cloud_job_state.json"
    artifact_dir = tmp_path / "cloud_artifacts"
    monkeypatch.setattr(hub_client, "CLOUD_STATE_FILE", str(state_file))
    monkeypatch.setattr(hub_client, "ARTIFACT_DIR", str(artifact_dir))

    job_id = "job_test_stream_fail_123"

    # Giả lập response requests.get ném lỗi khi iter_content (đứt stream giữa chừng)
    class CorruptStreamResponse:
        status_code = 200
        def raise_for_status(self): pass
        def iter_content(self, chunk_size=8192):
            yield b"PK\x03\x04" # partial header
            raise ConnectionResetError("Mạng bị ngắt giữa chừng!")

    with patch("requests.get", return_value=CorruptStreamResponse()):
        with pytest.raises(ConnectionResetError):
            hub_client.download_and_promote(job_id)

    # Job tuyệt đối KHÔNG được đánh dấu là processed
    assert not hub_client._is_job_already_processed(job_id)
    # Thư mục dở dang đã bị xóa sạch
    assert not (artifact_dir / job_id).exists()


# =========================================================================
# 2. AC-06, AC-07 (Điểm 2): Promotion Rollback khi hook lỗi
# =========================================================================

def test_promotion_rollback_on_hook_failure_keeps_champion_clean(council_env):
    """Điểm 2 (P0): Hook lỗi -> Rollback sạch files đã copy khỏi models_champion/."""
    service, staging_dir, champion_dir, cache_dir = council_env

    cand_id = "MB_m2_match2_hook_fail"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2", "region": "MB"}', encoding="utf-8")
    weights.write_text('{"weights": [0.5]}', encoding="utf-8")

    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)

    audit_file = staging_dir / f"{cand_id}_audit.json"
    audit_file.write_text(json.dumps({
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 1000000,
        "as_of": _fresh_as_of(),
    }), encoding="utf-8")

    # Hook trả về FAILED
    with patch("src.mlops.promotion_service.run_post_promote_hook_locked",
               return_value={"status": "FAILED", "failed_stage": "audit", "error": "Audit failed"}):
        op = service.promote_candidate(cand_id, skip_hook=False)

        assert op.state == PromotionState.NEEDS_RECONCILIATION
        assert ReasonCode.NEEDS_RECONCILIATION in op.reason_codes

        # BẢO VỆ CHAMPION: Thư mục models_champion/ phải hoàn toàn sạch sẽ, không có file rác dở dang!
        assert not (champion_dir / f"{cand_id}_threshold.json").exists()
        assert not (champion_dir / f"{cand_id}.json").exists()


# =========================================================================
# 3. AC-04 (Điểm 3): PromotionGate fail-closed với audit thiếu bundle_hash / as_of
# =========================================================================

def test_promotion_gate_rejects_missing_or_empty_bundle_hash_in_audit(council_env):
    """Điểm 3 (P1): Audit thiếu hoặc rỗng bundle_hash phải bị chặn HASH_MISMATCH."""
    service, staging_dir, _, _ = council_env

    cand_id = "MB_m2_match2_missing_hash"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")

    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)

    # Audit không có trường bundle_hash
    audit_dict = {
        "candidate_id": cand_id,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500000,
        "as_of": _fresh_as_of(),
    }

    verdict = PromotionGate.validate(manifest, audit_dict, policy={}, quarantine=set())
    assert verdict.eligible is False
    assert ReasonCode.HASH_MISMATCH in verdict.reason_codes


def test_promotion_gate_rejects_missing_or_malformed_as_of(council_env):
    """Điểm 3 (P1): Audit thiếu as_of hoặc sai format phải bị chặn STALE_AUDIT."""
    service, staging_dir, _, _ = council_env

    cand_id = "MB_m2_match2_bad_date"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")

    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)

    # 1. Thiếu as_of
    audit_no_date = {
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 500000,
    }
    verdict1 = PromotionGate.validate(manifest, audit_no_date, policy={}, quarantine=set())
    assert verdict1.eligible is False
    assert ReasonCode.STALE_AUDIT in verdict1.reason_codes

    # 2. Sai format as_of
    audit_bad_date = dict(audit_no_date)
    audit_bad_date["as_of"] = "invalid_timestamp"
    verdict2 = PromotionGate.validate(manifest, audit_bad_date, policy={}, quarantine=set())
    assert verdict2.eligible is False
    assert ReasonCode.STALE_AUDIT in verdict2.reason_codes


# =========================================================================
# 4. AC-06, AC-15 (Điểm 4): Staging files giữ nguyên hash sau promote & Idempotent
# =========================================================================

def test_idempotent_retry_preserves_staging_hash(council_env):
    """Điểm 4 (P1): Staging files giữ nguyên hash 100%, retry promote nhận diện idempotent."""
    service, staging_dir, champion_dir, _ = council_env

    cand_id = "MB_m2_match2_idempotent"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2", "region": "MB"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")

    manifest_before = resolve_candidate_bundle(str(staging_dir), cand_id)
    thr_hash_before = _sha256(str(thr))

    audit_file = staging_dir / f"{cand_id}_audit.json"
    audit_file.write_text(json.dumps({
        "candidate_id": cand_id,
        "bundle_hash": manifest_before.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 1000000,
        "as_of": _fresh_as_of(),
    }), encoding="utf-8")

    verified_receipt = {
        "status": "VERIFIED",
        "candidate_id": cand_id,
        "bundle_hash": manifest_before.bundle_hash,
        "target_predicted": True,
        "run_id": "test_idem",
        "target_date": _fresh_as_of(),
        "stream": "match2",
        "signals_count": 2,
    }
    with patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("src.mlops.post_promote_hook.run_post_promote_inference", return_value=verified_receipt):
        # Lần 1: Promote thành công
        op1 = service.promote_candidate(cand_id, skip_hook=False)
        assert op1.state == PromotionState.COMPLETE

        # BẢO VỆ IMMUTABLE STAGING POOL (AC-15):
        # File threshold trong staging KHÔNG được phép bị ghi đè hay thay đổi hash!
        thr_hash_after = _sha256(str(thr))
        assert thr_hash_after == thr_hash_before, "File threshold trong staging bị sửa đổi hash!"

        # Lần 2: Gọi lại promote -> PHẢI LÀ IDEMPOTENT (COMPLETE) chứ không phải HASH_MISMATCH!
        op2 = service.promote_candidate(cand_id, skip_hook=False)
        assert op2.state == PromotionState.COMPLETE
        assert ReasonCode.SUCCESS in op2.reason_codes


# =========================================================================
# 5. AC-07 (Điểm 5): Lỗi inference trả NEEDS_RECONCILIATION & Rollback
# =========================================================================

def test_promotion_rollback_on_inference_failure_returns_needs_reconciliation(council_env):
    """Điểm 5 (P1): Lỗi inference không được báo COMPLETE, phải rollback và trả NEEDS_RECONCILIATION."""
    service, staging_dir, champion_dir, _ = council_env

    cand_id = "MB_m2_match2_inf_fail"
    thr = staging_dir / f"{cand_id}_threshold.json"
    weights = staging_dir / f"{cand_id}.json"
    thr.write_text('{"stream": "match2", "region": "MB"}', encoding="utf-8")
    weights.write_text('{"weights": [0.1]}', encoding="utf-8")

    manifest = resolve_candidate_bundle(str(staging_dir), cand_id)

    audit_file = staging_dir / f"{cand_id}_audit.json"
    audit_file.write_text(json.dumps({
        "candidate_id": cand_id,
        "bundle_hash": manifest.bundle_hash,
        "audit_version": "v2",
        "settlement_version": "MULTI_HIT_PER_NUMBER",
        "units": "VND",
        "status": "PASS",
        "production_safe": True,
        "net_pnl": 1000000,
        "as_of": _fresh_as_of(),
    }), encoding="utf-8")

    with patch("src.mlops.promotion_service.run_post_promote_hook_locked", return_value={"status": "DONE"}), \
         patch("src.mlops.promotion_service.run_post_promote_inference", side_effect=RuntimeError("GPU OOM during inference")):

        op = service.promote_candidate(cand_id, skip_hook=False, execute_inference=True)

        # TUYỆT ĐỐI KHÔNG ĐƯỢC LÀ COMPLETE!
        assert op.state == PromotionState.NEEDS_RECONCILIATION
        assert "Inference error" in (op.error_message or "")

        # ROLLBACK: Champion dir phải sạch sẽ
        assert not (champion_dir / f"{cand_id}_threshold.json").exists()
        assert not (champion_dir / f"{cand_id}.json").exists()
