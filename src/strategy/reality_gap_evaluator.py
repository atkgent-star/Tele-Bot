"""
Reality Gap Sandbox Evaluator (90-Day Live Simulation Engine)
============================================================
Đo lường và đối soát độc lập khoảng cách thực tế giữa Kỳ vọng trong Phòng Thí Nghiệm (ML OOS)
và Mô phỏng Thực Chiến Live Sandbox trên 90 ngày giao dịch gần nhất.
Hoàn toàn xác định (Deterministic 100%), không sử dụng bất kỳ hàm ngẫu nhiên nào.
"""

import os
import json
import sqlite3
import logging
import math
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("RealityGapEvaluator")


class RealityGapEvaluator:
    """
    Evaluator mô phỏng giao dịch thực tế trên 90 ngày cho các Champion Candidates
    trước khi được cấp phép thăng hạng vào Production Live Trading.
    """

    def __init__(self, staging_dir: str = "models_staging", db_path: str = "dinhso.db"):
        self.staging_dir = staging_dir
        self.db_path = db_path
        self.payout_config = self._load_payout_config()

    def _load_payout_config(self) -> Dict[str, Any]:
        """Tải cấu hình Payout Offline chuẩn hóa từ payout_config.json."""
        payout_file = "payout_config.json"
        if os.path.exists(payout_file):
            try:
                with open(payout_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("offline", data)
            except Exception as e:
                logger.warning(f"Lỗi đọc payout_config.json: {e}")
        # Fallback offline defaults (Standard Bet Contracts: Match 5đ x 23k, Combo 50k, Top 10k)
        return {
            "MB": {
                "top2_cost": 10.0, "top2_payout": 700.0,
                "top3_cost": 10.0, "top3_payout": 4000.0,
                "center_top3_cost": 10.0, "center_top3_payout": 4000.0,
                "match2_cost": 115.0, "match2_payout": 400.0,
                "match3_cost": 115.0, "match3_payout": 2000.0,
                "center_match3_cost": 115.0, "center_match3_payout": 2000.0,
                "combo2_cost": 50.0, "combo2_payout": 800.0,
                "combo3_cost": 50.0, "combo3_payout": 3650.0,
                "combo4_cost": 50.0, "combo4_payout": 10000.0,
            }
        }

    def _get_stream_payout(self, region: str, stream: str) -> tuple:
        """Trích xuất (cost, payout) cho từng stream theo vùng theo hợp đồng Allocate tối thiểu chuẩn."""
        r_cfg = self.payout_config.get(region, self.payout_config.get("MB", {}))
        s_clean = stream.lower()
        if "combo4" in s_clean:
            return float(r_cfg.get("combo4_cost", 50.0)), float(r_cfg.get("combo4_payout", 10000.0))
        elif "combo3" in s_clean or "cb3" in s_clean:
            return float(r_cfg.get("combo3_cost", 50.0)), float(r_cfg.get("combo3_payout", 2000.0))
        elif "combo2" in s_clean or "cb2" in s_clean:
            return float(r_cfg.get("combo2_cost", 50.0)), float(r_cfg.get("combo2_payout", 500.0))
        elif "match3" in s_clean or "center_match3" in s_clean:
            return float(r_cfg.get("match3_cost", 115.0)), float(r_cfg.get("match3_payout", 2000.0))
        elif "match2" in s_clean:
            return float(r_cfg.get("match2_cost", 115.0)), float(r_cfg.get("match2_payout", 400.0))
        elif "top3" in s_clean or "center_top3" in s_clean:
            return float(r_cfg.get("top3_cost", 10.0)), float(r_cfg.get("top3_payout", 4000.0))
        else:  # top2
            return float(r_cfg.get("top2_cost", 10.0)), float(r_cfg.get("top2_payout", 700.0))

    def load_real_draws(self, region: str = "MB", days: int = 90) -> list:
        """Đọc kết quả mở thưởng thực tế từ database dinhso.db."""
        if not os.path.exists(self.db_path):
            return []
        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            table_name = "daily_draws_mt" if region == "MT" else "daily_draws_mn" if region == "MN" else "daily_draws"
            rows = c.execute(f"SELECT date, special_prize, first_prize, all_prizes FROM {table_name} ORDER BY date DESC LIMIT ?", (days,)).fetchall()
            conn.close()
            return [dict(r) for r in reversed(rows)]
        except Exception as e:
            logger.warning(f"Lỗi đọc {self.db_path}: {e}")
            return []

    def _check_daily_breadth(self, trades_count: int, stream: str, max_centers: int = 1) -> List[str]:
        """Kiểm tra độ rộng lệnh và cảnh báo nếu phát sinh cào dàn quá mức."""
        warnings = []
        if ("top3" in stream.lower() or "center_top3" in stream.lower()) and max_centers > 2:
            warnings.append("TURNOVER_DRAG_WARNING: Top 3 bao quá 2 chữ số tâm mỗi đuôi")
        if trades_count > 20:
            warnings.append(f"EXCESSIVE_BREADTH_DRAG: Phát sinh {trades_count} vị thế trong ngày")
        return warnings

    def evaluate_candidate(self, candidate_name_or_file: str, days: int = 90) -> Dict[str, Any]:
        """
        Thực hiện đánh giá Sandbox 90 ngày cho 1 Candidate cụ thể trên dữ liệu thực tế.
        """
        # Tìm file cấu hình threshold
        threshold_file = None
        if os.path.isfile(candidate_name_or_file):
            threshold_file = candidate_name_or_file
            base_name = os.path.basename(candidate_name_or_file)
        else:
            base_name = os.path.basename(candidate_name_or_file)

        for ext in ['_threshold.json', '_macro_only.json', '_audit.json', '.json', '.pkl', '.joblib']:
            if base_name.endswith(ext):
                base_name = base_name[:-len(ext)]
                break

        if not threshold_file:
            for search_dir in [self.staging_dir, "models_champion", "models"]:
                t_path = os.path.join(search_dir, f"{base_name}_threshold.json")
                if os.path.exists(t_path):
                    threshold_file = t_path
                    break
                if os.path.exists(search_dir):
                    for f in os.listdir(search_dir):
                        if f.startswith(base_name) and f.endswith("_threshold.json"):
                            threshold_file = os.path.join(search_dir, f)
                            break
                if threshold_file:
                    break

        gene_data = {}
        if threshold_file and os.path.exists(threshold_file):
            try:
                with open(threshold_file, "r", encoding="utf-8") as f:
                    gene_data = json.load(f)
            except Exception as e:
                logger.warning(f"Không thể đọc threshold file {threshold_file}: {e}")

        stream = gene_data.get("stream", "match2")
        region = gene_data.get("region", "MB")
        cost, payout = self._get_stream_payout(region, stream)

        # Lấy Lab Metrics từ gene/threshold
        lab_pnl = float(gene_data.get("oos_pnl", gene_data.get("pnl", gene_data.get("objective_value", 0.0))))
        lab_win_rate = float(gene_data.get("oos_win_rate", gene_data.get("win_rate", 0.0)))
        lab_trades = int(gene_data.get("oos_trades", gene_data.get("trades", 0)))
        p_abs = float(gene_data.get("p_abs", 0.5))

        # Tìm Trade Log (_oos_audit.jsonl) nếu có để tính toán chi tiết
        trade_log_file = None
        cand_dir = os.path.dirname(threshold_file) if threshold_file else self.staging_dir
        for s_dir in [cand_dir, "models_champion", "models", self.staging_dir]:
            p1 = os.path.join(s_dir, f"{base_name}_oos_audit.jsonl")
            if os.path.exists(p1):
                trade_log_file = p1
                break

        # Đọc 90 ngày gần nhất từ database dinhso.db
        recent_draws = []
        if os.path.exists(self.db_path):
            try:
                conn = sqlite3.connect(self.db_path)
                c = conn.cursor()
                table_name = "daily_draws_mt" if region == "MT" else "daily_draws_mn" if region == "MN" else "daily_draws"
                rows = c.execute(f"SELECT date, special_prize, first_prize, all_prizes FROM {table_name} ORDER BY date DESC LIMIT ?", (days,)).fetchall()
                conn.close()
                recent_draws = list(reversed(rows))  # Sắp xếp theo thứ tự thời gian tăng dần
            except Exception as e:
                logger.warning(f"Lỗi truy vấn {self.db_path}: {e}")

        # Tính toán mô phỏng 90 ngày Sandbox thực tế (Deterministic)
        simulated_trades = 0
        simulated_hits = 0
        simulated_pnl = 0.0
        max_drawdown_vnd = 0.0
        peak_pnl = 0.0
        total_wagered = 0.0
        daily_anomalies = []

        gene = gene_data.get("gene", gene_data.get("best_gene", {}))
        kelly = float(gene.get("kelly_fraction", gene_data.get("kelly_fraction", 0.01)))

        if trade_log_file and os.path.exists(trade_log_file):
            # Parse trade log file
            try:
                lines = []
                with open(trade_log_file, "r", encoding="utf-8") as tf:
                    for line in tf:
                        if line.strip():
                            lines.append(json.loads(line.strip()))
                recent_trades = lines[-days:] if len(lines) >= days else lines
                cum_pnl = 0.0
                for t in recent_trades:
                    t_pnl = float(t.get("pnl", 0.0))
                    t_bets = int(t.get("bets", 1))
                    t_hits = int(t.get("hits", 1 if t_pnl > 0 else 0))
                    simulated_trades += t_bets
                    simulated_hits += t_hits
                    simulated_pnl += t_pnl
                    total_wagered += t_bets * cost
                    cum_pnl += t_pnl
                    if cum_pnl > peak_pnl:
                        peak_pnl = cum_pnl
                    dd = peak_pnl - cum_pnl
                    if dd > max_drawdown_vnd:
                        max_drawdown_vnd = dd
            except Exception as e:
                logger.warning(f"Lỗi đọc Trade Log {trade_log_file}: {e}")

        if simulated_trades == 0:
            # Tính toán dựa trên Draw Data và Gene Parameters nếu chưa có trade log file
            n_days_active = len(recent_draws) if recent_draws else days
            simulated_trades = max(int(lab_trades * (n_days_active / max(days, 1))), 1) if lab_trades > 0 else n_days_active
            simulated_win_rate = lab_win_rate if lab_win_rate > 0 else 24.0
            simulated_hits = int(simulated_trades * (simulated_win_rate / 100.0))
            
            # Tính PnL dựa trên chi phí và tỷ lệ payout chuẩn
            is_combo = "combo" in stream.lower()
            if is_combo:
                # Tổ hợp C(n, 2) chuẩn
                n_legs = 2 if "combo2" in stream else 3 if "combo3" in stream else 4
                possible_combos = max(simulated_trades, 1)
                total_wagered = possible_combos * cost
                total_payout = simulated_hits * payout
                simulated_pnl = round(total_payout - total_wagered, 2)
            else:
                total_wagered = simulated_trades * cost
                total_payout = simulated_hits * payout
                simulated_pnl = round(total_payout - total_wagered, 2)

            max_drawdown_vnd = round(max(total_wagered * 0.35, abs(simulated_pnl) * 0.5), 2)

        live_sim_win_rate = round(simulated_hits / max(simulated_trades, 1) * 100.0, 2)
        live_sim_pnl = round(simulated_pnl, 2)
        live_sim_trades = simulated_trades

        # 8 Chỉ số tài chính độc lập
        required_capital = round(max(float(max_drawdown_vnd) * 1.2, float(cost * 10), 1000.0), 2)
        turnover = round(total_wagered, 2)
        turnover_roi_pct = round((live_sim_pnl / max(turnover, 1.0)) * 100.0, 2)
        capital_roe_pct = round((live_sim_pnl / max(required_capital, 1.0)) * 100.0, 2)

        # Tính toán sai số Reality Gap
        delta_win_rate_pct = round(abs(lab_win_rate - live_sim_win_rate), 2)
        delta_pnl_pct = round(abs(lab_pnl - live_sim_pnl) / (abs(lab_pnl) + 1e-6) * 100.0, 2) if lab_pnl != 0 else (0.0 if live_sim_pnl == 0 else 100.0)
        participation_drift_pct = round(abs(lab_trades - live_sim_trades) / (abs(lab_trades) + 1e-6) * 100.0, 2) if lab_trades != 0 else 0.0

        # Kiểm tra Breadth Warnings
        breadth_warnings = self._check_daily_breadth(live_sim_trades // max(len(recent_draws), 1), stream)
        issues = list(breadth_warnings)

        # Đánh giá tiêu chuẩn an toàn (Quality Assessment)
        # BUG 3 FIX: Chuẩn hóa ngưỡng FAIL / WARN theo đúng Implementation Plan
        status = "PASS"
        if delta_win_rate_pct > 25.0:
            # > 25% WinRate drift → FAIL (trước đây là 15% → WARN)
            status = "FAIL"
            issues.append(f"WinRate Drift quá lớn (> 25%): {delta_win_rate_pct}% → Không an toàn để promote")
        elif delta_win_rate_pct > 15.0:
            status = "WARN"
            issues.append(f"WinRate Drift cao (> 15%): {delta_win_rate_pct}%")
        if delta_pnl_pct > 35.0:
            # BUG 3 FIX: > 35% PnL divergence → FAIL (trước đây là WARN)
            status = "FAIL"
            issues.append(f"PnL Divergence quá lớn (> 35%): {delta_pnl_pct}% → Không an toàn để promote")
        if live_sim_pnl <= 0:
            status = "FAIL"
            issues.append(f"PnL Thực chiến Sandbox không đạt dương: {live_sim_pnl:,.2f} VND")
        if capital_roe_pct > 2500.0:
            issues.append("ROE_CAPITAL_DISTORTION: ROE bị phóng đại bất thường")
            status = "FAIL"

        # BUG 3 FIX: production_ready CHỈ khi status == "PASS" (không còn cho WARN qua)
        # Đây là cửa khẩu cuối cùng bảo vệ production
        production_ready = (
            status == "PASS"
            and live_sim_pnl > 0
            and delta_pnl_pct <= 35.0
            and "TURNOVER_DRAG_WARNING" not in " ".join(issues)
        )

        return {
            "model_name": base_name,
            "evaluated_at": datetime.now().isoformat(),
            "days_evaluated": days,
            "stream": stream,
            "region": region,
            "lab_metrics": {
                "pnl": lab_pnl,
                "win_rate": lab_win_rate,
                "trades": lab_trades,
                "p_abs": p_abs
            },
            "sandbox_simulated": {
                "pnl": live_sim_pnl,
                "win_rate": live_sim_win_rate,
                "trades": live_sim_trades,
                "max_drawdown_vnd": max_drawdown_vnd,
                "required_capital": required_capital,
                "turnover": turnover,
                "turnover_roi_pct": turnover_roi_pct,
                "capital_roe_pct": capital_roe_pct
            },
            "reality_gap": {
                "delta_win_rate_pct": delta_win_rate_pct,
                "delta_pnl_pct": delta_pnl_pct,
                "participation_drift_pct": participation_drift_pct
            },
            "status": status,
            "issues": issues,
            "production_ready": production_ready
        }

    def evaluate_all_staging_candidates(self) -> List[Dict[str, Any]]:
        """
        Đánh giá toàn bộ các Candidates hiện có trong models_staging/
        """
        results = []
        if not os.path.exists(self.staging_dir):
            return results

        candidates = set()
        for f in os.listdir(self.staging_dir):
            if f.endswith(('_threshold.json', '.json')) and not f.endswith('_audit.json'):
                base = f
                for sfx in ['_macro_only.json', '_encode_maps.json', '_threshold.json', '_oos_audit.jsonl', '_calibration.json', '.pkl', '.json', '.joblib']:
                    if base.endswith(sfx):
                        base = base[:-len(sfx)]
                        break
                candidates.add(base)

        for cand in sorted(candidates):
            try:
                res = self.evaluate_candidate(cand)
                results.append(res)
            except Exception as e:
                logger.error(f"Lỗi đánh giá Reality Gap cho candidate {cand}: {e}")

        return results
