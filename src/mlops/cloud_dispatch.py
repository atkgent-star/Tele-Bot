# -*- coding: utf-8 -*-
"""
cloud_dispatch.py — Cloud Dispatch Coordinator & Resilient State Machine (PR3a, PR3b)
=====================================================================================
Quản lý tập trung mọi hoạt động gửi lệnh huấn luyện lên Cloud GPU Hub:
1. Bảo vệ bằng FileLock liên tiến trình (cache/cloud_dispatch.lock).
2. Schema Version 2 bền vững cho cloud_job_state.json, tự động migrate từ v1.
3. Durable Intent Reservation: Ngăn chặn race condition giữa manual API và Scheduler (AC-08).
4. Xác thực phản hồi Hub nghiêm ngặt (T3.3).
5. Xử lý timeout/mất kết nối bất định: Chuyển sang SUBMIT_UNKNOWN và kích hoạt Reconcile (AC-09).
"""

import os
import json
import uuid
import logging
import requests
from datetime import datetime
from typing import Dict, List, Optional, Callable, Any
from filelock import FileLock, Timeout

from src.mlops.pipeline_contracts import (
    CloudDispatchStatus,
    CloudDispatchIntent,
    validate_dispatch_transition,
)

logger = logging.getLogger(__name__)

ACTIVE_DISPATCH_STATUSES = {
    CloudDispatchStatus.RESERVED.value,
    CloudDispatchStatus.SUBMITTING.value,
    CloudDispatchStatus.SUBMIT_UNKNOWN.value,
    CloudDispatchStatus.PENDING.value,
    CloudDispatchStatus.RUNNING.value,
    CloudDispatchStatus.DOWNLOADING.value,
    "NEEDS_RECONCILIATION",
}

TERMINAL_DISPATCH_STATUSES = {
    CloudDispatchStatus.COMPLETE.value,
    CloudDispatchStatus.RETRYABLE_FAILED.value,
    "FAILED",
    "COMPLETED",
    "REJECTED",
    "DONE",
    "AUDIT_QUEUED",
    "COMPLETED_NO_CHAMP",
}


class CloudDispatchConflictError(Exception):
    """Lỗi xung đột khi có một dispatch job đang active."""
    pass


class CloudDispatchValidationError(Exception):
    """Lỗi dữ liệu phản hồi từ Cloud GPU Hub không hợp lệ."""
    pass


