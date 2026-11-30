# -*- coding: utf-8 -*-
"""Regression tests for daily orchestrator skip of deprecated updater and engine startup schedule loading.
(Kiểm thử hồi quy bỏ qua daily_top_k_updater đã deprecate trong orchestrator và nạp schedule_config.json lúc startup.)
"""
from __future__ import annotations

import ast
import json
import logging
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
ENGINE_PATH = ROOT_DIR / "src" / "dinhso_engine.py"


def _load_engine_schedule_helpers() -> dict:
    """Extract top-level schedule helpers from dinhso_engine.py without importing heavyweight app globals."""
    tree = ast.parse(ENGINE_PATH.read_text(encoding="utf-8"))
    target_names = {"_parse_hhmm_tuple", "_load_daily_pipeline_schedule_hm"}
    nodes = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in target_names
    ]
    assert {n.name for n in nodes} == target_names
    ns = {"os": os, "json": json, "logger": logging.getLogger("test_schedule_helpers")}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(ENGINE_PATH), "exec"), ns)
    return ns


def test_orchestrator_skips_deprecated_daily_top_k_updater_and_reaches_inference(monkeypatch):
    """run_full_pipeline() must skip deprecated daily_top_k_updater and complete through ml_inference_runner."""
    import glob
    import src.orchestrator as orch

    orch.PIPELINE_STATUS["current_stage"] = "idle"
    orch.PIPELINE_STATUS["progress_pct"] = 0

    called_stages: list[tuple[str, str]] = []

    def _fake_run_subprocess(cmd, stage_name, process_tracker=None):
        orch.PIPELINE_STATUS["current_stage"] = stage_name
        called_stages.append((stage_name, cmd))
        if stage_name == "inference":
            return "MOCK DAILY REPORT\nDONE"
        return "OK"

    monkeypatch.setattr(orch, "check_disk_space", lambda: 20)
    monkeypatch.setattr(orch, "run_subprocess", _fake_run_subprocess)
    monkeypatch.setattr(orch, "send_telegram_alert", lambda *args, **kwargs: True)
    monkeypatch.setattr(glob, "glob", lambda pattern: [])

    orch.run_full_pipeline(mode="daily")

    stage_names = [s for s, _ in called_stages]
    assert "daily_top_k_update" not in stage_names
    assert all("daily_top_k_updater" not in cmd for _, cmd in called_stages)
    assert "inference" in stage_names
    assert "cleanup_trash" in stage_names
    assert orch.PIPELINE_STATUS["current_stage"] == "idle"
    assert orch.PIPELINE_STATUS["progress_pct"] == 100


def test_engine_startup_loads_schedule_config_with_safe_fallback(tmp_path):
    """_load_daily_pipeline_schedule_hm parses valid HH:MM from schedule_config.json and falls back safely."""
    ns = _load_engine_schedule_helpers()
    parse_fn = ns["_parse_hhmm_tuple"]
    load_fn = ns["_load_daily_pipeline_schedule_hm"]

    assert parse_fn("22:10") == (22, 10)
    assert parse_fn("00:05") == (0, 5)
    assert parse_fn("25:99") == (18, 40)
    assert parse_fn("bad-format") == (18, 40)

    missing_cfg = tmp_path / "missing_schedule.json"
    assert load_fn(str(missing_cfg)) == (18, 40)

    valid_cfg = tmp_path / "schedule_config.json"
    valid_cfg.write_text(json.dumps({"full_pipeline_time": "22:10", "top_k": 3}), encoding="utf-8")
    assert load_fn(str(valid_cfg)) == (22, 10)

    bad_json = tmp_path / "broken_schedule.json"
    bad_json.write_text("{not-valid-json", encoding="utf-8")
    assert load_fn(str(bad_json)) == (18, 40)

    engine_src = ENGINE_PATH.read_text(encoding="utf-8")
    assert "_daily_hour, _daily_minute = _load_daily_pipeline_schedule_hm()" in engine_src
    assert "CronTrigger(hour=_daily_hour, minute=_daily_minute)" in engine_src
