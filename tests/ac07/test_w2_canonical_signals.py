# -*- coding: utf-8 -*-
"""
tests/ac07/test_w2_canonical_signals.py — Test suite for W2 Canonical Signal Rows & Pure Builders.
===================================================================================================
Kiểm thử các invariant:
- I01: Non-Overwriting Baseline
- I05: Safe Deserialization
- I06: Invariant Preservation
"""

import json
import pytest
from src.data.database import ModelSignal
from src.pipeline.db_persistence import build_signal_rows, write_signal_rows


def test_t09_pure_builder_no_db_access():
    """T09: build_signal_rows là hàm pure không yêu cầu kết nối DB."""
    proba_dict = {
        "m1_match2": {f"{i:02d}": 0.01 for i in range(100)}
    }
    # Giả lập 2 số có xác suất cao
    proba_dict["m1_match2"]["15"] = 0.95
    proba_dict["m1_match2"]["28"] = 0.90

    rows = build_signal_rows(
        proba_dict=proba_dict,
        m3_allocation=None,
        infer_date="2026-10-09",
    )

    assert len(rows) == 1
    r = rows[0]
    assert r["date"] == "2026-10-09"
    assert r["region"] == "MB"
    assert r["model_name"] == "m1_match2"
    assert r["status"] in ("PENDING", "NO_TRADE")
    nums = json.loads(r["predicted_numbers"])
    assert isinstance(nums, list)


def test_t10_confidence_gate_no_trade_row():
    """T10: Khi p_max < p_abs (Confidence Gate chặn), sinh ra bản ghi NO_TRADE."""
    # Xác suất tất cả các số rất thấp (0.0001)
    proba_dict = {
        "m1_match2": {f"{i:02d}": 0.0001 for i in range(100)}
    }

    rows = build_signal_rows(
        proba_dict=proba_dict,
        m3_allocation=None,
        infer_date="2026-10-10",
    )

    assert len(rows) == 1
    r = rows[0]
    # Với p_max rất thấp (0.0001), model phải ở trạng thái NO_TRADE
    assert r["status"] == "NO_TRADE"
    assert json.loads(r["predicted_numbers"]) == []


def test_t11_m3_allocation_parsing():
    """T11: M3 allocation list được parse chuẩn xác vào các dòng tín hiệu."""
    m3_allocation = {
        "allocations": [
            {"stream": "top2", "numbers": ["12", "34"], "confidence": 0.88},
            {"stream": "match2", "numbers": ["56", "78"], "confidence": 0.92},
        ]
    }

    rows = build_signal_rows(
        proba_dict={},
        m3_allocation=m3_allocation,
        infer_date="2026-10-11",
    )

    assert len(rows) == 2
    model_names = {r["model_name"] for r in rows}
    assert "m3_top2" in model_names
    assert "m3_match2" in model_names

    top2_row = next(r for r in rows if r["model_name"] == "m3_top2")
    payload = json.loads(top2_row["predicted_numbers"])
    assert payload[0]["stream"] == "top2"
    assert payload[0]["numbers"] == ["12", "34"]


def test_t12_a_allocator_row_generation(monkeypatch, tmp_path):
    """T12: Xử lý A_Allocator: WAITING khi không có cache, PENDING khi có cache hợp lệ."""
    # Case 1: Khi không có file cache
    missing_cache = tmp_path / "missing_allocator.json"
    monkeypatch.setenv("A_ALLOCATOR_CACHE_FILE", str(missing_cache))

    rows_waiting = build_signal_rows(
        proba_dict={"a_allocator": {}},
        m3_allocation=None,
        infer_date="2026-10-12",
    )
    assert len(rows_waiting) == 1
    assert rows_waiting[0]["model_name"] == "a_allocator"
    assert rows_waiting[0]["status"] == "WAITING"

    # Case 2: Giả lập có cache A_Allocator thành công
    valid_cache = tmp_path / "valid_allocator.json"
    fake_alloc_cache = {
        "success": True,
        "stance": {"mode": "SNIPER_OVERDRIVE", "effective_exposure_fraction": 0.12},
        "targets": {
            "top2": {"orders": [{"selection": ["11", "22"]}]},
            "match2": {"orders": [{"selection": ["33", "44"]}]},
        },
    }
    with open(valid_cache, "w", encoding="utf-8") as f:
        json.dump(fake_alloc_cache, f)

    monkeypatch.setenv("A_ALLOCATOR_CACHE_FILE", str(valid_cache))

    rows_pending = build_signal_rows(
        proba_dict={"a_allocator": {}},
        m3_allocation=None,
        infer_date="2026-10-12",
    )
    assert len(rows_pending) == 1
    r = rows_pending[0]
    assert r["model_name"] == "a_allocator"
    assert r["status"] == "PENDING"
    assert "SNIPER_OVERDRIVE" in r["tag"]
    assert r["confidence_score"] == 0.12


class _FakeFile:
    def __init__(self, content):
        self.content = content
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def read(self):
        return self.content


def test_t13_write_signal_rows_transactional(isolated_db):
    """T13: write_signal_rows chỉ ghi/cập nhật trong session, không tự động commit."""
    session = isolated_db["sessionmaker"]()
    try:
        rows = [
            {
                "date": "2026-10-13",
                "region": "MB",
                "model_name": "m1_match2",
                "predicted_numbers": json.dumps(["01", "02"]),
                "confidence_score": 0.75,
                "status": "PENDING",
                "tag": "[TEST]",
            }
        ]

        committed_models = write_signal_rows(session, rows)
        assert committed_models == ["m1_match2"]

        # Nếu chưa session.commit(), kiểm tra session khác sẽ không thấy dữ liệu (Isolation)
        other_session = isolated_db["sessionmaker"]()
        try:
            assert other_session.query(ModelSignal).filter_by(date="2026-10-13").first() is None
        finally:
            other_session.close()

        # Khi commit thì dữ liệu mới hiện diện
        session.commit()
        verify_session = isolated_db["sessionmaker"]()
        try:
            sig = verify_session.query(ModelSignal).filter_by(date="2026-10-13").first()
            assert sig is not None
            assert sig.confidence_score == 0.75
        finally:
            verify_session.close()

    finally:
        session.close()
