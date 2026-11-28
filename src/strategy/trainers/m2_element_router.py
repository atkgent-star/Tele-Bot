# -*- coding: utf-8 -*-
"""
m2_element_router.py — Adaptive M2 5-Element Contextual Router (Sprint 60 T-60-05).
======================================================================================
Phủ đủ 100/100 số qua ánh xạ Ngũ Hành Hà Đồ (Thủy 1/6, Hỏa 2/7, Mộc 3/8, Kim 4/9, Thổ 0/5),
trích xuất ngữ cảnh Thời Không nhân quả (9 cung Kỳ Môn + Bát Tự 4 trụ + Tử Vi + Regime
+ rolling 7d/14d/30d của 5 Hành) và học trên cửa sổ quan sát động (obs_window_days)
để Agent M2 tự tối ưu chiến lược chọn Hành qua Optuna (Zero-Hardcode).
"""
from __future__ import annotations

from collections import Counter
import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

import joblib
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

ELEMENTS: tuple[str, ...] = ("Kim", "Moc", "Thuy", "Hoa", "Tho")
EL_IDX: Dict[str, int] = {e: i for i, e in enumerate(ELEMENTS)}

HADO_DIGIT_TO_ELEMENT: Dict[int, str] = {
    0: "Tho",
    5: "Tho",
    1: "Thuy",
    6: "Thuy",
    2: "Hoa",
    7: "Hoa",
    3: "Moc",
    8: "Moc",
    4: "Kim",
    9: "Kim",
}

_QIMEN_EL_NORM = {
    "jin": "Kim",
    "kim": "Kim",
    "mu": "Moc",
    "moc": "Moc",
    "shui": "Thuy",
    "thuy": "Thuy",
    "huo": "Hoa",
    "hoa": "Hoa",
    "tu": "Tho",
    "tho": "Tho",
}
_PALACE_TO_EL = {
    1: "Thuy",
    2: "Tho",
    3: "Moc",
    4: "Moc",
    5: "Tho",
    6: "Kim",
    7: "Kim",
    8: "Tho",
    9: "Hoa",
}

_STEM_EL = {
    "甲": "Moc", "乙": "Moc", "丙": "Hoa", "丁": "Hoa", "戊": "Tho",
    "己": "Tho", "庚": "Kim", "辛": "Kim", "壬": "Thuy", "癸": "Thuy",
    "Giáp": "Moc", "Ất": "Moc", "Bính": "Hoa", "Đinh": "Hoa", "Mậu": "Tho",
    "Kỷ": "Tho", "Canh": "Kim", "Tân": "Kim", "Nhâm": "Thuy", "Quý": "Thuy",
}
_BRANCH_EL = {
    "子": "Thuy", "丑": "Tho", "寅": "Moc", "卯": "Moc", "辰": "Tho", "巳": "Hoa",
    "午": "Hoa", "未": "Tho", "申": "Kim", "酉": "Kim", "戌": "Tho", "亥": "Thuy",
    "Tý": "Thuy", "Sửu": "Tho", "Dần": "Moc", "Mão": "Moc", "Thìn": "Tho", "Tỵ": "Hoa",
    "Ngọ": "Hoa", "Mùi": "Tho", "Thân": "Kim", "Dậu": "Kim", "Tuất": "Tho", "Hợi": "Thuy",
}

_CYCLE = {
    "Moc": {"SinhXuat": "Hoa", "SinhNhap": "Thuy", "KhacXuat": "Tho", "KhacNhap": "Kim"},
    "Hoa": {"SinhXuat": "Tho", "SinhNhap": "Moc", "KhacXuat": "Kim", "KhacNhap": "Thuy"},
    "Tho": {"SinhXuat": "Kim", "SinhNhap": "Hoa", "KhacXuat": "Thuy", "KhacNhap": "Moc"},
    "Kim": {"SinhXuat": "Thuy", "SinhNhap": "Tho", "KhacXuat": "Moc", "KhacNhap": "Hoa"},
    "Thuy": {"SinhXuat": "Moc", "SinhNhap": "Kim", "KhacXuat": "Hoa", "KhacNhap": "Tho"},
}
_WUXING_REL_CODE: Dict[Tuple[str, str], int] = {}
for _e1 in ELEMENTS:
    _WUXING_REL_CODE[(_e1, _e1)] = 0
    for _code, _rname in ((1, "SinhNhap"), (2, "SinhXuat"), (-1, "KhacXuat"), (-2, "KhacNhap")):
        _WUXING_REL_CODE[(_e1, _CYCLE[_e1][_rname])] = _code

