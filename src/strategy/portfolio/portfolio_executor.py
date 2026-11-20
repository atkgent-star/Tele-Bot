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
import logging
import pathlib
import sqlite3
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

logger = logging.getLogger("PortfolioExecutor")

from src.strategy.portfolio.portfolio_spec import (
    pa_x7, pa_x2, pa_current, format_orders_to_grading_targets
)
from src.strategy.portfolio.component_snapshot import (
    ComponentSnapshotStore, DailyPortfolioSnapshot
)



def compute_portfolio_confidence(components: List[Dict[str, Any]]) -> float:
    """Tính toán độ tự tin danh mục có trọng số từ các model thành phần (REC-29)."""
    if not components:
        return 0.0
    total_w = sum(float(c.get("weight", 1.0)) for c in components)
    if total_w <= 0.0:
        return 0.0
    weighted_conf = sum(float(c.get("confidence", 0.0)) * float(c.get("weight", 1.0)) for c in components)
    return float(weighted_conf / total_w)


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

            eff_stake = 0.0 if req_mode in ("SHADOW", "DISABLED", "PAUSED", "SUSPENDED") else float(manifest.get("stake_table", {}).get(f"{role}_stake_vnd", 23000.0))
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
                res = snap.get_component_top_k(role, k)
                logger.debug(f"[PA-EXEC] Snapshot role={role}, k={k} -> {res}")
                return res
            # Fallback đọc từ table_model_signals
            db_uri = f"file:{self.db_path.as_posix()}?mode=ro"
            try:
                conn = sqlite3.connect(db_uri, uri=True)
                rows = conn.execute(
                    "SELECT predicted_numbers FROM table_model_signals WHERE date = ? AND model_name = ? ORDER BY id DESC",
                    (target_date, role)
                ).fetchall()
                conn.close()
                if rows:
                    all_nums = []
                    for row in rows:
                        if row[0]:
                            raw = json.loads(row[0])
                            if isinstance(raw, list):
                                for item in raw:
                                    if isinstance(item, dict) and "numbers" in item:
                                        all_nums.extend([str(n).zfill(2) for n in item["numbers"]])
                                    elif not isinstance(item, dict):
                                        all_nums.extend([str(item).zfill(2)])
                    deduped = list(dict.fromkeys(all_nums))
                    logger.debug(f"[PA-EXEC] Fallback SQL role={role}, k={k} -> {deduped[:k]}")
                    return deduped[:k]
            except Exception as e:
                logger.warning(f"[PA-EXEC] Error reading role={role} from DB: {e}")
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

        comp_list = []
        for r, c in status.get("components", {}).items():
            if isinstance(c, dict):
                comp_list.append({
                    "model_name": r,
                    "confidence": float(c.get("confidence", 0.80)),
                    "weight": float(c.get("weight", 1.0))
                })
        conf_score = compute_portfolio_confidence(comp_list) if comp_list else 0.80

        return {
            "portfolio_id": portfolio_id,
            "date": target_date,
            "status": "TRADE",
            "targets": targets_payload.get("targets", {}),
            "predicted_numbers": predicted_numbers_json,
            "confidence_score": conf_score
        }

    def run_all_portfolios(self, target_date: str, force: bool = False, session=None) -> Dict[str, Any]:
        """
        Sinh tín hiệu và lưu trữ Database cho toàn bộ danh mục Portfolio Champions:
        ['PF_MB_x7', 'PF_MB_x2', 'PF_MB_pa3'].
        """
        portfolios = ["PF_MB_x7", "PF_MB_x2", "PF_MB_pa3"]
        results = {}

        owned_session = False
        if session is None:
            from src.data.database import SessionLocal
            db = SessionLocal()
            owned_session = True
        else:
            db = session

        from src.data.database import ModelSignal

        try:
            for pid in portfolios:
                res = self.execute_inference(pid, target_date)
                results[pid] = res

                sig_status = "PENDING" if res.get("status") == "TRADE" else "NO_TRADE"
                sig_tag = f"[PORTFOLIO - {res.get('status', 'TRADE')}]"
                pred_json = res.get("predicted_numbers", "{}")
                conf = float(res.get("confidence_score", 0.95))

                existing = db.query(ModelSignal).filter_by(
                    date=target_date,
                    region="MB",
                    model_name=pid
                ).first()

                if existing:
                    if existing.telegram_sent_at is not None and not force:
                        continue
                    existing.predicted_numbers = pred_json
                    existing.confidence_score = conf
                    existing.status = sig_status
                    existing.tag = sig_tag
                    existing.created_at = datetime.utcnow()
                else:
                    new_sig = ModelSignal(
                        date=target_date,
                        region="MB",
                        model_name=pid,
                        predicted_numbers=pred_json,
                        confidence_score=conf,
                        status=sig_status,
                        tag=sig_tag
                    )
                    db.add(new_sig)

            if owned_session:
                db.commit()

            # Lưu cache trạng thái mới nhất cho API / Dashboard
            cache_file = self.state_dir / "latest_portfolio_signals.json"
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump({
                    "date": target_date,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "portfolios": results
                }, f, ensure_ascii=False, indent=2)

        except Exception as e:
            if owned_session:
                db.rollback()
            raise e
        finally:
            if owned_session:
                db.close()

        return results


def run_all_portfolios_inference(infer_date: str, force: bool = False, session=None) -> Dict[str, Any]:
    """Helper thuận tiện để gọi từ Pipeline hàng ngày hoặc script độc lập."""
    executor = PortfolioExecutor()
    return executor.run_all_portfolios(target_date=infer_date, force=force, session=session)

