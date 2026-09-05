import os
import json
import time
import pytest
from pathlib import Path
import multiprocessing

from src.mlops.state_utils import atomic_write, file_lock, load_json_safe


def test_atomic_write_creates_valid_json(tmp_path):
    target = tmp_path / "test.json"
    data = {"key": "value", "number": 42, "nested": {"a": 1}}
    atomic_write(str(target), data)

    assert target.exists()
    loaded = json.loads(target.read_text(encoding="utf-8"))
    assert loaded == data


def test_atomic_write_cleans_tmp_on_failure(tmp_path, monkeypatch):
    target = tmp_path / "fail.json"

    def bad_dump(*args, **kwargs):
        raise RuntimeError("Simulated write error")

    monkeypatch.setattr(json, "dump", bad_dump)

    with pytest.raises(RuntimeError):
        atomic_write(str(target), {"key": "val"})

    assert not target.exists()
    assert not target.with_suffix(".tmp").exists()


def test_load_json_safe(tmp_path):
    valid_file = tmp_path / "valid.json"
    valid_file.write_text(json.dumps({"status": "ok"}), encoding="utf-8")
    assert load_json_safe(str(valid_file)) == {"status": "ok"}

    corrupt_file = tmp_path / "corrupt.json"
    corrupt_file.write_text("{ corrupt json ...", encoding="utf-8")
    assert load_json_safe(str(corrupt_file), default={"fallback": True}) == {"fallback": True}

    missing_file = tmp_path / "non_existent.json"
    assert load_json_safe(str(missing_file), default={}) == {}


def _worker_increment(file_path: str, lock_path: str, n_increments: int):
    for _ in range(n_increments):
        with file_lock(lock_path, timeout=10.0):
            data = load_json_safe(file_path, {"count": 0})
            data["count"] += 1
            atomic_write(file_path, data)


def test_file_lock_concurrent_two_processes(tmp_path):
    data_file = str(tmp_path / "counter.json")
    lock_file = str(tmp_path / "counter.lock")
    atomic_write(data_file, {"count": 0})

    import threading
    t1 = threading.Thread(target=_worker_increment, args=(data_file, lock_file, 20))
    t2 = threading.Thread(target=_worker_increment, args=(data_file, lock_file, 20))

    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    res = load_json_safe(data_file)
    assert res.get("count") == 40


def test_file_lock_timeout_raises(tmp_path):
    lock_file = str(tmp_path / "test_timeout.lock")
    with file_lock(lock_file):
        with pytest.raises(TimeoutError):
            with file_lock(lock_file, timeout=0.2):
                pass
