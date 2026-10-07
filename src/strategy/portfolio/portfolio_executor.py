# -*- coding: utf-8 -*-
"""
portfolio_executor.py — Live Execution & Kill-Switch for Portfolio Champions (Sprint 59)
========================================================================================
- Quản lý trạng thái Kill-Switch nguyên tử (Atomic Rollback to NO_TRADE).
- Khám phá các component, xác thực tính toàn vẹn (Health Gate) trước khi phát lệnh.
- Chuyển đổi lệnh phân bổ sang payload targets mà grading_engine.py hạch toán đúng 100%.
"""

import os
import json
import pathlib
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from src.strategy.portfolio.portfolio_spec import (
    pa_x7, pa_x2, pa_current, format_orders_to_grading_targets
)
from src.strategy.portfolio.component_snapshot import (
    ComponentSnapshotStore, DailyPortfolioSnapshot
)


class PortfolioExecutor:
    """Thực thi suy luận và điều phối lệnh live cho Portfolio."""

    def __init__(
        self,
        root_dir: Optional[pathlib.Path] = None,
        db_path: str = "dinhso.db"
    ):
        self.root = root_dir or pathlib.Path.cwd()
        self.db_path = self.root / db_path
        self.champion_dir = self.root / "models_champion"
        self.staging_dir = self.root / "models_staging"
        self.state_dir = self.root / "cache" / "portfolio"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.kill_switch_file = self.state_dir / "kill_switch.json"
        self.snapshot_store = ComponentSnapshotStore(str(self.state_dir / "snapshots"))

    def is_kill_switch_active(self, portfolio_id: str) -> bool:
        """Kiểm tra xem portfolio có đang bị khóa an toàn về NO_TRADE không."""
        if not self.kill_switch_file.exists():
            return False
        try:
            with open(self.kill_switch_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            return bool(data.get(portfolio_id, {}).get("active", False))
        except Exception:
            return False

    def set_kill_switch(self, portfolio_id: str, active: bool, reason: str = "Manual toggle") -> Dict[str, Any]:
        """Bật hoặc tắt kill-switch cho một portfolio cụ thể."""
        data = {}
        if self.kill_switch_file.exists():
            try:
                with open(self.kill_switch_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = {}

        data[portfolio_id] = {
            "active": active,
            "reason": reason,
            "updated_at": datetime.now(timezone.utc).isoformat()  # BUG3 FIX: thời điểm toggle thực tế
        }

        temp_file = self.kill_switch_file.with_suffix(".tmp")
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp_file, self.kill_switch_file)

        return {"portfolio_id": portfolio_id, "active": active, "reason": reason, "status": "NO_TRADE" if active else "ACTIVE"}

    def get_portfolio_status(self, portfolio_id: str = "PF_MB_x7") -> Dict[str, Any]:
        """
        Lấy trạng thái tổng quan các component và an toàn hệ thống (AC-0, AC-8).
        """
        manifest_file = self.champion_dir / f"{portfolio_id}_portfolio.json"
        if not manifest_file.exists():
            manifest_file = self.staging_dir / f"{portfolio_id}_portfolio.json"

        manifest = {}
        if manifest_file.exists():
            with open(manifest_file, "r", encoding="utf-8") as f:
                manifest = json.load(f)

        comps_info = manifest.get("components", {})
        components_status = {}
        all_safe = True

        for role, c_cfg in comps_info.items():
            cand_id = c_cfg.get("candidate_id")
            req_mode = c_cfg.get("required_mode", "LIVE")
            audit_file = self.champion_dir / f"{cand_id}_audit.json"
            prod_safe = False
            if audit_file.exists():
                try:
                    with open(audit_file, "r", encoding="utf-8") as af:
                        prod_safe = json.load(af).get("production_safe", False)
                except Exception:
                    prod_safe = False

            if not prod_safe and req_mode == "LIVE":
                all_safe = False

            eff_stake = 0.0 if req_mode == "SHADOW" else float(manifest.get("stake_table", {}).get(f"{role}_stake_vnd", 23000.0))
            components_status[role] = {
                "candidate_id": cand_id,
                "mode": req_mode,
                "production_safe": prod_safe,
                "effective_stake": eff_stake
            }

        is_killed = self.is_kill_switch_active(portfolio_id)
        effective_mode = "NO_TRADE" if (is_killed or not all_safe) else "LIVE"

        return {
            "portfolio_id": portfolio_id,
            "portfolio_name": manifest.get("portfolio_name", "Portfolio Champion"),
            "effective_mode": effective_mode,
            "kill_switch_active": is_killed,
            "all_components_safe": all_safe,
            "components": components_status,
            "stake_table": manifest.get("stake_table", {})
        }

    def execute_inference(self, portfolio_id: str, target_date: str) -> Dict[str, Any]:
        """
        Sinh tín hiệu live cho Portfolio Champion.
        Nếu gặp lỗi hash hoặc kill-switch, tự động hạ về NO_TRADE (Atomic Rollback).
        """
        status = self.get_portfolio_status(portfolio_id)
        if status["effective_mode"] == "NO_TRADE":
            reason = "KILL_SWITCH_ACTIVE" if status["kill_switch_active"] else "COMPONENT_HEALTH_FAIL"
            return {
                "portfolio_id": portfolio_id,
                "date": target_date,
                "status": "NO_TRADE",
                "reason": reason,
                "predicted_numbers": json.dumps({"status": "NO_TRADE", "reason": reason}),
                "confidence_score": 0.0
            }

        # Tải snapshot ngày hôm đó
        snap = self.snapshot_store.load(target_date)

        def get_top_k_fn(role: str, k: int) -> List[str]:
            if snap:
                return snap.get_component_top_k(role, k)
            # Fallback đọc từ table_model_signals
            db_uri = f"file:{self.db_path.as_posix()}?mode=ro"
            try:
                conn = sqlite3.connect(db_uri, uri=True)
                rows = conn.execute(
                    "SELECT predicted_numbers FROM table_model_signals WHERE date = ? AND model_name = ? ORDER BY id DESC LIMIT 1",
                    (target_date, role)
                ).fetchall()
                conn.close()
                if rows and rows[0][0]:
                    raw = json.loads(rows[0][0])
                    if isinstance(raw, list):
                        if raw and isinstance(raw[0], dict) and "numbers" in raw[0]:
                            return [str(n).zfill(2) for n in raw[0]["numbers"]][:k]
                        return [str(n).zfill(2) for n in raw][:k]
            except Exception:
                pass
            return []

        comp_modes = {r: c["mode"] for r, c in status["components"].items()}
        if portfolio_id in ["PF_MB_x7", "pa_x7"]:
            comp_orders = pa_x7(get_top_k_fn, comp_modes)
        elif portfolio_id in ["PF_MB_x2", "pa_x2"]:
            comp_orders = pa_x2(get_top_k_fn, comp_modes)
        else:
            comp_orders = pa_current(get_top_k_fn, comp_modes)

        targets_payload = format_orders_to_grading_targets(comp_orders)
        predicted_numbers_json = json.dumps(targets_payload, ensure_ascii=False)

        return {
            "portfolio_id": portfolio_id,
            "date": target_date,
            "status": "TRADE",
            "targets": targets_payload.get("targets", {}),
            "predicted_numbers": predicted_numbers_json,
            "confidence_score": 0.95
        }
