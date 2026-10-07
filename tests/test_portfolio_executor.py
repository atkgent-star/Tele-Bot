# -*- coding: utf-8 -*-
"""
Unit tests for portfolio_executor.py (Sprint 59 Phase 4)
"""

import json
import pathlib
import pytest

from src.strategy.portfolio.portfolio_executor import PortfolioExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_portfolio_executor_status():
    """Kiểm tra lấy thông tin trạng thái các component và an toàn hệ thống."""
    executor = PortfolioExecutor(root_dir=ROOT)
    status = executor.get_portfolio_status("PF_MB_x7")

    assert status["portfolio_id"] == "PF_MB_x7"
    assert "components" in status
    assert len(status["components"]) == 4

    # Kiểm tra M4 Top2 ở mode SHADOW thì effective_stake = 0
    m4_comp = status["components"].get("m4_top2", {})
    assert m4_comp.get("mode") == "SHADOW"
    assert m4_comp.get("effective_stake") == 0.0


def test_portfolio_executor_kill_switch_and_rollback():
    """Kiểm tra bật/tắt Kill-Switch nguyên tử (Atomic Rollback to NO_TRADE)."""
    executor = PortfolioExecutor(root_dir=ROOT)

    # 1. Tắt kill switch
    executor.set_kill_switch("PF_MB_x7", active=False, reason="Test active")
    assert executor.is_kill_switch_active("PF_MB_x7") is False

    res_live = executor.execute_inference("PF_MB_x7", target_date="2026-10-06")
    assert res_live["status"] == "TRADE"
    assert "targets" in res_live
    assert "match2" in res_live["targets"]

    # 2. Bật kill switch
    executor.set_kill_switch("PF_MB_x7", active=True, reason="Test emergency stop")
    assert executor.is_kill_switch_active("PF_MB_x7") is True

    res_killed = executor.execute_inference("PF_MB_x7", target_date="2026-10-06")
    assert res_killed["status"] == "NO_TRADE"
    assert res_killed["reason"] == "KILL_SWITCH_ACTIVE"

    # 3. Kiểm tra trường updated_at lưu thời gian hợp lệ (ISO format, không lấy file mtime của module)
    ks_path = ROOT / "cache/portfolio/kill_switch.json"
    with open(ks_path, "r", encoding="utf-8") as f:
        ks_data = json.load(f)
    assert "updated_at" in ks_data["PF_MB_x7"]
    from datetime import datetime
    parsed_dt = datetime.fromisoformat(ks_data["PF_MB_x7"]["updated_at"])
    assert parsed_dt.year >= 2026

    # 4. Trả lại trạng thái mặc định
    executor.set_kill_switch("PF_MB_x7", active=False, reason="Cleanup")

