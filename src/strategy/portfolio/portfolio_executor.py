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
from typing import Dict, Any, Optional, List, Tuple

logger = logging.getLogger("PortfolioExecutor")

from src.strategy.portfolio.portfolio_spec import (
    pa_x7, pa_x2, pa_current, format_orders_to_grading_targets, _safe_top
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

    def _load_today_l1_gate_status(self) -> Dict[str, Any]:
        """Load today's L1 gate telemetry from cache/today_confidence_status.json."""
        p = self.root / "cache" / "today_confidence_status.json"
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return {}

    def _resolve_allocator_regime_gate(self) -> Tuple[float, Optional[float]]:
        """Read A_Allocator._regime_gate (PolicyGene / default 0.40) and live causal regime_score if recorded."""
        from src.strategy.a_allocator import _DEFAULT_ALLOCATOR_POLICY, compute_causal_regime_score
        gate_val = float(_DEFAULT_ALLOCATOR_POLICY.get("regime_gate", 0.40))
        champ_p = self.champion_dir / "MB_a_allocator_v2_threshold.json"
        if champ_p.exists():
            try:
                cd = json.loads(champ_p.read_text(encoding="utf-8"))
                if cd.get("two_tier_passed") and isinstance(cd.get("best_gene"), dict) and "regime_gate" in cd["best_gene"]:
                    gate_val = float(cd["best_gene"]["regime_gate"])
            except Exception:
                pass
        live_score: Optional[float] = None
        r_p = self.root / "cache" / "regime_state_latest.json"
        if r_p.exists():
            try:
                rd = json.loads(r_p.read_text(encoding="utf-8"))
                if rd.get("regime_score") is not None:
                    live_score = float(rd["regime_score"])
                elif rd.get("entropy_score") is not None:
                    live_score = compute_causal_regime_score([float(rd["entropy_score"])])
            except Exception:
                pass
        return gate_val, live_score

    def _build_l1_gate_summary(self, status: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        """Preserve exact L1 gate reasons (LOW_GAP_CONVICTION, REGIME_ENTROPY_GATE, etc.) and build additive telemetry summary."""
        today_l1 = self._load_today_l1_gate_status()
        summary: Dict[str, Any] = {}
        reasons: List[str] = []
        comps = (status or {}).get("components") or {}
        for role, c_info in comps.items():
            if not isinstance(c_info, dict) or c_info.get("mode") != "LIVE":
                continue
            rec = today_l1.get(role)
            if rec is None:
                cand_id = str(c_info.get("candidate_id") or "")
                for k, v in today_l1.items():
                    if k == role or (cand_id and k in cand_id):
                        rec = v
                        break
            if isinstance(rec, dict):
                r_txt = str(rec.get("l1_gate_reason") or rec.get("reason") or "OK")
                summary[role] = {
                    "status": rec.get("status"),
                    "l1_gate_reason": r_txt,
                    "model_family": rec.get("model_family"),
                    "schema_profile": rec.get("schema_profile") or rec.get("feature_schema_version"),
                    "element_router_mode": rec.get("element_router_mode"),
                }
                if rec.get("status") in ("PASS", "NO_TRADE") and r_txt and r_txt not in ("OK", "ACTIVE"):
                    if r_txt not in reasons:
                        reasons.append(r_txt)
        resolved_reason = " | ".join(reasons) if reasons else "UPSTREAM_L1_LOW_CONVICTION"
        return resolved_reason, summary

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

    def _load_trade_champions_sets(self):
        """Load quarantined and shadow_models sets from config/trade_champions.json (Nạp danh sách quarantine & shadow)."""
        quarantined_set = set()
        shadow_set = set()
        tc_path = self.root / "config" / "trade_champions.json"
        if tc_path.exists():
            try:
                with open(tc_path, "r", encoding="utf-8") as f:
                    tc = json.load(f)
                for q in tc.get("quarantined", []):
                    qname = q.get("model", "") if isinstance(q, dict) else str(q)
                    if qname:
                        quarantined_set.add(qname.strip())
                raw_shadow = tc.get("shadow_models", [])
                if isinstance(raw_shadow, dict):
                    for k, v in raw_shadow.items():
                        if k:
                            shadow_set.add(str(k).strip())
                        if isinstance(v, str) and v:
                            shadow_set.add(v.strip())
                elif isinstance(raw_shadow, list):
                    for s in raw_shadow:
                        if isinstance(s, dict) and s.get("model"):
                            shadow_set.add(str(s["model"]).strip())
                        elif isinstance(s, str) and s:
                            shadow_set.add(s.strip())
            except Exception as _e:
                logger.warning(f"[PA-STATUS] Không đọc được trade_champions.json: {_e}")
        return quarantined_set, shadow_set

    def check_cumulative_kill_switch(
        self,
        portfolio_id: str,
        max_cum_dd_vnd: float = 3_000_000.0,
        max_losing_streak: int = 10,
    ) -> Dict[str, Any]:
        """Check transitional cumulative drawdown & losing-streak kill-switch (AC-FOR-030 / KILL_SWITCH_CUM_DD)."""
        res = {
            "triggered": False,
            "reason": "",
            "current_dd_vnd": 0.0,
            "losing_streak": 0,
        }
        if not self.db_path.exists():
            return res
        try:
            db_uri = f"file:{self.db_path.as_posix()}?mode=ro"
            conn = sqlite3.connect(db_uri, uri=True)
            rows = conn.execute(
                "SELECT status, actual_pnl FROM table_model_signals "
                "WHERE model_name = ? AND status IN ('WIN', 'LOSE') "
                "ORDER BY date ASC, id ASC",
                (portfolio_id,),
            ).fetchall()
            conn.close()
            cum = 0.0
            peak = 0.0
            cur_dd = 0.0
            streak = 0
            for st, pnl in rows:
                cum += float(pnl or 0.0)
                if cum > peak:
                    peak = cum
                cur_dd = peak - cum
                streak = (streak + 1) if str(st).upper() == "LOSE" else 0
            res["current_dd_vnd"] = round(cur_dd, 2)
            res["losing_streak"] = streak
            if cur_dd > max_cum_dd_vnd or streak >= max_losing_streak:
                res["triggered"] = True
                res["reason"] = "KILL_SWITCH_CUM_DD"
        except Exception as _e:
            logger.debug(f"[PA-KILL-SWITCH] Bỏ qua kiểm tra KILL_SWITCH_CUM_DD cho {portfolio_id}: {_e}")
        return res

    def _load_evolution_engine_config(self) -> Dict[str, Any]:
        """Load config/evolution_engine.yaml safely (Nạp cấu hình evolution_engine.yaml an toàn)."""
        cfg_candidates = [
            self.root / "config" / "evolution_engine.yaml",
            pathlib.Path(__file__).resolve().parents[3] / "config" / "evolution_engine.yaml",
        ]
        for cfg_path in cfg_candidates:
            if cfg_path.exists():
                try:
                    import yaml
                    return yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
                except Exception:
                    return {}
        return {}

    def _resolve_payout_mode(self) -> str:
        """Resolve payout mode from evolutionary_gym, env, or config/evolution_engine.yaml (default offline)."""
        try:
            from src.strategy.evolutionary_gym import resolve_payout_mode
            return resolve_payout_mode()
        except Exception:
            env_mode = os.environ.get("DINHSO_PAYOUT_MODE", "").strip().lower()
            if env_mode in ("offline", "online"):
                return env_mode
            evo_cfg = self._load_evolution_engine_config()
            mode = str(evo_cfg.get("payout_mode", "offline")).strip().lower()
            return mode if mode in ("offline", "online") else "offline"

    def _resolve_graduated_throttle(self, portfolio_id: Optional[str] = None) -> Dict[str, Any]:
        """Resolve GREEN/YELLOW/RED graduated drift throttle from cache drift & regime state.
        When per-portfolio stream metrics exist in drift_report['streams'][portfolio_id], isolate
        that portfolio's own throttle instead of letting unrelated streams poison healthy portfolios.
        (Đọc drift_report & regime_state; ưu tiên nhánh streams[portfolio_id] của chính danh mục đó để tránh nhiễm chéo.)
        """
        evo_cfg = self._load_evolution_engine_config()
        dt_cfg = evo_cfg.get("drift_throttle") or {}
        min_live_trades = int(dt_cfg.get("min_live_trades", 30))
        yellow_z_live = float(dt_cfg.get("yellow_z_live", -1.0))
        red_z_live = float(dt_cfg.get("red_z_live", -2.0))
        yellow_mult = float(dt_cfg.get("yellow_multiplier", 0.5))
        red_mult = float(dt_cfg.get("red_multiplier", 0.0))
        b1_chaos_days = int(dt_cfg.get("b1_chaos_consecutive_days", 3))

        drift_data: Dict[str, Any] = {}
        drift_file = self.root / "cache" / "m1_match2_drift_report.json"
        if drift_file.exists():
            try:
                drift_data = json.loads(drift_file.read_text(encoding="utf-8")) or {}
            except Exception:
                drift_data = {}

        # Prefer per-portfolio stream entry when present with samples (Ưu tiên báo cáo riêng của portfolio_id)
        eval_drift: Dict[str, Any] = drift_data
        streams_map = drift_data.get("streams") if isinstance(drift_data, dict) else None
        if (
            portfolio_id
            and isinstance(streams_map, dict)
            and isinstance(streams_map.get(portfolio_id), dict)
            and int(streams_map[portfolio_id].get("n_samples", 0) or 0) > 0
        ):
            eval_drift = streams_map[portfolio_id]

        regime_data: Dict[str, Any] = {}
        for r_file in (
            self.root / "cache" / "regime_state_latest.json",
            self.root / "cache" / "system_state.json",
        ):
            if r_file.exists():
                try:
                    regime_data = json.loads(r_file.read_text(encoding="utf-8")) or {}
                    break
                except Exception:
                    regime_data = {}

        d_level = str(
            eval_drift.get("throttle_level")
            or eval_drift.get("level")
            or eval_drift.get("drift_status")
            or eval_drift.get("status")
            or ""
        ).upper()
        r_level = str(
            regime_data.get("throttle_level")
            or regime_data.get("level")
            or ""
        ).upper()

        z_live_raw = eval_drift.get("z_live")
        sample_raw = eval_drift.get("sample_size", eval_drift.get("n_samples"))
        z_live_valid = (
            z_live_raw is not None
            and (sample_raw is None or int(sample_raw) >= min_live_trades)
        )

        chaos_days = int(
            regime_data.get("b1_chaos_consecutive_days")
            or regime_data.get("chaos_consecutive_days")
            or regime_data.get("consecutive_chaos_days")
            or (regime_data.get("b3", {}).get("tripped_days", 0) if isinstance(regime_data.get("b3"), dict) else 0)
            or 0
        )
        b3_shadow = bool(regime_data.get("b3", {}).get("is_shadow_mode", False)) if isinstance(regime_data.get("b3"), dict) else False

        if (
            d_level in ("RED", "CRITICAL", "DRIFT_DETECTED", "SUSPENDED")
            or r_level == "RED"
            or (z_live_valid and float(z_live_raw) <= red_z_live)
        ):
            return {
                "level": "RED",
                "multiplier": red_mult,
                "reason": "DRIFT_THROTTLE_RED",
                "z_live": float(z_live_raw) if z_live_raw is not None else None,
            }

        if (
            d_level in ("YELLOW", "WARNING", "MODERATE", "MODERATE_DRIFT")
            or r_level == "YELLOW"
            or (z_live_valid and float(z_live_raw) < yellow_z_live)
            or chaos_days >= b1_chaos_days
            or bool(regime_data.get("drift_detected", False))
            or b3_shadow
        ):
            return {
                "level": "YELLOW",
                "multiplier": yellow_mult,
                "reason": "DRIFT_THROTTLE_YELLOW",
                "z_live": float(z_live_raw) if z_live_raw is not None else None,
                "chaos_consecutive_days": chaos_days,
            }

        return {
            "level": "GREEN",
            "multiplier": 1.0,
            "reason": "NORMAL",
            "z_live": float(z_live_raw) if z_live_raw is not None else None,
        }

    def get_portfolio_status(self, portfolio_id: str = "PF_MB_x7") -> Dict[str, Any]:
        """
        Lấy trạng thái tổng quan các component và an toàn hệ thống (AC-0, AC-8, F0-04, AC-FOR-030).
        """
        manifest_file = self.champion_dir / f"{portfolio_id}_portfolio.json"
        if not manifest_file.exists():
            manifest_file = self.staging_dir / f"{portfolio_id}_portfolio.json"

        manifest = {}
        if manifest_file.exists():
            with open(manifest_file, "r", encoding="utf-8") as f:
                manifest = json.load(f)

        quarantined_set, shadow_set = self._load_trade_champions_sets()
        comps_info = manifest.get("components", {})
        components_status = {}
        all_safe = True
        live_total = 0
        live_safe = 0

        for role, c_cfg in comps_info.items():
            cand_id = c_cfg.get("candidate_id")
            req_mode = c_cfg.get("required_mode", "LIVE")
            # Optional SSoT dynamic resolution via ModelRegistry (Tự động phân giải Champion active qua ModelRegistry nếu cấu hình bật)
            if c_cfg.get("resolve_from_registry") and req_mode == "LIVE":
                try:
                    from src.mlops.model_registry import ModelRegistry
                    reg_path = ModelRegistry().get_best_model_path(role)
                    if reg_path:
                        cand_id = pathlib.Path(reg_path).stem
                except Exception as _reg_e:
                    logger.debug(f"[PA-STATUS] ModelRegistry resolve fallback cho {role}: {_reg_e}")

            audit_file = self.champion_dir / f"{cand_id}_audit.json" if cand_id else None
            prod_safe = False
            if audit_file and audit_file.exists():
                try:
                    with open(audit_file, "r", encoding="utf-8") as af:
                        prod_safe = bool(json.load(af).get("production_safe", False))
                except Exception:
                    prod_safe = False

            # F0-04: Cross-check trade_champions.json quarantined & shadow_models (Chặn model quarantined/shadow vào LIVE)
            if cand_id:
                is_quarantined = any(q and (cand_id.startswith(q) or q.startswith(cand_id)) for q in quarantined_set)
                is_shadow_only = any(s and (cand_id.startswith(s) or s.startswith(cand_id)) for s in shadow_set)
                if is_quarantined:
                    prod_safe = False
                if is_shadow_only and req_mode == "LIVE":
                    prod_safe = False

            comp_eff_mode = req_mode
            if req_mode == "LIVE":
                live_total += 1
                if prod_safe:
                    live_safe += 1
                else:
                    all_safe = False
                    # Per-branch graceful degradation (Hạ nhánh lỗi xuống DEGRADED_SHADOW, stake=0)
                    comp_eff_mode = "DEGRADED_SHADOW"

            eff_stake = (
                0.0
                if comp_eff_mode in ("SHADOW", "DEGRADED_SHADOW", "DISABLED", "PAUSED", "SUSPENDED")
                else float(manifest.get("stake_table", {}).get(f"{role}_stake_vnd", 23000.0))
            )
            components_status[role] = {
                "candidate_id": cand_id,
                "mode": comp_eff_mode,
                "required_mode": req_mode,
                "production_safe": prod_safe,
                "effective_stake": eff_stake,
            }

        is_killed = self.is_kill_switch_active(portfolio_id)
        cum_ks = self.check_cumulative_kill_switch(portfolio_id)
        graduated_throttle = self._resolve_graduated_throttle(portfolio_id=portfolio_id)
        evo_cfg = self._load_evolution_engine_config()
        payout_mode = self._resolve_payout_mode()
        primary_vehicle = str(
            (evo_cfg.get("portfolio_execution") or {}).get("primary_vehicle", "PF_MB_pa3")
        )
        no_healthy_live = (live_total == 0) or (live_safe == 0)

        regime_gate, causal_regime_score = self._resolve_allocator_regime_gate()
        _, l1_gate_summary = self._build_l1_gate_summary({"components": components_status})

        if is_killed:
            effective_mode = "NO_TRADE"
            no_trade_reason = "KILL_SWITCH_ACTIVE"
        elif cum_ks["triggered"]:
            effective_mode = "NO_TRADE"
            no_trade_reason = "KILL_SWITCH_CUM_DD"
        elif graduated_throttle["level"] == "RED":
            effective_mode = "NO_TRADE"
            no_trade_reason = "DRIFT_THROTTLE_RED"
        elif causal_regime_score is not None and causal_regime_score < regime_gate:
            effective_mode = "NO_TRADE"
            no_trade_reason = "REGIME_GATE_BLOCKED"
        elif no_healthy_live:
            effective_mode = "NO_TRADE"
            no_trade_reason = "COMPONENT_HEALTH_FAIL"
        else:
            effective_mode = "LIVE"
            no_trade_reason = ""

        return {
            "portfolio_id": portfolio_id,
            "portfolio_name": manifest.get("portfolio_name", "Portfolio Champion"),
            "effective_mode": effective_mode,
            "no_trade_reason": no_trade_reason,
            "kill_switch_active": is_killed,
            "cumulative_kill_switch": cum_ks,
            "graduated_throttle": graduated_throttle,
            "regime_gate": regime_gate,
            "causal_regime_score": causal_regime_score,
            "l1_gate_summary": l1_gate_summary,
            "payout_mode": payout_mode,
            "primary_vehicle": primary_vehicle,
            "all_components_safe": all_safe,
            "live_components_healthy": live_safe,
            "live_components_total": live_total,
            "components": components_status,
            "stake_table": manifest.get("stake_table", {}),
        }

    def execute_inference(self, portfolio_id: str, target_date: str) -> Dict[str, Any]:
        """
        Sinh tín hiệu live cho Portfolio Champion.
        Nếu gặp lỗi hash hoặc kill-switch, tự động hạ về NO_TRADE (Atomic Rollback).
        """
        status = self.get_portfolio_status(portfolio_id)
        graduated_throttle = status.get("graduated_throttle") or self._resolve_graduated_throttle(portfolio_id=portfolio_id)
        if graduated_throttle.get("level") == "RED":
            return {
                "portfolio_id": portfolio_id,
                "date": target_date,
                "status": "NO_TRADE",
                "reason": "DRIFT_THROTTLE_RED",
                "predicted_numbers": json.dumps({"status": "NO_TRADE", "reason": "DRIFT_THROTTLE_RED"}),
                "confidence_score": 0.0
            }
        if status["effective_mode"] == "NO_TRADE":
            reason = status.get("no_trade_reason") or (
                "KILL_SWITCH_ACTIVE" if status["kill_switch_active"] else "COMPONENT_HEALTH_FAIL"
            )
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
                comp_rec = snap.components.get(role)
                if comp_rec and str(getattr(comp_rec, "mode", "LIVE")).upper() == "NO_TRADE":
                    return []
                res = snap.get_component_top_k(role, k)
                logger.debug(f"[PA-EXEC] Snapshot role={role}, k={k} -> {res}")
                return res
            # Fallback đọc từ table_model_signals
            db_uri = f"file:{self.db_path.as_posix()}?mode=ro"
            try:
                conn = sqlite3.connect(db_uri, uri=True)
                rows = conn.execute(
                    "SELECT predicted_numbers, status FROM table_model_signals WHERE date = ? AND model_name = ? ORDER BY id DESC",
                    (target_date, role)
                ).fetchall()
                conn.close()
                if rows:
                    all_nums = []
                    for row in rows:
                        row_status = str(row[1] or "").upper()
                        if row_status == "NO_TRADE":
                            continue
                        if row[0]:
                            raw = json.loads(row[0])
                            if isinstance(raw, dict) and str(raw.get("status", "")).upper() == "NO_TRADE":
                                continue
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

        def _get_number_scores_and_conf(role: str, candidate_id: Optional[str] = None):
            num_scores: Dict[str, float] = {}
            comp_conf: Optional[float] = None
            if snap:
                for key in (role, candidate_id):
                    if not key:
                        continue
                    comp_rec = snap.components.get(key)
                    if comp_rec and str(getattr(comp_rec, "mode", "LIVE")).upper() != "NO_TRADE" and comp_rec.predictions:
                        for pred in comp_rec.predictions:
                            num_scores[str(pred.number).zfill(2)] = float(pred.proba)
                        comp_conf = max(float(pred.proba) for pred in comp_rec.predictions)
                        return num_scores, comp_conf
            if self.db_path.exists():
                db_uri = f"file:{self.db_path.as_posix()}?mode=ro"
                try:
                    conn = sqlite3.connect(db_uri, uri=True)
                    for key in (role, candidate_id):
                        if not key:
                            continue
                        row = conn.execute(
                            "SELECT confidence_score, status FROM table_model_signals "
                            "WHERE date = ? AND model_name = ? ORDER BY id DESC LIMIT 1",
                            (target_date, key),
                        ).fetchone()
                        if row and str(row[1] or "").upper() != "NO_TRADE" and row[0] is not None:
                            comp_conf = float(row[0])
                            break
                    conn.close()
                except Exception:
                    pass
            return num_scores, comp_conf

        def _has_active_orders(orders_dict: Dict[str, Any]) -> bool:
            for _cv in orders_dict.values():
                if not isinstance(_cv, dict):
                    continue
                if any(int(hd) > 0 for hd in (_cv.get("match2") or {}).values()):
                    return True
                if any(float(amt) > 0.0 for amt in (_cv.get("top2") or {}).values()):
                    return True
                if any(len(item) >= 3 and float(item[2]) > 0.0 for item in (_cv.get("combo2") or [])):
                    return True
            return False

        comp_modes = {r: c["mode"] for r, c in status["components"].items()}
        manifest_stake_table = status.get("stake_table", {})
        if portfolio_id in ["PF_MB_x7", "pa_x7"]:
            comp_orders = pa_x7(get_top_k_fn, comp_modes, manifest_stake_table)
        elif portfolio_id in ["PF_MB_x2", "pa_x2"]:
            comp_orders = pa_x2(get_top_k_fn, comp_modes, manifest_stake_table)
        else:
            comp_orders = pa_current(get_top_k_fn, comp_modes, manifest_stake_table)

        # Upstream L1 gate check: preserve exact L1 NO_TRADE/PASS reasons from today_confidence_status.json
        l1_reason, l1_gate_summary = self._build_l1_gate_summary(status)
        if not _has_active_orders(comp_orders):
            return {
                "portfolio_id": portfolio_id,
                "date": target_date,
                "status": "NO_TRADE",
                "reason": l1_reason,
                "l1_gate_summary": l1_gate_summary,
                "predicted_numbers": json.dumps({"status": "NO_TRADE", "reason": l1_reason}),
                "confidence_score": 0.0
            }

        # Apply optional conservative contracts cap from manifest stake_table (e.g. 1 HĐ recovery mode)
        # (Áp trần số hợp đồng bảo thủ nếu manifest cấu hình match2_contracts_cap)
        contracts_cap = status.get("stake_table", {}).get("match2_contracts_cap")
        if contracts_cap is not None and int(contracts_cap) > 0:
            cap_int = int(contracts_cap)
            for _comp_val in comp_orders.values():
                if isinstance(_comp_val, dict) and isinstance(_comp_val.get("match2"), dict):
                    for _num in list(_comp_val["match2"].keys()):
                        _comp_val["match2"][_num] = min(int(_comp_val["match2"][_num]), cap_int)

        # Graduated Throttle YELLOW handling (contracts >= 2 -> halve; cap == 1 -> Throttle-at-1HD)
        if graduated_throttle.get("level") == "YELLOW":
            if contracts_cap is not None and int(contracts_cap) == 1:
                m1_top = _safe_top(get_top_k_fn, comp_modes, "m1_combo2", "m1_match2", 3)
                m3_top = _safe_top(get_top_k_fn, comp_modes, "m3_combo2", "m3_match2", 3)
                inter_list = [n for n in m1_top if n in set(m3_top)]

                all_m2_nums: List[str] = []
                for _comp_val in comp_orders.values():
                    if isinstance(_comp_val, dict) and isinstance(_comp_val.get("match2"), dict):
                        for _n, _hd in _comp_val["match2"].items():
                            if int(_hd) > 0 and _n not in all_m2_nums:
                                all_m2_nums.append(_n)

                if all_m2_nums:
                    chosen_num: Optional[str] = None
                    for _n in inter_list:
                        if _n in all_m2_nums:
                            chosen_num = _n
                            break
                    if chosen_num is None:
                        m1_scores, _ = _get_number_scores_and_conf("m1_match2")
                        if not m1_scores:
                            m1_scores, _ = _get_number_scores_and_conf("m1_combo2")
                        if m1_scores:
                            chosen_num = max(all_m2_nums, key=lambda n: m1_scores.get(n, -1.0))
                        else:
                            chosen_num = all_m2_nums[0]

                    kept_once = False
                    for _comp_val in comp_orders.values():
                        if isinstance(_comp_val, dict) and isinstance(_comp_val.get("match2"), dict):
                            if chosen_num in _comp_val["match2"] and not kept_once:
                                _comp_val["match2"] = {chosen_num: 1}
                                kept_once = True
                            else:
                                _comp_val["match2"] = {}
                if not _has_active_orders(comp_orders):
                    return {
                        "portfolio_id": portfolio_id,
                        "date": target_date,
                        "status": "NO_TRADE",
                        "reason": l1_reason,
                        "l1_gate_summary": l1_gate_summary,
                        "predicted_numbers": json.dumps({"status": "NO_TRADE", "reason": l1_reason}),
                        "confidence_score": 0.0
                    }
            else:
                for _comp_val in comp_orders.values():
                    if isinstance(_comp_val, dict) and isinstance(_comp_val.get("match2"), dict):
                        for _num in list(_comp_val["match2"].keys()):
                            _hd = int(_comp_val["match2"][_num])
                            if _hd >= 2:
                                _comp_val["match2"][_num] = max(1, _hd // 2)

        targets_payload = format_orders_to_grading_targets(comp_orders)
        predicted_numbers_json = json.dumps(targets_payload, ensure_ascii=False)

        comp_list = []
        fallback_list = []
        for r, c in status.get("components", {}).items():
            if isinstance(c, dict):
                fallback_list.append({
                    "model_name": r,
                    "confidence": float(c.get("confidence", 0.80)),
                    "weight": float(c.get("weight", 1.0))
                })
                if c.get("mode") == "LIVE":
                    _, real_conf = _get_number_scores_and_conf(r, c.get("candidate_id"))
                    if real_conf is None and r.endswith("_match2"):
                        _, real_conf = _get_number_scores_and_conf(r.replace("_match2", "_combo2"))
                    if real_conf is not None:
                        comp_list.append({
                            "model_name": r,
                            "confidence": real_conf,
                            "weight": float(c.get("weight", 1.0))
                        })
        if not comp_list:
            # Also check snapshot components directly (e.g., legacy m1_combo2 snapshot fixture)
            if snap:
                for _s_key, _s_rec in snap.components.items():
                    if str(getattr(_s_rec, "mode", "LIVE")).upper() != "NO_TRADE" and _s_rec.predictions:
                        comp_list.append({
                            "model_name": _s_key,
                            "confidence": max(float(p.proba) for p in _s_rec.predictions),
                            "weight": 1.0,
                        })
        conf_source = comp_list if comp_list else fallback_list
        conf_score = compute_portfolio_confidence(conf_source) if conf_source else 0.80

        return {
            "portfolio_id": portfolio_id,
            "date": target_date,
            "status": "TRADE",
            "targets": targets_payload.get("targets", {}),
            "predicted_numbers": predicted_numbers_json,
            "confidence_score": conf_score,
            "graduated_throttle": graduated_throttle,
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

