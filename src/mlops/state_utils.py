"""
state_utils.py — Dùng chung cho MỌI module ghi state/archive trong DinhSo.
Nền tảng bảo vệ chống race condition & file corruption (đóng C2, M3).
"""
import os
import json
import time
from contextlib import contextmanager
from pathlib import Path


def atomic_write(path: str, data: dict) -> None:
    """Ghi JSON an toàn: ghi file tạm trước, rename sau. Không bao giờ để corrupt."""
    path_obj = Path(path)
    path_obj.parent.mkdir(parents=True, exist_ok=True)
    tmp = path_obj.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path_obj)  # atomic trên POSIX; near-atomic trên Windows NTFS
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise


@contextmanager
def file_lock(lock_path: str, timeout: float = 30.0):
    """File-based lock dùng chung. Hỗ trợ Local Train + Cloud Train đồng thời."""
    lock_obj = Path(lock_path)
    lock_obj.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    lock_file = None
    try:
        while True:
            try:
                lock_file = open(lock_obj, "w")
                try:
                    import msvcrt  # Windows
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                except ImportError:
                    import fcntl  # Linux/Mac
                    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except (OSError, IOError):
                if lock_file:
                    try:
                        lock_file.close()
                    except Exception:
                        pass
                    lock_file = None
                if time.monotonic() > deadline:
                    raise TimeoutError(f"[file_lock] Timeout {timeout}s tại {lock_path}")
                time.sleep(0.05)
        yield
    finally:
        if lock_file:
            try:
                import msvcrt
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            except ImportError:
                try:
                    import fcntl
                    fcntl.flock(lock_file, fcntl.LOCK_UN)
                except Exception:
                    pass
            except Exception:
                pass
            try:
                lock_file.close()
            except Exception:
                pass
            try:
                lock_obj.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                pass


def load_json_safe(path: str, default=None):
    """Đọc JSON an toàn — trả default nếu file không tồn tại hoặc corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default if default is not None else {}


def trim_jsonl_tail(
    path: str,
    max_bytes: int = 10 * 1024 * 1024,
    keep_lines: int = 2000,
) -> bool:
    """Truncate oversized JSONL file in-place (atomic), keeping only the last N valid lines.
    (Cắt gọn file JSONL khi vượt ngưỡng dung lượng, chỉ giữ N dòng hợp lệ mới nhất mà không load cả file vào RAM.)
    """
    path_obj = Path(path)
    try:
        if not path_obj.exists():
            return False
        size = path_obj.stat().st_size
        if size <= max_bytes:
            return False

        # Read backwards in chunks until we have keep_lines + 1 newlines (Đọc ngược theo block từ cuối file)
        chunk_size = 256 * 1024
        collected = bytearray()
        newline_count = 0
        with open(path_obj, "rb") as f:
            pos = size
            while pos > 0 and newline_count <= keep_lines:
                read_len = min(chunk_size, pos)
                pos -= read_len
                f.seek(pos)
                buf = f.read(read_len)
                collected[0:0] = buf
                newline_count += buf.count(b"\n")
                # Safety cap: stop reading if tail buffer exceeds max_bytes
                if len(collected) >= max_bytes:
                    break

        raw_lines = collected.decode("utf-8", errors="ignore").splitlines()
        # Drop potentially partial first line if we did not reach BOF
        if pos > 0 and raw_lines:
            raw_lines = raw_lines[1:]
        kept = [ln for ln in raw_lines if ln.strip()][-keep_lines:]

        tmp = path_obj.with_suffix(path_obj.suffix + ".trim.tmp")
        with open(tmp, "w", encoding="utf-8") as out:
            for ln in kept:
                out.write(ln + "\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, path_obj)
        return True
    except OSError:
        return False


def append_jsonl_bounded(
    path: str,
    record: dict,
    max_bytes: int = 10 * 1024 * 1024,
    keep_lines: int = 2000,
) -> None:
    """Append one JSON record to a JSONL file and auto-trim if file exceeds max_bytes.
    (Ghi nối 1 bản ghi JSON và tự động cắt gọn khi vượt ngưỡng dung lượng.)
    """
    path_obj = Path(path)
    path_obj.parent.mkdir(parents=True, exist_ok=True)
    with open(path_obj, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    trim_jsonl_tail(str(path_obj), max_bytes=max_bytes, keep_lines=keep_lines)


def sync_cloud_audit_completion(
    job_id: str,
    promotion_status: str = None,
    cycle_status: str = "COMPLETED",
    cloud_state_file: str = "cloud_job_state.json",
    queue_file: str = "cache/autonomous_pipeline_queue.json",
) -> str:
    """Sync aggregate status in cloud_job_state.json once queued shard audits finish.
    (Đồng bộ trạng thái tổng trong cloud_job_state.json khi kiểm toán shard hoàn tất, giữ nguyên shards[sid]='AUDIT_QUEUED' cho _cloud_lifecycle_details.)
    """
    if not job_id or not os.path.exists(cloud_state_file):
        return ""
    try:
        state = load_json_safe(cloud_state_file, default={})
        if not isinstance(state, dict):
            return ""
        shards = state.get("shards") or {}
        if job_id not in shards:
            return str(state.get("status", ""))

        queued_ids = [sid for sid, st in shards.items() if st == "AUDIT_QUEUED"]
        if not queued_ids:
            return str(state.get("status", ""))

        # Build queue status map including the just-finished job_id
        q_items = load_json_safe(queue_file, default=[])
        q_status = {}
        if isinstance(q_items, list):
            for item in q_items:
                if isinstance(item, dict) and item.get("job_id"):
                    q_status[item["job_id"]] = item.get("status", "UNKNOWN")
        q_status[job_id] = "FAILED" if cycle_status == "FAILED" else "DONE"

        if any(q_status.get(sid) == "FAILED" for sid in queued_ids):
            resolved = "AUDIT_FAILED"
        elif all(q_status.get(sid) == "DONE" for sid in queued_ids):
            resolved = "REVIEW_PENDING" if promotion_status == "WAITING_APPROVAL" else "AUDIT_COMPLETED"
        else:
            resolved = "AUDIT_PENDING"

        if state.get("status") != resolved:
            state["status"] = resolved
            if promotion_status:
                state.setdefault("promotion_status", {})[job_id] = promotion_status
            atomic_write(cloud_state_file, state)
        return resolved
    except Exception:
        return ""
