# -*- coding: utf-8 -*-
"""Regression test suite for Cloud Train 5/5 failures, Packaging Race, Polling Lock & Stale Allocator Cache.
Bộ kiểm thử hồi quy cho 4 lỗi gốc: CLI --fold-strategy, Race Condition đóng gói ZIP, Polling State Lock và Stale Cache A_Allocator.
"""

import ast
import json
import os
import shlex
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
ENGINE_PATH = ROOT_DIR / "src" / "dinhso_engine.py"
NOTEBOOK_PATH = ROOT_DIR / "cloud_train_pipeline.ipynb"


def _load_engine_functions(*names: str, **globals_map):
    """Extract specific top-level functions from dinhso_engine.py in an isolated namespace.
    (Trích xuất các hàm cấp module từ dinhso_engine.py trong namespace cô lập.)
    """
    tree = ast.parse(ENGINE_PATH.read_text(encoding="utf-8"))
    nodes = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            node.decorator_list = []
            nodes.append(node)
    assert len(nodes) == len(names), f"Missing functions in engine: {set(names) - {n.name for n in nodes}}"
    ns = dict(globals_map)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(ENGINE_PATH), "exec"), ns)
    return ns


def _extract_notebook_cell5_commands() -> list[tuple[str, str]]:
    """Build exact trainer CLI commands from cloud_train_pipeline.ipynb Cell 5 logic.
    (Sinh toàn bộ lệnh CLI theo đúng logic Cell 5 của cloud_train_pipeline.ipynb.)
    """
    nb = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    cell5_src = "".join(nb["cells"][4]["source"])
    assert "--fold-strategy forward" in cell5_src

    ns = {"SELECTED_MODELS": None, "os": os, "subprocess": subprocess, "shlex": shlex}
    # Execute only up to valid_tasks construction (before loop calling subprocess.run)
    # (Chỉ chạy phần dựng valid_tasks trước vòng lặp subprocess.run)
    split_marker = "\nbudget_per_model"
    assert split_marker in cell5_src
    prep_src = cell5_src.split(split_marker, maxsplit=1)[0]
    exec(prep_src, ns)
    return ns["valid_tasks"]


def test_notebook_cell5_all_trainer_commands_parse_cli():
    """All 23 Cell-5 targets + direct BaseStreamTrainer CLIs must accept --fold-strategy."""
    tasks = _extract_notebook_cell5_commands()
    assert len(tasks) == 23

    # Map unique (module_path -> list of flags used) plus combo2/combo3 CLIs
    module_checks: dict[str, list[str]] = {}
    for target, cmd_str in tasks:
        parts = shlex.split(cmd_str)
        # python -m <module> [args...]
        assert parts[0] == "python" and parts[1] == "-m", f"Unexpected command for {target}: {cmd_str}"
        mod_path = parts[2]
        module_checks.setdefault(mod_path, parts[3:])

    # Also enforce --fold-strategy on direct combo2/combo3 trainers
    for extra_mod in (
        "src.strategy.trainers.trainer_combo2",
        "src.strategy.trainers.trainer_combo3",
    ):
        module_checks.setdefault(extra_mod, ["--module", "m1", "--fold-strategy", "forward"])

    for mod_path in sorted(module_checks):
        proc = subprocess.run(
            [sys.executable, "-m", mod_path, "--help"],
            cwd=str(ROOT_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        assert proc.returncode == 0, f"{mod_path} --help failed: {proc.stderr}"
        assert "--fold-strategy" in proc.stdout, (
            f"{mod_path} missing required CLI option '--fold-strategy'"
        )


def test_package_dataset_excludes_db_backups_and_validates_integrity(tmp_path, monkeypatch):
    """_package_dataset() must exclude db_backups/*.bak and pass Post-ZIP Integrity Gate."""
    from src.mlops import hub_client

    # Build isolated minimal project structure inside tmp_path
    # (Dựng cấu trúc dự án tối thiểu cô lập trong tmp_path)
    monkeypatch.chdir(tmp_path)
    export_dir = tmp_path / "export_to_kaggle"
    monkeypatch.setattr(hub_client, "EXPORT_DIR", str(export_dir))
    monkeypatch.setattr(hub_client, "STAGING_DIR", str(tmp_path / "export_to_kaggle_staging"))

    conn = sqlite3.connect(tmp_path / "dinhso.db")
    conn.execute("CREATE TABLE daily_draws (date TEXT PRIMARY KEY)")
    conn.commit()
    conn.close()

    (tmp_path / "payout_config.json").write_text('{"MB": {"match2_cost": 115}}', encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "evolution_engine.yaml").write_text("version: 1\n", encoding="utf-8")
    (tmp_path / "src" / "strategy" / "trainers").mkdir(parents=True)
    (tmp_path / "src" / "strategy" / "trainers" / "base_stream_trainer.py").write_text(
        "# dummy trainer\n", encoding="utf-8"
    )
    (tmp_path / "cache" / "db_backups").mkdir(parents=True)
    (tmp_path / "cache" / "db_backups" / "dinhso_pre_repair.db.bak").write_bytes(b"0" * 1024)
    (tmp_path / "cache" / "regime_stats_MB.parquet").write_bytes(b"PAR1")
    (tmp_path / "models").mkdir()
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "models_champion" / "MB_m1_match2_win_100.json").write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion" / "MB_m1_match2_win_100_oos_audit.jsonl").write_text(
        "{}\n", encoding="utf-8"
    )

    out_dir = hub_client._package_dataset()
    zip_path = Path(out_dir) / "dinhso_core.zip"
    assert zip_path.exists()

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "dinhso.db" in names
        assert "payout_config.json" in names
        assert "config/evolution_engine.yaml" in names
        assert "src/strategy/trainers/base_stream_trainer.py" in names
        assert "models_champion/MB_m1_match2_win_100.json" in names
        assert "cache/regime_stats_MB.parquet" in names
        assert not any(n.endswith(".bak") or "db_backups" in n for n in names)
        assert not any(n.startswith("models_champion/") and n.endswith(".jsonl") for n in names)

    # Post-ZIP Integrity Gate must fail loudly on corrupted/incomplete archives
    # (Cổng kiểm tra ZIP phải báo lỗi rõ ràng nếu thiếu file bắt buộc)
    bad_zip = tmp_path / "broken_dinhso_core.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("build_version.json", "{}")
    with pytest.raises(RuntimeError, match="thiếu|missing"):
        hub_client._validate_packaged_zip(
            str(bad_zip),
            ["dinhso.db", "src/strategy/trainers/base_stream_trainer.py"],
        )


