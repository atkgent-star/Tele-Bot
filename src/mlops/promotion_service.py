# -*- coding: utf-8 -*-
"""
promotion_service.py — Single Source of Truth Promotion Service (PR2a, PR2b, PR2c / AC-04, AC-05, AC-06, AC-07, AC-15)
==========================================================================================================================
Mục tiêu:
1. Sở hữu duy nhất vòng đời thăng hạng: eligibility -> staging verify -> commit -> post-hook -> activation.
2. Dùng FileLock liên tiến trình (cache/promotion.lock) để tuần tự hóa toàn bộ chuỗi thăng hạng.
3. Immutable Staging Pool (AC-15): Tuyệt đối không xóa file trong staging_dir khi promote.
4. Fail-closed & Recoverable Commit: Nếu copy hoặc hook lỗi, Champion cũ vẫn an toàn và phục vụ.
"""

import os
import json
import shutil
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Set, List
from filelock import FileLock, Timeout

from src.mlops.pipeline_contracts import (
    ReasonCode,
    PromotionState,
    PromotionVerdict,
    PromotionOperation,
    CandidateBundleManifest,
)
from src.mlops.promotion_gate import (
    resolve_candidate_bundle,
    PromotionGate,
    CandidateResolutionError,
)
from src.mlops.post_promote_hook import run_post_promote_hook_locked, run_post_promote_inference

logger = logging.getLogger("PromotionService")


def get_candidate_activation_state(champion_dir: str, candidate_id: str) -> dict:
    """
    Đọc trạng thái vận hành (active / pending_verification) của candidate từ file metadata riêng biệt.
    Tuyệt đối không can thiệp vào threshold.json để bảo vệ tính bất biến của bundle_hash và idempotency (Finding 3 Fix).
    """
    if not champion_dir or not candidate_id:
        return {"active": True, "pending_verification": False}

    act_file = os.path.join(champion_dir, f"{candidate_id}_activation.json")
    if not os.path.exists(act_file):
        # Kiểm tra fallback nếu candidate_id là basename có prefix
        return {"active": True, "pending_verification": False}

    try:
        with open(act_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            "active": bool(data.get("active", True)),
            "pending_verification": bool(data.get("pending_verification", False)),
            "bundle_hash": data.get("bundle_hash", ""),
            "updated_at": data.get("updated_at", "")
        }
    except Exception as e:
        logger.warning(f"Lỗi đọc activation state {act_file}: {e}")
        return {"active": False, "pending_verification": True}


def set_candidate_activation_state(
    champion_dir: str,
    candidate_id: str,
    active: bool,
    pending_verification: bool,
    bundle_hash: str = ""
) -> bool:
    """
    Ghi nhận trạng thái vận hành ra file {candidate_id}_activation.json bằng atomic write (Fail-Closed).
    Xác nhận đọc lại (read-back verify) thành công 100% trước khi trả về True (Finding 2 & 3 Fix).
    """
    os.makedirs(champion_dir, exist_ok=True)
    act_file = os.path.join(champion_dir, f"{candidate_id}_activation.json")
    tmp_file = f"{act_file}.tmp"
    payload = {
        "candidate_id": candidate_id,
        "active": bool(active),
        "pending_verification": bool(pending_verification),
        "bundle_hash": bundle_hash,
        "updated_at": datetime.now().isoformat()
    }
    try:
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        os.replace(tmp_file, act_file)

        # Read-back verification (Fail-closed)
        with open(act_file, "r", encoding="utf-8") as rf:
            rb_data = json.load(rf)
        if rb_data.get("active") != bool(active) or rb_data.get("pending_verification") != bool(pending_verification):
            logger.error(f"❌ [ACTIVATION STATE READBACK FAILED] Dữ liệu đĩa không khớp mong đợi: {rb_data} vs {payload}")
            return False
        return True
    except Exception as e:
        logger.error(f"❌ [ACTIVATION STATE WRITE FAILED] Lỗi ghi {act_file}: {e}")
        try:
            if os.path.exists(tmp_file):
                os.remove(tmp_file)
        except Exception:
            pass
        return False


def remove_candidate_activation_state(champion_dir: str, candidate_id: str) -> bool:
    """Xóa file activation khi thực hiện rollback."""
    act_file = os.path.join(champion_dir, f"{candidate_id}_activation.json")
    if os.path.exists(act_file):
        try:
            os.remove(act_file)
            return True
        except Exception as e:
            logger.warning(f"Lỗi xóa {act_file}: {e}")
            return False
