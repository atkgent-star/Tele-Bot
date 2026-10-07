# -*- coding: utf-8 -*-
"""
Tests for P1.1: Safe Backfill & Dry-Run Manifest Validator for Combo2 Draws.
"""

import os
import json
import sqlite3
import hashlib
import pytest
from pathlib import Path

from src.scripts.backfill_combo2_draws import (
    inspect_draws_manifest,
    apply_backfill_with_backup,
    ROLLBACK_UNKNOWN_THRESHOLD_RATIO,
)


def _create_mock_db(db_path: str, records: list):
    """Tạo DB sqlite với bảng daily_draws mẫu."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE daily_draws (
            date TEXT PRIMARY KEY,
            special_prize TEXT,
            first_prize TEXT,
            all_prizes TEXT,
            updated_at TEXT
        )
    """)
    for r in records:
        c.execute(
            "INSERT INTO daily_draws (date, special_prize, first_prize, all_prizes) VALUES (?, ?, ?, ?)",
            (r["date"], r.get("special_prize", ""), r.get("first_prize", ""), json.dumps(r.get("all_prizes", [])))
        )
    conn.commit()
    conn.close()


def test_dry_run_generates_manifest_without_modifying_db(tmp_path):
    """Kiểm tra P1.1: dry-run tạo manifest mà tuyệt đối không chỉnh sửa DB."""
    db_file = tmp_path / "test_dinhso.db"
    
    # 27 giải chuẩn MB: 1 DB (76406) + 1 G1 (12345) + 2 G2 (22222, 33333) + 6 G3 + 4 G4 + 6 G5 + 3 G6 + 4 G7
    standard_prizes = {
        "DB": ["76406"],
        "G1": ["12345"],
        "G2": ["22222", "33333"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1111", "2222", "3333", "4444"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["111", "222", "333"],
        "G7": ["09", "15", "74", "83"],
    }
    
    records = [
        {"date": "2026-09-01", "special_prize": "76406", "all_prizes": standard_prizes},
        {"date": "2026-09-02", "special_prize": "", "all_prizes": ["invalid_corrupt_data"]},
    ]
    _create_mock_db(str(db_file), records)

    # Đọc hash ban đầu của db
    with open(db_file, "rb") as f:
        initial_hash = hashlib.sha256(f.read()).hexdigest()

    manifest_file = tmp_path / "manifest.json"
    manifest = inspect_draws_manifest(
        db_path=str(db_file),
        limit_days=2,
        output_manifest_path=str(manifest_file)
    )

    assert manifest["total_days"] == 2
    assert manifest["clean_days_count"] == 1
    assert manifest["corrupt_days_count"] == 1
    assert manifest_file.exists()

    # DB không hề bị thay đổi
    with open(db_file, "rb") as f:
        final_hash = hashlib.sha256(f.read()).hexdigest()
    assert initial_hash == final_hash, "Dry-run must not modify the database!"


def test_rollback_gate_aborts_when_unknown_exceeds_threshold(tmp_path):
    """Kiểm tra P1.1: Rollback Gate kích hoạt khi tỷ lệ unknown vượt quá 10%."""
    db_file = tmp_path / "test_dinhso_unknown.db"
    
    # Tạo 10 ngày, trong đó 2 ngày unknown (> 10% = 0.10)
    records = []
    for i in range(8):
        records.append({"date": f"2026-08-{i+1:02d}", "special_prize": "12345", "all_prizes": []})
    for i in range(2):
        records.append({"date": f"2026-08-{i+9:02d}", "special_prize": "", "all_prizes": None})

    _create_mock_db(str(db_file), records)
    manifest = inspect_draws_manifest(db_path=str(db_file), limit_days=10)

    assert manifest["unknown_ratio"] >= 0.20
    assert manifest["gate_passed"] is False, "Rollback gate must FAIL when unknown ratio > 10%!"


def test_apply_creates_backup_with_sha256(tmp_path):
    """Kiểm tra P1.1: apply_backfill_with_backup tạo backup và lưu SHA256 trước khi sửa đổi."""
    db_file = tmp_path / "test_dinhso_apply.db"
    
    standard_prizes = {
        "DB": ["76406"],
        "G1": ["12345"],
        "G2": ["22222", "33333"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1111", "2222", "3333", "4444"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["111", "222", "333"],
        "G7": ["09", "15", "74", "83"],
    }
    records = [{"date": "2026-09-01", "special_prize": "76406", "all_prizes": standard_prizes}]
    _create_mock_db(str(db_file), records)

    backup_info = apply_backfill_with_backup(
        db_path=str(db_file),
        manifest={"gate_passed": True, "records": [{"date": "2026-09-01", "status": "clean", "clean_prizes": standard_prizes}]},
        backup_dir=str(tmp_path / "backups")
    )

    assert backup_info["success"] is True
    assert os.path.exists(backup_info["backup_path"])
    assert len(backup_info["backup_sha256"]) == 64
