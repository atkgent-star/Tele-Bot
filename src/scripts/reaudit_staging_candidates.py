# -*- coding: utf-8 -*-
"""
reaudit_staging_candidates.py — Idempotent Stage 3/4 Re-Audit Helper (T-61-06 / R1-7)
======================================================================================
Restores any candidate incorrectly quarantined due to pre-Sprint-61 infra traps
(HORIZON_NOT_EVALUABLE / STRICT_OOS_ZERO_DAYS), prunes stale *_audit.json & cemetery
entries, and triggers AutonomousPipeline in safe 'review' mode (never auto-promote).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from filelock import FileLock

INFRA_TRAP_TOKENS = ("HORIZON_NOT_EVALUABLE", "STRICT_OOS_ZERO_DAYS")


def _audit_has_infra_trap(audit_path: Path) -> bool:
    try:
        with open(audit_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        patterns = " ".join(
            str(x) for x in (list(data.get("bug_patterns") or []) + list(data.get("issues") or []))
        ).upper()
        return any(tok in patterns for tok in INFRA_TRAP_TOKENS)
    except Exception:
        return False


def _prune_cemetery_entries(cemetery_file: str, candidate_ids: List[str]) -> int:
    if not candidate_ids or not os.path.isfile(cemetery_file):
        return 0
    targets = set(candidate_ids)
    kept_lines: List[str] = []
    removed = 0
    with open(cemetery_file, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            try:
                rec = json.loads(s)
                if isinstance(rec, dict) and rec.get("candidate_id") in targets:
                    removed += 1
                    continue
            except Exception:
                pass
            kept_lines.append(s)
    if removed > 0:
        tmp = f"{cemetery_file}.{uuid.uuid4().hex}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            for item in kept_lines:
                f.write(item + "\n")
        os.replace(tmp, cemetery_file)
    return removed


def prepare_reaudit_candidates(
    candidate_ids: Optional[List[str]] = None,
    staging_dir: str = "models_staging",
    champion_dir: str = "models_champion",
    cemetery_file: str = os.path.join("cache", "evolution_cemetery.jsonl"),
    lock_file: str = os.path.join("cache", "cloud_candidate_staging.lock"),
) -> Dict[str, Any]:
    """Restore infra-trapped candidates from quarantine if needed and remove stale _audit.json."""
    stg = Path(staging_dir)
    q_dir = Path(champion_dir) / "quarantine"
    stg.mkdir(parents=True, exist_ok=True)
    explicit_set = {c.strip() for c in (candidate_ids or []) if c and c.strip()}

    restored: List[str] = []
    ready: List[str] = []

    os.makedirs(os.path.dirname(os.path.abspath(lock_file)), exist_ok=True)
    with FileLock(lock_file, timeout=15.0):
        # 1. Rescue quarantined bundles bitten by old Engine infra traps
        if q_dir.is_dir():
            for af in sorted(q_dir.glob("*_audit.json")):
                base = af.name[:-len("_audit.json")]
                if explicit_set and base not in explicit_set:
                    continue
                if explicit_set or _audit_has_infra_trap(af):
                    if not (q_dir / f"{base}_threshold.json").is_file():
                        continue
                    af.unlink(missing_ok=True)
                    for item in list(q_dir.glob(f"{base}*")):
                        if item.is_file():
                            shutil.move(str(item), str(stg / item.name))
                    restored.append(base)
                    ready.append(base)

        # 2. Detect matching bundles already in staging
        for af in sorted(stg.glob("*_audit.json")):
            base = af.name[:-len("_audit.json")]
            if base in ready:
                continue
            if explicit_set and base not in explicit_set:
                continue
            if not (stg / f"{base}_threshold.json").is_file():
                continue
            if explicit_set or _audit_has_infra_trap(af):
                af.unlink(missing_ok=True)
                ready.append(base)

        # If caller explicitly passed candidate_ids without existing _audit.json
        for cid in sorted(explicit_set):
            if cid not in ready and (stg / f"{cid}_threshold.json").is_file():
                ready.append(cid)

        pruned_cemetery = _prune_cemetery_entries(cemetery_file, restored)

    return {
        "candidates": sorted(set(ready)),
        "restored_from_quarantine": sorted(set(restored)),
        "pruned_cemetery": pruned_cemetery,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-audit staging candidates safely after Stage 3/4 upgrade")
    parser.add_argument("--candidates", default="", help="Comma-separated candidate IDs (default: auto-detect infra traps)")
    parser.add_argument("--mode", default="review", choices=["review", "auto"], help="Pipeline mode (default: review)")
    parser.add_argument("--dry-run", action="store_true", help="Inspect only without triggering pipeline")
    args = parser.parse_args(argv)

    cand_list = [c.strip() for c in args.candidates.split(",") if c.strip()] if args.candidates else None
    if args.dry_run:
        stg = Path("models_staging")
        q_dir = Path("models_champion") / "quarantine"
        matches: List[str] = []
        for root in (stg, q_dir):
            if not root.is_dir():
                continue
            for af in sorted(root.glob("*_audit.json")):
                base = af.name[:-len("_audit.json")]
                if cand_list and base not in cand_list:
                    continue
                if cand_list or _audit_has_infra_trap(af):
                    matches.append(f"{root.name}/{base}")
        print(f"[DRY-RUN] Matched {len(matches)} candidates: {matches}")
        return 0

    prep = prepare_reaudit_candidates(candidate_ids=cand_list)
    targets = prep["candidates"]
    print(f"[REAUDIT] Prepared targets={targets}, restored={prep['restored_from_quarantine']}, pruned_cemetery={prep['pruned_cemetery']}")
    if not targets:
        return 0

    from src.mlops.autonomous_queue import enqueue_autonomous_job
    from src.mlops.autonomous_pipeline import autonomous_orchestrator

    run_id = f"reaudit_{uuid.uuid4().hex[:10]}"
    enqueue_autonomous_job(job_id=run_id, mode=args.mode, champion_hash=run_id, candidate_ids=targets)
    report = autonomous_orchestrator.run_autonomous_cycle(mode=args.mode, champion_hash=run_id, job_id=run_id, candidate_ids=targets)
    print(f"[REAUDIT] Finished run_id={run_id} status={report.get('status')}")
    return 0 if report.get("status") == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
