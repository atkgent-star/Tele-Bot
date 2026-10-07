# -*- coding: utf-8 -*-
"""
tests/ac07/test_w0_safety_invariants.py — Test suite for Safety Invariants (S01-S04).
"""

import os
import pytest
from pathlib import Path

from tests.support.ac07_isolated_runner import (
    assert_isolated_environment,
    assert_protected_champions_intact,
    WORKSPACE_ROOT,
    REAL_DB_PATH,
    PROTECTED_BASELINE_CHAMPIONS,
)


def test_s01_production_db_protection(isolated_env):
    """
    S01: Fail-closed nếu cấu hình trỏ vào dinhso.db thật.
    """
    # 1. Trỏ vào dinhso.db thật phải raise RuntimeError
    with pytest.raises(RuntimeError, match="S01 VIOLATION"):
        assert_isolated_environment(
            db_path=str(REAL_DB_PATH),
            staging_dir=isolated_env["staging_dir"],
            champion_dir=isolated_env["champion_dir"],
            lock_file=isolated_env["lock_file"],
        )

    # 2. Trỏ vào file DB tạm phải an toàn
    assert_isolated_environment(
        db_path=isolated_env["db_path"],
        staging_dir=isolated_env["staging_dir"],
        champion_dir=isolated_env["champion_dir"],
        lock_file=isolated_env["lock_file"],
    )


def test_s02_directory_namespace_isolation(isolated_env):
    """
    S02: Fail-closed nếu staging hoặc champion trỏ vào thư mục production.
    """
    real_stg = str(WORKSPACE_ROOT / "models_staging")
    real_chm = str(WORKSPACE_ROOT / "models_champion")

    with pytest.raises(RuntimeError, match="S02 VIOLATION"):
        assert_isolated_environment(
            db_path=isolated_env["db_path"],
            staging_dir=real_stg,
            champion_dir=isolated_env["champion_dir"],
            lock_file=isolated_env["lock_file"],
        )

    with pytest.raises(RuntimeError, match="S02 VIOLATION"):
        assert_isolated_environment(
            db_path=isolated_env["db_path"],
            staging_dir=isolated_env["staging_dir"],
            champion_dir=real_chm,
            lock_file=isolated_env["lock_file"],
        )


def test_s03_lock_namespace_isolation(isolated_env):
    """
    S03: Fail-closed nếu lock file trỏ vào cache/promotion.lock production.
    """
    real_lck = str(WORKSPACE_ROOT / "cache" / "promotion.lock")

    with pytest.raises(RuntimeError, match="S03 VIOLATION"):
        assert_isolated_environment(
            db_path=isolated_env["db_path"],
            staging_dir=isolated_env["staging_dir"],
            champion_dir=isolated_env["champion_dir"],
            lock_file=real_lck,
        )


def test_s04_protected_champions_intact():
    """
    S04: Xác nhận các baseline champion trong workspace không bị can thiệp hay xóa rỗng.
    """
    assert_protected_champions_intact()
    real_chm = WORKSPACE_ROOT / "models_champion"
    if real_chm.exists():
        for base_id in PROTECTED_BASELINE_CHAMPIONS:
            matches = list(real_chm.glob(f"*{base_id}*_threshold.json"))
            if matches:
                for m in matches:
                    assert m.stat().st_size > 0, f"Protected champion file bị rỗng: {m}"