_HADO_MASKS: Dict[str, np.ndarray] = {
    e: np.array([1 if HADO_DIGIT_TO_ELEMENT[n % 10] == e else 0 for n in range(100)], dtype=bool)
    for e in ELEMENTS
}


def _safe_json_dict(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


_ASTRO_PARQUET_CACHE: Dict[Tuple[str, float], Dict[Tuple[str, str], Dict[str, Any]]] = {}


def load_daily_astro_records(
    dates: Sequence[str],
    region: str = "MB",
    parquet_path: str = "docs/data/regional_astro_cache.parquet",
) -> List[Dict[str, Any]]:
    """Load cached Bazi/Qimen/Ziwei records per date from regional_astro_cache.parquet.
    (Nạp dữ liệu Bát Tự / Kỳ Môn / Tử Vi thật theo ngày từ parquet, có cache theo mtime và fallback rỗng an toàn.)
    """
    norm_dates = [str(d)[:10] for d in (dates or []) if str(d).strip()]
    if not norm_dates:
        return []
    reg_u = str(region or "MB").strip().upper() or "MB"
    pq_abs = os.path.abspath(parquet_path)

    lookup: Optional[Dict[Tuple[str, str], Dict[str, Any]]] = None
    if os.path.isfile(pq_abs):
        try:
            mtime = float(os.path.getmtime(pq_abs))
            cache_key = (pq_abs, mtime)
            lookup = _ASTRO_PARQUET_CACHE.get(cache_key)
            if lookup is None:
                df_pq = pd.read_parquet(
                    pq_abs,
                    columns=["date", "region", "bazi_features", "qimen_features", "ziwei_features"],
                )
                built: Dict[Tuple[str, str], Dict[str, Any]] = {}
                if df_pq is not None and not df_pq.empty:
                    for _, row in df_pq.iterrows():
                        d10 = str(row.get("date", ""))[:10]
                        if not d10:
                            continue
                        r_code = str(row.get("region", "MB") or "MB").strip().upper()
                        built[(r_code, d10)] = {
                            "date": d10,
                            "bazi_features": _safe_json_dict(row.get("bazi_features")),
                            "qimen_features": _safe_json_dict(row.get("qimen_features")),
                            "ziwei_features": _safe_json_dict(row.get("ziwei_features")),
                        }
                _ASTRO_PARQUET_CACHE.clear()
                _ASTRO_PARQUET_CACHE[cache_key] = built
                lookup = built
        except Exception as exc:
            logger.debug(f"[M2AstroCache] Fallback stub for {pq_abs}: {exc}")
            lookup = None

    records: List[Dict[str, Any]] = []
    for d10 in norm_dates:
        rec = lookup.get((reg_u, d10)) if lookup is not None else None
        if rec is None:
            records.append({
                "date": d10,
                "bazi_features": {},
                "qimen_features": {},
                "ziwei_features": {},
            })
        else:
            records.append(rec)
    return records


def _parse_pillar_els(p_val: Any) -> Tuple[Optional[str], Optional[str]]:
    if isinstance(p_val, str) and len(p_val) >= 2:
        return _STEM_EL.get(p_val[0]), _BRANCH_EL.get(p_val[1])
    if isinstance(p_val, dict):
        return _STEM_EL.get(str(p_val.get("stem", ""))), _BRANCH_EL.get(str(p_val.get("branch", "")))
    return None, None


def extract_daily_element_context(
    astro_rows: Sequence[Dict[str, Any]],
    draws_vec: Optional[Dict[str, np.ndarray]] = None,
    regime_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Extract strictly causal per-day 5-element context features & targets.
    (Trích xuất ngữ cảnh Thời Không 5 Hành nhân quả từng ngày: 9 cung Kỳ Môn, Bát Tự 4 trụ,
    Tử Vi, Regime 0..5 và rolling 7d/14d/30d multi-hit của 5 Hành tính TRƯỚC ngày T.)
    """
    draws_map = draws_vec or {}
    reg_map: Dict[str, Dict[str, float]] = {}
    if regime_df is not None and not regime_df.empty and "date" in regime_df.columns:
        reg_cols = [f"regime_dim_{i}" for i in range(6) if f"regime_dim_{i}" in regime_df.columns]
        if reg_cols:
            for _, r in regime_df.drop_duplicates("date").iterrows():
                ds = str(r["date"])[:10]
                reg_map[ds] = {c: float(r[c]) if pd.notna(r[c]) else 0.0 for c in reg_cols}

    sorted_astro = sorted(list(astro_rows or []), key=lambda x: str(x.get("date", ""))[:10])
    out_rows: List[Dict[str, Any]] = []
    hist_el_hits: List[Dict[str, float]] = []

    for a_row in sorted_astro:
        d_str = str(a_row.get("date", ""))[:10]
        if not d_str:
            continue

        row: Dict[str, Any] = {"date": d_str}
        bz = _safe_json_dict(a_row.get("bazi_features"))
        pillars = bz.get("pillars", bz.get("data", bz))
        p_els: Dict[str, Optional[str]] = {}
        el_count_4p: Counter = Counter()
        for pname in ("year", "month", "day", "hour"):
            s_el, b_el = _parse_pillar_els(pillars.get(pname) if isinstance(pillars, dict) else None)
            p_els[f"{pname}_s"] = s_el
            p_els[f"{pname}_b"] = b_el
            if s_el:
                el_count_4p[s_el] += 1
            if b_el:
                el_count_4p[b_el] += 1

        qm = _safe_json_dict(a_row.get("qimen_features"))
        qd = qm.get("data", qm) if isinstance(qm.get("data", qm), dict) else qm
        palaces = qd.get("palaces", {}) if isinstance(qd, dict) else {}
        zf_gong = int(qd.get("zhiFuGong", 0) or 0)
        zs_gong = int(qd.get("zhiShiGong", 0) or 0)
        row["qm_ju"] = float(qd.get("juNumber", 0) or 0)
        row["qm_dun"] = 1.0 if str(qd.get("dunType", "")).lower() == "yang" else -1.0
        row["qm_zf_el"] = float(EL_IDX.get(_PALACE_TO_EL.get(zf_gong, ""), -1))
        row["qm_zs_el"] = float(EL_IDX.get(_PALACE_TO_EL.get(zs_gong, ""), -1))

        el_qm_score_sum: Counter = Counter()
        el_qm_score_max: Dict[str, float] = {e: -9.0 for e in ELEMENTS}
        el_qm_daji: Counter = Counter()
        el_qm_daxiong: Counter = Counter()
        el_qm_kw: Counter = Counter()
        el_qm_ma: Counter = Counter()

        if isinstance(palaces, dict):
            for g_str, pinfo in palaces.items():
                if not isinstance(pinfo, dict):
                    continue
                el_raw = str(pinfo.get("element", "")).lower()
                g_int = int(g_str) if str(g_str).isdigit() else 0
                el = _QIMEN_EL_NORM.get(el_raw) or _PALACE_TO_EL.get(g_int)
                if el not in EL_IDX:
                    continue
                sc = float(pinfo.get("jiXiongScore", 0.0) or 0.0)
                el_qm_score_sum[el] += sc
                if sc > el_qm_score_max[el]:
                    el_qm_score_max[el] = sc
                lvl = str(pinfo.get("jiXiongLevel", "")).lower()
                if "da_ji" in lvl:
                    el_qm_daji[el] += 1
                if "da_xiong" in lvl:
                    el_qm_daxiong[el] += 1
                if pinfo.get("isKongWang"):
                    el_qm_kw[el] += 1
                if pinfo.get("hasMaStar"):
                    el_qm_ma[el] += 1

        zw = _safe_json_dict(a_row.get("ziwei_features"))
        zd = zw.get("data", zw) if isinstance(zw.get("data", zw), dict) else zw
        zw_el_score: Counter = Counter()
        z_pals = zd.get("palaces", []) if isinstance(zd, dict) else []
        if isinstance(z_pals, list):
            for idx_p, zp in enumerate(z_pals):
                if isinstance(zp, dict):
                    stars = zp.get("majorStars", [])
                    el_p = ELEMENTS[idx_p % 5]
                    zw_el_score[el_p] += len(stars) if isinstance(stars, list) else 0

        try:
            dt = pd.Timestamp(d_str)
            row["month"] = float(dt.month)
            row["dow"] = float(dt.dayofweek)
        except Exception:
            row["month"] = 1.0
            row["dow"] = 0.0

        row["day_s_el"] = float(EL_IDX.get(p_els.get("day_s") or "", -1))
        row["day_b_el"] = float(EL_IDX.get(p_els.get("day_b") or "", -1))
        row["month_b_el"] = float(EL_IDX.get(p_els.get("month_b") or "", -1))

        # Regime dims 0..5
        r_vals = reg_map.get(d_str, {})
        for k in range(6):
            row[f"regime_dim_{k}"] = float(r_vals.get(f"regime_dim_{k}", 0.0))

        # Strictly causal rolling 7d/14d/30d element hit rates queried BEFORE Day T outcome
        for e in ELEMENTS:
            row[f"bz_cnt_{e}"] = float(el_count_4p[e])
            row[f"rel_day_s_{e}"] = float(_WUXING_REL_CODE.get((e, p_els["day_s"]), 0)) if p_els.get("day_s") else 0.0
            row[f"rel_day_b_{e}"] = float(_WUXING_REL_CODE.get((e, p_els["day_b"]), 0)) if p_els.get("day_b") else 0.0
            row[f"rel_mon_b_{e}"] = float(_WUXING_REL_CODE.get((e, p_els["month_b"]), 0)) if p_els.get("month_b") else 0.0
            row[f"qm_sum_{e}"] = float(el_qm_score_sum[e])
            row[f"qm_max_{e}"] = float(el_qm_score_max[e] if el_qm_score_max[e] > -9.0 else 0.0)
            row[f"qm_daji_{e}"] = float(el_qm_daji[e])
            row[f"qm_daxiong_{e}"] = float(el_qm_daxiong[e])
            row[f"qm_kw_{e}"] = float(el_qm_kw[e])
            row[f"qm_ma_{e}"] = float(el_qm_ma[e])
            row[f"zw_stars_{e}"] = float(zw_el_score[e])

            for win in (7, 14, 30):
                sl = hist_el_hits[-win:]
                row[f"el_hr_{win}d_{e}"] = float(np.mean([h[e] for h in sl]) / 20.0) if sl else 0.27

        # Targets + post-query update (ONLY from past/closed draws; missing/zero vector on inference day)
        vec = draws_map.get(d_str)
        day_el_hits: Dict[str, float] = {}
        if vec is not None and len(vec) == 100 and int(np.sum(vec)) > 0:
            vec_arr = np.asarray(vec, dtype=np.float64)
            for e in ELEMENTS:
                h_cnt = float(vec_arr[_HADO_MASKS[e]].sum())
                row[f"y_hits_{e}"] = h_cnt
                row[f"y_hr_{e}"] = h_cnt / 20.0
                day_el_hits[e] = h_cnt
            hist_el_hits.append(day_el_hits)
        else:
            for e in ELEMENTS:
                row[f"y_hits_{e}"] = np.nan
                row[f"y_hr_{e}"] = np.nan

        out_rows.append(row)

    return pd.DataFrame(out_rows)


class _ConstantElementPredictor:
    """Picklable constant fallback predictor when an element target has zero variance in a window."""

    def __init__(self, value: float = 0.27):
        self.value = float(value)

    def predict(self, X: Any) -> np.ndarray:
        return np.full(len(X), self.value, dtype=np.float64)


class M2ElementRouter:
    """Adaptive 5-Element Contextual Router trained strictly on trailing causal window."""

    def __init__(
        self,
        router_mode: str = "off",
        router_family: str = "lgbm",
        obs_window_days: Optional[int] = None,
        top_k: int = 1,
        min_gap_pct: float = 0.0,
        boost_alpha: float = 0.15,
        random_state: int = 42,
    ):
        self.router_mode = str(router_mode or "off").strip().lower()
        self.router_family = str(router_family or "lgbm").strip().lower()
        self.obs_window_days = int(obs_window_days) if obs_window_days is not None else None
        self.top_k = max(1, min(2, int(top_k)))
        self.min_gap_pct = float(min_gap_pct or 0.0)
        self.boost_alpha = float(boost_alpha if boost_alpha is not None else 0.15)
        self.random_state = int(random_state)

        self.models_: Dict[str, Any] = {}
        self.feature_cols_: List[str] = []
        self.gap_threshold_: float = 0.0
        self.train_row_count_: int = 0
        self.max_train_date_: str = ""

    def _make_base_estimator(self, n_rows: int):
        fam = self.router_family
        if fam == "lgbm" and n_rows >= 20:
            try:
                from lightgbm import LGBMRegressor
                return LGBMRegressor(
                    n_estimators=60,
                    max_depth=2,
                    num_leaves=4,
                    learning_rate=0.05,
                    min_child_samples=max(5, min(20, n_rows // 5)),
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_lambda=3.0,
                    random_state=self.random_state,
                    n_jobs=1,
                    verbose=-1,
                )
            except Exception:
                pass
        if fam == "catboost" and n_rows >= 20:
            try:
                from catboost import CatBoostRegressor
                return CatBoostRegressor(
                    iterations=80,
                    depth=3,
                    learning_rate=0.05,
                    l2_leaf_reg=5.0,
                    random_seed=self.random_state,
                    thread_count=1,
                    allow_writing_files=False,
                    verbose=0,
                )
            except Exception:
                pass
        from sklearn.linear_model import Ridge
        return Ridge(alpha=10.0)

    def _predict_single_model(self, est: Any, X: pd.DataFrame) -> np.ndarray:
        if type(est).__name__.startswith("CatBoost"):
            return np.asarray(est.predict(X, thread_count=1), dtype=np.float64)
        try:
            if hasattr(est, "set_params") and "n_jobs" in est.get_params():
                est.set_params(n_jobs=1)
        except Exception:
            pass
        return np.asarray(est.predict(X), dtype=np.float64)

    def fit(self, daily_ctx_df: pd.DataFrame, cutoff_date: Optional[str] = None) -> "M2ElementRouter":
        if self.router_mode == "off" or daily_ctx_df is None or daily_ctx_df.empty:
            return self

        work = daily_ctx_df.copy()
        work["date"] = work["date"].astype(str).str.slice(0, 10)
        work = work.sort_values("date", kind="mergesort")
        if cutoff_date:
            work = work[work["date"] < str(cutoff_date)[:10]]

        target_cols = [f"y_hr_{e}" for e in ELEMENTS]
        work = work.dropna(subset=[c for c in target_cols if c in work.columns])
        if self.obs_window_days is not None and len(work) > self.obs_window_days:
            work = work.iloc[-self.obs_window_days:]

        if work.empty:
            return self

        self.train_row_count_ = len(work)
        self.max_train_date_ = str(work["date"].iloc[-1])
        self.feature_cols_ = [
            c for c in work.columns
            if c != "date" and not str(c).startswith("y_") and pd.api.types.is_numeric_dtype(work[c])
        ]
        X_all = work[self.feature_cols_].apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(np.float64)

        # Calibrate gap_threshold strictly on ES slice if min_gap_pct > 0
        self.gap_threshold_ = 0.0
        if self.min_gap_pct > 0.0 and len(work) >= 20:
            n_es = max(5, int(len(work) * 0.15))
            n_fit = len(work) - n_es
            if n_fit >= 10:
                X_fit, X_es = X_all.iloc[:n_fit], X_all.iloc[n_fit:]
                es_scores = np.zeros((n_es, len(ELEMENTS)), dtype=np.float64)
                for ei, el in enumerate(ELEMENTS):
                    y_fit = pd.to_numeric(work[f"y_hr_{el}"].iloc[:n_fit], errors="coerce").fillna(0.27).values
                    if len(y_fit) < 2 or float(np.std(y_fit)) < 1e-12:
                        es_scores[:, ei] = float(np.mean(y_fit)) if len(y_fit) else 0.27
                    else:
                        est_es = self._make_base_estimator(n_fit)
                        est_es.fit(X_fit, y_fit)
                        es_scores[:, ei] = self._predict_single_model(est_es, X_es)
                es_sorted = np.sort(es_scores, axis=1)
                es_gaps = es_sorted[:, -1] - es_sorted[:, -2]
                self.gap_threshold_ = float(np.percentile(es_gaps, min(99.0, max(0.0, self.min_gap_pct))))

        # Refit on full trailing window (< cutoff_date)
        self.models_ = {}
        for el in ELEMENTS:
            y_el = pd.to_numeric(work[f"y_hr_{el}"], errors="coerce").fillna(0.27).values
            if len(y_el) < 2 or float(np.std(y_el)) < 1e-12:
                self.models_[el] = _ConstantElementPredictor(float(np.mean(y_el)) if len(y_el) else 0.27)
            else:
                est = self._make_base_estimator(len(work))
                est.fit(X_all, y_el)
                self.models_[el] = est
        return self

    def predict_day(self, day_ctx_row: Any) -> Dict[str, Any]:
        if not self.models_ or not self.feature_cols_:
            scores = {e: 0.27 for e in ELEMENTS}
            return {
                "scores_by_el": scores,
                "top_elements": list(ELEMENTS[: self.top_k]),
                "element_gap12": 0.0,
                "gap_pass": True,
            }

        if isinstance(day_ctx_row, pd.DataFrame):
            row_df = day_ctx_row.iloc[:1].reindex(columns=self.feature_cols_, fill_value=0.0)
        elif isinstance(day_ctx_row, pd.Series):
            row_df = pd.DataFrame([{c: day_ctx_row.get(c, 0.0) for c in self.feature_cols_}])
        elif isinstance(day_ctx_row, dict):
            row_df = pd.DataFrame([{c: day_ctx_row.get(c, 0.0) for c in self.feature_cols_}])
        else:
            row_df = pd.DataFrame(np.zeros((1, len(self.feature_cols_))), columns=self.feature_cols_)

        X_day = row_df.apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(np.float64)
        scores_by_el = {
            el: float(self._predict_single_model(self.models_[el], X_day)[0])
            for el in ELEMENTS
        }
        ordered = sorted(scores_by_el.items(), key=lambda kv: kv[1], reverse=True)
        top_elements = [kv[0] for kv in ordered[: self.top_k]]
        gap12 = float(ordered[0][1] - ordered[1][1]) if len(ordered) >= 2 else 0.0
        gap_pass = True if self.min_gap_pct <= 0.0 else (gap12 >= float(self.gap_threshold_))
        return {
            "scores_by_el": scores_by_el,
            "top_elements": top_elements,
            "element_gap12": gap12,
            "gap_pass": bool(gap_pass),
        }

    def apply_to_number_scores(
        self,
        numbers: Sequence[Any],
        raw_scores: np.ndarray,
        day_pred: Optional[Dict[str, Any]],
    ) -> Tuple[np.ndarray, bool, str]:
        scores = np.asarray(raw_scores, dtype=np.float64).copy()
        if self.router_mode == "off" or not day_pred:
            return scores, True, "OK"

        if not day_pred.get("gap_pass", True):
            return scores, False, "ELEMENT_ROUTER_MISMATCH"

        top_els = set(day_pred.get("top_elements") or [])
        if not top_els:
            return scores, True, "OK"

        nums_int = [int(n) % 100 for n in numbers]
        in_el_mask = np.array([HADO_DIGIT_TO_ELEMENT[n % 10] in top_els for n in nums_int], dtype=bool)

        if self.router_mode == "agreement_gate":
            if len(scores) == 0:
                return scores, False, "ELEMENT_ROUTER_MISMATCH"
            top1_idx = int(np.argmax(scores))
            if not bool(in_el_mask[top1_idx]):
                return scores, False, "ELEMENT_ROUTER_MISMATCH"
            return scores, True, "OK"

        if self.router_mode == "soft_boost":
            sc_std = float(np.std(scores)) if len(scores) > 1 else 1.0
            boost = self.boost_alpha * (sc_std if sc_std > 1e-9 else 1.0)
            scores[in_el_mask] += boost
            return scores, True, "OK"

        if self.router_mode == "hard_filter":
            if np.any(in_el_mask):
                scores[~in_el_mask] = -1e9
                return scores, True, "OK"
            return scores, False, "ELEMENT_ROUTER_MISMATCH"

        return scores, True, "OK"

    def save(self, path: str) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        joblib.dump(self, path, compress=3)
        return path

    @classmethod
    def load(cls, path: str) -> "M2ElementRouter":
        return joblib.load(path)
