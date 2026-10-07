"""
tests/conftest.py — Global test fixtures and environment configuration.
"""
import os
import sys
import hashlib
import sqlite3
import subprocess
from pathlib import Path
import pytest

_real_mkdir = os.mkdir

def _safe_mkdir(path, mode=0o777, *args, **kwargs):
    """
    On Windows Python 3.13 with C-extensions (XGBoost/OpenMP), calling os.mkdir
    with a WindowsPath object and mode=0o700 (448) triggers a fatal access violation
    in the CRT / Windows API layer during pytest's tmpdir/tmp_path initialization.
    Normalizing the path to str and mode to 0o777 (which Windows NTFS ignores anyway)
    prevents this access violation completely.
    """
    return _real_mkdir(str(path), 0o777, *args, **kwargs)

os.mkdir = _safe_mkdir

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
REAL_DB_PATH = (WORKSPACE_ROOT / "dinhso.db").resolve()

def _compute_file_hash(path: Path) -> str:
    """Tính SHA256 an toàn theo chunks 1MB chống MemoryError trên file DB lớn."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()

# Calculate initial production DB hash if it exists
_INITIAL_DB_HASH = None
_INITIAL_DB_MTIME = None
_INITIAL_DB_SIZE = None
if REAL_DB_PATH.exists():
    try:
        stat = REAL_DB_PATH.stat()
        _INITIAL_DB_MTIME = stat.st_mtime
        _INITIAL_DB_SIZE = stat.st_size
        _INITIAL_DB_HASH = _compute_file_hash(REAL_DB_PATH)
    except Exception:
        pass

# Intercept sqlite3.connect to block write access to dinhso.db
_real_sqlite3_connect = sqlite3.connect

def _guarded_sqlite3_connect(database, *args, **kwargs):
    try:
        db_str = str(database)
        if "file:" in db_str:
            clean_path = db_str.split("?")[0].replace("file:", "")
            is_readonly = "mode=ro" in db_str
        else:
            clean_path = db_str
            is_readonly = kwargs.get("uri", False) and "mode=ro" in str(database)
        
        target_path = Path(clean_path).resolve()
        if target_path == REAL_DB_PATH:
            if not is_readonly:
                raise RuntimeError(
                    f"🚨 [GLOBAL PRODUCTION DB GUARD] Bị chặn! Test cố gắng kết nối ghi vào {REAL_DB_PATH}. "
                    f"Bắt buộc dùng database tạm (tmp_path) hoặc in-memory (mode=ro)."
                )
    except (ValueError, OSError):
        pass
    return _real_sqlite3_connect(database, *args, **kwargs)

sqlite3.connect = _guarded_sqlite3_connect

# Intercept subprocess.run to block real ml_inference_runner execution against production DB
_real_subprocess_run = subprocess.run

def _guarded_subprocess_run(args, *pargs, **kwargs):
    cmd_str = " ".join(str(a) for a in args) if isinstance(args, (list, tuple)) else str(args)
    if "src.scripts.ml_inference_runner" in cmd_str:
        env = kwargs.get("env") or os.environ
        db_path = env.get("DINHSO_DB_PATH", "")
        # If DB path is missing or points to production dinhso.db, block unless explicit receipt mock is present
        if not db_path or Path(db_path).resolve() == REAL_DB_PATH:
            if not env.get("TEST_RUNNER_ISOLATED"):
                raise RuntimeError(
                    f"🚨 [GLOBAL RUNNER GUARD] Bị chặn! Subprocess gọi runner thật trên database production: {cmd_str}. "
                    f"Bắt buộc mock subprocess.run hoặc cấu hình DINHSO_DB_PATH cô lập."
                )
    return _real_subprocess_run(args, *pargs, **kwargs)

subprocess.run = _guarded_subprocess_run


@pytest.fixture(autouse=True)
def guard_production_db_immutability():
    """Tự động kiểm chứng hash dinhso.db trước và sau mỗi test case."""
    global _INITIAL_DB_HASH, _INITIAL_DB_MTIME, _INITIAL_DB_SIZE
    yield
    if _INITIAL_DB_HASH and REAL_DB_PATH.exists():
        stat = REAL_DB_PATH.stat()
        # Fast path: nếu size và mtime không đổi thì DB không bị ghi
        if stat.st_mtime == _INITIAL_DB_MTIME and stat.st_size == _INITIAL_DB_SIZE:
            return
        post_hash = _compute_file_hash(REAL_DB_PATH)
        if post_hash != _INITIAL_DB_HASH:
            raise RuntimeError(
                f"🚨 [CRITICAL VIOLATION] dinhso.db sản xuất đã bị thay đổi trong test! "
                f"Pre: {_INITIAL_DB_HASH} != Post: {post_hash}"
            )
