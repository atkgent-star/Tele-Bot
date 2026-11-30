# -*- coding: utf-8 -*-
"""
Causal Rolling Confidence Gate & Legacy M2 Compatibility Shim (Sprint 63).
=========================================================================
Cung cấp Single Source of Truth (SSoT) cho:
1. apply_m2_legacy_time_compat_shim(): Ánh xạ 90 cột m2_<hash>_{BZ,MH,QM}-Time_* từ m2_global_*
   và pca_dim_0..4 (chỉ khi model legacy yêu cầu và m2_global_* có mặt).
2. CausalRollingConfidenceGate: Đánh giá cổng tự tin trượt nhân quả (W=60, shift(1) strict date < infer_date,
   mid-rank percentile cho p1 và raw_gap12 = p1 - p2) với 2 chế độ sniper_2gate (0/0/1) & smart_tier_rg (0/1B:1/T2:2).
3. get_rolling_gate_scores(): Trích xuất điểm số chưa bị chuẩn hóa min-max cho Poisson/Ranking (GAP-03).
4. check_pilot_circuit_breaker(): Cầu chì kiểm soát chuỗi thua và drawdown cho giai đoạn Pilot 30 ngày.
"""
from __future__ import annotations

import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

try:
    from filelock import FileLock
except ImportError:  # pragma: no cover
    FileLock = None

logger = logging.getLogger("CausalRollingConfidenceGate")

_LEGACY_M2_TIME_RE = re.compile(
    r"^m2_([0-9a-fA-F]{8,32})_(BZ-Time|MH-Time|QM-Time)_(lag1|lag2|lag3|hit_rate_3d|sinh_count|khac_count)$"
)
_LEGACY_PCA_RE = re.compile(r"^pca_dim_(\d+)$")

DEFAULT_HISTORY_DIR = "cache/rolling_gate_history"
DEFAULT_SUBMODE = "sniper_2gate"
DEFAULT_WINDOW_DAYS = 60
DEFAULT_MIN_WARMUP_DAYS = 20
DEFAULT_P1_MIN_PCT = 40.0
DEFAULT_RAW_GAP12_MIN_PCT = 50.0

DEFAULT_TIER_MULTIPLIERS: Dict[str, Dict[str, float]] = {
    "sniper_2gate": {"T0": 0.0, "T1A": 0.0, "T1B": 0.0, "T2": 1.0},
    "smart_tier_rg": {"T0": 0.0, "T1A": 0.0, "T1B": 1.0, "T2": 2.0},
}


