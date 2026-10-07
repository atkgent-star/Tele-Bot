"""
tests/unit/test_daily_series_adapter.py — Unit Tests for Daily Series Adapter & PnL Provenance (PR1b / AC-02)
=============================================================================================================
Mục tiêu (AC-02, Findings F2 & F13, T1.2, T1.3):
1. F13: signal_replay không dùng magnitude heuristic (*1000) và không biến NULL thành 0.
2. T1.2: DailySeriesAdapter cung cấp Sandbox và Holdout daily series có provenance đầy đủ:
   {date, pnl_vnd, source, snapshot_hash}.
3. T1.2: Data Leakage Prevention — assert train_end < mọi ngày trong holdout/sandbox.
4. T1.3: Ngày không có lệnh -> pnl=0.0. Ngày có lệnh nhưng NULL -> UNKNOWN -> NOT_EVALUABLE.
"""

import pytest
import sqlite3
from datetime import datetime
from src.mlops.daily_series_adapter import (
    DailySeriesAdapter,
    DataLeakageError,
    DailySeriesIncompleteError,
)
from src.mlops.signal_replay import get_daily_pnl_series


def test_signal_replay_no_magnitude_heuristic(tmp_path):
    """F13 & AC-02: Giá trị PnL nhỏ (ví dụ 50000 VND) không bị nhân 1000 thành 50 triệu."""
    db_file = tmp_path / "test_signal_replay.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("""
        CREATE TABLE table_model_signals (
            model_name TEXT,
            date TEXT,
            actual_pnl REAL,
            status TEXT,
            confidence_score REAL
        )
    """)
    conn.execute("""
        CREATE TABLE daily_draws (
            date TEXT,
            all_prizes TEXT,
            special_prize TEXT
        )
    """)
    # Chèn draw có kết quả và signal 50,000 VND
    conn.execute("INSERT INTO daily_draws VALUES ('2026-09-25', '[\"01\", \"02\"]', '12345')")
    conn.execute("INSERT INTO table_model_signals VALUES ('model_a', '2026-09-25', 50000.0, 'PROCESSED', 0.8)")
    conn.commit()
    conn.close()

    series = get_daily_pnl_series("model_a", days=90, db_path=str(db_file))
    assert len(series) == 1
    # Giá trị thực sự phải là 50000.0, TUYỆT ĐỐI không được là 50,000,000.0
    assert series[0]["pnl"] == 50000.0


def test_signal_replay_null_actual_pnl_is_none_not_zero(tmp_path):
    """F13 & AC-02: actual_pnl = NULL không được tự ý biến thành 0.0 (phải là None hoặc đánh dấu UNKNOWN)."""
    db_file = tmp_path / "test_signal_null.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("""
        CREATE TABLE table_model_signals (
            model_name TEXT,
            date TEXT,
            actual_pnl REAL,
            status TEXT,
            confidence_score REAL
        )
    """)
    conn.execute("""
        CREATE TABLE daily_draws (
            date TEXT,
            all_prizes TEXT,
            special_prize TEXT
        )
    """)
    conn.execute("INSERT INTO daily_draws VALUES ('2026-09-25', '[\"01\", \"02\"]', '12345')")
    conn.execute("INSERT INTO table_model_signals VALUES ('model_a', '2026-09-25', NULL, 'PROCESSED', 0.8)")
    conn.commit()
    conn.close()

    series = get_daily_pnl_series("model_a", days=90, db_path=str(db_file))
    assert len(series) == 1
    # NULL phải giữ nguyên None hoặc trường is_settled = False, không giả mạo thành 0.0
    assert series[0]["pnl"] is None or series[0].get("is_settled") is False


def test_daily_series_adapter_provenance():
    """T1.2 & AC-02: Mỗi phần tử trong chuỗi ngày phải có provenance rõ ràng."""
    adapter = DailySeriesAdapter()
    sample_tickets = [
        {"date": "2026-09-01", "pnl_vnd": 250000.0},
        {"date": "2026-09-02", "pnl_vnd": -50000.0},
    ]
    draw_dates = ["2026-09-01", "2026-09-02", "2026-09-03"] # Ngày 3 không có trade -> PnL 0
    series = adapter.build_daily_series(
        tickets=sample_tickets,
        valid_draw_dates=draw_dates,
        source="sandbox_simulation",
        snapshot_hash="hash_snap_123",
        train_end_date="2026-08-31",
    )
    assert len(series) == 3
    assert series[0]["date"] == "2026-09-01"
    assert series[0]["pnl_vnd"] == 250000.0
    assert series[0]["source"] == "sandbox_simulation"
    assert series[0]["snapshot_hash"] == "hash_snap_123"
    # Ngày 3 không trade -> 0 VND
    assert series[2]["date"] == "2026-09-03"
    assert series[2]["pnl_vnd"] == 0.0


def test_daily_series_adapter_detects_data_leakage():
    """T1.2: train_end_date >= holdout_date là vi phạm Data Leakage nghiêm trọng."""
    adapter = DailySeriesAdapter()
    sample_tickets = [{"date": "2026-08-15", "pnl_vnd": 100000.0}]
    with pytest.raises(DataLeakageError):
        adapter.build_daily_series(
            tickets=sample_tickets,
            valid_draw_dates=["2026-08-15"],
            source="holdout_oos",
            snapshot_hash="hash_snap_456",
            train_end_date="2026-08-20", # train_end sau ngày đánh giá -> Leakage!
        )


def test_daily_series_adapter_null_signal_raises_incomplete():
    """T1.3 & AC-02: Có lệnh nhưng PnL là NULL -> Chuỗi không hoàn chỉnh -> Raise Incomplete."""
    adapter = DailySeriesAdapter()
    sample_tickets = [
        {"date": "2026-09-01", "pnl_vnd": None}, # Lệnh chưa settle
    ]
    with pytest.raises(DailySeriesIncompleteError):
        adapter.build_daily_series(
            tickets=sample_tickets,
            valid_draw_dates=["2026-09-01"],
            source="sandbox_simulation",
            snapshot_hash="hash_snap_123",
            train_end_date="2026-08-31",
        )
