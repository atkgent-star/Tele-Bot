"""
Sprint 59 Phase 2 (T-59-B1): Independent Domain & ML Backtest vs Random Gate.
(Backtest đối chứng độc lập M1, M2, M3 trên ma trận v2.7_domain_clean so với phân phối chọn ngẫu nhiên.)

Implements AC-RC-B01, AC-RC-B02, AC-RC-B03, AC-RC-B04, AC-RC-020, AC-RC-022:
- Pre-registered 12 hypotheses (H01..H12) matching docs/analysis/features/m1-m2-m3-hypotheses.md
- Design freeze design_cutoff_date from config/evolution_engine.yaml (default 2026-09-25)
- MDE calculation per window under OFFLINE payouts (match2 115/400, top2 10/700)
- Monte Carlo / Permutation random null (>= 2,000 trials matched on exact daily ticket counts)
- Holm-Bonferroni multiple-testing correction (holm_adjust)
- Direct A/B comparison of Clean Single-Stage ML on v2.6_causal vs v2.7_domain_clean across all 6 streams
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.strategy.evolutionary_gym import get_payout_config
from src.strategy.trainers.daily_ranker import DailyRankerClassifierAdapter

PRE_REGISTERED_HYPOTHESES = {
    "H01": {"module": "m1", "target": "match2", "name": "M1_nhip_zscore_reversion"},
    "H02": {"module": "m1", "target": "match2", "name": "M1_momentum_freq_ratio"},
    "H03": {"module": "m1", "target": "match2", "name": "M1_g1_db_shadow_bleed"},
    "H04": {"module": "m1", "target": "both",   "name": "M1_clean_single_stage_ml"},
    "H05": {"module": "m2", "target": "match2", "name": "M2_num_element_day_sinh"},
    "H06": {"module": "m2", "target": "match2", "name": "M2_qimen_palace_confluence"},
    "H07": {"module": "m2", "target": "match2", "name": "M2_ziwei_bazi_combined"},
    "H08": {"module": "m2", "target": "both",   "name": "M2_clean_single_stage_ml"},
    "H09": {"module": "m3", "target": "match2", "name": "M3_wx_bong_duong_pair"},
    "H10": {"module": "m3", "target": "both",   "name": "M3_confluence_ge3"},
    "H11": {"module": "m3", "target": "top2",   "name": "M3_ls_dau_cuoi_mh_quebien"},
    "H12": {"module": "m3", "target": "both",   "name": "M3_clean_single_stage_ml"},
}

SPRINT59_NEW_M1_COLS = [
    "mn_head_for_num", "mn_tail_for_num", "mt_head_for_num", "mt_tail_for_num",
    "mn_exact_hit_num", "mt_exact_hit_num", "nhip_mean", "nhip_std",
    "nhip_zscore", "freq_14", "freq_60", "freq_ratio_7_30", "is_g1_bridge",
]
SPRINT59_NEW_M2_COLS = [
    "m2_num_rel_day_binhhoa", "m2_num_rel_day_sinhnhap", "m2_num_rel_day_sinhxuat",
    "m2_num_rel_day_khacnhap", "m2_num_rel_day_khacxuat", "m2_qm_in_zhifu_palace",
    "m2_qm_in_zhishi_palace", "m2_qm_in_kongwang", "m2_ziwei_major_star_score",
]
SPRINT59_NEW_M3_COLS = [
    "m3_WX_Bong_Duong", "m3_LS_Dau_Cuoi", "m3_LS_Ghep_Tam", "m3_MH_Ghep_Que",
    "m3_MH_Que_Bien", "m3_confluence_count", "m3_weighted_wr7", "m3_weighted_wr30",
]
ALL_SPRINT59_NEW_COLS = set(SPRINT59_NEW_M1_COLS + SPRINT59_NEW_M2_COLS + SPRINT59_NEW_M3_COLS)

META_COLS = {
    "date", "number", "is_inference", "year", "draw_year", "calendar_year",
    "match_2_hits", "match_2_hits_next_3_days", "is_top_2", "match_3_hits",
    "is_top_3", "combo_2_hits", "combo_3_hits", "m8_consensus_hits",
    "number_3d", "center", "last2", "is_top3", "match3_hits",
    "is_top3_center", "match3_center_hits", "region",
}


def load_design_cutoff_date(config_path: str = "config/evolution_engine.yaml") -> str:
    """Read design_freeze.design_cutoff_date from evolution_engine.yaml (Đọc mốc đóng băng thiết kế)."""
    default_cutoff = "2026-09-25"
    if not os.path.exists(config_path):
        return default_cutoff
    try:
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f) or {}
        val = cfg.get("design_freeze", {}).get("design_cutoff_date")
        if val:
            return str(val)[:10]
    except Exception:
        pass
    return default_cutoff


def compute_mde(stream: str, n_days: int, k_per_day: int = 1, payout_mode: str = "offline", z_alpha: float = 1.645) -> Dict[str, float]:
    """Compute Minimum Detectable Edge (MDE) for one-sided 95% ROI_LCB > 0 (Tính sức kiểm định MDE)."""
    pc = get_payout_config("MB", payout_mode)
    cost = float(pc[f"{stream}_cost"])
    payout = float(pc[f"{stream}_payout"])
    be_per_num = cost / payout
    n_eff = max(1, int(n_days))
    k = max(1, int(k_per_day))
    if stream == "top2":
        p_rand = 0.01
        be_day = min(0.999, k * be_per_num)
        mde_day = 1.0
        for step in range(int(be_day * 10000), 10000):
            p_d = step / 10000.0
            if p_d - be_day > z_alpha * math.sqrt(max(p_d * (1.0 - p_d), 1e-9) / n_eff):
                mde_day = p_d
                break
        mde_per_num = mde_day / k
        rel_lift = (mde_per_num / p_rand - 1.0) * 100.0
    else:
        p_rand = 0.27
        # Empirical per-ticket std of match_2_hits ~ 0.52 (Poisson approx sqrt(0.27)=0.5196)
        se = 0.52 / math.sqrt(n_eff * k)
        mde_per_num = be_per_num + z_alpha * se
        mde_day = mde_per_num
        rel_lift = (mde_per_num / p_rand - 1.0) * 100.0
    return {
        "stream": stream,
        "n_days": n_eff,
        "k_per_day": k,
        "random_rate": p_rand,
        "breakeven_per_num": be_per_num,
        "mde_per_num": mde_per_num,
        "mde_day_rate": mde_day,
        "relative_lift_pct": rel_lift,
    }


def holm_adjust(p_values: List[float]) -> List[float]:
    """Holm-Bonferroni step-down multiple-testing p-value adjustment (Hiệu chỉnh đa phép thử Holm)."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adj = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, float(p) * (m - rank))
        running_max = max(running_max, val)
        adj[orig_idx] = running_max
    return adj


def _sample_without_replacement_hits(
    rng: np.random.Generator,
    hits_mat: np.ndarray,
    k_val: int,
    n_perm: int,
) -> np.ndarray:
    """Exact without-replacement random k_val-of-100 hit sums across n_perm trials."""
    n_sub = hits_mat.shape[0]
    row_idx = np.arange(n_sub)[None, :]
    if k_val == 1:
        idx = rng.integers(0, 100, size=(n_perm, n_sub), dtype=np.int16)
        return hits_mat[row_idx, idx].sum(axis=1).astype(np.float64)
    if k_val <= 30:
        # Exact sequential bijection onto {0..99}\{previous picks} (Không trùng lặp, nhanh gấp ~35x)
        chosen = np.empty((n_perm, n_sub, k_val), dtype=np.int16)
        tot_h = np.zeros(n_perm, dtype=np.float64)
        for j in range(k_val):
            x = rng.integers(0, 100 - j, size=(n_perm, n_sub), dtype=np.int16)
            for m in range(j):
                x += (x >= chosen[:, :, m])
            tot_h += hits_mat[row_idx, x].sum(axis=1)
            chosen[:, :, j] = x
            if 0 < j < k_val - 1:
                chosen[:, :, :j + 1].sort(axis=2)
        return tot_h
    tot_h = np.zeros(n_perm, dtype=np.float64)
    chunk = min(250, n_perm)
    day_idx = np.arange(n_sub)[None, :, None]
    for start in range(0, n_perm, chunk):
        bs = min(chunk, n_perm - start)
        noise = rng.random((bs, n_sub, 100), dtype=np.float32)
        cols = np.argpartition(noise, -k_val, axis=2)[:, :, -k_val:]
        tot_h[start:start + bs] = hits_mat[day_idx, cols].sum(axis=(1, 2))
    return tot_h


