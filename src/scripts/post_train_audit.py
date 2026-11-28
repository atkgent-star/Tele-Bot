# -*- coding: utf-8 -*-
"""
post_train_audit.py — 9-Item Post-Train & Pre-Promotion Audit Gate (AC-FOR-031 / Section 1.3.4).
=================================================================================================
Thực thi đủ 9 hạng mục kiểm tra bắt buộc trước khi promote champion mới hoặc xuất Cloud Train:
1. feature_names đúng schema v2.6_causal, không chứa cột mục tiêu.
2. Quét tương quan feature–target ngày T (|corr| < 0.15).
3. Cửa sổ audit thuần OOS sau trained_at/harvested_at (in_sample_overlap_days == 0).
4. settlement_version khớp stream theo SSoT (MULTI_HIT_PER_NUMBER cho match2, ONCE_PER_DAY cho combo2/top2).
5. Payload Cloud Train < 500 MB, 0 file .jsonl, 0 .db/.sqlite trong cache/models/models_champion, 0 file > 50 MB ở models_champion.
6. Suy luận lặp 5 ngày gần nhất cho kết quả xác định (deterministic replay max_abs_diff < 1e-9).
7. Đồng bộ hash & số liệu giữa _audit.json <-> holdout_results.json <-> trade_champions.json.
8. So sánh hiệu suất OOS hiện tại với baseline 60 ngày (.abi_cache/tasks/ml-forensic-v2-baseline.json).
9. Chính sách Shadow 14 ngày & PromotionGate readiness trước khi đưa lên LIVE.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import zipfile
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import xgboost as xgb

from src.data.feature_cache import SCHEMA_VERSION
from src.data.prize_contract import settlement_version_for_stream
from src.mlops.promotion_gate import PromotionGate, resolve_candidate_bundle
from src.scripts.leakage_scan import (
    FORBIDDEN_TARGET_COLS,
    prepare_champion_dmatrix_frame,
    run_leakage_scan,
)
from src.strategy.feature_engineer import FeatureEngineer

ROOT = pathlib.Path(__file__).resolve().parents[2]


_NON_MODEL_SIDECAR_SUFFIXES = (
    "_audit.json",
    "_threshold.json",
    "_encode_maps.json",
    "_equity_curve.json",
    "_preprocessing.json",
    "_xai_importance.json",
    "_calibration.json",
    "_activation.json",
    "_macro_only.json",
    "_element_router.joblib",
    "_element_router.pkl",
    "_regime_codebook.joblib",
    "_pca_encoder.pkl",
    "_regime_scaler.pkl",
)


def _find_model_file(champ_root: pathlib.Path, mid: str) -> Optional[pathlib.Path]:
    """Find model weight artifact across .joblib, .pkl, and .json (Tìm file weights model theo thứ tự .joblib/.pkl/.json)."""
    for ext in (".joblib", ".pkl", ".json"):
        cand = champ_root / f"{mid}{ext}"
        if cand.exists() and not cand.name.endswith(_NON_MODEL_SIDECAR_SUFFIXES):
            return cand
    return None


def _extract_feature_names_any(model_obj: Any) -> List[str]:
    """Extract feature names from XGBoost Booster or MultiFamilyModelAdapter."""
    for owner in (model_obj, getattr(model_obj, "macro_model", None)):
        if owner is None:
            continue
        for attr in ("feature_names", "feature_names_in_"):
            val = getattr(owner, attr, None)
            if val is not None and len(val) > 0:
                return [str(c) for c in val]
    return []


def _resolve_target_models(
    model_ids: Optional[List[str]] = None,
    job: Optional[str] = None,
    all_active: bool = False,
    holdout_path: str = "cache/holdout_results.json",
    trade_champions_path: str = "config/trade_champions.json",
    champion_dir: str = "models_champion",
) -> List[str]:
    if model_ids:
        return list(dict.fromkeys(model_ids))

    champ_root = pathlib.Path(champion_dir)
    resolved: List[str] = []
    if job and job != "latest":
        staging_dir = ROOT / "models_staging"
        if staging_dir.exists():
            for ext in ("*.joblib", "*.pkl", "*.json"):
                for p in sorted(staging_dir.glob(ext)):
                    if p.name.endswith(_NON_MODEL_SIDECAR_SUFFIXES):
                        continue
                    if job in p.name and p.stem not in resolved:
                        resolved.append(p.stem)
        if resolved:
            return resolved

    if all_active or job == "latest" or not model_ids:
        hp = pathlib.Path(holdout_path)
        if hp.exists():
            hdata = json.loads(hp.read_text(encoding="utf-8"))
            for item in hdata.get("champions", []):
                name = item.get("name")
                if name and _find_model_file(champ_root, name) is not None:
                    if name not in resolved:
                        resolved.append(name)

        tp = pathlib.Path(trade_champions_path)
        if tp.exists():
            tdata = json.loads(tp.read_text(encoding="utf-8"))
            for item in tdata.get("shadow_models", []):
                name = item.get("model") if isinstance(item, dict) else item
                if name and _find_model_file(champ_root, name) is not None:
                    if name not in resolved:
                        resolved.append(name)

        if champ_root.exists() and not resolved:
            for ext in ("*.joblib", "*.pkl", "*.json"):
                for p in sorted(champ_root.glob(ext)):
                    if p.name.endswith(_NON_MODEL_SIDECAR_SUFFIXES):
                        continue
                    if (champ_root / f"{p.stem}_audit.json").exists() and p.stem not in resolved:
                        resolved.append(p.stem)

    return resolved


def _infer_stream(cand_id: str, audit_data: Dict[str, Any]) -> str:
    stream = str(audit_data.get("stream") or "").strip().lower()
    if stream:
        return stream
    cid = cand_id.lower()
    for tag in ("match2", "combo2", "top2", "match3", "top3"):
        if tag in cid:
            return tag
    return "match2"


def run_post_train_audit(
    model_ids: Optional[List[str]] = None,
    job: Optional[str] = None,
    all_active: bool = False,
    zip_path: str = "export_to_kaggle/dinhso_core.zip",
    skip_zip: bool = False,
    baseline_path: str = ".abi_cache/tasks/ml-forensic-v2-baseline.json",
    trade_champions_path: str = "config/trade_champions.json",
    holdout_path: str = "cache/holdout_results.json",
    champion_dir: str = "models_champion",
    df_features: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """Execute 9-item Post-Train & Pre-Promotion Audit Gate (Thực thi đủ 9 mục kiểm tra post-train)."""
    targets = _resolve_target_models(
        model_ids=model_ids,
        job=job,
        all_active=all_active,
        holdout_path=holdout_path,
        trade_champions_path=trade_champions_path,
        champion_dir=champion_dir,
    )
    if not targets:
        return {
            "passed": False,
            "checks_passed": 0,
            "checks_total": 9,
            "error": "No target models resolved for post_train_audit",
            "models": [],
            "checks": {},
        }

    if df_features is None:
        df_features = FeatureEngineer.build_dataset(region_code="MB", mode="train", use_cache=True)

    df_cols = set(df_features.columns)
    champ_root = pathlib.Path(champion_dir)

    # Load holdout & trade_champions & baseline once
    holdout_data = (
        json.loads(pathlib.Path(holdout_path).read_text(encoding="utf-8"))
        if pathlib.Path(holdout_path).exists()
        else {}
    )
    holdout_by_name = {
        c.get("name"): c for c in holdout_data.get("champions", []) if isinstance(c, dict) and c.get("name")
    }
    tc_data = (
        json.loads(pathlib.Path(trade_champions_path).read_text(encoding="utf-8"))
        if pathlib.Path(trade_champions_path).exists()
        else {}
    )
    shadow_set = {
        s.get("model") if isinstance(s, dict) else s
        for s in tc_data.get("shadow_models", [])
        if s
    }
    quarantine_set = {
        q.get("model") if isinstance(q, dict) else q
        for q in tc_data.get("quarantined", [])
        if q
    }

    audits: Dict[str, Dict[str, Any]] = {}
    boosters: Dict[str, Any] = {}
    model_paths: Dict[str, pathlib.Path] = {}
    manifests: Dict[str, Any] = {}
    load_errors: Dict[str, str] = {}

    for mid in targets:
        mfile = _find_model_file(champ_root, mid)
        afile = champ_root / f"{mid}_audit.json"
        if mfile is None or not afile.exists():
            load_errors[mid] = f"Missing model ({mfile is not None}) or audit ({afile.exists()})"
            continue
        audits[mid] = json.loads(afile.read_text(encoding="utf-8"))
        if str(mfile).lower().endswith((".joblib", ".pkl")):
            import joblib as _joblib
            booster = _joblib.load(str(mfile))
        else:
            booster = xgb.Booster()
            booster.load_model(str(mfile))
        boosters[mid] = booster
        model_paths[mid] = mfile
        manifests[mid] = resolve_candidate_bundle(str(champ_root), mid)

    if load_errors:
        return {
            "passed": False,
            "checks_passed": 0,
            "checks_total": 9,
            "models": targets,
            "error": load_errors,
            "checks": {},
        }

    # ── Check 1: feature_names valid schema & 0 targets ──────────────────────
    c1_details: List[Dict[str, Any]] = []
    c1_ok = True
    for mid, booster in boosters.items():
        fnames = _extract_feature_names_any(booster)
        leaked_targets = [f for f in fnames if f in FORBIDDEN_TARGET_COLS]
        missing_non_pca = [
            f for f in fnames
            if not str(f).startswith(("pca_dim_", "pca_", "cs_z_", "rx_")) and f not in df_cols
        ]
        # Verify base feature exists for any derived cs_z_<col> or rx_<anchor>_x_d<k> feature
        for f in fnames:
            if str(f).startswith("cs_z_"):
                base_col = str(f)[5:]
                if base_col in FORBIDDEN_TARGET_COLS:
                    leaked_targets.append(f)
                elif base_col not in df_cols:
                    missing_non_pca.append(f)
            elif str(f).startswith("rx_") and "_x_d" in str(f):
                anchor_part, dim_suffix = str(f)[3:].rsplit("_x_d", 1)
                reg_col = f"regime_dim_{dim_suffix}"
                if anchor_part in FORBIDDEN_TARGET_COLS or reg_col in FORBIDDEN_TARGET_COLS:
                    leaked_targets.append(f)
                else:
                    if anchor_part not in df_cols:
                        missing_non_pca.append(anchor_part)
                    if reg_col not in df_cols:
                        missing_non_pca.append(reg_col)
        ok = (len(fnames) > 0) and (len(leaked_targets) == 0) and (len(missing_non_pca) == 0)
        if not ok:
            c1_ok = False
        c1_details.append({
            "model": mid,
            "passed": ok,
            "n_features": len(fnames),
            "leaked_targets": leaked_targets,
            "missing_non_pca": missing_non_pca,
        })

    # ── Check 2: Day-T feature-target correlation scan ───────────────────────
    leak_scan = run_leakage_scan(region="MB", df=df_features, check_champions=False, corr_threshold=0.15)
    corr_chk = leak_scan.get("checks", {}).get("day_t_feature_target_corr", {})
    c2_ok = bool(corr_chk.get("passed"))

    # ── Check 3: Strict OOS window after trained_at/harvested_at ─────────────
    c3_details: List[Dict[str, Any]] = []
    c3_ok = True
    for mid, aud in audits.items():
        overlap = aud.get("in_sample_overlap_days")
        strict_start = aud.get("strict_oos_start") or aud.get("window_start")
        cutoff = aud.get("oos_cutoff_date")
        after_cutoff = True
        if cutoff and strict_start:
            after_cutoff = str(strict_start)[:10] > str(cutoff)[:10]
        ok = (
            aud.get("status") == "PASS"
            and bool(aud.get("production_safe"))
            and overlap == 0
            and bool(strict_start)
            and after_cutoff
        )
        if not ok:
            c3_ok = False
        c3_details.append({
            "model": mid,
            "passed": ok,
            "status": aud.get("status"),
            "in_sample_overlap_days": overlap,
            "oos_cutoff_date": cutoff,
            "strict_oos_start": strict_start,
        })

    # ── Check 4: Settlement version SSoT match ───────────────────────────────
    c4_details: List[Dict[str, Any]] = []
    c4_ok = True
    for mid, aud in audits.items():
        stream = _infer_stream(mid, aud)
        expected_sv = settlement_version_for_stream(stream)
        actual_sv = aud.get("settlement_version")
        ok = actual_sv == expected_sv
        if not ok:
            c4_ok = False
        c4_details.append({
            "model": mid,
            "passed": ok,
            "stream": stream,
            "expected": expected_sv,
            "actual": actual_sv,
        })

    # ── Check 5: Cloud Train payload guard ───────────────────────────────────
    max_zip_bytes = 500 * 1024 * 1024
    max_champ_file_bytes = 50 * 1024 * 1024
    if skip_zip:
        c5 = {"passed": True, "skipped": True}
    else:
        zp = pathlib.Path(zip_path)
        if not zp.exists():
            c5 = {"passed": False, "reason": f"ZIP not found: {zip_path}"}
        else:
            zip_bytes = zp.stat().st_size
            jsonl_files: List[str] = []
            forbidden_db_files: List[str] = []
            oversized_champ_files: List[str] = []
            dinhso_db_mb = 0.0
            bad_crc = None
            entry_count = 0
            with zipfile.ZipFile(zp, "r") as zf:
                bad_crc = zf.testzip()
                infos = zf.infolist()
                entry_count = len(infos)
                for info in infos:
                    norm_name = info.filename.replace("\\", "/")
                    low = norm_name.lower()
                    if low.endswith(".jsonl"):
                        jsonl_files.append(norm_name)
                    if low.endswith((".db", ".sqlite")) and norm_name != "dinhso.db":
                        forbidden_db_files.append(norm_name)
                    if norm_name == "dinhso.db":
                        dinhso_db_mb = round(info.file_size / (1024 * 1024), 2)
                    if norm_name.startswith("models_champion/") and info.file_size > max_champ_file_bytes:
                        oversized_champ_files.append(norm_name)

            c5_ok = (
                (zip_bytes < max_zip_bytes)
                and (len(jsonl_files) == 0)
                and (len(forbidden_db_files) == 0)
                and (len(oversized_champ_files) == 0)
                and (bad_crc is None)
            )
            c5 = {
                "passed": c5_ok,
                "zip_path": str(zp),
                "zip_size_mb": round(zip_bytes / (1024 * 1024), 2),
                "max_zip_mb": 500.0,
                "entry_count": entry_count,
                "dinhso_db_uncompressed_mb": dinhso_db_mb,
                "jsonl_files": jsonl_files,
                "forbidden_db_files": forbidden_db_files,
                "oversized_champion_files": oversized_champ_files,
                "crc_ok": bad_crc is None,
            }

    # ── Check 6: Deterministic 5-day replay ──────────────────────────────────
    c6_details: List[Dict[str, Any]] = []
    c6_ok = True
    all_dates = sorted(str(d) for d in df_features["date"].unique()) if "date" in df_features.columns else []
    replay_dates = all_dates[-5:] if len(all_dates) >= 5 else all_dates
    replay_slice = df_features[df_features["date"].isin(replay_dates)].copy() if replay_dates else df_features.copy()

    for mid, booster in boosters.items():
        mfile = str(model_paths.get(mid, champ_root / f"{mid}.json"))
        X_rep, _, _ = prepare_champion_dmatrix_frame(replay_slice, booster, mfile)
        if hasattr(booster, "predict_proba"):
            p1_raw = booster.predict_proba(X_rep)
            p2_raw = booster.predict_proba(X_rep)
            p1 = p1_raw[:, 1] if getattr(p1_raw, "ndim", 1) == 2 else np.asarray(p1_raw, dtype=np.float64)
            p2 = p2_raw[:, 1] if getattr(p2_raw, "ndim", 1) == 2 else np.asarray(p2_raw, dtype=np.float64)
        else:
            dmat1 = xgb.DMatrix(X_rep)
            dmat2 = xgb.DMatrix(X_rep)
            p1 = booster.predict(dmat1)
            p2 = booster.predict(dmat2)
        diff = float(np.max(np.abs(p1 - p2))) if len(p1) > 0 else float("inf")
        finite_ok = bool(len(p1) > 0 and np.all(np.isfinite(p1)) and np.all((p1 >= 0.0) & (p1 <= 1.0)))
        non_deg = bool(len(p1) > 1 and float(np.std(p1)) > 1e-9)
        ok = finite_ok and non_deg and (diff < 1e-9)
        if not ok:
            c6_ok = False
        c6_details.append({
            "model": mid,
            "passed": ok,
            "replay_dates": replay_dates,
            "rows": int(len(p1)),
            "max_abs_diff": diff,
            "proba_std": round(float(np.std(p1)), 6) if len(p1) > 0 else 0.0,
        })

    # ── Check 7: Artifact hash & holdout_results <-> trade_champions sync ────
    c7_details: List[Dict[str, Any]] = []
    c7_ok = True
    for mid, aud in audits.items():
        man = manifests[mid]
        bundle_hash_match = aud.get("bundle_hash") == man.bundle_hash
        is_shadow = mid in shadow_set
        is_quarantined = mid in quarantine_set
        hold_entry = holdout_by_name.get(mid)
        if hold_entry is not None:
            audit_pnl = float(aud.get("sandbox_simulated", {}).get("pnl", aud.get("net_pnl", 0.0)))
            holdout_pnl = float(hold_entry.get("net_pnl", -999999.0))
            holdout_match = abs(audit_pnl - holdout_pnl) < 1e-3
        else:
            # Active champions MUST appear in holdout_results.json; shadow models may be omitted from holdout
            holdout_match = is_shadow

        ok = bundle_hash_match and holdout_match and (not is_quarantined)
        if not ok:
            c7_ok = False
        c7_details.append({
            "model": mid,
            "passed": ok,
            "role": "SHADOW" if is_shadow else "ACTIVE",
            "bundle_hash_match": bundle_hash_match,
            "holdout_match": holdout_match,
            "in_quarantined": is_quarantined,
        })

    # ── Check 8: Baseline 60-day comparison ──────────────────────────────────
    bp = pathlib.Path(baseline_path)
    if not bp.exists():
        c8 = {"passed": False, "reason": f"Baseline file not found: {baseline_path}"}
    else:
        bdata = json.loads(bp.read_text(encoding="utf-8"))
        summary_rows = bdata.get("model_status_summary", [])
        stream_baseline: Dict[str, Dict[str, float]] = {}
        for row in summary_rows:
            mname = str(row.get("model_name") or "")
            agg = stream_baseline.setdefault(mname, {"count": 0.0, "actual_pnl_sum": 0.0})
            agg["count"] += float(row.get("count", 0) or 0)
            agg["actual_pnl_sum"] += float(row.get("actual_pnl_sum", 0.0) or 0.0)

        comparisons = []
        for mid, aud in audits.items():
            stream = _infer_stream(mid, aud)
            sb = aud.get("sandbox_simulated", {})
            comparisons.append({
                "model": mid,
                "stream": stream,
                "strict_oos_pnl_vnd": float(sb.get("pnl", 0.0)),
                "strict_oos_wr_pct": float(sb.get("win_rate", 0.0)),
                "strict_oos_trades": int(sb.get("trades", 0)),
                "baseline_60d_kvnd": round(stream_baseline.get(stream, {}).get("actual_pnl_sum", 0.0), 2),
                "baseline_60d_signals": int(stream_baseline.get(stream, {}).get("count", 0)),
            })
        c8 = {
            "passed": len(summary_rows) > 0,
            "baseline_generated_at": bdata.get("baseline_generated_at"),
            "window_days": bdata.get("window_days"),
            "comparisons": comparisons,
        }

    # ── Check 9: Shadow 14d & PromotionGate readiness ────────────────────────
    c9_details: List[Dict[str, Any]] = []
    c9_ok = len(tc_data.get("shadow_models", [])) >= 1
    for mid, aud in audits.items():
        verdict = PromotionGate.validate(manifests[mid], aud, quarantine=quarantine_set)
        if not verdict.eligible:
            c9_ok = False
        sb = aud.get("sandbox_simulated", {})
        req_cap = float(sb.get("required_capital", 0.0) or 0.0)
        max_dd = float(sb.get("max_drawdown_vnd", 0.0) or 0.0)
        dd_ratio = round(max_dd / req_cap, 4) if req_cap > 0 else 0.0
        days_eval = int(aud.get("days_evaluated", 0) or 0)
        trades = int(sb.get("trades", 0) or 0)
        wr = float(sb.get("win_rate", 0.0) or 0.0)
        dod_ready = (days_eval >= 70 and trades >= 60 and float(sb.get("pnl", 0.0)) > 0 and wr >= 30.75)
        c9_details.append({
            "model": mid,
            "role": "SHADOW" if mid in shadow_set else "ACTIVE",
            "promotion_gate_eligible": verdict.eligible,
            "reason_codes": verdict.reason_codes,
            "days_evaluated": days_eval,
            "trades": trades,
            "win_rate": wr,
            "dd_over_capital": dd_ratio,
            "dod_candidate_ready_for_14d_shadow": dod_ready,
            "shadow_required_days": 14,
        })

    checks: Dict[str, Any] = {
        "1_feature_schema_no_targets": {"passed": c1_ok, "schema_version": SCHEMA_VERSION, "models": c1_details},
        "2_day_t_correlation_scan": {"passed": c2_ok, "max_abs_corr": corr_chk.get("max_abs_corr"), "top_5_corr": corr_chk.get("top_5_corr")},
        "3_strict_oos_after_trained_at": {"passed": c3_ok, "models": c3_details},
        "4_settlement_version_match": {"passed": c4_ok, "models": c4_details},
        "5_cloud_payload_guard": c5,
        "6_deterministic_5d_replay": {"passed": c6_ok, "models": c6_details},
        "7_artifact_hash_sync": {"passed": c7_ok, "models": c7_details},
        "8_baseline_comparison": c8,
        "9_shadow_gate_readiness": {
            "passed": c9_ok,
            "min_shadow_days": 14,
            "shadow_models": list(shadow_set),
            "models": c9_details,
        },
    }

    checks_passed = sum(1 for v in checks.values() if v.get("passed"))
    all_passed = checks_passed == 9
    return {
        "passed": all_passed,
        "checks_passed": checks_passed,
        "checks_total": 9,
        "schema_version": SCHEMA_VERSION,
        "models": list(audits.keys()),
        "checks": checks,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="9-Item Post-Train & Pre-Promotion Audit Gate")
    parser.add_argument("--job", default=None, help="Job ID or 'latest'")
    parser.add_argument("--model", action="append", default=None, help="Specific candidate_id (repeatable)")
    parser.add_argument("--all-active", action="store_true", help="Audit all active & shadow models in champions")
    parser.add_argument("--zip-path", default="export_to_kaggle/dinhso_core.zip", help="Cloud package ZIP path")
    parser.add_argument("--skip-zip", action="store_true", help="Skip ZIP payload validation")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    res = run_post_train_audit(
        model_ids=args.model,
        job=args.job,
        all_active=args.all_active or (not args.model and not args.job),
        zip_path=args.zip_path,
        skip_zip=args.skip_zip,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        status = "PASS" if res["passed"] else "FAIL"
        print(f"=== POST-TRAIN AUDIT [{status}] {res['checks_passed']}/{res['checks_total']} CHECKS | models={res['models']} ===")
        for k, chk in res.get("checks", {}).items():
            mark = "PASS" if chk.get("passed") else "FAIL"
            print(f"  [{mark}] {k}")
        if not res["passed"]:
            print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
