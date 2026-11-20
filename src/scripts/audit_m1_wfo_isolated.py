"""Audit an isolated M1 WFO candidate against a previously reserved holdout."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True)
    args = parser.parse_args()
    run_dir = Path(args.run_dir).resolve(strict=True)
    permitted = (ROOT / ".abi_cache" / "tmp").resolve()
    if run_dir == permitted or permitted not in run_dir.parents:
        parser.error("run directory must be under .abi_cache/tmp")
    os.chdir(run_dir)
    os.environ["DINHSO_DB_PATH"] = str(run_dir / "isolated.db")
    os.environ["DINHSO_MAX_THREADS"] = "2"

    import joblib
    import numpy as np
    import pandas as pd
    import xgboost as xgb
    from sklearn.metrics import average_precision_score
    from src.mlops.preprocessing_bundle import validate_live_preprocessing
    from src.pipeline.model_inference import run_m1_m2_inference
    from src.scripts.audit_champion_gene import audit_one_champion, evaluate_gene_sandbox, get_payout
    from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct
    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
    from src.strategy.trainers.trainer_match2 import Match2Trainer

    run = json.loads(Path("wfo_report.json").read_text(encoding="utf-8"))
    provenance_ok = False
    try:
        provenance = json.loads(Path("run_manifest.json").read_text(encoding="utf-8"))
        def digest(path):
            h = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    h.update(chunk)
            return h.hexdigest()
        source_hashes = provenance["source_sha256"]
        provenance_ok = bool(source_hashes) and all(
            ROOT in (ROOT / name).resolve().parents and digest((ROOT / name).resolve()) == expected
            for name, expected in source_hashes.items()
        ) and digest(Path("independent_holdout.parquet")) == provenance["holdout_sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        provenance_ok = False
    holdout = pd.read_parquet("independent_holdout.parquet")
    holdout["date"] = pd.to_datetime(holdout["date"], errors="raise")
    reports = []
    for threshold_name in run.get("candidate_models", []):
        threshold_path = Path(threshold_name).resolve(strict=True)
        if threshold_path.parent != (run_dir / "models_champion").resolve():
            raise ValueError("Candidate threshold escaped the isolated directory")
        name = threshold_path.name.removesuffix("_threshold.json")
        model_path = next((threshold_path.parent / f"{name}{ext}" for ext in (".pkl", ".json") if (threshold_path.parent / f"{name}{ext}").is_file()), None)
        if model_path is None:
            reports.append({"candidate": name, "status": "FAIL", "reason": "missing model"})
            continue
        valid, reason = validate_live_preprocessing(str(model_path))
        if not valid:
            reports.append({"candidate": name, "status": "FAIL", "reason": reason})
            continue
        threshold = json.loads(threshold_path.read_text(encoding="utf-8"))
        manifest = json.loads(model_path.with_name(name + "_preprocessing.json").read_text(encoding="utf-8"))
        gene = threshold.get("best_gene") or threshold.get("gene") or {}
        percentile = resolve_effective_thr_pct(gene.get("thr_pct", threshold.get("threshold_pct", 95)), "match2")
        p_abs = float(threshold.get("p_abs_oos_p10", threshold.get("p_abs", 0.0)))
        if not np.isfinite(p_abs) or not 0 <= p_abs <= 1:
            reports.append({"candidate": name, "status": "FAIL", "reason": "invalid P_abs"})
            continue
        os.environ["CIO_P_ABS_M1_MATCH2"] = str(p_abs)
        if model_path.suffix == ".pkl":
            model = HierarchicalWrapper.load_bundle(str(model_path))
        else:
            model = xgb.Booster()
            model.load_model(str(model_path))
        model.champion_path = str(model_path)
        processor = Match2Trainer(module_name="m1")
        processor.get_features = lambda _cols: manifest["feature_columns"]
        processor.encode_maps = json.loads(model_path.with_name(name + "_encode_maps.json").read_text(encoding="utf-8"))
        processor.pca_encoder = joblib.load(model_path.with_name(name + "_pca_encoder.pkl"))
        daily = {}
        all_y, all_scores = [], []
        max_delta = 0.0
        errors = []
        for date, group in holdout.groupby("date", sort=True):
            group = group.sort_values("number")
            numbers = [f"{int(n):02d}" for n in group["number"]]
            if len(numbers) != 100 or len(set(numbers)) != 100:
                errors.append(f"{date}: expected 100 distinct numbers")
                continue
            result = run_m1_m2_inference({"m1_match2": model}, group, numbers)
            raw = result.get("_raw_probas", {}).get("m1_match2")
            if raw is None or set(raw) != set(numbers):
                errors.append(f"{date}: production inference returned incomplete probabilities")
                continue
            X, y, _ = processor.prepare_data_with_index(group, "match_2_hits", fit_encoders=False)
            if hasattr(model, "set_predict_context"):
                model.set_predict_context(group["number"].to_numpy(dtype=int))
            expected = model.predict_proba(X)[:, 1] if hasattr(model, "predict_proba") else model.predict(xgb.DMatrix(X))
            scores = np.array([raw[number] for number in numbers], dtype=float)
            max_delta = max(max_delta, float(np.max(np.abs(expected - scores))))
            if not np.allclose(expected, scores, rtol=1e-6, atol=1e-8):
                errors.append(f"{date}: production inference differs from reloaded preprocessing")
            gated = result.get("m1_match2", {})
            floor = max(float(np.percentile(scores, percentile)), p_abs)
            selected = [i for i, number in enumerate(numbers) if number in gated and float(gated[number]) >= floor]
            daily[str(date.date())] = {"bets": len(selected), "hits": int((y.iloc[selected] > 0).sum())}
            all_y.extend(y.tolist())
            all_scores.extend(scores.tolist())
        cost, payout = get_payout("MB", "match2")
        sandbox = evaluate_gene_sandbox(daily, gene, "match2", payout, cost, days=0)
        oos_log = threshold_path.with_name(name + "_oos_audit.jsonl")
        has_oos = False
        if oos_log.exists():
            with oos_log.open("r", encoding="utf-8") as stream:
                has_oos = any(json.loads(line).get("allocated") is True for line in stream if line.strip())
        oos_audit = audit_one_champion(name, days=0, search_dir=str(threshold_path.parent)) if has_oos else {"status": "NOT_AUDITABLE", "reason": "no allocated OOS trades"}
        reasons = []
        if not provenance_ok:
            reasons.append("training code or independent holdout provenance is missing or changed")
        if errors or len(daily) != holdout["date"].nunique():
            reasons.append("production inference failed or produced different predictions")
        if sandbox["n_trades"] <= 0 or sandbox["pnl"] <= 0:
            reasons.append("independent holdout has no trades or nonpositive sandbox PnL")
        if oos_audit.get("status") != "PASS":
            reasons.append("independent OOS audit did not pass")
        coverage = run.get("coverage")
        if not isinstance(coverage, dict) or coverage.get("kind") != "forward" or not coverage.get("all_folds_causal") or not coverage.get("validation_windows_nonoverlapping"):
            reasons.append("causal walk-forward coverage is incomplete or unverified")
        if run.get("incomplete_folds") or run.get("status") == "INCOMPLETE_WFO":
            reasons.append("WFO did not complete the required trials for every fold")
        reasons.append("current champion lacks a bound PCA artifact; a reliable same-period comparison is unavailable")
        reports.append({
            "candidate": name, "status": "NOT_ELIGIBLE", "reasons": reasons,
            "days": len(daily), "percentile": percentile, "p_abs": p_abs,
            "average_precision": float(average_precision_score(all_y, all_scores)) if all_y else None,
            "positive_rate": float(np.mean(all_y)) if all_y else None,
            "max_inference_delta": max_delta, "inference_errors": errors,
            "holdout_sandbox": sandbox, "oos_audit": oos_audit,
        })
    report = {"status": "NO_CANDIDATE" if not reports else "AUDITED_NOT_PROMOTED", "production_certified": False, "provenance_verified": provenance_ok, "candidates": reports}
    Path("independent_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
