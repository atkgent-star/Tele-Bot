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
