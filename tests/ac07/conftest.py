# -*- coding: utf-8 -*-
"""
tests/ac07/conftest.py — Pytest fixtures for AC-07 isolated test suite.
"""

import os
import sys
import tempfile
import shutil
import pytest
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.data.database import Base
from tests.support.ac07_isolated_runner import (
    assert_isolated_environment,
    assert_protected_champions_intact,
)


@pytest.fixture(autouse=True)
def guard_production_assets():
    """Tự động kiểm tra trước và sau mỗi test: Không được chạm vào production DB hay champions."""
    assert_protected_champions_intact()
    yield
    assert_protected_champions_intact()


@pytest.fixture
def isolated_env(monkeypatch):
    """
    Tạo môi trường thư mục và file cô lập 100% cho mỗi test case.
    """
    tmp_root = tempfile.mkdtemp(prefix="ac07_test_")
    db_path = os.path.join(tmp_root, "test_dinhso.db")
    staging_dir = os.path.join(tmp_root, "staging")
    champion_dir = os.path.join(tmp_root, "champion")
    lock_file = os.path.join(tmp_root, "promotion.lock")
    quarantine_cfg = os.path.join(tmp_root, "trade_champions.json")

    os.makedirs(staging_dir, exist_ok=True)
    os.makedirs(champion_dir, exist_ok=True)

    with open(quarantine_cfg, "w", encoding="utf-8") as f:
        f.write('{"quarantined": []}')

    assert_isolated_environment(db_path, staging_dir, champion_dir, lock_file)

    monkeypatch.setenv("MODELS_CHAMPION_DIR", champion_dir)
    monkeypatch.setenv("MODELS_STAGING_DIR", staging_dir)
    monkeypatch.setenv("DINHSO_DB_PATH", db_path)
    monkeypatch.setenv("PROMOTION_LOCK_FILE", lock_file)

    env_dict = {
        "root": tmp_root,
        "db_path": db_path,
        "staging_dir": staging_dir,
        "champion_dir": champion_dir,
        "lock_file": lock_file,
        "quarantine_cfg": quarantine_cfg,
    }

    yield env_dict

    try:
        shutil.rmtree(tmp_root, ignore_errors=True)
    except Exception:
        pass


@pytest.fixture(autouse=True)
def isolated_db(isolated_env, monkeypatch):
    """
    Khởi tạo database SQLite tạm và nạp toàn bộ metadata Base.
    """
    engine = create_engine(
        f"sqlite:///{isolated_env['db_path']}",
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )
    Base.metadata.create_all(bind=engine)
    sm = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    monkeypatch.setattr("src.data.database.engine", engine)
    monkeypatch.setattr("src.data.database.SessionLocal", sm)

    for mod_name in ["src.pipeline.db_persistence", "src.mlops.live_publication", "src.pipeline.notifications"]:
        if mod_name in sys.modules:
            monkeypatch.setattr(f"{mod_name}.SessionLocal", sm, raising=False)

    yield {"engine": engine, "sessionmaker": sm, "db_path": isolated_env["db_path"]}

    engine.dispose()
