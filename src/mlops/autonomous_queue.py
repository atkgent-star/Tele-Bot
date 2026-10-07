# -*- coding: utf-8 -*-
"""
autonomous_queue.py — Persistent FIFO Queue cho Autonomous Closed-Loop Pipeline (AC-13 / P0)
========================================================================================
Quản lý hàng đợi bền vững cho các chu trình thẩm định tự động:
1. Chống mất lượt khi 5 Shards Kaggle tải về cùng lúc hoặc hệ thống restart.
2. An toàn đa tiến trình qua FileLock (cache/autonomous_queue.lock).
3. Hỗ trợ Worker tự động Drain toàn bộ hàng đợi trước khi giải phóng lock.
"""

import os
import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple, Set
from filelock import FileLock

logger = logging.getLogger(__name__)

QUEUE_FILE = os.path.join("cache", "autonomous_pipeline_queue.json")
QUEUE_LOCK_FILE = os.path.join("cache", "autonomous_pipeline_queue.lock")


def _read_queue_locked() -> List[Dict[str, Any]]:
    """Đọc danh sách hàng đợi dưới sự bảo vệ của lock (đã được acquire)."""
    if not os.path.exists(QUEUE_FILE):
        return []
    try:
        with open(QUEUE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception as e:
        logger.warning(f"[AUTONOMOUS-QUEUE] Lỗi đọc {QUEUE_FILE}: {e}")
        return []


def _write_queue_locked(queue: List[Dict[str, Any]]):
    """Ghi danh sách hàng đợi nguyên tử dưới sự bảo vệ của lock."""
    tmp = f"{QUEUE_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(queue, f, indent=2, ensure_ascii=False)
    os.replace(tmp, QUEUE_FILE)


def enqueue_autonomous_job(
    job_id: Optional[str],
    mode: str = "review",
    champion_hash: str = "",
    candidate_ids: Optional[List[str]] = None,
    not_before: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Đưa một job thẩm định tự động vào hàng đợi bền vững (AC-13 / P0).
    Nếu job_id đã có trong queue ở trạng thái QUEUED hoặc RUNNING, cập nhật mode mới nhất.
    """
    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()

        # Kiểm tra trùng lặp
        if job_id:
            for item in queue:
                if item.get("job_id") == job_id and item.get("status") in ("QUEUED", "RUNNING"):
                    logger.info(f"🔄 [AUTONOMOUS-QUEUE] Job {job_id} đã có trong hàng đợi ({item['status']}), cập nhật mode={mode}")
                    item["mode"] = mode
                    if candidate_ids:
                        item["candidate_ids"] = candidate_ids
                    if not_before:
                        item["not_before"] = not_before
                    _write_queue_locked(queue)
                    return item

        entry = {
            "job_id": job_id,
            "mode": mode,
            "champion_hash": champion_hash,
            "candidate_ids": candidate_ids,
            "not_before": not_before,
            "enqueued_at": datetime.now().isoformat(),
            "status": "QUEUED",
            "retries": 0,
        }
        queue.append(entry)
        _write_queue_locked(queue)
        logger.info(f"📥 [AUTONOMOUS-QUEUE] Đã đưa job {job_id} vào hàng đợi (mode={mode})")
        return entry


def recover_stale_jobs(max_running_seconds: float = 3600.0) -> int:
    """
    Khôi phục các job bị kẹt ở trạng thái RUNNING quá lâu (do process crash/restart).
    Chuyển chúng trở lại QUEUED và tăng số lần retries (tối đa 3 lần).
    Nếu vượt quá 3 lần retries, chuyển thành FAILED và BẮT BUỘC ghi xuống đĩa bền vững.
    """
    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()
        recovered = 0
        modified = False
        now = datetime.now()
        for item in queue:
            if item.get("status") == "RUNNING":
                started_at_str = item.get("started_at")
                is_stale = False
                if started_at_str:
                    try:
                        started_dt = datetime.fromisoformat(started_at_str)
                        if (now - started_dt).total_seconds() > max_running_seconds:
                            is_stale = True
                    except Exception:
                        is_stale = True
                else:
                    is_stale = True

                if is_stale:
                    retries = item.get("retries", 0)
                    if retries < 3:
                        item["status"] = "QUEUED"
                        item["retries"] = retries + 1
                        item["recovered_at"] = now.isoformat()
                        logger.warning(
                            f"♻️ [AUTONOMOUS-QUEUE] Khôi phục stale job {item.get('job_id')} "
                            f"(retries: {item['retries']}/3) trở lại hàng đợi QUEUED."
                        )
                        recovered += 1
                        modified = True
                    else:
                        item["status"] = "FAILED"
                        item["error"] = "STALE_EXCEEDED_MAX_RETRIES"
                        item["completed_at"] = now.isoformat()
                        logger.error(
                            f"❌ [AUTONOMOUS-QUEUE] Job {item.get('job_id')} vượt quá số lần retry tối đa, đánh dấu FAILED."
                        )
                        modified = True
        if modified:
            _write_queue_locked(queue)
        return recovered


def is_job_already_done(job_id: Optional[str]) -> bool:
    """Kiểm tra xem job đã hoàn tất (DONE) trong hàng đợi chưa (chống chạy trùng)."""
    if not job_id:
        return False
    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()
        for item in queue:
            if item.get("job_id") == job_id and item.get("status") == "DONE":
                return True
    return False


def claim_job_atomically(
    job_id: Optional[str],
    mode: str = "review",
    champion_hash: Optional[str] = None,
    candidate_ids: Optional[List[str]] = None
) -> Tuple[bool, str]:
    """
    Claim nguyên tử một job dưới lock liên tiến trình.
    Trả về (can_run: bool, reason: str).
    - Nếu job đã DONE: (False, 'ALREADY_DONE') -> Bỏ qua, chống chạy lại lần 2.
    - Nếu job đang RUNNING: (False, 'ALREADY_RUNNING') -> Worker khác đang chạy.
    - Nếu job đang QUEUED: (True, 'CLAIMED_FROM_QUEUE') -> Chuyển RUNNING và chạy.
    - Nếu job chưa có: (True, 'NEW_JOB') -> Thêm RUNNING và chạy.
    """
    if not job_id:
        return True, "ANONYMOUS_JOB"

    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()
        for item in queue:
            if item.get("job_id") == job_id:
                status = item.get("status")
                if status == "DONE":
                    return False, "ALREADY_DONE"
                elif status == "RUNNING":
                    return False, "ALREADY_RUNNING"
                elif status == "QUEUED":
                    item["status"] = "RUNNING"
                    item["started_at"] = datetime.now().isoformat()
                    _write_queue_locked(queue)
                    return True, "CLAIMED_FROM_QUEUE"

        # Job chưa từng tồn tại trong queue
        queue.append({
            "job_id": job_id,
            "mode": mode,
            "champion_hash": champion_hash,
            "candidate_ids": candidate_ids or [],
            "status": "RUNNING",
            "enqueued_at": datetime.now().isoformat(),
            "started_at": datetime.now().isoformat(),
            "retries": 0
        })
        _write_queue_locked(queue)
        return True, "NEW_JOB"


def pop_next_queued_job(exclude_ids: Optional[Set[str]] = None) -> Optional[Dict[str, Any]]:
    """
    Lấy và chuyển trạng thái job đầu tiên trong hàng đợi sang RUNNING.
    Bỏ qua các jobs nằm trong exclude_ids (ngăn chặn vòng lặp vô hạn khi retry tài nguyên).
    Trả về None nếu hàng đợi không còn job nào cần xử lý.
    """
    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()
        for item in queue:
            if item.get("status") == "QUEUED":
                jid = item.get("job_id")
                if exclude_ids and jid in exclude_ids:
                    continue
                not_before = item.get("not_before")
                if not_before:
                    try:
                        if datetime.fromisoformat(not_before) > datetime.now():
                            continue
                    except (TypeError, ValueError):
                        logger.error(f"[AUTONOMOUS-QUEUE] Bỏ qua job {jid}: not_before không hợp lệ ({not_before!r}).")
                        continue
                item["status"] = "RUNNING"
                item["started_at"] = datetime.now().isoformat()
                _write_queue_locked(queue)
                logger.info(f"▶️ [AUTONOMOUS-QUEUE] Lấy job {jid} từ hàng đợi để chạy (mode={item.get('mode')})")
                return item
        return None



def mark_job_running(
    job_id: Optional[str],
    mode: str = "review",
    champion_hash: Optional[str] = None,
    candidate_ids: Optional[List[str]] = None
) -> None:
    """Đánh dấu một job cụ thể sang RUNNING khi bắt đầu thực thi."""
    claim_job_atomically(job_id=job_id, mode=mode, champion_hash=champion_hash, candidate_ids=candidate_ids)


def complete_queued_job(job_id: Optional[str], success: bool = True, error: Optional[str] = None):
    """
    Đánh dấu hoàn thành job trong hàng đợi (DONE hoặc FAILED).
    Tự động dọn dẹp lịch sử, giữ lại 50 jobs gần nhất.
    """
    if not job_id:
        return

    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()
        found = False
        for item in queue:
            if item.get("job_id") == job_id:
                item["status"] = "DONE" if success else "FAILED"
                item["completed_at"] = datetime.now().isoformat()
                if error:
                    item["error"] = error
                found = True
                break

        if not found:
            queue.append({
                "job_id": job_id,
                "status": "DONE" if success else "FAILED",
                "completed_at": datetime.now().isoformat(),
                "error": error
            })

        # Giữ lại tất cả active jobs + tối đa 50 completed jobs gần nhất
        active = [it for it in queue if it.get("status") in ("QUEUED", "RUNNING")]
        done = [it for it in queue if it.get("status") in ("DONE", "FAILED")][-50:]
        _write_queue_locked(active + done)
        logger.info(f"🏁 [AUTONOMOUS-QUEUE] Job {job_id} đã kết thúc với trạng thái: {'DONE' if success else 'FAILED'}")


def get_queue_status() -> Dict[str, Any]:
    """Lấy thống kê trạng thái hàng đợi cho UI / API."""
    if not os.path.exists(QUEUE_FILE):
        return {"queued_count": 0, "running_count": 0, "jobs": []}
    try:
        with open(QUEUE_FILE, "r", encoding="utf-8") as f:
            queue = json.load(f)
            if not isinstance(queue, list):
                return {"queued_count": 0, "running_count": 0, "jobs": []}
            queued = sum(1 for it in queue if it.get("status") == "QUEUED")
            running = sum(1 for it in queue if it.get("status") == "RUNNING")
            return {
                "queued_count": queued,
                "running_count": running,
                "jobs": queue[-20:], # 20 jobs gần nhất
            }
    except Exception:
        return {"queued_count": 0, "running_count": 0, "jobs": []}


def get_job_statuses(job_ids: Set[str]) -> Dict[str, str]:
    """Snapshot chính xác theo job_id dưới queue lock; không cắt còn 20 job gần nhất."""
    if not job_ids:
        return {}
    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        return {
            item["job_id"]: item.get("status", "UNKNOWN")
            for item in _read_queue_locked()
            if item.get("job_id") in job_ids
        }


def requeue_job_for_resource_retry(
    job_id: Optional[str],
    mode: str = "review",
    champion_hash: Optional[str] = None,
    candidate_ids: Optional[List[str]] = None,
    reason: str = "LOW_RAM"
) -> bool:
    """
    Giữ job ở trạng thái QUEUED chờ tài nguyên hệ thống (RAM) phục hồi (Finding 4 Fix).
    Tự động retry ở scheduling cycle tiếp theo, tuyệt đối không đánh dấu DONE khi chưa verify/activate.
    """
    if not job_id:
        return False
    os.makedirs("cache", exist_ok=True)
    with FileLock(QUEUE_LOCK_FILE, timeout=10.0):
        queue = _read_queue_locked()
        for item in queue:
            if item.get("job_id") == job_id:
                item["status"] = "QUEUED"
                item["resource_wait"] = True
                item["resource_wait_reason"] = reason
                item["resource_wait_at"] = datetime.now().isoformat()
                if mode:
                    item["mode"] = mode
                if candidate_ids:
                    item["candidate_ids"] = candidate_ids
                if champion_hash:
                    item["champion_hash"] = champion_hash
                _write_queue_locked(queue)
                logger.info(f"⏳ [AUTONOMOUS-QUEUE] Job {job_id} chuyển về QUEUED chờ tài nguyên ({reason}) để retry tự động.")
                return True

        queue.append({
            "job_id": job_id,
            "mode": mode,
            "champion_hash": champion_hash,
            "candidate_ids": candidate_ids or [],
            "status": "QUEUED",
            "resource_wait": True,
            "resource_wait_reason": reason,
            "resource_wait_at": datetime.now().isoformat(),
            "enqueued_at": datetime.now().isoformat(),
            "retries": 0
        })
        _write_queue_locked(queue)
        return True


def run_autonomous_queue_worker() -> int:
    """
    Worker độc lập xử lý hàng đợi tồn đọng sau restart hoặc chạy định kỳ.
    Khôi phục stale jobs, claim và thực thi lần lượt các queued jobs.
    Sử dụng chung cycle lock với orchestrator để đảm bảo an toàn đơn luồng (Mutual Exclusion).
    Trả về số lượng jobs đã xử lý thành công.
    """
    from filelock import FileLock, Timeout
    from src.mlops.autonomous_pipeline import AutonomousPipelineOrchestrator

    os.makedirs(".abi_cache/tmp", exist_ok=True)
    cycle_lock = FileLock(".abi_cache/tmp/autonomous_cycle.lock", timeout=2)
    try:
        cycle_lock.acquire()
    except Timeout:
        logger.info("⏳ [QUEUE-WORKER] Chu trình khác đang giữ cycle_lock. Bỏ qua lượt drain worker.")
        return 0

    orch = AutonomousPipelineOrchestrator()
    processed = 0
    seen_jobs = set()
    try:
        recover_stale_jobs()
        while True:
            job = pop_next_queued_job(exclude_ids=seen_jobs)
            if not job:
                break
            job_id = job.get("job_id")
            if job_id:
                seen_jobs.add(job_id)
            mode = job.get("mode", "review")
            champ_hash = job.get("champion_hash") or f"worker_{job_id}"
            cands = job.get("candidate_ids")
            try:
                rep = orch._execute_single_cycle(mode=mode, champion_hash=champ_hash, job_id=job_id, candidate_ids=cands)
                if rep.get("status") == "PENDING_RESOURCE_RETRY":
                    requeue_job_for_resource_retry(
                        job_id=job_id,
                        mode=mode,
                        champion_hash=champ_hash,
                        candidate_ids=cands,
                        reason=rep.get("details", {}).get("live_inference", "LOW_RAM")
                    )
                    logger.info(f"⏳ [QUEUE-WORKER] Job {job_id} được giữ lại hàng đợi (PENDING_RESOURCE_RETRY) chờ RAM phục hồi.")
                else:
                    is_ok = rep.get("status") == "COMPLETED"
                    complete_queued_job(job_id, success=is_ok, error=rep.get("error"))
                    processed += 1
            except Exception as e:
                logger.error(f"❌ [WORKER] Lỗi thực thi job {job_id}: {e}")
                complete_queued_job(job_id, success=False, error=str(e))

    finally:
        try:
            cycle_lock.release()
        except Exception:
            pass

    return processed
