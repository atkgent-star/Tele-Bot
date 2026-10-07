"""Isolated scheduler tests: no engine startup or cloud/DB access."""

import ast
from datetime import datetime
from pathlib import Path
import sys
from types import SimpleNamespace


def _scheduler_function(monkeypatch, submit, tmp_path):
    source = Path("src/dinhso_engine.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    func = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_check_cloud_train_schedule")
    code = compile(ast.Module(body=[func], type_ignores=[]), "src/dinhso_engine.py", "exec")
    state_file = tmp_path / "cloud_job_state.json"
    monkeypatch.setenv("CLOUD_DISPATCH_LOCK_FILE", str(tmp_path / "dispatch.lock"))

    class ImmediateThread:
        def __init__(self, target, **_kwargs):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setitem(sys.modules, "src.mlops.hub_client", SimpleNamespace(submit_ml_job=submit))
    ns = {
        "datetime": datetime,
        "LAST_CLOUD_TRAIN_DATE": None,
        "CLOUD_DISPATCH_IN_PROGRESS": False,
        "CLOUD_STATE_FILE": str(state_file),
        "_threading": SimpleNamespace(Thread=ImmediateThread),
        "logger": SimpleNamespace(info=lambda *a: None, warning=lambda *a: None, error=lambda *a: None),
    }
    exec(code, ns)
    return ns, state_file


def test_auto_cloud_connection_loss_does_not_blind_retry(monkeypatch, tmp_path):
    attempts = []

    def fail_submit(**kwargs):
        attempts.append(kwargs)
        raise ConnectionError("cloud unavailable")

    ns, state_file = _scheduler_function(monkeypatch, fail_submit, tmp_path)
    config = {"cloud_train": {"enabled": True, "schedule_time": "00:00"}}
    ns["_check_cloud_train_schedule"](config)
    ns["_check_cloud_train_schedule"](config)
    assert len(attempts) == 1
    assert ns["LAST_CLOUD_TRAIN_DATE"] is None
    import json
    assert json.loads(state_file.read_text(encoding="utf-8"))["dispatch_status"] == "SUBMIT_UNKNOWN"


def test_auto_cloud_dispatch_rejects_empty_job_id(monkeypatch, tmp_path):
    ns, state_file = _scheduler_function(monkeypatch, lambda **kwargs: {"shards": [None]}, tmp_path)
    ns["_check_cloud_train_schedule"]({"cloud_train": {"enabled": True, "schedule_time": "00:00"}})
    assert ns["LAST_CLOUD_TRAIN_DATE"] is None
    import json
    assert json.loads(state_file.read_text(encoding="utf-8"))["dispatch_status"] == "SUBMIT_UNKNOWN"


def test_auto_cloud_scheduler_and_manual_share_dispatch_lock(monkeypatch, tmp_path):
    from src.mlops.cloud_dispatch import CloudDispatchCoordinator
    calls = []
    ns, state_file = _scheduler_function(
        monkeypatch, lambda **kwargs: calls.append(kwargs) or {"job_id": "shard_1"}, tmp_path
    )
    coord = CloudDispatchCoordinator(state_file=str(state_file))
    coord.reserve_intent("manual", "manual-key")
    ns["_check_cloud_train_schedule"]({"cloud_train": {"enabled": True, "schedule_time": "00:00"}})
    assert calls == []
    assert coord.load_state()["active_intent"]["slot_key"] == "manual"


def test_invalid_schedule_payload_does_not_reserve_intent(monkeypatch, tmp_path):
    ns, state_file = _scheduler_function(
        monkeypatch, lambda **_kwargs: (_ for _ in ()).throw(AssertionError("must not submit")), tmp_path
    )
    ns["_check_cloud_train_schedule"]({
        "cloud_train": {"enabled": True, "schedule_time": "00:00", "n_trials": "invalid"}
    })
    assert not state_file.exists()


def test_engine_registers_and_reports_scheduled_audit(monkeypatch):
    source = Path("src/dinhso_engine.py").read_text(encoding="utf-8")
    assert "id='scheduled_champion_audit'" in source
    assert "scheduled_champion_audit_job" in source
    tree = ast.parse(source)
    func = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "scheduled_champion_audit_job")
    code = compile(ast.Module(body=[func], type_ignores=[]), "src/dinhso_engine.py", "exec")
    logs = []
    result = {"success": False, "error": "auditor timed out"}
    monkeypatch.setitem(
        sys.modules,
        "src.mlops.audit_hub_service",
        SimpleNamespace(run_daily_champion_audit=lambda: result),
    )
    ns = {"logger": SimpleNamespace(info=lambda msg: logs.append(msg), error=lambda msg: logs.append(msg))}
    exec(code, ns)
    assert ns["scheduled_champion_audit_job"]() == result
    assert any("timed out" in msg for msg in logs)
