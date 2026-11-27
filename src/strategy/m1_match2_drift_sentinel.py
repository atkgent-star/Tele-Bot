# -*- coding: utf-8 -*-
"""
m1_match2_drift_sentinel.py — Giám sát suy thoái hiệu suất M1 Match2 & Unified Drift Monitor (Sprint 59 / 64).
Monitors performance decay via SPRT, CUSUM, z_live, PSI, and Graduated Throttle for Match2 & Portfolio streams.
"""

from typing import List, Dict, Any, Optional, Tuple
import logging
import math
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
import numpy as np
import scipy.stats as stats

logger = logging.getLogger(__name__)

DEFAULT_DRIFT_STREAMS: List[str] = [
    "m1_match2",
    "m2_match2",
    "m3_match2",
    "PF_MB_pa3",
    "PF_MB_x2",
    "PF_MB_x7",
]


def _load_drift_throttle_config(config_path: str = "config/evolution_engine.yaml") -> Dict[str, Any]:
    """Load drift_throttle section from evolution_engine.yaml if available.
    (Nạp cấu hình drift_throttle từ evolution_engine.yaml nếu tồn tại.)
    """
    cfg_file = Path(config_path)
    if not cfg_file.exists():
        return {}
    try:
        import yaml
        with open(cfg_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        section = data.get("drift_throttle", {})
        return section if isinstance(section, dict) else {}
    except Exception as exc:
        logger.debug(f"[DRIFT-SENTINEL] Could not load {config_path}: {exc}")
        return {}


class M1Match2DriftSentinel:
    """
    Hệ thống Sentinel giám sát trôi dạt mô hình M1 Match2 và danh mục Match2/Portfolio.
    Sử dụng SPRT (Sequential Probability Ratio Test), CUSUM, z_live, PSI
    và cơ chế Graduated Throttle (GREEN / YELLOW / RED) để phát hiện sớm suy thoái.
    """

    def __init__(
        self,
        model_name: str = "MB_m1_match2",
        baseline_hitrate: float = 0.305,      # Hitrate chuẩn đối chiếu offline (config/evolution_engine.yaml#drift_throttle)
        breakeven_hitrate: float = 0.2875,    # Ngưỡng hòa vốn Combo 2 số (23k ăn 80k -> ~28.75%)
        sprt_threshold: float = 2.0,
        cooldown_days: int = 7,
        config_path: str = "config/evolution_engine.yaml",
    ):
        cfg = _load_drift_throttle_config(config_path)
        self.model_name = model_name
        # Allow YAML override only if caller kept the default baseline_hitrate
        if baseline_hitrate == 0.305 and "baseline_hitrate" in cfg:
            self.baseline_hitrate = float(cfg["baseline_hitrate"])
        else:
            self.baseline_hitrate = float(baseline_hitrate)
        self.breakeven_hitrate = float(breakeven_hitrate)
        self.sprt_threshold = float(sprt_threshold)
        self.cooldown_days = int(cooldown_days)
        self.last_retrain_time: Optional[datetime] = None

        # Graduated Throttle thresholds (Ngưỡng hạ ga phân cấp)
        self.min_live_trades = int(cfg.get("min_live_trades", 30))
        self.yellow_z_live = float(cfg.get("yellow_z_live", -1.0))
        self.red_z_live = float(cfg.get("red_z_live", -2.0))
        self.yellow_multiplier = float(cfg.get("yellow_multiplier", 0.5))
        self.red_multiplier = float(cfg.get("red_multiplier", 0.0))
        self.b1_chaos_consecutive_days_threshold = int(cfg.get("b1_chaos_consecutive_days", 3))
        self.max_cum_dd_vnd = float(cfg.get("max_cum_dd_vnd", 3_000_000.0))
        self.max_losing_streak = int(cfg.get("max_losing_streak", 10))
        self.cusum_warning_threshold = float(cfg.get("cusum_warning_threshold", 3.0))
        self.cusum_breach_threshold = float(cfg.get("cusum_breach_threshold", 5.0))

    def compute_sprt_llr(self, hits: List[int]) -> float:
        """
        Tính Log-Likelihood Ratio (LLR) của chuỗi kết quả:
          H0 (Mô hình khỏe):   p = baseline_hitrate (~30.5%)
          H1 (Mô hình thoái): p = breakeven_hitrate (~28.75%)
        """
        if not hits:
            return 0.0

        p0 = min(max(self.baseline_hitrate, 1e-6), 1.0 - 1e-6)
        p1 = min(max(self.breakeven_hitrate, 1e-6), 1.0 - 1e-6)

        log_ratio_hit = math.log(p1 / p0)
        log_ratio_miss = math.log((1.0 - p1) / (1.0 - p0))

        llr = 0.0
        for h in hits:
            if h >= 1:
                llr += log_ratio_hit
            else:
                llr += log_ratio_miss

        return float(llr)

    def should_trigger_retrain(self, llr: float) -> bool:
        """Kích hoạt retrain khi LLR vượt ngưỡng SPRT."""
        return llr >= self.sprt_threshold

    def compute_cusum(self, hits: List[int]) -> float:
        """
        Compute one-sided downward CUSUM statistic for hit-rate decay.
        (Tính thống kê CUSUM một phía phát hiện suy giảm tỷ lệ hit.)
        """
        if not hits:
            return 0.0
        slack = max(0.005, (self.baseline_hitrate - self.breakeven_hitrate) / 2.0)
        target = self.baseline_hitrate - slack
        s = 0.0
        for h in hits:
            val = 1.0 if h >= 1 else 0.0
            s = max(0.0, s + (target - val))
        return float(s)

    def compute_z_live(self, hits: List[int]) -> float:
        """
        Compute binomial z-score against baseline_hitrate.
        (Tính z_live so với baseline_hitrate.)
        """
        n = len(hits)
        if n == 0:
            return 0.0
        p0 = self.baseline_hitrate
        if p0 <= 0.0 or p0 >= 1.0:
            return 0.0
        k = sum(1 for h in hits if h >= 1)
        se = math.sqrt(p0 * (1.0 - p0) / n)
        if se <= 0.0:
            return 0.0
        return float((k / n - p0) / se)

    @staticmethod
    def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
        """Compute Population Stability Index (PSI) safely.
        (Tính chỉ số ổn định phân phối PSI một cách an toàn.)
        """
        if expected is None or actual is None or len(expected) == 0 or len(actual) == 0:
            return 0.0
        expected_arr = np.nan_to_num(np.asarray(expected, dtype=float), nan=0.0)
        actual_arr = np.nan_to_num(np.asarray(actual, dtype=float), nan=0.0)
        quantiles = np.linspace(0, 100, bins + 1)
        bin_edges = np.unique(np.percentile(expected_arr, quantiles))
        if len(bin_edges) <= 1:
            return 0.0
        bin_edges[0] -= 1e-5
        bin_edges[-1] += 1e-5

        exp_counts, _ = np.histogram(expected_arr, bins=bin_edges)
        act_counts, _ = np.histogram(actual_arr, bins=bin_edges)

        exp_pct = np.clip(exp_counts / len(expected_arr), 1e-4, 1.0)
        act_pct = np.clip(act_counts / len(actual_arr), 1e-4, 1.0)
        return float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))

    @staticmethod
    def _compute_trailing_losing_streak(hits: List[int]) -> int:
        """Count consecutive misses at the tail of the sequence."""
        streak = 0
        for h in reversed(hits):
            if h >= 1:
                break
            streak += 1
        return streak

    @staticmethod
    def _compute_max_cum_drawdown(pnls: List[float]) -> float:
        """Compute maximum cumulative drawdown in VND from settled PnL series."""
        if not pnls:
            return 0.0
        running = 0.0
        peak = 0.0
        max_dd = 0.0
        for pnl in pnls:
            running += float(pnl or 0.0)
            if running > peak:
                peak = running
            dd = peak - running
            if dd > max_dd:
                max_dd = dd
        return float(max_dd)

    @staticmethod
    def _read_b1_chaos_consecutive_days(regime_path: str = "cache/regime_state_latest.json") -> int:
        """Read chaos_consecutive_days from cache/regime_state_latest.json if available."""
        if not os.path.exists(regime_path):
            return 0
        try:
            with open(regime_path, "r", encoding="utf-8") as f:
                data = json.load(f) or {}
            state_str = str(data.get("regime_state") or data.get("state") or "").strip().upper()
            if state_str and state_str != "CHAOS":
                return 0
            return int(data.get("chaos_consecutive_days", 0) or 0)
        except Exception:
            return 0

    def _query_db_signals(
        self,
        db_path: str,
        target_streams: List[str],
        lookback_limit: int = 120,
    ) -> Dict[str, List[Tuple[str, int, int, float, Optional[float]]]]:
        """
        Query settled WIN/LOSE signals from table_model_signals in read-only SQLite mode.
        (Truy vấn tín hiệu đã chốt WIN/LOSE từ table_model_signals ở chế độ chỉ đọc.)
        """
        per_stream: Dict[str, List[Tuple[str, int, int, float, Optional[float]]]] = {
            s: [] for s in target_streams
        }
        db_file = Path(db_path)
        if not db_file.exists():
            return per_stream

        conn = None
        try:
            conn = sqlite3.connect(f"{db_file.resolve().as_uri()}?mode=ro", uri=True)
            for stream in target_streams:
                rows = conn.execute(
                    """
                    SELECT date, id, status, actual_pnl, confidence_score
                    FROM table_model_signals
                    WHERE (model_name = ? OR model_name = ? OR model_name LIKE ?)
                      AND UPPER(status) IN ('WIN', 'LOSE', 'LOSS', 'HIT', 'MISS')
                    ORDER BY date DESC, id DESC
                    LIMIT ?
                    """,
                    (stream, f"MB_{stream}", f"%{stream}%", int(lookback_limit)),
                ).fetchall()
                chronological = []
                for date_val, row_id, status_val, pnl_val, conf_val in reversed(rows):
                    status_upper = str(status_val or "").upper()
                    is_win = status_upper in ("WIN", "HIT") or (
                        status_upper not in ("LOSE", "LOSS", "MISS") and float(pnl_val or 0.0) > 0.0
                    )
                    conf_float = float(conf_val) if conf_val is not None else None
                    chronological.append(
                        (
                            str(date_val or ""),
                            int(row_id or 0),
                            1 if is_win else 0,
                            float(pnl_val or 0.0),
                            conf_float,
                        )
                    )
                per_stream[stream] = chronological
        except Exception as exc:
            logger.debug(f"[DRIFT-SENTINEL] Failed querying {db_path}: {exc}")
        finally:
            if conn is not None:
                conn.close()
        return per_stream

    def _evaluate_series(
        self,
        hits: List[int],
        pnls: Optional[List[float]] = None,
        confidences: Optional[List[float]] = None,
        b1_chaos_days: int = 0,
    ) -> Dict[str, Any]:
        """Compute drift metrics and graduated throttle level for a single hit series."""
        n = len(hits)
        k_hits = sum(1 for h in hits if h >= 1)
        win_rate = (k_hits / n) if n > 0 else 0.0
        sprt_llr = self.compute_sprt_llr(hits)
        cusum_stat = self.compute_cusum(hits)
        z_live = self.compute_z_live(hits)

        psi_proba = 0.0
        if confidences and len(confidences) >= 20:
            mid = len(confidences) // 2
            psi_proba = self.compute_psi(
                np.asarray(confidences[:mid], dtype=float),
                np.asarray(confidences[mid:], dtype=float),
            )

        losing_streak = self._compute_trailing_losing_streak(hits)
        max_cum_dd = self._compute_max_cum_drawdown(pnls or [])

        sprt_breach = self.should_trigger_retrain(sprt_llr)
        cusum_breach = cusum_stat >= self.cusum_breach_threshold
        cusum_warning = cusum_stat >= self.cusum_warning_threshold
        trigger_retrain = sprt_breach or cusum_breach

        red_reasons: List[str] = []
        yellow_reasons: List[str] = []

        if n >= self.min_live_trades and z_live <= self.red_z_live:
            red_reasons.append(f"z_live={z_live:.2f} <= {self.red_z_live} (n={n})")
        if trigger_retrain:
            if sprt_breach:
                red_reasons.append(f"sprt_llr={sprt_llr:.2f} >= {self.sprt_threshold}")
            if cusum_breach:
                red_reasons.append(f"cusum_stat={cusum_stat:.2f} >= {self.cusum_breach_threshold}")
        if max_cum_dd > self.max_cum_dd_vnd:
            red_reasons.append(f"max_cum_dd_vnd={max_cum_dd:.0f} > {self.max_cum_dd_vnd:.0f}")
        if losing_streak >= self.max_losing_streak:
            red_reasons.append(f"losing_streak={losing_streak} >= {self.max_losing_streak}")

        if n > 0 and self.red_z_live < z_live < self.yellow_z_live:
            yellow_reasons.append(f"{self.red_z_live} < z_live={z_live:.2f} < {self.yellow_z_live}")
        if cusum_warning and not cusum_breach:
            yellow_reasons.append(f"cusum_stat={cusum_stat:.2f} >= {self.cusum_warning_threshold}")
        if b1_chaos_days >= self.b1_chaos_consecutive_days_threshold:
            yellow_reasons.append(
                f"b1_chaos_consecutive_days={b1_chaos_days} >= {self.b1_chaos_consecutive_days_threshold}"
            )

        if red_reasons:
            level = "RED"
            multiplier = self.red_multiplier
            retrain_recommended = True
            reason = "; ".join(red_reasons)
        elif yellow_reasons:
            level = "YELLOW"
            multiplier = self.yellow_multiplier
            retrain_recommended = True
            reason = "; ".join(yellow_reasons)
        else:
            level = "GREEN"
            multiplier = 1.0
            retrain_recommended = False
            reason = "Within nominal baseline thresholds"

        return {
            "n_samples": n,
            "k_hits": k_hits,
            "win_rate": round(win_rate, 4),
            "sprt_llr": round(sprt_llr, 4),
            "cusum_stat": round(cusum_stat, 4),
            "z_live": round(z_live, 4),
            "psi_proba": round(psi_proba, 4),
            "max_cum_dd_vnd": round(max_cum_dd, 2),
            "losing_streak": losing_streak,
            "trigger_retrain": trigger_retrain,
            "level": level,
            "multiplier": multiplier,
            "retrain_recommended": retrain_recommended,
            "reason": reason,
        }

    def check_all(
        self,
        recent_hits: Optional[List[int]] = None,
        db_path: str = "dinhso.db",
        streams: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Kiểm tra toàn diện drift & Graduated Throttle cho M1 Match2 và các luồng liên quan.
        Khi recent_hits là None hoặc [], tự động truy vấn tín hiệu WIN/LOSE từ DB (read-only).
        """
        target_streams = list(streams) if streams else list(DEFAULT_DRIFT_STREAMS)
        b1_chaos_days = self._read_b1_chaos_consecutive_days()
        stream_reports: Dict[str, Dict[str, Any]] = {}

        if recent_hits:
            clean_hits = [1 if int(h) >= 1 else 0 for h in recent_hits]
            agg = self._evaluate_series(clean_hits, b1_chaos_days=b1_chaos_days)
            stream_reports[self.model_name] = agg
        else:
            db_rows = self._query_db_signals(db_path=db_path, target_streams=target_streams)
            combined_rows: List[Tuple[str, int, int, float, Optional[float]]] = []
            for stream_name, rows in db_rows.items():
                s_hits = [r[2] for r in rows]
                s_pnls = [r[3] for r in rows]
                s_confs = [r[4] for r in rows if r[4] is not None]
                stream_reports[stream_name] = self._evaluate_series(
                    s_hits, pnls=s_pnls, confidences=s_confs, b1_chaos_days=b1_chaos_days
                )
                combined_rows.extend(rows)

            combined_rows.sort(key=lambda item: (item[0], item[1]))
            agg_hits = [r[2] for r in combined_rows]
            agg_confs = [r[4] for r in combined_rows if r[4] is not None]
            # Do NOT sum overlapping multi-stream PnLs (kVND + multiple VND portfolios) into one inflated DD curve
            # (Không cộng dồn PnL nhiều luồng/danh mục trùng ngày gây nhân 3 lần Drawdown ảo)
            agg_pnls_safe = [r[3] for r in combined_rows] if len(target_streams) == 1 else None
            agg = self._evaluate_series(
                agg_hits, pnls=agg_pnls_safe, confidences=agg_confs, b1_chaos_days=b1_chaos_days
            )
            if len(target_streams) > 1:
                agg = dict(agg)
                agg["max_cum_dd_vnd"] = round(
                    max((float(r.get("max_cum_dd_vnd", 0.0)) for r in stream_reports.values()), default=0.0),
                    2,
                )

            # Escalate aggregate throttle if any individual active stream breached RED/YELLOW
            severity_rank = {"GREEN": 0, "YELLOW": 1, "RED": 2}
            worst_stream_name = None
            worst_report = agg
            for s_name, s_rep in stream_reports.items():
                if s_rep["n_samples"] > 0 and severity_rank[s_rep["level"]] > severity_rank[worst_report["level"]]:
                    worst_report = s_rep
                    worst_stream_name = s_name
            if worst_stream_name is not None:
                agg = dict(agg)
                agg["level"] = worst_report["level"]
                agg["multiplier"] = worst_report["multiplier"]
                agg["retrain_recommended"] = worst_report["retrain_recommended"]
                agg["trigger_retrain"] = agg["trigger_retrain"] or worst_report["trigger_retrain"]
                agg["reason"] = f"[{worst_stream_name}] {worst_report['reason']}"

        throttle = {
            "level": agg["level"],
            "multiplier": agg["multiplier"],
            "retrain_recommended": agg["retrain_recommended"],
            "reason": agg["reason"],
        }

        return {
            "model_name": self.model_name,
            "baseline_hitrate": self.baseline_hitrate,
            "breakeven_hitrate": self.breakeven_hitrate,
            "n_samples": agg["n_samples"],
            "k_hits": agg["k_hits"],
            "win_rate": agg["win_rate"],
            "sprt_llr": agg["sprt_llr"],
            "cusum_stat": agg["cusum_stat"],
            "z_live": agg["z_live"],
            "psi_proba": agg["psi_proba"],
            "max_cum_dd_vnd": agg["max_cum_dd_vnd"],
            "losing_streak": agg["losing_streak"],
            "b1_chaos_consecutive_days": b1_chaos_days,
            "trigger_retrain": agg["trigger_retrain"],
            "drift_status": agg["level"],
            "graduated_throttle": throttle,
            "streams": stream_reports,
            "updated_at": datetime.now().isoformat(),
        }

    def evaluate_recent_signals(self, hits: List[int]) -> Dict[str, Any]:
        """Đánh giá toàn diện chuỗi tín hiệu gần đây."""
        n = len(hits)
        if n == 0:
            return {"status": "INSUFFICIENT_DATA", "n_samples": 0}

        k_hits = sum(1 for h in hits if h >= 1)
        win_rate = k_hits / n
        llr = self.compute_sprt_llr(hits)
        trigger_retrain = self.should_trigger_retrain(llr)

        return {
            "model_name": self.model_name,
            "n_samples": n,
            "k_hits": k_hits,
            "win_rate": round(win_rate, 4),
            "sprt_llr": round(llr, 4),
            "sprt_threshold": self.sprt_threshold,
            "trigger_retrain": trigger_retrain,
            "status": "DRIFT_DETECTED" if trigger_retrain else "HEALTHY",
        }


UnifiedDriftMonitor = M1Match2DriftSentinel


def resolve_stream_throttle(
    drift_data: Optional[Dict[str, Any]],
    primary_vehicle: str = "PF_MB_pa3",
) -> Optional[Dict[str, Any]]:
    """
    Resolve graduated throttle with priority on active primary_vehicle stream.
    Falls back to top-level graduated_throttle / level when stream samples == 0 or absent.
    (Ưu tiên lấy Graduated Throttle theo luồng primary_vehicle nếu có mẫu thật, fallback về cấp độ tổng.)
    """
    if not isinstance(drift_data, dict) or not drift_data:
        return None

    mult_map = {"GREEN": 1.0, "YELLOW": 0.5, "RED": 0.0}
    streams = drift_data.get("streams")
    if isinstance(streams, dict) and primary_vehicle in streams:
        st = streams.get(primary_vehicle)
        if isinstance(st, dict) and int(st.get("n_samples", 0) or 0) > 0:
            s_lvl = str(st.get("level") or "").strip().upper()
            if s_lvl in mult_map:
                return {
                    "level": s_lvl,
                    "multiplier": float(st.get("multiplier", mult_map[s_lvl])),
                    "retrain_recommended": bool(st.get("retrain_recommended", s_lvl in ("YELLOW", "RED"))),
                    "reason": str(st.get("reason", "")),
                }

    gt = drift_data.get("graduated_throttle")
    if isinstance(gt, dict) and gt.get("level"):
        g_lvl = str(gt.get("level") or "").strip().upper()
        if g_lvl in mult_map:
            return {
                "level": g_lvl,
                "multiplier": float(gt.get("multiplier", mult_map[g_lvl])),
                "retrain_recommended": bool(gt.get("retrain_recommended", g_lvl in ("YELLOW", "RED"))),
                "reason": str(gt.get("reason", "")),
            }

    r_lvl = str(drift_data.get("throttle_level") or drift_data.get("level") or "").strip().upper()
    if r_lvl in mult_map:
        return {
            "level": r_lvl,
            "multiplier": float(drift_data.get("multiplier", mult_map[r_lvl])),
            "retrain_recommended": bool(drift_data.get("retrain_recommended", r_lvl in ("YELLOW", "RED"))),
            "reason": str(drift_data.get("reason", "")),
        }

    return None