def _eval_picks_vs_random(
    hit_matrix: np.ndarray,
    pick_mask: np.ndarray,
    cost: float,
    payout: float,
    n_perm: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Evaluate selected daily picks against n_perm random draws with IDENTICAL daily ticket count k_t."""
    daily_k = pick_mask.sum(axis=1)
    active_days = daily_k > 0
    n_active = int(active_days.sum())
    total_bets = int(daily_k.sum())
    if n_active < 5 or total_bets == 0:
        return {
            "active_days": n_active, "total_bets": total_bets, "avg_k": 0.0,
            "hit_rate": 0.0, "random_rate": 0.0, "lift_pct": 0.0,
            "roi_pct": -100.0, "roi_lcb_pct": -100.0, "z_vs_random": 0.0, "p_perm": 1.0,
        }

    act_hits_mat = hit_matrix[active_days]
    act_mask = pick_mask[active_days]
    act_k = daily_k[active_days]

    day_hits = (act_hits_mat * act_mask).sum(axis=1)
    day_cost = act_k * cost
    day_pnl = day_hits * payout - day_cost
    day_roi = day_pnl / np.maximum(day_cost, 1e-9)

    obs_hits_per_bet = float(day_hits.sum() / total_bets)
    obs_roi = float(day_pnl.sum() / day_cost.sum())
    se_roi = float(np.std(day_roi, ddof=1) / math.sqrt(n_active)) if n_active > 1 else 1.0
    roi_lcb = obs_roi - 1.645 * se_roi

    # Vectorized matched-k Monte Carlo random baseline
    rng = np.random.default_rng(seed)
    total_cost_sum = float(day_cost.sum())

    const_k = int(act_k[0]) if np.all(act_k == act_k[0]) else -1
    if const_k >= 1:
        tot_h = _sample_without_replacement_hits(rng, act_hits_mat, const_k, n_perm)
    else:
        tot_h = np.zeros(n_perm, dtype=np.float64)
        for kv in np.unique(act_k):
            tot_h += _sample_without_replacement_hits(rng, act_hits_mat[act_k == kv], int(kv), n_perm)

    rand_rates = tot_h / total_bets
    rand_rois = (tot_h * payout - total_cost_sum) / total_cost_sum

    rand_mean_rate = float(np.mean(rand_rates))
    rand_mean_roi = float(np.mean(rand_rois))
    rand_sd_roi = float(np.std(rand_rois, ddof=1)) + 1e-9
    z_vs_rand = float((obs_roi - rand_mean_roi) / rand_sd_roi)
    p_perm = float((np.sum(rand_rois >= obs_roi) + 1) / (n_perm + 1))
    lift_pct = ((obs_hits_per_bet / max(rand_mean_rate, 1e-9)) - 1.0) * 100.0

    return {
        "active_days": n_active,
        "total_bets": total_bets,
        "avg_k": round(total_bets / n_active, 2),
        "hit_rate": round(obs_hits_per_bet * 100.0, 3),
        "random_rate": round(rand_mean_rate * 100.0, 3),
        "lift_pct": round(lift_pct, 2),
        "roi_pct": round(obs_roi * 100.0, 2),
        "roi_lcb_pct": round(roi_lcb * 100.0, 2),
        "z_vs_random": round(z_vs_rand, 2),
        "p_perm": round(p_perm, 4),
    }


def _top_k_mask_from_scores(score_mat: np.ndarray, k: int) -> np.ndarray:
    """Build exact Top-K boolean mask per day (with deterministic tie-break)."""
    n_days, n_nums = score_mat.shape
    mask = np.zeros((n_days, n_nums), dtype=bool)
    # Deterministic small tie-break noise avoided: sort descending by score then index
    order = np.argsort(-score_mat, axis=1, kind="mergesort")
    top_idx = order[:, :k]
    mask[np.arange(n_days)[:, None], top_idx] = True
    return mask


def _prepare_numeric_frame(df: pd.DataFrame, feat_cols: List[str]) -> np.ndarray:
    """Fast causal float32 conversion for clean single-stage ML benchmark."""
    X = df[feat_cols].copy()
    for col in X.select_dtypes(include=["object", "category", "string"]).columns:
        X[col] = pd.Categorical(X[col].astype(str)).codes
    return X.astype(np.float32).fillna(0.0).values


def _get_module_cols(all_cols: List[str], module: str, include_v27: bool) -> List[str]:
    """Select strictly cross-sectional (or full) features for module m1/m2/m3 for v2.6 vs v2.7 A/B comparison."""
    base = [c for c in all_cols if c not in META_COLS]
    if not include_v27:
        base = [c for c in base if c not in ALL_SPRINT59_NEW_COLS]
    if module == "m1":
        return [c for c in base if not c.startswith("m2_") and not c.startswith("m3_")]
    if module == "m2":
        return [c for c in base if not c.startswith("m3_")]
    if module == "m3":
        return [c for c in base if not c.startswith("m2_")]
    return base


def _run_clean_single_stage_wf(
    df: pd.DataFrame,
    module: str,
    stream: str,
    include_v27: bool,
    design_cutoff: str,
) -> Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Run strictly causal walk-forward Clean Single-Stage DailyRanker (uniform feature weights, no date-constant cols)."""
    target_col = "match_2_hits" if stream == "match2" else "is_top_2"
    raw_cols = _get_module_cols(df.columns.tolist(), module, include_v27=include_v27)

    # Chronological splits:
    # P1 OOS: 2019-01-01..2022-12-31 (trained on <=2018-11-30, 30d embargo)
    # P2 OOS: 2023-01-01..design_cutoff (trained on <=2022-11-30, 30d embargo)
    # Vault 60d: (design_cutoff+1d)..max_date (trained on <= design_cutoff - 30d)
    splits = [
        ("P1_2019_22", "2018-11-30", "2019-01-01", "2022-12-31"),
        ("P2_2023_26", "2022-11-30", "2023-01-01", design_cutoff),
        ("VAULT_60D",  "2026-08-25", "2026-09-26", str(df["date"].max())),
    ]
    outputs = {}
    for sp_name, tr_end, ev_start, ev_end in splits:
        tr_df = df[df["date"] <= tr_end]
        ev_df = df[(df["date"] >= ev_start) & (df["date"] <= ev_end)]
        if tr_df["date"].nunique() < 200 or ev_df["date"].nunique() < 20:
            continue

        # Causal Train-only hygiene: drop zero-var & date-constant cols for DailyRanker
        num_cands = [c for c in raw_cols if pd.api.types.is_numeric_dtype(tr_df[c])]
        sample_tr_d = tr_df["date"].unique()[-120:]
        wstd = tr_df[tr_df["date"].isin(sample_tr_d)].groupby("date")[num_cands].std().mean()
        clean_cols = [c for c in num_cands if float(wstd.get(c, 0.0)) >= 1e-12]
        if not clean_cols:
            continue

        # Split tail 15% of tr_df as leak-free early-stopping set
        tr_dates = sorted(tr_df["date"].unique())
        es_cut = tr_dates[-min(45, max(15, int(len(tr_dates) * 0.10)))]
        fit_df = tr_df[tr_df["date"] < es_cut]
        es_df = tr_df[tr_df["date"] >= es_cut]

        X_fit = _prepare_numeric_frame(fit_df, clean_cols)
        y_fit = fit_df[target_col].astype(np.float32).values
        X_es = _prepare_numeric_frame(es_df, clean_cols)
        y_es = es_df[target_col].astype(np.float32).values
        X_ev = _prepare_numeric_frame(ev_df, clean_cols)

        ranker = DailyRankerClassifierAdapter(
            objective_mode="rank_ndcg",
            eval_metric="ndcg@5" if stream == "match2" else "ndcg@10",
            n_estimators=180,
            max_depth=3,
            min_child_weight=25,
            learning_rate=0.03,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=2.0,
            early_stopping_rounds=20,
            random_state=42,
            n_jobs=4,
            nthread=4,
        )
        ranker.fit(
            X_fit, y_fit,
            dates=fit_df["date"].astype(str).values,
            eval_set=[(X_es, y_es)],
            eval_dates=es_df["date"].astype(str).values,
            verbose=False,
        )
        preds = ranker.predict_proba(X_ev)[:, 1]
        ev_tmp = ev_df[["date", "number", target_col]].copy()
        ev_tmp["pred"] = preds
        score_piv = ev_tmp.pivot(index="date", columns="number", values="pred").fillna(0.0).values
        hit_piv = ev_tmp.pivot(index="date", columns="number", values=target_col).fillna(0.0).values
        outputs[sp_name] = (score_piv, hit_piv, ev_tmp["date"].unique())
    return outputs


def run_backtest_vs_random(
    streams: str = "all",
    n_perm: int = 2000,
    hypothesis_ids: Optional[List[str]] = None,
    output_report: str = "docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md",
) -> Dict[str, Any]:
    """Execute pre-registered Phase 2 backtest comparing M1/M2/M3 domain + ML vs random null."""
    if hypothesis_ids is not None:
        unknown = [h for h in hypothesis_ids if h not in PRE_REGISTERED_HYPOTHESES]
        if unknown:
            raise ValueError(f"Unregistered hypotheses rejected (AC-RC-B03): {unknown}")
        active_h = list(hypothesis_ids)
    else:
        active_h = sorted(PRE_REGISTERED_HYPOTHESES.keys())

    design_cutoff = load_design_cutoff_date()
    pc_off = get_payout_config("MB", "offline")
    cost_m2, pay_m2 = float(pc_off["match2_cost"]), float(pc_off["match2_payout"])
    cost_t2, pay_t2 = float(pc_off["top2_cost"]), float(pc_off["top2_payout"])

    from src.strategy.feature_engineer import FeatureEngineer
    df = FeatureEngineer.build_dataset(region_code="MB", use_cache=True)
    df = df[df["match_2_hits"].notna()].copy()
    df["date"] = df["date"].astype(str).str.slice(0, 10)
    max_date = str(df["date"].max())
    forward_days = int((pd.to_datetime(max_date) - pd.to_datetime("2026-11-24")).days)

    # Pre-build date x 100 pivot helper
    def _piv(sub_df: pd.DataFrame, col: str) -> np.ndarray:
        return sub_df.pivot(index="date", columns="number", values=col).fillna(0.0).values

    p1_df = df[df["date"] <= "2022-12-31"]
    p2_df = df[(df["date"] >= "2023-01-01") & (df["date"] <= design_cutoff)]
    v60_df = df[df["date"] > design_cutoff]

    # 1. MDE Table (before seeing results)
    mde_rows = []
    for lab, nd in [("P1 2016-22", p1_df["date"].nunique()), ("P2 2023-26", p2_df["date"].nunique()), ("Vault 60d", v60_df["date"].nunique())]:
        for k in (1, 3):
            mde_rows.append({"window": lab, **compute_mde("match2", nd, k, "offline")})
        for k in (1, 10, 20):
            mde_rows.append({"window": lab, **compute_mde("top2", nd, k, "offline")})

    # 2. Pure Domain Rule Evaluation (H01..H03, H05..H07, H09..H11)
    domain_results = []
    # Also compute baseline freq_30(+) (AC-RC-022)
    def _rule_mask(sub: pd.DataFrame, h_id: str) -> Tuple[np.ndarray, str]:
        if h_id == "BASELINE_freq30":
            return _top_k_mask_from_scores(_piv(sub, "freq_30"), 1), "match2"
        if h_id == "H01":
            return _top_k_mask_from_scores(_piv(sub, "nhip_zscore"), 1), "match2"
        if h_id == "H02":
            sc = _piv(sub, "freq_ratio_7_30") + 0.5 * _piv(sub, "trending_score")
            return _top_k_mask_from_scores(sc, 1), "match2"
        if h_id == "H03":
            sc = (
                _piv(sub, "is_g1_bridge") + _piv(sub, "is_shadow_pos_top_2")
                + _piv(sub, "is_shadow_neg_top_2") + 0.1 * _piv(sub, "mn_exact_hit_num")
                + 0.1 * _piv(sub, "mt_exact_hit_num")
            )
            return sc >= 1.1, "match2"
        if h_id == "H05":
            m = (_piv(sub, "m2_num_rel_day_sinhnhap") + _piv(sub, "m2_num_rel_day_binhhoa")) >= 1.0
            return m, "match2"
        if h_id == "H06":
            sc = _piv(sub, "m2_qm_in_zhifu_palace") + _piv(sub, "m2_qm_in_zhishi_palace") - _piv(sub, "m2_qm_in_kongwang")
            return sc >= 2.0, "match2"
        if h_id == "H07":
            sc = _piv(sub, "m2_ziwei_major_star_score") + 2.0 * _piv(sub, "m2_num_rel_day_sinhnhap")
            return _top_k_mask_from_scores(sc, 3), "match2"
        if h_id == "H09":
            return _piv(sub, "m3_WX_Bong_Duong") >= 1.0, "match2"
        if h_id == "H10":
            return _piv(sub, "m3_confluence_count") >= 3.0, "match2"
        if h_id == "H11":
            m = (_piv(sub, "m3_LS_Dau_Cuoi") + _piv(sub, "m3_MH_Que_Bien")) >= 1.0
            return m, "top2"
        raise ValueError(f"Unknown rule {h_id}")

    pure_ids = ["BASELINE_freq30"] + [h for h in active_h if h not in ("H04", "H08", "H12")]
    for h_id in pure_ids:
        name = "BASELINE_freq30(+)" if h_id == "BASELINE_freq30" else PRE_REGISTERED_HYPOTHESES[h_id]["name"]
        rec = {"id": h_id, "name": name}
        for per_name, sub in [("P1", p1_df), ("P2", p2_df), ("V60", v60_df)]:
            mask, strm = _rule_mask(sub, h_id)
            tcol = "match_2_hits" if strm == "match2" else "is_top_2"
            c_val, p_val = (cost_m2, pay_m2) if strm == "match2" else (cost_t2, pay_t2)
            rec["stream"] = strm
            rec[per_name] = _eval_picks_vs_random(_piv(sub, tcol), mask, c_val, p_val, n_perm=n_perm)
        domain_results.append(rec)

    # Also test H10 on top2 specifically (since H10 covers both match2 & top2)
    if "H10" in active_h:
        rec_t2 = {"id": "H10_top2", "name": "M3_confluence_ge3_top2", "stream": "top2"}
        for per_name, sub in [("P1", p1_df), ("P2", p2_df), ("V60", v60_df)]:
            mask = _piv(sub, "m3_confluence_count") >= 3.0
            rec_t2[per_name] = _eval_picks_vs_random(_piv(sub, "is_top_2"), mask, cost_t2, pay_t2, n_perm=n_perm)
        domain_results.append(rec_t2)

    # 3. Clean Single-Stage Walk-Forward ML A/B Benchmark across ALL 6 Streams (v2.6 vs v2.7)
    ml_results = []
    stream_list = [
        ("H04", "m1", "match2", [1, 3]),
        ("H08", "m2", "match2", [1, 3]),
        ("H12", "m3", "match2", [1, 3]),
        ("H04", "m1", "top2",   [1, 10, 20]),
        ("H08", "m2", "top2",   [1, 10, 20]),
        ("H12", "m3", "top2",   [1, 10, 20]),
    ]
    stream_filter = None if streams.strip().lower() == "all" else {s.strip().lower() for s in streams.split(",") if s.strip()}
    for h_id, mod, strm, k_list in stream_list:
        if h_id not in active_h:
            continue
        if stream_filter is not None and f"{mod}_{strm}" not in stream_filter:
            continue
        c_val, p_val = (cost_m2, pay_m2) if strm == "match2" else (cost_t2, pay_t2)
        for ver_label, inc_v27 in [("v2.6_old", False), ("v2.7_new", True)]:
            wf_out = _run_clean_single_stage_wf(df, mod, strm, include_v27=inc_v27, design_cutoff=design_cutoff)
            for k in k_list:
                row = {"id": f"{h_id}_{mod}_{strm}_k{k}_{ver_label}", "stream_key": f"{mod}_{strm}", "version": ver_label, "k": k, "stream": strm}
                for sp_key, short_k in [("P1_2019_22", "P1"), ("P2_2023_26", "P2"), ("VAULT_60D", "V60")]:
                    if sp_key in wf_out:
                        sc_m, h_m, _ = wf_out[sp_key]
                        row[short_k] = _eval_picks_vs_random(h_m, _top_k_mask_from_scores(sc_m, k), c_val, p_val, n_perm=n_perm)
                ml_results.append(row)

    # 4. Holm-Bonferroni correction across P2 (out-of-sample pre-vault) p-values of all v2.7 & domain tests
    family_items = [r for r in domain_results if r["id"] != "BASELINE_freq30"] + [r for r in ml_results if r["version"] == "v2.7_new"]
    p2_raw = [float(x["P2"]["p_perm"]) for x in family_items]
    p2_holm = holm_adjust(p2_raw)
    for item, ph in zip(family_items, p2_holm):
        item["P2"]["p_holm"] = round(ph, 4)

    # Assign stream verdicts GO / REFINE / NO-GO across the 6 streams (based on v2.7_new ML + pure domain)
    stream_verdicts = {}
    for mod in ("m1", "m2", "m3"):
        for strm in ("match2", "top2"):
            skey = f"{mod}_{strm}"
            cands = [r for r in ml_results if r["stream_key"] == skey and r["version"] == "v2.7_new"]
            best_c = max(cands, key=lambda r: r["P2"]["z_vs_random"]) if cands else None
            if not best_c:
                stream_verdicts[skey] = ("NO-GO", "Không đủ mẫu kiểm chứng")
                continue
            p1, p2 = best_c["P1"], best_c["P2"]
            # GO criteria: Holm < 0.05 AND roi_lcb > 0 in BOTH P1 & P2 AND same positive sign
            if p2.get("p_holm", 1.0) < 0.05 and p1["roi_lcb_pct"] > 0 and p2["roi_lcb_pct"] > 0:
                stream_verdicts[skey] = ("GO", f"Đạt Holm p={p2['p_holm']:.4f}, ROI_LCB dương cả 2 kỳ (k={best_c['k']})")
            elif (p1["lift_pct"] > 2.0 and p2["lift_pct"] > 2.0) or (p2["z_vs_random"] >= 1.65 and p1["z_vs_random"] > 0):
                stream_verdicts[skey] = ("REFINE", f"Lift dương cả 2 kỳ (P1={p1['lift_pct']:+.1f}%, P2={p2['lift_pct']:+.1f}%) nhưng chưa qua Holm/ROI_LCB")
            else:
                stream_verdicts[skey] = ("NO-GO", f"Ngang chọn ngẫu nhiên (P1 z={p1['z_vs_random']:+.2f}, P2 z={p2['z_vs_random']:+.2f}, ROI_P2={p2['roi_pct']:+.2f}%)")

    # 5. Write Dockit Report (Taxonomy-clean!)
    lines = [
        "---",
        'title: "Sprint 59 Phase 2 — Báo Cáo Backtest Đối Chứng M1/M2/M3 So Với Chọn Ngẫu Nhiên"',
        'description: "Kiểm chứng định lượng độc lập Pure Domain Rules và Clean Single-Stage ML (v2.7_domain_clean vs v2.6_causal) so với 2,000 lần chọn ngẫu nhiên dưới bảng giá OFFLINE."',
        f'generated_at: "{datetime.now().isoformat()}"',
        f'design_cutoff_date: "{design_cutoff}"',
        f'forward_days: {forward_days}',
        f'n_perm: {n_perm}',
        "---",
        "",
        "# Báo Cáo Backtest Đối Chứng M1 / M2 / M3 So Với Chọn Ngẫu Nhiên (`T-59-B1`)",
        "",
        f"- **Mốc đóng băng thiết kế (`design_cutoff_date` / Vault 60d):** `{design_cutoff}` | **Ngày mới nhất:** `{max_date}` | **Số ngày forward thật sau 2026-11-24:** `{forward_days}`.",
        f"- **Bảng giá sát hạch:** `OFFLINE` (`match2: {cost_m2:.0f}/{pay_m2:.0f}`, BE `{cost_m2/pay_m2*100:.2f}%`; `top2: {cost_t2:.0f}/{pay_t2:.0f}`, BE `{cost_t2/pay_t2*100:.3f}%`).",
        f"- **Số lần mô phỏng Null chọn ngẫu nhiên:** `n_perm = {n_perm:,}` (khớp chính xác số lượng số chọn `k_t` từng ngày) | **Hiệu chỉnh đa phép thử:** Holm-Bonferroni (`alpha = 0.05`).",
        "",
        "## 1. Bảng Sức Kiểm Định MDE Kỳ Vọng (Trước Khi Xem Kết Quả)",
        "",
        "| Cửa sổ | Luồng | Số ngày | `k`/ngày | Ngẫu nhiên | Hòa vốn/số | MDE/số (`ROI_LCB > 0`) | Lift tương đối cần |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for m in mde_rows:
        lines.append(
            f"| {m['window']} | `{m['stream']}` | {m['n_days']} | {m['k_per_day']} | {m['random_rate']*100:.2f}% | "
            f"{m['breakeven_per_num']*100:.2f}% | **{m['mde_per_num']*100:.2f}%** | `{m['relative_lift_pct']:+.1f}%` |"
        )

    lines += [
        "",
        "## 2. Kết Quả Lớp 1 — Pure Domain Rules (Sau Khi Sửa Bug M1/M2/M3) vs Baseline & Chọn Ngẫu Nhiên",
        "",
        "| ID | Quy tắc | Luồng | P1 (`2016-22`) Hit / ROI / z | P2 (`2023-26`) Hit / ROI / z | `p_perm` (P2) | `p_holm` (P2) | Vault 60d ROI |",
        "|---|---|---|---|---|---:|---:|---:|",
    ]
    for r in domain_results:
        p1, p2, v60 = r["P1"], r["P2"], r["V60"]
        ph = p2.get("p_holm", "-")
        lines.append(
            f"| **{r['id']}** | `{r['name']}` | `{r['stream']}` | "
            f"{p1['hit_rate']:.2f}% / `{p1['roi_pct']:+.1f}%` / `{p1['z_vs_random']:+.2f}` | "
            f"{p2['hit_rate']:.2f}% / `{p2['roi_pct']:+.1f}%` / `{p2['z_vs_random']:+.2f}` | "
            f"`{p2['p_perm']:.4f}` | `{ph}` | `{v60['roi_pct']:+.1f}%` |"
        )

    lines += [
        "",
        "## 3. Kết Quả Lớp 2 — Clean Single-Stage Walk-Forward ML (`v2.6_old` vs `v2.7_new` Trên Cả 6 Luồng)",
        "",
        "| Luồng | Phiên bản | `k` | P1 (`2019-22`) Hit / Lift / ROI / z | P2 (`2023-26`) Hit / Lift / ROI / LCB / z | `p_perm` | `p_holm` | Vault 60d Hit / ROI |",
        "|---|---|---:|---|---|---:|---:|---|",
    ]
    for r in ml_results:
        p1, p2, v60 = r["P1"], r["P2"], r["V60"]
        ph = p2.get("p_holm", "-")
        lines.append(
            f"| `{r['stream_key']}` | `{r['version']}` | {r['k']} | "
            f"{p1['hit_rate']:.2f}% (`{p1['lift_pct']:+.1f}%`) / `{p1['roi_pct']:+.1f}%` / `{p1['z_vs_random']:+.2f}` | "
            f"{p2['hit_rate']:.2f}% (`{p2['lift_pct']:+.1f}%`) / `{p2['roi_pct']:+.1f}%` / `{p2['roi_lcb_pct']:+.1f}%` / `{p2['z_vs_random']:+.2f}` | "
            f"`{p2['p_perm']:.4f}` | `{ph}` | {v60['hit_rate']:.2f}% / `{v60['roi_pct']:+.1f}%` |"
        )

    lines += [
        "",
        "## 4. Bảng Quyết Định Cổng Phase 2 (`GO / REFINE / NO-GO`) Cho 6 Luồng",
        "",
        "| Luồng | Quyết định | Lý do định lượng |",
        "|---|---|---|",
    ]
    for skey, (verdict, reason) in stream_verdicts.items():
        lines.append(f"| `{skey}` | **{verdict}** | {reason} |")

    out_p = Path(output_report)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "design_cutoff_date": design_cutoff,
        "forward_days": forward_days,
        "stream_verdicts": stream_verdicts,
        "domain_results": domain_results,
        "ml_results": ml_results,
        "report_path": str(out_p),
    }


def _eval_picks_dual_payouts(
    hit_matrix: np.ndarray,
    pick_mask: np.ndarray,
    cost_off: float,
    pay_off: float,
    cost_on: float,
    pay_on: float,
    n_perm: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Evaluate picks under OFFLINE (primary) and ONLINE (reference) payouts using exact matched-k_t null."""
    res = _eval_picks_vs_random(hit_matrix, pick_mask, cost_off, pay_off, n_perm=n_perm, seed=seed)
    daily_k = pick_mask.sum(axis=1)
    active_days = daily_k > 0
    n_active = int(active_days.sum())
    if n_active < 5 or int(daily_k.sum()) == 0:
        res["online_roi_pct"] = -100.0
        res["online_roi_lcb_pct"] = -100.0
        return res

    act_hits = (hit_matrix[active_days] * pick_mask[active_days]).sum(axis=1)
    act_k = daily_k[active_days]
    on_cost = act_k * cost_on
    on_pnl = act_hits * pay_on - on_cost
    on_day_roi = on_pnl / np.maximum(on_cost, 1e-9)
    on_obs_roi = float(on_pnl.sum() / on_cost.sum())
    on_se_roi = float(np.std(on_day_roi, ddof=1) / math.sqrt(n_active)) if n_active > 1 else 1.0
    on_roi_lcb = on_obs_roi - 1.645 * on_se_roi
    res["online_roi_pct"] = round(on_obs_roi * 100.0, 2)
    res["online_roi_lcb_pct"] = round(on_roi_lcb * 100.0, 2)
    return res


class _PrecomputedDatasetCache:
    """Pre-cast numeric matrix and integerized categorical arrays for fast leak-free fold slicing."""

    def __init__(self, df_frozen: pd.DataFrame):
        self.df_sorted = df_frozen.sort_values(["date", "number"]).reset_index(drop=True)
        self.dates = self.df_sorted["date"].astype(str).values
        self.y_hits = self.df_sorted["match_2_hits"].astype(np.float32).values
        self.y_bin = (self.y_hits > 0.0).astype(np.int32)
        self.all_100 = bool((self.df_sorted.groupby("date", sort=False).size() == 100).all())

        # Identify categorical vs numeric columns once; actual train-only code assignment happens per fold
        skip_cols = set(META_COLS)
        cand_cols = [c for c in self.df_sorted.columns if c not in skip_cols]
        self.cat_cols = [
            c for c in cand_cols
            if not pd.api.types.is_numeric_dtype(self.df_sorted[c]) or pd.api.types.is_bool_dtype(self.df_sorted[c])
        ]
        self.num_cols = [c for c in cand_cols if c not in self.cat_cols]
        self.num_col_idx = {c: i for i, c in enumerate(self.num_cols)}
        self.num_matrix = self.df_sorted[self.num_cols].astype(np.float32).fillna(0.0).values

        self.cat_codes: Dict[str, np.ndarray] = {}
        self.cat_max_id: Dict[str, int] = {}
        for c in self.cat_cols:
            codes, uniques = pd.factorize(self.df_sorted[c].astype(str), sort=False)
            self.cat_codes[c] = codes.astype(np.int32)
            self.cat_max_id[c] = max(1, len(uniques))

    def build_fold_matrices(
        self,
        fit_mask: np.ndarray,
        eval_masks: List[np.ndarray],
        cand_cols: List[str],
        pruned: bool = False,
        drop_date_constant: bool = False,
    ) -> Tuple[np.ndarray, List[np.ndarray], List[str], Dict[str, int]]:
        """Slice numeric features + fit Train-only ordinal codes + Train-only pruning (Zero Leakage)."""
        cols_no_year = [c for c in cand_cols if c not in ("year", "draw_year", "calendar_year")]
        num_sel = [c for c in cols_no_year if c in self.num_col_idx]
        cat_sel = [c for c in cols_no_year if c in self.cat_codes]
        num_idx = [self.num_col_idx[c] for c in num_sel]

        fit_num = self.num_matrix[fit_mask][:, num_idx]
        ev_nums = [self.num_matrix[em][:, num_idx] for em in eval_masks]

        if cat_sel:
            n_fit = int(fit_mask.sum())
            fit_cat = np.empty((n_fit, len(cat_sel)), dtype=np.float32)
            ev_cats = [np.empty((int(em.sum()), len(cat_sel)), dtype=np.float32) for em in eval_masks]
            for j, c in enumerate(cat_sel):
                codes_all = self.cat_codes[c]
                seen = pd.unique(codes_all[fit_mask])
                lut = np.full(self.cat_max_id[c], -1.0, dtype=np.float32)
                lut[seen] = np.arange(len(seen), dtype=np.float32)
                fit_cat[:, j] = lut[codes_all[fit_mask]]
                for k, em in enumerate(eval_masks):
                    ev_cats[k][:, j] = lut[codes_all[em]]
            X_fit_full = np.hstack([fit_num, fit_cat])
            X_ev_fulls = [np.hstack([en, ec]) for en, ec in zip(ev_nums, ev_cats)]
            all_names = num_sel + cat_sel
        else:
            X_fit_full = fit_num
            X_ev_fulls = ev_nums
            all_names = num_sel

        stds = np.std(X_fit_full, axis=0)
        keep_mask = stds > 1e-12
        if pruned:
            keep_mask = keep_mask & (stds >= 0.08)

        if drop_date_constant and np.any(keep_mask) and self.all_100:
            # Check within-day std over last 120 dates of fit_mask via fast 3D reshape
            tail_rows = min(len(X_fit_full), 120 * 100)
            tail_rows = (tail_rows // 100) * 100
            if tail_rows >= 100:
                kept_idx = np.where(keep_mask)[0]
                tail_3d = X_fit_full[-tail_rows:, :][:, kept_idx].reshape(-1, 100, len(kept_idx))
                wstd = tail_3d.std(axis=1).mean(axis=0)
                keep_mask[kept_idx] = wstd >= 1e-12

        kept_idx = np.where(keep_mask)[0]
        kept_cols = [all_names[i] for i in kept_idx]
        X_fit = np.ascontiguousarray(X_fit_full[:, kept_idx], dtype=np.float32)
        X_evals = [np.ascontiguousarray(xe[:, kept_idx], dtype=np.float32) for xe in X_ev_fulls]
        stats = {
            "n_candidates": len(cols_no_year),
            "n_categorical_encoded": len(cat_sel),
            "n_kept": len(kept_cols),
        }
        return X_fit, X_evals, kept_cols, stats


def _run_expanding_wfo_model(
    cache: _PrecomputedDatasetCache,
    module: str,
    include_v27: bool,
    pruned: bool,
    model_family: str,
    design_cutoff: str,
    start_year: int = 2019,
    end_year: int = 2026,
) -> Dict[str, Any]:
    """Run Expanding Yearly WFO with 30-day embargo strictly <= design_cutoff_date."""
    raw_cols = _get_module_cols(cache.df_sorted.columns.tolist(), module, include_v27=include_v27)
    score_chunks = []
    hit_chunks = []
    date_chunks = []
    fold_stats = []

    for yr in range(start_year, end_year + 1):
        test_start = f"{yr}-01-01"
        test_end = min(f"{yr}-12-31", design_cutoff)
        if test_start > design_cutoff:
            break
        embargo_cut = (pd.Timestamp(test_start) - pd.Timedelta(days=30)).strftime("%Y-%m-%d")

        tr_mask = cache.dates < embargo_cut
        ev_mask = (cache.dates >= test_start) & (cache.dates <= test_end)
        n_ev_days = int(ev_mask.sum()) // 100 if cache.all_100 else len(np.unique(cache.dates[ev_mask]))
        n_tr_days = int(tr_mask.sum()) // 100 if cache.all_100 else len(np.unique(cache.dates[tr_mask]))
        if n_tr_days < 200 or n_ev_days < 10:
            continue

        if model_family == "binary_d2":
            X_tr, [X_ev], kept_cols, enc_info = cache.build_fold_matrices(
                tr_mask, [ev_mask], raw_cols, pruned=pruned, drop_date_constant=False
            )
            if not kept_cols:
                continue
            y_tr_bin = cache.y_bin[tr_mask]
            clf = xgb.XGBClassifier(
                objective="binary:logistic",
                max_depth=2,
                reg_lambda=2.0,
                min_child_weight=25,
                n_estimators=120,
                learning_rate=0.05,
                tree_method="hist",
                random_state=42,
                n_jobs=4,
            )
            clf.fit(X_tr, y_tr_bin)
            preds = clf.predict_proba(X_ev)[:, 1]
        elif model_family == "rank_ndcg":
            tr_dates_u = np.unique(cache.dates[tr_mask])
            es_cut = str(tr_dates_u[-min(45, max(15, int(len(tr_dates_u) * 0.10)))])
            fit_mask = tr_mask & (cache.dates < es_cut)
            es_mask = tr_mask & (cache.dates >= es_cut)
            X_fit, [X_es, X_ev], kept_cols, enc_info = cache.build_fold_matrices(
                fit_mask, [es_mask, ev_mask], raw_cols, pruned=pruned, drop_date_constant=pruned
            )
            if not kept_cols:
                continue
            y_fit = cache.y_hits[fit_mask]
            y_es = cache.y_hits[es_mask]
            ranker = DailyRankerClassifierAdapter(
                objective_mode="rank_ndcg",
                eval_metric="ndcg@5",
                n_estimators=180,
                max_depth=3,
                min_child_weight=25,
                learning_rate=0.03,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=2.0,
                early_stopping_rounds=20,
                random_state=42,
                n_jobs=4,
                nthread=4,
            )
            ranker.fit(
                X_fit, y_fit,
                dates=cache.dates[fit_mask],
                eval_set=[(X_es, y_es)],
                eval_dates=cache.dates[es_mask],
                verbose=False,
            )
            preds = ranker.predict_proba(X_ev)[:, 1]
        else:
            raise ValueError(f"Unsupported model_family: {model_family}")

        if cache.all_100:
            score_mat = preds.reshape(-1, 100)
            hit_mat = cache.y_hits[ev_mask].reshape(-1, 100)
            eval_dates_u = cache.dates[ev_mask][::100]
        else:
            ev_tmp = cache.df_sorted.loc[ev_mask, ["date", "number", "match_2_hits"]].copy()
            ev_tmp["pred"] = preds
            score_piv = ev_tmp.pivot(index="date", columns="number", values="pred").fillna(0.0)
            hit_piv = ev_tmp.pivot(index="date", columns="number", values="match_2_hits").fillna(0.0)
            score_mat = score_piv.values
            hit_mat = hit_piv.values
            eval_dates_u = score_piv.index.values

        score_chunks.append(score_mat)
        hit_chunks.append(hit_mat)
        date_chunks.append(eval_dates_u)
        fold_stats.append({"year": yr, **enc_info, "n_eval_days": len(eval_dates_u)})

    return {
        "scores": np.vstack(score_chunks),
        "hits": np.vstack(hit_chunks),
        "dates": np.concatenate(date_chunks),
        "fold_stats": fold_stats,
    }


def _build_causal_sniper_day_masks(
    daily_max_scores: np.ndarray,
    min_history: int = 30,
    lookback: int = 252,
) -> Dict[str, np.ndarray]:
    """Build strictly causal All / Top50% / Top25% day selection masks from past OOS days only."""
    n_days = len(daily_max_scores)
    mask_all = np.ones(n_days, dtype=bool)
    mask_top50 = np.zeros(n_days, dtype=bool)
    mask_top25 = np.zeros(n_days, dtype=bool)

    for i in range(min_history, n_days):
        past = daily_max_scores[max(0, i - lookback):i]
        q50, q75 = np.percentile(past, [50.0, 75.0])
        if daily_max_scores[i] >= q50:
            mask_top50[i] = True
        if daily_max_scores[i] >= q75:
            mask_top25[i] = True

    return {"All": mask_all, "Top50%": mask_top50, "Top25%": mask_top25}


def run_expanding_wfo_reaudit(
    streams: str = "m1_match2,m2_match2,m3_match2",
    n_perm: int = 2000,
    output_report: str = "docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md",
) -> Dict[str, Any]:
    """Sprint 59 T-59-B2 (AC-RC-B05): Exploratory Re-Audit v2 with Expanding Yearly WFO."""
    design_cutoff = load_design_cutoff_date()
    pc_off = get_payout_config("MB", "offline")
    pc_on = get_payout_config("MB", "online")
    cost_off, pay_off = float(pc_off["match2_cost"]), float(pc_off["match2_payout"])
    cost_on, pay_on = float(pc_on["match2_cost"]), float(pc_on["match2_payout"])

    from src.strategy.feature_engineer import FeatureEngineer
    df = FeatureEngineer.build_dataset(region_code="MB", use_cache=True)
    df = df[df["match_2_hits"].notna()].copy()
    df["date"] = df["date"].astype(str).str.slice(0, 10)
    # Strictly respect design_cutoff_date (Không chạm dữ liệu sau mốc đóng băng thiết kế)
    df_frozen = df[df["date"] <= design_cutoff].copy()
    cache = _PrecomputedDatasetCache(df_frozen)

    if streams.strip().lower() == "all":
        target_modules = ["m1", "m2", "m3"]
    else:
        parsed = {s.strip().lower() for s in streams.split(",") if s.strip()}
        target_modules = [m for m in ("m1", "m2", "m3") if f"{m}_match2" in parsed or m in parsed]
        if not target_modules:
            target_modules = ["m1", "m2", "m3"]

    feature_configs = [
        ("v2.6_causal", False, False),
        ("v2.7_full",   True,  False),
        ("v2.7_pruned", True,  True),
    ]
    model_families = ["binary_d2", "rank_ndcg"]

    model_outputs: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    eval_rows: List[Dict[str, Any]] = []

    for mod in target_modules:
        for fver, inc_v27, is_pruned in feature_configs:
            for mfam in model_families:
                out = _run_expanding_wfo_model(
                    cache=cache,
                    module=mod,
                    include_v27=inc_v27,
                    pruned=is_pruned,
                    model_family=mfam,
                    design_cutoff=design_cutoff,
                )
                print(f"[T-59-B2] Finished {mod}_match2 | {fver} | {mfam} ({len(out['dates'])} OOS days)", flush=True)
                model_outputs[(mod, fver, mfam)] = out
                scores, hits, oos_dates = out["scores"], out["hits"], out["dates"]
                day_masks = _build_causal_sniper_day_masks(scores.max(axis=1))
                last_fstat = out["fold_stats"][-1] if out["fold_stats"] else {}

                for k in (1, 3):
                    base_mask = _top_k_mask_from_scores(scores, k)
                    for tier_name in ("All", "Top50%", "Top25%"):
                        pmask = base_mask.copy()
                        pmask[~day_masks[tier_name]] = False
                        metrics = _eval_picks_dual_payouts(
                            hits, pmask, cost_off, pay_off, cost_on, pay_on, n_perm=n_perm, seed=42
                        )
                        eval_rows.append({
                            "stream": f"{mod}_match2",
                            "module": mod,
                            "feature_set": fver,
                            "model_family": mfam,
                            "k": k,
                            "tier": tier_name,
                            "n_kept_2026": last_fstat.get("n_kept", 0),
                            "n_cat_enc": last_fstat.get("n_categorical_encoded", 0),
                            "oos_start": str(oos_dates[0]),
                            "oos_end": str(oos_dates[-1]),
                            **metrics,
                        })

    # M1 ∩ M3 Intersection Picks between m1_match2 and m3_match2 binary:logistic models
    intersection_rows: List[Dict[str, Any]] = []
    if "m1" in target_modules and "m3" in target_modules:
        for fver, _, _ in feature_configs:
            m1_out = model_outputs[("m1", fver, "binary_d2")]
            m3_out = model_outputs[("m3", fver, "binary_d2")]
            s1, s3, hits = m1_out["scores"], m3_out["scores"], m1_out["hits"]

            for top_n in (3, 5, 10):
                inter_mask = _top_k_mask_from_scores(s1, top_n) & _top_k_mask_from_scores(s3, top_n)
                metrics = _eval_picks_dual_payouts(
                    hits, inter_mask, cost_off, pay_off, cost_on, pay_on, n_perm=n_perm, seed=42
                )
                intersection_rows.append({
                    "rule": f"Top{top_n}(M1) ∩ Top{top_n}(M3)",
                    "feature_set": fver,
                    "tier": "All",
                    **metrics,
                })

            prod_scores = s1 * s3
            prod_day_masks = _build_causal_sniper_day_masks(prod_scores.max(axis=1))
            prod_k1 = _top_k_mask_from_scores(prod_scores, 1)
            for tier_name in ("All", "Top50%", "Top25%"):
                pmask = prod_k1.copy()
                pmask[~prod_day_masks[tier_name]] = False
                metrics = _eval_picks_dual_payouts(
                    hits, pmask, cost_off, pay_off, cost_on, pay_on, n_perm=n_perm, seed=42
                )
                intersection_rows.append({
                    "rule": "Prod(M1*M3)_k1",
                    "feature_set": fver,
                    "tier": tier_name,
                    **metrics,
                })

    # Holm-Bonferroni correction across v2.7 exploratory tests + intersection tests
    v27_eval_rows = [r for r in eval_rows if r["feature_set"].startswith("v2.7")]
    v27_inter_rows = [r for r in intersection_rows if r["feature_set"].startswith("v2.7")]
    family_pool = v27_eval_rows + v27_inter_rows
    adj_p = holm_adjust([float(r["p_perm"]) for r in family_pool])
    for row, ph in zip(family_pool, adj_p):
        row["p_holm"] = round(ph, 4)

    # Assign Exploratory Re-Audit v2 Verdicts under OFFLINE primary metric (with ONLINE reference noted)
    verdicts: Dict[str, Tuple[str, str]] = {}
    for mod in target_modules:
        skey = f"{mod}_match2"
        cands = [r for r in v27_eval_rows if r["module"] == mod]
        best = max(cands, key=lambda r: r["z_vs_random"]) if cands else None
        if not best:
            verdicts[skey] = ("NO-GO", "Không có dữ liệu OOS")
            continue
        desc = (
            f"Best: `{best['model_family']}` / `{best['feature_set']}` k={best['k']} ({best['tier']}): "
            f"Hit={best['hit_rate']:.2f}%, Lift={best['lift_pct']:+.2f}%, "
            f"OFFLINE ROI={best['roi_pct']:+.2f}% (LCB={best['roi_lcb_pct']:+.2f}%), "
            f"ONLINE ROI={best['online_roi_pct']:+.2f}% (LCB={best['online_roi_lcb_pct']:+.2f}%), "
            f"z={best['z_vs_random']:+.2f}, p_perm={best['p_perm']:.4f}, p_holm={best.get('p_holm', 1.0):.4f}"
        )
        if best.get("p_holm", 1.0) < 0.05 and best["roi_lcb_pct"] > 0:
            verdicts[skey] = ("GO", desc)
        elif best["z_vs_random"] >= 1.65 or best["online_roi_lcb_pct"] > 0 or best["roi_pct"] > 0:
            verdicts[skey] = ("REFINE", desc)
        else:
            verdicts[skey] = ("NO-GO", desc)

    if v27_inter_rows:
        best_i = max(v27_inter_rows, key=lambda r: r["z_vs_random"])
        desc_i = (
            f"Best: `{best_i['rule']}` ({best_i['feature_set']}, {best_i['tier']}): "
            f"Hit={best_i['hit_rate']:.2f}%, avg_k={best_i['avg_k']:.2f}, "
            f"OFFLINE ROI={best_i['roi_pct']:+.2f}% (LCB={best_i['roi_lcb_pct']:+.2f}%), "
            f"ONLINE ROI={best_i['online_roi_pct']:+.2f}%, "
            f"z={best_i['z_vs_random']:+.2f}, p_perm={best_i['p_perm']:.4f}, p_holm={best_i.get('p_holm', 1.0):.4f}"
        )
        if best_i.get("p_holm", 1.0) < 0.05 and best_i["roi_lcb_pct"] > 0:
            verdicts["m1_cap_m3"] = ("GO", desc_i)
        elif best_i["z_vs_random"] >= 1.65 or best_i["online_roi_lcb_pct"] > 0 or best_i["roi_pct"] > 0:
            verdicts["m1_cap_m3"] = ("REFINE", desc_i)
        else:
            verdicts["m1_cap_m3"] = ("NO-GO", desc_i)

    # Build Section 5 Markdown and append/update preserving Sections 1-4 intact
    sample_out = next(iter(model_outputs.values()))
    n_oos_days = len(sample_out["dates"])
    oos_span = f"{sample_out['dates'][0]} .. {sample_out['dates'][-1]}"

    sec5 = [
        "## 5. Kết Quả Exploratory Re-Audit v2 (`T-59-B2` — Expanding Yearly WFO)",
        "",
        f"- **Phạm vi kiểm chứng (`Expanding Yearly WFO`):** OOS hàng năm `2019..2026` đến đúng mốc đóng băng thiết kế `design_cutoff_date = {design_cutoff}` (`{oos_span}`, tổng `{n_oos_days:,}` ngày OOS), mỗi fold chỉ train trên dữ liệu `< test_year_start - 30 ngày` (embargo 30 ngày).",
        "- **Sửa lỗi Drop Categorical:** Đã thay bộ lọc `is_numeric_dtype` bằng **Train-only Ordinal/Factorize Encoding** cho toàn bộ 10 cột chuỗi (`head`, `tail`, `sum_2`, `bazi_*`, `qimen_*`), giá trị lạ trong OOS ánh xạ về `-1` (0% rò rỉ tương lai).",
        f"- **Bảng giá sát hạch:** **OFFLINE (Quyết định chính)** `match2: {cost_off:.0f}/{pay_off:.0f}` (BE `{cost_off/pay_off*100:.2f}%`) | **ONLINE (Tham chiếu)** `match2: {cost_on:.0f}/{pay_on:.0f}` (BE `{cost_on/pay_on*100:.2f}%`) | `n_perm = {n_perm:,}`.",
        "- **Cấu hình so sánh:** `binary_d2` (`XGBClassifier max_depth=2, reg_lambda=2.0, min_child_weight=25, n_estimators=120, lr=0.05`) vs `rank_ndcg` (`DailyRankerClassifierAdapter`) trên 3 tập đặc trưng (`v2.6_causal`, `v2.7_full`, `v2.7_pruned` loại `year`, zero-var & low-var `std < 0.08` chỉ fit trên Train) và 3 tầng chọn lọc nhân quả (`All 100%`, `Top50%`, `Top25%`).",
        "",
        "### 5.1. So Sánh Mô Hình & Đặc Trưng Trên Tầng `All (100%)` (`k=1` và `k=3`)",
        "",
        "| Luồng | Mô hình | Bộ đặc trưng | Cột (Cat) | `k` | Hit / Lift | OFFLINE ROI / LCB | ONLINE ROI / LCB | `z` | `p_perm` | `p_holm` |",
        "|---|---|---|---:|---:|---|---|---|---|---:|---:|",
    ]

    for r in eval_rows:
        if r["tier"] != "All":
            continue
        ph = f"`{r['p_holm']:.4f}`" if "p_holm" in r else "`-`"
        sec5.append(
            f"| `{r['stream']}` | `{r['model_family']}` | `{r['feature_set']}` | {r['n_kept_2026']} ({r['n_cat_enc']}) | {r['k']} | "
            f"{r['hit_rate']:.2f}% (`{r['lift_pct']:+.2f}%`) | `{r['roi_pct']:+.2f}%` / `{r['roi_lcb_pct']:+.2f}%` | "
            f"`{r['online_roi_pct']:+.2f}%` / `{r['online_roi_lcb_pct']:+.2f}%` | `{r['z_vs_random']:+.2f}` | `{r['p_perm']:.4f}` | {ph} |"
        )

    sec5 += [
        "",
        "### 5.2. Hiệu Ứng Chọn Lọc Sniper `p_abs` (`All` vs `Top50%` vs `Top25%` trên `v2.7_full` & `v2.7_pruned`, `k=1`)",
        "",
        "| Luồng | Mô hình | Bộ đặc trưng | Tầng phủ | Số ngày | Hit / Lift | OFFLINE ROI / LCB | ONLINE ROI / LCB | `z` | `p_perm` | `p_holm` |",
        "|---|---|---|---|---:|---|---|---|---|---:|---:|",
    ]
    for r in eval_rows:
        if r["k"] != 1 or not r["feature_set"].startswith("v2.7"):
            continue
        ph = f"`{r['p_holm']:.4f}`" if "p_holm" in r else "`-`"
        sec5.append(
            f"| `{r['stream']}` | `{r['model_family']}` | `{r['feature_set']}` | `{r['tier']}` | {r['active_days']} | "
            f"{r['hit_rate']:.2f}% (`{r['lift_pct']:+.2f}%`) | `{r['roi_pct']:+.2f}%` / `{r['roi_lcb_pct']:+.2f}%` | "
            f"`{r['online_roi_pct']:+.2f}%` / `{r['online_roi_lcb_pct']:+.2f}%` | `{r['z_vs_random']:+.2f}` | `{r['p_perm']:.4f}` | {ph} |"
        )

    if intersection_rows:
        sec5 += [
            "",
            "### 5.3. Giao Thoa `M1 ∩ M3` (`m1_match2` ∩ `m3_match2`, `binary:logistic` depth=2)",
            "",
            "| Quy tắc giao thoa | Bộ đặc trưng | Tầng | Số ngày / `avg_k` | Hit / Lift | OFFLINE ROI / LCB | ONLINE ROI / LCB | `z` | `p_perm` | `p_holm` |",
            "|---|---|---|---|---|---|---|---|---:|---:|",
        ]
        for r in intersection_rows:
            ph = f"`{r['p_holm']:.4f}`" if "p_holm" in r else "`-`"
            sec5.append(
                f"| `{r['rule']}` | `{r['feature_set']}` | `{r['tier']}` | {r['active_days']} / {r['avg_k']:.2f} | "
                f"{r['hit_rate']:.2f}% (`{r['lift_pct']:+.2f}%`) | `{r['roi_pct']:+.2f}%` / `{r['roi_lcb_pct']:+.2f}%` | "
                f"`{r['online_roi_pct']:+.2f}%` / `{r['online_roi_lcb_pct']:+.2f}%` | `{r['z_vs_random']:+.2f}` | `{r['p_perm']:.4f}` | {ph} |"
            )

    sec5 += [
        "",
        "### 5.4. Kết Luận Cổng Exploratory Re-Audit v2 (`T-59-B2` — OFFLINE Primary / ONLINE Reference)",
        "",
        "| Mục tiêu | Quyết định | Tóm tắt định lượng |",
        "|---|---|---|",
    ]
    for skey, (verdict, reason) in verdicts.items():
        sec5.append(f"| `{skey}` | **{verdict}** | {reason} |")

    out_p = Path(output_report)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if out_p.exists():
        existing = out_p.read_text(encoding="utf-8")
        marker = "\n## 5. "
        idx = existing.find(marker)
        if idx != -1:
            existing = existing[:idx]
        content = existing.rstrip() + "\n\n" + "\n".join(sec5) + "\n"
    else:
        content = "\n".join(sec5) + "\n"
    out_p.write_text(content, encoding="utf-8")

    return {
        "mode": "expanding_wfo",
        "design_cutoff_date": design_cutoff,
        "oos_span": oos_span,
        "n_oos_days": n_oos_days,
        "stream_verdicts": verdicts,
        "eval_rows": eval_rows,
        "intersection_rows": intersection_rows,
        "report_path": str(out_p),
    }


def main():
    parser = argparse.ArgumentParser(description="Sprint 59 Phase 2: M1/M2/M3 Backtest vs Random Gate")
    parser.add_argument("--streams", type=str, default="all")
    parser.add_argument("--n-perm", type=int, default=2000)
    parser.add_argument("--mode", type=str, choices=["static", "expanding_wfo"], default="static")
    args = parser.parse_args()
    if args.mode == "expanding_wfo":
        streams_arg = "m1_match2,m2_match2,m3_match2" if args.streams.strip().lower() == "all" else args.streams
        res = run_expanding_wfo_reaudit(streams=streams_arg, n_perm=args.n_perm)
        print(f"Expanding WFO Report updated: {res['report_path']} ({res['oos_span']}, {res['n_oos_days']} days)")
        print("=== EXPLORATORY RE-AUDIT V2 VERDICTS (GO / REFINE / NO-GO) ===")
        for k, (v, r) in res["stream_verdicts"].items():
            print(f"  {k:12s}: {v:6s} | {r}")
    else:
        res = run_backtest_vs_random(streams=args.streams, n_perm=args.n_perm)
        print(f"Report written: {res['report_path']}")
        print("=== STREAM VERDICTS (GO / REFINE / NO-GO) ===")
        for k, (v, r) in res["stream_verdicts"].items():
            print(f"  {k:12s}: {v:6s} | {r}")


if __name__ == "__main__":
    main()
