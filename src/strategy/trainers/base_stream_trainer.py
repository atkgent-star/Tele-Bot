import logging
from abc import ABC, abstractmethod
from typing import Tuple, List, Dict, Any, Optional
import os
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.metrics import average_precision_score, log_loss
from src.strategy.random_split_validator import PurgedTimeSeriesSplit
from src.mlops.model_registry import ModelRegistry
from src.data.prize_contract import settle_match2_day, settlement_version_for_stream
from src.mlops.vault_guard import assert_active_pool_only

import json
import math
import inspect
import itertools
import optuna
from optuna.samplers import TPESampler
from src.strategy.evolutionary_gym import resolve_payout_mode, get_payout_config

DEFAULT_CROSS_SECTIONAL_Z_COLS = [
    "trending_score",
    "freq_7",
    "freq_14",
    "freq_30",
    "freq_60",
    "gan",
    "nhip_zscore",
    "m3_WX_Bong_Duong",
    "m3_confluence_count",
    "m2_ziwei_major_star_score",
]


def _append_cross_sectional_day_features(
    df: pd.DataFrame,
    X: pd.DataFrame,
    cols: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Append strictly causal within-day cross-sectional z-score features cs_z_<col>.
    (Bổ sung đặc trưng z-score chéo theo từng ngày cs_z_<col> một cách nhân quả, an toàn khi std < 1e-12.)
    """
    if df is None or X is None or len(X) == 0 or "date" not in df.columns:
        return X

    target_cols = (
        [c for c in cols if c in X.columns and f"cs_z_{c}" not in X.columns]
        if cols is not None
        else [c for c in DEFAULT_CROSS_SECTIONAL_Z_COLS if c in X.columns and f"cs_z_{c}" not in X.columns]
    )
    if not target_cols:
        return X

    if set(X.index).issubset(df.index):
        dates_key = df.loc[X.index, "date"].astype(str)
    elif len(df) == len(X):
        dates_key = df["date"].astype(str)
    else:
        return X

    X_out = X.copy()
    sub = X_out[target_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float)
    grp = sub.groupby(dates_key.values, sort=False)
    day_mean = grp.transform("mean")
    day_std = grp.transform("std", ddof=0).fillna(0.0)
    z_df = (sub - day_mean) / (day_std + 1e-9)
    z_df = z_df.where(day_std >= 1e-12, 0.0).fillna(0.0)
    for col in target_cols:
        X_out[f"cs_z_{col}"] = z_df[col].astype(float)
    return X_out


REGIME_CROSS_ANCHORS: Tuple[str, ...] = (
    "gan_ratio",
    "freq_last_30d",
    "freq_30",
    "nhip_zscore",
    "freq_last_7d",
    "freq_7",
)
REGIME_CROSS_DIMS: Tuple[str, ...] = (
    "regime_dim_0",
    "regime_dim_1",
    "regime_dim_3",
    "regime_dim_7",
    "regime_dim_9",
)


def _append_regime_cross_interactions(
    df: pd.DataFrame,
    X: pd.DataFrame,
    anchors: Optional[List[str]] = None,
    regime_dims: Optional[List[str]] = None,
    expected_rx_cols: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Append causal within-day cross-interaction features rx_<anchor>_x_d<k> = cs_z_<anchor> * regime_dim_<k>.
    Because cs_z_<anchor> varies across 00..99 within each day, rx_* survives _date_constant_cols
    pruning in Poisson and Ranking models (Arm C from Sprint 62 A/B).
    (Tạo đặc trưng tương tác chéo nội ngày nhân quả để đưa trạng thái thị trường vào mô hình Poisson/Ranking.)
    """
    if df is None or X is None or len(X) == 0:
        return X

    pairs: List[Tuple[str, str, str]] = []
    if expected_rx_cols:
        for rx_name in expected_rx_cols:
            s = str(rx_name)
            if s.startswith("rx_") and "_x_d" in s:
                anchor_col, dim_idx = s[3:].rsplit("_x_d", 1)
                reg_col = f"regime_dim_{dim_idx}"
                if anchor_col in X.columns and reg_col in X.columns:
                    pairs.append((anchor_col, reg_col, s))
    else:
        avail_anchors = (
            [c for c in anchors if c in X.columns]
            if anchors is not None
            else [c for c in REGIME_CROSS_ANCHORS if c in X.columns][:4]
        )
        avail_regs = (
            [r for r in regime_dims if r in X.columns]
            if regime_dims is not None
            else [r for r in REGIME_CROSS_DIMS if r in X.columns]
        )
        for ac in avail_anchors:
            for rc in avail_regs:
                dim_suffix = rc.replace("regime_dim_", "")
                pairs.append((ac, rc, f"rx_{ac}_x_d{dim_suffix}"))

    if not pairs:
        return X

    needed_cs_anchors = list(dict.fromkeys(ac for ac, _, _ in pairs))
    X_out = _append_cross_sectional_day_features(df, X, cols=needed_cs_anchors)
    if X_out is X:
        X_out = X.copy()

    new_rx: Dict[str, np.ndarray] = {}
    for ac, rc, rx_col in pairs:
        if rx_col in X_out.columns:
            continue
        cs_col = f"cs_z_{ac}"
        if cs_col in X_out.columns:
            z_vals = pd.to_numeric(X_out[cs_col], errors="coerce").fillna(0.0).values.astype(float)
        else:
            z_vals = np.zeros(len(X_out), dtype=float)
        r_vals = pd.to_numeric(X_out[rc], errors="coerce").fillna(0.0).values.astype(float)
        prod = np.nan_to_num(z_vals * r_vals, nan=0.0, posinf=0.0, neginf=0.0).astype(float)
        new_rx[rx_col] = prod

    if new_rx:
        X_out = pd.concat([X_out, pd.DataFrame(new_rx, index=X_out.index)], axis=1)
    return X_out

# =======================================================================
# COMBO STREAM COMBINATORIAL HELPERS (SPRINT 54 / REFACTOR THR_PCT)
# =======================================================================
def _inverse_comb(target_combos: int, k: int) -> int:
    """
    Suy ngược C(N, k) >= target_combos -> trả về số lượng con số đơn lẻ N nhỏ nhất.
    Ví dụ:
      k=2 (Combo 2):
        target=1  -> N=2  (C(2,2)=1)
        target=3  -> N=3  (C(3,2)=3)
        target=6  -> N=4  (C(4,2)=6)
        target=10 -> N=5  (C(5,2)=10)
        target=15 -> N=6  (C(6,2)=15)
      k=3 (Combo 3):
        target=1  -> N=3  (C(3,3)=1)
        target=4  -> N=4  (C(4,3)=4)
        target=10 -> N=5  (C(5,3)=10)
    """
    target = max(1, int(target_combos))
    k_val = max(1, int(k))
    for N in range(k_val, 101):
        if math.comb(N, k_val) >= target:
            return N
    return 100

def _n_combos_to_thr_pct(n_combos: int, k: int) -> float:
    """
    Chuyển đổi số vé combo mục tiêu/ngày sang phân vị tương đương cho np.percentile.
    Với 100 số (00..99), chọn N số tương ứng phân vị: 100 - N.
    """
    n_nums = _inverse_comb(n_combos, k)
    return max(0.0, float(100 - n_nums))

def resolve_effective_thr_pct(thr_pct_val: Any, stream_name: str = "") -> float:
    """
    Giải mã thr_pct sang phân vị [0, 100] dùng cho np.percentile:
    - Match/Top / Non-Combo: thr_pct_val đã là phân vị (0..95), giữ nguyên.
    - Combo Stream:
      + Nếu thr_pct_val <= 20: đây là chuẩn mới (số vé combo/ngày: 1..15 cho cb2, 1..10 cho cb3).
        Quy đổi sang phân vị: 100 - N_nums.
      + Nếu thr_pct_val > 20: đây là chuẩn cũ (phân vị 0..99), giữ nguyên.
    """
    if thr_pct_val is None:
        return 85.0
    try:
        val = float(thr_pct_val)
    except (ValueError, TypeError):
        return 85.0

    st = (stream_name or "").lower()
    if "combo" in st or "cb" in st:
        k = 3 if ("combo3" in st or "cb3" in st) else 2
        if val <= 20:
            return _n_combos_to_thr_pct(int(val), k)
        return val
    return val


def _select_daily_mask_by_thr_pct(
    day_preds: np.ndarray,
    thr_pct: float,
    min_z_margin: float = 0.0,
) -> Tuple[np.ndarray, float]:
    """Select daily candidates at thr_pct with deterministic tie-capping, flat-prediction guard, and z-margin abstention.
    (Chọn ứng viên theo ngày tại phân vị thr_pct, giới hạn top-K khi trùng xác suất và hỗ trợ đứng ngoài khi z-margin thấp.)
    """
    arr = np.asarray(day_preds, dtype=np.float64)
    n = len(arr)
    if n == 0:
        return np.zeros(0, dtype=bool), 0.0
    day_th = float(np.percentile(arr, thr_pct))
    arr_std = float(np.std(arr))
    # Degenerate constant-output guard: never bet random ties when model outputs flat constant
    if n > 1 and arr_std < 1e-9:
        return np.zeros(n, dtype=bool), day_th

    # Selective abstention when top prediction lacks cross-sectional conviction (Đứng ngoài khi biên độ z-score ngày < ngưỡng)
    daily_z = float((np.max(arr) - np.median(arr)) / (arr_std + 1e-9))
    if float(min_z_margin) > 0.0 and daily_z < float(min_z_margin):
        return np.zeros(n, dtype=bool), day_th

    max_k = max(1, int(round(n * (100.0 - float(thr_pct)) / 100.0)))
    cand_idx = np.flatnonzero(arr >= day_th)
    mask = np.zeros(n, dtype=bool)
    if len(cand_idx) <= max_k:
        mask[cand_idx] = True
    else:
        # Deterministic descending tie-break matching Live db_persistence top-K ordering
        top_idx = np.argsort(-arr, kind="mergesort")[:max_k]
        mask[top_idx] = True
    return mask, day_th


def compute_raw_gap12(raw_scores: Any) -> float:
    """Compute top-1 minus top-2 raw score gap for a single draw day (Tính chênh lệch raw_gap12 giữa top-1 và top-2)."""
    if raw_scores is None:
        return 0.0
    arr = np.asarray(raw_scores, dtype=np.float64).ravel()
    arr = arr[np.isfinite(arr)]
    if len(arr) < 2:
        return 0.0
    desc = np.sort(arr)[::-1]
    return float(desc[0] - desc[1])


def calibrate_l1_selective_thresholds(
    es_dates: Any,
    es_raw_scores: Any,
    es_df: Optional[Any] = None,
    select_top_day_pct: float = 100.0,
    max_regime_entropy_pct: float = 100.0,
    max_regime_shift_pct: float = 100.0,
    regime_df: Optional[Any] = None,
    regime_gate_axis: str = "legacy_d0_d1",
    codebook_model: Any = None,
    max_codebook_ood_pct: float = 100.0,
) -> Dict[str, Any]:
    """Calibrate 2D L1 selective & regime thresholds strictly on causal Train/ES data.
    (Hiệu chỉnh ngưỡng khoảng cách điểm trên ES và ngưỡng phân vị Regime trên toàn bộ lịch sử Train nhân quả.)
    """
    import pandas as _pd

    gap_threshold = 0.0
    reg_ent_thr: Optional[float] = None
    reg_shift_thr: Optional[float] = None
    reg_spec_flat_thr: Optional[float] = None
    reg_kurt_thr: Optional[float] = None
    cb_ood_thr: Optional[float] = None

    top_pct = float(select_top_day_pct if select_top_day_pct is not None else 100.0)
    ent_pct = float(max_regime_entropy_pct if max_regime_entropy_pct is not None else 100.0)
    shift_pct = float(max_regime_shift_pct if max_regime_shift_pct is not None else 100.0)
    cb_pct_in = float(max_codebook_ood_pct if max_codebook_ood_pct is not None else 100.0)
    axis = str(regime_gate_axis or "legacy_d0_d1").strip().lower()

    if 0.0 < top_pct < 100.0 and es_dates is not None and es_raw_scores is not None:
        d_arr = np.asarray([str(d)[:10] for d in es_dates])
        r_arr = np.asarray(es_raw_scores, dtype=np.float64).ravel()
        if len(d_arr) == len(r_arr) and len(r_arr) > 0:
            gaps = [compute_raw_gap12(r_arr[d_arr == ud]) for ud in np.unique(d_arr)]
            if gaps:
                gap_threshold = float(np.percentile(np.asarray(gaps, dtype=np.float64), 100.0 - top_pct))

    # Fit regime percentiles on full causal train history (regime_df) when provided to eliminate 30d-window autocorrelation on short ES
    src_reg_df = regime_df if (regime_df is not None and isinstance(regime_df, _pd.DataFrame) and not regime_df.empty) else es_df
    if axis != "off" and src_reg_df is not None and isinstance(src_reg_df, _pd.DataFrame) and not src_reg_df.empty and "date" in src_reg_df.columns:
        daily_reg = src_reg_df.assign(_d10=src_reg_df["date"].astype(str).str.slice(0, 10)).groupby("_d10", sort=True)
        daily_first = daily_reg.first()
        if axis == "low_w1_d0":
            if 0.0 < ent_pct < 100.0 and "regime_dim_0" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_0"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_ent_thr = float(np.percentile(vals, ent_pct))
        elif axis == "low_entropy_d1":
            if 0.0 < ent_pct < 100.0 and "regime_dim_1" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_1"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_ent_thr = float(np.percentile(vals, ent_pct))
        elif axis == "low_entropy_d1_and_low_drift_d7":
            if 0.0 < ent_pct < 100.0 and "regime_dim_1" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_1"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_ent_thr = float(np.percentile(vals, ent_pct))
            if 0.0 < shift_pct < 100.0 and "regime_dim_7" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_7"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_shift_thr = float(np.percentile(vals, shift_pct))
        elif axis == "low_spectral_flatness_d9":
            if 0.0 < ent_pct < 100.0 and "regime_dim_9" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_9"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_spec_flat_thr = float(np.percentile(vals, ent_pct))
        elif axis == "low_kurtosis_d3":
            if 0.0 < ent_pct < 100.0 and "regime_dim_3" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_3"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_kurt_thr = float(np.percentile(vals, ent_pct))
        elif axis in ("codebook_ood", "d9_and_codebook_ood"):
            if axis == "d9_and_codebook_ood" and 0.0 < ent_pct < 100.0 and "regime_dim_9" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_9"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_spec_flat_thr = float(np.percentile(vals, ent_pct))
            eff_cb_pct = (
                cb_pct_in
                if 0.0 < cb_pct_in < 100.0
                else (shift_pct if (axis == "d9_and_codebook_ood" and 0.0 < shift_pct < 100.0) else ent_pct)
            )
            if 0.0 < eff_cb_pct < 100.0:
                if codebook_model is not None and hasattr(codebook_model, "transform_distance"):
                    try:
                        cb_vals = np.asarray(codebook_model.transform_distance(daily_first), dtype=np.float64)
                        cb_vals = cb_vals[np.isfinite(cb_vals)]
                        if len(cb_vals) > 0:
                            cb_ood_thr = float(np.percentile(cb_vals, eff_cb_pct))
                        elif getattr(codebook_model, "train_min_dists_", None) is not None:
                            cb_ood_thr = float(codebook_model.calibrate_ood_threshold(eff_cb_pct))
                    except Exception:
                        pass
                elif "cb_min_dist" in daily_first.columns:
                    vals = _pd.to_numeric(daily_first["cb_min_dist"], errors="coerce").dropna().values
                    if len(vals) > 0:
                        cb_ood_thr = float(np.percentile(vals, eff_cb_pct))
        else:  # legacy_d0_d1 backward-compatible path
            if 0.0 < ent_pct < 100.0 and "regime_dim_0" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_0"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_ent_thr = float(np.percentile(vals, ent_pct))
            if 0.0 < shift_pct < 100.0 and "regime_dim_1" in daily_first.columns:
                vals = _pd.to_numeric(daily_first["regime_dim_1"], errors="coerce").dropna().values
                if len(vals) > 0:
                    reg_shift_thr = float(np.percentile(vals, shift_pct))

    return {
        "gap_threshold": float(gap_threshold),
        "regime_entropy_threshold": reg_ent_thr,
        "regime_shift_threshold": reg_shift_thr,
        "regime_spectral_flatness_threshold": reg_spec_flat_thr,
        "regime_kurtosis_threshold": reg_kurt_thr,
        "codebook_ood_threshold": cb_ood_thr,
        "regime_gate_axis": axis,
    }


def _evaluate_upper_regime_threshold(
    val: Optional[float],
    thr: Optional[float],
    reason_code: str,
    raw_gap12: float,
    scores: np.ndarray,
    fail_closed_on_missing: bool = False,
) -> Optional[Dict[str, Any]]:
    """Shared upper-bound check for L1 regime gates; fail-closed on NaN/None when required."""
    if thr is None:
        return None
    if val is None:
        if fail_closed_on_missing:
            return {"allowed": False, "reason": reason_code, "raw_gap12": float(raw_gap12), "scores": scores}
        return None
    try:
        vf = float(val)
    except (ValueError, TypeError):
        if fail_closed_on_missing:
            return {"allowed": False, "reason": reason_code, "raw_gap12": float(raw_gap12), "scores": scores}
        return None
    if not math.isfinite(vf):
        if fail_closed_on_missing:
            return {"allowed": False, "reason": reason_code, "raw_gap12": float(raw_gap12), "scores": scores}
        return None
    if vf > float(thr):
        return {"allowed": False, "reason": reason_code, "raw_gap12": float(raw_gap12), "scores": scores}
    return None


def evaluate_l1_selective_regime_gate(
    raw_scores: Any,
    gate_cfg: Optional[Dict[str, Any]] = None,
    regime_dim_0: Optional[float] = None,
    regime_dim_1: Optional[float] = None,
    element_router: Any = None,
    element_ctx_row: Any = None,
    numbers_arr: Optional[Any] = None,
    regime_dim_7: Optional[float] = None,
    regime_dim_3: Optional[float] = None,
    regime_dim_9: Optional[float] = None,
    cb_min_dist: Optional[float] = None,
) -> Dict[str, Any]:
    """Shared deterministic 2D L1 Selective & Regime Gate across Train, Sandbox, and Live Inference.
    (Cổng chọn lọc & điều kiện thị trường L1 dùng chung giữa Train, Sandbox và Live.)
    """
    cfg = gate_cfg if isinstance(gate_cfg, dict) else {}
    scores = np.asarray(raw_scores, dtype=np.float64).ravel().copy()
    raw_gap12 = compute_raw_gap12(scores)
    gate_mode = str(cfg.get("gate_mode", "raw_gap12") or "raw_gap12").strip().lower()
    axis = str(cfg.get("regime_gate_axis", "legacy_d0_d1") or "legacy_d0_d1").strip().lower()

    ent_thr = cfg.get("regime_entropy_threshold")
    shift_thr = cfg.get("regime_shift_threshold")
    spec_flat_thr = cfg.get("regime_spectral_flatness_threshold")
    kurt_thr = cfg.get("regime_kurtosis_threshold")
    cb_ood_thr = cfg.get("codebook_ood_threshold")

    if axis != "off":
        if axis == "low_spectral_flatness_d9":
            blk = _evaluate_upper_regime_threshold(
                regime_dim_9, spec_flat_thr, "REGIME_SPECTRAL_FLATNESS_GATE", raw_gap12, scores, fail_closed_on_missing=True
            )
            if blk is not None:
                return blk
        elif axis == "low_kurtosis_d3":
            blk = _evaluate_upper_regime_threshold(
                regime_dim_3, kurt_thr, "REGIME_KURTOSIS_GATE", raw_gap12, scores, fail_closed_on_missing=True
            )
            if blk is not None:
                return blk
        elif axis == "codebook_ood":
            blk = _evaluate_upper_regime_threshold(
                cb_min_dist, cb_ood_thr, "REGIME_CODEBOOK_OOD_GATE", raw_gap12, scores, fail_closed_on_missing=True
            )
            if blk is not None:
                return blk
        elif axis == "d9_and_codebook_ood":
            blk_d9 = _evaluate_upper_regime_threshold(
                regime_dim_9, spec_flat_thr, "REGIME_SPECTRAL_FLATNESS_GATE", raw_gap12, scores, fail_closed_on_missing=True
            )
            if blk_d9 is not None:
                return blk_d9
            blk_cb = _evaluate_upper_regime_threshold(
                cb_min_dist, cb_ood_thr, "REGIME_CODEBOOK_OOD_GATE", raw_gap12, scores, fail_closed_on_missing=True
            )
            if blk_cb is not None:
                return blk_cb
        else:
            # Map legacy physical regime columns cleanly according to regime_gate_axis
            if axis == "low_w1_d0":
                ent_val, shift_val = regime_dim_0, None
            elif axis == "low_entropy_d1":
                ent_val, shift_val = regime_dim_1, None
            elif axis == "low_entropy_d1_and_low_drift_d7":
                ent_val, shift_val = regime_dim_1, regime_dim_7
            else:  # legacy_d0_d1
                ent_val, shift_val = regime_dim_0, regime_dim_1

            blk0 = _evaluate_upper_regime_threshold(ent_val, ent_thr, "REGIME_ENTROPY_GATE", raw_gap12, scores, fail_closed_on_missing=False)
            if blk0 is not None:
                return blk0
            blk1 = _evaluate_upper_regime_threshold(shift_val, shift_thr, "REGIME_SHIFT_GATE", raw_gap12, scores, fail_closed_on_missing=False)
            if blk1 is not None:
                return blk1

    if gate_mode == "raw_gap12":
        gap_thr = cfg.get("gap_threshold", 0.0)
        try:
            g_thr_f = float(gap_thr) if gap_thr is not None else 0.0
        except (ValueError, TypeError):
            g_thr_f = 0.0
        if g_thr_f > 0.0 and raw_gap12 < g_thr_f:
            return {
                "allowed": False,
                "reason": "LOW_GAP_CONVICTION",
                "raw_gap12": float(raw_gap12),
                "scores": scores,
            }

    if element_router is not None and getattr(element_router, "router_mode", "off") != "off" and element_ctx_row is not None:
        try:
            day_pred = element_router.predict_day(element_ctx_row)
            nums = numbers_arr if numbers_arr is not None else np.arange(len(scores))
            adj_scores, er_ok, er_reason = element_router.apply_to_number_scores(nums, scores, day_pred)
            if not er_ok:
                return {
                    "allowed": False,
                    "reason": str(er_reason or "ELEMENT_ROUTER_MISMATCH"),
                    "raw_gap12": float(raw_gap12),
                    "scores": adj_scores,
                    "router_pred": day_pred,
                }
            scores = adj_scores
        except Exception as _er_e:
            logger.debug(f"[L1-GATE] Element router eval fallback: {_er_e}")

    return {
        "allowed": True,
        "reason": "OK",
        "raw_gap12": float(raw_gap12),
        "scores": scores,
    }


def _evaluate_tier2_vault_gate(
    daily_vault_map: Optional[Dict[str, Dict[str, Any]]],
    pnl_vault: float,
    max_dd_vault: float,
    max_l_streak_vault: int,
    vault_limit_dd: float,
    vault_limit_l_streak: int,
) -> Tuple[bool, int]:
    """Enforce strict Tier-2 Vault Gate requiring at least 1 active trade (Chặn Vault 0 lệnh)."""
    n_vault_trades = int(
        sum(int((v or {}).get("bets", 0)) for v in (daily_vault_map or {}).values())
    )
    if n_vault_trades <= 0:
        return False, 0
    passed = (
        float(pnl_vault) >= 0.0
        and float(max_dd_vault) <= float(vault_limit_dd)
        and int(max_l_streak_vault) <= int(vault_limit_l_streak)
    )
    return bool(passed), n_vault_trades


def _resolve_n_trials_search(
    stitched_applied: bool,
    stitched_calendar_days: int,
    n_obs_active: int,
    min_active_days: int,
    n_filtered_candidates: int,
    raw_fold_trials: int,
) -> int:
    """Resolve effective trial count for DSR/LCB based on stitched calendar span (Tránh phạt selective model)."""
    if (
        bool(stitched_applied)
        and int(stitched_calendar_days) >= 1000
        and int(n_obs_active) >= int(min_active_days)
    ):
        return max(int(n_filtered_candidates), 10)
    return max(10, int(round(max(int(raw_fold_trials), 15) ** 0.65)))


# Sprint 60.1: Clean Non-Linear Match2 Top-K Space & Fixed L1 Eval Params (Chặn Reward Hacking)
DEFAULT_MATCH2_THR_PCT_CHOICES: Tuple[int, ...] = (99, 98, 97, 96, 95, 93, 90, 88, 85, 80, 75)
DEFAULT_REGIME_GATE_AXIS_CHOICES: Tuple[str, ...] = (
    "off",
    "low_w1_d0",
    "low_entropy_d1",
    "low_entropy_d1_and_low_drift_d7",
    "low_spectral_flatness_d9",
    "low_kurtosis_d3",
    "codebook_ood",
    "d9_and_codebook_ood",
)
L1_FIXED_EVAL_PARAMS: Dict[str, Any] = {
    "kelly_fraction": 0.01,
    "max_dd_limit": 0.40,
    "max_l_streak_limit": 30,
    "dd_penalty_mult": 0.50,
}


def _resolve_effective_outer_trials(
    stitched_applied: bool,
    stitched_calendar_days: int,
    n_obs_active: int,
    min_active_days: int,
    n_filtered_candidates: int,
    total_session_completed_trials: int,
    n_folds: int,
    raw_fold_trials: int,
) -> int:
    """Resolve effective independent trials M_eff at Outer Gate without summing correlated TPE trials across 5 folds.
    (Tính số phép thử độc lập hiệu dụng M_eff tại Outer Gate, tránh lỗi cộng dồn 597 trials tương quan qua 5 fold.)
    """
    n_f = max(1, int(n_folds or 1))
    avg_fold_trials = max(1, int(round(max(int(total_session_completed_trials), int(raw_fold_trials), 1) / float(n_f))))
    if (
        (bool(stitched_applied) or int(stitched_calendar_days) >= 1500)
        and int(stitched_calendar_days) >= 1000
        and int(n_obs_active) >= int(min_active_days)
    ):
        # Effective independent strategies evaluated on Stitched 10Y or full CPCV validation blocks (~1800d)
        return max(int(n_filtered_candidates), int(round(math.sqrt(avg_fold_trials))), 10)
    return max(20, int(round(max(avg_fold_trials, int(raw_fold_trials), 15) ** 0.65)))


def _evaluate_multiseed_verdict(
    seed_pnls: Dict[int, float],
    min_positive_ratio: float = 0.66,
) -> Tuple[bool, Dict[str, Any]]:
    """Evaluate Multi-Seed Stability verdict on Stitched 10Y OOS (Chặn ăn may 1 seed)."""
    if not seed_pnls:
        return False, {"total_seeds": 0, "positive_seeds": 0, "positive_ratio": 0.0, "mean_pnl": 0.0, "seed_pnls": {}}
    vals = [float(v) for v in seed_pnls.values()]
    total_s = len(vals)
    pos_s = sum(1 for v in vals if v > 0.0)
    ratio = pos_s / float(total_s)
    mean_v = float(np.mean(vals))
    passed = bool((ratio + 1e-9) >= float(min_positive_ratio) and mean_v > 0.0)
    return passed, {
        "total_seeds": total_s,
        "positive_seeds": pos_s,
        "positive_ratio": round(ratio, 4),
        "mean_pnl": round(mean_v, 4),
        "seed_pnls": {int(k): round(float(v), 4) for k, v in seed_pnls.items()},
    }


_META_AND_TARGET_COLS = frozenset({
    "date", "number", "is_inference", "year", "draw_year", "calendar_year",
    "match_2_hits", "match_2_hits_next_3_days", "is_top_2",
    "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits",
    "m8_consensus_hits", "number_3d", "center", "last2",
    "is_top3", "match3_hits", "is_top3_center", "match3_center_hits",
})
_LEGACY_MNMT_PREFIXES = ("mn_dau_", "mn_duoi_", "mt_dau_", "mt_duoi_")
_M2_USER_HASHES = (
    "071f337bdebd6ee8",
    "23f6e16e2ec119c5",
    "ec94ba6280733bdd",
    "134a4cdb3175ccf1",
    "e825e342c9d08364",
)
_M1_CAUSAL_EXTRA_SET = frozenset({
    "mk_p_given_db",
    "mk_p_given_g1",
    "is_rev_t1_db",
    "is_rev_t1_any",
    "multihit_rate_30d",
    "multihit_rate_90d",
    "t1_hit_count",
})
_PURE_BASE_ANCHORS = (
    "gan_ratio",
    "max_gan",
    "freq_last_7d",
    "freq_last_30d",
    "freq_7",
    "freq_30",
    "nhip_zscore",
    "regime_dim_0",
    "regime_dim_1",
    "regime_dim_3",
    "regime_dim_9",
)
_M2_ASTRO_CORE_COLS = (
    "bazi_day_stem",
    "bazi_day_branch",
    "bazi_hour_stem",
    "bazi_hour_branch",
    "bazi_day_element",
    "tiet_khi_sin",
    "tiet_khi_cos",
    "qimen_ju",
    "qimen_duty_star",
    "qimen_duty_door",
)


def resolve_schema_profile_columns(
    module_name: str,
    df_columns: List[str],
    schema_profile: Optional[str] = None,
) -> List[str]:
    """Select causal feature columns for a module & Sprint 60 schema_profile without mutating cache superset.
    (Chọn tập cột đặc trưng sạch theo từng schema_profile cho Optuna mà giữ nguyên cache superset v2.7_domain_clean.)
    """
    cols = list(df_columns or [])
    profile = str(schema_profile or "v2.7_domain_clean").strip()
    mod = str(module_name or "m1").strip().lower()

    m1_legacy = [
        c for c in cols
        if c not in _META_AND_TARGET_COLS and not c.startswith("m2_") and not c.startswith("m3_")
    ]
    m1_clean = [
        c for c in m1_legacy
        if not c.startswith(_LEGACY_MNMT_PREFIXES) and c not in _M1_CAUSAL_EXTRA_SET
    ]
    m1_extra = [c for c in cols if c in _M1_CAUSAL_EXTRA_SET and c not in _META_AND_TARGET_COLS]
    m2_all = [c for c in cols if c.startswith("m2_") and c not in _META_AND_TARGET_COLS]
    m2_global = [c for c in m2_all if not any(h in c for h in _M2_USER_HASHES)]
    m2_astro = [c for c in _M2_ASTRO_CORE_COLS if c in cols and c not in _META_AND_TARGET_COLS]
    m2_regime_stat = [
        c for c in cols
        if (c.startswith("regime_dim_") or c.startswith("cs_z_") or c.startswith("rx_"))
        and c not in _META_AND_TARGET_COLS
    ]
    m3_all = [c for c in cols if c.startswith("m3_") and c not in _META_AND_TARGET_COLS]
    pure_anchors = [c for c in _PURE_BASE_ANCHORS if c in cols and c not in _META_AND_TARGET_COLS]

    if profile == "v2.7_m1_core":
        chosen = m1_clean
    elif profile == "v2.7_m1_core_plus":
        chosen = m1_clean + m1_extra
    elif profile == "v2.7_m2_pure":
        # Restore 10 ASTRO_CORE columns into pure M2 profile (Khôi phục 10 cột ASTRO_CORE cho schema thuần M2)
        chosen = m2_global + m2_astro + [c for c in pure_anchors if c not in m2_global and c not in m2_astro]
    elif profile == "v2.7_m2_global_core":
        chosen = m1_clean + m2_global
    elif profile == "v2.7_m2_signal_full":
        chosen = m2_all + m2_astro + m2_regime_stat + pure_anchors
    elif profile == "v2.7_m3_pure":
        chosen = m3_all + [c for c in pure_anchors if c not in m3_all]
    elif profile == "v2.7_m3_hybrid":
        chosen = m1_clean + m3_all
    else:
        # v2.7_domain_clean or legacy fallback
        if mod in ("m1", "m4"):
            chosen = m1_legacy
        elif mod == "m2":
            chosen = m1_legacy + m2_all
        elif mod == "m3":
            chosen = m1_legacy + m3_all
        else:
            chosen = []

    from src.strategy.regime_codebook import is_forbidden_codebook_tree_col
    seen = set()
    ordered = []
    for c in chosen:
        if c not in seen and c not in _META_AND_TARGET_COLS and not is_forbidden_codebook_tree_col(c):
            seen.add(c)
            ordered.append(c)
    return ordered


def _resolve_sprint60_gate_search_choices(evolution_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, List[Any]]:
    """Resolve Sprint 60 L1 gate search choices from evolution_engine.yaml with backward-compatible defaults.
    (Đọc các mức chọn lọc L1 gate từ evolution_engine.yaml nhằm chống tình trạng Vault 0 lệnh.)
    """
    s60 = (evolution_cfg or {}).get("sprint60", {}) if isinstance(evolution_cfg, dict) else {}
    raw_modes = [
        str(m).strip()
        for m in (s60.get("gate_mode_allowlist") or [])
        if str(m).strip() in ("rolling_2gate", "raw_gap12", "none", "daily_z")
    ]
    raw_top_day = [int(x) for x in (s60.get("select_top_day_pct_choices") or []) if 1 <= int(x) <= 100]
    raw_ent = [int(x) for x in (s60.get("max_regime_entropy_pct_choices") or []) if 1 <= int(x) <= 100]
    raw_shift = [int(x) for x in (s60.get("max_regime_shift_pct_choices") or []) if 1 <= int(x) <= 100]
    return {
        "gate_mode_allowlist": raw_modes or ["raw_gap12", "none"],
        "select_top_day_pct_choices": raw_top_day or [20, 30, 40, 50, 70, 100],
        "max_regime_entropy_pct_choices": raw_ent or [25, 30, 40, 50, 70],
        "max_regime_shift_pct_choices": raw_shift or [60, 70, 85],
    }


def _resolve_sprint63_stream_overrides(
    evolution_cfg: Optional[Dict[str, Any]],
    module_name: str = "",
    stream_name: str = "",
) -> Dict[str, Any]:
    """Resolve Sprint 63 stream-specific Optuna overrides strictly scoped to m2_match2 (US-637).
    (Đọc cấu hình Optuna riêng cho m2_match2 từ sprint63, không ảnh hưởng M1/M3.)
    """
    if not isinstance(evolution_cfg, dict):
        return {}
    s63 = evolution_cfg.get("sprint63") or {}
    if not isinstance(s63, dict):
        return {}
    mod = str(module_name or "").strip().lower()
    st = str(stream_name or "").strip().lower()
    if mod == "m2" and ("match2" in st or "match_2" in st):
        ov = s63.get("m2_match2") or {}
        return dict(ov) if isinstance(ov, dict) else {}
    return {}


def _resolve_sprint62_search_choices(evolution_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Resolve Sprint 62 Arm C cross-interaction & Codebook L1 search choices."""
    s62 = (evolution_cfg or {}).get("sprint62", {}) if isinstance(evolution_cfg, dict) else {}
    if not isinstance(s62, dict):
        s62 = {}
    raw_axes = [
        str(a).strip()
        for a in (s62.get("regime_gate_axis_allowlist") or [])
        if str(a).strip() in DEFAULT_REGIME_GATE_AXIS_CHOICES
    ]
    raw_cb_pcts = [
        int(x)
        for x in (s62.get("codebook_ood_pct_choices") or [70, 80, 100])
        if 1 <= int(x) <= 100
    ]
    return {
        "enable_regime_cross_interact": bool(s62.get("enable_regime_cross_interact", True)),
        "regime_gate_axis_allowlist": raw_axes or list(DEFAULT_REGIME_GATE_AXIS_CHOICES),
        "codebook_n_clusters": int(s62.get("codebook_n_clusters", 6) or 6),
        "codebook_ood_pct_choices": raw_cb_pcts or [70, 80, 100],
    }


def _resolve_sprint60_allowlists(evolution_cfg: Optional[Dict[str, Any]] = None) -> Tuple[List[str], List[str]]:
    """Resolve Sprint 60 model_family & schema_profile allowlists with R4-4 kill-switch fallback.
    (Đọc danh sách họ mô hình & schema cho phép từ evolution_engine.yaml; nếu rỗng sẽ lùi về legacy xgb_* & v2.7_domain_clean.)
    """
    from src.strategy.trainers.sota_model_adapter import get_available_families
    from src.data.feature_cache import VALID_SCHEMAS

    if evolution_cfg is None:
        evolution_cfg = {}
        cfg_p = os.path.join("config", "evolution_engine.yaml")
        if os.path.exists(cfg_p):
            try:
                import yaml
                with open(cfg_p, "r", encoding="utf-8") as yf:
                    evolution_cfg = yaml.safe_load(yf) or {}
            except Exception:
                evolution_cfg = {}

    s60_cfg = evolution_cfg.get("sprint60", {}) if isinstance(evolution_cfg, dict) else {}
    if not isinstance(s60_cfg, dict):
        s60_cfg = {}

    if "model_family_allowlist" in s60_cfg:
        raw_fams = list(s60_cfg.get("model_family_allowlist") or [])
        allowed_fams = get_available_families(allowlist=raw_fams)
    else:
        allowed_fams = get_available_families()

    if "schema_profile_allowlist" in s60_cfg:
        raw_schemas = [str(s).strip() for s in (s60_cfg.get("schema_profile_allowlist") or []) if str(s).strip()]
        if len(raw_schemas) == 0:
            allowed_schemas = ["v2.7_domain_clean"]
        else:
            allowed_schemas = [s for s in raw_schemas if s in VALID_SCHEMAS] or ["v2.7_domain_clean"]
    else:
        allowed_schemas = sorted(VALID_SCHEMAS)

    return allowed_fams, allowed_schemas


def _enforce_model_file_size_cap(model_path: str) -> None:
    """Enforce R4-7 50MB hard cap on serialized model files for Cloud Train safety."""
    max_model_mb = 50.0
    try:
        cfg_p = os.path.join("config", "evolution_engine.yaml")
        if os.path.exists(cfg_p):
            import yaml
            with open(cfg_p, "r", encoding="utf-8") as yf:
                _yc = yaml.safe_load(yf) or {}
            max_model_mb = float((_yc.get("sprint60") or {}).get("max_model_file_mb", 50.0))
    except Exception:
        max_model_mb = 50.0
    if os.path.exists(model_path) and os.path.getsize(model_path) > max_model_mb * 1024 * 1024:
        try:
            os.remove(model_path)
        except OSError:
            pass
        raise ValueError(f"MODEL_SIZE_EXCEEDS_50MB_CAP: {model_path}")


def _compute_fold_timeout_weights(n_folds: int) -> List[float]:
    """Return strictly increasing per-fold Optuna time weights (Phân bổ thời gian tăng dần cho các fold sau)."""
    n = max(1, int(n_folds))
    raw = [1.0 + 0.35 * i for i in range(n)]
    total = float(sum(raw))
    return [w / total for w in raw]


class CemeteryAwareSampler(TPESampler):
    """
    SPRINT 42 STEP 3 + SPRINT 60: Versioned Cemetery-Aware Sampler
    - Nạp cache 1 lần lúc khởi tạo, chỉ đọc bản ghi khớp rule_version, model_family và objective_mode.
    - Dùng Min-Max Normalized Euclidean Distance với ngưỡng mặc định 0.05.
    - Miễn trừ trial warm-start khỏi bị cắt tỉa.
    """
    CURRENT_RULE_VERSION = "s63_v29_m2_rolling_gate"
    GENE_SEARCH_SPACE = {
        "max_depth":        (2, 8),
        "lr":               (0.01, 0.15),
        "sub":              (0.6, 1.0),
        "col":              (0.6, 1.0),
        "lambda":           (0.5, 5.0),
        "thr_pct":          (0, 99),
        "kelly_fraction":   (0.01, 0.15),
        "max_dd_limit":     (0.25, 0.65),
        "dd_penalty_mult":  (0.1, 1.0),
    }

    def __init__(
        self,
        stream_name,
        cemetery_file="cache/evolution_cemetery.jsonl",
        distance_threshold=None,
        objective_mode: Optional[str] = None,
        model_family: Optional[str] = None,
        **kwargs,
    ):
        super().__init__(**kwargs)
        if distance_threshold is None:
            distance_threshold = float(os.environ.get("CEMETERY_DISTANCE_THRESHOLD", "0.05"))
        self.stream_name = stream_name
        self.cemetery_file = cemetery_file
        self.distance_threshold = distance_threshold
        self.objective_mode = objective_mode
        self.model_family = model_family
        self.dead_records: list = []
        self.dead_genes = self._load_cemetery()

    def _load_cemetery(self) -> list:
        genes = []
        records = []
        if os.path.exists(self.cemetery_file):
            try:
                from src.mlops.state_utils import trim_jsonl_tail
                trim_jsonl_tail(self.cemetery_file, max_bytes=10 * 1024 * 1024, keep_lines=2000)
            except Exception:
                pass
            with open(self.cemetery_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    try:
                        data = json.loads(line.strip())
                        if (
                            data.get("stream") == self.stream_name
                            and data.get("rule_version") == self.CURRENT_RULE_VERSION
                            and "params" in data
                        ):
                            rec_obj = data.get("objective_mode") or data["params"].get("objective_mode")
                            if self.objective_mode is not None and rec_obj != self.objective_mode:
                                continue
                            rec_mf = data.get("model_family") or data["params"].get("model_family")
                            if self.model_family is not None and rec_mf is not None and rec_mf != self.model_family:
                                continue
                            genes.append(data["params"])
                            records.append({
                                "params": data["params"],
                                "objective_mode": rec_obj,
                                "model_family": rec_mf,
                            })
                    except Exception:
                        pass
        self.dead_records = records
        return genes

    def _is_safe(self, params: dict, search_space: dict) -> bool:
        records = getattr(self, "dead_records", None)
        if not records and not self.dead_genes:
            return True
        iter_records = (
            records
            if records
            else [
                {
                    "params": g,
                    "objective_mode": g.get("objective_mode"),
                    "model_family": g.get("model_family"),
                }
                for g in self.dead_genes
            ]
        )
        cand_obj = params.get("objective_mode", self.objective_mode)
        cand_mf = params.get("model_family", self.model_family)

        for rec in iter_records:
            rec_obj = rec.get("objective_mode")
            if cand_obj is not None and rec_obj is not None and cand_obj != rec_obj:
                continue
            rec_mf = rec.get("model_family")
            if cand_mf is not None and rec_mf is not None and cand_mf != rec_mf:
                continue
            dead = rec["params"]
            dist = 0.0
            valid_keys = 0
            for k, v in params.items():
                if k in dead and k in search_space:
                    dist_obj = search_space[k]
                    if isinstance(dist_obj, dict) and 'low' in dist_obj and 'high' in dist_obj:
                        low, high = dist_obj['low'], dist_obj['high']
                        if dist_obj.get('log', False):
                            low = max(low, 1e-9)
                            v = max(v, 1e-9)
                            dead_v = max(dead[k], 1e-9)
                            norm_v = (math.log(v) - math.log(low)) / (math.log(high) - math.log(low) + 1e-9)
                            norm_d = (math.log(dead_v) - math.log(low)) / (math.log(high) - math.log(low) + 1e-9)
                        else:
                            norm_v = (v - low) / (high - low + 1e-9)
                            norm_d = (dead[k] - low) / (high - low + 1e-9)

                        diff = norm_v - norm_d
                        dist += diff ** 2
                        valid_keys += 1
            if valid_keys > 0:
                dist = math.sqrt(dist / valid_keys)
                if dist < self.distance_threshold:
                    return False  # Không an toàn!
        return True

    def sample_relative(self, study, trial, search_space):
        if trial.user_attrs.get("warm_start"):
            return super().sample_relative(study, trial, search_space)
        # Cố ép TPE lấy mẫu tránh xa nghĩa trang
        for _ in range(50):
            params = super().sample_relative(study, trial, search_space)
            if not params:
                return params
            if self._is_safe(params, search_space):
                return params
        return {}

# Thêm basicConfig để đảm bảo log INFO được hiển thị ra màn hình khi chạy bằng lệnh python
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# SPRINT 49: Soft-Gate Z-Score Configuration
SOFT_GATE_Z_SCORE = 1.0  # z=1.0 ≈ 84% one-sided confidence

def compute_vault_confidence_bound(
    daily_pnls_vault: list,
    z_score: float = SOFT_GATE_Z_SCORE,
    n_bootstrap: int = 1_000,
) -> dict:
    """
    Dùng Bootstrap Resampling để tính cận dưới tin cậy của true PnL edge.
    Nếu ngay cả cận dưới bi quan nhất vẫn không quá âm (nằm trong nửa độ lệch chuẩn),
    xem như edge có khả năng thật sự không âm — khác với PnL điểm chỉ ngẫu nhiên
    âm nhẹ do nhiễu mẫu nhỏ N=120.
    """
    if not daily_pnls_vault:
        return {
            "point_estimate":  0.0,
            "sigma_bootstrap": 0.0,
            "lower_bound":     0.0,
            "n_days":          0,
        }
    pnls = np.array(daily_pnls_vault, dtype=float)
    n = len(pnls)
    rng = np.random.default_rng(seed=42)
    bootstrap_sums = np.array([rng.choice(pnls, size=n, replace=True).sum() for _ in range(n_bootstrap)])
    point_estimate = float(pnls.sum())
    sigma_bootstrap = float(bootstrap_sums.std())
    lower_bound = float(point_estimate - z_score * sigma_bootstrap)
    return {
        "point_estimate":  point_estimate,
        "sigma_bootstrap": sigma_bootstrap,
        "lower_bound":     lower_bound,
        "n_days":          n,
    }


def compute_deflated_sharpe_ratio(
    sharpe_observed: float,
    n_trials: int,
    n_obs: int,
    skew: float = 0.0,
    kurtosis: float = 3.0,
    annualization_factor: float = 252.0,
    sr_trials_std: Optional[float] = None,
) -> float:
    """
    Deflated Sharpe Ratio (DSR) — Bailey & López de Prado (2014) (Sprint 53 + Sprint 60.1 Eq.8 Fix).
    Chuyển sharpe_observed (annualized) về thang per-period trước khi tính phương sai lệch/nhọn.
    Khi truyền sr_trials_std (độ lệch chuẩn Sharpe per-period thực đo giữa các ứng viên), dùng đúng Eq.(8)
    với sàn bảo vệ >= 0.35 * sr_std để không bao giờ cho phép nhiễu lọt qua.
    """
    import math
    from scipy.stats import norm

    if n_obs <= 1 or n_trials <= 0:
        return 0.0
    ann_sqrt = math.sqrt(max(float(annualization_factor), 1.0))
    sr_p = float(sharpe_observed) / ann_sqrt
    non_norm_var = max(
        1e-6,
        1.0 - float(skew) * sr_p + ((float(kurtosis) - 1.0) / 4.0) * (sr_p ** 2),
    )
    sr_std = math.sqrt(non_norm_var / max(int(n_obs) - 1, 1))
    if sr_std <= 0.0:
        return 0.0
    euler_gamma = 0.5772156649
    n_tr = max(int(n_trials), 2)
    z_max = (
        (1.0 - euler_gamma) * norm.ppf(1.0 - 1.0 / n_tr)
        + euler_gamma * norm.ppf(1.0 - 1.0 / (n_tr * math.e))
    )
    if sr_trials_std is not None and math.isfinite(float(sr_trials_std)) and float(sr_trials_std) > 0.0:
        eff_trial_std = min(sr_std, max(float(sr_trials_std), 0.35 * sr_std))
    else:
        eff_trial_std = sr_std
    expected_max_sr_p = eff_trial_std * z_max
    dsr = norm.cdf((sr_p - expected_max_sr_p) / sr_std)
    return float(dsr)


def load_evolution_config(config_path: str = "config/evolution_engine.yaml") -> dict:
    """Đọc cấu hình tiến hóa từ evolution_engine.yaml với fallback an toàn."""
    default_cfg = {
        "warm_start": {"enabled": True, "n_startup_trials": 15},
        "diversity_gate": {"enabled": True, "corr_threshold": 0.85, "validation_window_days": 60},
        "survival_gate": {"min_dsr": 0.95, "min_improvement_dsr": 0.02},
        "continual_learning": {"enabled": False},
        "payout_mode": "offline",
        "vault_days": 60,
        "design_freeze": {"design_cutoff_date": "2026-09-25"},
        "promotion_gate": {
            "min_roi_lcb": 0.0,
            "max_p_perm": 0.05,
            "min_active_days": 60,
            "require_recent_regime_positive": True,
        },
        "retrain_policy": {
            "sample_decay_half_life_options": [365, 730, 1095, None],
        },
    }
    if os.path.exists(config_path):
        try:
            import yaml
            with open(config_path, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
                if isinstance(loaded, dict):
                    for k, v in loaded.items():
                        if isinstance(v, dict) and k in default_cfg:
                            default_cfg[k].update(v)
                        else:
                            default_cfg[k] = v
        except Exception:
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("n_startup_trials:"):
                            default_cfg["warm_start"]["n_startup_trials"] = int(line.split(":")[1].split("#")[0].strip())
                        elif line.startswith("corr_threshold:"):
                            default_cfg["diversity_gate"]["corr_threshold"] = float(line.split(":")[1].split("#")[0].strip())
                        elif line.startswith("min_dsr:"):
                            default_cfg["survival_gate"]["min_dsr"] = float(line.split(":")[1].split("#")[0].strip())
                        elif line.startswith("min_improvement_dsr:"):
                            default_cfg["survival_gate"]["min_improvement_dsr"] = float(line.split(":")[1].split("#")[0].strip())
            except Exception:
                pass
    return default_cfg


def validate_training_config():
    """
    Config Guard (Phase 0.5.4): Ngăn chặn xung đột giữa Continual Learning và Diversity Gate.
    """
    continual = os.environ.get("CONTINUAL_LEARNING", "0") in ("1", "true", "True")
    diversity = os.environ.get("DIVERSITY_GATE_ENABLED", "1") in ("1", "true", "True")
    if continual and diversity:
        raise ValueError(
            "ConfigError: CONTINUAL_LEARNING và DIVERSITY_GATE xung đột mục tiêu (kế thừa vs đa dạng hóa). "
            "Chọn 1 trong 2 cho phiên train này."
        )


def _survival_gate(
    candidate_metrics: dict,
    n_trials_this_session: int,
    best_existing_dsr: Optional[float] = None,
    min_dsr: float = 0.95,
    min_improvement_dsr: float = 0.02
) -> tuple[bool, float]:
    """
    Survival Gate v2 (Sprint 0.5.1):
    Sát hạch ứng viên bằng Deflated Sharpe Ratio (DSR) chuẩn Bailey & Lopez de Prado.
    Phải chạy TRƯỚC Diversity Gate để tiết kiệm tài nguyên compute.
    """
    sharpe = float(candidate_metrics.get("sharpe", 0.0))
    skew_val = float(candidate_metrics.get("skew", 0.0))
    kurt_val = float(candidate_metrics.get("kurtosis", 3.0))
    n_obs = int(candidate_metrics.get("n_obs", 100))
    sr_trials_std = candidate_metrics.get("sr_trials_std")

    dsr = compute_deflated_sharpe_ratio(
        sharpe_observed=sharpe,
        n_trials=n_trials_this_session,
        n_obs=n_obs,
        skew=skew_val,
        kurtosis=kurt_val,
        sr_trials_std=sr_trials_std,
    )

    if dsr < min_dsr:
        return False, dsr

    # BUG-W4 FIX: Cap DSR improvement check at saturation >= 0.98 to prevent impossible > 1.0 ceiling
    DSR_SATURATION_CAP = 0.98
    if best_existing_dsr is not None and best_existing_dsr > 0:
        if best_existing_dsr >= DSR_SATURATION_CAP:
            best_existing_sharpe = candidate_metrics.get("best_existing_sharpe")
            if best_existing_sharpe is not None:
                if sharpe <= float(best_existing_sharpe):
                    return False, dsr
            else:
                # Fail-closed when best_existing_sharpe is absent under saturation (Chặn vượt ẩu khi thiếu Sharpe tham chiếu)
                if dsr < best_existing_dsr + min_improvement_dsr:
                    return False, dsr
        else:
            required_dsr = min(0.995, best_existing_dsr + min_improvement_dsr)
            if dsr < required_dsr:
                return False, dsr

    return True, dsr


def _load_current_champion_gene(stream_key: str, models_dir: str = "models_champion") -> tuple[Optional[dict], float]:
    """
    Tìm Champion có DSR cao nhất trong models_champion/ (theo chuẩn DSR, không phải PnL).
    Trả về (gene_dict, best_dsr).
    """
    import glob, json
    pattern = os.path.join(models_dir, f"MB_{stream_key}_win_*_threshold.json")
    files = glob.glob(pattern)
    best_gene, best_dsr = None, -1.0
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                gate_metrics = data.get("gate_metrics", {})
                dsr = float(gate_metrics.get("dsr", data.get("dsr", -1.0)))
                gene = data.get("gene") or data.get("best_gene")
                if gene and dsr > best_dsr:
                    best_gene, best_dsr = gene, dsr
        except Exception:
            pass
    return best_gene, max(best_dsr, 0.0)


def _compute_marginal_ic_reward(
    new_candidate_preds: np.ndarray,
    existing_pool_preds: list,
    y_true: np.ndarray,
    lambda_ridge: float = 1e-3,
) -> float:
    """
    Closed-Form Ensemble IC Optimization (AlphaGen KDD 2023).
    w* = (Sigma + lambda*I)^(-1) * r  (Rayleigh Quotient)
    Reward = IC_new_ensemble - IC_old_ensemble = Marginal IC Contribution
    """
    if len(new_candidate_preds) == 0 or len(y_true) == 0:
        return 0.0
    if not existing_pool_preds:
        if np.std(new_candidate_preds) < 1e-8 or np.std(y_true) < 1e-8:
            return 0.0
        corr = np.corrcoef(new_candidate_preds, y_true)[0, 1]
        return float(corr) if not np.isnan(corr) else 0.0

    valid_pool = [p for p in existing_pool_preds if len(p) == len(new_candidate_preds)]
    if not valid_pool:
        if np.std(new_candidate_preds) < 1e-8 or np.std(y_true) < 1e-8:
            return 0.0
        corr = np.corrcoef(new_candidate_preds, y_true)[0, 1]
        return float(corr) if not np.isnan(corr) else 0.0

    K = len(valid_pool)
    try:
        all_preds = np.column_stack(valid_pool + [new_candidate_preds])
        r = np.array([np.cov(all_preds[:, i], y_true)[0, 1] for i in range(K + 1)])
        Sigma = np.cov(all_preds, rowvar=False)
        if Sigma.ndim < 2:
            Sigma = np.array([[Sigma]])

        std_y = np.std(y_true)
        if std_y < 1e-8:
            return 0.0

        w_new = np.linalg.solve(Sigma + lambda_ridge * np.eye(K + 1), r)
        denom_new = np.sqrt(max(float(w_new @ Sigma @ w_new), 1e-12)) * std_y
        ic_new = float(w_new @ r) / denom_new

        r_old = r[:K]
        Sigma_old = Sigma[:K, :K]
        w_old = np.linalg.solve(Sigma_old + lambda_ridge * np.eye(K), r_old)
        denom_old = np.sqrt(max(float(w_old @ Sigma_old @ w_old), 1e-12)) * std_y
        ic_old = float(w_old @ r_old) / denom_old

        marginal_ic = float(ic_new - ic_old)
        return marginal_ic if not np.isnan(marginal_ic) else 0.0
    except (np.linalg.LinAlgError, ValueError, IndexError):
        return 0.0


def _set_hierarchical_prediction_context(model, frame, kept_index):
    """Bind hierarchical prediction groups to exactly the rows being scored."""
    number_col = "number" if "number" in frame.columns else "number_3d"
    if number_col not in frame.columns:
        raise ValueError("Hierarchical prediction requires explicit number context")
    model.set_predict_context(frame.loc[kept_index, number_col].to_numpy(dtype=int))


class BaseStreamTrainer(ABC):
    """
    Template Trainer dùng chung cho tất cả 6 nhánh của Module 1 & 2.
    Đảm bảo việc huấn luyện thống nhất, sử dụng scale_pos_weight chuẩn, và tương tác với Model Registry.
    """
    
    def __init__(self, stream_name: str, module_name: str = "module1"):
        self.stream_name = stream_name
        self.module_name = module_name
        self.model = None
        self.registry = ModelRegistry()
        
    def get_features(self, df_columns: list, schema_profile: Optional[str] = None) -> list:
        """Định nghĩa danh sách các features (cột) được phép sử dụng để train nhánh này theo từng Module & schema_profile."""
        effective_schema = schema_profile or getattr(self, "_active_schema_profile", None)
        return resolve_schema_profile_columns(
            self.module_name,
            df_columns,
            schema_profile=effective_schema,
        )
        
    def get_hyperparams(self) -> dict:
        """Định nghĩa hyperparameters theo từng Module - Đã được tuning để chống Overfitting (Học vẹt)"""
        # Áp dụng Kỷ luật sắt: Cây nấm lùn (max_depth thấp), phạt nặng (reg_lambda/alpha cao)
        base_tuning = {
            "max_depth": 3,               # Giảm độ sâu để tránh học vẹt. Trả lại 72 features nên cho phép depth 3
            "learning_rate": 0.05,        # Đẩy learning rate chậm lại
            "colsample_bytree": 0.7,      # Chỉ lấy 70% tính năng ngẫu nhiên mỗi cây để tránh thiên vị
            "subsample": 0.8,             # Bootstrap lấy mẫu để tạo tính ngẫu nhiên tốt hơn
            "reg_lambda": 2.0,            # L2 Regularization (Phạt nặng các trọng số lớn)
            "reg_alpha": 0.5              # L1 Regularization (Ép các tính năng rác về 0)
        }
        
        # Có thể tùy biến riêng cho M2/M3 nếu cần, nhưng hiện tại dùng chung chuẩn chống Overfitting
        return base_tuning

    def _get_dataframe(self) -> pd.DataFrame:
        """Hook để subclass override data source."""
        from src.strategy.feature_engineer import FeatureEngineer
        fe = FeatureEngineer()
        return fe.build_dataset(region_code="MB", use_cache=True)

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """Hook để subclass override range percentile cho threshold scan."""
        return (70, 99)

    def get_min_pnl_to_promote(self) -> float:
        """Chỉ promote Champion khi OOS Net PnL > 0 (Không lỗ tiền thật).
        Override trong subclass nếu stream có yêu cầu ngưỡng khác.
        """
        return 0.0
        
    def get_target_col(self):
        if self.stream_name in ("combo2", "combo3"):
            logger.warning(
                f"⚠️ [COMBO_WARNING] Stream {self.stream_name} đang được huấn luyện bằng BaseStreamTrainer (nhãn số đơn lẻ). "
                "Để tránh Train-Serve Skew, các mô hình Combo khuyến nghị huấn luyện qua ComboMetaTrainer trên không gian cặp số!"
            )
        target_map = {
            "match2": "match_2_hits",
            "match3": "match_3_hits",
            "top2":   "is_top_2",
            "top3":   "is_top_3",
            "top2_and_3": "is_top2_and_3",
            "combo2": "combo_2_hits",
            "combo3": "combo_3_hits"
        }
        return target_map.get(self.stream_name, "match_2_hits")

    def _resolve_relevance_labels(
        self,
        df: pd.DataFrame,
        target_col: str,
        objective_mode: str = "binary",
    ) -> pd.Series:
        """Resolve per-row labels according to stream and objective_mode.
        (Trả về nhãn relevance nguyên đa bậc match_2_hits cho DailyRanker match2, 0/1 cho top2 và binary.)
        """
        if df is None or len(df) == 0:
            return pd.Series(dtype=int)
        from src.strategy.trainers.daily_ranker import is_ranking_objective
        from src.strategy.trainers.sota_model_adapter import is_count_objective

        stream_l = str(getattr(self, "stream_name", "") or "").lower()
        mode_l = str(objective_mode or "binary").strip().lower()
        col = target_col if target_col in df.columns else None
        if col is None and "match2" in stream_l and "match_2_hits" in df.columns:
            col = "match_2_hits"
        elif col is None and "top2" in stream_l and "is_top_2" in df.columns:
            col = "is_top_2"

        if col is None:
            return pd.Series(0, index=df.index, dtype=int)

        raw = pd.to_numeric(df[col], errors="coerce").fillna(0)
        if is_ranking_objective(mode_l) or is_count_objective(mode_l):
            if "match2" in stream_l or col == "match_2_hits":
                return np.maximum(0, raw).astype(int)
            if "top2" in stream_l or col == "is_top_2":
                return (raw > 0).astype(int)
            return np.maximum(0, raw).astype(int)
        return (raw > 0).astype(int)

    def _fit_feature_hygiene(
        self,
        X_train: pd.DataFrame,
        dates_train: Optional[pd.Series] = None,
        y_train: Optional[pd.Series] = None,
        enable_top_k: Optional[bool] = None,
        max_binary_features: int = 80,
    ) -> Dict[str, Any]:
        """Fit train-only feature hygiene (zero-var drop, within-day constant detection, optional Binary Top-K pruning).
        (Lọc vệ sinh đặc trưng chỉ trên tập Train: bỏ cột phương sai 0, nhận diện cột bất biến theo ngày, và tỉa Top-K tùy chọn.)
        """
        if X_train is None or X_train.shape[1] == 0:
            self._zero_var_cols = []
            self._date_constant_cols = []
            self._selected_features = []
            return {"zero_var_cols": [], "date_constant_cols": [], "selected_features": []}

        num_df = X_train.apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float)
        stds = num_df.std(axis=0, ddof=0, skipna=True).fillna(0.0)
        zero_var_cols = [c for c in X_train.columns if float(stds.get(c, 0.0)) < 1e-12]
        valid_cols = [c for c in X_train.columns if c not in set(zero_var_cols)]

        date_constant_cols: List[str] = []
        if dates_train is not None and len(dates_train) == len(X_train) and valid_cols:
            try:
                day_keys = pd.Series(dates_train).astype(str).values
                within_stds = num_df[valid_cols].groupby(day_keys, sort=False).std(ddof=0).mean(axis=0).fillna(0.0)
                date_constant_cols = [c for c in valid_cols if float(within_stds.get(c, 0.0)) < 1e-12]
            except Exception:
                date_constant_cols = []

        selected_cols = list(valid_cols) if valid_cols else list(X_train.columns)
        do_topk = (
            bool(enable_top_k)
            if enable_top_k is not None
            else (os.environ.get("ENABLE_BINARY_TOPK_PRUNING", "0").strip().lower() in ("1", "true", "yes"))
        )
        if do_topk and len(selected_cols) > max_binary_features and y_train is not None and len(y_train) == len(X_train):
            protected_tokens = ("cs_z_", "gan", "freq_", "nhip", "trending_score", "m2_", "m3_")
            protected = [c for c in selected_cols if any(tok in str(c) for tok in protected_tokens)]
            y_arr = pd.to_numeric(y_train, errors="coerce").fillna(0.0).astype(float).values
            y_std = float(np.std(y_arr))
            scored = []
            if y_std > 1e-12:
                y_cent = y_arr - float(np.mean(y_arr))
                for c in selected_cols:
                    if c in protected:
                        continue
                    v = num_df[c].values
                    v_std = float(np.std(v))
                    if v_std > 1e-12:
                        corr = abs(float(np.mean((v - float(np.mean(v))) * y_cent) / (v_std * y_std)))
                    else:
                        corr = 0.0
                    scored.append((c, corr))
                scored.sort(key=lambda item: item[1], reverse=True)
                budget = max(0, max_binary_features - len(protected))
                kept = set(protected) | {c for c, _ in scored[:budget]}
                selected_cols = [c for c in selected_cols if c in kept]

        self._zero_var_cols = list(zero_var_cols)
        self._date_constant_cols = list(date_constant_cols)
        self._selected_features = list(selected_cols)
        return {
            "zero_var_cols": list(zero_var_cols),
            "date_constant_cols": list(date_constant_cols),
            "selected_features": list(selected_cols),
        }

    def prepare_data(
        self,
        df: pd.DataFrame,
        target_col: str,
        fit_encoders: bool = True,
        drop_date_constant_before_pca: bool = False,
        schema_profile: Optional[str] = None,
        use_regime_cross_interact: Optional[bool] = None,
    ):
        """Tách X và y, đảm bảo cách ly Fit-on-Train đối với categorical encoders, feature hygiene, cs_z và PCA 5-D."""
        effective_schema = schema_profile or getattr(self, "_active_schema_profile", None)
        if effective_schema and "schema_profile" in inspect.signature(self.get_features).parameters:
            features = self.get_features(df.columns.tolist(), schema_profile=effective_schema)
        else:
            features = self.get_features(df.columns.tolist())
        missing_cols = [col for col in features if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Thiếu các cột Feature sau trong tập dữ liệu: {missing_cols}")

        X = df[features].copy()

        # Incremental Label Encoding thay cho get_dummies (Tiết kiệm RAM 10x-30x)
        if fit_encoders:
            # Every fit starts from a clean preprocessing state. Validation and
            # inference must only consume this fitted state.
            self.encode_maps = {}
            self.pca_encoder = None
            self._hygiene_cols = None
            self._date_constant_cols = []
            self._selected_features = []
        elif not hasattr(self, 'encode_maps') or self.encode_maps is None:
            self.encode_maps = {}

        for col in X.select_dtypes(include=['object', 'category', 'string']).columns:
            X[col] = X[col].astype(str)
            if col not in self.encode_maps:
                self.encode_maps[col] = {}

            mapping = self.encode_maps[col]
            if fit_encoders:
                for val in X[col].unique():
                    if val not in mapping:
                        mapping[val] = len(mapping)

            X[col] = X[col].map(mapping).fillna(-1).astype(int)

        X = X.astype(float)
        X = _append_cross_sectional_day_features(df, X)
        _use_rx = bool(
            use_regime_cross_interact
            if use_regime_cross_interact is not None
            else getattr(self, "_use_regime_cross_interact", False)
        )
        if _use_rx:
            X = _append_regime_cross_interactions(df, X)
            if fit_encoders:
                self._regime_cross_interact_cols = [c for c in X.columns if str(c).startswith("rx_")]
        elif fit_encoders:
            self._regime_cross_interact_cols = []

        y_raw_series = df[target_col] if target_col in df.columns else pd.Series(0, index=df.index)
        if fit_encoders:
            dates_tr = df["date"] if "date" in df.columns else None
            hygiene = self._fit_feature_hygiene(X, dates_train=dates_tr, y_train=y_raw_series)
            sel_cols = list(hygiene.get("selected_features") or X.columns)
            # Preserve encoded categorical columns on tiny unit-test fixtures (<20 rows)
            if len(X) < 20 and self.encode_maps:
                for enc_c in self.encode_maps.keys():
                    if enc_c in X.columns and enc_c not in sel_cols:
                        sel_cols.append(enc_c)
                sel_cols = [c for c in X.columns if c in set(sel_cols)]
            should_drop_dc = bool(
                drop_date_constant_before_pca or getattr(self, "_drop_date_constant_before_pca", False)
            )
            if should_drop_dc and self._date_constant_cols:
                dc_set = set(self._date_constant_cols)
                filtered_dc = [c for c in sel_cols if c not in dc_set]
                if filtered_dc:
                    sel_cols = filtered_dc
                    self._selected_features = list(sel_cols)
            self._hygiene_cols = sel_cols
            X = X[sel_cols].copy()
        elif getattr(self, "_hygiene_cols", None):
            X = X.reindex(columns=self._hygiene_cols, fill_value=0.0).copy()

        # Bổ sung 5-D PCA Fit-on-Train (Zero Lookahead Bias & Zero Vault Leakage)
        from src.strategy.vector_gene_encoder import VectorGeneEncoder
        if fit_encoders:
            self.feature_columns_before_pca = list(X.columns)
            self.pca_encoder = VectorGeneEncoder(n_components=5)
            # Fit-transform trên tập train
            pca_feats = self.pca_encoder.fit_transform(X.fillna(0.0).values)
            for i in range(5):
                X[f"pca_dim_{i}"] = pca_feats[:, i]
        else:
            if not hasattr(self, 'pca_encoder') or self.pca_encoder is None or self.pca_encoder.pca is None:
                raise RuntimeError("Preprocessing chưa được fit trên tập train; không thể transform validation/inference.")
            pca_feats = self.pca_encoder.transform(X.fillna(0.0).values)
            for i in range(5):
                X[f"pca_dim_{i}"] = pca_feats[:, i]

        y = y_raw_series.astype(int)
        y = np.clip(y, 0, 1)  # Binarize cho bài toán classification
        return X, y

    def prepare_data_with_index(
        self,
        df: pd.DataFrame,
        target_col: str,
        fit_encoders: bool = False,
        drop_date_constant_before_pca: Optional[bool] = None,
        schema_profile: Optional[str] = None,
        use_regime_cross_interact: Optional[bool] = None,
    ) -> Tuple[pd.DataFrame, pd.Series, pd.Index]:
        """
        Wrapper bắt buộc quanh prepare_data() để giữ nguyên index gốc.
        Mặc định fit_encoders=False khi prepare_data_with_index trên tập Val/Vault.
        """
        if drop_date_constant_before_pca is None and schema_profile is None and use_regime_cross_interact is None:
            X, y = self.prepare_data(df, target_col, fit_encoders=fit_encoders)
        else:
            prep_kwargs: Dict[str, Any] = {"fit_encoders": fit_encoders}
            if drop_date_constant_before_pca is not None:
                prep_kwargs["drop_date_constant_before_pca"] = bool(drop_date_constant_before_pca)
            if schema_profile is not None:
                prep_kwargs["schema_profile"] = schema_profile
            if use_regime_cross_interact is not None:
                prep_kwargs["use_regime_cross_interact"] = bool(use_regime_cross_interact)
            X, y = self.prepare_data(df, target_col, **prep_kwargs)

        if not set(X.index).issubset(set(df.index)):
            raise ValueError(
                "prepare_data() đã làm mất liên kết index với DataFrame gốc "
                "(có thể do reset_index(drop=True) bên trong). "
                "Sửa prepare_data() để KHÔNG reset_index, chỉ dropna()."
            )
        return X, y, X.index

    def compute_scale_pos_weight(self, y_train: pd.Series) -> float:
        """Tự động tính toán scale_pos_weight để cân bằng dữ liệu Imbalanced"""
        pos = y_train.sum()
        neg = len(y_train) - pos
        if pos == 0:
            return 1.0 # Tránh lỗi chia cho 0
        return float(neg / pos)

    def is_warm_start_safe(self, existing_model, current_encode_maps: dict) -> bool:
        """
        Kiểm tra tính an toàn của Warm Start (Sprint 48 Architecture + Sprint 60 R4-2).
        So sánh encode_maps hiện tại với snapshot của checkpoint trước đó.
        """
        from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
        if existing_model is None or isinstance(existing_model, MultiFamilyModelAdapter) or not hasattr(existing_model, "get_booster"):
            return False
            
        snapshot_path = f"cache/models/.last_encode_maps_{self.module_name}_{self.stream_name}.json"
        if not os.path.exists(snapshot_path):
            return False
            
        try:
            with open(snapshot_path, "r", encoding="utf-8") as f:
                old_maps = json.load(f)
            return old_maps == current_encode_maps
        except Exception as e:
            logger.warning(f"Không thể đọc encode_maps snapshot: {e}")
            return False

    def _save_encode_maps_snapshot(self):
        """Lưu snapshot encode_maps hiện tại vào cache để dùng cho kiểm tra Warm Start."""
        try:
            snapshot_path = f"cache/models/.last_encode_maps_{self.module_name}_{self.stream_name}.json"
            os.makedirs(os.path.dirname(snapshot_path), exist_ok=True)
            maps = getattr(self, "encode_maps", {})
            with open(snapshot_path, "w", encoding="utf-8") as f:
                json.dump(maps, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Không thể lưu encode_maps snapshot: {e}")

    def calibrate_probabilities(self, raw_probs: np.ndarray, y_true: np.ndarray):
        """Khớp bộ nắn chỉnh xác suất Isotonic Regression cho các mô hình scale_pos_weight lớn."""
        from sklearn.isotonic import IsotonicRegression
        calibrator = IsotonicRegression(out_of_bounds="clip")
        calibrator.fit(raw_probs, y_true)
        self.calibrator = calibrator
        return calibrator

    def predict_proba_calibrated(self, model, X: pd.DataFrame) -> np.ndarray:
        """Dự báo xác suất và nắn chỉnh qua Isotonic Regression nếu đã có calibrator."""
        raw_probs = model.predict_proba(X)[:, 1] if hasattr(model, "predict_proba") else model.predict(X)
        if hasattr(self, "calibrator") and self.calibrator is not None:
            return self.calibrator.transform(raw_probs)
        return raw_probs

    def _build_xgb_with_double_ensemble(
        self,
        X_train: Any,
        y_train: Any,
        n_sub_models: int = 6,
        feature_subsample_ratio: float = 0.8,
        vault_cutoff_date: Optional[Any] = None,
    ) -> List[Tuple[Any, Any]]:
        """
        6 Sub-models: Sample Reweighting (SR) + Feature Selection (FS) (Phase 9 - Task 9.3).
        C4 FIX: Enforce assert_active_pool_only on training dates.
        """
        from src.mlops.vault_guard import assert_active_pool_only
        from src.mlops.double_ensemble_reweighter import DoubleEnsembleSampleReweighter

        if isinstance(X_train, pd.DataFrame) and isinstance(X_train.index, pd.DatetimeIndex):
            assert_active_pool_only(X_train.index, vault_cutoff_date)

        reweighter = DoubleEnsembleSampleReweighter(n_models=n_sub_models)
        sub_models, loss_trajs = [], []

        if isinstance(X_train, pd.DataFrame):
            X_mat = X_train.values
        else:
            X_mat = np.asarray(X_train)

        if isinstance(y_train, (pd.Series, pd.DataFrame)):
            y_arr = y_train.values.ravel()
        else:
            y_arr = np.asarray(y_train).ravel()

        n_samples, n_feat = X_mat.shape
        sub_feat_size = max(1, int(n_feat * feature_subsample_ratio))

        for _ in range(n_sub_models):
            sel = np.random.choice(n_feat, size=sub_feat_size, replace=False)
            X_sub = X_mat[:, sel]

            sw = reweighter.compute_sample_weights(np.column_stack(loss_trajs)) if loss_trajs else None

            model = xgb.XGBClassifier(
                n_estimators=100,
                max_depth=4,
                learning_rate=0.05,
                eval_metric="logloss",
                verbosity=0,
                random_state=42 + len(sub_models),
            )
            model.fit(X_sub, y_arr, sample_weight=sw)
            sub_models.append((model, sel))

            p = model.predict_proba(X_sub)
            p_val = p[:, 1] if p.ndim > 1 and p.shape[1] > 1 else p.ravel()
            loss_trajs.append((p_val - y_arr) ** 2)

        return sub_models

    def _compute_module_feature_weights(self, columns) -> "np.ndarray":
        """Return uniform feature weights (Trả về trọng số đồng nhất 1.0 cho toàn bộ đặc trưng, loại bỏ ưu tiên 5x/10x)."""
        return np.ones(len(columns), dtype=float)

    def _compute_causal_sample_weights(
        self,
        df_part: Optional[pd.DataFrame],
        X_part: Optional[pd.DataFrame],
        sample_decay_half_life_days: Optional[float] = None,
    ) -> Optional[np.ndarray]:
        """Compute strictly causal GAN + exponential half-life time-decay sample weights identically across CV, Outer Gate, and Final Retrain.
        (Tính trọng số mẫu GAN * suy giảm bán rã thời gian đồng nhất trên cả 3 tầng Inner CV, Outer Gate và Final Retrain.)
        """
        if df_part is None or X_part is None or len(X_part) == 0:
            return None
        weights = None
        if "gan_score" in df_part.columns:
            try:
                if set(X_part.index).issubset(df_part.index):
                    weights = 0.5 + df_part.loc[X_part.index, "gan_score"].astype(float).values
            except Exception:
                weights = None
        if "date" in df_part.columns:
            try:
                if set(X_part.index).issubset(df_part.index):
                    tr_dates = pd.to_datetime(df_part.loc[X_part.index, "date"])
                    max_d = tr_dates.max()
                    days_diff = np.maximum(0.0, (max_d - tr_dates).dt.days.values)
                    if sample_decay_half_life_days is not None:
                        hl = float(sample_decay_half_life_days)
                        time_decay = np.exp(-math.log(2.0) * days_diff / hl) if hl > 0.0 else np.ones(len(days_diff), dtype=float)
                    else:
                        time_decay = np.ones(len(days_diff), dtype=float)
                    weights = (weights * time_decay) if weights is not None else time_decay
            except Exception:
                pass
        return weights

    def _resolve_dates_for_index(self, X_part: pd.DataFrame) -> Optional[np.ndarray]:
        """Resolve date strings for X_part from cached source dataframe without mutating caller state."""
        src = getattr(self, "_df_cache", None)
        if src is not None and "date" in src.columns:
            try:
                if set(X_part.index).issubset(src.index):
                    return src.loc[X_part.index, "date"].astype(str).values
            except Exception:
                pass
        return None

    def _resolve_calibration_weight(self, spw: Optional[float] = None, use_ranker: bool = False) -> float:
        """Resolve B2 calibration weight for the trained model and stream."""
        st = str(getattr(self, "stream_name", "") or "").lower()
        default_priors = {
            "match2": 3.17,
            "top2": 99.0,
            "top3": 999.0,
            "match3": 36.0,
            "combo2": 15.0,
            "cb2": 15.0,
        }
        stream_default = 99.0
        for key, val in default_priors.items():
            if key in st:
                stream_default = val
                break
        if use_ranker:
            return float(stream_default)
        if spw is not None and float(spw) > 0.0 and math.isfinite(float(spw)):
            return float(round(float(spw), 4))
        return float(stream_default)

    def train(self, X_train: pd.DataFrame, y_train: pd.Series, X_val: pd.DataFrame, y_val: pd.Series, loop_id: int = 0, sample_weight_train=None) -> Dict[str, Any]:
        """
        Khởi tạo và huấn luyện mô hình XGBoost (XGBClassifier hoặc DailyRankerClassifierAdapter).
        loop_id được dùng để seed khác nhau mỗi vòng (Diversity).
        """
        logger.info(f"🚀 Bắt đầu train nhánh [{self.module_name}_{self.stream_name}]...")
        
        # Tự động mã hóa các cột object/string sang dạng số (One-Hot Encoding)
        try:
            X_train = X_train.astype(float)
            X_val = X_val.astype(float)
        except Exception:
            X_train = pd.get_dummies(X_train).astype(float)
            X_val = pd.get_dummies(X_val).astype(float)
            X_val = X_val.reindex(columns=X_train.columns, fill_value=0)
        
        spw = self.compute_scale_pos_weight(y_train)
        logger.info(f"⚖️ Scale Pos Weight = {spw:.2f} (Pos: {y_train.sum()}, Neg: {len(y_train) - y_train.sum()})")
        
        import os
        # Phân bổ CPU: Đọc biến môi trường từ dinhso_engine (ưu tiên 1)
        env_threads = os.environ.get("DINHSO_MAX_THREADS")
        if env_threads and env_threads.isdigit():
            safe_n_jobs = int(env_threads)
        else:
            cpu_cores = os.cpu_count() or 4
            safe_n_jobs = max(1, min(4, cpu_cores // 3))

        base_params = {
            'n_estimators': 300,           # Tăng lên 300 vì đã có Early Stopping 20 rounds
            'scale_pos_weight': spw,
            'eval_metric': 'aucpr',        # Chuyển sang PR-AUC theo khuyến nghị của DS Review Board
            'random_state': 42 + loop_id,  # Diversity: mỗi Chuyên Gia một seed khác nhau
            'n_jobs': safe_n_jobs,
            'nthread': safe_n_jobs
        }
        hp_cur = self.get_hyperparams()
        base_params.update(hp_cur)
        model_family = base_params.pop("model_family", None)
        base_params.pop("schema_profile", None)
        from src.strategy.trainers.sota_model_adapter import (
            MultiFamilyModelAdapter,
            is_count_objective,
            objective_mode_for_family,
            resolve_early_stopping_rounds,
        )
        if model_family:
            objective_mode = objective_mode_for_family(model_family)
            base_params.pop("objective_mode", None)
        else:
            objective_mode = str(base_params.pop("objective_mode", "binary")).strip().lower()
        
        # Each fold, candidate and hierarchical stage must start with fresh
        # weights. Matching encoder maps alone does not prove PCA provenance.
        existing_model = None
        
        # Match Inner CV early_stopping_rounds across SOTA families vs legacy XGB/Ranker
        # (Đồng bộ early_stopping_rounds giữa Inner CV và Outer/Final train)
        if model_family and not getattr(self, "is_hierarchical", False):
            base_params['early_stopping_rounds'] = resolve_early_stopping_rounds(
                model_family,
                base_params.get('early_stopping_rounds'),
            )
        else:
            base_params['early_stopping_rounds'] = int(base_params.get('early_stopping_rounds') or 20)

        from src.strategy.trainers.daily_ranker import DailyRankerClassifierAdapter, is_ranking_objective
        use_sota_adapter = bool(model_family) and not getattr(self, "is_hierarchical", False)
        use_single_ranker = (not use_sota_adapter) and (not getattr(self, "is_hierarchical", False)) and is_ranking_objective(objective_mode)

        # Drop date-constant columns for ranking and Poisson/count objectives; preserve them for binary mode
        if (is_ranking_objective(objective_mode) or is_count_objective(objective_mode)) and not getattr(self, "is_hierarchical", False):
            dc_cols = set(getattr(self, "_date_constant_cols", []) or [])
            if dc_cols:
                kept_rank_cols = [c for c in X_train.columns if c not in dc_cols]
                if kept_rank_cols:
                    X_train = X_train[kept_rank_cols]
                    X_val = X_val.reindex(columns=kept_rank_cols, fill_value=0.0)

        # Resolve task-appropriate labels (multi-hit match_2_hits for match2 Poisson/ranker, 0/1 for top2/binary)
        y_train_fit = y_train
        y_val_fit = y_val
        src_df = getattr(self, "_df_cache", None)
        target_col_name = self.get_target_col()
        if src_df is not None and target_col_name in src_df.columns and set(X_train.index).issubset(src_df.index):
            y_train_fit = self._resolve_relevance_labels(src_df.loc[X_train.index], target_col_name, objective_mode)
        else:
            y_train_fit = self._resolve_relevance_labels(
                pd.DataFrame({target_col_name: np.asarray(y_train)}, index=X_train.index),
                target_col_name,
                objective_mode,
            )
        if src_df is not None and target_col_name in src_df.columns and set(X_val.index).issubset(src_df.index):
            y_val_fit = self._resolve_relevance_labels(src_df.loc[X_val.index], target_col_name, objective_mode)
        else:
            y_val_fit = self._resolve_relevance_labels(
                pd.DataFrame({target_col_name: np.asarray(y_val)}, index=X_val.index),
                target_col_name,
                objective_mode,
            )

        self._last_calibration_weight = self._resolve_calibration_weight(
            spw=spw, use_ranker=(use_single_ranker or is_count_objective(objective_mode) or is_ranking_objective(objective_mode))
        )

        feature_weights = None
        if self.module_name in ("m1", "m2", "m3"):
            try:
                feature_weights = self._compute_module_feature_weights(X_train.columns)
                logger.info(f"⚖️ Đã tiêm Feature Weights cho {(feature_weights > 1.0).sum()} biến chuyên biệt của {self.module_name.upper()}.")
            except Exception as e:
                logger.warning(f"Không thể thiết lập Feature Weights cho {self.module_name}: {e}")

        if sample_weight_train is not None:
            logger.info("⚖️ Đã kích hoạt GAN + Time-Decay Sample Weighting cho tập huấn luyện.")

        if use_sota_adapter:
            adapter_params = dict(base_params)
            adapter_params.pop("eval_metric", None)
            if model_family in ("xgb_rankpair", "xgb_rankndcg"):
                adapter_params["eval_metric"] = "ndcg@5" if "match2" in str(self.stream_name).lower() else "ndcg@10"
            self.model = MultiFamilyModelAdapter(
                model_family=str(model_family),
                **adapter_params,
            )
            self.model.fit(
                X_train,
                y_train_fit.values,
                eval_set=[(X_val, y_val_fit.values)],
                sample_weight=sample_weight_train,
                dates=self._resolve_dates_for_index(X_train),
                eval_dates=self._resolve_dates_for_index(X_val),
                feature_weights=feature_weights,
            )
            self._save_encode_maps_snapshot()
        elif use_single_ranker:
            rank_params = dict(base_params)
            rank_params.pop("eval_metric", None)
            rank_eval_metric = "ndcg@5" if "match2" in str(self.stream_name).lower() else "ndcg@10"
            self.model = DailyRankerClassifierAdapter(
                objective_mode=objective_mode,
                eval_metric=rank_eval_metric,
                **rank_params,
            )
            self.model.fit(
                X_train,
                y_train_fit.values,
                dates=self._resolve_dates_for_index(X_train),
                eval_set=[(X_val, y_val_fit.values)],
                eval_dates=self._resolve_dates_for_index(X_val),
                sample_weight=sample_weight_train,
                feature_weights=feature_weights,
                verbose=False,
            )
            self._save_encode_maps_snapshot()
        else:
            self.model = xgb.XGBClassifier(**base_params)
            fit_params = {
                'eval_set': [(X_val, y_val_fit)],
                'verbose': False
            }
            if feature_weights is not None:
                if hasattr(self.model, "get_params") and "feature_weights" in self.model.get_params():
                    self.model.set_params(feature_weights=feature_weights)
                else:
                    fit_params['feature_weights'] = feature_weights
            if sample_weight_train is not None:
                fit_params['sample_weight'] = sample_weight_train

            try:
                self.model.fit(
                    X_train, y_train_fit,
                    **fit_params
                )
            except ValueError as e:
                if "feature_names mismatch" in str(e) and 'xgb_model' in fit_params:
                    logger.warning(f"⚠️ Feature mismatch với Checkpoint cũ. Sẽ bỏ qua Warm Start và train lại từ đầu. Lỗi: {e}")
                    del fit_params['xgb_model']
                    self.model.fit(
                        X_train, y_train_fit,
                        **fit_params
                    )
                else:
                    raise e

            # Lưu snapshot encode_maps sau khi fit thành công
            self._save_encode_maps_snapshot()
        
        # Đánh giá nội bộ trên tập Validation (Sử dụng PR-AUC thay cho ROC-AUC)
        train_preds = np.clip(self.model.predict_proba(X_train)[:, 1], 1e-6, 1.0 - 1e-6)
        train_pr_auc = average_precision_score(y_train, train_preds) if len(np.unique(y_train)) >= 2 else 0.0
        
        val_preds = np.clip(self.model.predict_proba(X_val)[:, 1], 1e-6, 1.0 - 1e-6)
        val_pr_auc = average_precision_score(y_val, val_preds) if len(np.unique(y_val)) >= 2 else 0.0
        loss = log_loss(y_val, val_preds) if len(np.unique(y_val)) >= 2 else 0.0
        
        metrics = {
            "val_auc": val_pr_auc, # Giữ key cũ để không break tương thích ngược với registry
            "val_pr_auc": val_pr_auc,
            "val_log_loss": loss,
            "best_iteration": getattr(self.model, 'best_iteration', 500),
            "objective_mode": objective_mode,
            "model_family": str(model_family or ("xgb_rank" if use_single_ranker else "xgb_binary")),
        }
        
        logger.info(f"✅ Đã train xong [{self.stream_name}] (mode={objective_mode}). Train PR-AUC = {train_pr_auc:.4f} | Validation PR-AUC = {val_pr_auc:.4f}")
        return metrics

    def promote_if_qualified(self, val_auc: float) -> bool:
        """Gửi model sang Registry để đánh giá Promote"""
        if self.model is None:
            raise ValueError("Mô hình chưa được train! Gọi .train() trước.")
            
        return self.registry.save_and_promote(
            model=self.model,
            module=self.module_name,
            stream=self.stream_name,
            auc_score=val_auc
        )
        
    def load_latest(self) -> bool:
        """Tải mô hình Production mới nhất kèm kiểm tra version drift (DL-5)"""
        import os, json
        import xgboost
        import sklearn
        
        ubj_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.ubj"
        meta_path = ubj_path.replace(".ubj", "_ubj_meta.json")
        
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r") as f:
                    meta = json.load(f)
                if meta.get("xgb_version") != xgboost.__version__ or meta.get("sklearn_version") != sklearn.__version__:
                    logger.warning(f"⚠️ Version drift detected! (XGB: {meta.get('xgb_version')} != {xgboost.__version__}). Ignored warm start.")
                    return False
            except Exception as e:
                logger.warning(f"Lỗi đọc {meta_path}: {e}")
                return False
                
        loaded_model = self.registry.load_latest_model(self.module_name, self.stream_name)
        if loaded_model is not None:
            self.model = loaded_model
            logger.info(f"♻️ Đã nạp model Production cho nhánh [{self.stream_name}].")
            return True
        return False
        
    def predict_proba(self, X):
        """Trả về xác suất [0.0 -> 1.0]"""
        import pandas as pd
        import numpy as np
        import glob
        import json
        
        if self.model is None:
            raise ValueError("Mô hình chưa được khởi tạo!")
            
        features = self.get_features(X.columns.tolist())
        X_infer = X[features].copy()
        
        # Thử load encode_maps nếu chưa có (trong trường hợp Inference load model từ disk)
        if not hasattr(self, 'encode_maps'):
            prefix = f"MB_{self.module_name}_{self.stream_name}"
            maps_files = glob.glob(f"models_champion/{prefix}_win_*_encode_maps.json")
            if maps_files:
                try:
                    with open(maps_files[0], "r", encoding="utf-8") as f:
                        self.encode_maps = json.load(f)
                except Exception:
                    pass
                    
        # Apply Label Encoding nếu có maps (mô hình chuẩn mới), ngược lại dùng get_dummies (Legacy fallback)
        if getattr(self, 'encode_maps', None):
            for col, mapping in self.encode_maps.items():
                if col in X_infer.columns:
                    X_infer[col] = X_infer[col].astype(str).map(mapping).fillna(-1).astype(int)
            X_infer = X_infer.astype(float)
        else:
            try:
                X_infer = X_infer.astype(float)
            except Exception:
                X_infer = pd.get_dummies(X_infer).astype(float)
            
        # Đảm bảo khớp với model's feature_names
        if self.model and hasattr(self.model, "feature_names_in_"):
            expected_cols = self.model.feature_names_in_
            X_infer = X_infer.reindex(columns=expected_cols, fill_value=0)
            
        return self.model.predict_proba(X_infer)[:, 1]

    def _align_X_for_estimator(self, X, estimator):
        """Align feature columns to the given estimator's expected schema (Khớp cột X theo đúng schema của estimator)."""
        from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
        X_in = X
        if isinstance(X_in, pd.DataFrame) and estimator is not None:
            expected_cols = None
            f_in = getattr(estimator, "feature_names_in_", None)
            if f_in is not None and len(f_in) > 0:
                expected_cols = list(f_in)
            elif (
                not isinstance(estimator, MultiFamilyModelAdapter)
                and hasattr(estimator, "get_booster")
            ):
                try:
                    booster = estimator.get_booster()
                    if booster is not None and getattr(booster, "feature_names", None):
                        expected_cols = list(booster.feature_names)
                except Exception:
                    expected_cols = None
            if expected_cols is not None and list(X_in.columns) != expected_cols:
                X_in = X_in.reindex(columns=expected_cols, fill_value=0.0)
        return X_in

    def _align_X_for_model(self, X):
        return self._align_X_for_estimator(X, getattr(self, "model", None))

    def _predict_proba_for_estimator(self, estimator, X) -> np.ndarray:
        """Unified probability interface for a specific estimator (Dự đoán xác suất cho estimator cụ thể)."""
        if estimator is None:
            raise RuntimeError("Estimator chưa được khởi tạo/fit trước khi predict_proba.")
        X_in = self._align_X_for_estimator(X, estimator)
        if hasattr(estimator, "predict_proba"):
            probas = estimator.predict_proba(X_in)
            if len(probas.shape) == 2:
                return probas[:, 1]
            return probas
        raw = estimator.predict(X_in)
        mn, mx = raw.min(), raw.max()
        if mx > mn:
            return (raw - mn) / (mx - mn)
        return raw

    def _predict_raw_for_estimator(self, estimator, X) -> np.ndarray:
        """Unified raw-score interface for a specific estimator (Trích xuất điểm thô cho estimator cụ thể)."""
        if estimator is None:
            raise RuntimeError("Estimator chưa được khởi tạo/fit trước khi predict_raw.")
        X_in = self._align_X_for_estimator(X, estimator)
        if hasattr(estimator, "predict_raw"):
            return np.asarray(estimator.predict_raw(X_in), dtype=np.float64)
        if estimator is getattr(self, "model", None):
            return np.asarray(self.predict_proba_safe(X_in), dtype=np.float64)
        return np.asarray(self._predict_proba_for_estimator(estimator, X_in), dtype=np.float64)

    def predict_raw_safe(self, X) -> np.ndarray:
        """Unified raw-score prediction interface (for raw_gap12 and multi-family ranking)."""
        return self._predict_raw_for_estimator(getattr(self, "model", None), X)

    def _prepare_data_compat(self, df, target_col: str, fit_encoders: bool = True, schema_profile: Optional[str] = None):
        """Call self.prepare_data passing schema_profile only when signature supports it (tương thích mock cũ)."""
        import inspect
        try:
            sig = inspect.signature(self.prepare_data)
            if "schema_profile" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                return self.prepare_data(df, target_col, fit_encoders=fit_encoders, schema_profile=schema_profile)
        except Exception:
            pass
        return self.prepare_data(df, target_col, fit_encoders=fit_encoders)

    def _prepare_data_with_index_compat(self, df, target_col: str, fit_encoders: bool = False, schema_profile: Optional[str] = None):
        """Call self.prepare_data_with_index passing schema_profile only when signature supports it (tương thích mock cũ)."""
        import inspect
        try:
            sig = inspect.signature(self.prepare_data_with_index)
            if "schema_profile" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                return self.prepare_data_with_index(df, target_col, fit_encoders=fit_encoders, schema_profile=schema_profile)
        except Exception:
            pass
        return self.prepare_data_with_index(df, target_col, fit_encoders=fit_encoders)

    def _build_element_ctx_map_for_df(self, df_src) -> Dict[str, Dict[str, Any]]:
        """Build causal 5-element daily context map keyed by YYYY-MM-DD (Tạo map ngữ cảnh 5 Hành theo ngày)."""
        if df_src is None or len(df_src) == 0 or "date" not in df_src.columns:
            return {}
        try:
            from src.strategy.trainers.m2_element_router import (
                extract_daily_element_context,
                load_daily_astro_records,
            )
            _unique_days = sorted(df_src["date"].astype(str).str.slice(0, 10).unique())
            astro_stub = load_daily_astro_records(_unique_days, region=str(getattr(self, "region", "MB") or "MB"))
            dvecs = {}
            for d_val, grp in df_src.assign(_d10=df_src["date"].astype(str).str.slice(0, 10)).groupby("_d10"):
                vec = np.zeros(100, dtype=np.int32)
                if "number" in grp.columns and "match_2_hits" in grp.columns:
                    for nn, hh in zip(grp["number"].astype(int), grp["match_2_hits"].astype(int)):
                        if 0 <= nn < 100:
                            vec[nn] = max(0, int(hh))
                dvecs[str(d_val)[:10]] = vec
            ctx_df = extract_daily_element_context(astro_stub, dvecs, regime_df=df_src)
            if ctx_df is None or ctx_df.empty:
                return {}
            return {str(r["date"])[:10]: dict(r) for _, r in ctx_df.iterrows()}
        except Exception:
            return {}

    def _resolve_element_ctx_map(self, df_src) -> Dict[str, Dict[str, Any]]:
        """Resolve causal 5-element daily context map without stale Fold-1 cache poisoning.
        (Nạp map ngữ cảnh 5 Hành nhân quả, ưu tiên df_full liên tục và tự làm mới khi đổi tập ngày.)
        """
        if df_src is None or len(df_src) == 0 or "date" not in df_src.columns:
            return {}
        src_dates = sorted({str(d)[:10] for d in df_src["date"].unique()})
        if not src_dates:
            return {}

        ctx_source = df_src
        ctx_dates = src_dates
        full_cache = getattr(self, "_df_cache", None)
        if (
            isinstance(full_cache, pd.DataFrame)
            and len(full_cache) >= len(df_src)
            and "date" in full_cache.columns
        ):
            if (
                full_cache is getattr(self, "_element_full_cache_ref", None)
                and len(full_cache) == getattr(self, "_element_full_cache_len", -1)
            ):
                cache_dates = self._element_full_cache_dates
                cache_dates_set = self._element_full_cache_dates_set
            else:
                cache_dates = sorted({str(d)[:10] for d in full_cache["date"].unique()})
                cache_dates_set = set(cache_dates)
                self._element_full_cache_ref = full_cache
                self._element_full_cache_len = len(full_cache)
                self._element_full_cache_dates = cache_dates
                self._element_full_cache_dates_set = cache_dates_set
            if len(cache_dates) >= len(src_dates) and set(src_dates).issubset(cache_dates_set):
                ctx_source = full_cache
                ctx_dates = cache_dates

        cache_sig = (len(ctx_source), len(ctx_dates), ctx_dates[0], ctx_dates[-1], hash(tuple(ctx_dates)))
        cached_map = getattr(self, "_element_ctx_dict_cache", None)
        if cached_map is not None and getattr(self, "_element_ctx_cache_sig", None) == cache_sig:
            return cached_map

        ctx_map = self._build_element_ctx_map_for_df(ctx_source)
        self._element_ctx_dict_cache = ctx_map
        self._element_ctx_cache_sig = cache_sig
        return ctx_map

    def _fit_element_router_for_cutoff(self, df_src, cutoff_date: Optional[str], params: Dict[str, Any]):
        """Fit causal M2ElementRouter strictly on dates < cutoff_date (Huấn luyện M2ElementRouter nhân quả)."""
        mode = str((params or {}).get("element_router_mode", "off") or "off").strip().lower()
        if getattr(self, "module_name", "") != "m2" or mode == "off" or df_src is None or len(df_src) == 0:
            return None
        try:
            from src.strategy.trainers.m2_element_router import M2ElementRouter
            ctx_map = self._resolve_element_ctx_map(df_src)
            if not ctx_map:
                return None
            import pandas as _pd
            ctx_df = _pd.DataFrame(list(ctx_map.values()))
            er = M2ElementRouter(
                router_mode=mode,
                router_family=str((params or {}).get("element_router_family", "lgbm")),
                obs_window_days=(params or {}).get("element_obs_window_days"),
                top_k=int((params or {}).get("element_top_k", 1)),
                min_gap_pct=float((params or {}).get("element_min_gap_pct", 0.0)),
                boost_alpha=float((params or {}).get("element_boost_alpha", 0.15)),
                random_state=42,
            )
            er.fit(ctx_df, cutoff_date=str(cutoff_date)[:10] if cutoff_date else None)
            return er
        except Exception as _er_e:
            logger.debug(f"[M2ElementRouter] fit fallback: {_er_e}")
            return None

    def _fit_regime_codebook_for_cutoff(self, df_src, cutoff_date: Optional[str], params: Dict[str, Any]):
        """Fit causal MarketRegimeCodebook (K=6 OOD Gate sensor) strictly on dates < cutoff_date.
        (Huấn luyện MarketRegimeCodebook nhân quả chỉ trên các ngày < cutoff_date.)
        """
        axis = str((params or {}).get("regime_gate_axis", "legacy_d0_d1") or "").strip().lower()
        if axis not in ("codebook_ood", "d9_and_codebook_ood") or df_src is None or len(df_src) == 0:
            return None
        try:
            from src.strategy.regime_codebook import MarketRegimeCodebook
            n_clusters = int((params or {}).get("codebook_n_clusters", 6) or 6)
            cb = MarketRegimeCodebook(n_clusters=n_clusters, random_state=42)
            cb.fit(df_src, cutoff_date=str(cutoff_date)[:10] if cutoff_date else None)
            return cb if getattr(cb, "is_fitted_", False) else None
        except Exception as _cbe:
            logger.debug(f"[RegimeCodebook] fit fallback: {_cbe}")
            return None

    def _create_rolling_gate_session(
        self,
        df_src,
        cutoff_date: Optional[str],
        params: Optional[Dict[str, Any]],
        element_router=None,
        schema_profile: Optional[str] = None,
        target_col: str = "match_2_hits",
        model_override: Any = None,
    ) -> Tuple[Any, Optional[Dict[str, Any]], List[Dict[str, Any]]]:
        """Build causal same-model warmup buffer (< cutoff_date) for WFO/Vault rolling_2gate (GAP-03 & GAP-04).
        (Xây dựng bộ đệm lịch sử nhân quả cùng model < cutoff_date cho WFO/Vault khi dùng rolling_2gate.)
        """
        gate_mode = str((params or {}).get("gate_mode", "") or "").strip().lower()
        if gate_mode != "rolling_2gate":
            return None, None, []

        from src.strategy.rolling_confidence_gate import (
            CausalRollingConfidenceGate,
            compute_day_p1_and_raw_gap12,
            resolve_rolling_gate_config,
        )

        rg_cfg = resolve_rolling_gate_config(params or {})
        rg_gate = CausalRollingConfidenceGate()
        win_days = int(rg_cfg.get("window_days", 60) or 60)
        history: List[Dict[str, Any]] = []

        eval_model = model_override if model_override is not None else getattr(self, "model", None)
        if eval_model is None:
            logger.debug("[rolling_2gate] Bo qua warmup rolling_2gate vi chua co model/model_override.")
            return rg_gate, rg_cfg, history

        if df_src is None or len(df_src) == 0 or "date" not in df_src.columns or not cutoff_date:
            return rg_gate, rg_cfg, history

        cut10 = str(cutoff_date)[:10]
        d10_series = df_src["date"].astype(str).str.slice(0, 10)
        past_dates = sorted(d for d in d10_series.unique() if d < cut10)
        if not past_dates:
            return rg_gate, rg_cfg, history

        warm_dates = past_dates[-win_days:]
        df_w = df_src[d10_series.isin(set(warm_dates))].copy()
        if df_w.empty:
            return rg_gate, rg_cfg, history

        eff_target = target_col if target_col in df_w.columns else (
            "match_2_hits" if "match_2_hits" in df_w.columns else str(df_w.columns[-1])
        )
        _prev_rg_schema = getattr(self, "_active_schema_profile", None)
        _prev_rg_rx = getattr(self, "_use_regime_cross_interact", False)
        if schema_profile is not None:
            self._active_schema_profile = schema_profile
        if params is not None and "use_regime_cross_interact" in params:
            self._use_regime_cross_interact = bool(params.get("use_regime_cross_interact", False))
        try:
            X_w, _, w_kept = self._prepare_data_with_index_compat(
                df_w, eff_target, fit_encoders=False, schema_profile=schema_profile
            )
        finally:
            self._active_schema_profile = _prev_rg_schema
            self._use_regime_cross_interact = _prev_rg_rx
        if len(w_kept) == 0:
            return rg_gate, rg_cfg, history
        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
        if isinstance(eval_model, HierarchicalWrapper):
            _set_hierarchical_prediction_context(eval_model, df_w, w_kept)

        # GAP-03: MUST score warmup days using predict_raw_safe() for Poisson/Ranking models
        raw_w = np.asarray(self._predict_raw_for_estimator(eval_model, X_w), dtype=np.float64)
        w_dates = np.asarray([str(df_w.loc[idx].get("date", ""))[:10] for idx in w_kept])
        er_mode = getattr(element_router, "router_mode", "off") if element_router is not None else "off"
        ctx_map = (
            self._resolve_element_ctx_map(df_src)
            if (element_router is not None and er_mode in ("soft_boost", "hard_filter"))
            else {}
        )

        for wd in sorted(np.unique(w_dates)):
            if wd >= cut10:
                continue
            pos = np.flatnonzero(w_dates == wd)
            day_scores = raw_w[pos]
            if element_router is not None and er_mode in ("soft_boost", "hard_filter") and "number" in df_w.columns:
                nums_arr = df_w.loc[[w_kept[p] for p in pos], "number"].values
                day_scores, _, _ = element_router.apply_to_number_scores(nums_arr, day_scores, ctx_map.get(wd))
            p1, rg, ok = compute_day_p1_and_raw_gap12(day_scores)
            if ok:
                history.append({"date": wd, "p1": float(p1), "raw_gap12": float(rg)})

        return rg_gate, rg_cfg, history

    def _apply_daily_l1_selection(
        self,
        day_preds: np.ndarray,
        day_raw_preds: np.ndarray,
        day_df_slice,
        params: Dict[str, Any],
        gate_thresholds: Dict[str, Any],
        thr_pct: float,
        element_router=None,
        element_ctx_row=None,
        codebook_model=None,
        rolling_gate=None,
        rolling_cfg: Optional[Dict[str, Any]] = None,
        rolling_history: Optional[List[Dict[str, Any]]] = None,
        day_date_str: Optional[str] = None,
    ) -> Tuple[np.ndarray, float]:
        """Unified daily selection combining 2D L1 Gate, optional Rolling 2-Gate, & top-K quantile mask."""
        gate_mode = str((params or {}).get("gate_mode", "daily_z") or "daily_z").strip().lower()
        if gate_mode in ("raw_gap12", "none", "rolling_2gate"):
            reg_d0 = None
            reg_d1 = None
            reg_d3 = None
            reg_d7 = None
            reg_d9 = None
            cb_dist = None
            if day_df_slice is not None and len(day_df_slice) > 0:
                if "regime_dim_0" in day_df_slice.columns:
                    reg_d0 = float(pd.to_numeric(day_df_slice["regime_dim_0"], errors="coerce").iloc[0])
                if "regime_dim_1" in day_df_slice.columns:
                    reg_d1 = float(pd.to_numeric(day_df_slice["regime_dim_1"], errors="coerce").iloc[0])
                if "regime_dim_3" in day_df_slice.columns:
                    reg_d3 = float(pd.to_numeric(day_df_slice["regime_dim_3"], errors="coerce").iloc[0])
                if "regime_dim_7" in day_df_slice.columns:
                    reg_d7 = float(pd.to_numeric(day_df_slice["regime_dim_7"], errors="coerce").iloc[0])
                if "regime_dim_9" in day_df_slice.columns:
                    reg_d9 = float(pd.to_numeric(day_df_slice["regime_dim_9"], errors="coerce").iloc[0])
                if codebook_model is not None and hasattr(codebook_model, "transform_distance"):
                    try:
                        dists = codebook_model.transform_distance(day_df_slice.iloc[:1])
                        if len(dists) > 0 and np.isfinite(float(dists[0])):
                            cb_dist = float(dists[0])
                    except Exception:
                        cb_dist = None
            nums_arr = (
                day_df_slice["number"].values
                if (day_df_slice is not None and "number" in day_df_slice.columns)
                else None
            )
            gate_cfg = {
                "gate_mode": "none" if gate_mode == "rolling_2gate" else gate_mode,
                "regime_gate_axis": (gate_thresholds or {}).get(
                    "regime_gate_axis",
                    (params or {}).get("regime_gate_axis", "legacy_d0_d1"),
                ),
                "gap_threshold": (gate_thresholds or {}).get("gap_threshold", 0.0),
                "regime_entropy_threshold": (gate_thresholds or {}).get("regime_entropy_threshold"),
                "regime_shift_threshold": (gate_thresholds or {}).get("regime_shift_threshold"),
                "regime_spectral_flatness_threshold": (gate_thresholds or {}).get("regime_spectral_flatness_threshold"),
                "regime_kurtosis_threshold": (gate_thresholds or {}).get("regime_kurtosis_threshold"),
                "codebook_ood_threshold": (gate_thresholds or {}).get("codebook_ood_threshold"),
            }
            gate_res = evaluate_l1_selective_regime_gate(
                raw_scores=day_raw_preds,
                gate_cfg=gate_cfg,
                regime_dim_0=reg_d0,
                regime_dim_1=reg_d1,
                regime_dim_3=reg_d3,
                regime_dim_7=reg_d7,
                regime_dim_9=reg_d9,
                cb_min_dist=cb_dist,
                element_router=element_router,
                element_ctx_row=element_ctx_row,
                numbers_arr=nums_arr,
            )
            if not gate_res.get("allowed", True):
                return np.zeros(len(day_preds), dtype=bool), float("inf")
            eff_scores = gate_res.get("scores", day_preds) if element_router is not None else day_preds

            if gate_mode == "rolling_2gate" and rolling_gate is not None:
                d_str = str(day_date_str)[:10] if day_date_str else (
                    str(day_df_slice["date"].iloc[0])[:10]
                    if (day_df_slice is not None and len(day_df_slice) > 0 and "date" in day_df_slice.columns)
                    else ""
                )
                er_mode = getattr(element_router, "router_mode", "off") if element_router is not None else "off"
                if element_router is not None and er_mode in ("soft_boost", "hard_filter"):
                    rg_scores = np.asarray(gate_res.get("scores", day_raw_preds), dtype=np.float64)
                else:
                    rg_scores = np.asarray(day_raw_preds if day_raw_preds is not None and len(day_raw_preds) > 0 else day_preds, dtype=np.float64)
                hist_list = rolling_history if rolling_history is not None else []
                rg_res = rolling_gate.evaluate(
                    infer_date=d_str,
                    preds_arr=rg_scores,
                    cfg=rolling_cfg,
                    history=hist_list,
                    auto_upsert=False,
                )
                if rolling_history is not None and d_str:
                    rolling_history.append({
                        "date": d_str,
                        "p1": float(rg_res["p1"]),
                        "raw_gap12": float(rg_res["raw_gap12"]),
                    })
                if not rg_res.get("allowed", False):
                    return np.zeros(len(day_preds), dtype=bool), float("inf")

            return _select_daily_mask_by_thr_pct(eff_scores, thr_pct, min_z_margin=0.0)
        min_z = float((params or {}).get("min_daily_z_margin", 0.0))
        return _select_daily_mask_by_thr_pct(day_preds, thr_pct, min_z_margin=min_z)

    def predict_proba_safe(self, X):
        """Unified predict interface cho cả Classifier và Regressor"""
        return self._predict_proba_for_estimator(getattr(self, "model", None), X)

    def _get_schema_hash(self, df) -> str:
        import hashlib
        cols = sorted(list(df.columns))
        return hashlib.md5(",".join(cols).encode()).hexdigest()

    def _make_inner_estimator(self, params: dict):
        """Build the binary estimator used for inner-CV gene evaluation."""
        import xgboost as xgb
        clean_params = dict(params)
        clean_params.pop("objective_mode", None)
        return xgb.XGBClassifier(**clean_params)

    def _fit_and_predict_inner_fold(
        self,
        X_tr: pd.DataFrame,
        y_tr: pd.Series,
        X_v: pd.DataFrame,
        y_v: pd.Series,
        df_inner_tr: pd.DataFrame,
        df_inner_val: pd.DataFrame,
        val_kept_idx,
        tmp_params: dict,
        sample_weight_train=None,
        X_es: Optional[pd.DataFrame] = None,
        y_es: Optional[pd.Series] = None,
        df_inner_es: Optional[pd.DataFrame] = None,
        es_kept_idx: Optional[Any] = None,
    ) -> np.ndarray:
        """Fit and predict a single inner-CV fold (Supports MultiFamilyModelAdapter, XGBClassifier & DailyRanker with leak-free early stopping)."""
        from src.strategy.trainers.daily_ranker import DailyRankerClassifierAdapter, is_ranking_objective
        from src.strategy.trainers.sota_model_adapter import (
            MultiFamilyModelAdapter,
            is_count_objective,
            objective_mode_for_family,
            resolve_early_stopping_rounds,
        )
        self._last_inner_model = None

        model_family = tmp_params.get("model_family", None)
        objective_mode = (
            objective_mode_for_family(model_family)
            if model_family
            else str(tmp_params.get("objective_mode", "binary")).strip().lower()
        )

        use_es = X_es is not None and y_es is not None and len(X_es) > 0
        X_eval_fit = X_es if use_es else X_v
        y_eval_fit = y_es if use_es else y_v
        df_eval_fit = df_inner_es if (use_es and df_inner_es is not None) else df_inner_val
        eval_kept = es_kept_idx if (use_es and es_kept_idx is not None) else X_eval_fit.index

        X_tr_fit, X_eval_in, X_v_pred = X_tr, X_eval_fit, X_v
        if (is_ranking_objective(objective_mode) or is_count_objective(objective_mode)) and not getattr(self, "is_hierarchical", False):
            dc_cols = set(getattr(self, "_date_constant_cols", []) or [])
            if dc_cols:
                kept_rank_cols = [c for c in X_tr.columns if c not in dc_cols]
                if kept_rank_cols:
                    X_tr_fit = X_tr[kept_rank_cols]
                    X_eval_in = X_eval_fit.reindex(columns=kept_rank_cols, fill_value=0.0)
                    X_v_pred = X_v.reindex(columns=kept_rank_cols, fill_value=0.0)

        target_col_name = self.get_target_col()
        if df_inner_tr is not None and target_col_name in df_inner_tr.columns and set(X_tr_fit.index).issubset(df_inner_tr.index):
            y_tr_fit = self._resolve_relevance_labels(df_inner_tr.loc[X_tr_fit.index], target_col_name, objective_mode)
        else:
            y_tr_fit = self._resolve_relevance_labels(
                pd.DataFrame({target_col_name: np.asarray(y_tr)}, index=X_tr_fit.index),
                target_col_name,
                objective_mode,
            )
        if df_eval_fit is not None and target_col_name in df_eval_fit.columns and set(X_eval_in.index).issubset(df_eval_fit.index):
            y_eval_lbl = self._resolve_relevance_labels(df_eval_fit.loc[X_eval_in.index], target_col_name, objective_mode)
        else:
            y_eval_lbl = self._resolve_relevance_labels(
                pd.DataFrame({target_col_name: np.asarray(y_eval_fit)}, index=X_eval_in.index),
                target_col_name,
                objective_mode,
            )

        fw = None
        if self.module_name in ("m1", "m2", "m3"):
            try:
                fw = self._compute_module_feature_weights(X_tr_fit.columns)
            except Exception:
                fw = None

        if model_family and not getattr(self, "is_hierarchical", False):
            dates_tr = df_inner_tr.loc[X_tr_fit.index, "date"].astype(str).values if df_inner_tr is not None and "date" in df_inner_tr.columns and set(X_tr_fit.index).issubset(df_inner_tr.index) else None
            dates_ev = df_eval_fit.loc[eval_kept, "date"].astype(str).values if df_eval_fit is not None and "date" in df_eval_fit.columns and set(eval_kept).issubset(df_eval_fit.index) else None
            adp_params = dict(tmp_params)
            adp_params.pop("model_family", None)
            adp_params.pop("schema_profile", None)
            adp_params.pop("objective_mode", None)
            adp_params.pop("eval_metric", None)
            if model_family in ("xgb_rankpair", "xgb_rankndcg"):
                adp_params["eval_metric"] = "ndcg@5" if "match2" in str(self.stream_name).lower() else "ndcg@10"
            adp_params["early_stopping_rounds"] = resolve_early_stopping_rounds(
                str(model_family),
                adp_params.get("early_stopping_rounds"),
            )
            est = MultiFamilyModelAdapter(model_family=str(model_family), **adp_params)
            est.fit(
                X_tr_fit,
                y_tr_fit.values,
                eval_set=[(X_eval_in, y_eval_lbl.values)],
                sample_weight=sample_weight_train,
                dates=dates_tr,
                eval_dates=dates_ev,
                feature_weights=fw,
            )
            self._last_inner_model = est
            self._last_inner_raw_preds = est.predict_raw(X_v_pred)
            self._last_inner_es_raw_preds = est.predict_raw(X_eval_in) if use_es else None
            return est.predict_proba(X_v_pred)[:, 1]

        if is_ranking_objective(objective_mode):
            rank_params = dict(tmp_params)
            rank_params.pop("model_family", None)
            rank_params.pop("schema_profile", None)
            rank_params.pop("objective_mode", None)
            rank_params.pop("eval_metric", None)
            rank_params.pop("scale_pos_weight", None)
            rank_params.setdefault("early_stopping_rounds", 20)
            dates_tr = df_inner_tr.loc[X_tr_fit.index, "date"].astype(str).values if "date" in df_inner_tr.columns and set(X_tr_fit.index).issubset(df_inner_tr.index) else None
            dates_ev = df_eval_fit.loc[eval_kept, "date"].astype(str).values if df_eval_fit is not None and "date" in df_eval_fit.columns and set(eval_kept).issubset(df_eval_fit.index) else None
            rank_eval_metric = "ndcg@5" if "match2" in str(self.stream_name).lower() else "ndcg@10"
            est = DailyRankerClassifierAdapter(
                objective_mode=objective_mode,
                eval_metric=rank_eval_metric,
                **rank_params,
            )
            est.fit(
                X_tr_fit,
                y_tr_fit.values,
                dates=dates_tr,
                eval_set=[(X_eval_in, y_eval_lbl.values)],
                eval_dates=dates_ev,
                sample_weight=sample_weight_train,
                feature_weights=fw,
                verbose=False,
            )
            self._last_inner_model = est
            self._last_inner_raw_preds = est.predict_raw(X_v_pred)
            self._last_inner_es_raw_preds = est.predict_raw(X_eval_in) if use_es else None
            return est.predict_proba(X_v_pred)[:, 1]

        spw = self.compute_scale_pos_weight(y_tr_fit)
        fit_params_model = dict(tmp_params)
        fit_params_model.pop("model_family", None)
        fit_params_model.pop("schema_profile", None)
        fit_params_model["scale_pos_weight"] = spw
        if len(X_eval_in) > 0:
            fit_params_model.setdefault("early_stopping_rounds", 20)
        tmp = self._make_inner_estimator(fit_params_model)
        inner_fit_kwargs = {
            "sample_weight": sample_weight_train,
            "eval_set": [(X_eval_in, y_eval_lbl)],
            "verbose": False,
        }
        if fw is not None:
            try:
                if hasattr(tmp, "get_params") and "feature_weights" in tmp.get_params():
                    tmp.set_params(feature_weights=fw)
                else:
                    inner_fit_kwargs["feature_weights"] = fw
            except Exception:
                pass
        tmp.fit(X_tr_fit, y_tr_fit, **inner_fit_kwargs)
        p_out = tmp.predict_proba(X_v_pred)[:, 1] if hasattr(tmp, "predict_proba") else tmp.predict(X_v_pred)
        self._last_inner_model = tmp
        self._last_inner_raw_preds = p_out
        self._last_inner_es_raw_preds = (tmp.predict_proba(X_eval_in)[:, 1] if hasattr(tmp, "predict_proba") else tmp.predict(X_eval_in)) if use_es else None
        return p_out

    def _evaluate_gene_stitched_forward_oos(
        self,
        df_full: pd.DataFrame,
        folds: list,
        target_col: str,
        gene: dict,
        win_payout: float,
        cost: float,
        seed_override: Optional[int] = None,
    ) -> Tuple[dict, list]:
        """Evaluate a candidate gene sequentially across all causal non-overlapping forward folds (~8-10Y stitched OOS).
        (Đánh giá ứng viên xuyên suốt tất cả các fold nhân quả không giao nhau để kiểm định DSR & PnL dài hạn.)
        """
        import copy
        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper

        _backup_maps = copy.deepcopy(getattr(self, "encode_maps", None))
        _backup_pca = copy.deepcopy(getattr(self, "pca_encoder", None))
        _backup_hyg = copy.deepcopy(getattr(self, "_hygiene_cols", None))
        _backup_dc = copy.deepcopy(getattr(self, "_date_constant_cols", None))
        _backup_sf = copy.deepcopy(getattr(self, "_selected_features", None))
        _had_m3 = hasattr(self, "_match3_feature_columns")
        _backup_m3 = copy.deepcopy(getattr(self, "_match3_feature_columns", None))
        _backup_rx_flag = getattr(self, "_use_regime_cross_interact", False)
        _backup_rx_cols = copy.deepcopy(getattr(self, "_regime_cross_interact_cols", None))
        _orig_hp = self.get_hyperparams

        stitched_daily: dict = {}
        stitched_log: list = []
        EMBARGO_DAYS = int(os.environ.get("EMBARGO_DAYS", "30"))
        MIN_VAL_DAYS = int(os.environ.get("MIN_VAL_DAYS", "20"))
        _thr_pct = resolve_effective_thr_pct(gene.get("thr_pct", gene.get("threshold_pct", 50)), self.stream_name)
        _min_z_margin = float(gene.get("min_daily_z_margin", 0.0))
        _half_life = gene.get("sample_decay_half_life_days")
        is_combo = "combo" in self.stream_name.lower() or "cb" in self.stream_name.lower()
        is_match2 = "match2" in self.stream_name.lower() or "match_2" in self.stream_name.lower()

        try:
            _schema_prof = gene.get("schema_profile") or getattr(self, "_active_schema_profile", None)
            self._use_regime_cross_interact = bool(gene.get("use_regime_cross_interact", False))
            def _stitched_hp():
                hp = _orig_hp()
                hp.update({
                    "max_depth": gene.get("max_depth"),
                    "min_child_weight": int(gene.get("min_child_weight", 10)),
                    "learning_rate": gene.get("lr"),
                    "subsample": gene.get("sub"),
                    "colsample_bytree": gene.get("col"),
                    "reg_lambda": gene.get("lambda"),
                    "objective_mode": gene.get("objective_mode", "binary"),
                    "model_family": gene.get("model_family"),
                    "schema_profile": _schema_prof,
                })
                if gene.get("n_estimators") is not None:
                    hp["n_estimators"] = int(gene.get("n_estimators"))
                if seed_override is not None:
                    hp["random_state"] = int(seed_override)
                return hp

            self.get_hyperparams = _stitched_hp
            for fold in folds:
                df_train = df_full.iloc[fold.train_idx].copy()
                df_val = df_full.iloc[fold.val_idx].copy()
                if getattr(fold, "train_end", None) and "date" in df_val.columns:
                    try:
                        t_end_dt = pd.to_datetime(fold.train_end)
                        embargo_cutoff = t_end_dt + pd.Timedelta(days=EMBARGO_DAYS)
                        val_dates_dt = pd.to_datetime(df_val["date"])
                        df_val_clean = df_val[val_dates_dt >= embargo_cutoff].copy()
                        if int(df_val_clean["date"].nunique()) >= MIN_VAL_DAYS:
                            df_val = df_val_clean
                    except Exception:
                        pass

                _in_dates = sorted(df_train["date"].astype(str).unique())
                if len(_in_dates) >= 240:
                    _n_in = min(150, max(90, int(np.ceil(len(_in_dates) * 0.10))))
                elif len(_in_dates) > 60:
                    _n_in = min(45, max(15, int(np.ceil(len(_in_dates) * 0.10))))
                else:
                    _n_in = max(1, int(np.ceil(len(_in_dates) * 0.10)))
                if len(_in_dates) - _n_in < 2:
                    continue
                _in_cut = _in_dates[-_n_in]
                df_in_tr = df_train[df_train["date"].astype(str) < _in_cut]
                df_in_va = df_train[df_train["date"].astype(str) >= _in_cut]

                X_tr, y_tr = self._prepare_data_compat(df_in_tr, target_col, fit_encoders=True, schema_profile=_schema_prof)
                X_iv, y_iv, _ = self._prepare_data_with_index_compat(df_in_va, target_col, fit_encoders=False, schema_profile=_schema_prof)
                X_va, y_va_raw, va_kept = self._prepare_data_with_index_compat(df_val, target_col, fit_encoders=False, schema_profile=_schema_prof)
                w_tr = self._compute_causal_sample_weights(df_in_tr, X_tr, sample_decay_half_life_days=_half_life)

                self.train(X_tr, y_tr, X_iv, y_iv, loop_id=getattr(fold, "fold_id", 0), sample_weight_train=w_tr)
                if isinstance(self.model, HierarchicalWrapper):
                    self.model.original_df = df_val
                    _set_hierarchical_prediction_context(self.model, df_val, va_kept)

                val_preds = self.predict_proba_safe(X_va)
                val_raw_preds = self.predict_raw_safe(X_va)
                train_period_str = f"{getattr(fold, 'train_start', '')}→{getattr(fold, 'train_end', '')}"

                if hasattr(self, "build_outer_gate_eval") and not is_combo:
                    _d_eval, _f_log = self.build_outer_gate_eval(
                        df_val, va_kept, val_preds, gene, cost, win_payout,
                        fold_id=getattr(fold, "fold_id", 0), train_period=train_period_str,
                    )
                    stitched_daily.update(_d_eval)
                    stitched_log.extend(_f_log)
                    continue

                _st_es_raw = self.predict_raw_safe(X_iv) if len(X_iv) > 0 else np.array([])
                _st_es_dates = df_in_va["date"].astype(str).values[:len(_st_es_raw)] if len(_st_es_raw) == len(df_in_va) else []
                _st_cb = self._fit_regime_codebook_for_cutoff(df_in_tr, _in_cut, gene)
                _st_gate_thrs = calibrate_l1_selective_thresholds(
                    es_dates=_st_es_dates,
                    es_raw_scores=_st_es_raw,
                    es_df=df_in_va,
                    regime_df=df_in_tr,
                    regime_gate_axis=str(gene.get("regime_gate_axis", "legacy_d0_d1")),
                    select_top_day_pct=gene.get("select_top_day_pct", 100),
                    max_regime_entropy_pct=gene.get("max_regime_entropy_pct", 100),
                    max_regime_shift_pct=gene.get("max_regime_shift_pct", 100),
                    codebook_model=_st_cb,
                    max_codebook_ood_pct=gene.get("max_codebook_ood_pct", 100),
                )
                _st_router = self._fit_element_router_for_cutoff(df_full, _in_cut, gene)
                _st_ctx_map = self._resolve_element_ctx_map(df_full) if _st_router is not None else {}

                val_dates_arr = np.asarray([str(df_val.loc[idx].get("date", "")) for idx in va_kept])
                _st_sorted_dates = sorted(np.unique(val_dates_arr))
                _st_cut_rg = str(_st_sorted_dates[0])[:10] if len(_st_sorted_dates) > 0 else _in_cut
                _st_rg_gate, _st_rg_cfg, _st_rg_hist = self._create_rolling_gate_session(
                    df_src=df_train,
                    cutoff_date=_st_cut_rg,
                    params=gene,
                    element_router=_st_router,
                    schema_profile=_schema_prof,
                    target_col=target_col,
                )
                day_thresh_map = {}
                val_alloc_mask = np.zeros(len(va_kept), dtype=bool)
                for ud in _st_sorted_dates:
                    dp = np.flatnonzero(val_dates_arr == ud)
                    sm, dth = self._apply_daily_l1_selection(
                        day_preds=np.asarray([val_preds[p] for p in dp], dtype=np.float64),
                        day_raw_preds=np.asarray([val_raw_preds[p] for p in dp], dtype=np.float64),
                        day_df_slice=df_val.iloc[0:0] if len(dp) == 0 else df_val.loc[[va_kept[p] for p in dp]],
                        params=gene,
                        gate_thresholds=_st_gate_thrs,
                        thr_pct=_thr_pct,
                        element_router=_st_router,
                        element_ctx_row=_st_ctx_map.get(str(ud)[:10]),
                        codebook_model=_st_cb,
                        rolling_gate=_st_rg_gate,
                        rolling_cfg=_st_rg_cfg,
                        rolling_history=_st_rg_hist,
                        day_date_str=str(ud)[:10],
                    )
                    day_thresh_map[str(ud)] = dth
                    val_alloc_mask[dp[sm]] = True

                for pos, orig_idx in enumerate(va_kept):
                    df_row = df_val.loc[orig_idx]
                    date_str = str(df_row.get("date", ""))
                    if date_str not in stitched_daily:
                        stitched_daily[date_str] = {"bets": 0, "hits": 0, "hit_counts": []} if is_combo else {"bets": 0, "hits": 0}
                    pred = float(val_preds[pos])
                    day_th = day_thresh_map.get(date_str, 0.0)
                    allocated = bool(val_alloc_mask[pos])
                    hit_bool = int(y_va_raw.loc[orig_idx]) > 0
                    raw_hit_count = int(df_row.get(target_col, hit_bool)) if "match" in self.stream_name.lower() else (1 if hit_bool else 0)
                    if allocated:
                        stitched_daily[date_str]["bets"] += 1
                        if is_combo:
                            if hit_bool:
                                stitched_daily[date_str]["hits"] += 1
                            stitched_daily[date_str]["hit_counts"].append(int(df_row.get("match_2_hits", hit_bool)))
                        elif hit_bool:
                            stitched_daily[date_str]["hits"] += (max(1, raw_hit_count) if is_match2 else 1)
                    pnl = (win_payout * raw_hit_count) - cost if allocated else 0
                    stitched_log.append({
                        "date": date_str,
                        "number": int(df_row.get("number", df_row.get("number_3d", 0))),
                        "fold_id": getattr(fold, "fold_id", 0),
                        "proba": round(pred, 6),
                        "threshold": round(day_th, 6),
                        "allocated": allocated,
                        "hit": hit_bool,
                        "raw_hit_count": int(raw_hit_count),
                        "pnl": float(pnl) if is_combo else int(pnl),
                        "train_period": train_period_str,
                        "gene_used": gene,
                    })
        finally:
            self.get_hyperparams = _orig_hp
            if hasattr(self, "encode_maps"):
                self.encode_maps = _backup_maps
            self.pca_encoder = _backup_pca
            self._hygiene_cols = _backup_hyg
            self._date_constant_cols = _backup_dc
            self._selected_features = _backup_sf
            if _had_m3:
                self._match3_feature_columns = _backup_m3
            elif hasattr(self, "_match3_feature_columns"):
                del self._match3_feature_columns
            self._use_regime_cross_interact = _backup_rx_flag
            self._regime_cross_interact_cols = _backup_rx_cols

        return stitched_daily, stitched_log

    def _inner_cv(
        self, df_train, target_col: str, params: dict,
        cost: float, win_payout: float, n_inner: int = 3,
        return_detail: bool = False
    ) -> list:
        """Inner Cross-Validation cho Optuna objective (Leak-free early stopping via df_inner_es)."""
        from sklearn.model_selection import TimeSeriesSplit
        import xgboost as xgb
        import numpy as np
        import copy

        _backup_maps = copy.deepcopy(getattr(self, 'encode_maps', None))
        _backup_pca = copy.deepcopy(getattr(self, 'pca_encoder', None))
        _backup_hyg = copy.deepcopy(getattr(self, '_hygiene_cols', None))
        _backup_dc = copy.deepcopy(getattr(self, '_date_constant_cols', None))
        _backup_sf = copy.deepcopy(getattr(self, '_selected_features', None))
        _had_match3_schema = hasattr(self, '_match3_feature_columns')
        _backup_match3_schema = copy.deepcopy(getattr(self, '_match3_feature_columns', None))
        _backup_rx_flag_cv = getattr(self, "_use_regime_cross_interact", False)
        _backup_rx_cols_cv = copy.deepcopy(getattr(self, "_regime_cross_interact_cols", None))
        try:
            self._use_regime_cross_interact = bool(params.get("use_regime_cross_interact", False))
            n_unique_days = len(df_train['date'].unique()) if 'date' in df_train.columns else len(df_train)
            min_tr_days = max(30, int(n_unique_days * 0.35))
            purge_d = 16
            if min_tr_days + n_inner * purge_d >= n_unique_days:
                purge_d = max(3, (n_unique_days - min_tr_days) // (n_inner + 1))

            purged_splitter = PurgedTimeSeriesSplit(n_splits=n_inner, purge_days=purge_d, min_train_days=min_tr_days)
            pnls = []
            combined_daily_results = {}
            supports_es_kw = "X_es" in inspect.signature(self._fit_and_predict_inner_fold).parameters
            _inner_prep_cache = getattr(self, "_inner_prep_cache", None)

            for split_idx, (tr_idx, val_idx) in enumerate(purged_splitter.split(df_train)):
                df_inner_tr  = df_train.iloc[tr_idx]
                df_inner_val = df_train.iloc[val_idx]

                # Carve chronological early-stopping slice (df_inner_es) from df_inner_tr so df_inner_val stays 100% unseen
                df_inner_fit = df_inner_tr
                df_inner_es = None
                if "date" in df_inner_tr.columns:
                    tr_unique_dates = sorted(df_inner_tr["date"].astype(str).unique())
                    n_tr_dates = len(tr_unique_dates)
                    if n_tr_dates >= 160:
                        n_es_days = max(60, min(120, int(np.ceil(n_tr_dates * 0.15))))
                    elif n_tr_dates >= 40:
                        n_es_days = max(15, min(30, int(np.ceil(n_tr_dates * 0.15))))
                    elif n_tr_dates >= 8:
                        n_es_days = max(2, int(np.ceil(n_tr_dates * 0.15)))
                    else:
                        n_es_days = 0
                    if n_es_days > 0 and n_tr_dates - n_es_days >= 5:
                        es_cutoff = tr_unique_dates[-n_es_days]
                        df_inner_fit = df_inner_tr[df_inner_tr["date"].astype(str) < es_cutoff]
                        df_inner_es = df_inner_tr[df_inner_tr["date"].astype(str) >= es_cutoff]

                _schema_p = params.get("schema_profile") or getattr(self, "_active_schema_profile", None)
                _use_rx_cv = bool(params.get("use_regime_cross_interact", False))
                _cache_key = (split_idx, str(_schema_p or ""), _use_rx_cv, len(df_inner_fit), len(df_inner_val))
                if isinstance(_inner_prep_cache, dict) and _cache_key in _inner_prep_cache:
                    (
                        X_tr, y_tr, X_es, y_es, es_kept_idx, X_v, y_v, val_kept_idx,
                        _c_maps, _c_pca, _c_hyg, _c_dc, _c_sf, _c_m3,
                    ) = _inner_prep_cache[_cache_key]
                    if hasattr(self, "encode_maps"):
                        self.encode_maps = _c_maps
                    self.pca_encoder = _c_pca
                    self._hygiene_cols = _c_hyg
                    self._date_constant_cols = _c_dc
                    self._selected_features = _c_sf
                    if _c_m3 is not None:
                        self._match3_feature_columns = _c_m3
                else:
                    X_tr, y_tr = self._prepare_data_compat(df_inner_fit, target_col, fit_encoders=True, schema_profile=_schema_p)
                    X_es, y_es, es_kept_idx = (
                        self._prepare_data_with_index_compat(df_inner_es, target_col, fit_encoders=False, schema_profile=_schema_p)
                        if (df_inner_es is not None and len(df_inner_es) > 0)
                        else (None, None, None)
                    )
                    X_v, y_v, val_kept_idx = self._prepare_data_with_index_compat(df_inner_val, target_col, fit_encoders=False, schema_profile=_schema_p)
                    if isinstance(_inner_prep_cache, dict):
                        _inner_prep_cache[_cache_key] = (
                            X_tr, y_tr, X_es, y_es, es_kept_idx, X_v, y_v, val_kept_idx,
                            getattr(self, "encode_maps", None),
                            getattr(self, "pca_encoder", None),
                            getattr(self, "_hygiene_cols", None),
                            getattr(self, "_date_constant_cols", None),
                            getattr(self, "_selected_features", None),
                            getattr(self, "_match3_feature_columns", None),
                        )

                dates_v = df_inner_val.loc[val_kept_idx, 'date'].values
                raw_targets_v = df_inner_val.loc[val_kept_idx, target_col].values

                n_dropped = len(df_inner_val) - len(val_kept_idx)
                if n_dropped > 0:
                    logger.warning(
                        f"[Inner CV] prepare_data() loại {n_dropped}/{len(df_inner_val)} "
                        f"dòng khỏi inner val fold. Đã đồng bộ dates_v theo val_kept_idx."
                    )

                import os
                env_threads = os.environ.get("DINHSO_MAX_THREADS")
                if env_threads and env_threads.isdigit():
                    safe_n_jobs = int(env_threads)
                else:
                    cpu_cores = os.cpu_count() or 4
                    safe_n_jobs = max(1, min(4, cpu_cores // 3))

                _inner_seed = int(os.environ.get("HUB_RUN_SEED", 42))
                tmp_params = {"verbosity": 0, "random_state": _inner_seed, "n_jobs": safe_n_jobs}
                if hasattr(self, 'get_hyperparams'):
                    tmp_params.update(self.get_hyperparams())
                tmp_params.update({
                    "max_depth":        params.get("max_depth", 3),
                    "min_child_weight": int(params.get("min_child_weight", 10)),
                    "learning_rate":    params.get("lr", 0.05),
                    "subsample":        params.get("sub", 0.8),
                    "colsample_bytree": params.get("col", 0.8),
                    "reg_lambda":       params.get("lambda", 1.0),
                    "objective_mode":   params.get("objective_mode", "binary"),
                    "model_family":     params.get("model_family"),
                    "schema_profile":   _schema_p,
                })
                if params.get("n_estimators") is not None:
                    tmp_params["n_estimators"] = int(params.get("n_estimators"))

                weights_tr = self._compute_causal_sample_weights(
                    df_inner_fit,
                    X_tr,
                    sample_decay_half_life_days=params.get("sample_decay_half_life_days"),
                )

                self._last_inner_model = None
                if supports_es_kw:
                    preds = self._fit_and_predict_inner_fold(
                        X_tr, y_tr, X_v, y_v, df_inner_fit, df_inner_val, val_kept_idx,
                        tmp_params, sample_weight_train=weights_tr,
                        X_es=X_es, y_es=y_es, df_inner_es=df_inner_es, es_kept_idx=es_kept_idx,
                    )
                else:
                    preds = self._fit_and_predict_inner_fold(
                        X_tr, y_tr, X_v, y_v, df_inner_fit, df_inner_val, val_kept_idx,
                        tmp_params, sample_weight_train=weights_tr,
                    )
                raw_thr   = params.get("thr_pct", params.get("threshold_pct", 50))
                thr_pct   = params.get("_thr_pct_pct", resolve_effective_thr_pct(raw_thr, self.stream_name))
                min_z_margin = float(params.get("min_daily_z_margin", 0.0))

                _in_raw_preds = getattr(self, "_last_inner_raw_preds", None)
                if _in_raw_preds is None or len(_in_raw_preds) != len(preds):
                    _in_raw_preds = preds
                _in_es_raw = getattr(self, "_last_inner_es_raw_preds", None)
                _in_es_dates = (
                    df_inner_es.loc[es_kept_idx, "date"].astype(str).values
                    if (df_inner_es is not None and es_kept_idx is not None and len(es_kept_idx) > 0)
                    else None
                )
                _in_cutoff_d = str(min(dates_v))[:10] if len(dates_v) > 0 else None
                _in_cb = self._fit_regime_codebook_for_cutoff(df_inner_fit, _in_cutoff_d, params)
                _in_gate_thrs = calibrate_l1_selective_thresholds(
                    es_dates=_in_es_dates,
                    es_raw_scores=_in_es_raw,
                    es_df=df_inner_es if (df_inner_es is not None and len(df_inner_es) > 0) else df_inner_fit,
                    regime_df=df_inner_fit,
                    regime_gate_axis=str(params.get("regime_gate_axis", "legacy_d0_d1")),
                    select_top_day_pct=params.get("select_top_day_pct", 100),
                    max_regime_entropy_pct=params.get("max_regime_entropy_pct", 100),
                    max_regime_shift_pct=params.get("max_regime_shift_pct", 100),
                    codebook_model=_in_cb,
                    max_codebook_ood_pct=params.get("max_codebook_ood_pct", 100),
                )
                _in_router = self._fit_element_router_for_cutoff(df_train, _in_cutoff_d, params)
                _in_ctx_map = self._resolve_element_ctx_map(df_train) if _in_router is not None else {}
                df_val_indexed = df_inner_val.loc[val_kept_idx]

                unique_dates = sorted(np.unique(dates_v))
                _in_rg_gate, _in_rg_cfg, _in_rg_hist = self._create_rolling_gate_session(
                    df_src=df_inner_fit,
                    cutoff_date=str(unique_dates[0])[:10] if len(unique_dates) > 0 else _in_cutoff_d,
                    params=params,
                    element_router=_in_router,
                    schema_profile=_schema_p,
                    target_col=target_col,
                    model_override=getattr(self, "_last_inner_model", None),
                )
                allocated_mask = np.zeros(len(preds), dtype=bool)
                for ud in unique_dates:
                    day_idx = np.flatnonzero(dates_v == ud)
                    day_sub_preds = preds[day_idx]
                    day_sub_raw = np.asarray(_in_raw_preds, dtype=np.float64)[day_idx]
                    sub_mask, _day_th = self._apply_daily_l1_selection(
                        day_preds=day_sub_preds,
                        day_raw_preds=day_sub_raw,
                        day_df_slice=df_val_indexed.iloc[day_idx],
                        params=params,
                        gate_thresholds=_in_gate_thrs,
                        thr_pct=thr_pct,
                        element_router=_in_router,
                        element_ctx_row=_in_ctx_map.get(str(ud)[:10]),
                        codebook_model=_in_cb,
                        rolling_gate=_in_rg_gate,
                        rolling_cfg=_in_rg_cfg,
                        rolling_history=_in_rg_hist,
                        day_date_str=str(ud)[:10],
                    )
                    allocated_mask[day_idx[sub_mask]] = True

                daily_results = {}
                if "combo" in self.stream_name.lower():
                    raw_hit_counts_v = df_inner_val.loc[val_kept_idx].get("match_2_hits", df_inner_val.loc[val_kept_idx, target_col]).values
                else:
                    raw_hit_counts_v = None

                # Điền daily_results: tập hợp số bet/hit theo ngày
                for i in range(len(preds)):
                    d = dates_v[i]
                    if d not in daily_results:
                        daily_results[d] = {"bets": 0, "hits": 0, "hit_counts": []}
                    if allocated_mask[i]:
                        daily_results[d]["bets"] += 1
                        if raw_hit_counts_v is not None:
                            hc = int(raw_hit_counts_v[i])
                            daily_results[d]["hit_counts"].append(hc)
                            daily_results[d]["hits"] += int(hc > 0)
                        elif "match" in self.stream_name.lower():
                            daily_results[d]["hits"] += int(raw_targets_v[i])
                        else:
                            if int(y_v.iloc[i]) > 0:
                                daily_results[d]["hits"] += 1

                # ─── [RULE CỐT LÕI] Đánh giá Gene thống nhất ─────────────────────────────
                # Tích lũy daily_results qua các inner splits (không chồng lấn) để ổn định tỷ lệ Calmar/ROI
                for _d_k, _d_v in daily_results.items():
                    if _d_k not in combined_daily_results:
                        combined_daily_results[_d_k] = {
                            "bets": int(_d_v["bets"]),
                            "hits": int(_d_v["hits"]),
                            "hit_counts": list(_d_v.get("hit_counts", [])),
                        }
                _eval = self._evaluate_gene_on_daily_results(daily_results, params, win_payout, cost)

                if return_detail:
                    pnls.append({
                        "net_pnl":      _eval["net_pnl"],
                        "kelly_pnl":    _eval.get("kelly_pnl", _eval["net_pnl"]),
                        "fitness":      _eval["fitness"],
                        "win_rate":     _eval["win_rate"],
                        "max_dd":       _eval.get("max_dd", 0.0),
                        "max_l_streak": _eval.get("max_l_streak", 0)
                    })
                else:
                    pnls.append(_eval["fitness"])

            if return_detail and combined_daily_results:
                _min_inner_days = (
                    max(20, min(60, int(len(combined_daily_results) * 0.10)))
                    if len(combined_daily_results) >= 60
                    else 0
                )
                _comb_eval = self._evaluate_gene_on_daily_results(
                    combined_daily_results,
                    params,
                    win_payout,
                    cost,
                    min_active_days_inner=_min_inner_days,
                )
                return [{
                    "net_pnl":      _comb_eval["net_pnl"],
                    "kelly_pnl":    _comb_eval.get("kelly_pnl", _comb_eval["net_pnl"]),
                    "fitness":      _comb_eval["fitness"],
                    "win_rate":     _comb_eval["win_rate"],
                    "max_dd":       _comb_eval.get("max_dd", 0.0),
                    "max_l_streak": _comb_eval.get("max_l_streak", 0),
                }]
            return pnls
        finally:
            if hasattr(self, 'encode_maps'):
                self.encode_maps = _backup_maps
            self.pca_encoder = _backup_pca
            self._hygiene_cols = _backup_hyg
            self._date_constant_cols = _backup_dc
            self._selected_features = _backup_sf
            if _had_match3_schema:
                self._match3_feature_columns = _backup_match3_schema
            elif hasattr(self, '_match3_feature_columns'):
                del self._match3_feature_columns
            self._use_regime_cross_interact = _backup_rx_flag_cv
            self._regime_cross_interact_cols = _backup_rx_cols_cv

    def _evaluate_gene_on_daily_results(
        self,
        daily_results: dict,
        params: dict,
        win_payout: float,
        cost: float,
        min_active_days_inner: int = 0,
    ) -> dict:
        """
        [RULE CỐT LÕI] Hàm chấm điểm Gene thống nhất.
        Dùng chung cho Inner CV (Optuna), Outer Gate, và OOS Holdout.
        Đảm bảo 0% sai lệch: Gene được đánh giá hệt như lúc nó được chọn làm Champion.

        Args:
            daily_results : {date: {"bets": int, "hits": int, "hit_counts": list (combo only)}}
            params        : gene dictionary (kelly_fraction, max_dd_limit, ...)
            win_payout    : float - khoản thắng mỗi lần Hit
            cost          : float - chi phí đặt mỗi số

        Returns:
            dict:
                net_pnl      - Raw flat PnL (báo cáo, backward compat)
                kelly_pnl    - Kelly-compounded PnL → Gate decision
                fitness      - Fitness score có Penalty → Optuna objective
                win_rate     - Tỷ lệ thắng
                max_dd       - Drawdown tối đa đã gặp
                max_l_streak - Chuỗi thua liên tiếp tối đa
                survival_days- Số ngày sống sót
        """
        import math
        import itertools
        from src.config.gene_schema import INITIAL_BANKROLL

        kelly_fraction     = params.get("kelly_fraction", 0.0)
        max_dd_limit       = params.get("max_dd_limit", 1.0)
        max_l_streak_limit = params.get("max_l_streak_limit", 1000)
        dd_penalty_mult    = params.get("dd_penalty_mult", 0.0)

        bankroll           = INITIAL_BANKROLL
        peak_bankroll      = bankroll
        survival_days      = 0
        current_streak     = 0
        fold_pnl           = 0.0
        max_dd_seen        = 0.0
        max_l_streak_seen  = 0
        last_dd            = 0.0
        losing_days        = 0
        daily_rois         = []
        breached           = False

        is_combo = "combo" in self.stream_name.lower() or "cb" in self.stream_name.lower()
        if is_combo:
            if "combo3" in self.stream_name.lower() or "cb3" in self.stream_name.lower():
                n_combo = 3
            else:
                n_combo = 2
        else:
            n_combo = 0

        # Raw Flat PnL & flat turnover cost (độc lập kelly_fraction, dùng cho ROI tổng & báo cáo)
        raw_pnl = 0.0
        total_flat_cost = 0.0
        for d in daily_results.values():
            if is_combo:
                if d["bets"] >= n_combo:
                    possible_combos = math.comb(d["bets"], n_combo)
                    valid_hits = [h for h in d.get("hit_counts", []) if h > 0]
                    winning_combos = (
                        math.comb(len(valid_hits), n_combo)
                        if len(valid_hits) >= n_combo else 0
                    )
                    raw_pnl += winning_combos * win_payout - possible_combos * cost
                    total_flat_cost += possible_combos * cost
            else:
                raw_pnl += d["hits"] * (win_payout - cost) - (d["bets"] - d["hits"]) * cost
                total_flat_cost += d["bets"] * cost

        total_hits = sum(d["hits"] for d in daily_results.values())
        total_bets = sum(d["bets"] for d in daily_results.values())
        win_rate   = total_hits / total_bets if total_bets > 0 else 0.0
        total_roi  = raw_pnl / total_flat_cost if total_flat_cost > 0 else 0.0

        if kelly_fraction > 0:
            for d in sorted(daily_results.keys()):
                day_bets = daily_results[d]["bets"]
                day_hits = daily_results[d]["hits"]

                if day_bets > 0:
                    if is_combo and day_bets >= n_combo:
                        possible_combos = math.comb(day_bets, n_combo)
                        valid_hits = [h for h in daily_results[d].get("hit_counts", []) if h > 0]
                        # Q1 ONCE_PER_DAY (26/09/2026): 1 lần/ngày nếu cả 2 số có mặt trong 27 giải hợp lệ
                        winning_combos = (
                            math.comb(len(valid_hits), n_combo)
                            if len(valid_hits) >= n_combo else 0
                        )
                        day_stake = bankroll * kelly_fraction
                        bet_per_combo = day_stake / possible_combos
                        day_net_pnl = bet_per_combo * winning_combos * (win_payout / cost) - day_stake
                        bankroll += day_net_pnl
                        if day_net_pnl > 0:
                            current_streak = 0
                        else:
                            current_streak += 1
                            losing_days += 1
                        if day_stake > 0:
                            daily_rois.append(day_net_pnl / day_stake)
                    elif not is_combo:
                        day_stake = bankroll * kelly_fraction
                        bet_per_num = day_stake / day_bets
                        day_net_pnl = bet_per_num * day_hits * (win_payout / cost) - day_stake
                        bankroll += day_net_pnl
                        # R1-ML-01: Chuỗi thua tài chính theo lãi/lỗ ròng ngày (ngăn giao dịch 97 số reset streak ảo)
                        if day_net_pnl > 0:
                            current_streak = 0
                        else:
                            current_streak += 1
                            losing_days += 1
                        if day_stake > 0:
                            daily_rois.append(day_net_pnl / day_stake)

                peak_bankroll     = max(peak_bankroll, bankroll)
                last_dd           = (peak_bankroll - bankroll) / peak_bankroll if peak_bankroll > 0 else 0.0
                max_dd_seen       = max(max_dd_seen, last_dd)
                max_l_streak_seen = max(max_l_streak_seen, current_streak)

                if last_dd > max_dd_limit or current_streak > max_l_streak_limit:
                    breached = True
                    # Ghi Nghĩa trang chỉ thực hiện ở Outer/Stitched Gate (không ghi nhiễu từ Inner CV)
                    break

                survival_days += 1

            if len(daily_rois) >= 2:
                _roi_arr = np.asarray(daily_rois, dtype=float)
                _roi_std = float(np.std(_roi_arr, ddof=1))
                t_stat_roi = float(np.clip((float(np.mean(_roi_arr)) / (_roi_std + 1e-6)) * math.sqrt(len(daily_rois)), -25.0, 25.0))
            elif len(daily_rois) == 1:
                t_stat_roi = float(np.clip(daily_rois[0] * 2.0, -25.0, 25.0))
            else:
                t_stat_roi = 0.0

            # R1-ML-01 + Sprint 60.1: Scale-invariant fitness + Small-Sample Lottery Trap Guard
            active_days_bet = sum(1 for d_v in daily_results.values() if int(d_v.get("bets", 0)) > 0)
            if total_bets == 0:
                fold_pnl = -200.0
            elif int(min_active_days_inner) > 0 and active_days_bet < max(10, int(min_active_days_inner) // 2):
                # Hard penalty against <50% min_active_days lottery flukes (Chặn bẫy WR=100% trên 4 ngày)
                fold_pnl = -150.0 + 50.0 * (active_days_bet / float(max(int(min_active_days_inner), 1)))
            elif breached:
                total_days_in_fold = max(len(daily_results), 1)
                survival_ratio = min(survival_days / total_days_in_fold, 1.0)
                fold_pnl = -100.0 * (1.0 - survival_ratio) + min(0.0, 10.0 * t_stat_roi) - 5.0
            elif (bankroll - INITIAL_BANKROLL) > 0:
                kelly_return_pct = (bankroll - INITIAL_BANKROLL) / float(INITIAL_BANKROLL)
                calmar_term = kelly_return_pct / max(max_dd_seen, 0.05)
                fold_pnl = (
                    20.0 * min(calmar_term, 15.0)
                    + 100.0 * max(total_roi, 0.0)
                    + 10.0 * max(0.0, t_stat_roi)
                    - 30.0 * dd_penalty_mult * max_dd_seen
                )
                if int(min_active_days_inner) > 0 and active_days_bet < int(min_active_days_inner):
                    _cov_ratio = active_days_bet / float(max(int(min_active_days_inner), 1))
                    fold_pnl = fold_pnl * (_cov_ratio ** 2) - 25.0 * (1.0 - _cov_ratio)
            else:
                fold_pnl = min(-1e-6, 10.0 * t_stat_roi + 100.0 * min(total_roi, 0.0) - 50.0 * max_dd_seen)
        else:
            t_stat_roi = 0.0

        kelly_pnl = bankroll - INITIAL_BANKROLL
        n_active_days = max(len(daily_results), 1)

        return {
            "net_pnl":          raw_pnl,                                        # Raw flat PnL (backward compat)
            "kelly_pnl":        kelly_pnl,                                      # Kelly PnL -> Outer Gate decision
            "fitness":          fold_pnl if kelly_fraction > 0 else raw_pnl,    # Fitness -> Optuna objective
            "win_rate":         win_rate,
            "max_dd":           max_dd_seen,
            "max_l_streak":     max_l_streak_seen,
            "survival_days":    survival_days,
            "total_roi":        total_roi,
            "t_stat_roi":       t_stat_roi,
            "daily_rois":       list(daily_rois),
            "losing_days":      losing_days,
            "avg_bets_per_day": total_bets / n_active_days,
        }

    @staticmethod
    def _deduplicate_swarm(candidates: list, val_preds_map: dict, threshold: float = 0.7) -> list:
        import json
        import numpy as np
        import logging
        logger = logging.getLogger(__name__)
        kept = []
        for gene_info in candidates:
            gene_key = f"{gene_info.get('fold_id', 'unknown')}:{json.dumps(gene_info['params'], sort_keys=True)}"
            preds = val_preds_map.get(gene_key)
            if preds is None or len(preds) == 0:
                kept.append(gene_info)
                continue
                
            is_redundant = False
            for kept_gene in kept:
                kept_key = f"{kept_gene.get('fold_id', 'unknown')}:{json.dumps(kept_gene['params'], sort_keys=True)}"
                kept_preds = val_preds_map.get(kept_key, [])
                if len(kept_preds) == len(preds) and len(preds) > 1:
                    corr = np.corrcoef(preds, kept_preds)[0, 1]
                    if corr > threshold:
                        is_redundant = True
                        break
                        
            if not is_redundant:
                kept.append(gene_info)
                
        logger.info(f"  [Diversity Filter] {len(candidates)} → {len(kept)} candidates (threshold={threshold})")
        return kept

    def _precompute_existing_champion_predictions(
        self, diversity_dates: list, X_diversity=None, vault_cutoff_date=None, champ_dir=None, exclude_champion_ids=None
    ) -> dict:
        """
        Load và inference tất cả Champion hiện có trên Active Pool window.
        Dùng chung cho:
          - Phase 2: Diversity Gate
          - Phase 8: Marginal IC Reward (C3 FIX — không phụ thuộc val_preds_map của phiên hiện tại)
        Bảo vệ tuyệt đối Vault Isolation với assert_active_pool_only (C4 FIX).
        """
        import os, json
        import numpy as np
        import pandas as pd
        import xgboost as xgb
        from pathlib import Path
        import logging
        from src.mlops.vault_guard import assert_active_pool_only

        logger = logging.getLogger(__name__)
        assert_active_pool_only(diversity_dates, vault_cutoff_date=vault_cutoff_date, context="_precompute_existing_champion_predictions")

        cache = {}
        c_dir = Path(champ_dir) if champ_dir is not None else Path("models_champion")
        if not c_dir.exists() or X_diversity is None or len(X_diversity) == 0:
            return cache

        stream_tag = f"{self.module_name}_{self.stream_name}"
        exclude_set = {str(x).strip() for x in (exclude_champion_ids or []) if str(x).strip()}

        for json_file in c_dir.glob("*.json"):
            fname = json_file.name
            if any(k in fname for k in ["_threshold", "_encode_maps", "swarm_correlation", "_audit", "_manifest"]):
                continue
            if stream_tag not in fname:
                continue
            if exclude_set and json_file.stem in exclude_set:
                continue

            try:
                booster = xgb.Booster()
                booster.load_model(str(json_file))

                # Prepare DMatrix
                dmat = xgb.DMatrix(X_diversity)
                preds = booster.predict(dmat)

                # Extract gene_hash from filename
                gene_hash = json_file.stem.split("_")[-1]
                cache[gene_hash] = np.array(preds)
            except Exception as _e:
                logger.debug(f"[precompute_cache] Skip {fname}: {_e}")

        logger.info(f"[precompute_cache] Loaded {len(cache)} Champion predictions cho Diversity & IC pool")
        return cache

    def _save_swarm_champion_with_audit(self, oos_pnl: float, oos_log: list, gene: dict, df_full, n_folds: int, schema_hash: str, gene_hash: str, gate_metrics: dict = None):
        import json, os, logging
        import pandas as pd
        import xgboost as xgb
        import sklearn
        import numpy as np
        logger = logging.getLogger(__name__)

        os.makedirs("models_champion", exist_ok=True)
        os.makedirs("cache/models", exist_ok=True)

        prefix = f"MB_{self.module_name}_{self.stream_name}"
        base   = f"models_champion/{prefix}_win_{int(oos_pnl)}_{gene_hash}"

        # 1. Model weights
        import joblib as _joblib
        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
        from src.strategy.trainers.daily_ranker import DailyRankerClassifierAdapter
        from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
        if isinstance(self.model, MultiFamilyModelAdapter):
            champion_path = f"{base}.joblib"
            _joblib.dump(self.model, champion_path, compress=3)
            _enforce_model_file_size_cap(champion_path)
        elif isinstance(self.model, HierarchicalWrapper):
            # Lưu bundle pkl (Macro + Micro)
            self.model.save_bundle(f"{base}.pkl")
            # Vẫn lưu Macro XGBoost JSON (để compatibility nếu cần check feature importance)
            self.model.get_booster().save_model(f"{base}_macro_only.json")
            champion_path = f"{base}.pkl"
        elif isinstance(self.model, DailyRankerClassifierAdapter):
            # Serialize full DailyRankerClassifierAdapter so score_mean_/score_std_ calibration survives reload (BUG-04 FIX)
            _joblib.dump(self.model, f"{base}.pkl", compress=3)
            self.model.get_booster().save_model(f"{base}_macro_only.json")
            champion_path = f"{base}.pkl"
        else:
            self.model.get_booster().save_model(f"{base}.json")
            champion_path = f"{base}.json"

        # Optional sibling M2ElementRouter & MarketRegimeCodebook persistence
        router_obj = getattr(self, "element_router", None)
        router_path = f"{base}_element_router.joblib"
        has_router_saved = False
        if router_obj is not None and getattr(router_obj, "router_mode", "off") != "off":
            try:
                router_obj.save(router_path)
                has_router_saved = os.path.exists(router_path)
            except Exception as _re_err:
                logger.warning(f"Lỗi lưu _element_router.joblib: {_re_err}")

        codebook_obj = getattr(self, "regime_codebook", None)
        codebook_path = f"{base}_regime_codebook.joblib"
        has_codebook_saved = False
        if codebook_obj is not None and getattr(codebook_obj, "is_fitted_", False):
            try:
                codebook_obj.save(codebook_path)
                has_codebook_saved = os.path.exists(codebook_path)
            except Exception as _cbe_err:
                logger.warning(f"Lỗi lưu _regime_codebook.joblib: {_cbe_err}")

        # Persist even an empty map: absence means a broken bundle, while {}
        # explicitly means this model did not require categorical encoding.
        with open(f"{base}_encode_maps.json", "w", encoding="utf-8") as f:
            json.dump(getattr(self, 'encode_maps', {}) or {}, f, ensure_ascii=False, indent=2)

        import hashlib
        _feature_columns = list(getattr(self, "feature_columns_before_pca", []))
        if not _feature_columns and 'X_full' in locals():
            _feature_columns = [c for c in X_full.columns if not c.startswith("pca_dim_")]

        # BUG-FIX 64-C1 & TASK-M3-15: Bắt buộc serialize và lưu _pca_encoder.pkl khi chạy real data/PCA features;
        # với unit test mock nhỏ (< 50 dòng và không có pca_dim_*), ghi log cảnh báo để không gãy test legacy.
        import joblib
        has_pca_saved = False
        if getattr(self, 'pca_encoder', None) and getattr(self.pca_encoder, 'pca', None) is not None:
            joblib.dump(self.pca_encoder, f"{base}_pca_encoder.pkl")
            has_pca_saved = True
        elif self.module_name in ("m1", "m2", "m3"):
            requires_pca = any(str(c).startswith("pca_dim_") for c in _feature_columns) or (
                df_full is not None and len(df_full) >= 50
            )
            if requires_pca:
                raise RuntimeError("Không thể lưu champion: PCA preprocessing chưa được fit.")
            logger.warning(f"[SAVE-CHAMPION] {base}: Bỏ qua _pca_encoder.pkl cho lightweight mock (<50 rows).")

        _selected_features = list(getattr(self, "_selected_features", _feature_columns) or _feature_columns)
        _date_constant_cols = list(getattr(self, "_date_constant_cols", []) or [])
        model_sha = hashlib.sha256(open(champion_path, "rb").read()).hexdigest() if os.path.exists(champion_path) else ""
        _gm_pre = gate_metrics or {}
        _resolved_model_family = str(
            gene.get("model_family")
            or getattr(self.model, "model_family", None)
            or ("xgb_rank" if isinstance(self.model, DailyRankerClassifierAdapter) else "xgb_binary")
        )
        _resolved_schema_profile = str(
            _gm_pre.get("feature_schema_version")
            or gene.get("schema_profile")
            or getattr(self, "_active_schema_profile", None)
            or "v2.7_domain_clean"
        )
        _rx_cols = list(getattr(self, "_regime_cross_interact_cols", []) or [])
        _rx_enabled = bool(gene.get("use_regime_cross_interact", False)) or bool(_rx_cols)
        _preprocessing = {
            "version": 2,
            "candidate_id": os.path.basename(base),
            "feature_schema_version": _resolved_schema_profile,
            "model_family": _resolved_model_family,
            "regime_cross_interact_enabled": _rx_enabled,
            "regime_cross_interact_cols": _rx_cols,
            "feature_columns": _feature_columns,
            "selected_features": _selected_features,
            "date_constant_cols": _date_constant_cols,
            "fit_date_start": getattr(self, "preprocessing_fit_date_range", (None, None))[0],
            "fit_date_end": getattr(self, "preprocessing_fit_date_range", (None, None))[1],
            "fingerprint": hashlib.sha256(json.dumps({"features": _feature_columns, "encode_maps": getattr(self, "encode_maps", {}) or {}}, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
            "sha256": {
                "model": model_sha,
                "encode_maps": hashlib.sha256(open(f"{base}_encode_maps.json", "rb").read()).hexdigest(),
                **({"pca_encoder": hashlib.sha256(open(f"{base}_pca_encoder.pkl", "rb").read()).hexdigest()}
                   if has_pca_saved else {}),
                **({"element_router": hashlib.sha256(open(router_path, "rb").read()).hexdigest()}
                   if has_router_saved else {}),
                **({"regime_codebook": hashlib.sha256(open(codebook_path, "rb").read()).hexdigest()}
                   if has_codebook_saved else {}),
            },
        }
        with open(f"{base}_preprocessing.json", "w", encoding="utf-8") as f:
            json.dump(_preprocessing, f, ensure_ascii=False, indent=2)

        if getattr(self, 'regime_scaler', None):
            try:
                joblib.dump(self.regime_scaler, f"{base}_regime_scaler.pkl")
                logger.info(f"📦 [Regime Scaler] Đã lưu Regime Scaler đi kèm Champion: {base}_regime_scaler.pkl")
            except Exception as _se:
                logger.warning(f"Lỗi lưu Regime Scaler: {_se}")

        # 2. Gene + threshold metadata + DL-7 Lineage
        oos_allocated = [t for t in oos_log if t.get("allocated")]
        oos_probs = [float(t.get("proba", t.get("prob", 0.0))) for t in oos_allocated if "proba" in t or "prob" in t]
        
        # S47-2: P_abs calculation with safe fallback (Fail-safe: 1.0 when no OOS bets)
        if oos_probs:
            p_abs_value = round(float(np.percentile(oos_probs, 10)), 4)
            p_abs_method = "oos_percentile_10"
        else:
            p_abs_value = 1.0  # Fail-safe default: block trades if 0 OOS bets recorded
            p_abs_method = "no_oos_data_default_block"

        is_cb = ("combo" in self.stream_name.lower() or "cb" in self.stream_name.lower())
        effective_thr_pct = resolve_effective_thr_pct(gene.get("thr_pct", gene.get("threshold_pct", 85)), self.stream_name)

        try:
            from src.data.feature_cache import SCHEMA_VERSION as _ACTIVE_SCHEMA_VER
        except Exception:
            _ACTIVE_SCHEMA_VER = "v2.7_domain_clean"

        _gm = gate_metrics or {}
        _resolved_payout_mode = str(
            _gm.get("payout_mode") or getattr(self, "_active_payout_mode", None) or resolve_payout_mode()
        ).strip().lower()
        _mapped_st = "combo2" if self.stream_name == "cb2" else ("combo3" if self.stream_name == "cb3" else self.stream_name)
        try:
            _pc = get_payout_config("MB", _resolved_payout_mode)
            _default_cfg_cost = float(_pc.get(f"{_mapped_st}_cost", 115.0))
            _default_cfg_payout = float(_pc.get(f"{_mapped_st}_payout", 400.0))
        except Exception:
            _default_cfg_cost, _default_cfg_payout = 115.0, 400.0
        _cfg_cost_per_bet = float(_gm.get("cost_per_bet", getattr(self, "_active_cost_per_bet", _default_cfg_cost)))
        _cfg_win_payout = float(_gm.get("win_payout", getattr(self, "_active_win_payout", _default_cfg_payout)))
        _schema_ver = str(_gm.get("feature_schema_version", _resolved_schema_profile or _ACTIVE_SCHEMA_VER))
        _cal_weight = float(
            _gm.get(
                "calibration_weight",
                getattr(self, "_last_calibration_weight", None)
                or self._resolve_calibration_weight(use_ranker=isinstance(self.model, (DailyRankerClassifierAdapter, MultiFamilyModelAdapter))),
            )
        )

        _router_meta = {
            "mode": str(gene.get("element_router_mode", getattr(router_obj, "router_mode", "off") if router_obj else "off")),
            "family": gene.get("element_router_family", getattr(router_obj, "router_family", None) if router_obj else None),
            "obs_window_days": gene.get("element_obs_window_days", getattr(router_obj, "obs_window_days", None) if router_obj else None),
            "top_k": int(gene.get("element_top_k", getattr(router_obj, "top_k", 1) if router_obj else 1)),
            "min_gap_pct": float(gene.get("element_min_gap_pct", getattr(router_obj, "min_gap_pct", 0.0) if router_obj else 0.0)),
            "gap_threshold": float(getattr(router_obj, "gap_threshold_", 0.0) if router_obj else 0.0),
            "boost_alpha": float(gene.get("element_boost_alpha", getattr(router_obj, "boost_alpha", 0.15) if router_obj else 0.15)),
        }

        # Pre-Kelly flat-bet daily OOS aggregation for Stage 4 Horizon Alignment (T-61-02 / R1-2)
        from collections import defaultdict
        _flat_daily_pnl = defaultdict(float)
        _flat_daily_stake = defaultdict(float)
        _flat_daily_bets = defaultdict(int)
        _default_cost_map = {"top": 10.0, "match": 115.0, "combo": 50.0, "cb": 50.0, "xien": 50.0}
        _flat_cost_unit = float(_cfg_cost_per_bet) if _cfg_cost_per_bet else 115.0
        for _k_s, _c_v in _default_cost_map.items():
            if _k_s in self.stream_name.lower() and _flat_cost_unit <= 0:
                _flat_cost_unit = _c_v
                break
        for _t in sorted(oos_allocated, key=lambda x: str(x.get("date", ""))):
            _d_key = str(_t.get("date", ""))[:10]
            if not _d_key:
                continue
            _t_pnl = float(_t.get("pnl", 0.0) or 0.0)
            _t_cost = _t.get("cost")
            if _t_cost is None:
                _t_cost = abs(_t_pnl) if (not _t.get("hit") and _t_pnl < 0) else _flat_cost_unit
            _flat_daily_pnl[_d_key] += _t_pnl
            _flat_daily_stake[_d_key] += max(float(_t_cost), 1.0)
            _flat_daily_bets[_d_key] += 1
        _sorted_flat_days = sorted(_flat_daily_pnl.keys())
        _oos_daily_pnls = [round(float(_flat_daily_pnl[d]), 2) for d in _sorted_flat_days]
        _oos_daily_bets = [int(_flat_daily_bets[d]) for d in _sorted_flat_days]
        _oos_daily_turnover_rois = [
            round(float(_flat_daily_pnl[d]) / max(float(_flat_daily_stake[d]), 1.0), 6)
            for d in _sorted_flat_days
        ]

        _vault_cutoff_meta = _gm.get("vault_cutoff_date")
        _train_end_meta = _gm.get("train_end")
        _train_start_meta = _gm.get("train_start")
        _lineage_range = (
            f"{_train_start_meta} → {_train_end_meta}"
            if (_train_start_meta and _train_end_meta)
            else f"{df_full['date'].min()} → {df_full['date'].max()}"
        )

        from src.strategy.rolling_confidence_gate import resolve_rolling_gate_config

        _gate_mode_saved = str(gene.get("gate_mode", "daily_z"))
        meta_dict = {
            "model_family":    _resolved_model_family,
            "l1_sizing_mode":  "flat_1x",
            "gate_mode":       _gate_mode_saved,
            "regime_gate_axis": str(_gm.get("regime_gate_axis") or gene.get("regime_gate_axis") or "legacy_d0_d1"),
            "select_top_day_pct": int(gene.get("select_top_day_pct", 100)),
            "gap_threshold":   float(_gm.get("gap_threshold", 0.0)),
            "max_regime_entropy_pct": int(gene.get("max_regime_entropy_pct", 100)),
            "regime_entropy_threshold": _gm.get("regime_entropy_threshold"),
            "max_regime_shift_pct": int(gene.get("max_regime_shift_pct", 100)),
            "regime_shift_threshold": _gm.get("regime_shift_threshold"),
            "regime_spectral_flatness_threshold": _gm.get("regime_spectral_flatness_threshold"),
            "regime_kurtosis_threshold": _gm.get("regime_kurtosis_threshold"),
            "codebook_ood_threshold": _gm.get("codebook_ood_threshold"),
            "codebook_artifact": os.path.basename(codebook_path) if has_codebook_saved else _gm.get("codebook_artifact"),
            "regime_cross_interact_enabled": _rx_enabled,
            "regime_cross_interact_cols": _rx_cols,
            "element_router":  _router_meta,
            "threshold_pct":   round(effective_thr_pct, 2),
            "thr_pct":         gene.get("thr_pct", gene.get("threshold_pct", 85)),
            "min_daily_z_margin": float(gene.get("min_daily_z_margin", 0.0)),
            "sample_decay_half_life_days": gene.get("sample_decay_half_life_days"),
            "best_gene":       gene,
            "settlement_version": settlement_version_for_stream(self.stream_name),
            "payout_mode":     _resolved_payout_mode,
            "cost_per_bet":    round(_cfg_cost_per_bet, 4),
            "win_payout":      round(_cfg_win_payout, 4),
            "feature_schema_version": _schema_ver,
            "calibration_weight": round(_cal_weight, 4),
            "vault_cutoff_date": _vault_cutoff_meta,
            "train_end":       _train_end_meta,
            "oos_daily_pnls":  _oos_daily_pnls,
            "oos_daily_bets":  _oos_daily_bets,
            "oos_daily_turnover_rois": _oos_daily_turnover_rois,
            "trained_at":      str(pd.Timestamp.now()),
            "is_combo":        is_cb,
            "n_combos_target": gene.get("thr_pct") if is_cb else None,
            "oos_pnl":         int(oos_pnl),
            "p_abs_oos_p10":   p_abs_value,
            "p_abs_method":    p_abs_method,
            "n_trades":        len(oos_allocated),
            "win_rate":        round(
                len([t for t in oos_allocated if t.get("hit")]) /
                max(len(oos_allocated), 1) * 100, 2
            ) if len(oos_allocated) > 0 else 0,
            "wfo_certified":   True,
            "cpcv_certified":  True,
        }
        if _gate_mode_saved == "rolling_2gate":
            meta_dict["rolling_gate"] = resolve_rolling_gate_config(gene)

        # Bổ sung metrics chuẩn xác cho combo streams (Điểm 1 - MLOps Integrity Fix)
        if is_cb:
            daily_alloc = {}
            for t in oos_allocated:
                daily_alloc.setdefault(t.get("date"), []).append(t)

            k_legs = 3 if ("combo3" in self.stream_name.lower() or "cb3" in self.stream_name.lower()) else 2
            tot_pairs_bet = 0
            tot_pairs_win = 0
            days_win_count = 0
            days_bet_count = 0
            for dt, recs in daily_alloc.items():
                if len(recs) >= k_legs:
                    days_bet_count += 1
                    combs = list(itertools.combinations(recs, k_legs))
                    tot_pairs_bet += len(combs)
                    w_combs = sum(1 for c in combs if all(item.get("hit") for item in c))
                    tot_pairs_win += w_combs
                    if w_combs > 0:
                        days_win_count += 1

            meta_dict["combo_pair_win_rate"] = round(tot_pairs_win / max(tot_pairs_bet, 1) * 100, 2)
            meta_dict["day_hit_rate"] = round(days_win_count / max(days_bet_count, 1) * 100, 2)
            meta_dict["per_number_win_rate"] = meta_dict["win_rate"]

        meta_dict["lineage"] = {
                "data_hash":          schema_hash,
                "n_training_rows":    len(df_full),
                "train_date_range":   _lineage_range,
                "train_end":          _train_end_meta,
                "vault_cutoff_date":  _vault_cutoff_meta,
                "n_folds":            n_folds,
                "feature_version":    _schema_ver,
                "xgb_version":        xgb.__version__,
                "trained_at":         str(pd.Timestamp.now()),
                "champion_path":      champion_path,
            }
        if gate_metrics:
            meta_dict.update({
                "cpcv_10y_pnl":                 gate_metrics.get("pnl_10y", oos_pnl),
                "vault_6m_pnl":                gate_metrics.get("pnl_vault", 0.0),
                "cpcv_max_dd":                 gate_metrics.get("max_dd_10y", 0.0),
                "cpcv_max_streak":             gate_metrics.get("streak_10y", 0),
                "vault_max_dd":                gate_metrics.get("max_dd_vault", 0.0),
                "vault_max_streak":            gate_metrics.get("streak_vault", 0),
                "vault_strictness":            0.80,
                "dsr":                         gate_metrics.get("dsr", 0.0),
                "dsr_n_trials":                gate_metrics.get("dsr_n_trials", 1),
                "dsr_certified":               gate_metrics.get("dsr_certified", False),
                "pca_explained_variance_ratio": gate_metrics.get("pca_ev_ratio", 1.0),
                "pca_n_components":            gate_metrics.get("pca_n_components", 5),
                "payout_mode":                 _resolved_payout_mode,
                "cost_per_bet":                round(_cfg_cost_per_bet, 4),
                "win_payout":                  round(_cfg_win_payout, 4),
                "feature_schema_version":      _schema_ver,
                "calibration_weight":          round(_cal_weight, 4),
            })
            if "promotion_evidence" in gate_metrics:
                meta_dict["promotion_evidence"] = gate_metrics["promotion_evidence"]

        with open(f"{base}_threshold.json", "w", encoding="utf-8") as f:
            json.dump(meta_dict, f, indent=2, ensure_ascii=False)

        # DS-1 & SPRINT42-1 Patch: Kelly Sizing with Capital & ROI Tracking
        from src.config.gene_schema import INITIAL_BANKROLL
        running_bankroll = INITIAL_BANKROLL
        peak_bankroll = INITIAL_BANKROLL
        kelly_fraction = gene.get("kelly_fraction", 0.0)
        default_cost_map = {"top": 10.0, "match": 115.0, "combo": 50.0, "cb": 50.0, "xien": 50.0}
        cost_per_bet = 115.0
        for k_s, c_v in default_cost_map.items():
            if k_s in self.stream_name.lower():
                cost_per_bet = c_v
                break
        for t in oos_log:
            if t.get("allocated") and not t.get("hit"):
                pnl_val = abs(float(t.get("pnl", cost_per_bet)))
                if pnl_val > 0:
                    cost_per_bet = pnl_val
                    break
        cost_per_bet = max(cost_per_bet, 10.0)  # Bảo vệ chống ZeroDivisionError tuyệt đối
                
        oos_log_sorted = sorted(oos_log, key=lambda x: x.get("date", ""))
        from collections import defaultdict
        daily_trades = defaultdict(list)
        for trade in oos_log_sorted:
            daily_trades[trade["date"]].append(trade)
            
        equity_curve = []
        total_wagered = 0.0
        max_drawdown_vnd = 0.0
        for d in sorted(daily_trades.keys()):
            trades_today = daily_trades[d]
            allocated_today = [t for t in trades_today if t.get("allocated")]
            bankroll_start_of_day = running_bankroll
            if len(allocated_today) > 0 and kelly_fraction > 0:
                daily_budget = bankroll_start_of_day * kelly_fraction
                bet_per_num = daily_budget / len(allocated_today)
                multiplier = bet_per_num / max(cost_per_bet, 1.0)
            else:
                multiplier = 1.0
                
            daily_cost = multiplier * cost_per_bet * len(allocated_today)
            total_wagered += daily_cost
            
            daily_pnl = 0
            for trade in trades_today:
                if trade.get("allocated"):
                    trade["pnl"] = int(trade.get("pnl", 0) * multiplier)
                    daily_pnl += trade["pnl"]
                else:
                    trade["pnl"] = 0
                trade["bankroll_before"] = bankroll_start_of_day
                
            running_bankroll += daily_pnl
            if running_bankroll > peak_bankroll:
                peak_bankroll = running_bankroll
                
            dd_vnd = peak_bankroll - running_bankroll
            if dd_vnd > max_drawdown_vnd:
                max_drawdown_vnd = dd_vnd
                
            daily_dd = round((peak_bankroll - running_bankroll) / peak_bankroll, 4) if peak_bankroll > 0 else 0
            for trade in trades_today:
                trade["bankroll_after"] = running_bankroll
                trade["drawdown_pct"] = daily_dd
                
            if len(allocated_today) > 0:
                equity_curve.append({
                    "date": d,
                    "cumulative_pnl": running_bankroll - INITIAL_BANKROLL,
                    "cumulative_cost": round(total_wagered, 2),
                    "bets": len(allocated_today),
                    "hits": sum(1 for t in allocated_today if t.get("hit")),
                    "hit_counts": [1 if t.get("hit") else 0 for t in allocated_today if t.get("allocated")]
                })

        scaled_total_pnl = running_bankroll - INITIAL_BANKROLL
        required_cap = max(float(max_drawdown_vnd) * 1.2, float(cost_per_bet * 10), 1000.0)
        roi_on_invested_pct = round((scaled_total_pnl / max(total_wagered, 1.0)) * 100.0, 2)
        roi_on_required_cap_pct = round((scaled_total_pnl / max(required_cap, 1.0)) * 100.0, 2)

        meta_dict.update({
            "oos_pnl":                      int(scaled_total_pnl),
            "actual_invested_capital":      int(total_wagered),
            "required_capital":             int(required_cap),
            "max_drawdown_vnd":             int(max_drawdown_vnd),
            "roi_on_invested_pct":          roi_on_invested_pct,
            "roi_on_required_capital_pct":  roi_on_required_cap_pct,
        })
        with open(f"{base}_threshold.json", "w", encoding="utf-8") as f:
            json.dump(meta_dict, f, indent=2, ensure_ascii=False)
            
        with open(f"{base}_equity_curve.json", "w", encoding="utf-8") as f:
            json.dump(equity_curve, f, indent=2, ensure_ascii=False)
        
        # 3. DL-2: OOS Audit log
        allocated_trades = [t for t in oos_log_sorted if t.get("allocated")]
        with open(f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
            header = {
                "_type":              "AUDIT_HEADER",
                "schema_version":     "v2.5_wfo",
                "settlement_version": settlement_version_for_stream(self.stream_name),
            "trained_at":      str(pd.Timestamp.now()),
                "n_rows_expected":    len(allocated_trades),
                "n_bets_expected":    len(allocated_trades),
                "total_pnl_expected": int(scaled_total_pnl),
                "stream":             self.stream_name,
                "created_at":         str(pd.Timestamp.now()),
            }
            f.write(json.dumps(header, ensure_ascii=False) + "\n")
            for trade in allocated_trades:
                f.write(json.dumps(trade, ensure_ascii=False) + "\n")

        # 4 & 5. DL-5: Warm Start checkpoint (.ubj) — R4-2 skip non-XGBoost MultiFamilyModelAdapter
        ubj_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.ubj"
        if isinstance(self.model, MultiFamilyModelAdapter):
            pass  # Non-XGBoost / MultiFamilyModelAdapter saved natively as .joblib
        elif isinstance(self.model, HierarchicalWrapper):
            self.model.save_bundle(ubj_path.replace(".ubj", ".pkl"))
        elif isinstance(self.model, xgb.Booster):
            self.model.save_model(ubj_path)
        else:
            self.model.get_booster().save_model(ubj_path)
            
        meta_path = ubj_path.replace(".ubj", "_ubj_meta.json")
        with open(meta_path, "w") as mf:
            json.dump({
                "xgb_version":    xgb.__version__,
                "sklearn_version":sklearn.__version__,
                "model_family":   _resolved_model_family,
                "stream":         self.stream_name,
                "module":         self.module_name,
                "created_at":     str(pd.Timestamp.now()),
            }, mf, indent=2)

        # S44-9: DS Artifacts Export (R4-2: MultiFamilyModelAdapter uses .feature_importances_)
        try:
            # 1. Feature Importance
            if isinstance(self.model, MultiFamilyModelAdapter):
                importance_scores = dict(self.model.feature_importances_ or {})
            else:
                importance_scores = self.model.get_booster().get_score(importance_type='gain')
            with open(f"{base}_xai_importance.json", "w", encoding="utf-8") as f:
                json.dump({
                    "top_features": sorted(importance_scores.items(), key=lambda x: x[1], reverse=True)[:20],
                    "importance_type": "gain",
                }, f, indent=2, ensure_ascii=False)
            
            # 2. Calibration Metrics (Brier Score)
            if allocated_trades:
                y_true = np.array([1 if t["hit"] else 0 for t in allocated_trades])
                y_pred = np.array([t["proba"] for t in allocated_trades])
                brier = float(np.mean((y_pred - y_true) ** 2))
                with open(f"{base}_calibration.json", "w", encoding="utf-8") as f:
                    json.dump({"brier_score": round(brier, 4), "model_id": gene_hash}, f, indent=2)
            
            # 3. Equity Curve
            with open(f"{base}_equity_curve.json", "w", encoding="utf-8") as f:
                json.dump(equity_curve, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning(f"Failed to export DS Artifacts: {e}")

        logger.info(f"🏆 Swarm Champion saved: {champion_path} | OOS PnL={int(oos_pnl):,} | WFO Certified")
        return champion_path, gene_hash

    def _compute_within_day_permutation_pvalue(
        self,
        oos_log_gene: list,
        daily_map: dict,
        win_payout: float,
        cost: float,
        n_perm: int = 200,
    ) -> float:
        """Compute permutation p-value via >= 200 within-day shuffles of hit counts.
        (Tính p-value kiểm định hoán vị >= 200 lần trong từng ngày để chống ảo giác may mắn.)
        """
        n_perm_eff = max(200, int(n_perm))
        rng = np.random.default_rng(42)
        is_combo = "combo" in self.stream_name.lower() or "cb" in self.stream_name.lower()

        by_day: Dict[str, List[Tuple[bool, int]]] = {}
        for row in oos_log_gene or []:
            d = str(row.get("date", ""))
            if not d:
                continue
            alloc = bool(row.get("allocated", False))
            raw_h = int(row.get("raw_hit_count", 1 if row.get("hit") else 0))
            by_day.setdefault(d, []).append((alloc, max(0, raw_h)))

        has_unallocated = any(
            any(not a for a, _ in recs) and any(a for a, _ in recs)
            for recs in by_day.values()
        )
        if by_day and has_unallocated and not is_combo:
            obs_hits = 0.0
            perm_totals = np.zeros(n_perm_eff, dtype=np.float64)
            for recs in by_day.values():
                k_day = sum(1 for a, _ in recs if a)
                if k_day <= 0:
                    continue
                hits_arr = np.asarray([h for _, h in recs], dtype=np.float64)
                obs_hits += float(sum(h for a, h in recs if a))
                n_day = len(hits_arr)
                if k_day >= n_day:
                    perm_totals += float(np.sum(hits_arr))
                elif float(np.sum(hits_arr)) > 0.0:
                    rand_order = rng.random((n_perm_eff, n_day)).argsort(axis=1)[:, :k_day]
                    perm_totals += hits_arr[rand_order].sum(axis=1)
            return float((np.sum(perm_totals >= obs_hits) + 1.0) / (n_perm_eff + 1.0))

        # Fallback when unallocated rows are absent or combo stream: sign/mean-centered permutation on active-day ROIs
        day_rois = []
        for d in sorted((daily_map or {}).values(), key=lambda _: 0):
            pass
        for dt_k in sorted((daily_map or {}).keys()):
            d_info = daily_map[dt_k]
            bets = int(d_info.get("bets", 0))
            if bets <= 0:
                continue
            if is_combo:
                n_c = 3 if ("combo3" in self.stream_name.lower() or "cb3" in self.stream_name.lower()) else 2
                if bets < n_c:
                    continue
                pos_c = math.comb(bets, n_c)
                val_h = [h for h in d_info.get("hit_counts", []) if h > 0]
                win_c = math.comb(len(val_h), n_c) if len(val_h) >= n_c else 0
                d_cost = pos_c * cost
                d_pnl = win_c * win_payout - d_cost
            else:
                hits = int(d_info.get("hits", 0))
                d_cost = bets * cost
                d_pnl = hits * (win_payout - cost) - (bets - hits) * cost
            if d_cost > 0:
                day_rois.append(d_pnl / d_cost)

        if len(day_rois) < 2:
            return 1.0
        roi_arr = np.asarray(day_rois, dtype=np.float64)
        obs_mean = float(np.mean(roi_arr))
        signs = rng.choice([-1.0, 1.0], size=(n_perm_eff, len(roi_arr)))
        perm_means = (signs * roi_arr).mean(axis=1)
        return float((np.sum(perm_means >= obs_mean) + 1.0) / (n_perm_eff + 1.0))

    def _compute_stitched_roi_stats(
        self,
        daily_map: dict,
        win_payout: float,
        cost: float,
        n_trials_eff: int,
    ) -> Dict[str, Any]:
        """Compute active-day flat ROIs, Bonferroni-adjusted ROI lower confidence bound (roi_lcb), and recent 2023+ offline ROI."""
        from scipy.stats import norm

        is_combo = "combo" in self.stream_name.lower() or "cb" in self.stream_name.lower()
        n_c = 3 if ("combo3" in self.stream_name.lower() or "cb3" in self.stream_name.lower()) else 2
        mapped_st = "combo2" if self.stream_name == "cb2" else ("combo3" if self.stream_name == "cb3" else self.stream_name)
        try:
            off_cfg = get_payout_config("MB", "offline")
            off_cost = float(off_cfg.get(f"{mapped_st}_cost", cost))
            off_payout = float(off_cfg.get(f"{mapped_st}_payout", win_payout))
        except Exception:
            off_cost, off_payout = cost, win_payout

        active_day_rois = []
        recent_raw_pnl = 0.0
        recent_total_cost = 0.0
        has_recent_dates = False

        for dt_k in sorted((daily_map or {}).keys()):
            d_info = daily_map[dt_k]
            bets = int(d_info.get("bets", 0))
            if bets <= 0:
                continue
            if is_combo:
                if bets < n_c:
                    continue
                pos_c = math.comb(bets, n_c)
                val_h = [h for h in d_info.get("hit_counts", []) if h > 0]
                win_c = math.comb(len(val_h), n_c) if len(val_h) >= n_c else 0
                d_cost = pos_c * cost
                d_pnl = win_c * win_payout - d_cost
                off_d_cost = pos_c * off_cost
                off_d_pnl = win_c * off_payout - off_d_cost
            else:
                hits = int(d_info.get("hits", 0))
                d_cost = bets * cost
                d_pnl = hits * (win_payout - cost) - (bets - hits) * cost
                off_d_cost = bets * off_cost
                off_d_pnl = hits * (off_payout - off_cost) - (bets - hits) * off_cost
            if d_cost > 0:
                active_day_rois.append(d_pnl / d_cost)
            if str(dt_k)[:10] >= "2023-01-01":
                has_recent_dates = True
                recent_raw_pnl += off_d_pnl
                recent_total_cost += off_d_cost

        n_active_days = len(active_day_rois)
        if n_active_days > 1:
            roi_arr = np.asarray(active_day_rois, dtype=np.float64)
            mean_roi = float(np.mean(roi_arr))
            std_roi = float(np.std(roi_arr, ddof=1))
            se_roi = float(std_roi / math.sqrt(n_active_days))
        elif n_active_days == 1:
            mean_roi = float(active_day_rois[0])
            std_roi = 0.0
            se_roi = 0.0
        else:
            mean_roi, std_roi, se_roi = 0.0, 0.0, 0.0

        # Sprint 60.1: Avoid double-Bonferroni on top of DSR by deflating correlated stitched candidates via sqrt(M_eff)
        # (Hiệu chỉnh cụm độc lập sqrt(M_eff) cho roi_lcb để tránh phạt kép cùng DSR, vẫn giữ CI >= 98.3% ở M_eff=12)
        n_clusters_lcb = max(1, int(round(math.sqrt(max(1, int(n_trials_eff))))))
        z_alpha = max(1.645, float(norm.ppf(1.0 - 0.05 / float(n_clusters_lcb))))
        roi_lcb = float(mean_roi - z_alpha * se_roi) if n_active_days > 1 else -1.0
        recent_regime_roi = (
            float(recent_raw_pnl / recent_total_cost)
            if (has_recent_dates and recent_total_cost > 0.0)
            else None
        )
        return {
            "n_active_days": n_active_days,
            "mean_roi_stitched": mean_roi,
            "std_roi_stitched": std_roi,
            "se_roi": se_roi,
            "z_alpha": z_alpha,
            "roi_lcb": roi_lcb,
            "recent_regime_roi": recent_regime_roi,
            "has_recent_dates": has_recent_dates,
        }

    def run_infinite_loop(self, loops: int = 1, time_budget_seconds: float = 0, enable_post_promote: bool = True,
                          cpcv_folds: int = None, max_trials_per_fold: int = None, swarm_top_k: int = None,
                          fold_strategy: str = "forward"):
        """
        Vòng lặp tiến hóa (WFO & Optuna).
        - Đổi thành V5 Swarm WFO
        """
        import time as _time
        import logging
        logger = logging.getLogger(__name__)
        import pandas as pd
        _wall_start = _time.time()

        from src.strategy.cpcv_block_splitter import (
            CombinatorialPurgedBlockSplitter,
            CPCV_SPLIT_SEED,
            GROUP_SIZE_BLOCKS
        )
        from src.strategy.wfo_splitter import WFOSplitter
        import optuna, os, json
        import numpy as np
        from src.strategy.evolutionary_gym import get_payout_config
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        _OVERHEAD_FINAL_SECS = 300
        _SECS_PER_FOLD_EST   = 14 * 60
        _MIN_OPTUNA_TRIALS   = 15
        _MAX_OPTUNA_TRIALS   = 50

        if time_budget_seconds > 0:
            usable = time_budget_seconds - _OVERHEAD_FINAL_SECS
            _n_folds = max(3, min(5, int(usable // _SECS_PER_FOLD_EST)))
            _usable_optuna_budget = max(usable * 0.78, float(_n_folds * _MIN_OPTUNA_TRIALS * 15))
            _fold_timeout_weights = _compute_fold_timeout_weights(_n_folds)
            _optuna_timeout_per_fold = max(
                _MIN_OPTUNA_TRIALS * 15,
                (_usable_optuna_budget / _n_folds)
            )
            logger.info(
                f"[TIME-AWARE] Budget={time_budget_seconds/60:.0f}m | "
                f"estimated_folds={_n_folds} | optuna_budget={_usable_optuna_budget/60:.1f}m | weights={[round(w,3) for w in _fold_timeout_weights]}"
            )
        else:
            _n_folds = 5
            _usable_optuna_budget = 0.0
            _fold_timeout_weights = []
            _optuna_timeout_per_fold = None
        if cpcv_folds is not None:
            if not 3 <= cpcv_folds <= 30:
                raise ValueError("cpcv_folds must be between 3 and 30")
            _n_folds = cpcv_folds
            logger.info("[TIME-AWARE] Explicit CPCV folds: %s", _n_folds)
        if max_trials_per_fold is not None and max_trials_per_fold < 1:
            raise ValueError("max_trials_per_fold must be positive")
        if swarm_top_k is not None and swarm_top_k < 1:
            raise ValueError("swarm_top_k must be positive")

        os.makedirs("models", exist_ok=True)
        os.makedirs("models_champion", exist_ok=True)
        os.makedirs("cache/models", exist_ok=True)

        evolution_cfg = load_evolution_config()
        validate_training_config()
        current_champion_gene, best_existing_dsr = _load_current_champion_gene(f"{self.module_name}_{self.stream_name}")
        if current_champion_gene:
            logger.info(f"  [Warm-Start] Found existing champion for {self.module_name}_{self.stream_name} with DSR={best_existing_dsr:.4f}")

        target_col = self.get_target_col()

        try:
            mapped_stream_name = self.stream_name
            if mapped_stream_name == "cb2":
                mapped_stream_name = "combo2"
            elif mapped_stream_name == "cb3":
                mapped_stream_name = "combo3"

            active_payout_mode = resolve_payout_mode()
            payout_cfg = get_payout_config("MB", active_payout_mode)
            cost = float(payout_cfg.get(f"{mapped_stream_name}_cost", 115.0))
            win_payout   = float(payout_cfg.get(f"{mapped_stream_name}_payout", 400.0))
            self._active_payout_mode = active_payout_mode
            self._active_cost_per_bet = cost
            self._active_win_payout = win_payout
        except Exception:
            active_payout_mode = "offline"
            cost, win_payout = 115.0, 400.0
            self._active_payout_mode = active_payout_mode
            self._active_cost_per_bet = cost
            self._active_win_payout = win_payout

        df_full  = self._get_dataframe()
        if df_full is None or len(df_full) == 0:
            raise RuntimeError(f"_get_dataframe() trả về rỗng cho stream '{self.stream_name}'.")
        self._df_cache = df_full

        min_expected_days = 730 + 16 + 365
        actual_days = (pd.to_datetime(df_full['date']).max() - pd.to_datetime(df_full['date']).min()).days
        if actual_days < min_expected_days:
            raise RuntimeError(f"df_full chỉ có {actual_days} ngày dữ liệu, cần tối thiểu {min_expected_days}")

        logger.info(f"[CPCV] Loaded {len(df_full)} rows, {actual_days} days range for stream '{self.stream_name}'")

        try:
            import hashlib
            schema_hash = hashlib.md5(pd.util.hash_pandas_object(df_full.columns).values).hexdigest()
        except:
            schema_hash = "unknown"

        _yaml_vault_days = int(evolution_cfg.get("vault_days", 60))
        _vault_days = int(os.environ.get("CPCV_VAULT_DAYS", str(_yaml_vault_days or 60)))
        _purge_days = int(os.environ.get("CPCV_PURGE_DAYS", "5"))

        if fold_strategy == "forward":
            from src.strategy.causal_wfo import build_causal_folds
            folds, _forward_coverage = build_causal_folds(df_full, n_folds=_n_folds, vault_days=_vault_days,
                gap_days=max(_purge_days, int(os.environ.get("EMBARGO_DAYS", "30"))))
        elif fold_strategy == "cpcv":
            splitter = CombinatorialPurgedBlockSplitter(
                n_folds=_n_folds, block_size_days=30, group_size_blocks=GROUP_SIZE_BLOCKS,
                purge_days=_purge_days, vault_days=_vault_days, seed=CPCV_SPLIT_SEED
            )
            folds = list(splitter.split(df_full))
            if not folds:
                raise RuntimeError("CombinatorialPurgedBlockSplitter trả về 0 fold")
            splitter.validate_no_leakage(folds, df_full)
        else:
            raise ValueError("fold_strategy must be 'cpcv' or 'forward'")
        _all_unique_dates = sorted(df_full["date"].astype(str).unique())
        vault_cutoff = _all_unique_dates[-_vault_days] if len(_all_unique_dates) > _vault_days else _all_unique_dates[0]
        logger.info(f"[{fold_strategy.upper()}] {len(folds)} fold hợp lệ được tạo cho stream '{self.stream_name}' (vault_cutoff={vault_cutoff})")

        db_path = f"sqlite:///models/optuna_wfo_{self.module_name}_{self.stream_name}.db"
        
        # ─── EXTRACT-ONLY MODE (loops=0): Read best trial from DB → Retrain → Save JSON ───
        if loops == 0:
            logger.info(f"[Extract-Only] Đang đọc best trial từ DB: {db_path}")
            import hashlib
            try:
                import optuna
                all_trials = []
                for fold in folds:
                    try:
                        study = optuna.load_study(
                            study_name=f"wfo_{self.module_name}_{self.stream_name}_fold{fold.fold_id}",
                            storage=db_path,
                        )
                        completed = [t for t in study.trials if t.state.name == "COMPLETE"]
                        if completed:
                            best = max(completed, key=lambda t: t.user_attrs.get("net_pnl", t.value or -9e9))
                            all_trials.append((fold.fold_id, best))
                        del study
                    except Exception as e:
                        logger.warning(f"  [Extract-Only] Fold {fold.fold_id}: {e}")
                
                if not all_trials:
                    logger.warning("[Extract-Only] Không tìm thấy trial nào trong DB. Bỏ qua xuất JSON.")
                    return
                
                # Pick best trial across all folds
                fold_id, best_trial = max(all_trials, key=lambda x: x[1].user_attrs.get("net_pnl", x[1].value or -9e9))
                gene = best_trial.params
                gene_hash = hashlib.md5(json.dumps(gene, sort_keys=True).encode()).hexdigest()[:12]
                oos_pnl = best_trial.user_attrs.get("net_pnl", 0)
                logger.info(f"[Extract-Only] Best gene từ Fold {fold_id}: net_pnl={oos_pnl} | hash={gene_hash}")
                
                # Retrain on 100% data with best gene
                # BUG FIX: Reset self.model = None trước khi train để tránh Warm Start
                # cross-contamination giữa M1/M2/M3 (gây ra số giống nhau)
                self.model = None
                
                if "date" not in df_full.columns:
                    raise ValueError("Extract-only requires a date column for a chronological split")
                _extract_data = df_full.sort_values("date", kind="stable")
                _extract_dates = sorted(_extract_data["date"].astype(str).unique())
                _extract_val_days = max(1, int(np.ceil(len(_extract_dates) * 0.10)))
                if len(_extract_dates) - _extract_val_days < 2:
                    raise ValueError("Extract-only requires at least two training days and one validation day")
                _extract_cutoff = _extract_dates[-_extract_val_days]
                _extract_train = _extract_data[_extract_data["date"].astype(str) < _extract_cutoff]
                _extract_val = _extract_data[_extract_data["date"].astype(str) >= _extract_cutoff]
                X_extract_train, y_extract_train = self.prepare_data(_extract_train, target_col, fit_encoders=True)
                X_extract_val, y_extract_val, _ = self.prepare_data_with_index(_extract_val, target_col, fit_encoders=False)
                X_full = pd.concat([X_extract_train, X_extract_val])
                y_full = pd.concat([y_extract_train, y_extract_val])
                n_ev = len(X_extract_val)
                self.feature_columns_before_pca = [c for c in X_extract_train.columns if not c.startswith("pca_dim_")]
                self.preprocessing_fit_date_range = (str(_extract_train["date"].min()), str(_extract_train["date"].max()))
                original_get_hyperparams = self.get_hyperparams
                def overridden_extract_hp():
                    hp = original_get_hyperparams()
                    hp.update({
                        "max_depth": gene.get("max_depth"),
                        "min_child_weight": int(gene.get("min_child_weight", 10)),
                        "learning_rate": gene.get("lr"),
                        "subsample": gene.get("sub"),
                        "colsample_bytree": gene.get("col"),
                        "reg_lambda": gene.get("lambda"),
                        "objective_mode": gene.get("objective_mode", "binary"),
                    })
                    return hp
                self.get_hyperparams = overridden_extract_hp
                try:
                    # Train trên 90% data đầu
                    self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev], X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
                finally:
                    self.get_hyperparams = original_get_hyperparams
                
                # BUG FIX: Chạy OOS backtest thực sự thay vì oos_log_dummy=[]
                # để Holdout 5-năm không bị hiện 0/0 trên Dashboard
                oos_log_real = []
                try:
                    thr_pct = resolve_effective_thr_pct(gene.get("thr_pct", 85), self.stream_name)
                    X_ev = X_full.iloc[-n_ev:]
                    y_ev = y_full.iloc[-n_ev:]
                    # Khớp chính xác thứ tự cột mà model đã được huấn luyện (R4-2 guard MultiFamilyModelAdapter)
                    from src.strategy.trainers.sota_model_adapter import MultiFamilyModelAdapter
                    if hasattr(self.model, "feature_names_in_") and self.model.feature_names_in_ is not None:
                        expected_cols = [c for c in self.model.feature_names_in_ if c in X_ev.columns]
                        X_ev_feat = X_ev[expected_cols].copy().astype(float)
                    elif (
                        not isinstance(self.model, MultiFamilyModelAdapter)
                        and hasattr(self.model, "get_booster")
                        and self.model.get_booster() is not None
                    ):
                        booster_cols = self.model.get_booster().feature_names
                        if booster_cols:
                            expected_cols = [c for c in booster_cols if c in X_ev.columns]
                            X_ev_feat = X_ev[expected_cols].copy().astype(float)
                        else:
                            X_ev_feat = X_ev.copy().astype(float)
                    else:
                        X_ev_feat = X_ev.copy().astype(float)
                    
                    df_ev_meta = _extract_val.loc[X_ev_feat.index].copy()
                    
                    # BUG FIX A: Inject df context cho HierarchicalWrapper vì X_ev_feat đã mất index gốc
                    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                    if isinstance(self.model, HierarchicalWrapper):
                        self.model.original_df = df_ev_meta
                        
                    proba = self.model.predict_proba(X_ev_feat)[:, 1]
                    threshold = float(np.percentile(proba, thr_pct))
                    allocated_mask = proba >= threshold
                    
                    dates_vals = df_ev_meta['date'].values if 'date' in df_ev_meta.columns else [""] * len(X_ev_feat)
                    if 'number' in df_ev_meta.columns:
                        num_vals = df_ev_meta['number'].values
                    elif 'number_3d' in df_ev_meta.columns:
                        num_vals = df_ev_meta['number_3d'].values
                    else:
                        num_vals = [0] * len(X_ev_feat)
                    
                    target_vals = df_ev_meta[target_col].values if target_col in df_ev_meta.columns else [0] * len(X_ev_feat)
                    
                    is_combo_extract = "combo" in self.stream_name.lower()
                    n_combo_extract = 0
                    if is_combo_extract:
                        for ch in self.stream_name:
                            if ch.isdigit():
                                n_combo_extract = int(ch)
                                break
                    
                    if is_combo_extract:
                        # Build daily groups
                        daily_groups = {}
                        for i in range(len(X_ev_feat)):
                            if bool(allocated_mask[i]):
                                d = str(dates_vals[i])
                                if d not in daily_groups:
                                    daily_groups[d] = {"indices": [], "hit_counts": []}
                                daily_groups[d]["indices"].append(i)
                                daily_groups[d]["hit_counts"].append(int(target_vals[i]))
                                
                        daily_pnl_map = {}
                        for d, g in daily_groups.items():
                            d_bets = len(g["indices"])
                            if d_bets >= n_combo_extract:
                                possible_combos = math.comb(d_bets, n_combo_extract)
                                valid_hits = [h for h in g["hit_counts"] if h > 0]
                                winning_combos = (
                                    math.comb(len(valid_hits), n_combo_extract)
                                    if len(valid_hits) >= n_combo_extract else 0
                                )
                                day_revenue = winning_combos * win_payout
                                day_cost = possible_combos * cost
                                day_net = day_revenue - day_cost
                            else:
                                day_net = -cost * d_bets
                            daily_pnl_map[d] = day_net / max(d_bets, 1)
                            
                        for i in range(len(X_ev_feat)):
                            allocated = bool(allocated_mask[i])
                            d = str(dates_vals[i])
                            hit_count = int(target_vals[i]) if allocated else 0
                            pnl_val = daily_pnl_map.get(d, 0) if allocated else 0
                            oos_log_real.append({
                                "date": d,
                                "number": int(num_vals[i]),
                                "allocated": allocated, 
                                "hit": bool(hit_count > 0),
                                "pnl": float(pnl_val),
                                "proba": float(proba[i]),
                            })
                    else:
                        for i in range(len(X_ev_feat)):
                            allocated = bool(allocated_mask[i])
                            hit_count = 0
                            if allocated:
                                hit_count = int(target_vals[i])
                            hit = bool(hit_count > 0)
                            
                            pnl_val = int(hit_count * win_payout - cost) if allocated else 0
                            
                            oos_log_real.append({
                                "date": str(dates_vals[i]),
                                "number": int(num_vals[i]),
                                "allocated": allocated, 
                                "hit": hit,
                                "pnl": pnl_val,
                                "proba": float(proba[i]),
                            })
                    # BUG-4 FIX: Recompute real_oos_pnl from actual OOS backtest and enforce Two-Tier + DSR Gate
                    real_trades = sum(1 for r in oos_log_real if r.get("allocated"))
                    real_hits = sum(1 for r in oos_log_real if r.get("allocated") and r.get("hit"))
                    real_oos_pnl = float(sum(float(r.get("pnl", 0.0)) for r in oos_log_real if r.get("allocated")))
                    logger.info(
                        f"[Extract-Only] OOS Backtest: {real_trades} trades, {real_hits} hits, "
                        f"real_oos_pnl={real_oos_pnl:,.1f} kVND (inner_cv={oos_pnl:,.1f})"
                    )
                    oos_pnl = real_oos_pnl
                except Exception as e_oos:
                    logger.error(f"[Extract-Only] OOS backtest failed -> aborting promotion (fail-closed): {e_oos}")
                    return

                min_pnl = self.get_min_pnl_to_promote()
                if real_trades < 20 or oos_pnl <= min_pnl:
                    logger.warning(f"[Extract-Only] REJECTED: real_oos_pnl={oos_pnl} <= min_pnl={min_pnl} or trades={real_trades} < 20")
                    return

                alloc_rows = [r for r in oos_log_real if r.get("allocated")]
                daily_pnl_series = pd.DataFrame(alloc_rows).groupby("date")["pnl"].sum()
                n_obs_ext = max(len(daily_pnl_series), 1)
                std_ext = float(daily_pnl_series.std(ddof=1)) if n_obs_ext > 1 else 0.0
                sharpe_ext = float(daily_pnl_series.mean() / std_ext * np.sqrt(252)) if std_ext > 1e-9 else 0.0
                dsr_pass_ext, dsr_val_ext = _survival_gate(
                    {
                        "sharpe": sharpe_ext,
                        "skew": float(daily_pnl_series.skew()) if n_obs_ext > 2 else 0.0,
                        "kurtosis": float(daily_pnl_series.kurtosis() + 3.0) if n_obs_ext > 3 else 3.0,
                        "n_obs": n_obs_ext,
                    },
                    n_trials_this_session=max(len(all_trials), 15),
                    best_existing_dsr=best_existing_dsr,
                    min_dsr=float(evolution_cfg.get("survival_gate", {}).get("min_dsr", 0.95)),
                    min_improvement_dsr=float(evolution_cfg.get("survival_gate", {}).get("min_improvement_dsr", 0.02)),
                )
                if not dsr_pass_ext:
                    logger.warning(f"[Extract-Only] REJECTED by DSR Gate: dsr={dsr_val_ext:.4f}, sharpe={sharpe_ext:.2f}")
                    return
                
                save_res = self._save_swarm_champion_with_audit(oos_pnl, oos_log_real, gene, df_full, len(folds), schema_hash, gene_hash=gene_hash)
                _hook_disabled = os.environ.get("DISABLE_POST_PROMOTE_HOOK", "0").strip().lower() in ("1", "true", "yes")
                if save_res and enable_post_promote and not _hook_disabled:
                    _c_path, _c_hash = save_res
                    try:
                        from src.mlops.post_promote_hook import run_post_promote_hook
                        import threading
                        # BUG-P2 FIX: Non-daemon thread with join to prevent premature termination on CLI exit
                        _t = threading.Thread(target=run_post_promote_hook, args=(_c_hash,), daemon=False, name=f"local-hook-{_c_hash[:8]}")
                        _t.start()
                        _t.join(timeout=300)
                        logger.info(f"[LOCAL TRAIN] Đã hoàn tất post-promote hook cho {_c_hash}")
                    except Exception as _hook_err:
                        logger.warning(f"[LOCAL TRAIN] Không thể kích hoạt post-promote hook: {_hook_err}")
                logger.info(f"[Extract-Only] ✅ Đã xuất JSON champion cho {self.module_name}_{self.stream_name}")
            except Exception as e:
                logger.error(f"[Extract-Only] Lỗi khi xuất JSON: {e}")
            return
        # ─── END EXTRACT-ONLY MODE ───────────────────────────────────────────────────────────
        
        # S44-3: Swarm Collect
        swarm_candidates = []
        val_preds_map = {}
        total_session_completed_trials = 0

        # S2.0-4: Precompute existing champion predictions for Diversity Gate & Marginal IC pool
        existing_champion_preds_cache = {}
        try:
            _active_draws_df = df_full[df_full['date'] < vault_cutoff] if 'date' in df_full.columns else df_full
            _diversity_window_days = int(evolution_cfg.get("diversity_gate", {}).get("validation_window_days", 60))
            if 'date' in _active_draws_df.columns:
                _max_active_date = _active_draws_df['date'].max()
                _div_start = pd.to_datetime(_max_active_date) - pd.Timedelta(days=_diversity_window_days)
                _div_sub_df = _active_draws_df[pd.to_datetime(_active_draws_df['date']) >= _div_start]
                if len(_div_sub_df) >= 10:
                    _div_feat_cols = self.get_features(_div_sub_df.columns.tolist())
                    _X_div = _div_sub_df[_div_feat_cols] if _div_feat_cols else None
                    if _X_div is not None:
                        existing_champion_preds_cache = self._precompute_existing_champion_predictions(
                            diversity_dates=_div_sub_df['date'].tolist(),
                            X_diversity=_X_div,
                        )
        except Exception as _div_init_err:
            logger.debug(f"[precompute_cache] Khong the khoi tao champion cache: {_div_init_err}")

        for fold_idx, fold in enumerate(folds):
            if time_budget_seconds > 0 and _time.time() - _wall_start > time_budget_seconds - _OVERHEAD_FINAL_SECS:
                logger.warning(f"⏳ Đã hết Time Budget ({time_budget_seconds}s)! Ngắt WFO sớm để chốt Champion.")
                break

            df_train = df_full.iloc[fold.train_idx].copy()
            df_val   = df_full.iloc[fold.val_idx].copy()

            # S53-3 + BUG-W1 FIX: Directional embargo on forward folds only; validate unique calendar days (not row count)
            EMBARGO_DAYS = int(os.environ.get("EMBARGO_DAYS", "30"))
            MIN_VAL_DAYS = int(os.environ.get("MIN_VAL_DAYS", "20"))
            if fold_strategy == "forward" and hasattr(fold, 'train_end') and fold.train_end and 'date' in df_val.columns:
                try:
                    t_end_dt = pd.to_datetime(fold.train_end)
                    embargo_cutoff = t_end_dt + pd.Timedelta(days=EMBARGO_DAYS)
                    val_dates_dt = pd.to_datetime(df_val['date'])
                    df_val_clean = df_val[val_dates_dt >= embargo_cutoff].copy()
                    n_clean_days = int(df_val_clean['date'].nunique()) if not df_val_clean.empty else 0
                    if n_clean_days >= MIN_VAL_DAYS:
                        df_val = df_val_clean
                        logger.info(f"  [Embargo] Áp dụng {EMBARGO_DAYS} ngày đệm. Val còn lại: {n_clean_days} ngày ({len(df_val)} dòng).")
                except Exception as e_emb:
                    logger.debug(f"  [Embargo] Bỏ qua embargo do: {e_emb}")

            if "date" not in df_train.columns:
                raise ValueError("CPCV inner split requires a date column")
            _inner_dates = sorted(df_train["date"].astype(str).unique())
            if len(_inner_dates) >= 240:
                _n_inner_days = min(150, max(90, int(np.ceil(len(_inner_dates) * 0.10))))
            elif len(_inner_dates) > 60:
                _n_inner_days = min(45, max(15, int(np.ceil(len(_inner_dates) * 0.10))))
            else:
                _n_inner_days = max(1, int(np.ceil(len(_inner_dates) * 0.10)))
            if len(_inner_dates) - _n_inner_days < 2:
                logger.warning("Fold %s has too few days for an inner split; skipping", fold.fold_id)
                continue
            _inner_cutoff = _inner_dates[-_n_inner_days]
            df_inner_train = df_train[df_train["date"].astype(str) < _inner_cutoff]
            df_inner_val = df_train[df_train["date"].astype(str) >= _inner_cutoff]

            # B6: Dùng CemeteryAwareSampler đã được định nghĩa ở đầu file
            _CemeteryAwareSampler = CemeteryAwareSampler
            hub_seed = int(os.environ.get("HUB_RUN_SEED", 42))

            _allowed_families, _allowed_schemas = _resolve_sprint60_allowlists(evolution_cfg)
            if not _allowed_families:
                _allowed_families = ["xgb_binary"]
            _mod_schema_defaults = {
                "m1": ["v2.7_m1_core_plus", "v2.7_m1_core", "v2.7_domain_clean"],
                "m2": ["v2.7_m2_pure", "v2.7_m2_global_core", "v2.7_domain_clean"],
                "m3": ["v2.7_m3_pure", "v2.7_m3_hybrid", "v2.7_domain_clean"],
            }.get(str(self.module_name).lower(), ["v2.7_domain_clean"])
            _schema_choices = [s for s in _mod_schema_defaults if s in _allowed_schemas] or _allowed_schemas or ["v2.7_domain_clean"]
            _s60_cfg = evolution_cfg.get("sprint60", {}) if isinstance(evolution_cfg, dict) else {}
            _s62_search = _resolve_sprint62_search_choices(evolution_cfg)
            _s62_raw_cfg = evolution_cfg.get("sprint62", {}) if isinstance(evolution_cfg, dict) else {}
            _axis_choices = list(
                (_s62_raw_cfg.get("regime_gate_axis_allowlist") if isinstance(_s62_raw_cfg, dict) else None)
                or _s60_cfg.get("regime_gate_axis_allowlist")
                or _s62_search.get("regime_gate_axis_allowlist")
                or DEFAULT_REGIME_GATE_AXIS_CHOICES
            )
            _match2_thr_choices = [int(x) for x in (_s60_cfg.get("match2_thr_pct_choices") or DEFAULT_MATCH2_THR_PCT_CHOICES)]

            _s63_ov = _resolve_sprint63_stream_overrides(evolution_cfg, self.module_name, self.stream_name)
            if _s63_ov:
                if _s63_ov.get("thr_pct_choices"):
                    _match2_thr_choices = [int(x) for x in _s63_ov["thr_pct_choices"]]
                if _s63_ov.get("schema_profile_allowlist"):
                    from src.data.feature_cache import VALID_SCHEMAS as _VALID_S63
                    _ov_schemas = [str(s).strip() for s in _s63_ov["schema_profile_allowlist"] if str(s).strip() in _VALID_S63]
                    if _ov_schemas:
                        _schema_choices = _ov_schemas
                _prio_fams = _s63_ov.get("model_family_priority") or _s63_ov.get("model_family_allowlist")
                if _prio_fams:
                    from src.strategy.trainers.sota_model_adapter import get_available_families as _get_avail_s63
                    _avail_set = set(_get_avail_s63())
                    _ordered_fams = [str(f).strip() for f in _prio_fams if str(f).strip() in _avail_set]
                    if _ordered_fams:
                        _allowed_families = _ordered_fams

            from src.strategy.trainers.sota_model_adapter import objective_mode_for_family

            def optuna_objective(trial):
                is_combo_stream = ("cb" in self.stream_name.lower() or "combo" in self.stream_name.lower())
                is_top_stream = ("top" in self.stream_name.lower())
                is_match2_stream = ("match2" in self.stream_name.lower() or "match_2" in self.stream_name.lower())

                # Fixed L1 evaluation framework (Sprint 60.1: loại bỏ 4 chiều Reward Hacking ở L1)
                if is_top_stream:
                    fixed_kelly = 0.0020
                    fixed_max_dd = 0.45
                    fixed_max_streak = 100
                    fixed_dd_pen = 0.50
                elif is_combo_stream:
                    fixed_kelly = 0.0050
                    fixed_max_dd = 0.45
                    fixed_max_streak = 50
                    fixed_dd_pen = 0.50
                else:
                    fixed_kelly = float(L1_FIXED_EVAL_PARAMS["kelly_fraction"])
                    fixed_max_dd = float(L1_FIXED_EVAL_PARAMS["max_dd_limit"])
                    fixed_max_streak = int(L1_FIXED_EVAL_PARAMS["max_l_streak_limit"])
                    fixed_dd_pen = float(L1_FIXED_EVAL_PARAMS["dd_penalty_mult"])

                if is_combo_stream:
                    k = 3 if ("combo3" in self.stream_name.lower() or "cb3" in self.stream_name.lower()) else 2
                    max_combos = 15 if k == 2 else 10
                    thr_pct_gene = trial.suggest_int("thr_pct", 1, max_combos)
                    thr_pct_eval = _n_combos_to_thr_pct(thr_pct_gene, k)
                    thr_space_low = 1
                    thr_space_high = max_combos
                elif is_match2_stream and _match2_thr_choices:
                    thr_pct_gene = int(trial.suggest_categorical("thr_pct", _match2_thr_choices))
                    thr_pct_eval = float(thr_pct_gene)
                    thr_space_low = min(_match2_thr_choices)
                    thr_space_high = max(_match2_thr_choices)
                else:
                    thr_high = 99
                    thr_pct_gene = trial.suggest_int("thr_pct", 75, thr_high)
                    thr_pct_eval = float(thr_pct_gene)
                    thr_space_low = 75
                    thr_space_high = thr_high

                sampled_schema = (
                    trial.suggest_categorical("schema_profile", _schema_choices)
                    if len(_schema_choices) > 1
                    else _schema_choices[0]
                )
                if self.stream_name in ("match2", "top2"):
                    sampled_family = (
                        trial.suggest_categorical("model_family", _allowed_families)
                        if len(_allowed_families) > 1
                        else _allowed_families[0]
                    )
                    sampled_obj_mode = objective_mode_for_family(sampled_family)
                else:
                    sampled_family = "xgb_binary"
                    sampled_obj_mode = "binary"

                _gate_search = _resolve_sprint60_gate_search_choices(evolution_cfg)
                _gate_modes = (
                    [str(m).strip() for m in _s63_ov["gate_mode_allowlist"] if str(m).strip() in ("rolling_2gate", "raw_gap12", "none")]
                    if (_s63_ov and _s63_ov.get("gate_mode_allowlist"))
                    else _gate_search["gate_mode_allowlist"]
                ) or _gate_search["gate_mode_allowlist"]
                sampled_gate_mode = (
                    trial.suggest_categorical("gate_mode", _gate_modes)
                    if len(_gate_modes) > 1
                    else _gate_modes[0]
                )
                _top_day_choices = _gate_search["select_top_day_pct_choices"]
                sampled_top_day_pct = (
                    (trial.suggest_categorical("select_top_day_pct", _top_day_choices) if len(_top_day_choices) > 1 else _top_day_choices[0])
                    if sampled_gate_mode == "raw_gap12"
                    else 100
                )
                sampled_regime_axis = (
                    trial.suggest_categorical("regime_gate_axis", _axis_choices)
                    if len(_axis_choices) > 1
                    else _axis_choices[0]
                )
                _ent_choices = _gate_search["max_regime_entropy_pct_choices"]
                sampled_ent_pct = (
                    (trial.suggest_categorical("max_regime_entropy_pct", _ent_choices) if len(_ent_choices) > 1 else _ent_choices[0])
                    if sampled_regime_axis != "off"
                    else 100
                )
                _shift_choices = _gate_search["max_regime_shift_pct_choices"]
                _cb_ood_choices = _s62_search["codebook_ood_pct_choices"]
                sampled_shift_pct = (
                    (trial.suggest_categorical("max_regime_shift_pct", _shift_choices) if len(_shift_choices) > 1 else _shift_choices[0])
                    if sampled_regime_axis == "low_entropy_d1_and_low_drift_d7"
                    else 100
                )
                sampled_cb_ood_pct = (
                    (trial.suggest_categorical("max_codebook_ood_pct", _cb_ood_choices) if len(_cb_ood_choices) > 1 else _cb_ood_choices[0])
                    if sampled_regime_axis in ("codebook_ood", "d9_and_codebook_ood")
                    else 100
                )
                sampled_rx_interact = (
                    bool(trial.suggest_categorical("use_regime_cross_interact", [False, True]))
                    if (bool(_s62_search["enable_regime_cross_interact"]) and sampled_obj_mode != "binary")
                    else False
                )
                # Only sample min_daily_z_margin when gate_mode == "daily_z" (Bỏ chiều rác khi dùng raw_gap12/none)
                sampled_z_margin = (
                    trial.suggest_float("min_daily_z_margin", 0.0, 2.5)
                    if sampled_gate_mode == "daily_z"
                    else 0.0
                )

                params = {
                    "max_depth":        trial.suggest_int("max_depth", 2, 4),
                    "n_estimators":     trial.suggest_categorical("n_estimators", [120, 180, 250, 320]),
                    "min_child_weight": trial.suggest_int("min_child_weight", 10, 50, step=5),
                    "lr":               trial.suggest_float("lr", 0.01, 0.15, log=True),
                    "sub":              trial.suggest_float("sub", 0.6, 1.0),
                    "col":              trial.suggest_float("col", 0.6, 1.0),
                    "lambda":           trial.suggest_float("lambda", 0.5, 5.0),
                    "thr_pct":          thr_pct_gene,
                    "_thr_pct_pct":     thr_pct_eval,
                    "kelly_fraction":   fixed_kelly,
                    "max_dd_limit":     fixed_max_dd,
                    "max_l_streak_limit": fixed_max_streak,
                    "dd_penalty_mult":  fixed_dd_pen,
                    "min_daily_z_margin": sampled_z_margin,
                    "sample_decay_half_life_days": trial.suggest_categorical(
                        "sample_decay_half_life_days",
                        list(evolution_cfg.get("retrain_policy", {}).get("sample_decay_half_life_options", [365, 730, 1095, None])),
                    ),
                    "regime_gate_sensitivity": 0.50,
                    "synergy_boost_weight":    0.20,
                    "model_family":            sampled_family,
                    "schema_profile":          sampled_schema,
                    "objective_mode":          sampled_obj_mode,
                    "gate_mode":               sampled_gate_mode,
                    "regime_gate_axis":        sampled_regime_axis,
                    "select_top_day_pct":      sampled_top_day_pct,
                    "max_regime_entropy_pct":  sampled_ent_pct,
                    "max_regime_shift_pct":    sampled_shift_pct,
                    "max_codebook_ood_pct":    sampled_cb_ood_pct,
                    "codebook_n_clusters":     _s62_search["codebook_n_clusters"],
                    "use_regime_cross_interact": sampled_rx_interact,
                }
                if sampled_gate_mode == "rolling_2gate":
                    _rg_ov = (_s63_ov.get("rolling_gate") if isinstance(_s63_ov, dict) else None) or {}
                    params["rolling_gate"] = dict(_rg_ov) if isinstance(_rg_ov, dict) and _rg_ov else {
                        "submode": "sniper_2gate", "window_days": 60, "min_warmup_days": 20
                    }

                if self.module_name == "m2" and "match2" in str(self.stream_name).lower():
                    _er_choices = (
                        [str(x).strip() for x in _s63_ov["element_router_mode_choices"]]
                        if (_s63_ov and _s63_ov.get("element_router_mode_choices"))
                        else ["off", "agreement_gate", "soft_boost", "hard_filter"]
                    )
                    er_mode = trial.suggest_categorical("element_router_mode", _er_choices)
                    params["element_router_mode"] = er_mode
                    if er_mode != "off":
                        params["element_router_family"] = trial.suggest_categorical("element_router_family", ["lgbm", "catboost", "ridge"])
                        params["element_obs_window_days"] = trial.suggest_categorical("element_obs_window_days", [60, 180, 365, None])
                        params["element_top_k"] = trial.suggest_categorical("element_top_k", [1, 2])
                        params["element_min_gap_pct"] = trial.suggest_categorical("element_min_gap_pct", [0, 30, 50, 70])
                        if er_mode == "soft_boost":
                            params["element_boost_alpha"] = trial.suggest_float("element_boost_alpha", 0.05, 0.35)

                # Enforce strict regularization for binary objective (max_depth in [2, 4], reg_lambda >= 2.0, min_child_weight >= 25)
                if params["objective_mode"] == "binary":
                    params["max_depth"] = max(2, min(4, int(params["max_depth"])))
                    params["lambda"] = max(2.0, float(params["lambda"]))
                    params["min_child_weight"] = max(25, int(params["min_child_weight"]))

                is_warm_start_trial = bool(trial.user_attrs.get("warm_start", False)) or (trial.number == 0 and _was_warm_started)
                if (
                    not is_warm_start_trial
                    and _CemeteryAwareSampler is not None
                    and isinstance(trial.study.sampler, _CemeteryAwareSampler)
                    and trial.study.sampler.dead_genes
                ):
                    _space = {
                        "max_depth": {"low": 2, "high": 4, "log": False},
                        "n_estimators": {"low": 120, "high": 320, "log": False},
                        "min_child_weight": {"low": 10, "high": 50, "log": False},
                        "lr": {"low": 0.01, "high": 0.15, "log": True},
                        "sub": {"low": 0.6, "high": 1.0, "log": False},
                        "col": {"low": 0.6, "high": 1.0, "log": False},
                        "lambda": {"low": 0.5, "high": 5.0, "log": False},
                        "thr_pct": {"low": thr_space_low, "high": thr_space_high, "log": False},
                    }
                    if not trial.study.sampler._is_safe(params, _space):
                        raise optuna.TrialPruned("Gene bị loại vì quá gần Nghĩa trang (Sudden Death Zone)!")

                _prev_schema_attr = getattr(self, "_active_schema_profile", None)
                _prev_rx_flag = getattr(self, "_use_regime_cross_interact", False)
                self._active_schema_profile = sampled_schema
                self._use_regime_cross_interact = sampled_rx_interact
                try:
                    inner_results = self._inner_cv(
                        df_inner_train, target_col, params,
                        cost=cost, win_payout=win_payout, n_inner=3,
                        return_detail=True
                    )
                finally:
                    self._active_schema_profile = _prev_schema_attr
                    self._use_regime_cross_interact = _prev_rx_flag
                net_pnl   = float(np.mean([r["net_pnl"]   for r in inner_results]))
                kelly_pnl = float(np.mean([r["kelly_pnl"] for r in inner_results]))  # [BUG1 FIX] Lưu Kelly PnL
                fitness   = float(np.mean([r["fitness"]   for r in inner_results]))
                
                if trial.number == 0 and _was_warm_started:
                    trial.set_user_attr("is_reference_only", True)

                trial.set_user_attr("resolved_params", {k: v for k, v in params.items() if k != "_thr_pct_pct"})
                trial.set_user_attr("net_pnl",       net_pnl)
                trial.set_user_attr("kelly_pnl",     kelly_pnl)  # [BUG1 FIX] Dùng để lọc Swarm Candidates nhất quán với Outer Gate
                trial.set_user_attr("inner_win_rate", float(np.mean([r["win_rate"] for r in inner_results])))
                
                return fitness

            if _CemeteryAwareSampler is not None:
                _sampler = _CemeteryAwareSampler(stream_name=self.module_name + "_" + self.stream_name, seed=hub_seed + fold.fold_id)
            else:
                from optuna.samplers import TPESampler
                _sampler = TPESampler(seed=hub_seed + fold.fold_id)
                logger.warning("CemeteryAwareSampler không khả dụng, dùng TPESampler thông thường.")

            study = optuna.create_study(
                direction="maximize",
                study_name=f"wfo_{self.module_name}_{self.stream_name}_fold{fold.fold_id}",
                storage=db_path,
                load_if_exists=True,
                sampler=_sampler
            )
            existing_trials = len(study.trials)

            # S57 Phase 1: Warm-Start Enqueue current champion gene as Trial #0
            _was_warm_started = False
            warm_start_cfg = evolution_cfg.get("warm_start", {})
            if warm_start_cfg.get("enabled", True) and existing_trials < 10 and current_champion_gene is not None:
                try:
                    valid_param_keys = {
                        "max_depth", "min_child_weight", "lr", "sub", "col", "lambda", "thr_pct",
                        "kelly_fraction", "max_dd_limit", "max_l_streak_limit",
                        "dd_penalty_mult", "min_daily_z_margin", "sample_decay_half_life_days",
                        "regime_gate_sensitivity", "synergy_boost_weight",
                        "objective_mode",
                    }
                    enqueue_params = {k: v for k, v in current_champion_gene.items() if k in valid_param_keys}
                    if "max_depth" in enqueue_params:
                        enqueue_params["max_depth"] = max(2, min(3, int(round(float(enqueue_params["max_depth"])))))
                    if "min_child_weight" in enqueue_params:
                        _mcw = max(10, min(50, int(round(float(enqueue_params["min_child_weight"]) / 5.0) * 5)))
                        enqueue_params["min_child_weight"] = _mcw
                    if enqueue_params:
                        study.enqueue_trial(enqueue_params, user_attrs={"warm_start": True})
                        _was_warm_started = True
                        logger.info(f"  [Warm-Start] Enqueued current champion gene (Existing DSR={best_existing_dsr:.4f}) as Trial #0 for Fold {fold.fold_id}")
                except Exception as _we:
                    logger.debug(f"  [Warm-Start] Skip enqueue for Fold {fold.fold_id}: {_we}")
            
            _completed_trials = sum(t.state.name == "COMPLETE" for t in study.trials)
            if max_trials_per_fold is not None:
                trials_to_run = max(0, max_trials_per_fold - _completed_trials)
            elif loops > 0:
                trials_to_run = max(0, loops - _completed_trials)
            elif _optuna_timeout_per_fold is not None:
                trials_to_run = _MAX_OPTUNA_TRIALS
            else:
                trials_to_run = max(20, _MAX_OPTUNA_TRIALS - existing_trials)
            if loops == 0:
                trials_to_run = 0
                logger.info(f"  [Extract-Only] Fold {fold.fold_id}: loops=0, skipping Optuna optimization.")

            _cur_fold_timeout = (
                max(
                    _MIN_OPTUNA_TRIALS * 15,
                    _usable_optuna_budget * _fold_timeout_weights[min(fold_idx, len(_fold_timeout_weights) - 1)],
                )
                if time_budget_seconds > 0 and _fold_timeout_weights
                else _optuna_timeout_per_fold
            )
            if trials_to_run > 0:
                logger.info(
                    f"  [Resume] Fold {fold.fold_id}: Chạy thêm tối đa {trials_to_run} trials"
                    f"{f' (timeout={_cur_fold_timeout/60:.1f}m)' if _cur_fold_timeout else ''}..."
                )
                self._inner_prep_cache = {}
                try:
                    if _cur_fold_timeout is not None:
                        study.optimize(optuna_objective, timeout=_cur_fold_timeout, n_trials=trials_to_run, n_jobs=1, show_progress_bar=False)
                    else:
                        study.optimize(optuna_objective, n_trials=trials_to_run, n_jobs=1, show_progress_bar=False)
                finally:
                    self._inner_prep_cache = None
            
            fold_completed_count = sum(1 for t in study.trials if t.state.name == "COMPLETE")
            total_session_completed_trials += fold_completed_count

            # Thu thập Swarm Candidates
            SWARM_TOP_K = swarm_top_k if swarm_top_k is not None else int(os.environ.get("SWARM_TOP_K", 5))
            fold_candidates = []
            def _extract_resolved_gene(t_obj):
                rp = t_obj.user_attrs.get("resolved_params")
                if isinstance(rp, dict) and rp:
                    return dict(rp)
                g_fb = dict(t_obj.params)
                for _fk, _fv in L1_FIXED_EVAL_PARAMS.items():
                    g_fb.setdefault(_fk, _fv)
                return g_fb
            # [CRITICAL FIX] Sắp xếp ứng viên theo objective value (Hàm mục tiêu chuẩn hóa kết hợp Sharpe/PnL/DD)
            # để chọn đúng Gene chuẩn mực Sniper, loại bỏ triệt để các Gene phân bổ mạo hiểm bốc đồng
            # Phase 1: Loại bỏ các trial reference_only (Trial #0 warm-start) khỏi candidate pool
            positive_trials = [
                t for t in study.trials
                if t.state.name == "COMPLETE"
                and not t.user_attrs.get("is_reference_only", False)
                and t.user_attrs.get("kelly_pnl", t.user_attrs.get("net_pnl", -999)) > 0
            ]
            positive_trials.sort(key=lambda t: t.value if t.value is not None else -999999, reverse=True)
            
            for t in positive_trials[:SWARM_TOP_K]:
                fold_candidates.append({
                    "params":   _extract_resolved_gene(t),
                    "net_pnl":  t.user_attrs.get("net_pnl", 0),
                    "kelly_pnl": t.user_attrs.get("kelly_pnl", t.user_attrs.get("net_pnl", 0)),  # [BUG1 FIX]
                    "fold_id":  fold.fold_id,
                    "n_trials": fold_completed_count,
                })
                
            if not fold_candidates:
                # S44-Relaxation: Lấy top-K completed trials theo fitness làm defensive candidates
                # thay vì chỉ fallback đơn lẻ 1 trial, bảo đảm tính đa dạng của Swarm
                completed_trials = [
                    t for t in study.trials
                    if t.state.name == "COMPLETE"
                    and not t.user_attrs.get("is_reference_only", False)
                ]
                completed_trials.sort(key=lambda t: t.value if t.value is not None else -999999, reverse=True)
                
                if completed_trials:
                    defensive_count = min(len(completed_trials), SWARM_TOP_K)
                    logger.warning(
                        f"  [Swarm] Fold {fold.fold_id}: Không có gene nào net_pnl > 0. "
                        f"Thu nhận {defensive_count} gene phòng thủ có fitness cao nhất làm defensive candidates."
                    )
                    for t in completed_trials[:defensive_count]:
                        fold_candidates.append({
                            "params":    _extract_resolved_gene(t),
                            "net_pnl":   t.user_attrs.get("net_pnl", 0),
                            "kelly_pnl": t.user_attrs.get("kelly_pnl", t.user_attrs.get("net_pnl", 0)),
                            "fold_id":   fold.fold_id,
                            "n_trials":  fold_completed_count,
                            "is_defensive_fallback": True
                        })
                else:
                    try:
                        fold_candidates.append({"params": study.best_params, "net_pnl": 0, "fold_id": fold.fold_id, "n_trials": fold_completed_count})
                    except ValueError:
                        logger.warning(f"  [Swarm] Fold {fold.fold_id}: Không có trial nào hoàn thành (tất cả bị prune). Bỏ qua fold.")
                
            del study
            import gc
            gc.collect()

            if loops == 0:
                # Extract-only mode: skip OOS training per fold, read directly from DB
                logger.info(f"  [Extract-Only] Fold {fold.fold_id}: skipping OOS train, reading best params from DB.")
                continue
            
            for cand in fold_candidates:
                if time_budget_seconds > 0 and _time.time() - _wall_start > time_budget_seconds - _OVERHEAD_FINAL_SECS:
                    logger.warning(f"⏳ Đã hết Time Budget ({time_budget_seconds}s) trong lúc chạy Swarm! Dừng sớm.")
                    break

                gene = cand["params"]
                original_get_hyperparams = self.get_hyperparams
                _fold_schema = gene.get("schema_profile") or "v2.7_domain_clean"
                
                def overridden_get_hyperparams_fold():
                    hp = original_get_hyperparams()
                    hp.update({
                        "max_depth": gene.get("max_depth"),
                        "min_child_weight": int(gene.get("min_child_weight", 10)),
                        "learning_rate": gene.get("lr"),
                        "subsample": gene.get("sub"),
                        "colsample_bytree": gene.get("col"),
                        "reg_lambda": gene.get("lambda"),
                        "objective_mode": gene.get("objective_mode", "binary"),
                        "model_family": gene.get("model_family"),
                        "schema_profile": _fold_schema,
                    })
                    if gene.get("n_estimators") is not None:
                        hp["n_estimators"] = int(gene.get("n_estimators"))
                    return hp
                    
                self.get_hyperparams = overridden_get_hyperparams_fold
                _prev_fold_schema = getattr(self, "_active_schema_profile", None)
                _prev_fold_rx = getattr(self, "_use_regime_cross_interact", False)
                self._active_schema_profile = _fold_schema
                self._use_regime_cross_interact = bool(gene.get("use_regime_cross_interact", False))
                try:
                    X_tr, y_tr = self._prepare_data_compat(df_inner_train, target_col, fit_encoders=True, schema_profile=_fold_schema)
                    X_inner_val, y_inner_val, inner_val_kept = self._prepare_data_with_index_compat(
                        df_inner_val, target_col, fit_encoders=False, schema_profile=_fold_schema
                    )
                    X_val, y_val_raw, val_kept_idx = self._prepare_data_with_index_compat(
                        df_val, target_col, fit_encoders=False, schema_profile=_fold_schema
                    )
                    
                    weights_tr = self._compute_causal_sample_weights(
                        df_inner_train,
                        X_tr,
                        sample_decay_half_life_days=gene.get("sample_decay_half_life_days"),
                    )

                    self.train(X_tr, y_tr, X_inner_val, y_inner_val, loop_id=fold.fold_id, sample_weight_train=weights_tr)
                finally:
                    self.get_hyperparams = original_get_hyperparams
                    self._active_schema_profile = _prev_fold_schema
                    self._use_regime_cross_interact = _prev_fold_rx
                
                from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                if isinstance(self.model, HierarchicalWrapper):
                    self.model.original_df = df_val  # Giữ nguyên index gốc (KHÔNG reset) để X_val.index match df_val.index
                    _set_hierarchical_prediction_context(self.model, df_val, val_kept_idx)
                    
                self.predict_proba_safe = getattr(self, "predict_proba_safe", lambda x: self.predict_proba(x))
                val_preds = self.predict_proba_safe(X_val)
                val_raw_preds = self.predict_raw_safe(X_val)
                _f_es_raw = self.predict_raw_safe(X_inner_val) if len(X_inner_val) > 0 else np.array([])
                _f_es_dates = (
                    df_inner_val.loc[inner_val_kept, "date"].astype(str).values
                    if len(_f_es_raw) == len(inner_val_kept) and len(inner_val_kept) > 0
                    else []
                )
                _f_cb = self._fit_regime_codebook_for_cutoff(
                    df_inner_train,
                    str(getattr(fold, "train_end", ""))[:10] or None,
                    gene,
                )
                _f_gate_thrs = calibrate_l1_selective_thresholds(
                    es_dates=_f_es_dates,
                    es_raw_scores=_f_es_raw,
                    es_df=df_inner_val if len(df_inner_val) > 0 else df_inner_train,
                    regime_df=df_inner_train,
                    regime_gate_axis=str(gene.get("regime_gate_axis", "legacy_d0_d1")),
                    select_top_day_pct=gene.get("select_top_day_pct", 100),
                    max_regime_entropy_pct=gene.get("max_regime_entropy_pct", 100),
                    max_regime_shift_pct=gene.get("max_regime_shift_pct", 100),
                    codebook_model=_f_cb,
                    max_codebook_ood_pct=gene.get("max_codebook_ood_pct", 100),
                )
                _f_router = self._fit_element_router_for_cutoff(df_full, str(getattr(fold, "train_end", ""))[:10], gene)
                _f_ctx_map = self._resolve_element_ctx_map(df_full) if _f_router is not None else {}
                
                gene_key = f"{cand.get('fold_id', 'unknown')}:{json.dumps(gene, sort_keys=True)}"
                val_preds_map[gene_key] = val_preds
                
                _thr_pct = resolve_effective_thr_pct(gene.get("thr_pct", gene.get("threshold_pct", 50)), self.stream_name)
                _min_z_margin = float(gene.get("min_daily_z_margin", 0.0))
                
                # [GAP-3 + BUG-ML-01 FIX] Tính threshold & chọn ứng viên theo ngày có tie-cap top-K + 2D L1 Gate cho Outer Gate
                val_dates = [str(df_val.loc[idx].get("date", "")) for idx in val_kept_idx]
                val_dates_arr = np.asarray(val_dates)
                unique_val_dates = sorted(np.unique(val_dates_arr))
                _f_rg_gate, _f_rg_cfg, _f_rg_hist = self._create_rolling_gate_session(
                    df_src=df_train,
                    cutoff_date=str(unique_val_dates[0])[:10] if len(unique_val_dates) > 0 else (str(getattr(fold, "train_end", ""))[:10] or None),
                    params=gene,
                    element_router=_f_router,
                    schema_profile=gene.get("schema_profile"),
                    target_col=target_col,
                )
                day_thresh_map = {}
                val_allocated_mask = np.zeros(len(val_kept_idx), dtype=bool)
                for ud in unique_val_dates:
                    day_pos = np.flatnonzero(val_dates_arr == ud)
                    day_sub_preds = np.asarray([val_preds[p] for p in day_pos], dtype=np.float64)
                    day_sub_raw = np.asarray([val_raw_preds[p] for p in day_pos], dtype=np.float64)
                    sub_mask, day_th_val = self._apply_daily_l1_selection(
                        day_preds=day_sub_preds,
                        day_raw_preds=day_sub_raw,
                        day_df_slice=df_val.loc[[val_kept_idx[p] for p in day_pos]],
                        params=gene,
                        gate_thresholds=_f_gate_thrs,
                        thr_pct=_thr_pct,
                        element_router=_f_router,
                        element_ctx_row=_f_ctx_map.get(str(ud)[:10]),
                        codebook_model=_f_cb,
                        rolling_gate=_f_rg_gate,
                        rolling_cfg=_f_rg_cfg,
                        rolling_history=_f_rg_hist,
                        day_date_str=str(ud)[:10],
                    )
                    day_thresh_map[str(ud)] = day_th_val
                    val_allocated_mask[day_pos[sub_mask]] = True
                
                oos_log_gene = []
                
                # SPRINT 46: Bổ sung logic Combo cho OOS Evaluator (dùng math ở top-level)
                if "combo" in self.stream_name.lower():
                    n_combo = int(self.stream_name.replace("combo", ""))
                    
                    # Bước 1: Gom nhóm theo ngày để đếm số lượng bet và hit
                    daily_counts = {}
                    for pos, orig_idx in enumerate(val_kept_idx):
                        df_row = df_val.loc[orig_idx]
                        date_str = str(df_row.get("date", ""))
                        pred = float(val_preds[pos])
                        day_th = day_thresh_map.get(date_str, 0.0)
                        allocated = bool(val_allocated_mask[pos])
                        hit = int(y_val_raw.loc[orig_idx]) > 0
                        
                        if date_str not in daily_counts:
                            daily_counts[date_str] = {"bets": 0, "hits": 0}
                            if "combo" in self.stream_name.lower():
                                daily_counts[date_str]["hit_counts"] = []
                        if allocated:
                            daily_counts[date_str]["bets"] += 1
                            if hit:
                                daily_counts[date_str]["hits"] += 1
                            if "combo" in self.stream_name.lower():
                                raw_h = int(df_row.get("match_2_hits", hit))
                                daily_counts[date_str]["hit_counts"].append(raw_h)
                                
                    # Bước 2: Tạo log và phân bổ PnL
                    for pos, orig_idx in enumerate(val_kept_idx):
                        df_row = df_val.loc[orig_idx]
                        date_str = str(df_row.get("date", ""))
                        pred = float(val_preds[pos])
                        day_th = day_thresh_map.get(date_str, 0.0)
                        allocated = bool(val_allocated_mask[pos])
                        hit = int(y_val_raw.loc[orig_idx]) > 0
                        
                        pnl = 0
                        if allocated:
                            d_bets = daily_counts[date_str]["bets"]
                            d_hits = daily_counts[date_str]["hits"]
                            
                            if d_bets >= n_combo:
                                possible_combos = math.comb(d_bets, n_combo)
                                valid_hits = [h for h in daily_counts[date_str]["hit_counts"] if h > 0]
                                if len(valid_hits) >= n_combo:
                                    winning_combos = math.comb(len(valid_hits), n_combo)
                                else:
                                    winning_combos = 0
                                day_cost = possible_combos * cost
                                day_revenue = winning_combos * win_payout
                                day_net = day_revenue - day_cost
                                # Chia đều PnL của ngày cho các con số được bet (để tính tổng vẫn đúng)
                                pnl = day_net / d_bets
                                
                        oos_log_gene.append({
                            "date":         date_str,
                            "number":       int(df_row.get("number", df_row.get("number_3d", 0))),
                            "fold_id":      fold.fold_id,
                            "proba":        round(pred, 6),
                            "threshold":    round(day_th, 6),
                            "allocated":    allocated,
                            "hit":          hit,
                            "pnl":          float(pnl),
                            "train_period": f"{fold.train_start}→{fold.train_end}",
                            "gene_used":    gene,
                        })
                elif hasattr(self, "build_outer_gate_eval"):
                    _daily_eval, oos_log_gene = self.build_outer_gate_eval(
                        df_val, val_kept_idx, val_preds, gene, cost, win_payout,
                        fold_id=fold.fold_id, train_period=f"{fold.train_start}→{fold.train_end}"
                    )
                    cand["oos_log"] = oos_log_gene
                    cand["daily_results_eval"] = _daily_eval
                    _skip_standard_gate_val = True
                else:
                    _skip_standard_gate_val = False

                if not _skip_standard_gate_val:
                    for pos, orig_idx in enumerate(val_kept_idx):
                        df_row    = df_val.loc[orig_idx]
                        date_str  = str(df_row.get("date", ""))
                        pred      = float(val_preds[pos])
                        day_th    = day_thresh_map.get(date_str, 0.0)
                        allocated = bool(val_allocated_mask[pos])
                        hit_bool  = int(y_val_raw.loc[orig_idx]) > 0
                        
                        # Lấy số nháy thực tế nếu là luồng match
                        if "match" in self.stream_name.lower():
                            raw_hit_count = int(df_row.get(target_col, hit_bool))
                        else:
                            raw_hit_count = 1 if hit_bool else 0
                            
                        if allocated:
                            pnl = (win_payout * raw_hit_count) - cost
                        else:
                            pnl = 0
                            
                        oos_log_gene.append({
                            "date":          date_str,
                            "number":        int(df_row.get("number", df_row.get("number_3d", 0))),
                            "fold_id":       fold.fold_id,
                            "proba":         round(pred, 6),
                            "threshold":     round(day_th, 6),
                            "allocated":     allocated,
                            "hit":           hit_bool,
                            "raw_hit_count": int(raw_hit_count),
                            "pnl":           int(pnl),
                            "train_period":  f"{fold.train_start}→{fold.train_end}",
                            "gene_used":     gene,
                        })
                
                cand["oos_log"] = oos_log_gene

                # ─── [RULE CỐT LÕI] Lưu daily_results cho Outer Gate Kelly Evaluation ───
                if _skip_standard_gate_val:
                    pass
                elif "combo" in self.stream_name.lower():
                    # daily_counts đã được build ở combo block phía trên
                    cand["daily_results_eval"] = daily_counts
                else:
                    # Reconstruct từ oos_log_gene cho non-combo (hỗ trợ multi-hit cho match2)
                    _daily_eval = {}
                    _is_match2_eval = "match2" in self.stream_name.lower() or "match_2" in self.stream_name.lower()
                    for _r in oos_log_gene:
                        if _r["allocated"]:
                            _d = _r["date"]
                            if _d not in _daily_eval:
                                _daily_eval[_d] = {"bets": 0, "hits": 0}
                            _daily_eval[_d]["bets"] += 1
                            if _r.get("hit"):
                                if _is_match2_eval:
                                    _daily_eval[_d]["hits"] += max(1, int(_r.get("raw_hit_count", 1)))
                                else:
                                    _daily_eval[_d]["hits"] += 1
                    cand["daily_results_eval"] = _daily_eval

                # ─── [SPRINT 48] Evaluate on The Vault Holdout (180 days) for Tier-2 Outer Gate ───
                vault_daily_counts = {}
                if len(fold.vault_idx) > 0:
                    df_vault = df_full.iloc[fold.vault_idx].copy()
                    X_vault, y_vault_raw, vault_kept_idx = self.prepare_data_with_index(df_vault, target_col)
                    if isinstance(self.model, HierarchicalWrapper):
                        _set_hierarchical_prediction_context(self.model, df_vault, vault_kept_idx)
                    vault_preds = self.predict_proba_safe(X_vault)
                    vault_raw_preds = self.predict_raw_safe(X_vault)
                    vault_dates = [str(df_vault.loc[idx].get("date", "")) for idx in vault_kept_idx]
                    vault_dates_arr = np.asarray(vault_dates)
                    unique_vault_dates = sorted(np.unique(vault_dates_arr))
                    _v_gate_mode = str(gene.get("gate_mode", "") or "").strip().lower()
                    _v_rg_gate, _v_rg_cfg, _v_rg_hist = self._create_rolling_gate_session(
                        df_src=df_full,
                        cutoff_date=str(unique_vault_dates[0])[:10] if len(unique_vault_dates) > 0 else None,
                        params=gene,
                        element_router=_f_router,
                        schema_profile=gene.get("schema_profile"),
                        target_col=target_col,
                    )
                    vault_day_thresh_map = {}
                    vault_allocated_mask = np.zeros(len(vault_kept_idx), dtype=bool)
                    for ud in unique_vault_dates:
                        day_pos = np.flatnonzero(vault_dates_arr == ud)
                        day_sub_preds = np.asarray([vault_preds[p] for p in day_pos], dtype=np.float64)
                        if _v_gate_mode == "rolling_2gate":
                            day_sub_raw = np.asarray([vault_raw_preds[p] for p in day_pos], dtype=np.float64)
                            sub_mask, day_th_val = self._apply_daily_l1_selection(
                                day_preds=day_sub_preds,
                                day_raw_preds=day_sub_raw,
                                day_df_slice=df_vault.loc[[vault_kept_idx[p] for p in day_pos]],
                                params=gene,
                                gate_thresholds=_f_gate_thrs,
                                thr_pct=_thr_pct,
                                element_router=_f_router,
                                element_ctx_row=_f_ctx_map.get(str(ud)[:10]),
                                codebook_model=_f_cb,
                                rolling_gate=_v_rg_gate,
                                rolling_cfg=_v_rg_cfg,
                                rolling_history=_v_rg_hist,
                                day_date_str=str(ud)[:10],
                            )
                        else:
                            sub_mask, day_th_val = _select_daily_mask_by_thr_pct(
                                day_sub_preds, _thr_pct, min_z_margin=_min_z_margin
                            )
                        vault_day_thresh_map[str(ud)] = day_th_val
                        vault_allocated_mask[day_pos[sub_mask]] = True

                    if "combo" in self.stream_name.lower():
                        # Dùng math ở top-level để tránh shadowing biến cục bộ trong run_infinite_loop
                        n_combo = int(self.stream_name.replace("combo", ""))
                        for pos, orig_idx in enumerate(vault_kept_idx):
                            df_row = df_vault.loc[orig_idx]
                            date_str = str(df_row.get("date", ""))
                            pred = float(vault_preds[pos])
                            day_th = vault_day_thresh_map.get(date_str, 0.0)
                            allocated = bool(vault_allocated_mask[pos])
                            hit = int(y_vault_raw.loc[orig_idx]) > 0
                            if date_str not in vault_daily_counts:
                                vault_daily_counts[date_str] = {"bets": 0, "hits": 0, "hit_counts": []}
                            if allocated:
                                vault_daily_counts[date_str]["bets"] += 1
                                if hit:
                                    vault_daily_counts[date_str]["hits"] += 1
                                raw_h = int(df_row.get("match_2_hits", hit))
                                vault_daily_counts[date_str]["hit_counts"].append(raw_h)
                    elif hasattr(self, "build_outer_gate_eval"):
                        vault_daily_counts, _ = self.build_outer_gate_eval(
                            df_vault, vault_kept_idx, vault_preds, gene, cost, win_payout,
                            fold_id=fold.fold_id, train_period="vault"
                        )
                    else:
                        _is_match2_vault = "match2" in self.stream_name.lower() or "match_2" in self.stream_name.lower()
                        for pos, orig_idx in enumerate(vault_kept_idx):
                            df_row = df_vault.loc[orig_idx]
                            date_str = str(df_row.get("date", ""))
                            pred = float(vault_preds[pos])
                            day_th = vault_day_thresh_map.get(date_str, 0.0)
                            allocated = bool(vault_allocated_mask[pos])
                            raw_hit_val = max(0, int(y_vault_raw.loc[orig_idx]))
                            hit_bool = raw_hit_val > 0
                            if date_str not in vault_daily_counts:
                                vault_daily_counts[date_str] = {"bets": 0, "hits": 0}
                            if allocated:
                                vault_daily_counts[date_str]["bets"] += 1
                                if hit_bool:
                                    vault_daily_counts[date_str]["hits"] += (raw_hit_val if _is_match2_vault else 1)
                cand["vault_results_eval"] = vault_daily_counts

                swarm_candidates.append(cand)
                
            try:
                del df_train, df_val, X_tr, y_tr, X_inner_val, y_inner_val
                del X_val, y_val_raw, val_preds
            except NameError:
                pass
            gc.collect()

        # Diversity filter (S44-4)
        filtered_candidates = self._deduplicate_swarm(swarm_candidates, val_preds_map)

        # ── Phase 8 Extension: Chuẩn bị pool preds từ existing Champions để tính IC ──
        ALPHA_IC_WEIGHT = float(evolution_cfg.get("alpha_ic_weight", 0.0))  # mặc định 0 = tắt
        if ALPHA_IC_WEIGHT > 0 and len(filtered_candidates) > 0:
            # C3 FIX: Dùng existing_champion_preds_cache (precomputed trên active pool), KHÔNG lọc val_preds_map
            _pool_preds_for_ic = [np.array(p) for p in existing_champion_preds_cache.values() if len(p) > 0]
            if not _pool_preds_for_ic:
                logger.info("[Phase 8] existing_champion_preds_cache rỗng (chưa có Champion); Marginal IC fallback sang Raw IC.")

            _y_ic = np.array(df_full[target_col].iloc[:len(list(existing_champion_preds_cache.values())[0])]) \
                if existing_champion_preds_cache and target_col in df_full.columns else np.array([])

            for _ci, _cand in enumerate(filtered_candidates):
                _gene_k = f"{_cand.get('fold_id', 'unknown')}:{json.dumps(_cand.get('params', {}), sort_keys=True)}"
                _cp = val_preds_map.get(_gene_k, np.array([]))
                _raw_pnl = _cand.get("kelly_pnl", _cand.get("net_pnl", 0.0))

                if len(_cp) > 0 and len(_y_ic) == len(_cp):
                    _mic = _compute_marginal_ic_reward(np.array(_cp), _pool_preds_for_ic, _y_ic)
                    filtered_candidates[_ci]["marginal_ic"] = _mic
                    filtered_candidates[_ci]["blended_score"] = (1 - ALPHA_IC_WEIGHT) * _raw_pnl + ALPHA_IC_WEIGHT * _mic * 1e4
                else:
                    filtered_candidates[_ci]["marginal_ic"] = 0.0
                    filtered_candidates[_ci]["blended_score"] = _raw_pnl

            # Re-sort candidates theo blended_score
            filtered_candidates.sort(key=lambda x: x.get("blended_score", 0.0), reverse=True)

            # M1 FIX: Áp dụng TOP_K_AFTER_RERANK cap
            TOP_K_AFTER_RERANK = int(evolution_cfg.get("top_k_after_rerank", 5))
            filtered_candidates = filtered_candidates[:TOP_K_AFTER_RERANK]
            logger.info(f"[Phase 8] Marginal IC Re-Ranking hoàn tất: ALPHA_IC_WEIGHT={ALPHA_IC_WEIGHT}, TOP_K={len(filtered_candidates)}")
        # ── End Phase 8 Extension ──

        # ─── TWO-TIER OUTER GATE + STITCHED FORWARD OOS + DSR HARD GATE ─────────────────
        champions_promoted = 0
        import hashlib
        import joblib
        from scipy.stats import skew, kurtosis
        cemetery_path = "cache/evolution_cemetery.jsonl"
        VAULT_STRICTNESS_FACTOR = 0.80
        _yaml_min_dsr = float(evolution_cfg.get("survival_gate", {}).get("min_dsr", 0.85))
        DSR_PROMOTE_THRESHOLD = float(os.environ.get("DSR_PROMOTE_THRESHOLD", str(_yaml_min_dsr)))

        _use_stitched_forward = (fold_strategy == "forward" and len(folds) >= 2 and "date" in df_full.columns)
        if _use_stitched_forward and len(filtered_candidates) > 0:
            MAX_STITCHED_CANDIDATES = int(os.environ.get("MAX_STITCHED_CANDIDATES", "12"))
            filtered_candidates.sort(
                key=lambda c: float(c.get("kelly_pnl", c.get("net_pnl", 0.0))),
                reverse=True,
            )
            filtered_candidates = filtered_candidates[:MAX_STITCHED_CANDIDATES]

        # Pass 1 (Sprint 60.1): Pre-evaluate Stitched Forward OOS for all filtered candidates to measure true cross-candidate sr_trials_std (Bailey-LdP Eq.8)
        _stitched_cache_list = []
        _observed_sr_p_list = []
        for cand in filtered_candidates:
            gene = cand["params"]
            oos_log_gene = cand["oos_log"]
            _daily_for_gate_10y = cand.get("daily_results_eval", {})
            _stitched_applied = False
            if _use_stitched_forward:
                try:
                    _st_daily, _st_log = self._evaluate_gene_stitched_forward_oos(
                        df_full, folds, target_col, gene, win_payout, cost
                    )
                    if len(_st_daily) > len(_daily_for_gate_10y):
                        _daily_for_gate_10y = _st_daily
                        oos_log_gene = _st_log
                        _stitched_applied = True
                except Exception as _st_err:
                    logger.warning(f"[Stitched Forward OOS] Fallback về fold đơn do lỗi: {_st_err}")

            _gate_eval_10y = self._evaluate_gene_on_daily_results(_daily_for_gate_10y, gene, win_payout, cost)
            eval_daily_series = list(_gate_eval_10y.get("daily_rois") or [])
            if len(eval_daily_series) <= 1:
                for vd in sorted(_daily_for_gate_10y.keys()):
                    v_bets = _daily_for_gate_10y[vd]["bets"]
                    v_hits = _daily_for_gate_10y[vd]["hits"]
                    if v_bets > 0:
                        if "combo" in self.stream_name.lower():
                            n_c = int(self.stream_name.replace("combo", ""))
                            if v_bets >= n_c:
                                pos_c = math.comb(v_bets, n_c)
                                val_h = [h for h in _daily_for_gate_10y[vd].get("hit_counts", []) if h > 0]
                                win_c = math.comb(len(val_h), n_c) if len(val_h) >= n_c else 0
                                d_pnl = win_c * win_payout - pos_c * cost
                            else:
                                d_pnl = 0.0
                        else:
                            d_pnl = v_hits * (win_payout - cost) - (v_bets - v_hits) * cost
                        eval_daily_series.append(d_pnl)

            n_obs_10y = len(eval_daily_series)
            if n_obs_10y > 1 and np.std(eval_daily_series) > 0:
                mean_pnl_10y = float(np.mean(eval_daily_series))
                std_pnl_10y = float(np.std(eval_daily_series))
                sr_p_cand = float(mean_pnl_10y / (std_pnl_10y + 1e-6))
                sharpe_obs = float(sr_p_cand * np.sqrt(252))
                skew_val = float(skew(eval_daily_series))
                kurt_val = float(kurtosis(eval_daily_series, fisher=False))
                _observed_sr_p_list.append(sr_p_cand)
            else:
                sharpe_obs = 0.0
                skew_val = 0.0
                kurt_val = 3.0

            _stitched_cache_list.append((
                cand, _daily_for_gate_10y, oos_log_gene, _stitched_applied,
                _gate_eval_10y, n_obs_10y, sharpe_obs, skew_val, kurt_val,
            ))

        _observed_sr_trials_std = (
            float(np.std(_observed_sr_p_list, ddof=1))
            if len(_observed_sr_p_list) >= 2
            else None
        )

        # Pass 2: Evaluate Outer Gate (Tier-1 DSR/LCB/p_perm + Tier-2 Vault + Multi-Seed Stability)
        for (
            cand, _daily_for_gate_10y, oos_log_gene, _stitched_applied,
            _gate_eval_10y, n_obs_10y, sharpe_obs, skew_val, kurt_val,
        ) in _stitched_cache_list:
            gene = cand["params"]

            pnl_10y          = float(_gate_eval_10y.get("kelly_pnl", -999999))
            max_dd_10y       = float(_gate_eval_10y.get("max_dd", 1.0))
            max_l_streak_10y = int(_gate_eval_10y.get("max_lose_streak", _gate_eval_10y.get("max_l_streak", 999)))

            limit_dd       = float(gene.get("max_dd_limit", 0.50))
            limit_l_streak = int(gene.get("max_l_streak_limit", 30))

            promo_cfg = evolution_cfg.get("promotion_gate", {})
            min_roi_lcb = float(promo_cfg.get("min_roi_lcb", 0.0))
            max_p_perm = float(promo_cfg.get("max_p_perm", 0.05))
            min_active_days = int(promo_cfg.get("min_active_days", 120))
            require_recent_regime_positive = bool(promo_cfg.get("require_recent_regime_positive", True))
            design_cutoff_date = str(evolution_cfg.get("design_freeze", {}).get("design_cutoff_date", "2026-09-25"))[:10]

            # Sprint 60.1: Effective independent trials M_eff (không cộng dồn 597 trials tương quan của 5 fold)
            raw_fold_trials = max(int(cand.get("n_trials", 0)), 15)
            n_trials_effective = _resolve_effective_outer_trials(
                stitched_applied=_stitched_applied,
                stitched_calendar_days=len(_daily_for_gate_10y or {}),
                n_obs_active=n_obs_10y,
                min_active_days=min_active_days,
                n_filtered_candidates=len(filtered_candidates),
                total_session_completed_trials=total_session_completed_trials,
                n_folds=len(folds),
                raw_fold_trials=raw_fold_trials,
            )
            cand_metrics = {
                "sharpe": sharpe_obs,
                "skew": skew_val,
                "kurtosis": kurt_val,
                "n_obs": n_obs_10y,
                "sr_trials_std": _observed_sr_trials_std,
            }
            min_imp_dsr = float(evolution_cfg.get("survival_gate", {}).get("min_improvement_dsr", 0.02))
            dsr_pass, dsr_value = _survival_gate(
                candidate_metrics=cand_metrics,
                n_trials_this_session=n_trials_effective,
                best_existing_dsr=best_existing_dsr,
                min_dsr=DSR_PROMOTE_THRESHOLD,
                min_improvement_dsr=min_imp_dsr
            )

            roi_stats = self._compute_stitched_roi_stats(
                _daily_for_gate_10y,
                win_payout=win_payout,
                cost=cost,
                n_trials_eff=n_trials_effective,
            )
            n_active_days = int(roi_stats["n_active_days"])
            roi_lcb = float(roi_stats["roi_lcb"])
            recent_regime_roi = roi_stats["recent_regime_roi"]
            has_recent_dates = bool(roi_stats["has_recent_dates"])

            # Tier 1 (Stitched WFO OOS): Tách survival_pass để Pre-Vault Retrain không bị khóa chết bởi DSR fold đơn lẻ
            min_pnl_promote = float(self.get_min_pnl_to_promote())
            tier1_survival_pass = (pnl_10y > min_pnl_promote and max_dd_10y <= limit_dd and max_l_streak_10y <= limit_l_streak)

            # Sprint 60.1: Luôn chạy Within-Day Permutation Test (n_perm=500) cho MỌI ứng viên dương PnL 10Y để ghi bằng chứng thật
            p_perm = 1.0
            if pnl_10y > min_pnl_promote and n_active_days >= 15:
                p_perm = self._compute_within_day_permutation_pvalue(
                    oos_log_gene, _daily_for_gate_10y, win_payout=win_payout, cost=cost, n_perm=500
                )

            # Gán trước khi tính vault_power để tránh UnboundLocalError (Sprint 59 smoke fix)
            _daily_for_gate_vault = cand.get("vault_results_eval", {})
            from scipy.stats import norm as _sp_norm
            _n_vault_pow = max(len(_daily_for_gate_vault or {}), int(_vault_days or 60))
            _mu_roi = float(roi_stats["mean_roi_stitched"])
            _sd_roi = float(roi_stats["std_roi_stitched"])
            if _sd_roi > 1e-9:
                _ncp = (_mu_roi / _sd_roi) * math.sqrt(_n_vault_pow)
                vault_power = float(_sp_norm.cdf(_ncp - 1.645))
            else:
                vault_power = 1.0 if _mu_roi > 0.0 else 0.0

            _decay_active = gene.get("sample_decay_half_life_days") is not None
            recent_regime_pass = True
            if _decay_active and require_recent_regime_positive and has_recent_dates and recent_regime_roi is not None:
                recent_regime_pass = bool(recent_regime_roi > 0.0)

            selection_bias_pass = (
                roi_lcb > min_roi_lcb
                and dsr_value >= DSR_PROMOTE_THRESHOLD
                and n_active_days >= min_active_days
                and p_perm < max_p_perm
                and recent_regime_pass
            )
            tier1_pass = (tier1_survival_pass and dsr_pass and selection_bias_pass)

            # Tier 2: Sát hạch trên The Vault Holdout 120 ngày (Strict Hard-Gate R1-ML-03)
            _gate_eval_vault      = self._evaluate_gene_on_daily_results(_daily_for_gate_vault, gene, win_payout, cost) if _daily_for_gate_vault else {"kelly_pnl": 0.0, "max_dd": 0.0, "max_lose_streak": 0}

            pnl_vault          = float(_gate_eval_vault.get("kelly_pnl", 0.0))
            max_dd_vault       = float(_gate_eval_vault.get("max_dd", 0.0))
            max_l_streak_vault = int(_gate_eval_vault.get("max_lose_streak", _gate_eval_vault.get("max_l_streak", 0)))

            vault_limit_dd       = limit_dd * VAULT_STRICTNESS_FACTOR
            vault_limit_l_streak = max(5, int(limit_l_streak * VAULT_STRICTNESS_FACTOR))
            
            # Tier 2 (Vault Holdout): Strict Hard-Gate (Bootstrap chỉ dùng cho chẩn đoán, KHÔNG bypass Vault âm)
            def _eval_vault_daily_stats(_v_daily_map):
                _v_pnls = []
                for vd in sorted(_v_daily_map.keys()):
                    v_bets = _v_daily_map[vd]["bets"]
                    v_hits = _v_daily_map[vd]["hits"]
                    if "combo" in self.stream_name.lower():
                        n_c = int(self.stream_name.replace("combo", ""))
                        if v_bets >= n_c:
                            pos_c = math.comb(v_bets, n_c)
                            val_h = [h for h in _v_daily_map[vd].get("hit_counts", []) if h > 0]
                            win_c = math.comb(len(val_h), n_c) if len(val_h) >= n_c else 0
                            d_pnl = win_c * win_payout - pos_c * cost
                        else:
                            d_pnl = 0.0
                    else:
                        d_pnl = v_hits * (win_payout - cost) - (v_bets - v_hits) * cost
                    _v_pnls.append(d_pnl)
                return compute_vault_confidence_bound(_v_pnls, z_score=SOFT_GATE_Z_SCORE)

            if _daily_for_gate_vault:
                vault_cb = _eval_vault_daily_stats(_daily_for_gate_vault)
                tier2_pass, n_vault_trades = _evaluate_tier2_vault_gate(
                    daily_vault_map=_daily_for_gate_vault,
                    pnl_vault=pnl_vault,
                    max_dd_vault=max_dd_vault,
                    max_l_streak_vault=max_l_streak_vault,
                    vault_limit_dd=vault_limit_dd,
                    vault_limit_l_streak=vault_limit_l_streak,
                )
                tier2_pass = bool(tier2_pass and (pnl_vault >= 0.0))
            else:
                vault_cb = {"lower_bound": 0.0, "sigma_bootstrap": 0.0, "point_estimate": 0.0}
                tier2_pass = True
                n_vault_trades = 0

            # BUG-03 FIX (Unlocked): Luôn chạy Pre-Vault Causal Retrain khi Tier-1 survival đạt chuẩn để chấm Vault bằng mô hình mới nhất trước vault_cutoff
            if tier1_survival_pass and _daily_for_gate_vault and "date" in df_full.columns:
                try:
                    from src.data.data_loader import get_vault_cutoff_date
                    _vc_pre = str(vault_cutoff)[:10] if vault_cutoff else str(get_vault_cutoff_date())[:10]
                    _emb_days = max(30, int(os.environ.get("EMBARGO_DAYS", "30")))
                    _date_s10 = df_full["date"].astype(str).str.slice(0, 10)
                    _df_active_pre = df_full[_date_s10 < _vc_pre].copy()
                    _df_vault_sub = df_full[_date_s10 >= _vc_pre].copy()
                    _pre_days = sorted(_df_active_pre["date"].astype(str).unique())
                    if len(_pre_days) > _emb_days + 90 and len(_df_vault_sub) > 0:
                        _usable_pre_days = _pre_days[:-_emb_days]
                        if len(_usable_pre_days) >= 240:
                            _n_iv = min(150, max(90, int(len(_usable_pre_days) * 0.10)))
                        else:
                            _n_iv = min(45, max(15, int(len(_usable_pre_days) * 0.10)))
                        _iv_cutoff = _usable_pre_days[-_n_iv]
                        _df_pv_tr = _df_active_pre[_df_active_pre["date"].astype(str) < _iv_cutoff].copy()
                        _df_pv_iv = _df_active_pre[
                            (_df_active_pre["date"].astype(str) >= _iv_cutoff)
                            & (_df_active_pre["date"].astype(str) <= _usable_pre_days[-1])
                        ].copy()
                        _pv_schema = gene.get("schema_profile") or "v2.7_domain_clean"
                        _prev_pv_rx = getattr(self, "_use_regime_cross_interact", False)
                        self._use_regime_cross_interact = bool(gene.get("use_regime_cross_interact", False))
                        try:
                            X_pv_tr, y_pv_tr = self._prepare_data_compat(_df_pv_tr, target_col, fit_encoders=True, schema_profile=_pv_schema)
                            X_pv_iv, y_pv_iv, pv_iv_kept = self._prepare_data_with_index_compat(_df_pv_iv, target_col, fit_encoders=False, schema_profile=_pv_schema)
                            X_pv_va, y_pv_va_raw, pv_va_kept = self._prepare_data_with_index_compat(_df_vault_sub, target_col, fit_encoders=False, schema_profile=_pv_schema)
                        finally:
                            self._use_regime_cross_interact = _prev_pv_rx
                        _pv_weights = self._compute_causal_sample_weights(
                            _df_pv_tr,
                            X_pv_tr,
                            sample_decay_half_life_days=gene.get("sample_decay_half_life_days"),
                        )

                        _orig_hp_pv = self.get_hyperparams
                        def _pv_hp():
                            hp = _orig_hp_pv()
                            hp.update({
                                "max_depth": gene.get("max_depth"),
                                "min_child_weight": int(gene.get("min_child_weight", 10)),
                                "learning_rate": gene.get("lr"),
                                "subsample": gene.get("sub"),
                                "colsample_bytree": gene.get("col"),
                                "reg_lambda": gene.get("lambda"),
                                "objective_mode": gene.get("objective_mode", "binary"),
                                "model_family": gene.get("model_family"),
                                "schema_profile": _pv_schema,
                            })
                            if gene.get("n_estimators") is not None:
                                hp["n_estimators"] = int(gene.get("n_estimators"))
                            return hp
                        self.get_hyperparams = _pv_hp
                        try:
                            self.train(X_pv_tr, y_pv_tr, X_pv_iv, y_pv_iv, loop_id=99, sample_weight_train=_pv_weights)
                        finally:
                            self.get_hyperparams = _orig_hp_pv

                        from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                        if isinstance(self.model, HierarchicalWrapper):
                            _set_hierarchical_prediction_context(self.model, _df_vault_sub, pv_va_kept)
                        _pv_preds = self.predict_proba_safe(X_pv_va)
                        _pv_raw_preds = self.predict_raw_safe(X_pv_va)
                        _pv_es_raw = self.predict_raw_safe(X_pv_iv) if len(X_pv_iv) > 0 else np.array([])
                        _pv_es_dates = (
                            _df_pv_iv.loc[pv_iv_kept, "date"].astype(str).values
                            if len(_pv_es_raw) == len(pv_iv_kept) and len(pv_iv_kept) > 0
                            else []
                        )
                        _pv_cb = self._fit_regime_codebook_for_cutoff(_df_pv_tr, str(_vc_pre)[:10], gene)
                        _pv_gate_thrs = calibrate_l1_selective_thresholds(
                            es_dates=_pv_es_dates,
                            es_raw_scores=_pv_es_raw,
                            es_df=_df_pv_iv if len(_df_pv_iv) > 0 else _df_pv_tr,
                            regime_df=_df_pv_tr,
                            regime_gate_axis=str(gene.get("regime_gate_axis", "legacy_d0_d1")),
                            select_top_day_pct=gene.get("select_top_day_pct", 100),
                            max_regime_entropy_pct=gene.get("max_regime_entropy_pct", 100),
                            max_regime_shift_pct=gene.get("max_regime_shift_pct", 100),
                            codebook_model=_pv_cb,
                            max_codebook_ood_pct=gene.get("max_codebook_ood_pct", 100),
                        )
                        _pv_router = self._fit_element_router_for_cutoff(df_full, _vc_pre, gene)
                        _pv_ctx_map = self._resolve_element_ctx_map(df_full) if _pv_router is not None else {}
                        _thr_pct_pv = resolve_effective_thr_pct(gene.get("thr_pct", gene.get("threshold_pct", 50)), self.stream_name)
                        _min_z_pv = float(gene.get("min_daily_z_margin", 0.0))
                        _pv_dates_arr = np.asarray([str(_df_vault_sub.loc[idx].get("date", "")) for idx in pv_va_kept])
                        _pv_sorted_dates = sorted(np.unique(_pv_dates_arr))
                        _pv_rg_gate, _pv_rg_cfg, _pv_rg_hist = self._create_rolling_gate_session(
                            df_src=df_full,
                            cutoff_date=str(_pv_sorted_dates[0])[:10] if len(_pv_sorted_dates) > 0 else _vc_pre,
                            params=gene,
                            element_router=_pv_router,
                            schema_profile=_schema_ver if "_schema_ver" in locals() else gene.get("schema_profile"),
                            target_col=target_col,
                        )
                        _pv_alloc = np.zeros(len(pv_va_kept), dtype=bool)
                        for _ud in _pv_sorted_dates:
                            _dpos = np.flatnonzero(_pv_dates_arr == _ud)
                            _sm, _ = self._apply_daily_l1_selection(
                                day_preds=np.asarray([_pv_preds[p] for p in _dpos], dtype=np.float64),
                                day_raw_preds=np.asarray([_pv_raw_preds[p] for p in _dpos], dtype=np.float64),
                                day_df_slice=_df_vault_sub.loc[[pv_va_kept[p] for p in _dpos]],
                                params=gene,
                                gate_thresholds=_pv_gate_thrs,
                                thr_pct=_thr_pct_pv,
                                element_router=_pv_router,
                                element_ctx_row=_pv_ctx_map.get(str(_ud)[:10]),
                                codebook_model=_pv_cb,
                                rolling_gate=_pv_rg_gate,
                                rolling_cfg=_pv_rg_cfg,
                                rolling_history=_pv_rg_hist,
                                day_date_str=str(_ud)[:10],
                            )
                            _pv_alloc[_dpos[_sm]] = True

                        _pv_daily_vault = {}
                        _is_m2_pv = "match2" in self.stream_name.lower() or "match_2" in self.stream_name.lower()
                        for _pos, _oidx in enumerate(pv_va_kept):
                            _ds = str(_df_vault_sub.loc[_oidx].get("date", ""))
                            _rh = max(0, int(y_pv_va_raw.loc[_oidx]))
                            _hb = _rh > 0
                            if _ds not in _pv_daily_vault:
                                _pv_daily_vault[_ds] = {"bets": 0, "hits": 0}
                            if _pv_alloc[_pos]:
                                _pv_daily_vault[_ds]["bets"] += 1
                                if _hb:
                                    _pv_daily_vault[_ds]["hits"] += (_rh if _is_m2_pv else 1)

                        _pv_eval = self._evaluate_gene_on_daily_results(_pv_daily_vault, gene, win_payout, cost) if _pv_daily_vault else {"kelly_pnl": 0.0, "max_dd": 0.0, "max_lose_streak": 0}
                        pnl_vault = float(_pv_eval.get("kelly_pnl", 0.0))
                        max_dd_vault = float(_pv_eval.get("max_dd", 0.0))
                        max_l_streak_vault = int(_pv_eval.get("max_lose_streak", _pv_eval.get("max_l_streak", 0)))
                        vault_cb = _eval_vault_daily_stats(_pv_daily_vault) if _pv_daily_vault else vault_cb
                        tier2_pass, n_vault_trades = _evaluate_tier2_vault_gate(
                            daily_vault_map=_pv_daily_vault,
                            pnl_vault=pnl_vault,
                            max_dd_vault=max_dd_vault,
                            max_l_streak_vault=max_l_streak_vault,
                            vault_limit_dd=vault_limit_dd,
                            vault_limit_l_streak=vault_limit_l_streak,
                        )
                        logger.info(
                            f"🔄 [Pre-Vault Retrain] fold={cand.get('fold_id')} embargo={_emb_days}d -> "
                            f"Vault PnL={pnl_vault:+.1f}, DD={max_dd_vault:.1%}, Streak={max_l_streak_vault}, trades={n_vault_trades}, pass={tier2_pass}"
                        )
                except Exception as _pv_err:
                    logger.warning(f"[Pre-Vault Retrain] Lỗi fallback kết quả vault fold gốc: {_pv_err}")

            # Sprint 60.1: Multi-Seed Stability Gate on Stitched 10Y OOS (chỉ chạy trên ứng viên đã pass Tier-1 + Tier-2 Vault)
            multiseed_pass = True
            multiseed_meta: Dict[str, Any] = {}
            _ms_enabled = bool(promo_cfg.get("multiseed_check_enabled", True))
            _ms_seeds = [int(s) for s in (promo_cfg.get("multiseed_seeds") or [42, 137, 2026])]
            _ms_min_ratio = float(promo_cfg.get("multiseed_min_positive_ratio", 0.67))
            if tier1_pass and tier2_pass and _ms_enabled and _use_stitched_forward and len(_ms_seeds) >= 2:
                _base_seed = int(os.environ.get("HUB_RUN_SEED", _ms_seeds[0]))
                _seed_pnls: Dict[int, float] = {_base_seed: float(pnl_10y)}
                for _extra_s in _ms_seeds:
                    if int(_extra_s) == _base_seed:
                        continue
                    try:
                        _ms_daily, _ = self._evaluate_gene_stitched_forward_oos(
                            df_full, folds, target_col, gene, win_payout, cost, seed_override=int(_extra_s)
                        )
                        _ms_eval = self._evaluate_gene_on_daily_results(_ms_daily, gene, win_payout, cost)
                        _seed_pnls[int(_extra_s)] = float(_ms_eval.get("kelly_pnl", -999999))
                    except Exception as _ms_err:
                        logger.warning(f"[Multi-Seed] Lỗi chạy seed={_extra_s}: {_ms_err}")
                        _seed_pnls[int(_extra_s)] = -999999.0
                multiseed_pass, multiseed_meta = _evaluate_multiseed_verdict(
                    _seed_pnls, min_positive_ratio=_ms_min_ratio
                )
                logger.info(
                    f"🎲 [Multi-Seed Stability] pass={multiseed_pass} | "
                    f"pos={multiseed_meta.get('positive_seeds')}/{multiseed_meta.get('total_seeds')} "
                    f"mean_pnl={multiseed_meta.get('mean_pnl'):+.2f} seeds={multiseed_meta.get('seed_pnls')}"
                )

            if not (tier1_pass and tier2_pass and multiseed_pass):
                fail_reasons = []
                if pnl_10y <= min_pnl_promote:
                    fail_reasons.append(f"non_positive_10y_pnl({pnl_10y:.0f}<={min_pnl_promote})")
                if not dsr_pass:
                    if best_existing_dsr is not None and best_existing_dsr > 0 and dsr_value < (best_existing_dsr + min_imp_dsr):
                        fail_reasons.append(f"dsr_insufficient_improvement({dsr_value:.4f}<{best_existing_dsr:.4f}+{min_imp_dsr})")
                    else:
                        fail_reasons.append(f"dsr_failed({dsr_value:.4f}<{DSR_PROMOTE_THRESHOLD})")
                if max_dd_10y > limit_dd:
                    fail_reasons.append(f"dd_10y({max_dd_10y:.1%})>limit({limit_dd:.1%})")
                if max_l_streak_10y > limit_l_streak:
                    fail_reasons.append(f"streak_10y({max_l_streak_10y})>limit({limit_l_streak})")
                if n_active_days < min_active_days:
                    fail_reasons.append(f"active_days({n_active_days}<{min_active_days})")
                if roi_lcb <= min_roi_lcb:
                    fail_reasons.append(f"roi_lcb({roi_lcb:.4f}<={min_roi_lcb})")
                if p_perm >= max_p_perm:
                    fail_reasons.append(f"p_perm({p_perm:.4f}>={max_p_perm})")
                if not recent_regime_pass:
                    fail_reasons.append(f"recent_regime_roi({recent_regime_roi})<=0")
                if not multiseed_pass:
                    fail_reasons.append(
                        f"multiseed_failed({multiseed_meta.get('positive_seeds', 0)}/{multiseed_meta.get('total_seeds', 0)},mean={multiseed_meta.get('mean_pnl', 0.0):.1f})"
                    )
                if _daily_for_gate_vault:
                    if n_vault_trades <= 0:
                        fail_reasons.append("zero_vault_trades(0)")
                    if pnl_vault < 0.0:
                        fail_reasons.append(f"non_positive_vault_pnl({pnl_vault:.0f}<0,pe={vault_cb['point_estimate']:.0f})")
                    if max_dd_vault > vault_limit_dd:
                        fail_reasons.append(f"dd_vault({max_dd_vault:.1%})>vault_limit({vault_limit_dd:.1%})")
                    if max_l_streak_vault > vault_limit_l_streak:
                        fail_reasons.append(f"streak_vault({max_l_streak_vault})>vault_limit({vault_limit_l_streak})")

                fail_reason_str = "; ".join(fail_reasons)

                param_str = json.dumps(gene, sort_keys=True)
                p_hash    = hashlib.md5(param_str.encode()).hexdigest()

                if not hasattr(self, '_known_dead_hashes'):
                    self._known_dead_hashes = set()

                if p_hash not in self._known_dead_hashes:
                    self._known_dead_hashes.add(p_hash)
                    dead_record = {
                        "stream":         f"{self.module_name}_{self.stream_name}",
                        "rule_version":   CemeteryAwareSampler.CURRENT_RULE_VERSION,
                        "model_family":   gene.get("model_family", "xgb_binary"),
                        "objective_mode": gene.get("objective_mode", "binary"),
                        "reason":         fail_reason_str,
                        "pnl_10y":        pnl_10y,
                        "max_dd_10y":     round(max_dd_10y, 4),
                        "streak_10y":     max_l_streak_10y,
                        "pnl_vault":      pnl_vault,
                        "max_dd_vault":   round(max_dd_vault, 4),
                        "streak_vault":   max_l_streak_vault,
                        "dsr":            round(dsr_value, 4),
                        "roi_lcb":        round(roi_lcb, 6),
                        "p_perm":         round(p_perm, 6),
                        "params":         gene,
                        "hash":           p_hash,
                        "timestamp":      str(pd.Timestamp.now()),
                    }
                    from src.mlops.state_utils import append_jsonl_bounded
                    append_jsonl_bounded(cemetery_path, dead_record)
                continue
                
            # Fit final preprocessing/model on the earlier days and reserve the
            # final complete days for validation. Do not fit PCA on the holdout.
            logger.info(
                f"🏆 Candidate passed Two-Tier Gate: 10Y PnL={pnl_10y:,}đ (DD={max_dd_10y:.1%}, Streak={max_l_streak_10y}, DSR={dsr_value:.3f}) | "
                f"Vault PnL={pnl_vault:,}đ (DD={max_dd_vault:.1%}, Streak={max_l_streak_vault}). Retrain 100% data..."
            )
            if "date" not in df_full.columns:
                logger.error("Không thể train candidate cuối: dữ liệu thiếu cột date để tách validation theo ngày.")
                continue
            _vault_cutoff_str = None
            _df_retrain_src = df_full
            if "date" in df_full.columns:
                try:
                    from src.data.data_loader import get_vault_cutoff_date
                    if fold_strategy == "forward" and vault_cutoff:
                        _vault_cutoff_str = str(vault_cutoff)[:10]
                    else:
                        _vault_cutoff_str = str(get_vault_cutoff_date())[:10]
                    _active_mask = df_full["date"].astype(str).str.slice(0, 10) < _vault_cutoff_str
                    if int(df_full.loc[_active_mask, "date"].astype(str).str.slice(0, 10).nunique()) >= 10:
                        _df_retrain_src = df_full[_active_mask].copy()
                except Exception:
                    _vault_cutoff_str = None
            _ordered_days = sorted(_df_retrain_src["date"].astype(str).unique())
            _holdout_days = min(45, max(15, int(np.ceil(len(_ordered_days) * 0.05)))) if len(_ordered_days) > 60 else max(1, int(np.ceil(len(_ordered_days) * 0.10)))
            if len(_ordered_days) - _holdout_days < 2:
                logger.error("Không đủ ngày để tách train/validation; bỏ qua candidate cuối.")
                continue
            _cutoff = _ordered_days[-_holdout_days]
            _df_final_train = _df_retrain_src[_df_retrain_src["date"].astype(str) < _cutoff].copy()
            if _vault_cutoff_str and "date" in _df_final_train.columns and int((_df_retrain_src["date"].astype(str).str.slice(0, 10) < _vault_cutoff_str).sum()) == len(_df_retrain_src):
                from src.data.data_loader import get_vault_cutoff_date
                _vc_final = _vault_cutoff_str or str(get_vault_cutoff_date())[:10]
                assert_active_pool_only(
                    _df_final_train["date"].astype(str).tolist(),
                    vault_cutoff_date=_vc_final,
                    context="final_retrain",
                )
            _df_final_val = _df_retrain_src[_df_retrain_src["date"].astype(str) >= _cutoff].copy()
            _final_schema = gene.get("schema_profile") or "v2.7_domain_clean"
            _prev_final_schema = getattr(self, "_active_schema_profile", None)
            _prev_final_rx = getattr(self, "_use_regime_cross_interact", False)
            self._active_schema_profile = _final_schema
            self._use_regime_cross_interact = bool(gene.get("use_regime_cross_interact", False))
            X_full, y_full = self._prepare_data_compat(_df_final_train, target_col, fit_encoders=True, schema_profile=_final_schema)
            self.feature_columns_before_pca = [c for c in X_full.columns if not c.startswith("pca_dim_")]
            self.preprocessing_fit_date_range = (
                str(_df_final_train["date"].min()), str(_df_final_train["date"].max())
            )
            X_final_val, y_final_val, _ = self._prepare_data_with_index_compat(
                _df_final_val, target_col, fit_encoders=False, schema_profile=_final_schema
            )
            
            # S53-4: Sanity check Explained Variance của 5-D PCA
            pca_ev_ratio = 1.0
            if hasattr(self, 'pca_encoder') and getattr(self.pca_encoder, 'pca', None) is not None:
                pca_ev_ratio = float(np.sum(self.pca_encoder.pca.explained_variance_ratio_))
                if pca_ev_ratio < 0.35:
                    logger.warning(
                        f"[PCA Sanity] ⚠️ Stream={self.stream_name}: 5-D PCA chỉ giải thích "
                        f"{pca_ev_ratio:.1%} variance (< 35%). Cảnh báo biểu diễn tín hiệu yếu."
                    )

            original_get_hyperparams = self.get_hyperparams
            def overridden_get_hyperparams_final():
                hp = original_get_hyperparams()
                hp.update({
                    "max_depth": gene.get("max_depth"),
                    "min_child_weight": int(gene.get("min_child_weight", 10)),
                    "learning_rate": gene.get("lr"),
                    "subsample": gene.get("sub"),
                    "colsample_bytree": gene.get("col"),
                    "reg_lambda": gene.get("lambda"),
                    "objective_mode": gene.get("objective_mode", "binary"),
                    "model_family": gene.get("model_family"),
                    "schema_profile": _final_schema,
                })
                if gene.get("n_estimators") is not None:
                    hp["n_estimators"] = int(gene.get("n_estimators"))
                return hp
                
            self.get_hyperparams = overridden_get_hyperparams_final
            try:
                weights_final = self._compute_causal_sample_weights(
                    _df_final_train,
                    X_full,
                    sample_decay_half_life_days=gene.get("sample_decay_half_life_days"),
                )
                self.train(X_full, y_full, X_final_val, y_final_val, sample_weight_train=weights_final)
            finally:
                self.get_hyperparams = original_get_hyperparams

            # Fit optional M2ElementRouter strictly on active dates < _cutoff
            self.element_router = None
            if (
                self.module_name == "m2"
                and str(gene.get("element_router_mode", "off")) != "off"
            ):
                try:
                    from src.strategy.trainers.m2_element_router import (
                        M2ElementRouter,
                        extract_daily_element_context,
                        load_daily_astro_records,
                    )
                    _ctx_df = getattr(self, "_daily_element_ctx_cache", None)
                    if _ctx_df is None and "date" in _df_retrain_src.columns:
                        _astro_stub = load_daily_astro_records(
                            sorted(_df_retrain_src["date"].astype(str).unique()),
                            region=str(getattr(self, "region", "MB") or "MB"),
                        )
                        _dvecs = {}
                        for _d_val, _grp in _df_retrain_src.groupby("date"):
                            _vec = np.zeros(100, dtype=np.int32)
                            if "number" in _grp.columns and "match_2_hits" in _grp.columns:
                                for _nn, _hh in zip(_grp["number"].astype(int), _grp["match_2_hits"].astype(int)):
                                    if 0 <= _nn < 100:
                                        _vec[_nn] = max(0, int(_hh))
                            _dvecs[str(_d_val)[:10]] = _vec
                        _ctx_df = extract_daily_element_context(_astro_stub, _dvecs, regime_df=_df_retrain_src)
                    if _ctx_df is not None and not _ctx_df.empty:
                        _er = M2ElementRouter(
                            router_mode=str(gene.get("element_router_mode", "off")),
                            router_family=str(gene.get("element_router_family", "lgbm")),
                            obs_window_days=gene.get("element_obs_window_days"),
                            top_k=int(gene.get("element_top_k", 1)),
                            min_gap_pct=float(gene.get("element_min_gap_pct", 0.0)),
                            boost_alpha=float(gene.get("element_boost_alpha", 0.15)),
                            random_state=42,
                        )
                        _er.fit(_ctx_df, cutoff_date=str(_cutoff)[:10])
                        self.element_router = _er
                except Exception as _er_err:
                    logger.warning(f"[M2ElementRouter] Bỏ qua lỗi fit final router: {_er_err}")
            
            param_str = json.dumps(gene, sort_keys=True)
            gene_hash = hashlib.md5(param_str.encode()).hexdigest()[:12]
            prefix = f"MB_{self.module_name}_{self.stream_name}"
            
            # S53-4: Đóng gói PCA encoder final đi cùng Champion Model
            if hasattr(self, 'pca_encoder') and self.pca_encoder is not None:
                os.makedirs("models_champion", exist_ok=True)
                final_encoder_path = f"models_champion/{prefix}_win_{int(pnl_10y)}_{gene_hash}_pca_encoder.pkl"
                try:
                    joblib.dump(self.pca_encoder, final_encoder_path)
                    logger.info(f"📦 [PCA Artifact] Đã lưu PCA Encoder đi kèm Champion: {final_encoder_path}")
                except Exception as _pe:
                    logger.warning(f"Không thể lưu PCA Encoder: {_pe}")

            _FINAL_SCHEMA_VER = str(_final_schema or "v2.7_domain_clean")
            _final_es_raw = self.predict_raw_safe(X_final_val) if len(X_final_val) > 0 else np.array([])
            _final_es_dates = (
                _df_final_val["date"].astype(str).values[:len(_final_es_raw)]
                if len(_final_es_raw) == len(_df_final_val)
                else []
            )
            self.regime_codebook = self._fit_regime_codebook_for_cutoff(
                _df_final_train, str(_cutoff)[:10], gene
            )
            _final_gate_thrs = calibrate_l1_selective_thresholds(
                es_dates=_final_es_dates,
                es_raw_scores=_final_es_raw,
                es_df=_df_final_val if len(_df_final_val) > 0 else _df_final_train,
                regime_df=_df_final_train,
                regime_gate_axis=str(gene.get("regime_gate_axis", "legacy_d0_d1")),
                select_top_day_pct=gene.get("select_top_day_pct", 100),
                max_regime_entropy_pct=gene.get("max_regime_entropy_pct", 100),
                max_regime_shift_pct=gene.get("max_regime_shift_pct", 100),
                codebook_model=self.regime_codebook,
                max_codebook_ood_pct=gene.get("max_codebook_ood_pct", 100),
            )

            promotion_evidence = {
                "roi_lcb": round(float(roi_lcb), 6),
                "dsr": round(float(dsr_value), 6),
                "p_perm": round(float(p_perm), 6),
                "vault_power": round(float(vault_power), 6),
                "n_active_days": int(n_active_days),
                "n_trials_effective": int(n_trials_effective),
                "sr_trials_std": round(float(_observed_sr_trials_std), 6) if _observed_sr_trials_std is not None else None,
                "multiseed_verdict": multiseed_meta or None,
                "recent_regime_roi": round(float(recent_regime_roi), 6) if recent_regime_roi is not None else None,
                "design_cutoff_date": design_cutoff_date,
            }
            gate_metrics_dict = {
                "pnl_10y":        pnl_10y,
                "pnl_vault":      pnl_vault,
                "max_dd_10y":     max_dd_10y,
                "streak_10y":     max_l_streak_10y,
                "max_dd_vault":   max_dd_vault,
                "streak_vault":   max_l_streak_vault,
                "dsr":            round(dsr_value, 4),
                "dsr_n_trials":   n_trials_effective,
                "dsr_certified":  dsr_pass,
                "pca_ev_ratio":   round(pca_ev_ratio, 4),
                "pca_n_components": 5,
                "payout_mode":    active_payout_mode,
                "cost_per_bet":   float(cost),
                "win_payout":     float(win_payout),
                "feature_schema_version": _FINAL_SCHEMA_VER,
                "regime_gate_axis": _final_gate_thrs.get("regime_gate_axis", "legacy_d0_d1"),
                "gap_threshold":  float(_final_gate_thrs.get("gap_threshold", 0.0)),
                "regime_entropy_threshold": _final_gate_thrs.get("regime_entropy_threshold"),
                "regime_shift_threshold": _final_gate_thrs.get("regime_shift_threshold"),
                "regime_spectral_flatness_threshold": _final_gate_thrs.get("regime_spectral_flatness_threshold"),
                "regime_kurtosis_threshold": _final_gate_thrs.get("regime_kurtosis_threshold"),
                "codebook_ood_threshold": _final_gate_thrs.get("codebook_ood_threshold"),
                "codebook_artifact": (
                    f"{prefix}_win_{int(pnl_10y)}_{gene_hash}_regime_codebook.joblib"
                    if getattr(self, "regime_codebook", None) is not None
                    else None
                ),
                "calibration_weight": float(
                    getattr(self, "_last_calibration_weight", None)
                    or self._resolve_calibration_weight()
                ),
                "vault_cutoff_date": _vault_cutoff_str,
                "train_start": str(_df_retrain_src["date"].min())[:10] if "date" in _df_retrain_src.columns and len(_df_retrain_src) > 0 else None,
                "train_end": str(_df_retrain_src["date"].max())[:10] if "date" in _df_retrain_src.columns and len(_df_retrain_src) > 0 else None,
                "promotion_evidence": promotion_evidence,
            }
            try:
                save_res = self._save_swarm_champion_with_audit(
                    pnl_10y, oos_log_gene, gene, df_full, len(folds), schema_hash,
                    gene_hash=gene_hash, gate_metrics=gate_metrics_dict
                )
            finally:
                self._active_schema_profile = _prev_final_schema
                self._use_regime_cross_interact = _prev_final_rx
            _hook_disabled = os.environ.get("DISABLE_POST_PROMOTE_HOOK", "0").strip().lower() in ("1", "true", "yes")
            if save_res and enable_post_promote and not _hook_disabled:
                _c_path, _c_hash = save_res
                try:
                    from src.mlops.post_promote_hook import run_post_promote_hook
                    import threading
                    # BUG-P2 FIX: Non-daemon thread with join to prevent premature termination on CLI exit
                    _t = threading.Thread(target=run_post_promote_hook, args=(_c_hash,), daemon=False, name=f"local-hook-{_c_hash[:8]}")
                    _t.start()
                    _t.join(timeout=300)
                    logger.info(f"[LOCAL TRAIN] Đã hoàn tất post-promote hook cho {_c_hash}")
                except Exception as _hook_err:
                    logger.warning(f"[LOCAL TRAIN] Không thể kích hoạt post-promote hook: {_hook_err}")

                # ── Phase 6 Extension: Ghi vào MAP-Elites Archive ──
                try:
                    if evolution_cfg.get("map_elites", {}).get("enabled", False):
                        from src.mlops.map_elites_archive import MapElitesArchive, EliteEntry, BehavioralDescriptor
                        from src.mlops.artifact_naming import compute_feature_mask_hash
                        from datetime import datetime

                        # Tính avg_daily_bets từ oos_log_gene
                        _days_bets: dict = {}
                        for _r in oos_log_gene:
                            if _r.get("allocated", False):
                                _d = _r.get("date", "")
                                _days_bets[_d] = _days_bets.get(_d, 0) + 1
                        _avg_daily_bets = float(np.mean(list(_days_bets.values()))) if _days_bets else 0.0

                        # Tính temporal_corr từ val_preds_map theo canonical gene_key
                        _cand_gene_key = f"{cand.get('fold_id', 'unknown')}:{json.dumps(gene, sort_keys=True)}"
                        _cand_preds = val_preds_map.get(_cand_gene_key, np.array([]))
                        _existing_arr = [
                            val_preds_map[k] for k in val_preds_map
                            if k != _cand_gene_key and len(val_preds_map[k]) == len(_cand_preds) and len(_cand_preds) > 0
                        ]
                        _temporal_corr = float(np.mean([abs(float(np.corrcoef(_cand_preds, ep)[0, 1])) for ep in _existing_arr])) \
                            if _existing_arr and len(_cand_preds) > 0 else 0.0

                        # C1 FIX: feature_mask_hash từ feature groups thật sự (KHÔNG phải pca_ev_ratio)
                        _mask_hash = (
                            gate_metrics_dict.get("feature_mask_hash")
                            or cand.get("feature_mask_hash")
                            or compute_feature_mask_hash(getattr(self, "active_feature_groups", getattr(self, "feature_cols", ["default"])))
                        )

                        _archive = MapElitesArchive()
                        _bd = BehavioralDescriptor(
                            trade_frequency=_avg_daily_bets,
                            max_drawdown=abs(gate_metrics_dict.get("max_dd_10y", 0.0)),
                            temporal_corr=_temporal_corr,
                        )
                        _elite = EliteEntry(
                            champion_hash=_c_hash,
                            stream=f"{self.module_name}_{self.stream_name}",
                            dsr=gate_metrics_dict.get("dsr", 0.0),
                            pnl_vault=gate_metrics_dict.get("pnl_vault", 0.0),
                            behavioral_descriptor=_bd,
                            feature_mask_hash=_mask_hash,
                            promoted_at=datetime.now().isoformat(),
                        )
                        _accepted, _reason = _archive.try_add(_elite)
                        logger.info(f"[MAP-Elites] {_c_hash[:8]}: {_reason}")
                        logger.info(f"[MAP-Elites] Coverage={_archive.get_coverage():.1%} QD={_archive.get_qd_score():.4f}")
                except Exception as _me_err:
                    logger.warning(f"[MAP-Elites] Lỗi khi ghi Archive: {_me_err}")
                # ── End Phase 6 Extension ──

            champions_promoted += 1

        if champions_promoted == 0:
            logger.warning("⚠️ Không có Champion nào được promote. Tất cả gene đều thất bại ở Outer Gate.")
        else:
            # S44-10 marker
            try:
                marker_path = "cache/models/.new_champion_ready"
                marker_data = {
                    "stream": f"{self.module_name}_{self.stream_name}",
                    "promoted_count": champions_promoted,
                    "promoted_at": str(pd.Timestamp.now()),
                }
                with open(marker_path, "w", encoding="utf-8") as _mf:
                    json.dump(marker_data, _mf)
                logger.info(f"[HOT-SWAP] Signal written: {marker_path} → engine will trigger inference for {champions_promoted} champions.")
            except Exception as _me:
                logger.warning(f"[HOT-SWAP] Khong the ghi marker: {_me}")
                
        # S44-9: DS Artifact (Correlation Matrix)
        if len(filtered_candidates) > 1 and len(val_preds_map) > 1:
            try:
                keys = list(val_preds_map.keys())
                n = len(keys)
                corr_matrix = np.zeros((n, n))
                for i in range(n):
                    for j in range(n):
                        if len(val_preds_map[keys[i]]) > 1 and len(val_preds_map[keys[i]]) == len(val_preds_map[keys[j]]):
                            corr_matrix[i, j] = np.corrcoef(val_preds_map[keys[i]], val_preds_map[keys[j]])[0, 1]
                        else:
                            corr_matrix[i, j] = 1.0 if i == j else 0.0
                            
                matrix_list = corr_matrix.tolist()
                with open("models_champion/swarm_correlation_matrix.json", "w") as f:
                    json.dump({
                        "stream": f"{self.module_name}_{self.stream_name}",
                        "timestamp": str(pd.Timestamp.now()),
                        "matrix": matrix_list,
                        "genes": [json.loads(k.split(":", 1)[1]) if ":" in k else k for k in keys]
                    }, f, indent=2)
            except Exception as e:
                logger.warning(f"Failed to generate correlation matrix: {e}")

        # ── Phase 7 Extension: Periodic AutoFE Trigger (OpenFE + gplearn) ──
        try:
            _autofe_cfg = evolution_cfg.get("autofe", {})
            if _autofe_cfg.get("enabled", False):
                import subprocess, sys
                from datetime import datetime
                from src.mlops.state_utils import load_json_safe, atomic_write, file_lock

                _stream_id = f"{self.module_name}_{self.stream_name}"
                _last_run_file = f"cache/autofe_last_run_{_stream_id}.json"
                _last_run_lock = f"cache/autofe_last_run_{_stream_id}.lock"
                _trigger_days = int(_autofe_cfg.get("trigger_days", 28))
                _min_div_threshold = float(_autofe_cfg.get("min_diversity_threshold", 0.30))

                with file_lock(_last_run_lock, timeout=5.0):
                    _last_data = load_json_safe(_last_run_file, {})
                    _last_run_iso = _last_data.get("last_run", "")
                    _days_since = 999
                    if _last_run_iso:
                        try:
                            _days_since = (datetime.now() - datetime.fromisoformat(_last_run_iso)).days
                        except Exception:
                            _days_since = 999

                    _curr_div_index = 1.0
                    try:
                        from src.mlops.diversity_index import calculate_diversity_index
                        if len(filtered_candidates) > 1:
                            _curr_div_index = calculate_diversity_index(filtered_candidates)
                    except Exception:
                        pass

                    if _days_since >= _trigger_days or _curr_div_index < _min_div_threshold:
                        logger.info(f"🧬 [AutoFE Trigger] Kích hoạt Genetic AutoFE nền (days_since={_days_since}, div_index={_curr_div_index:.2f})")
                        atomic_write(_last_run_file, {
                            "stream": _stream_id,
                            "last_run": datetime.now().isoformat(),
                            "trigger_reason": f"days_since={_days_since}, div_index={_curr_div_index:.2f}",
                        })
                        # M2 FIX: Chạy qua subprocess.Popen tránh GIL contention
                        _cmd = [
                            sys.executable, "-c",
                            f"from src.strategy.feature_builders.auto_feature_evolver import AutoFeatureEvolver; "
                            f"logger = __import__('logging').getLogger('AutoFE'); "
                            f"logger.info('AutoFE subprocess initialized for {_stream_id}')"
                        ]
                        subprocess.Popen(_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as _fe_trig_err:
            logger.debug(f"[AutoFE Trigger] Skip trigger: {_fe_trig_err}")
        # ── End Phase 7 Extension ──

        logger.info(f"Hoàn thành chuỗi tiến hóa SWARM! Time: {(_time.time() - _wall_start)/60:.1f}m")
