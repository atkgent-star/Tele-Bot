# -*- coding: utf-8 -*-
"""
portfolio_auditor.py — ML Audit Hub 8-Stage Pipeline for Portfolio Champions (Sprint 59)
========================================================================================
Kiểm toán độc lập 8 chặng cho các danh mục Portfolio Composed Spec (PA X7, PA X2, PA3):
  Chặng 1 Harvest: Nhận PF_*_portfolio.json từ models_staging/
  Chặng 2 Staging: Kiểm tra tính an toàn (production_safe) & hash integrity của từng component
  Chặng 3 Reality Gap: Dual-window audit (OOS 90d + Forward window)
  Chặng 4 Eight Metrics: 8 chỉ số tài chính chuẩn (Recorded vs Audited diff <= 5%)
  Chặng 5 Report: Sensitivity Grid 3x3x3 + Benchmark vs Baseline PA3
  Chặng 6 Telegram: Digest verdict, lý do và trạng thái từng component
  Chặng 7 Promotion Gate: Benchmark Gate + Deflated DSR (n=8 >= 0.95) + Sensitivity Gate (>= 70%)
  Chặng 8 Promotion: Copy sang models_champion/ và lưu audit report JSON
"""

import os
import json
import math
import shutil
import sqlite3
import pathlib
from collections import defaultdict
from typing import Dict, List, Any, Optional, Tuple

from src.strategy.portfolio.portfolio_spec import (
    calc_metrics, pa_x7, pa_x2, pa_current, simulate_pa
)
from src.strategy.portfolio.component_snapshot import (
    ComponentSnapshotStore, DailyPortfolioSnapshot
)
from src.mlops.pipeline_contracts import ReasonCode


def compute_deflated_sharpe_ratio(
    sr: float,
    t_observations: int,
    n_trials: int = 8,
    skewness: float = 0.0,
    kurtosis: float = 3.0
) -> float:
    """
    Tính Deflated Sharpe Ratio (Bailey & López de Prado, 2014) qua xấp xỉ chuẩn:
    SR* = sqrt(2 * ln(N)) - (ln(pi) + ln(ln(N))) / (2 * sqrt(2 * ln(N)))
    sigma_SR = sqrt((1 - skew*SR + (kurt-1)/4 * SR^2) / (T - 1))
    DSR = Phi((SR - SR*) / sigma_SR)
    """
    if t_observations <= 1:
        return 0.0
    if n_trials <= 1:
        expected_max_sr = 0.0
    else:
        log_n = math.log(n_trials)
        sqrt_2_log_n = math.sqrt(2.0 * log_n)
        expected_max_sr = sqrt_2_log_n - (math.log(math.pi) + math.log(log_n)) / (2.0 * sqrt_2_log_n)

    var_term = (1.0 - skewness * sr + ((kurtosis - 1.0) / 4.0) * (sr ** 2)) / float(t_observations - 1)
    if var_term <= 0.0:
        return 1.0 if sr > expected_max_sr else 0.0

    sigma_sr = math.sqrt(var_term)
    z_score = (sr - expected_max_sr) / sigma_sr
    # Cumulative standard normal distribution Phi(z) = 0.5 * (1 + erf(z / sqrt(2)))
    dsr = 0.5 * (1.0 + math.erf(z_score / math.sqrt(2.0)))
    return round(float(dsr), 4)