def test_cloud_polling_all_shards_failed_closes_dispatch_and_clears_intent(monkeypatch):
    """When all shards transition to FAILED, dispatch_status must become COMPLETE and active_intent None."""
    state = {
        "shards": {"shard_1": "RUNNING", "shard_2": "RUNNING"},
        "hub_status": {},
        "status": "RUNNING",
        "dispatch_status": "RUNNING",
        "active_intent": {"intent_id": "intent_1", "status": "PENDING"},
    }

    def update(mutate):
        snapshot = {
            **state,
            "shards": dict(state["shards"]),
            "hub_status": dict(state.get("hub_status", {})),
        }
        if mutate(snapshot) is not False:
            state.clear()
            state.update(snapshot)
        return snapshot

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"status": "FAILED"}

    monkeypatch.setitem(
        sys.modules,
        "src.mlops.hub_client",
        SimpleNamespace(HUB_URL="http://127.0.0.1:8090", API_KEY="test-key"),
    )
    monkeypatch.setitem(
        sys.modules,
        "requests",
        SimpleNamespace(get=lambda *_a, **_k: FakeResp()),
    )

    # Extract real helper + cloud_polling_job from dinhso_engine.py
    ns = _load_engine_functions(
        "_normalize_shard_status",
        "_compute_aggregate_cloud_status",
        "cloud_polling_job",
        _load_cloud_state=lambda: state,
        _update_cloud_state=update,
        _process_cloud_artifact=lambda _sid: None,
        CLOUD_STATE_FILE="cloud_job_state.json",
        TERMINAL_STATES={
            "COMPLETED",
            "DONE",
            "FAILED",
            "DEAD_LETTER",
            "REJECTED",
            "CANCELLED",
            "CANCELED",
            "TIMEOUT",
            "ERROR",
            "NOT_FOUND",
            "AUDIT_QUEUED",
            "COMPLETED_NO_CHAMP",
        },
        logger=SimpleNamespace(
            info=lambda *a, **k: None,
            warning=lambda *a, **k: None,
        ),
    )

    ns["cloud_polling_job"]()
    assert state["status"] == "FAILED"
    assert state["dispatch_status"] == "COMPLETE"
    assert state["active_intent"] is None


