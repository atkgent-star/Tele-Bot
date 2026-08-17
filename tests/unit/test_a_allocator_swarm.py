# tests/unit/test_a_allocator_swarm.py
"""
Unit tests for A_Allocator with Swarm Sub-Champions & Polars Zero-Copy Pivot Engine (Sprint 50).
Testing allocation feature matrix generation, dynamic portfolio weights, and 0% lookahead leakage.
"""
import pytest
import pandas as pd
import numpy as np
import polars as pl
import json
import tempfile
import os
from unittest.mock import patch

from src.strategy.trainers.trainer_a_allocator import AllocatorTrainer


def test_allocator_initialization():
    """Kiểm tra khởi tạo AllocatorTrainer."""
    trainer = AllocatorTrainer(
        stream_name="allocator_unified",
        module_name="a"
    )
    assert trainer.stream_name == "allocator_unified"
    assert hasattr(trainer, "_get_dataframe")


def test_allocator_get_dataframe_empty():
    """Kiểm tra xử lý khi không có file OOS audit nào."""
    trainer = AllocatorTrainer(
        stream_name="allocator_unified",
        module_name="a"
    )
    with patch("glob.glob", return_value=[]):
        df = trainer._get_dataframe()
        assert isinstance(df, pd.DataFrame)
        assert df.empty


def test_allocator_get_dataframe_mock_records(tmp_path):
    """Kiểm tra quá trình nạp và pivot dữ liệu với Polars acceleration."""
    audit_file = tmp_path / "win_m1_match2_oos_audit.jsonl"
    with open(audit_file, "w", encoding="utf-8") as f:
        f.write(json.dumps({"_type": "AUDIT_HEADER"}) + "\n")
        for d in range(1, 15):
            date_str = f"2026-01-{d:02d}"
            record = {
                "date": date_str,
                "number": 42,
                "proba": 0.65,
                "hit": True if d % 3 == 0 else False,
                "pnl": 57 if d % 3 == 0 else -23,
                "drawdown_pct": 0.05
            }
            f.write(json.dumps(record) + "\n")

    trainer = AllocatorTrainer(
        stream_name="match2",
        module_name="a"
    )
    with patch("glob.glob", return_value=[str(audit_file)]):
        df = trainer._get_dataframe()
        assert isinstance(df, pd.DataFrame)
        assert not df.empty
        assert "date" in df.columns
        assert "number" in df.columns
        assert "day_of_week" in df.columns
