"""Train a bounded M1 Match2 experiment without publishing a champion.

All outputs and the working directory are confined to .abi_cache/tmp.  This
experiment does not run the WFO champion selection or post-promote pipeline.
"""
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
    parser.add_argument("--feature-cache", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--days", type=int, default=200)
    parser.add_argument("--reference-threshold", help="Fixed reference gene/threshold for exploratory sandbox replay")
    parser.add_argument("--wfo", action="store_true", help="Run the full cached dataset through isolated chronological walk-forward evaluation")
    parser.add_argument("--budget-seconds", type=float, default=900, help="WFO wall budget; includes finalization reserve")
    parser.add_argument("--audit-days", type=int, default=90, help="Days reserved outside WFO for an independent audit")
    parser.add_argument("--folds", type=int, default=10, help="Number of chronological folds for isolated WFO")
    parser.add_argument("--trials-per-fold", type=int, default=15, help="Minimum complete Optuna trials per fold")
    parser.add_argument("--swarm-top-k", type=int, default=1, help="Candidates evaluated per fold")
    parser.add_argument("--resume-db", help="Reuse a stopped isolated Optuna database from .abi_cache/tmp")
    args = parser.parse_args()
    if args.days < 30:
        parser.error("--days must be at least 30")

    cache_path = Path(args.feature_cache).resolve(strict=True)
    resume_path = Path(args.resume_db).resolve(strict=True) if args.resume_db else None
    reference_path = Path(args.reference_threshold).resolve(strict=True) if args.reference_threshold else None
    reference = json.loads(reference_path.read_text(encoding="utf-8")) if reference_path else None
    output = Path(args.output_dir).resolve()
    permitted = (ROOT / ".abi_cache" / "tmp").resolve()
    if resume_path and permitted not in resume_path.parents:
        parser.error("resume database must be inside .abi_cache/tmp")
    if output == permitted or permitted not in output.parents:
        parser.error("output must be a subdirectory of .abi_cache/tmp")
    if output.exists() and any(output.iterdir()):
        parser.error("output directory must be empty")
    output.mkdir(parents=True, exist_ok=True)
    os.chdir(output)
    os.environ["DINHSO_DB_PATH"] = str(output / "isolated.db")
    os.environ["DINHSO_MAX_THREADS"] = "2"

    import joblib
    import numpy as np
    import pandas as pd
    from sklearn.metrics import average_precision_score, log_loss
    from src.strategy.trainers.trainer_match2 import Match2Trainer
    from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper

    data = pd.read_parquet(cache_path)
    if not {"date", "number", "match_2_hits"}.issubset(data.columns):
        raise ValueError("Feature cache missing date, number or match_2_hits")
    data["date"] = pd.to_datetime(data["date"], errors="raise")
    if args.wfo:
        if args.budget_seconds <= 300:
            parser.error("WFO budget must exceed the 300-second finalization reserve")
        if args.audit_days < 1:
            parser.error("--audit-days must be positive")
        if args.folds < 3 or args.trials_per_fold < 1 or args.swarm_top_k < 1:
            parser.error("invalid WFO folds, trial count or swarm size")
        data = data.sort_values(["date", "number"]).reset_index(drop=True)
        all_days = sorted(data.date.dropna().unique())
        if len(all_days) <= args.audit_days:
            raise ValueError("Not enough days to reserve an independent audit set")
        audit_start = all_days[-args.audit_days]
        audit_data = data[data.date >= audit_start].copy()
        data = data[data.date < audit_start].copy()
        audit_data.to_parquet("independent_holdout.parquet", index=False)
        source_files = [
            "src/scripts/train_m1_isolated.py", "src/strategy/trainers/base_stream_trainer.py",
            "src/strategy/trainers/hierarchical_trainer.py", "src/strategy/trainers/trainer_match2.py",
            "src/strategy/cpcv_block_splitter.py", "src/strategy/vector_gene_encoder.py",
            "src/strategy/causal_wfo.py", "src/strategy/wfo_splitter.py",
            "src/strategy/evolutionary_gym.py", "src/pipeline/model_inference.py",
            "src/mlops/preprocessing_bundle.py", "src/mlops/model_registry.py",
            "src/scripts/audit_champion_gene.py", "src/scripts/audit_m1_wfo_isolated.py",
        ]
        def file_hash(path):
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            return digest.hexdigest()
        provenance = {
            "feature_cache_sha256": file_hash(cache_path),
            "holdout_sha256": file_hash(Path("independent_holdout.parquet")),
            "source_sha256": {name: file_hash(ROOT / name) for name in source_files},
            "audit_days": args.audit_days, "folds": args.folds, "swarm_top_k": args.swarm_top_k,
            "audit_start": str(audit_data.date.min().date()),
        }
        if resume_path:
            old_manifest_path = resume_path.parent.parent / "run_manifest.json"
            if not old_manifest_path.is_file():
                raise ValueError("Cannot resume unprovenanced Optuna database")
            old_manifest = json.loads(old_manifest_path.read_text(encoding="utf-8"))
            if any(old_manifest.get(key) != value for key, value in provenance.items()):
                raise ValueError("Resume database provenance does not match this dataset and training code")
        Path("run_manifest.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")
        from src.strategy.causal_wfo import build_causal_folds
        _, coverage = build_causal_folds(data, n_folds=args.folds,
            vault_days=int(os.environ.get("CPCV_VAULT_DAYS", "30")),
            gap_days=max(int(os.environ.get("CPCV_PURGE_DAYS", "5")), int(os.environ.get("EMBARGO_DAYS", "30"))))
        if resume_path:
            import sqlite3
            import optuna
            Path("models").mkdir(exist_ok=True)
            destination = Path("models/optuna_wfo_m1_match2.db")
            with sqlite3.connect(f"file:{resume_path.as_posix()}?mode=ro", uri=True) as source, sqlite3.connect(str(destination)) as target:
                source.backup(target)
            storage = f"sqlite:///{destination.as_posix()}"
            for summary in optuna.study.get_all_study_summaries(storage=storage):
                study = optuna.load_study(study_name=summary.study_name, storage=storage)
                for trial in study.trials:
                    if trial.state == optuna.trial.TrialState.RUNNING:
                        study.tell(trial.number, state=optuna.trial.TrialState.FAIL)
        trainer = Match2Trainer(module_name="m1")
        trainer._df_cache = data
        trainer._get_dataframe = lambda: data
        trainer.run_infinite_loop(loops=1, time_budget_seconds=args.budget_seconds, enable_post_promote=False,
            cpcv_folds=args.folds, max_trials_per_fold=args.trials_per_fold, swarm_top_k=args.swarm_top_k,
            fold_strategy="forward")
        import sqlite3
        with sqlite3.connect("models/optuna_wfo_m1_match2.db") as connection:
            completed = dict(connection.execute("SELECT s.study_name, COUNT(*) FROM trials t JOIN studies s ON t.study_id=s.study_id WHERE t.state='COMPLETE' GROUP BY s.study_name"))
        incomplete_folds = [i for i in range(1, args.folds + 1) if completed.get(f"wfo_m1_match2_fold{i}", 0) < args.trials_per_fold]
        report = {
            "status": "WFO_FINISHED_REQUIRES_INDEPENDENT_AUDIT",
            "production_certified": False,
            "feature_cache": str(cache_path),
            "feature_cache_sha256": provenance["feature_cache_sha256"],
            "rows": len(data), "date_range": [str(data.date.min().date()), str(data.date.max().date())],
            "independent_holdout_dates": [str(audit_data.date.min().date()), str(audit_data.date.max().date())],
            "independent_holdout_rows": len(audit_data),
            "candidate_models": sorted(str(p) for p in Path("models_champion").glob("*_threshold.json")),
            "post_promote_enabled": False,
            "folds": args.folds, "trials_per_fold": args.trials_per_fold, "swarm_top_k": args.swarm_top_k,
            "completed_trials": completed, "incomplete_folds": incomplete_folds,
            "coverage": coverage,
            "resumed_from": str(resume_path) if resume_path else None,
        }
        if not report["candidate_models"]:
            report["status"] = "NO_CANDIDATE"
        elif incomplete_folds:
            report["status"] = "INCOMPLETE_WFO"
        Path("wfo_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return
    dates = sorted(data["date"].dropna().unique())[-args.days:]
    if len(dates) < 30:
        raise ValueError("Not enough dated observations for train/validation/holdout")
    data = data[data["date"].isin(dates)].sort_values(["date", "number"]).reset_index(drop=True)
    n_holdout = max(1, len(dates) // 10)
    n_val = max(1, len(dates) // 10)
    train = data[data["date"] < dates[-(n_holdout + n_val)]]
    val = data[(data["date"] >= dates[-(n_holdout + n_val)]) & (data["date"] < dates[-n_holdout])]
    holdout = data[data["date"] >= dates[-n_holdout]]
    trainer = Match2Trainer(module_name="m1")
    trainer._df_cache = data
    X_train, y_train = trainer.prepare_data(train, "match_2_hits", fit_encoders=True)
    X_val, y_val, _ = trainer.prepare_data_with_index(val, "match_2_hits", fit_encoders=False)
    X_holdout, y_holdout, _ = trainer.prepare_data_with_index(holdout, "match_2_hits", fit_encoders=False)
    metrics = trainer.train(X_train, y_train, X_val, y_val)
    model = trainer.model
    if isinstance(model, HierarchicalWrapper):
        model.set_predict_context(holdout["number"].to_numpy(dtype=int))
    before = model.predict_proba(X_holdout)[:, 1]
    if isinstance(model, HierarchicalWrapper):
        model.save_bundle("model.pkl")
        reloaded = HierarchicalWrapper.load_bundle("model.pkl")
        reloaded.set_predict_context(holdout["number"].to_numpy(dtype=int))
    else:
        joblib.dump(model, "model.pkl")
        reloaded = joblib.load("model.pkl")
    joblib.dump(trainer.pca_encoder, "pca_encoder.pkl")
    Path("encode_maps.json").write_text(json.dumps(trainer.encode_maps, ensure_ascii=False, indent=2), encoding="utf-8")
    reloaded_trainer = Match2Trainer(module_name="m1")
    reloaded_trainer.pca_encoder = joblib.load("pca_encoder.pkl")
    reloaded_trainer.encode_maps = json.loads(Path("encode_maps.json").read_text(encoding="utf-8"))
    X_reloaded, _, _ = reloaded_trainer.prepare_data_with_index(holdout, "match_2_hits", fit_encoders=False)
    after = reloaded.predict_proba(X_reloaded)[:, 1]
    if not np.allclose(before, after, rtol=1e-6, atol=1e-8):
        raise RuntimeError("Predictions changed after model/preprocessing reload")
    report = {
        "status": "EXPERIMENT_ONLY", "production_certified": False,
        "feature_cache": str(cache_path),
        "train_dates": [str(train.date.min().date()), str(train.date.max().date())],
        "validation_dates": [str(val.date.min().date()), str(val.date.max().date())],
        "holdout_dates": [str(holdout.date.min().date()), str(holdout.date.max().date())],
        "rows": {"train": len(train), "validation": len(val), "holdout": len(holdout)},
        "validation_macro_metrics": {k: float(v) for k, v in metrics.items() if isinstance(v, (int, float, np.number))},
        "holdout_positive_rate": float(y_holdout.mean()),
        "holdout_average_precision": float(average_precision_score(y_holdout, after)),
        "holdout_log_loss": float(log_loss(y_holdout, after, labels=[0, 1])),
        "reload_max_abs_difference": float(np.max(np.abs(before - after))),
    }
    if reference is not None:
        from src.scripts.audit_champion_gene import evaluate_gene_sandbox, get_payout
        gene = reference.get("best_gene") or reference.get("gene") or {}
        percentile = float(gene.get("thr_pct", reference.get("threshold_pct", 95.0)))
        p_abs = float(reference.get("p_abs", 0.0))
        if not np.isfinite(percentile) or not 0 <= percentile <= 100 or not np.isfinite(p_abs) or not 0 <= p_abs <= 1:
            raise ValueError("Invalid reference percentile or P_abs")
        scored = holdout.assign(_score=after, _hit=(y_holdout.to_numpy() > 0))
        daily_results = {}
        for date, group in scored.groupby("date", sort=True):
            scores = group["_score"].to_numpy()
            selected = group[group["_score"] >= max(float(np.percentile(scores, percentile)), p_abs)] if scores.max() >= p_abs else group.iloc[0:0]
            daily_results[str(date.date())] = {"bets": len(selected), "hits": int(selected["_hit"].sum())}
        cost, payout = get_payout("MB", "match2")
        report["exploratory_replay"] = {
            "reference_threshold": str(reference_path), "percentile": percentile, "p_abs": p_abs,
            "assumptions": "Static reference gene, daily percentile and stream-level P_abs gate; not live inference or a production audit.",
            "daily_max_score_range": [float(scored.groupby("date")["_score"].max().min()), float(scored.groupby("date")["_score"].max().max())],
            "result": "INSUFFICIENT_TRADES" if not any(day["bets"] for day in daily_results.values()) else "EXPLORATORY_ONLY",
            "daily_results": daily_results,
            "sandbox": evaluate_gene_sandbox(daily_results, gene, "match2", payout, cost, days=0),
        }
    Path("experiment_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