def test_build_signal_rows_blocks_stale_allocator_cache_and_no_trade(tmp_path, monkeypatch):
    """build_signal_rows() must block mismatched-date cache and NO_TRADE; _detect_flat_probas handles strings."""
    from src.pipeline.db_persistence import _detect_flat_probas, build_signal_rows

    cache_file = tmp_path / "a_allocator_latest.json"
    stale_payload = {
        "success": True,
        "date": "2026-08-23",
        "stance": {"mode": "SNIPER_OVERDRIVE", "effective_exposure_fraction": 0.15},
        "targets": {
            "top2": {"orders": [{"selection": "89"}, {"selection": "54"}]},
        },
    }
    cache_file.write_text(json.dumps(stale_payload), encoding="utf-8")
    monkeypatch.setenv("A_ALLOCATOR_CACHE_FILE", str(cache_file))

    # Case A: Mismatched date (2026-08-23 cache read during 2026-11-20 inference)
    rows_stale = build_signal_rows(
        proba_dict={"a_allocator": {}},
        m3_allocation=None,
        infer_date="2026-11-20",
    )
    alloc_stale = next(r for r in rows_stale if r["model_name"] == "a_allocator")
    assert alloc_stale["status"] == "NO_TRADE"
    assert json.loads(alloc_stale["predicted_numbers"]) == []
    assert alloc_stale["confidence_score"] == 0.0

    # Case B: Same date, but explicit is_no_trade=True in proba_dict
    rows_no_trade = build_signal_rows(
        proba_dict={"a_allocator": {}, "is_no_trade": True, "stance": {"mode": "NO_TRADE", "reason": "fail-closed"}},
        m3_allocation=None,
        infer_date="2026-08-23",
    )
    alloc_nt = next(r for r in rows_no_trade if r["model_name"] == "a_allocator")
    assert alloc_nt["status"] == "NO_TRADE"
    assert json.loads(alloc_nt["predicted_numbers"]) == []
    assert alloc_nt["confidence_score"] == 0.0

    # Case C: Non-numeric stance metadata must not crash _detect_flat_probas
    assert _detect_flat_probas(["NO_TRADE", "CALIBRATED_PROBAS_MISSING"], "stance") is False


def test_top2_sniper_m4_target_col_and_features_on_3digit_dataset():
    """TrainerTop2Sniper(module='m4') must target is_top_3 and select non-empty base/3d features."""
    import pandas as pd
    from src.strategy.trainers.trainer_top2_sniper import TrainerTop2Sniper

    trainer = TrainerTop2Sniper(module_name="m4")
    assert trainer.get_target_col() == "is_top_3"
    assert trainer.target_col == "is_top_3"
    assert trainer.train_space == 1000

    df_3d = pd.DataFrame({
        "date": ["2026-11-18", "2026-11-19"],
        "number_3d": [12, 345],
        "center": ["0", "3"],
        "last2": ["12", "45"],
        "is_inference": [0, 0],
        "match_3_hits": [0, 1],
        "is_top_3": [0, 1],
        "center_feat": ["0", "3"],
        "center_gan": [5, 12],
        "center_freq_30d": [3, 4],
        "gan": [7, 2],
        "m2_personal_hit_rate": [0.1, 0.2],
        "m3_auto_score": [0.5, 0.6],
    })
    feats = trainer.get_features(list(df_3d.columns))
    assert "center_feat" in feats and "center_gan" in feats and "gan" in feats
    assert "is_top_3" not in feats and "number_3d" not in feats
    assert not any(c.startswith(("m2_", "m3_")) for c in feats)

    X, y, kept_idx = trainer.prepare_data_with_index(df_3d, trainer.get_target_col(), fit_encoders=True)
    assert len(X) == 2 and list(y) == [0, 1] and len(kept_idx) == 2


def test_m8_consensus_graceful_skip_when_no_champions_loaded(monkeypatch, tmp_path):
    """TrainerM8Consensus must not raise TypeError when build_consensus_matrix returns None."""
    import pandas as pd
    import src.strategy.trainers.trainer_m8_consensus as m8_mod

    monkeypatch.setattr(m8_mod, "build_consensus_matrix", lambda **kwargs: None)
    monkeypatch.setattr(m8_mod, "get_champions", lambda K, stream_type: ["dummy_model"])
    monkeypatch.setattr("src.strategy.m8_consensus_engineer.get_consensus_agents", lambda: [])

    trainer = m8_mod.TrainerM8Consensus()
    df_hist = pd.DataFrame({"date": ["2026-11-18"], "match_2_hits": [0], "is_top_2": [0]})
    X, y = trainer.prepare_m8_features(df_hist, model_loader_fn=lambda _n: None)
    assert X is None and y is None