class CloudDispatchCoordinator:
    """
    Điều phối viên điều phối Cloud Train duy nhất (SSoT cho Cloud Dispatch).
    """

    def __init__(
        self,
        state_file: Optional[str] = None,
        lock_file: Optional[str] = None,
        lock_timeout: float = 10.0,
    ):
        self.state_file = state_file or os.environ.get("CLOUD_STATE_FILE", "cloud_job_state.json")
        self.lock_file = lock_file or os.environ.get("CLOUD_DISPATCH_LOCK_FILE", "cache/cloud_dispatch.lock")
        self.lock_timeout = lock_timeout

        os.makedirs(os.path.dirname(os.path.abspath(self.lock_file)), exist_ok=True)
        self.lock = FileLock(self.lock_file, timeout=self.lock_timeout)

    def load_state(self) -> dict:
        """Đọc state bền vững từ disk, tự động migrate schema v1 lên v2."""
        with self.lock:
            if not os.path.exists(self.state_file):
                return self._default_state_v2()

            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            except Exception as e:
                raise CloudDispatchValidationError(
                    f"Không thể đọc cloud state {self.state_file}; chặn dispatch để tránh gửi trùng"
                ) from e

            return self._migrate_to_v2(raw)

    def _default_state_v2(self) -> dict:
        return {
            "schema_version": 2,
            "last_job_id": None,
            "master_job_id": None,
            "shards": {},
            "status": "NOT_FOUND",
            "dispatch_status": CloudDispatchStatus.COMPLETE.value,
            "active_intent": None,
            "error": None,
            "last_dispatched_date": None,
            "last_dispatched_at": None,
            "processed_jobs": [],
            "history": [],
        }

    def _migrate_to_v2(self, raw: dict) -> dict:
        """Migrate state từ schema v1 sang schema v2."""
        if raw.get("schema_version") == 2:
            migrated = dict(raw)
            shards = dict(raw.get("shards", {}))
            if any(st == "COMPLETED_NEW_CHAMP" for st in shards.values()):
                migrated["shards"] = {
                    sid: "LEGACY_UNVERIFIED" if st == "COMPLETED_NEW_CHAMP" else st
                    for sid, st in shards.items()
                }
                migrated["dispatch_status"] = "NEEDS_RECONCILIATION"
                migrated["status"] = "NEEDS_RECONCILIATION"
            return migrated

        migrated = self._default_state_v2()
        migrated["last_job_id"] = raw.get("last_job_id")
        migrated["master_job_id"] = raw.get("master_job_id")
        migrated["shards"] = raw.get("shards", {})
        migrated["status"] = raw.get("status", "NOT_FOUND")
        migrated["error"] = raw.get("error")
        migrated["last_dispatched_date"] = raw.get("last_dispatched_date")
        migrated["last_dispatched_at"] = raw.get("last_dispatched_at")
        migrated["processed_jobs"] = raw.get("processed_jobs", [])

        # Suy luận dispatch_status từ status cũ
        old_status = raw.get("status")
        if old_status in ("COMPLETED", "DONE", "REJECTED", "COMPLETED_NEW_CHAMP", "COMPLETED_NO_CHAMP"):
            migrated["dispatch_status"] = CloudDispatchStatus.COMPLETE.value
        elif old_status == "RUNNING":
            migrated["dispatch_status"] = CloudDispatchStatus.RUNNING.value
        elif old_status == "PENDING":
            migrated["dispatch_status"] = CloudDispatchStatus.PENDING.value
        elif old_status in ("FAILED", "ERROR"):
            migrated["dispatch_status"] = CloudDispatchStatus.RETRYABLE_FAILED.value
        else:
            migrated["dispatch_status"] = CloudDispatchStatus.COMPLETE.value

        if any(st == "COMPLETED_NEW_CHAMP" for st in migrated["shards"].values()):
            migrated["shards"] = {
                sid: "LEGACY_UNVERIFIED" if st == "COMPLETED_NEW_CHAMP" else st
                for sid, st in migrated["shards"].items()
            }
            migrated["dispatch_status"] = "NEEDS_RECONCILIATION"
            migrated["status"] = "NEEDS_RECONCILIATION"
        return migrated

    def save_state(self, state: dict) -> None:
        """Ghi atomic state v2 ra disk."""
        with self.lock:
            # Bảo toàn marker artifact khi snapshot khác thiếu field.
            if os.path.exists(self.state_file):
                try:
                    with open(self.state_file, "r", encoding="utf-8") as f:
                        old = json.load(f)
                        state["processed_jobs"] = sorted(
                            set(old.get("processed_jobs", [])) | set(state.get("processed_jobs", []))
                        )
                        state["processed_outcomes"] = {
                            **state.get("processed_outcomes", {}),
                            **old.get("processed_outcomes", {}),
                        }
                except Exception:
                    pass

            state["schema_version"] = 2
            tmp_p = f"{self.state_file}.tmp"
            try:
                with open(tmp_p, "w", encoding="utf-8") as f:
                    json.dump(state, f, indent=2, ensure_ascii=False)
                os.replace(tmp_p, self.state_file)
            except Exception as e:
                logger.error(f"Lỗi ghi atomic state file {self.state_file}: {e}")
                if os.path.exists(tmp_p):
                    try:
                        os.remove(tmp_p)
                    except Exception:
                        pass
                raise

    def update_state(self, mutate: Callable[[dict], Any]) -> dict:
        """Read-modify-write nguyên tử cho webhook/poller/5 artifact workers."""
        with self.lock:
            state = self.load_state()
            if mutate(state) is not False:
                self.save_state(state)
            return state

    def reserve_intent(
        self,
        slot_key: str,
        idempotency_key: str,
        payload: Optional[dict] = None,
    ) -> CloudDispatchIntent:
        """
        T3.2 / AC-08: Đặt chỗ ý định dispatch bền vững (Durable Intent Reservation).
        - Nếu cùng slot_key hoặc idempotency_key đang active -> Idempotent (trả lại intent cũ).
        - Nếu có intent active khác -> CloudDispatchConflictError (409).
        """
        with self.lock:
            state = self.load_state()
            current_status = state.get("dispatch_status")
            active_intent_data = state.get("active_intent")

            # Kiểm tra active job / intent
            is_active = current_status in ACTIVE_DISPATCH_STATUSES
            # Cũng kiểm tra nếu shards còn chạy
            shards = state.get("shards", {})
            if shards and any(st not in TERMINAL_DISPATCH_STATUSES for st in shards.values()):
                is_active = True

            if is_active:
                if active_intent_data:
                    active_idem = active_intent_data.get("idempotency_key")
                    # Nếu có idempotency_key và TRÙNG KHỚP -> Idempotent
                    if idempotency_key and active_idem == idempotency_key:
                        logger.info(f"⏭️ [CLOUD-DISPATCH-IDEMPOTENT] Khớp idempotency_key ({idempotency_key}).")
                        return CloudDispatchIntent(**active_intent_data)
                    # Nếu cả hai đều không chỉ định idempotency_key nhưng trùng slot_key
                    if not idempotency_key and not active_idem and active_intent_data.get("slot_key") == slot_key:
                        logger.info(f"⏭️ [CLOUD-DISPATCH-IDEMPOTENT] Khớp slot_key ({slot_key}).")
                        return CloudDispatchIntent(**active_intent_data)

                # Khác key hoặc request mới trong khi job cũ đang chạy -> Xung đột!
                raise CloudDispatchConflictError(
                    f"Có job Cloud đang active (status={current_status}, master={state.get('master_job_id')}). Không thể gửi thêm!"
                )

            now_str = datetime.now().isoformat()
            intent_id = f"intent_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

            intent = CloudDispatchIntent(
                intent_id=intent_id,
                slot_key=slot_key,
                status=CloudDispatchStatus.RESERVED,
                created_at=now_str,
                updated_at=now_str,
            )

            intent_dict = intent.model_dump()
            intent_dict["idempotency_key"] = idempotency_key
            intent_dict["payload"] = payload or {}

            state["dispatch_status"] = CloudDispatchStatus.RESERVED.value
            state["active_intent"] = intent_dict
            state["error"] = None
            self.save_state(state)

            logger.info(f"📋 [CLOUD-DISPATCH-RESERVED] Đã đặt chỗ intent {intent_id} cho slot {slot_key}")
            return intent

    def submit_dispatched_job(
        self,
        intent_id: str,
        submit_fn: Callable[[], dict],
    ) -> CloudDispatchIntent:
        """
        T3.2, T3.3, T3.4 / AC-08, AC-09:
        Thực thi gửi lệnh dispatch lên Cloud GPU Hub và chuyển đổi trạng thái:
        - SUBMITTING -> PENDING (Thành công)
        - SUBMITTING -> SUBMIT_UNKNOWN (Timeout / Mạng bất định)
        - SUBMITTING -> SUBMIT_UNKNOWN nếu chưa chứng minh được Hub chưa nhận job
        """
        # 1. Chuyển trạng thái sang SUBMITTING
        with self.lock:
            state = self.load_state()
            active_intent = state.get("active_intent")
            if (not active_intent or active_intent.get("intent_id") != intent_id
                    or state.get("dispatch_status") != CloudDispatchStatus.RESERVED.value):
                raise CloudDispatchConflictError(
                    f"Intent {intent_id} không còn ở trạng thái RESERVED; không gửi lại lên Hub"
                )

            active_intent["status"] = CloudDispatchStatus.SUBMITTING.value
            active_intent["updated_at"] = datetime.now().isoformat()
            state["dispatch_status"] = CloudDispatchStatus.SUBMITTING.value
            state["status"] = "SUBMITTING"
            state["active_intent"] = active_intent
            self.save_state(state)

        # 2. Thực thi submit_fn ngoài lock để không nghẽn các đọc trạng thái khác
        try:
            logger.info(f"🚀 [CLOUD-DISPATCH-SUBMITTING] Đang gửi job cho intent {intent_id}...")
            result = submit_fn()
        except Exception as exc:
            # Xử lý lỗi Timeout / Mất kết nối bất định (AC-09)
            err_str = str(exc)
            with self.lock:
                state = self.load_state()
                active_intent = state.get("active_intent") or {}
                now_str = datetime.now().isoformat()

                # submit_fn có thể đã tới Hub trước bất kỳ lỗi client nào.
                logger.error("Cloud submit result unknown for intent %s: %s", intent_id, exc)
                target_status = CloudDispatchStatus.SUBMIT_UNKNOWN

                active_intent["status"] = target_status.value
                active_intent["updated_at"] = now_str
                active_intent["error"] = err_str

                state["dispatch_status"] = target_status.value
                state["status"] = target_status.value
                state["error"] = err_str
                state["active_intent"] = active_intent
                self.save_state(state)

            raise exc

        # 3. Validate phản hồi từ Hub (T3.3)
        if not isinstance(result, dict):
            msg = f"Phản hồi từ Hub không phải là dictionary: {type(result)}"
            self._mark_unknown(intent_id, msg)
            raise CloudDispatchValidationError(msg)

        shards = result.get("shards") or ([result.get("job_id")] if result.get("job_id") else [])
        if (not isinstance(shards, list) or not shards
                or not all(isinstance(s, str) and s.strip() for s in shards)
                or len(set(shards)) != len(shards)):
            msg = f"Danh sách shards trả về từ Hub không hợp lệ: {shards}"
            self._mark_unknown(intent_id, msg)
            raise CloudDispatchValidationError(msg)

        first_shard = result.get("job_id") or shards[0]
        master_id = result.get("master_job_id") or first_shard
        if (not isinstance(first_shard, str) or first_shard not in shards
                or not isinstance(master_id, str) or not master_id.strip()):
            msg = "Phản hồi Hub có job_id/master_job_id không hợp lệ hoặc mâu thuẫn shards"
            self._mark_unknown(intent_id, msg)
            raise CloudDispatchValidationError(msg)

        # 4. Ghi nhận thành công PENDING
        with self.lock:
            state = self.load_state()
            now_dt = datetime.now()
            now_str = now_dt.isoformat()
            today_str = now_dt.strftime("%Y-%m-%d")

            active_intent = state.get("active_intent") or {}
            active_intent["status"] = CloudDispatchStatus.PENDING.value
            active_intent["master_job_id"] = master_id
            active_intent["shards"] = {sid: "PENDING" for sid in shards}
            active_intent["updated_at"] = now_str

            state["dispatch_status"] = CloudDispatchStatus.PENDING.value
            state["status"] = "PENDING"
            state["master_job_id"] = master_id
            state["last_job_id"] = first_shard
            state["shards"] = {sid: "PENDING" for sid in shards}
            state["error"] = None
            state["last_dispatched_date"] = today_str
            state["last_dispatched_at"] = now_str
            state["active_intent"] = active_intent

            self.save_state(state)

        logger.info(f"✅ [CLOUD-DISPATCH-SUCCESS] Đã gửi job thành công! Master: {master_id}, {len(shards)} shards.")
        return CloudDispatchIntent(**active_intent)

    def _mark_unknown(self, intent_id: str, error_msg: str) -> None:
        with self.lock:
            state = self.load_state()
            active_intent = state.get("active_intent") or {}
            if active_intent.get("intent_id") != intent_id:
                raise CloudDispatchConflictError("Intent đã thay đổi trước khi ghi SUBMIT_UNKNOWN")
            active_intent["status"] = CloudDispatchStatus.SUBMIT_UNKNOWN.value
            active_intent["updated_at"] = datetime.now().isoformat()
            active_intent["error"] = error_msg

            state["dispatch_status"] = CloudDispatchStatus.SUBMIT_UNKNOWN.value
            state["status"] = CloudDispatchStatus.SUBMIT_UNKNOWN.value
            state["error"] = error_msg
            state["active_intent"] = active_intent
            self.save_state(state)

    def reconcile_active_jobs(self, hub_query_fn: Callable[[], dict]) -> bool:
        """
        AC-09 / T3.4: Reconcile phục hồi khi state đang ở SUBMIT_UNKNOWN/SUBMITTING.
        """
        with self.lock:
            state = self.load_state()
            if state.get("dispatch_status") not in {
                CloudDispatchStatus.SUBMIT_UNKNOWN.value,
                CloudDispatchStatus.SUBMITTING.value,
            }:
                return False

            try:
                res = hub_query_fn()
            except Exception as e:
                logger.warning(f"Reconcile query Hub thất bại: {e}")
                return False

            if not isinstance(res, dict) or type(res.get("exists")) is not bool:
                logger.warning("Hub reconcile response không đủ bằng chứng: %r", res)
                return False
            if res["exists"]:
                master_id = res.get("master_job_id") or state.get("master_job_id")
                shards = res.get("shards") or state.get("shards") or {}
                if (not isinstance(master_id, str) or not master_id.strip()
                        or not isinstance(shards, dict) or not shards
                        or not all(isinstance(sid, str) and sid.strip() for sid in shards)):
                    logger.warning("Hub reconcile thiếu master/shard IDs; giữ trạng thái bất định")
                    return False
                # Xác định status từ shards
                statuses = list(shards.values()) if shards else []
                new_status = CloudDispatchStatus.RUNNING.value if "RUNNING" in statuses else CloudDispatchStatus.PENDING.value

                state["dispatch_status"] = new_status
                state["status"] = new_status
                state["master_job_id"] = master_id
                state["shards"] = shards
                state["error"] = None
                state["last_reconciled_at"] = datetime.now().isoformat()
                active_intent = state.get("active_intent") or {}
                active_intent.update({
                    "status": new_status,
                    "master_job_id": master_id,
                    "shards": shards,
                    "updated_at": state["last_reconciled_at"],
                })
                state["active_intent"] = active_intent
                self.save_state(state)
                logger.info(f"🎉 [RECONCILE-SUCCESS] Đã phục hồi SUBMIT_UNKNOWN thành công sang {new_status} (master={master_id})")
                return True
            else:
                state["dispatch_status"] = CloudDispatchStatus.RETRYABLE_FAILED.value
                state["status"] = "FAILED"
                state["error"] = "Hub xác nhận job không tồn tại sau submit timeout"
                state["last_reconciled_at"] = datetime.now().isoformat()
                active_intent = state.get("active_intent") or {}
                active_intent["status"] = CloudDispatchStatus.RETRYABLE_FAILED.value
                active_intent["updated_at"] = state["last_reconciled_at"]
                state["active_intent"] = active_intent
                self.save_state(state)
                logger.warning(f"⚠️ [RECONCILE-FAILED] Hub xác nhận job không tồn tại. Đã chuyển sang RETRYABLE_FAILED.")
                return False