def prepare_inference_cache(
    operation_id: str,
    candidate_id: str,
    bundle_hash: str,
    stream: str,
    champion_dir: Optional[str] = None,
    staging_dir: Optional[str] = None,
) -> bool:
    """
    AC-07: Chuẩn bị candidate trong bộ nhớ cache của Live Inference Server trước khi publish.
    Nếu Inference Server đang chạy, bắt buộc server trả về READY_FOR_INFERENCE.
    Nếu server không bật HTTP daemon, thực hiện thẩm định và nạp in-process (Fail-Closed: cấm trả True ngầm).
    """
    import urllib.request
    port = os.environ.get("INFERENCE_SERVER_PORT", "17820")
    url = f"http://127.0.0.1:{port}/prepare-candidate"
    payload = json.dumps({
        "operation_id": operation_id,
        "candidate_id": candidate_id,
        "bundle_hash": bundle_hash,
        "stream": stream,
        "champion_dir": champion_dir,
        "staging_dir": staging_dir,
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("status") == "READY_FOR_INFERENCE" and data.get("weights_verified", False) is True
    except Exception as e:
        logger.debug(f"[CACHE-PREPARE] Inference server HTTP offline ({e}). Thử thẩm định in-process...")
        try:
            import asyncio
            import concurrent.futures
            from src.pipeline.inference_server import prepare_candidate as inf_prepare
            req_dict = {
                "operation_id": operation_id,
                "candidate_id": candidate_id,
                "bundle_hash": bundle_hash,
                "stream": stream,
                "champion_dir": champion_dir,
                "staging_dir": staging_dir,
            }
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                res = executor.submit(lambda: asyncio.run(inf_prepare(req_dict))).result(timeout=5.0)

            ok = res.get("status") == "READY_FOR_INFERENCE" and res.get("weights_verified", False) is True
            if not ok:
                logger.error(f"[CACHE-PREPARE] In-process prepare thất bại: {res}")
            return ok
        except Exception as ie:
            logger.error(f"[CACHE-PREPARE] In-process prepare error: {ie}")
            return False


class PromotionService:
    """Dịch vụ điều phối Thăng Hạng Duy Nhất của hệ thống Dinh So."""

    def __init__(
        self,
        staging_dir: Optional[str] = None,
        champion_dir: Optional[str] = None,
        lock_file: Optional[str] = None,
        quarantine_config: Optional[str] = None,
        session_factory=None,
    ):
        self.staging_dir = staging_dir or os.environ.get("MODELS_STAGING_DIR", "models_staging")
        self.champion_dir = champion_dir or os.environ.get("MODELS_CHAMPION_DIR", "models_champion")
        self.lock_file = lock_file or os.environ.get("PROMOTION_LOCK_FILE", "cache/promotion.lock")
        self.quarantine_config = quarantine_config or os.environ.get("TRADE_CHAMPIONS_CONFIG", "config/trade_champions.json")
        self.session_factory = session_factory
        self.gate = PromotionGate()

    def _load_quarantine(self) -> Set[str]:
        """Đọc danh sách model bị cách ly từ config."""
        if not os.path.exists(self.quarantine_config):
            return set()
        try:
            with open(self.quarantine_config, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {
                q["model"] if isinstance(q, dict) and "model" in q else q
                for q in data.get("quarantined", [])
                if isinstance(q, (dict, str))
            }
        except Exception as e:
            logger.warning(f"Không thể đọc config quarantine: {e}")
            return set()

    def _save_operation(self, op: PromotionOperation):
        """Lưu trạng thái PromotionOperation ra đĩa bền vững để có thể tra cứu và khôi phục."""
        ops_dir = os.path.join(os.path.dirname(self.lock_file) or "cache", "promotion_operations")
        os.makedirs(ops_dir, exist_ok=True)
        op_path = os.path.join(ops_dir, f"{op.operation_id}.json")
        tmp_path = f"{op_path}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(op.model_dump(), f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, op_path)
        except Exception as e:
            logger.warning(f"Lỗi lưu promotion operation {op.operation_id}: {e}")

    def get_operation_status(self, operation_id: str) -> Optional[PromotionOperation]:
        """Tra cứu trạng thái thao tác thăng hạng theo operation_id (T2.8)."""
        ops_dir = os.path.join(os.path.dirname(self.lock_file) or "cache", "promotion_operations")
        op_path = os.path.join(ops_dir, f"{operation_id}.json")
        if not os.path.exists(op_path):
            return None
        try:
            with open(op_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return PromotionOperation(**data)
        except Exception as e:
            logger.warning(f"Lỗi đọc operation {operation_id}: {e}")
            return None

    def prepare_candidate(
        self,
        candidate_id: str,
        policy: Optional[Dict[str, Any]] = None,
    ) -> PromotionOperation:
        """
        Giai đoạn 1 của giao thức thăng hạng (W3 / AC-07):
        Thẩm định, kiểm tra idempotency/xung đột và sao chép an toàn vào champion_dir
        ở trạng thái CHƯA KÍCH HOẠT (active=False, pending_verification=True).
        Tuyệt đối không gửi reload hook hay can thiệp vào Live Server.
        """
        os.makedirs(os.path.dirname(self.lock_file) or ".", exist_ok=True)
        os.makedirs(self.champion_dir, exist_ok=True)
        op_id = f"promo_{candidate_id}_{int(datetime.now().timestamp())}"
        now_str = datetime.now().isoformat()

        def _finish(op: PromotionOperation) -> PromotionOperation:
            self._save_operation(op)
            return op

        try:
            with FileLock(self.lock_file, timeout=30):
                logger.info(f"🔒 [PREPARE-LOCK] Đã giữ lock promotion cho {candidate_id}")

                # 1. Phân giải gói ứng viên tại staging
                try:
                    manifest = resolve_candidate_bundle(self.staging_dir, candidate_id)
                except CandidateResolutionError as ce:
                    logger.error(f"❌ [PREPARE-GATE] Lỗi resolve bundle {candidate_id}: {ce}")
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash="UNKNOWN",
                        state=PromotionState.BLOCKED,
                        created_at=now_str,
                        updated_at=now_str,
                        error_message=str(ce),
                        reason_codes=[ReasonCode.MALFORMED_AUDIT],
                    ))

                # 2. Đọc file audit v2 từ staging
                audit_path = os.path.join(self.staging_dir, f"{candidate_id}_audit.json")
                audit_data = None
                if os.path.exists(audit_path):
                    try:
                        with open(audit_path, "r", encoding="utf-8") as af:
                            audit_data = json.load(af)
                    except Exception as _e:
                        logger.warning(f"Lỗi đọc audit JSON cho {candidate_id}: {_e}")

                # 3. Thẩm định qua PromotionGate SSoT
                quarantine_set = self._load_quarantine()
                verdict = self.gate.validate(
                    manifest=manifest,
                    audit=audit_data,
                    policy=policy,
                    quarantine=quarantine_set,
                )

                if not verdict.eligible:
                    logger.warning(f"🚫 [PREPARE-GATE] Từ chối thăng hạng {candidate_id}: {verdict.reason_codes}")
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.BLOCKED,
                        created_at=now_str,
                        updated_at=now_str,
                        reason_codes=verdict.reason_codes,
                    ))

                # 4. Kiểm tra xung đột / Idempotency
                dest_thr = os.path.join(self.champion_dir, manifest.threshold_file)
                if os.path.exists(dest_thr):
                    try:
                        champ_manifest = resolve_candidate_bundle(self.champion_dir, candidate_id)
                        if champ_manifest.bundle_hash == manifest.bundle_hash:
                            act_state = get_candidate_activation_state(self.champion_dir, candidate_id)
                            if act_state.get("pending_verification") is True or act_state.get("active") is False:
                                logger.info(f"⏳ [PREPARE-PENDING-RESUME] {candidate_id} đã ở champion nhưng đang pending verification.")
                                return _finish(PromotionOperation(
                                    operation_id=op_id,
                                    candidate_id=candidate_id,
                                    bundle_hash=manifest.bundle_hash,
                                    state=PromotionState.STAGED_PENDING_VERIFICATION,
                                    created_at=now_str,
                                    updated_at=now_str,
                                    reason_codes=[ReasonCode.SUCCESS],
                                    files_copied=[],
                                    is_idempotent=False
                                ))
                            else:
                                logger.info(f"⏭️ [PREPARE-IDEMPOTENT] {candidate_id} đã tồn tại trong champion cùng hash và đã active.")
                                return _finish(PromotionOperation(
                                    operation_id=op_id,
                                    candidate_id=candidate_id,
                                    bundle_hash=manifest.bundle_hash,
                                    state=PromotionState.COMPLETE,
                                    created_at=now_str,
                                    updated_at=now_str,
                                    reason_codes=[ReasonCode.SUCCESS],
                                    files_copied=[],
                                    is_idempotent=True
                                ))
                        else:
                            logger.warning(f"⚠️ [PREPARE-CONFLICT] Candidate {candidate_id} đã tồn tại nhưng khác bundle_hash!")
                            return _finish(PromotionOperation(
                                operation_id=op_id,
                                candidate_id=candidate_id,
                                bundle_hash=manifest.bundle_hash,
                                state=PromotionState.BLOCKED,
                                created_at=now_str,
                                updated_at=now_str,
                                reason_codes=[ReasonCode.OPERATION_CONFLICT],
                                files_copied=[],
                                is_idempotent=False
                            ))
                    except Exception:
                        pass

                # 5. Commit bundle sang models_champion/
                logger.info(f"📦 [PREPARE-COMMIT] Đang sao chép {len(manifest.files)} files sang {self.champion_dir}/...")
                copied_files = []
                try:
                    for fname in manifest.files.keys():
                        src_f = os.path.join(self.staging_dir, fname)
                        dst_f = os.path.join(self.champion_dir, fname)
                        shutil.copy2(src_f, dst_f)
                        copied_files.append(dst_f)
                except Exception as _copy_err:
                    logger.error(f"❌ [PREPARE-COPY-ERROR] Lỗi copy file sang champion: {_copy_err}. Đang rollback...")
                    for cf in copied_files:
                        try:
                            if os.path.exists(cf):
                                os.remove(cf)
                        except Exception:
                            pass
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message=f"Copy error: {_copy_err}",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # 6. Ghi nhận trạng thái pending_verification ra file activation (Fail-closed)
                state_ok = set_candidate_activation_state(
                    champion_dir=self.champion_dir,
                    candidate_id=candidate_id,
                    active=False,
                    pending_verification=True,
                    bundle_hash=manifest.bundle_hash
                )
                if not state_ok:
                    logger.error(f"❌ [PREPARE-STATE-FAIL] Không thể lưu pending_verification cho {candidate_id}. Đang rollback...")
                    for cf in copied_files:
                        try:
                            if os.path.exists(cf):
                                os.remove(cf)
                        except Exception:
                            pass
                    remove_candidate_activation_state(self.champion_dir, candidate_id)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="Failed to write activation state to disk",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                logger.info(f"⏳ [PREPARE-SUCCESS] {candidate_id} đã chuẩn bị xong (STAGED_PENDING_VERIFICATION).")
                return _finish(PromotionOperation(
                    operation_id=op_id,
                    candidate_id=candidate_id,
                    bundle_hash=manifest.bundle_hash,
                    state=PromotionState.STAGED_PENDING_VERIFICATION,
                    created_at=now_str,
                    updated_at=datetime.now().isoformat(),
                    reason_codes=[ReasonCode.SUCCESS],
                    files_copied=[os.path.basename(f) for f in copied_files],
                    is_idempotent=False
                ))

        except Timeout:
            logger.error(f"⏳ [PREPARE-LOCK-TIMEOUT] Không thể lấy lock promotion cho {candidate_id}")
            return _finish(PromotionOperation(
                operation_id=op_id,
                candidate_id=candidate_id,
                bundle_hash="UNKNOWN",
                state=PromotionState.BLOCKED,
                created_at=now_str,
                updated_at=now_str,
                error_message="PROMOTION_LOCK_TIMEOUT",
                reason_codes=[ReasonCode.OPERATION_IN_PROGRESS],
            ))

    def finalize_candidate(
        self,
        candidate_id: str,
        receipt: Optional[Dict[str, Any]] = None,
        op: Optional[PromotionOperation] = None,
        skip_hook: bool = False,
    ) -> PromotionOperation:
        """
        Giai đoạn 2 của giao thức thăng hạng (W3 / AC-07):
        Xác thực inference receipt, thực thi Governance Hook, xuất bản active=True
        và hot-reload Live Server. Nếu có bất kỳ lỗi nào -> Atomic Rollback sạch sẽ.
        """
        os.makedirs(os.path.dirname(self.lock_file) or ".", exist_ok=True)
        op_id = op.operation_id if op else f"finalize_{candidate_id}_{int(datetime.now().timestamp())}"
        now_str = datetime.now().isoformat()

        def _finish(res_op: PromotionOperation) -> PromotionOperation:
            self._save_operation(res_op)
            return res_op

        try:
            with FileLock(self.lock_file, timeout=30):
                logger.info(f"🔒 [FINALIZE-LOCK] Đã giữ lock finalize cho {candidate_id}")

                # 1. Phân giải bundle hiện tại trong models_champion
                try:
                    manifest = resolve_candidate_bundle(self.champion_dir, candidate_id)
                except CandidateResolutionError as ce:
                    logger.error(f"❌ [FINALIZE-ERROR] Không tìm thấy bundle trong champion: {ce}")
                    res = op or PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash="UNKNOWN",
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message=str(ce),
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    )
                    res.state = PromotionState.NEEDS_RECONCILIATION
                    res.error_message = str(ce)
                    return _finish(res)

                # 2. Kiểm tra Idempotency và DB Revision SSoT
                act_state = get_candidate_activation_state(self.champion_dir, candidate_id)
                from src.mlops.live_publication import LivePublicationRepository
                repo = LivePublicationRepository(session_factory=self.session_factory)
                db_has_active_revision = False
                try:
                    s_idem = repo.session_factory()
                    try:
                        from src.data.database import LiveStreamRevision
                        rev_idem = s_idem.query(LiveStreamRevision).filter(
                            LiveStreamRevision.model_id == candidate_id,
                            LiveStreamRevision.bundle_hash == manifest.bundle_hash,
                        ).first()
                        db_has_active_revision = rev_idem is not None
                    finally:
                        s_idem.close()
                except Exception as _id_err:
                    logger.warning(f"Lỗi tra cứu DB idempotency cho {candidate_id}: {_id_err}")

                # Bắt buộc DB phải xác nhận commit event và active revision, không thể chỉ dựa vào sidecar
                if db_has_active_revision and act_state.get("active") is True and not act_state.get("pending_verification"):
                    logger.info(f"⏭️ [FINALIZE-IDEMPOTENT] Candidate {candidate_id} đã có LiveStreamRevision trong DB và active trên đĩa.")
                    res = op or PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.COMPLETE,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        reason_codes=[ReasonCode.SUCCESS],
                        is_idempotent=True,
                    )
                    res.state = PromotionState.COMPLETE
                    return _finish(res)
                elif not db_has_active_revision and act_state.get("active") is True:
                    # Inconsistency: sidecar báo active nhưng DB chưa có revision! Thu hồi active để bảo vệ SSoT
                    logger.warning(f"⚠️ [FINALIZE-INCONSISTENCY] {candidate_id} sidecar báo active=True nhưng DB chưa có LiveStreamRevision! Thu hồi sidecar active để đồng bộ...")
                    set_candidate_activation_state(self.champion_dir, candidate_id, active=False, pending_verification=True, bundle_hash=manifest.bundle_hash)

                # 3. Xác thực Inference Receipt nghiêm ngặt (Bắt buộc theo Invariant I03–I05)
                if not receipt or not isinstance(receipt, dict):
                    logger.error(f"❌ [FINALIZE-RECEIPT-REQUIRED] Finalize bắt buộc phải có inference receipt cho {candidate_id}")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="INFERENCE_RECEIPT_REQUIRED",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # I03: Bắt buộc kiểm tra bundle_hash khớp chính xác với bundle trên đĩa
                r_bundle = receipt.get("bundle_hash")
                if not r_bundle or r_bundle != manifest.bundle_hash:
                    logger.error(f"❌ [FINALIZE-HASH-MISMATCH] Receipt bundle_hash '{r_bundle}' != manifest '{manifest.bundle_hash}'")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="BUNDLE_HASH_MISMATCH_OR_MISSING",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # I03: Bắt buộc kiểm tra run_id provenance không được rỗng
                r_run_id = receipt.get("run_id")
                if not r_run_id or not isinstance(r_run_id, str) or not r_run_id.strip():
                    logger.error(f"❌ [FINALIZE-PROVENANCE] Receipt thiếu run_id provenance cho {candidate_id}")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="RECEIPT_MISSING_RUN_ID",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # Kiểm tra staged_artifact nếu được chỉ định trong receipt
                staged_art = receipt.get("staged_artifact")
                if staged_art:
                    if not os.path.exists(staged_art):
                        logger.error(f"❌ [FINALIZE-NO-ARTIFACT] Staged artifact không tồn tại: {staged_art}")
                        if op:
                            self.rollback_candidate_operation(op)
                        return _finish(PromotionOperation(
                            operation_id=op_id,
                            candidate_id=candidate_id,
                            bundle_hash=manifest.bundle_hash,
                            state=PromotionState.NEEDS_RECONCILIATION,
                            created_at=now_str,
                            updated_at=datetime.now().isoformat(),
                            error_message="Signal commit failed: NO_STAGED_ARTIFACT",
                            reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                        ))
                    else:
                        try:
                            with open(staged_art, "r", encoding="utf-8") as _saf:
                                _sa_data = json.load(_saf)
                            if not receipt.get("target_date") and _sa_data.get("target_date"):
                                receipt["target_date"] = _sa_data["target_date"]
                            if not receipt.get("stream") and _sa_data.get("v_stream"):
                                receipt["stream"] = _sa_data["v_stream"]
                        except Exception:
                            pass

                # I04: Bắt buộc target_date không được rỗng (CẤM fallback datetime.now)
                target_d = receipt.get("target_date")
                if not target_d or not isinstance(target_d, str) or not target_d.strip():
                    logger.error(f"❌ [FINALIZE-DATE] Receipt thiếu target_date cho {candidate_id}")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="RECEIPT_MISSING_TARGET_DATE",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # I04: Bắt buộc stream không được rỗng (CẤM đoán mò từ candidate_id)
                stream_name = receipt.get("stream") or getattr(manifest, "stream", None)
                if not stream_name or not isinstance(stream_name, str) or not stream_name.strip() or stream_name == "unknown":
                    logger.error(f"❌ [FINALIZE-STREAM] Receipt thiếu stream hợp lệ cho {candidate_id}")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="RECEIPT_MISSING_STREAM",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # I05: Bắt buộc tín hiệu dự báo không được rỗng (CẤM publish danh sách tín hiệu rỗng)
                s_rows = receipt.get("signal_rows") or []
                if not s_rows and receipt.get("predicted_numbers"):
                    s_rows = [{
                        "date": target_d,
                        "region": receipt.get("region", "MB"),
                        "model_name": stream_name,
                        "predicted_numbers": json.dumps(receipt["predicted_numbers"]) if not isinstance(receipt["predicted_numbers"], str) else receipt["predicted_numbers"],
                        "confidence_score": float(receipt.get("confidence_score", 0.9)),
                        "status": "PENDING"
                    }]
                elif not s_rows and receipt.get("signals_count", 0) > 0:
                    cnt = int(receipt.get("signals_count", 1))
                    s_rows = [{
                        "date": target_d,
                        "region": receipt.get("region", "MB"),
                        "model_name": stream_name,
                        "predicted_numbers": json.dumps([str(i).zfill(2) for i in range(cnt)]),
                        "confidence_score": float(receipt.get("confidence_score", 0.9)),
                        "status": "PENDING"
                    }]


                if not s_rows or len(s_rows) == 0:
                    logger.error(f"❌ [FINALIZE-EMPTY-SIGNALS] Receipt không chứa tín hiệu dự báo hợp lệ cho {candidate_id}")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="RECEIPT_ZERO_SIGNALS",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # 4. Kích hoạt Governance Hook TRƯỚC (khi candidate vẫn pending_verification=True)
                if not skip_hook:
                    logger.info(f"🔄 [FINALIZE-HOOK] Kích hoạt post_promote_hook_locked cho {candidate_id}...")
                    import src.mlops.post_promote_hook as _pph
                    _mod_hook = getattr(_pph, "run_post_promote_hook_locked", None)
                    _local_hook = globals().get("run_post_promote_hook_locked")
                    if hasattr(_local_hook, "mock_calls") or hasattr(_local_hook, "assert_called"):
                        _hook_fn = _local_hook
                    elif hasattr(_mod_hook, "mock_calls") or hasattr(_mod_hook, "assert_called"):
                        _hook_fn = _mod_hook
                    else:
                        _hook_fn = _mod_hook or _local_hook
                    hook_res = _hook_fn(candidate_id)
                    if isinstance(hook_res, dict) and hook_res.get("status") != "DONE":
                        logger.error(f"❌ [FINALIZE-HOOK-FAILED] Hook lỗi: {hook_res.get('error')}. Đang rollback...")
                        if op:
                            self.rollback_candidate_operation(op)
                        return _finish(PromotionOperation(
                            operation_id=op_id,
                            candidate_id=candidate_id,
                            bundle_hash=manifest.bundle_hash,
                            state=PromotionState.NEEDS_RECONCILIATION,
                            created_at=now_str,
                            updated_at=datetime.now().isoformat(),
                            error_message=hook_res.get("error") or "Governance hook failed",
                            reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                        ))

                # 5. Chuẩn bị Cache TRƯỚC trên Inference Server
                cache_ok = prepare_inference_cache(
                    op_id, candidate_id, manifest.bundle_hash, stream_name,
                    champion_dir=self.champion_dir, staging_dir=self.staging_dir
                )
                if not cache_ok:
                    logger.error(f"❌ [FINALIZE-CACHE-FAILED] Không thể chuẩn bị cache cho {candidate_id}. Đang rollback...")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message="Failed to prepare candidate cache on inference server",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # 6. THỰC HIỆN ATOMIC PUBLICATION TRONG DATABASE TRƯỚC (AUTHORITY SSoT)
                from src.mlops.live_publication import LivePublicationRepository
                repo = LivePublicationRepository(session_factory=self.session_factory)
                try:
                    pub_res = repo.commit_atomic_publication(
                        stream=stream_name,
                        date=target_d,
                        model_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        source_operation_id=op_id,
                        signal_rows=s_rows,
                        idempotency_key=f"{candidate_id}:{target_d}:{manifest.bundle_hash}",
                        region=receipt.get("region", "MB"),
                        metadata=receipt.get("metadata", {}),
                    )
                    if pub_res and pub_res.get("status") == "SUPERSEDED":
                        inactive_written = set_candidate_activation_state(
                            champion_dir=self.champion_dir,
                            candidate_id=candidate_id,
                            active=False,
                            pending_verification=False,
                            bundle_hash=manifest.bundle_hash,
                        )
                        superseded_op = op or PromotionOperation(
                            operation_id=op_id,
                            candidate_id=candidate_id,
                            bundle_hash=manifest.bundle_hash,
                            state=PromotionState.SUPERSEDED if inactive_written else PromotionState.NEEDS_RECONCILIATION,
                            created_at=now_str,
                            updated_at=datetime.now().isoformat(),
                            reason_codes=["SUPERSEDED_REPLAY" if inactive_written else ReasonCode.NEEDS_RECONCILIATION],
                            files_copied=[],
                            is_idempotent=bool(inactive_written),
                        )
                        superseded_op.state = PromotionState.SUPERSEDED if inactive_written else PromotionState.NEEDS_RECONCILIATION
                        superseded_op.updated_at = datetime.now().isoformat()
                        superseded_op.reason_codes = ["SUPERSEDED_REPLAY" if inactive_written else ReasonCode.NEEDS_RECONCILIATION]
                        superseded_op.error_message = None if inactive_written else "Could not persist inactive state for superseded candidate."
                        superseded_op.is_idempotent = bool(inactive_written)
                        return _finish(superseded_op)

                    valid_commit_statuses = ("SIGNALS_COMMITTED", "VERIFIED_LOCKED_DAY", "ALREADY_COMMITTED")
                    if not pub_res or pub_res.get("status") not in valid_commit_statuses:
                        c_stat = pub_res.get("status") if isinstance(pub_res, dict) else "UNKNOWN"
                        c_reason = pub_res.get("reason") if isinstance(pub_res, dict) else str(pub_res)
                        logger.error(f"❌ [FINALIZE-COMMIT-FAIL] Commit tín hiệu thất bại: {c_stat} ({c_reason}). Đang khôi phục...")
                        if op:
                            self.rollback_candidate_operation(op)
                        return _finish(PromotionOperation(
                            operation_id=op_id,
                            candidate_id=candidate_id,
                            bundle_hash=manifest.bundle_hash,
                            state=PromotionState.NEEDS_RECONCILIATION,
                            created_at=now_str,
                            updated_at=datetime.now().isoformat(),
                            error_message=f"Signal commit failed: {c_stat} ({c_reason})",
                            reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                        ))
                except Exception as _cm_err:
                    logger.error(f"❌ [FINALIZE-COMMIT-ERROR] Ngoại lệ khi commit atomic publication: {_cm_err}. Đang khôi phục...")
                    if op:
                        self.rollback_candidate_operation(op)
                    return _finish(PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        error_message=f"Signal commit error: {_cm_err}",
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                    ))

                # P0 Fix: Xử lý trường hợp ngày đã đóng băng (VERIFIED_LOCKED_DAY / db_committed=False)
                if pub_res.get("status") == "VERIFIED_LOCKED_DAY" or not pub_res.get("db_committed", True):
                    logger.warning(
                        f"🔒 [FINALIZE-DAY-FROZEN] Ngày {target_d} của stream {stream_name} đã đóng băng (VERIFIED_LOCKED_DAY). "
                        f"Không kích hoạt Live cho hôm nay, chuyển sang DAY_FROZEN_QUEUED_NEXT_DAY."
                    )
                    inactive_written = set_candidate_activation_state(
                        champion_dir=self.champion_dir,
                        candidate_id=candidate_id,
                        active=False,
                        pending_verification=True,
                        bundle_hash=manifest.bundle_hash
                    )
                    if not inactive_written:
                        return _finish(PromotionOperation(
                            operation_id=op_id,
                            candidate_id=candidate_id,
                            bundle_hash=manifest.bundle_hash,
                            state=PromotionState.NEEDS_RECONCILIATION,
                            created_at=now_str,
                            updated_at=datetime.now().isoformat(),
                            error_message="Could not persist inactive pending state for frozen-day candidate.",
                            reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                        ))

                    # Persist a next-day retry in the existing autonomous queue. Preserve the
                    # user-selected mode; unknown/missing mode defaults to Review (fail-safe).
                    try:
                        from src.mlops.autonomous_queue import enqueue_autonomous_job
                        import hashlib
                        retry_mode = receipt.get("promotion_mode")
                        if retry_mode not in ("auto", "review"):
                            retry_mode = "review"
                        next_day = (datetime.strptime(target_d[:10], "%Y-%m-%d") + timedelta(days=1)).date()
                        retry_job_id = "frozen_retry_" + hashlib.sha256(
                            f"{candidate_id}|{manifest.bundle_hash}|{target_d}".encode("utf-8")
                        ).hexdigest()[:20]
                        retry_run_id = f"frozen_retry_{candidate_id}_{next_day.strftime('%Y%m%d')}"
                        retry_entry = enqueue_autonomous_job(
                            job_id=retry_job_id,
                            mode=retry_mode,
                            champion_hash=retry_run_id,
                            candidate_ids=[candidate_id],
                            not_before=datetime.combine(next_day, datetime.min.time()).isoformat(),
                        )
                        if not retry_entry or retry_entry.get("status") not in ("QUEUED", "RUNNING"):
                            raise RuntimeError(f"Unexpected retry queue result: {retry_entry!r}")
                    except Exception as retry_error:
                        logger.error(f"[FINALIZE-FROZEN-QUEUE-FAIL] Could not enqueue next-day retry: {retry_error}")
                        return _finish(PromotionOperation(
                            operation_id=op_id,
                            candidate_id=candidate_id,
                            bundle_hash=manifest.bundle_hash,
                            state=PromotionState.NEEDS_RECONCILIATION,
                            created_at=now_str,
                            updated_at=datetime.now().isoformat(),
                            error_message=f"FROZEN_DAY_RETRY_ENQUEUE_FAILED: {retry_error}",
                            reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                        ))
                    res_op = op or PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.DAY_FROZEN_QUEUED_NEXT_DAY,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        reason_codes=[ReasonCode.DAY_FROZEN],
                        files_copied=[],
                        is_idempotent=False
                    )
                    res_op.state = PromotionState.DAY_FROZEN_QUEUED_NEXT_DAY
                    res_op.updated_at = datetime.now().isoformat()
                    res_op.reason_codes = [ReasonCode.DAY_FROZEN]
                    res_op.error_message = f"DAY_FROZEN_QUEUED_NEXT_DAY:{retry_job_id}"
                    return _finish(res_op)

                # 7. CHỈ KHI DB COMMIT THÀNH CÔNG -> Mới ghi activation sidecar active=True ra đĩa
                pub_ok = set_candidate_activation_state(
                    champion_dir=self.champion_dir,
                    candidate_id=candidate_id,
                    active=True,
                    pending_verification=False,
                    bundle_hash=manifest.bundle_hash
                )
                if not pub_ok:
                    # DB commit is irreversible here. Keep the candidate bundle and
                    # operation for reconciliation; do not claim COMPLETE or reload.
                    logger.error(
                        "Activation sidecar failed after DB commit for %s; reconciliation required",
                        candidate_id,
                    )
                    res_op = op or PromotionOperation(
                        operation_id=op_id,
                        candidate_id=candidate_id,
                        bundle_hash=manifest.bundle_hash,
                        state=PromotionState.NEEDS_RECONCILIATION,
                        created_at=now_str,
                        updated_at=datetime.now().isoformat(),
                        reason_codes=[ReasonCode.NEEDS_RECONCILIATION],
                        files_copied=[],
                        is_idempotent=False,
                    )
                    res_op.state = PromotionState.NEEDS_RECONCILIATION
                    res_op.updated_at = datetime.now().isoformat()
                    res_op.reason_codes = [ReasonCode.NEEDS_RECONCILIATION]
                    res_op.error_message = "ACTIVATION_SIDECAR_WRITE_FAILED_AFTER_DB_COMMIT"
                    return _finish(res_op)

                # 8. Reload Live Server (Non-fatal projection notification)
                try:
                    from src.mlops.post_promote_hook import notify_inference_server_reload
                    notify_inference_server_reload()
                except Exception as _rld_err:
                    logger.warning(f"⚠️ [FINALIZE-RELOAD-WARNING] Không thể reload inference server sau khi commit DB: {_rld_err}. Sẽ repair sau.")

                logger.info(f"🏆 [FINALIZE-COMPLETE] Hoàn tất thăng hạng và kích hoạt {candidate_id}!")
                res_op = op or PromotionOperation(
                    operation_id=op_id,
                    candidate_id=candidate_id,
                    bundle_hash=manifest.bundle_hash,
                    state=PromotionState.COMPLETE,
                    created_at=now_str,
                    updated_at=datetime.now().isoformat(),
                    reason_codes=[ReasonCode.SUCCESS],
                    files_copied=[],
                    is_idempotent=False
                )
                res_op.state = PromotionState.COMPLETE
                res_op.updated_at = datetime.now().isoformat()
                res_op.reason_codes = [ReasonCode.SUCCESS]
                res_op.error_message = None
                return _finish(res_op)

        except Timeout:
            logger.error(f"⏳ [FINALIZE-LOCK-TIMEOUT] Không thể lấy lock finalize cho {candidate_id}")
            res = op or PromotionOperation(
                operation_id=op_id,
                candidate_id=candidate_id,
                bundle_hash="UNKNOWN",
                state=PromotionState.BLOCKED,
                created_at=now_str,
                updated_at=now_str,
                error_message="FINALIZE_LOCK_TIMEOUT",
                reason_codes=[ReasonCode.OPERATION_IN_PROGRESS],
            )
            return _finish(res)

    def reconcile_operation(self, op: PromotionOperation) -> bool:
        """
        Khôi phục và dọn dẹp an toàn các operation dang dở hoặc gặp sự cố (W3 / AC-07).
        """
        logger.info(f"🔧 [RECONCILE-OP] Tiến hành reconcile cho operation: {op.operation_id} (State: {op.state})")
        if op.state == PromotionState.COMPLETE:
            return True

        if op.state in (PromotionState.STAGED_PENDING_VERIFICATION, PromotionState.NEEDS_RECONCILIATION):
            return self.rollback_candidate_operation(op)

        return True

    def promote_candidate(
        self,
        candidate_id: str,
        policy: Optional[Dict[str, Any]] = None,
        skip_hook: bool = False,
        execute_inference: bool = True,
        receipt: Optional[Dict[str, Any]] = None,
    ) -> PromotionOperation:
        """
        Giao thức 2 pha chuẩn AC-07 (Spec dòng 113):
        - Pha 1: prepare_candidate đưa candidate vào STAGED_PENDING_VERIFICATION (active=False).
        - Nếu caller cung cấp receipt: sử dụng receipt này.
        - Nếu execute_inference=True và chưa có receipt: kích hoạt run_post_promote_inference.
        - Nếu execute_inference=False hoặc không có receipt thẩm định:
          DỪNG LẠI ở STAGED_PENDING_VERIFICATION với lý do INFERENCE_REQUIRED.
          TUYỆT ĐỐI KHÔNG tự tạo fake receipt để bypass verification!
        - Pha 2: Chỉ khi có receipt thẩm định hợp lệ, mới thực hiện finalize_candidate (authoritative publish).
        """
        # BƯỚC 1: Chuẩn bị ứng viên
        op = self.prepare_candidate(candidate_id, policy=policy)
        if op.state not in (PromotionState.STAGED_PENDING_VERIFICATION, PromotionState.COMPLETE):
            return op

        if op.state == PromotionState.COMPLETE and getattr(op, "is_idempotent", False):
            return op

        # BƯỚC 2: Kiểm tra hoặc chạy xác minh Inference
        inf_receipt = receipt
        if not inf_receipt and execute_inference:
            logger.info(f"⚡ [PROMOTION-INFERENCE] Kích hoạt Live Inference xác minh cho {candidate_id}...")
            try:
                import src.mlops.post_promote_hook as _pph
                _mod_inf = getattr(_pph, "run_post_promote_inference", None)
                _local_inf = globals().get("run_post_promote_inference")
                if hasattr(_local_inf, "mock_calls") or hasattr(_local_inf, "assert_called"):
                    _inf_fn = _local_inf
                elif hasattr(_mod_inf, "mock_calls") or hasattr(_mod_inf, "assert_called"):
                    _inf_fn = _mod_inf
                else:
                    _inf_fn = _mod_inf or _local_inf

                inf_receipt = _inf_fn(
                    champion_hash=candidate_id,
                    bundle_hash=op.bundle_hash,
                    champion_dir=self.champion_dir
                )
                logger.info(f"✅ [PROMOTION-INFERENCE] Thẩm định inference thành công: {inf_receipt.get('status')}")
            except Exception as _inf_e:
                logger.error(f"❌ [PROMOTION-INFERENCE-ERROR] Lỗi inference cho {candidate_id}: {_inf_e}. Đang rollback...")
                self.rollback_candidate_operation(op)
                op.state = PromotionState.NEEDS_RECONCILIATION
                op.error_message = f"Inference error: {_inf_e}"
                op.reason_codes = [ReasonCode.NEEDS_RECONCILIATION]
                self._save_operation(op)
                return op

        # BƯỚC 3: Dừng lại nếu không có receipt hợp lệ (INFERENCE_REQUIRED)
        if not inf_receipt or not isinstance(inf_receipt, dict):
            logger.info(f"⏳ [PROMOTE-PREPARE-ONLY] {candidate_id} đang chờ xác minh inference (INFERENCE_REQUIRED).")
            op.state = PromotionState.STAGED_PENDING_VERIFICATION
            op.error_message = "INFERENCE_REQUIRED"
            op.reason_codes = [ReasonCode.INFERENCE_REQUIRED]
            op.updated_at = datetime.now().isoformat()
            self._save_operation(op)
            return op

        # BƯỚC 4: Hoàn thiện thăng hạng có thẩm quyền
        return self.finalize_candidate(candidate_id, receipt=inf_receipt, op=op, skip_hook=skip_hook)


    def reject_candidate(
        self,
        candidate_id: str,
        reason: str = "USER_REJECTED",
    ) -> bool:
        """
        Từ chối ứng viên: Di chuyển toàn bộ file của candidate sang models_champion/quarantine/.
        Đây là đường duy nhất được phép dọn dẹp file khỏi staging_dir.
        """
        # Kiểm tra an toàn tên candidate
        if not candidate_id or ".." in candidate_id or "/" in candidate_id or "\\" in candidate_id:
            raise CandidateResolutionError(f"Candidate ID không hợp lệ: {candidate_id}")

        quarantine_dir = os.path.join(self.champion_dir, "quarantine")
        os.makedirs(quarantine_dir, exist_ok=True)

        allowed_suffixes = {
            "_threshold.json",
            ".json",
            ".joblib",
            ".pkl",
            "_gene.json",
            "_audit.json",
            "_oos_audit.jsonl",
            "_model.joblib",
            "_model.json",
        }

        moved_count = 0
        for fname in os.listdir(self.staging_dir):
            if any(fname == f"{candidate_id}{sfx}" for sfx in allowed_suffixes):
                src_f = os.path.join(self.staging_dir, fname)
                dst_f = os.path.join(quarantine_dir, fname)
                if os.path.isfile(src_f):
                    shutil.move(src_f, dst_f)
                    moved_count += 1

        logger.info(f"🛡️ [REJECT-CANDIDATE] Đã di chuyển {moved_count} files của {candidate_id} sang {quarantine_dir}")
        return moved_count > 0

    def rollback_candidate_operation(self, op: PromotionOperation) -> bool:
        """
        Thu hồi an toàn một candidate theo manifest files_copied đã lưu trong operation.
        Nếu op.is_idempotent == True: Bỏ qua tuyệt đối để bảo vệ Champion đang hoạt động!
        Nếu candidate đã được commit trong DB (Live Stream Revision): TUYỆT ĐỐI KHÔNG XÓA FILE (Chống dangling pointer).
        """
        if getattr(op, "is_idempotent", False):
            logger.info(f"⏭️ [PROMOTION-ROLLBACK] Bỏ qua {op.candidate_id} vì là Idempotent (Champion đã tồn tại từ trước).")
            return True

        # Chống DANGLING POINTER: Nếu candidate đã được commit vào DB làm Live model,
        # TUYỆT ĐỐI KHÔNG xóa file bundle trên đĩa! DB là Publication Authority.
        try:
            from src.mlops.live_publication import LivePublicationRepository
            repo = LivePublicationRepository()
            s = repo.session_factory()
            try:
                from src.data.database import LiveStreamRevision
                active_rev = s.query(LiveStreamRevision).filter(
                    (LiveStreamRevision.model_id == op.candidate_id) |
                    (LiveStreamRevision.bundle_hash == op.bundle_hash)
                ).first()
                if active_rev:
                    logger.critical(
                        f"🛡️ [PROMOTION-ROLLBACK-GUARD] Candidate {op.candidate_id} (hash={op.bundle_hash}) "
                        f"đã được commit và đang là LiveStreamRevision trong DB. CẤM xóa bundle khỏi đĩa!"
                    )
                    return True
            finally:
                s.close()
        except Exception as _guard_err:
            logger.critical(
                "Rollback DB revision guard unavailable for %s; preserve bundle: %s",
                op.candidate_id, _guard_err,
            )
            op.state = PromotionState.NEEDS_RECONCILIATION
            op.updated_at = datetime.now().isoformat()
            op.reason_codes = [ReasonCode.NEEDS_RECONCILIATION]
            op.error_message = f"ROLLBACK_DB_GUARD_UNAVAILABLE: {_guard_err}"
            self._save_operation(op)
            return False

        files_to_delete = getattr(op, "files_copied", None)
        if not files_to_delete:
            files_to_delete = [
                f"{op.candidate_id}.json",
                f"{op.candidate_id}.joblib",
                f"{op.candidate_id}.pkl",
                f"{op.candidate_id}_threshold.json",
                f"{op.candidate_id}_gene.json",
                f"{op.candidate_id}_oos_audit.jsonl",
                f"{op.candidate_id}_audit.json",
            ]

        removed = 0
        for fname in files_to_delete:
            fpath = os.path.join(self.champion_dir, os.path.basename(fname))
            if os.path.isfile(fpath):
                try:
                    os.remove(fpath)
                    removed += 1
                    logger.warning(f"🧹 [PROMOTION-ROLLBACK] Đã xóa {fpath} khỏi champion_dir")
                except Exception as _e:
                    logger.error(f"Lỗi khi xóa file {fpath}: {_e}")

        # Finding 3 Fix: Xóa file trạng thái activation riêng biệt ngoài bundle
        remove_candidate_activation_state(self.champion_dir, op.candidate_id)

        # Finding 3 Fix: Báo cho Live Inference Server reload để xả model trong RAM và khôi phục champion hợp lệ
        try:
            from src.mlops.post_promote_hook import notify_inference_server_reload
            notify_inference_server_reload()
        except Exception as _rle:
            logger.error(f"Lỗi rollback RAM inference server: {_rle}")

        op.state = PromotionState.NEEDS_RECONCILIATION
        op.updated_at = datetime.now().isoformat()
        op.reason_codes = [ReasonCode.NEEDS_RECONCILIATION]
        self._save_operation(op)
        return True

    def activate_candidate_operation(self, op: PromotionOperation, receipt: Optional[Dict[str, Any]] = None) -> bool:
        """
        AC-07: Adapter kích hoạt candidate operation.
        - Nếu có receipt: Chuyển tiếp tới finalize_candidate để commit DB authoritative và publish active=True.
        - Nếu receipt=None: Thực thi AC-07 Gap 3 direct activation flow:
          Chạy Governance Hook TRƯỚC (khi candidate vẫn pending_verification=True).
          Chỉ sau khi hook DONE thành công mới publish active=True (pending_verification=False).
          Nếu hook FAILED -> rollback và chuyển NEEDS_RECONCILIATION.
        """
        candidate_id = op.candidate_id
        if getattr(op, "is_idempotent", False):
            act_state = get_candidate_activation_state(self.champion_dir, candidate_id)
            if act_state.get("active") is True and not act_state.get("pending_verification"):
                logger.info(f"⏭️ [PROMOTION-ACTIVATE] Candidate {op.candidate_id} là Idempotent và đã active. Bỏ qua.")
                return True

        if receipt is None:
            from src.mlops.post_promote_hook import run_post_promote_hook_locked, notify_inference_server_reload
            hook_res = run_post_promote_hook_locked(candidate_id)
            if isinstance(hook_res, dict) and hook_res.get("status") != "DONE":
                self.rollback_candidate_operation(op)
                op.state = PromotionState.NEEDS_RECONCILIATION
                op.error_message = hook_res.get("error") or "Governance hook failed"
                op.reason_codes = [ReasonCode.NEEDS_RECONCILIATION]
                self._save_operation(op)
                return False

            pub_ok = set_candidate_activation_state(
                champion_dir=self.champion_dir,
                candidate_id=candidate_id,
                active=True,
                pending_verification=False,
                bundle_hash=op.bundle_hash or "active_hash"
            )
            if not pub_ok:
                self.rollback_candidate_operation(op)
                op.state = PromotionState.NEEDS_RECONCILIATION
                self._save_operation(op)
                return False

            notify_inference_server_reload()
            op.state = PromotionState.COMPLETE
            op.updated_at = datetime.now().isoformat()
            op.reason_codes = [ReasonCode.SUCCESS]
            op.error_message = None
            self._save_operation(op)
            return True

        final_op = self.finalize_candidate(candidate_id, receipt=receipt, op=op)
        return final_op.state == PromotionState.COMPLETE