def test_cloud_notebook_dir_copy_includes_payout_config_and_champions():
    """Kaggle auto-unzips dataset to a directory; Cell 2 must copy payout_config, config, models_champion, models."""
    nb = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    cell2_src = "".join(nb["cells"][2]["source"])
    assert "payout_config.json" in cell2_src
    for required_dir in ("'src'", "'config'", "'cache'", "'docs'", "'models_champion'", "'models'"):
        assert required_dir in cell2_src, f"Missing {required_dir} in Cell 2 dir-copy branch"
    assert "_PRE_TRAIN_SNAPSHOT" in cell2_src

    cell5_src = "".join(nb["cells"][5]["source"])
    assert "_PRE_TRAIN_SNAPSHOT" in cell5_src
    assert "new_model_files" in cell5_src
    assert "float(_raw_pnl)" in cell5_src
    assert "cp -r models_champion/*" not in cell5_src


def test_collect_candidate_prefixes_ignores_non_model_dirs_and_config_jsons(tmp_path):
    """collect_candidate_prefixes must ignore src/config/cache/docs subdirs and payout_config/a_allocator_latest."""
    from src.mlops.hub_client import collect_candidate_prefixes

    (tmp_path / "payout_config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "a_allocator_latest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "trade_champions.json").write_text("{}", encoding="utf-8")
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "a_allocator_latest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "models_champion").mkdir()
    (tmp_path / "models_champion" / "MB_m1_match2_win_999.joblib").write_bytes(b"weights")
    (tmp_path / "models_champion" / "MB_m1_match2_win_999_threshold.json").write_text("{}", encoding="utf-8")

    prefixes = collect_candidate_prefixes(str(tmp_path))
    assert list(prefixes.keys()) == ["MB_m1_match2_win_999"]


def test_hub_client_default_webhook_url_targets_port_8888(monkeypatch):
    """Default CGH_WEBHOOK_URL in hub_client must target local API port 8888."""
    import importlib
    import src.mlops.hub_client as hc

    monkeypatch.delenv("CGH_WEBHOOK_URL", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **kw: False)
    reloaded = importlib.reload(hc)
    assert reloaded.WEBHOOK_URL == "http://127.0.0.1:8888/api/dinhso/training-callback"


def test_cloud_train_schedule_0900_does_not_fire_at_0025(monkeypatch, tmp_path):
    """Daytime schedule (09:00) must not trigger early-morning catch-up at 00:25."""
    import logging
    from datetime import datetime as real_datetime
    import src.mlops.cloud_dispatch as cd_mod

    state_file = tmp_path / "cloud_job_state.json"
    state_file.write_text(json.dumps({"last_dispatched_date": "2026-11-21"}), encoding="utf-8")

    fake_now = real_datetime(2026, 11, 22, 0, 25, 0)

    class _FakeDatetime:
        @staticmethod
        def now():
            return fake_now

    ns = _load_engine_functions(
        "_check_cloud_train_schedule",
        CLOUD_STATE_FILE=str(state_file),
        LAST_CLOUD_TRAIN_DATE=None,
        CLOUD_DISPATCH_IN_PROGRESS=False,
        datetime=_FakeDatetime,
        logger=logging.getLogger("test_sched"),
        _threading=SimpleNamespace(Thread=lambda *a, **kw: SimpleNamespace(start=lambda: None)),
    )

    reserved_calls = []

    class _SpyCoord(cd_mod.CloudDispatchCoordinator):
        def reserve_intent(self, slot_key, idempotency_key, payload=None):
            reserved_calls.append(slot_key)
            return super().reserve_intent(slot_key, idempotency_key, payload=payload)

    monkeypatch.setattr(cd_mod, "CloudDispatchCoordinator", _SpyCoord)

    # 1. Daytime 09:00 schedule at 00:25 must NOT fire even with previous day's date
    ns["_check_cloud_train_schedule"]({"cloud_train": {"enabled": True, "schedule_time": "09:00", "max_hours": 4}})
    assert reserved_calls == []

    # 2. Evening 23:00 schedule dispatched yesterday (2026-11-21) must NOT fire at 00:25 on 2026-11-22
    ns["_check_cloud_train_schedule"]({"cloud_train": {"enabled": True, "schedule_time": "23:00", "max_hours": 4}})
    assert reserved_calls == []

    # 3. Evening 23:00 schedule missed yesterday (last_dispatched=2026-11-20) SHOULD catch up at 00:25
    state_file.write_text(json.dumps({"last_dispatched_date": "2026-11-20"}), encoding="utf-8")
    ns["_check_cloud_train_schedule"]({"cloud_train": {"enabled": True, "schedule_time": "23:00", "max_hours": 4}})
    assert reserved_calls == ["scheduled_2026-11-22_23:00"]

