# -*- coding: utf-8 -*-
"""
leakage_scan.py — Empirical Zero-Leakage & Causal Schema Verification (F1-R1 / v2.6_causal).
=================================================================================================
Kiểm định thực chứng trên Feature Matrix 10Y đã rebuild với SCHEMA_VERSION = "v2.6_causal":
1. Zero target columns inside BaseStreamTrainer.get_features() for m1/m2/m3.
2. Feature-target Pearson |corr| on Day T < 0.15 across numeric training features.
3. Empirical MN/MT bleed-over matches strictly causal T-1 (date_lag1), never Day T.
4. Zero duplicate raw {m3_key} aliases co-existing with {m3_key}_current.
5. Non-zero variance (last 60 days std > 0) on regime_dim_4..12.
6. Active & Shadow champions schema compatibility + finite 1-day inference smoke test.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import pathlib
import sqlite3
import sys
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb

from src.data.feature_cache import SCHEMA_VERSION
from src.strategy.feature_builders.lottery_tech_builder import LotteryTechBuilder
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

logger = logging.getLogger("LeakageScan")

ROOT = pathlib.Path(__file__).resolve().parents[2]

FORBIDDEN_TARGET_COLS = {
    "match_2_hits",
    "is_top_2",
    "combo_2_hits",
    "combo_3_hits",
    "match_3_hits",
    "is_top_3",
    "match_2_hits_next_3_days",
    "is_top3_center",
    "match3_center_hits",
    "m8_consensus_hits",
    "is_top3",
    "match3_hits",
    "is_hit",
    "label",
    "target",
}


def apply_model_encode_maps(
    df_slice: pd.DataFrame,
    encode_maps: Optional[Dict[str, Dict[str, Any]]] = None,
) -> pd.DataFrame:
    """Apply sibling encode_maps + deterministic string fallback (Áp dụng mã hóa giống RealityGapEvaluator)."""
    out = df_slice.copy()
    if isinstance(encode_maps, dict):
        for col, mapping in encode_maps.items():
            if col in out.columns and isinstance(mapping, dict):
                out[col] = out[col].astype(str).map(mapping).fillna(-1).astype(float)

    for col in out.columns:
        if col in ("date",):
            continue
        if not pd.api.types.is_numeric_dtype(out[col]):
            uniq = sorted(out[col].astype(str).unique())
            val_map = {v: float(i) for i, v in enumerate(uniq)}
            out[col] = out[col].astype(str).map(val_map).fillna(-1.0).astype(float)
    return out


def prepare_champion_dmatrix_frame(
    day_df: pd.DataFrame,
    booster: Any,
    model_path: str,
) -> tuple[pd.DataFrame, List[str], List[str]]:
    """Build numeric feature DataFrame aligned to model feature_names / feature_names_in_ (Tạo X khớp booster hoặc MultiFamilyModelAdapter)."""
    base_stem = os.path.splitext(model_path)[0]
    fnames = list(getattr(booster, "feature_names", None) or getattr(booster, "feature_names_in_", None) or [])
    if not fnames:
        pre_path = f"{base_stem}_preprocessing.json"
        if os.path.exists(pre_path):
            try:
                pre_meta = json.loads(pathlib.Path(pre_path).read_text(encoding="utf-8"))
                fnames = list(pre_meta.get("selected_features") or pre_meta.get("feature_columns") or [])
            except Exception:
                pass
    enc_path = f"{base_stem}_encode_maps.json"
    pca_path = f"{base_stem}_pca_encoder.pkl"

    encode_maps = None
    if os.path.exists(enc_path):
        with open(enc_path, "r", encoding="utf-8") as ef:
            encode_maps = json.load(ef)

    work = apply_model_encode_maps(day_df, encode_maps=encode_maps)
    cs_expected = [str(f) for f in fnames if str(f).startswith("cs_z_")]
    if cs_expected:
        try:
            from src.strategy.trainers.base_stream_trainer import _append_cross_sectional_day_features
            base_cols = [c[5:] for c in cs_expected if c[5:] in work.columns]
            if base_cols:
                work = _append_cross_sectional_day_features(day_df, work, cols=base_cols)
        except Exception as _cse:
            logger.debug(f"cs_z_* computation skipped for {model_path}: {_cse}")

    rx_expected = [str(f) for f in fnames if str(f).startswith("rx_")]
    if rx_expected:
        try:
            from src.strategy.trainers.base_stream_trainer import _append_regime_cross_interactions
            work = _append_regime_cross_interactions(day_df, work, expected_rx_cols=rx_expected)
        except Exception as _rxe:
            logger.debug(f"rx_* computation skipped for {model_path}: {_rxe}")

    # Sprint 63: Apply shared legacy M2 *-Time compat shim before checking missing_non_pca
    # (Áp dụng shim tương thích cột legacy M2 *-Time từ m2_global_* giống production inference)
    if fnames:
        try:
            from src.strategy.rolling_confidence_gate import apply_m2_legacy_time_compat_shim
            work, _ = apply_m2_legacy_time_compat_shim(work, fnames, fill_pca=False)
        except Exception as _m2e:
            logger.debug(f"M2 compat shim skipped for {model_path}: {_m2e}")

    df_cols = set(work.columns)
    missing_non_pca = [f for f in fnames if not str(f).startswith("pca_dim_") and not str(f).startswith("pca_") and f not in df_cols]
    pca_cols = [f for f in fnames if str(f).startswith("pca_dim_") or str(f).startswith("pca_")]

    if pca_cols and os.path.exists(pca_path):
        try:
            pca_encoder = joblib.load(pca_path)
            raw_feats = [c for c in fnames if c not in pca_cols]
            if all(c in work.columns for c in raw_feats):
                X_raw = work[raw_feats].apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(float)
                pca_vals = pca_encoder.transform(X_raw.values)
                for idx in range(pca_vals.shape[1]):
                    work[f"pca_dim_{idx}"] = pca_vals[:, idx]
        except Exception as _pe:
            logger.debug(f"PCA encoder skipped for {model_path}: {_pe}")

    aligned = {}
    for f in fnames:
        if f in work.columns:
            aligned[f] = pd.to_numeric(work[f], errors="coerce").fillna(0.0).astype(float)
        else:
            # Snapshotted legacy models without sibling PCA file use deterministic zero-filled parity
            aligned[f] = pd.Series(0.0, index=work.index, dtype=float)
    return pd.DataFrame(aligned, index=work.index), missing_non_pca, pca_cols


def _check_no_target_cols(df_cols: List[str]) -> Dict[str, Any]:
    leaks_by_mod: Dict[str, List[str]] = {}
    all_train_feats: List[str] = []
    seen = set()
    for mod in ("m1", "m2", "m3"):
        tr = BaseStreamTrainer.__new__(BaseStreamTrainer)
        tr.module_name = mod
        feats = tr.get_features(df_cols)
        leaked = sorted(c for c in feats if c in FORBIDDEN_TARGET_COLS)
        if leaked:
            leaks_by_mod[mod] = leaked
        for c in feats:
            if c not in seen:
                seen.add(c)
                all_train_feats.append(c)

    return {
        "passed": len(leaks_by_mod) == 0,
        "leaks_by_module": leaks_by_mod,
        "unique_feature_count": len(all_train_feats),
        "all_train_feats": all_train_feats,
    }


def _check_feature_target_corr(
    df: pd.DataFrame,
    train_feats: List[str],
    corr_threshold: float,
) -> Dict[str, Any]:
    target_cols = [t for t in ("match_2_hits", "is_top_2") if t in df.columns]
    if not target_cols or not train_feats:
        return {
            "passed": False,
            "reason": "Missing target column (match_2_hits/is_top_2) or empty feature list",
            "max_abs_corr": None,
            "violations": [],
        }

    # Evaluate correlation on training features actually fed into XGBoost
    numeric_feats = [
        c for c in train_feats
        if c in df.columns and c not in FORBIDDEN_TARGET_COLS and pd.api.types.is_numeric_dtype(df[c])
    ]
    if not numeric_feats:
        return {
            "passed": False,
            "reason": "No numeric feature columns found",
            "max_abs_corr": None,
            "violations": [],
        }

    all_corrs: List[Dict[str, Any]] = []
    violations: List[Dict[str, Any]] = []

    for tcol in target_cols:
        y = pd.to_numeric(df[tcol], errors="coerce").astype(np.float64)
        y_centered = y - y.mean()
        y_norm = np.sqrt(np.nansum(y_centered ** 2))
        if not np.isfinite(y_norm) or y_norm == 0.0:
            continue

        # Compute column-wise Pearson correlation to avoid large dense float64 allocations
        # (Tính tương quan theo từng cột để tránh cấp phát khối float64 lớn gây tràn RAM)
        for col_name in numeric_feats:
            s = pd.to_numeric(df[col_name], errors="coerce").astype(np.float64)
            s_std = s.std(ddof=0)
            if not np.isfinite(s_std) or s_std <= 0.0:
                continue
            corr_val = s.corr(y)
            if corr_val is None or not np.isfinite(corr_val):
                continue
            abs_c = float(abs(corr_val))
            entry = {"feature": col_name, "target": tcol, "corr": round(float(corr_val), 6), "abs_corr": round(abs_c, 6)}
            all_corrs.append(entry)
            if abs_c >= corr_threshold:
                violations.append(entry)

    all_corrs.sort(key=lambda r: r["abs_corr"], reverse=True)
    max_abs = all_corrs[0]["abs_corr"] if all_corrs else 0.0
    return {
        "passed": len(violations) == 0,
        "corr_threshold": corr_threshold,
        "numeric_features_scanned": len(numeric_feats),
        "targets_scanned": target_cols,
        "max_abs_corr": max_abs,
        "top_5_corr": all_corrs[:5],
        "violations": violations[:20],
    }


def _parse_draw_prizes_json(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw:
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _check_mn_mt_t_minus_1(
    df: pd.DataFrame,
    db_path: str,
    is_synthetic: bool,
) -> Dict[str, Any]:
    fe_src = (ROOT / "src" / "strategy" / "feature_engineer.py").read_text(encoding="utf-8")
    source_causal_ok = ("draw_dict_mn.get(date_lag1" in fe_src) and ("draw_dict_mt.get(date_lag1" in fe_src)

    mn_cols = [c for c in df.columns if c.startswith(("mn_dau_", "mn_duoi_", "mt_dau_", "mt_duoi_"))]
    if is_synthetic and not mn_cols:
        return {
            "passed": source_causal_ok,
            "mode": "synthetic_source_only",
            "source_causal_ok": source_causal_ok,
            "dates_verified": 0,
        }

    if not mn_cols:
        return {
            "passed": False,
            "reason": "Expected mn_dau_*/mt_dau_* bleed-over columns missing in Feature Matrix",
            "source_causal_ok": source_causal_ok,
        }

    if not os.path.exists(db_path):
        return {
            "passed": False,
            "reason": f"DB not found for MN/MT empirical check: {db_path}",
            "source_causal_ok": source_causal_ok,
        }

    # Load MN/MT draws in identical row order to FeatureEngineer.build_dataset()
    conn = sqlite3.connect(db_path)
    try:
        mt_rows = conn.execute("SELECT date, all_prizes FROM daily_draws_mt").fetchall()
        mn_rows = conn.execute("SELECT date, all_prizes FROM daily_draws_mn").fetchall()
    finally:
        conn.close()

    draw_dict_mt = {str(d): _parse_draw_prizes_json(p) for d, p in mt_rows if d}
    draw_dict_mn = {str(d): _parse_draw_prizes_json(p) for d, p in mn_rows if d}

    sorted_dates = sorted(str(d) for d in df["date"].unique())
    date_to_idx = {d: i for i, d in enumerate(sorted_dates)}

    # Sample up to 15 recent dates where T and T-1 both exist and differ
    candidate_dates = [
        d for d in reversed(sorted_dates)
        if date_to_idx[d] > 0
        and sorted_dates[date_to_idx[d] - 1] in draw_dict_mn
        and d in draw_dict_mn
    ]

    verified = 0
    same_day_diff_count = 0
    mismatches: List[Dict[str, Any]] = []

    for d in candidate_dates[:15]:
        d_lag1 = sorted_dates[date_to_idx[d] - 1]
        expected_lag1 = LotteryTechBuilder.safe_bleed_over_inject(
            draw_dict_mn.get(d_lag1, {}),
            draw_dict_mt.get(d_lag1, {}),
            is_inference=False,
        )
        same_day_t = LotteryTechBuilder.safe_bleed_over_inject(
            draw_dict_mn.get(d, {}),
            draw_dict_mt.get(d, {}),
            is_inference=False,
        )
        row_slice = df[df["date"] == d].iloc[0]
        date_ok = True
        for k, exp_v in expected_lag1.items():
            actual_v = float(row_slice[k])
            if abs(actual_v - float(exp_v)) > 1e-4:
                date_ok = False
                mismatches.append({"date": d, "date_lag1": d_lag1, "col": k, "actual": actual_v, "expected_lag1": exp_v})
                break
        if date_ok:
            verified += 1
        if any(abs(float(expected_lag1[k]) - float(same_day_t[k])) > 1e-4 for k in expected_lag1):
            same_day_diff_count += 1

    passed = source_causal_ok and verified >= 5 and same_day_diff_count >= 1 and len(mismatches) == 0
    return {
        "passed": passed,
        "source_causal_ok": source_causal_ok,
        "dates_verified": verified,
        "dates_distinct_from_day_t": same_day_diff_count,
        "mismatches": mismatches,
    }


def _check_no_duplicate_m3(df_cols: List[str], df: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    cols_set = set(df_cols)
    dups: List[str] = []
    for c in df_cols:
        if not str(c).endswith("_current"):
            continue
        base = str(c)[:-8]
        if base not in cols_set:
            continue
        # Flag all M3 duplicate aliases or any non-lagged identical column pair (Gắn cờ alias M3 trùng hoặc cặp cột trùng hệt giá trị)
        if base.startswith("m3_") or (df is not None and base in df.columns and df[base].equals(df[c])):
            dups.append(base)
    dups.sort()
    return {"passed": len(dups) == 0, "duplicate_pairs": dups}


def _check_regime_variance(df: pd.DataFrame, region: str, check_parquet: bool) -> Dict[str, Any]:
    dates = sorted(str(d) for d in df["date"].unique()) if "date" in df.columns else []
    tail_dates = dates[-60:] if len(dates) >= 60 else dates
    sub = df[df["date"].isin(tail_dates)] if dates else df
    # Compute regime std across unique days (daily regime columns are constant across 100 numbers within a day)
    if "date" in sub.columns and not sub.empty:
        daily = sub.drop_duplicates(subset=["date"])
    else:
        daily = sub

    reg_stds: Dict[str, float] = {}
    dead: List[str] = []
    missing_cols: List[str] = []
    min_pca_unique = 15 if len(daily) >= 30 else min(15, max(2, len(daily) // 2))
    for i in range(4, 16):
        col = f"regime_dim_{i}"
        if col not in df.columns:
            missing_cols.append(col)
            continue
        series_num = pd.to_numeric(daily[col], errors="coerce")
        std_val = float(series_num.std())
        n_uniq = int(series_num.dropna().nunique())
        reg_stds[col] = round(std_val, 6) if np.isfinite(std_val) else 0.0
        if not np.isfinite(std_val) or std_val <= 1e-6 or (i >= 12 and n_uniq < min_pca_unique):
            dead.append(col)

    parquet_dead: List[str] = []
    if check_parquet:
        reg_pq = ROOT / "cache" / f"regime_stats_12d_{region}.parquet"
        if reg_pq.exists():
            reg_df = pd.read_parquet(reg_pq).sort_values("date").tail(60)
            pq_min_unique = 15 if len(reg_df) >= 30 else min(15, max(2, len(reg_df) // 2))
            for i in range(4, 16):
                col = f"regime_dim_{i}"
                if col in reg_df.columns:
                    p_series = pd.to_numeric(reg_df[col], errors="coerce")
                    p_std = float(p_series.std())
                    p_uniq = int(p_series.dropna().nunique())
                    if not np.isfinite(p_std) or p_std <= 1e-6 or (i >= 12 and p_uniq < pq_min_unique):
                        parquet_dead.append(col)

    passed = (len(missing_cols) == 0) and (len(dead) == 0) and (len(parquet_dead) == 0)
    return {
        "passed": passed,
        "window_days": len(tail_dates),
        "missing_cols": missing_cols,
        "dead_in_matrix": dead,
        "dead_in_parquet": parquet_dead,
        "stds": reg_stds,
    }


def _check_champion_compatibility(df: pd.DataFrame) -> Dict[str, Any]:
    tc_path = ROOT / "config" / "trade_champions.json"
    holdout_path = ROOT / "cache" / "holdout_results.json"
    tc = json.loads(tc_path.read_text(encoding="utf-8")) if tc_path.exists() else {}
    holdout = json.loads(holdout_path.read_text(encoding="utf-8")) if holdout_path.exists() else {}

    model_ids: List[str] = []
    for item in holdout.get("champions", []):
        name = item.get("name")
        if name and name not in model_ids:
            model_ids.append(name)
    for item in tc.get("shadow_models", []):
        name = item.get("model") if isinstance(item, dict) else item
        if name and name not in model_ids:
            model_ids.append(name)

    if not model_ids:
        return {"passed": False, "reason": "No active or shadow champions found", "models": []}

    latest_date = str(df["date"].max())
    day_df = df[df["date"] == latest_date].copy()
    results: List[Dict[str, Any]] = []
    all_ok = True

    for mid in model_ids:
        model_file = None
        for _ext in (".joblib", ".pkl", ".json"):
            cand_mf = ROOT / "models_champion" / f"{mid}{_ext}"
            if cand_mf.exists():
                model_file = cand_mf
                break
        if model_file is None:
            all_ok = False
            results.append({"model": mid, "passed": False, "reason": "Model file missing"})
            continue

        if str(model_file).lower().endswith((".joblib", ".pkl")):
            booster = joblib.load(str(model_file))
        else:
            booster = xgb.Booster()
            booster.load_model(str(model_file))
        X_day, missing_non_pca, pca_cols = prepare_champion_dmatrix_frame(day_df, booster, str(model_file))
        if hasattr(booster, "predict_proba"):
            raw_p = booster.predict_proba(X_day)
            preds = raw_p[:, 1] if getattr(raw_p, "ndim", 1) == 2 else np.asarray(raw_p, dtype=np.float64)
        else:
            preds = booster.predict(xgb.DMatrix(X_day))

        all_finite = bool(len(preds) > 0 and np.all(np.isfinite(preds)))
        in_unit = bool(all_finite and np.all((preds >= 0.0) & (preds <= 1.0)))
        std_val = float(np.std(preds)) if len(preds) > 0 else 0.0
        non_degenerate = std_val > 1e-9
        ok = (len(missing_non_pca) == 0) and all_finite and in_unit and non_degenerate
        if not ok:
            all_ok = False
        fnames_cnt = len(list(getattr(booster, "feature_names", None) or getattr(booster, "feature_names_in_", None) or []))
        results.append({
            "model": mid,
            "passed": ok,
            "n_features": fnames_cnt,
            "n_pca_features": len(pca_cols),
            "missing_non_pca": missing_non_pca,
            "latest_date": latest_date,
            "proba_min": round(float(np.min(preds)), 6),
            "proba_max": round(float(np.max(preds)), 6),
            "proba_std": round(std_val, 6),
        })

    return {"passed": all_ok, "models": results}


def run_leakage_scan(
    region: str = "MB",
    df: Optional[pd.DataFrame] = None,
    db_path: str = "dinhso.db",
    check_champions: bool = True,
    corr_threshold: float = 0.15,
) -> Dict[str, Any]:
    """Run all empirical zero-leakage & schema compatibility checks (Chạy toàn bộ kiểm định chống rò rỉ)."""
    is_synthetic = df is not None
    if df is None:
        df = FeatureEngineer.build_dataset(region_code=region, mode="train", use_cache=True)

    df_cols = list(df.columns)
    c1 = _check_no_target_cols(df_cols)
    train_feats = c1.pop("all_train_feats", [])
    c2 = _check_feature_target_corr(df, train_feats, corr_threshold=corr_threshold)
    c3 = _check_mn_mt_t_minus_1(df, db_path=db_path, is_synthetic=is_synthetic)
    c4 = _check_no_duplicate_m3(df_cols, df=df)
    c5 = _check_regime_variance(df, region=region, check_parquet=not is_synthetic)

    checks: Dict[str, Any] = {
        "no_target_cols_in_features": c1,
        "day_t_feature_target_corr": c2,
        "mn_mt_t_minus_1_bleedover": c3,
        "no_duplicate_m3_aliases": c4,
        "regime_dim_4_12_variance": c5,
    }
    if check_champions:
        checks["champion_schema_compatibility"] = _check_champion_compatibility(df)

    all_passed = all(bool(v.get("passed")) for v in checks.values())
    return {
        "passed": all_passed,
        "schema_version": SCHEMA_VERSION,
        "region": region,
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "min_date": str(df["date"].min()) if "date" in df.columns and not df.empty else None,
        "max_date": str(df["date"].max()) if "date" in df.columns and not df.empty else None,
        "checks": checks,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Empirical Zero-Leakage Scan on v2.6_causal Feature Matrix")
    parser.add_argument("--all", action="store_true", help="Run all empirical checks including champion inference parity")
    parser.add_argument("--region", default="MB", help="Target region (default: MB)")
    parser.add_argument("--corr-threshold", type=float, default=0.15, help="Max allowed |corr(X, y)| on Day T")
    parser.add_argument("--json", action="store_true", help="Output raw JSON report")
    args = parser.parse_args(argv)

    res = run_leakage_scan(
        region=args.region,
        check_champions=True,
        corr_threshold=args.corr_threshold,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        status = "PASS" if res["passed"] else "FAIL"
        print(f"=== ZERO-LEAKAGE SCAN [{status}] schema={res['schema_version']} rows={res['rows']} cols={res['cols']} ===")
        for name, chk in res["checks"].items():
            mark = "PASS" if chk.get("passed") else "FAIL"
            extra = ""
            if name == "day_t_feature_target_corr":
                extra = f" (max_abs_corr={chk.get('max_abs_corr')}, scanned={chk.get('numeric_features_scanned')})"
            elif name == "mn_mt_t_minus_1_bleedover":
                extra = f" (dates_verified={chk.get('dates_verified')}, distinct_from_T={chk.get('dates_distinct_from_day_t')})"
            elif name == "champion_schema_compatibility":
                extra = f" (models={len(chk.get('models', []))})"
            print(f"  [{mark}] {name}{extra}")
        if not res["passed"]:
            print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