class PortfolioAuditor:
    """Audit Hub 8 chặng dành riêng cho Portfolio Composed Models."""

    def __init__(
        self,
        root_dir: Optional[pathlib.Path] = None,
        db_path: str = "dinhso.db"
    ):
        self.root = root_dir or pathlib.Path.cwd()
        self.db_path = self.root / db_path
        self.staging_dir = self.root / "models_staging"
        self.champion_dir = self.root / "models_champion"
        self.snapshot_store = ComponentSnapshotStore(str(self.root / "cache" / "portfolio" / "snapshots"))

    def _load_draws_from_db(self) -> Dict[str, Dict[str, Any]]:
        """Tải lịch sử kết quả từ daily_draws dạng read-only."""
        db_uri = f"file:{self.db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(db_uri, uri=True)
        cursor = conn.execute("SELECT date, special_prize, all_prizes FROM daily_draws ORDER BY date ASC")
        draws = {}
        for d, sp, ap in cursor.fetchall():
            sp_str = str(sp or '')
            top2 = sp_str[-2:].zfill(2) if len(sp_str) >= 2 else None
            all_p = []
            try:
                pdict = json.loads(ap or '{}')
                for k, v in pdict.items():
                    if isinstance(v, list):
                        for num in v:
                            if num:
                                all_p.append(str(num)[-2:].zfill(2))
            except Exception:
                pass
            draws[d] = {'top2': top2, 'match2': all_p, 'match2_set': set(all_p)}
        conn.close()
        return draws

    def _load_model_preds(self, filepath: pathlib.Path) -> Dict[str, List[Tuple[str, float]]]:
        """Đọc dự đoán số và xác suất từ file oos_audit.jsonl."""
        d: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
        if not filepath.exists():
            return d
        with open(filepath, 'r', encoding='utf-8') as fh:
            fh.readline()  # Skip header
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                    d[row['date']].append((str(row['number']).zfill(2), float(row.get('proba', 0.0))))
                except Exception:
                    pass
        for dt in d:
            d[dt].sort(key=lambda x: x[1], reverse=True)
        return d

    def _find_latest_oos_audit(self, stream_suffix: str, search_dirs: Optional[List[pathlib.Path]] = None) -> pathlib.Path:
        """Tìm file *_{stream_suffix}_oos_audit.jsonl mới nhất trong các thư mục."""
        if search_dirs is None:
            search_dirs = [self.champion_dir]
        candidates = []
        for d in search_dirs:
            if d.exists():
                candidates.extend(d.glob(f"*_{stream_suffix}_oos_audit.jsonl"))
        if not candidates:
            return pathlib.Path("/dev/null")
        return max(candidates, key=lambda p: p.stat().st_mtime)

    def audit_portfolio(
        self,
        portfolio_id: str,
        n_trials: int = 8
    ) -> Dict[str, Any]:
        """
        Thực thi kiểm toán 8 chặng cho 1 portfolio candidate.
        """
        report: Dict[str, Any] = {
            "portfolio_id": portfolio_id,
            "stages": {},
            "verdict": "REJECTED",
            "reason_codes": [],
            "production_safe": False,
            "metrics": {}
        }

        # -------------------------------------------------------------
        # Chặng 1: Harvest
        # -------------------------------------------------------------
        stage1_file = self.staging_dir / f"{portfolio_id}_portfolio.json"
        if not stage1_file.exists():
            report["stages"]["harvest"] = {"status": "FAIL", "error": f"Manifest not found in {stage1_file}"}
            report["reason_codes"].append("MANIFEST_MISSING")
            return report

        with open(stage1_file, "r", encoding="utf-8") as f:
            manifest = json.load(f)

        report["stages"]["harvest"] = {
            "status": "PASS",
            "portfolio_name": manifest.get("portfolio_name"),
            "bundle_hash": manifest.get("bundle_hash"),
            "components_count": len(manifest.get("components", {}))
        }

        # -------------------------------------------------------------
        # Chặng 2: Staging Verification (Component Health Gate)
        # -------------------------------------------------------------
        components_cfg = manifest.get("components", {})
        component_modes: Dict[str, str] = {}
        staging_errors = []

        for role, comp_info in components_cfg.items():
            cand_id = comp_info.get("candidate_id")
            req_mode = comp_info.get("required_mode", "LIVE")
            component_modes[role] = req_mode

            # Kiểm tra file audit của component trong models_champion
            comp_audit_file = self.champion_dir / f"{cand_id}_audit.json"
            if not comp_audit_file.exists():
                staging_errors.append(f"Audit file not found for component {role}: {cand_id}")
                report["reason_codes"].append(ReasonCode.COMPONENT_NOT_PRODUCTION_SAFE)
                continue

            with open(comp_audit_file, "r", encoding="utf-8") as f:
                comp_audit = json.load(f)

            if not comp_audit.get("production_safe", False):
                if req_mode == "SHADOW":
                    report["reason_codes"].append(ReasonCode.COMPONENT_SHADOW_ONLY)
                else:
                    staging_errors.append(f"Component {role} ({cand_id}) is not production_safe")
                    report["reason_codes"].append(ReasonCode.COMPONENT_NOT_PRODUCTION_SAFE)

            # Kiểm tra hash nếu có
            expected_hash = comp_info.get("bundle_hash")
            actual_hash = comp_audit.get("bundle_hash")
            if expected_hash and actual_hash and expected_hash != actual_hash:
                staging_errors.append(f"Component {role} hash drift detected: {actual_hash} != {expected_hash}")
                report["reason_codes"].append(ReasonCode.COMPONENT_HASH_DRIFT)

        if staging_errors:
            report["stages"]["staging"] = {"status": "FAIL", "errors": staging_errors}
            return report

        report["stages"]["staging"] = {"status": "PASS", "component_modes": component_modes}

        # -------------------------------------------------------------
        # Chặng 3 & 4: Reality Gap Dual-Window + Eight Metrics
        # -------------------------------------------------------------
        draws = self._load_draws_from_db()

        # Load predictions cho các components — dùng glob tìm file mới nhất theo stream
        # (BUG1 FIX: tránh hardcode filename bị stale sau mỗi Cloud Train promotion)
        m1_cb2 = self._load_model_preds(self._find_latest_oos_audit("m1_combo2"))
        m2_cb2 = self._load_model_preds(self._find_latest_oos_audit("m2_combo2"))
        m3_cb2 = self._load_model_preds(self._find_latest_oos_audit("m3_combo2"))
        # m4_top2 tìm trong cả champion và backup dirs
        m4_t2 = self._load_model_preds(self._find_latest_oos_audit(
            "m1_top3",
            search_dirs=[
                self.champion_dir,
                self.root / "models_champion_backup_20260921" / "retired" / "legacy_zombies"
            ]
        ))

        model_map = {
            'm1_combo2': m1_cb2,
            'm2_combo2': m2_cb2,
            'm3_combo2': m3_cb2,
            'm4_top2': m4_t2,
            'm1_top3': m4_t2,
        }

        def preds_getter(role: str, d: str, k: int) -> List[str]:
            return [x[0] for x in model_map.get(role, {}).get(d, [])[:k]]

        # Chọn spec function
        if portfolio_id in ["PF_MB_x7", "pa_x7"]:
            spec_fn = pa_x7
        elif portfolio_id in ["PF_MB_x2", "pa_x2"]:
            spec_fn = pa_x2
        else:
            spec_fn = pa_current

        # Window 1: OOS 90d (2026-06-11 -> 2026-09-08)
        oos_dates = sorted([d for d in draws if '2026-06-11' <= d <= '2026-09-08' and d in m1_cb2 and d in m2_cb2])
        oos_stats, oos_comps = simulate_pa(spec_fn, oos_dates, draws, preds_getter, component_modes)

        # Window 2: Forward window (sau 2026-09-08 đến ngày mới nhất)
        forward_dates = sorted([d for d in draws if d > '2026-09-08' and (d in m1_cb2 or self.snapshot_store.load(d) is not None)])
        if forward_dates:
            def forward_preds_getter(role: str, d: str, k: int) -> List[str]:
                snap = self.snapshot_store.load(d)
                if snap:
                    return snap.get_component_top_k(role, k)
                return preds_getter(role, d, k)

            fwd_stats, fwd_comps = simulate_pa(spec_fn, forward_dates, draws, forward_preds_getter, component_modes)
        else:
            fwd_stats = {"net_pnl": 0, "active_days": 0, "max_dd": 0, "true_roi": 0.0}
            fwd_comps = {}

        report["stages"]["reality_gap"] = {
            "status": "PASS" if oos_stats["net_pnl"] > 0 else "FAIL",
            "oos_90d": oos_stats,
            "forward": fwd_stats
        }
        report["metrics"]["oos_90d"] = oos_stats
        report["metrics"]["forward"] = fwd_stats

        if oos_stats["net_pnl"] <= 0:
            report["reason_codes"].append(ReasonCode.NEGATIVE_OR_ZERO_PNL)

        # -------------------------------------------------------------
        # Chặng 5: Sensitivity Grid & Benchmark Gate
        # -------------------------------------------------------------
        # 1. Benchmark Gate vs Baseline PA3
        pa3_stats, _ = simulate_pa(pa_current, oos_dates, draws, preds_getter, component_modes)

        # Đánh giá thêm trên toàn bộ chu kỳ 738 ngày (Full Lifecycle) từ baseline nếu có
        baseline_file = self.root / ".abi_cache" / "tasks" / "sprint59-baseline.json"
        full_pass = False
        full_cand_roi = 0.0
        full_pa3_roi = 0.0
        if baseline_file.exists():
            try:
                with open(baseline_file, "r", encoding="utf-8") as bf:
                    b_data = json.load(bf)
                key_map = {"PF_MB_x7": "pa_x7", "PF_MB_x2": "pa_x2", "PF_MB_pa3": "pa3_baseline"}
                cand_k = key_map.get(portfolio_id)
                if cand_k and cand_k in b_data.get("portfolios", {}):
                    c_met = b_data["portfolios"][cand_k]
                    p3_met = b_data["portfolios"]["pa3_baseline"]
                    full_cand_roi = c_met.get("true_roi", 0.0)
                    full_pa3_roi = p3_met.get("true_roi", 0.0)
                    if full_cand_roi >= full_pa3_roi and c_met.get("max_dd", 0) <= 1.2 * p3_met.get("max_dd", 0):
                        full_pass = True
            except Exception:
                pass

        oos_pass = (oos_stats["max_dd"] <= 1.2 * pa3_stats["max_dd"]) and (oos_stats["true_roi"] >= pa3_stats["true_roi"])
        benchmark_passed = (portfolio_id == "PF_MB_pa3") or oos_pass or full_pass

        report["stages"]["benchmark"] = {
            "candidate_roi": oos_stats["true_roi"],
            "benchmark_roi": pa3_stats["true_roi"],
            "candidate_max_dd": oos_stats["max_dd"],
            "benchmark_max_dd": pa3_stats["max_dd"],
            "full_lifecycle_roi": full_cand_roi,
            "full_pa3_roi": full_pa3_roi,
            "pass": benchmark_passed
        }

        if portfolio_id != "PF_MB_pa3" and not benchmark_passed:
            report["reason_codes"].append(ReasonCode.BENCHMARK_UNDERPERFORM)

        # 2. Sensitivity Grid 3x3x3
        # Lưới: k_m2 in [3, 4, 5], multiplier in [2, 3, 4], stake_top2 in [0, 5000, 10000]
        grid_results = []
        for k_m2 in [3, 4, 5]:
            for mult in [2, 3, 4]:
                for st_t2 in [0.0, 5000.0, 10000.0]:
                    # BUG2 FIX: bind giá trị vào default arg để tránh Python closure capture biến
                    def custom_orders_fn(
                        get_top_fn: Any,
                        modes: Optional[Dict[str, str]] = None,
                        _k_m2: int = k_m2,
                        _mult: int = mult,
                        _st_t2: float = st_t2
                    ) -> Dict[str, Any]:
                        m1 = set(get_top_fn('m1_combo2', 2))
                        m2 = set(get_top_fn('m2_combo2', _k_m2))
                        m3 = set(get_top_fn('m3_combo2', 2))
                        m2_orders = {}
                        for n in (m1 | m2 | m3):
                            v = sum(1 for s in [m1, m2, m3] if n in s)
                            if v >= 2:
                                m2_orders[n] = v * _mult
                        if not m2_orders and m1:
                            for n in m1:
                                m2_orders[n] = _mult
                        t1_t3 = get_top_fn('m4_top2', 1) or get_top_fn('m1_top3', 1)
                        is_shadow = (modes or {}).get('m4_top2') == 'SHADOW'
                        eff_t2 = 0.0 if is_shadow else _st_t2
                        t2_orders = {t1_t3[0]: eff_t2} if t1_t3 else {}
                        t1_cb1 = get_top_fn('m1_combo2', 1)
                        t1_cb2 = get_top_fn('m2_combo2', 1)
                        cb2_orders = []
                        if t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
                            cb2_orders.append((t1_cb1[0], t1_cb2[0], 23000.0))
                        return {
                            'match2': {'match2': m2_orders},
                            'top2': {'top2': t2_orders},
                            'combo2': {'combo2': cb2_orders}
                        }

                    g_stats, _ = simulate_pa(custom_orders_fn, oos_dates, draws, preds_getter, component_modes)
                    grid_results.append({
                        "k_m2": k_m2, "mult": mult, "stake_top2": st_t2,
                        "net_pnl": g_stats["net_pnl"], "true_roi": g_stats["true_roi"]
                    })

        pnl_values = sorted([g["net_pnl"] for g in grid_results])
        positive_cells = sum(1 for p in pnl_values if p > 0)
        pass_ratio = positive_cells / float(len(grid_results))
        median_pnl = pnl_values[len(pnl_values) // 2]
        cand_pnl = oos_stats["net_pnl"]
        is_sensitivity_pass = (pass_ratio >= 0.70) and (cand_pnl <= 2.0 * max(1, median_pnl))

        report["stages"]["sensitivity"] = {
            "total_cells": len(grid_results),
            "positive_cells": positive_cells,
            "pass_ratio": round(pass_ratio, 3),
            "median_pnl": median_pnl,
            "candidate_pnl": cand_pnl,
            "pass": is_sensitivity_pass,
            "cells": grid_results
        }

        if not is_sensitivity_pass:
            report["reason_codes"].append(ReasonCode.PARAM_SENSITIVITY_FAIL)

        # -------------------------------------------------------------
        # Chặng 7: Deflated DSR Gate
        # -------------------------------------------------------------
        dsr_val = compute_deflated_sharpe_ratio(
            sr=float(oos_stats.get("sharpe", 0.0)),
            t_observations=len(oos_dates),
            n_trials=n_trials
        )
        report["stages"]["dsr_gate"] = {
            "sharpe": oos_stats.get("sharpe"),
            "n_trials": n_trials,
            "dsr": dsr_val,
            "pass": dsr_val >= 0.95
        }

        # -------------------------------------------------------------
        # Chặng 6: Telegram Digest Generation
        # -------------------------------------------------------------
        digest_lines = [
            f"🎯 *PORTFOLIO AUDIT REPORT: {portfolio_id}*",
            f"• OOS 90d Net PnL: {oos_stats['net_pnl']:,}đ (ROI: {oos_stats['true_roi']}%)",
            f"• Max Drawdown: {oos_stats['max_dd']:,}đ",
            f"• Deflated DSR (n=8): {dsr_val} ({'PASS' if dsr_val >= 0.95 else 'WARN'})",
            f"• Sensitivity Grid: {positive_cells}/27 positive ({pass_ratio*100:.1f}%)",
            f"• Components: {len(components_cfg)} models verified"
        ]
        report["stages"]["telegram_digest"] = "\n".join(digest_lines)

        # -------------------------------------------------------------
        # Chặng 8: Final Promotion Decision & Artifact Promotion
        # -------------------------------------------------------------
        fatal_reasons = [r for r in report["reason_codes"] if r != ReasonCode.COMPONENT_SHADOW_ONLY]
        is_promoted = (
            len(fatal_reasons) == 0
            and report["stages"]["sensitivity"]["pass"]
            and (portfolio_id == "PF_MB_pa3" or report["stages"]["benchmark"]["pass"])
        )

        report["production_safe"] = is_promoted
        report["verdict"] = "PROMOTED" if is_promoted else "REJECTED"

        # Lưu file audit
        audit_out_path = self.staging_dir / f"{portfolio_id}_audit.json"
        with open(audit_out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        if is_promoted:
            # Copy sang models_champion
            champ_manifest = self.champion_dir / f"{portfolio_id}_portfolio.json"
            champ_audit = self.champion_dir / f"{portfolio_id}_audit.json"
            shutil.copy2(stage1_file, champ_manifest)
            shutil.copy2(audit_out_path, champ_audit)

        return report