def apply_m2_legacy_time_compat_shim(
    df: Optional[pd.DataFrame],
    required_features: Optional[Iterable[str]],
    fill_pca: bool = True,
) -> Tuple[Optional[pd.DataFrame], int]:
    """Reconstruct missing legacy m2_<hash>_{BZ,MH,QM}-Time_* & pca_dim_0..4 from m2_global_*.
    (Tái tạo các cột legacy M2 *-Time từ m2_global_* chỉ khi model legacy yêu cầu; no-op với model mới.)
    """
    if df is None or not isinstance(df, pd.DataFrame) or df.empty or not required_features:
        return df, 0

    req_list = [str(c) for c in required_features]
    legacy_matches: List[Tuple[str, str, str, str]] = []
    pca_missing: List[str] = []

    for col in req_list:
        if col in df.columns:
            continue
        m_time = _LEGACY_M2_TIME_RE.match(col)
        if m_time:
            legacy_matches.append((col, m_time.group(1), m_time.group(2), m_time.group(3)))
            continue
        if fill_pca and _LEGACY_PCA_RE.match(col):
            pca_missing.append(col)

    # Strictly no-op when model does not require any missing m2_<hash>_*-Time_* columns
    # (Tuyệt đối không can thiệp vào m1_match2, m3_match2 hay model M2 thế hệ mới)
    if not legacy_matches:
        return df, 0

    # EC-1: Fail-closed if any required m2_global_{eng}_{lag1..3|hit_rate_3d} source column is missing
    needed_global_sources = {
        f"m2_global_{eng}_{suf}"
        for _, _, eng, suf in legacy_matches
        if suf in ("lag1", "lag2", "lag3", "hit_rate_3d")
    }
    missing_sources = sorted(src for src in needed_global_sources if src not in df.columns)
    if missing_sources:
        logger.warning(
            "[M2-COMPAT-SHIM] Thiếu cột nguồn m2_global_* (%s) -> không tạo dữ liệu giả, để SCHEMA-GUARD fail-closed.",
            missing_sources[:5],
        )
        return df, 0

    n_rows = len(df)
    shim_cols: Dict[str, np.ndarray] = {}
    warned_dict_engines = set()

    for col, _u_hash, eng, suf in legacy_matches:
        if suf in ("lag1", "lag2", "lag3", "hit_rate_3d"):
            src_col = f"m2_global_{eng}_{suf}"
            shim_cols[col] = pd.to_numeric(df[src_col], errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
        else:
            # sinh_count / khac_count
            global_sk = f"m2_global_{eng}_{suf}"
            if global_sk in df.columns:
                vals = pd.to_numeric(df[global_sk], errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
                if np.any(vals != 0.0) and eng not in warned_dict_engines:
                    logger.warning(
                        "[M2-COMPAT-SHIM] Phát hiện %s có giá trị khác 0 -> dùng giá trị nguồn thay vì điền 0.",
                        global_sk,
                    )
                    warned_dict_engines.add(eng)
                shim_cols[col] = vals
            else:
                shim_cols[col] = np.zeros(n_rows, dtype=np.float64)

    for p_col in pca_missing:
        shim_cols[p_col] = np.zeros(n_rows, dtype=np.float64)

    if not shim_cols:
        return df, 0

    df_out = pd.concat([df, pd.DataFrame(shim_cols, index=df.index)], axis=1)
    logger.info(
        "[M2-COMPAT-SHIM] Đã ánh xạ %d cột legacy M2 (time=%d, pca=%d).",
        len(shim_cols),
        len(legacy_matches),
        len(pca_missing),
    )
    return df_out, len(shim_cols)


def compute_midrank_percentile(history_vals: Sequence[float], current_val: float) -> float:
    """Compute mid-rank percentile in [0, 100] using strictly past history values.
    (Tính phân vị mid-rank trong [0, 100] để chống thổi phồng khi các giá trị trùng nhau.)
    """
    arr = np.asarray(history_vals, dtype=np.float64).ravel()
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0 or not np.isfinite(current_val):
        return 0.0
    lt = float(np.sum(arr < float(current_val)))
    eq = float(np.sum(arr == float(current_val)))
    return float((lt + 0.5 * eq) / float(len(arr)) * 100.0)


def compute_day_p1_and_raw_gap12(scores_arr: Any) -> Tuple[float, float, bool]:
    """Compute top-1 score (p1), top-1 minus top-2 gap (raw_gap12), and validity flag.
    (Tính p1, raw_gap12 = p1 - p2 và kiểm tra phân phối điểm ngày không bị phẳng/NaN.)
    """
    if scores_arr is None:
        return 0.0, 0.0, False
    arr = np.asarray(scores_arr, dtype=np.float64).ravel()
    if len(arr) < 2 or not np.all(np.isfinite(arr)):
        arr = arr[np.isfinite(arr)]
    if len(arr) < 2 or float(np.std(arr)) < 1e-9:
        return (float(np.max(arr)) if len(arr) > 0 else 0.0), 0.0, False
    desc = np.sort(arr)[::-1]
    p1 = float(desc[0])
    p2 = float(desc[1])
    return p1, float(p1 - p2), True


def get_rolling_gate_scores(
    model: Any,
    X: Any,
    objective_mode: Optional[str] = None,
    aligned_X: Any = None,
) -> np.ndarray:
    """Extract unscaled scores for rolling confidence gate without min-max clamping regressors to p1=1.0 (GAP-03).
    (Lấy điểm thô cho Rolling Gate: dùng predict_raw đối với Poisson/Ranking để không bị kẹt p1=1.0.)
    """
    X_in = aligned_X if aligned_X is not None else X
    obj = str(
        objective_mode
        or getattr(model, "objective_mode", "")
        or ""
    ).strip().lower()
    is_regressor_obj = (
        obj.startswith("count")
        or obj.startswith("rank")
        or "poisson" in obj
        or "tweedie" in obj
        or "reg" in obj
    )

    if hasattr(model, "predict_raw") and (is_regressor_obj or not hasattr(model, "predict_proba") or obj != "binary"):
        raw_vals = np.asarray(model.predict_raw(X_in), dtype=np.float64).ravel()
        return raw_vals

    if hasattr(model, "predict_proba"):
        probas = np.asarray(model.predict_proba(X_in), dtype=np.float64)
        if probas.ndim == 2 and probas.shape[1] >= 2:
            return probas[:, 1].ravel()
        return probas.ravel()

    if hasattr(model, "predict"):
        preds = np.asarray(model.predict(X_in), dtype=np.float64)
        if preds.ndim == 2 and preds.shape[1] >= 2:
            return preds[:, 1].ravel()
        return preds.ravel()

    raise TypeError(f"Unsupported model type for rolling gate scoring: {type(model)}")


def resolve_rolling_gate_config(thr_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Normalize rolling_gate block from champion threshold metadata with safe defaults.
    (Chuẩn hóa cấu hình rolling_gate từ *_threshold.json với giá trị mặc định an toàn.)
    """
    meta = thr_meta if isinstance(thr_meta, dict) else {}
    rg = meta.get("rolling_gate") if isinstance(meta.get("rolling_gate"), dict) else {}
    submode = str(rg.get("submode") or DEFAULT_SUBMODE).strip().lower()
    if submode not in DEFAULT_TIER_MULTIPLIERS:
        submode = DEFAULT_SUBMODE
    base_mults = dict(DEFAULT_TIER_MULTIPLIERS[submode])
    custom_mults = rg.get("tier_multipliers")
    if isinstance(custom_mults, dict):
        for tk in ("T0", "T1A", "T1B", "T2"):
            if tk in custom_mults and custom_mults[tk] is not None:
                try:
                    base_mults[tk] = float(custom_mults[tk])
                except (TypeError, ValueError):
                    pass

    return {
        "submode": submode,
        "window_days": max(1, int(rg.get("window_days", DEFAULT_WINDOW_DAYS) or DEFAULT_WINDOW_DAYS)),
        "min_warmup_days": max(1, int(rg.get("min_warmup_days", DEFAULT_MIN_WARMUP_DAYS) or DEFAULT_MIN_WARMUP_DAYS)),
        "p1_min_pct": float(rg.get("p1_min_pct", DEFAULT_P1_MIN_PCT) if rg.get("p1_min_pct") is not None else DEFAULT_P1_MIN_PCT),
        "raw_gap12_min_pct": float(
            rg.get("raw_gap12_min_pct", DEFAULT_RAW_GAP12_MIN_PCT)
            if rg.get("raw_gap12_min_pct") is not None
            else DEFAULT_RAW_GAP12_MIN_PCT
        ),
        "tier_multipliers": base_mults,
        "pilot_guard": dict(rg.get("pilot_guard") or {}),
    }


def check_pilot_circuit_breaker(
    daily_pnls: Sequence[float],
    max_dd_limit_vnd: float = 2_362_500.0,
    lose_streak_limit: int = 6,
) -> Dict[str, Any]:
    """Evaluate M2 30-day pilot drawdown & losing-streak alert thresholds (AC-S63-15).
    (Kiểm tra cầu chì cảnh báo chuỗi thua >= 6 hoặc sụt giảm >= 1.5x MaxDD_OOS trong giai đoạn Pilot.)
    """
    pnls = [float(x) for x in (daily_pnls or [])]
    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    cur_streak = 0
    max_streak = 0

    for p in pnls:
        cum += p
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd:
            max_dd = dd
        if p < 0.0:
            cur_streak += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
        elif p > 0.0:
            cur_streak = 0

    streak_hit = cur_streak >= int(lose_streak_limit)
    dd_hit = max_dd >= float(max_dd_limit_vnd)
    triggered = bool(streak_hit or dd_hit)
    reasons = []
    if streak_hit:
        reasons.append(f"LOSE_STREAK({cur_streak}>={lose_streak_limit})")
    if dd_hit:
        reasons.append(f"DRAWDOWN({max_dd:.0f}>={float(max_dd_limit_vnd):.0f})")

    return {
        "triggered": triggered,
        "reason": "; ".join(reasons) if reasons else "OK",
        "current_lose_streak": int(cur_streak),
        "max_lose_streak": int(max_streak),
        "max_drawdown_vnd": round(float(max_dd), 2),
        "max_dd_limit_vnd": round(float(max_dd_limit_vnd), 2),
        "lose_streak_limit": int(lose_streak_limit),
        "recommended_action": "PAUSE_OR_HALF_SIZE_REVIEW" if triggered else "CONTINUE_PILOT",
    }


class CausalRollingConfidenceGate:
    """
    Cổng Tự Tin Trượt Nhân Quả (Zero-Lookahead, Per-Champion Buffer).
    Sử dụng strictly `date < infer_date` trong cửa sổ W ngày (mặc định 60d) để tính
    phân vị mid-rank của (p1, raw_gap12) và phân loại thành 4 tầng T0 / T1A / T1B / T2.
    """

    def __init__(self, history_dir: str = DEFAULT_HISTORY_DIR):
        self.history_dir = Path(history_dir)

    def history_path(self, champion_id: str) -> Path:
        safe_cid = re.sub(r"[^A-Za-z0-9_.\-]", "_", str(champion_id or "default_champion"))
        return self.history_dir / f"{safe_cid}.jsonl"

    def load_history(self, champion_id: str) -> List[Dict[str, Any]]:
        """Load deduplicated per-date history sorted ascending by date (Đọc buffer theo ngày tăng dần)."""
        path = self.history_path(champion_id)
        if not path.exists():
            return []
        by_date: Dict[str, Dict[str, Any]] = {}
        try:
            with path.open("r", encoding="utf-8") as fp:
                for line in fp:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        rec = json.loads(s)
                    except json.JSONDecodeError:
                        continue
                    d_str = str(rec.get("date", ""))[:10]
                    if not d_str:
                        continue
                    p1_v = float(rec.get("p1", 0.0))
                    rg_v = float(rec.get("raw_gap12", 0.0))
                    if np.isfinite(p1_v) and np.isfinite(rg_v):
                        by_date[d_str] = {"date": d_str, "p1": p1_v, "raw_gap12": rg_v}
        except Exception as exc:
            logger.warning("[ROLLING-GATE] Lỗi đọc history %s: %s", path, exc)
            return []
        return [by_date[d] for d in sorted(by_date.keys())]

    def _write_history_atomic(self, path: Path, records: List[Dict[str, Any]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            with tmp_path.open("w", encoding="utf-8") as fp:
                for rec in records:
                    fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def upsert_history_record(
        self,
        champion_id: str,
        record: Dict[str, Any],
        max_records: int = 400,
    ) -> List[Dict[str, Any]]:
        """Atomically & idempotently upsert a single date record into <champion_id>.jsonl.
        (Ghi/cập nhật nguyên tử 1 bản ghi theo ngày, tránh trùng dòng khi chạy lại cùng ngày.)
        """
        d_str = str(record.get("date", ""))[:10]
        if not d_str:
            raise ValueError("Rolling history record requires a valid 'date'")
        p1_v = float(record.get("p1", 0.0))
        rg_v = float(record.get("raw_gap12", 0.0))
        if not (np.isfinite(p1_v) and np.isfinite(rg_v)):
            raise ValueError("Rolling history record requires finite p1 and raw_gap12")

        path = self.history_path(champion_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = path.with_suffix(".lock")

        def _do_upsert() -> List[Dict[str, Any]]:
            existing = self.load_history(champion_id)
            by_date = {r["date"]: r for r in existing}
            by_date[d_str] = {"date": d_str, "p1": p1_v, "raw_gap12": rg_v}
            sorted_recs = [by_date[d] for d in sorted(by_date.keys())]
            if max_records > 0 and len(sorted_recs) > max_records:
                sorted_recs = sorted_recs[-max_records:]
            self._write_history_atomic(path, sorted_recs)
            return sorted_recs

        if FileLock is not None:
            with FileLock(str(lock_path), timeout=5.0):
                return _do_upsert()
        return _do_upsert()

    def backfill_history_same_model(
        self,
        champion_id: str,
        df_history: pd.DataFrame,
        score_fn: Callable[[pd.DataFrame], np.ndarray],
        target_date: str,
        window_days: int = DEFAULT_WINDOW_DAYS,
        persist: bool = True,
    ) -> List[Dict[str, Any]]:
        """Backfill up to W past draw days strictly < target_date using the exact active model scorer.
        (Lấp đầy W ngày quá khứ trước target_date bằng chính artifact model đang chạy — REQ-F-6304.)
        """
        if df_history is None or df_history.empty or "date" not in df_history.columns:
            return []
        cutoff_d = str(target_date)[:10]
        work = df_history.copy()
        work["_d10"] = work["date"].astype(str).str.slice(0, 10)
        past_dates = sorted(d for d in work["_d10"].unique() if d < cutoff_d)
        if not past_dates:
            return []
        selected_dates = past_dates[-max(1, int(window_days)) :]

        records: List[Dict[str, Any]] = []
        for d_str in selected_dates:
            day_df = work[work["_d10"] == d_str].drop(columns=["_d10"])
            try:
                scores = score_fn(day_df)
            except Exception as exc:
                logger.warning("[ROLLING-GATE] Backfill skip ngày %s cho %s: %s", d_str, champion_id, exc)
                continue
            p1, rg, is_valid = compute_day_p1_and_raw_gap12(scores)
            if is_valid:
                records.append({"date": d_str, "p1": p1, "raw_gap12": rg})

        if persist and records:
            path = self.history_path(champion_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            existing = self.load_history(champion_id)
            by_date = {r["date"]: r for r in existing}
            for r in records:
                by_date[r["date"]] = r
            merged = [by_date[d] for d in sorted(by_date.keys())]
            if FileLock is not None:
                with FileLock(str(path.with_suffix(".lock")), timeout=5.0):
                    self._write_history_atomic(path, merged)
            else:
                self._write_history_atomic(path, merged)
        return records

    def evaluate(
        self,
        infer_date: str,
        preds_arr: Any,
        cfg: Optional[Dict[str, Any]] = None,
        history: Optional[List[Dict[str, Any]]] = None,
        champion_id: Optional[str] = None,
        auto_upsert: bool = False,
    ) -> Dict[str, Any]:
        """Evaluate strictly causal rolling confidence gate for infer_date.
        (Đánh giá cổng tự tin trượt nhân quả: chỉ đọc bản ghi < infer_date trong W ngày gần nhất.)
        """
        norm_cfg = resolve_rolling_gate_config({"rolling_gate": cfg or {}})
        submode = norm_cfg["submode"]
        window_days = norm_cfg["window_days"]
        min_warmup = norm_cfg["min_warmup_days"]
        p1_min_pct = norm_cfg["p1_min_pct"]
        rg_min_pct = norm_cfg["raw_gap12_min_pct"]
        tier_mults = norm_cfg["tier_multipliers"]

        infer_d = str(infer_date)[:10]
        p1, raw_gap12, is_valid = compute_day_p1_and_raw_gap12(preds_arr)

        if history is None and champion_id:
            history = self.load_history(champion_id)

        # Strictly past dates (< infer_d) deduplicated and sorted ascending
        past_by_date: Dict[str, Dict[str, float]] = {}
        for rec in (history or []):
            d_rec = str(rec.get("date", ""))[:10]
            if not d_rec or d_rec >= infer_d:
                continue
            rp1 = float(rec.get("p1", np.nan))
            rrg = float(rec.get("raw_gap12", np.nan))
            if np.isfinite(rp1) and np.isfinite(rrg):
                past_by_date[d_rec] = {"p1": rp1, "raw_gap12": rrg}

        past_dates_sorted = sorted(past_by_date.keys())[-window_days:]
        past_window = [past_by_date[d] for d in past_dates_sorted]
        hist_len = len(past_window)

        # Persist current valid observation AFTER computing past_window (never leaks into today)
        if auto_upsert and champion_id and is_valid:
            try:
                self.upsert_history_record(champion_id, {"date": infer_d, "p1": p1, "raw_gap12": raw_gap12})
            except Exception as exc:
                logger.warning("[ROLLING-GATE] Không thể ghi upsert history cho %s: %s", champion_id, exc)

        if not is_valid:
            return {
                "allowed": False,
                "tier": "T0",
                "stake_multiplier": 0.0,
                "reason": "INVALID_PRED_DISTRIBUTION",
                "submode": submode,
                "p1": round(float(p1), 6),
                "raw_gap12": round(float(raw_gap12), 6),
                "r_p1": 0.0,
                "r_raw_gap12": 0.0,
                "history_len": hist_len,
            }

        if hist_len < min_warmup:
            return {
                "allowed": False,
                "tier": "T0",
                "stake_multiplier": 0.0,
                "reason": "INSUFFICIENT_ROLLING_WARMUP",
                "submode": submode,
                "p1": round(float(p1), 6),
                "raw_gap12": round(float(raw_gap12), 6),
                "r_p1": 0.0,
                "r_raw_gap12": 0.0,
                "history_len": hist_len,
            }

        hist_p1 = [r["p1"] for r in past_window]
        hist_rg = [r["raw_gap12"] for r in past_window]
        r_p1 = compute_midrank_percentile(hist_p1, p1)
        r_rg = compute_midrank_percentile(hist_rg, raw_gap12)

        c1 = r_p1 >= p1_min_pct
        c2 = r_rg >= rg_min_pct
        if c1 and c2:
            tier = "T2"
        elif c1 and not c2:
            tier = "T1A"
        elif not c1 and c2:
            tier = "T1B"
        else:
            tier = "T0"

        mult = float(tier_mults.get(tier, 0.0))
        allowed = bool(mult > 0.0)
        reason = "OK" if allowed else f"ROLLING_2GATE_{tier}_BLOCKED"

        return {
            "allowed": allowed,
            "tier": tier,
            "stake_multiplier": mult if allowed else 0.0,
            "reason": reason,
            "submode": submode,
            "p1": round(float(p1), 6),
            "raw_gap12": round(float(raw_gap12), 6),
            "r_p1": round(float(r_p1), 2),
            "r_raw_gap12": round(float(r_rg), 2),
            "history_len": hist_len,
        }
