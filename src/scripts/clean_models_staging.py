# -*- coding: utf-8 -*-
"""
clean_models_staging.py — Whitelist-based Security & Hygiene Cleaner for models_staging/ (T-61-06)
==================================================================================================
- Permanently deletes sensitive credential files (kaggle.json, access_token) with NO backup.
- Moves non-candidate / orphan files to .abi_cache/tmp/staging_cleanup_archive_<ts>/.
- Preserves valid candidate bundles (matching *_threshold.json + weight file) and queued jobs.
- Safe by default (--dry-run); mutates only with --apply under cache/cloud_candidate_staging.lock.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set

from filelock import FileLock

SECRET_EXACT_NAMES = frozenset({"kaggle.json", "access_token", ".kaggle"})
ALLOWED_WEIGHT_EXTS = (".joblib", ".ubj", ".json", ".pkl")
ALLOWED_BUNDLE_SUFFIXES = (
    "_threshold.json",
    "_audit.json",
    "_preprocessing.json",
    "_encode_maps.json",
    "_activation.json",
    "_calibration.json",
    "_macro_only.json",
    "_equity_curve.json",
    "_xai_importance.json",
    "_equity_curve.png",
    "_xai_importance.png",
    "_pca_encoder.pkl",
    "_regime_scaler.pkl",
    "_element_router.joblib",
    "_element_router.pkl",
    "_oos_audit.jsonl",
)


def _load_queued_candidate_ids(queue_file: str = os.path.join("cache", "autonomous_pipeline_queue.json")) -> Set[str]:
    queued: Set[str] = set()
    if not os.path.isfile(queue_file):
        return queued
    try:
        with open(queue_file, "r", encoding="utf-8") as f:
            items = json.load(f) or []
        for entry in items:
            if isinstance(entry, dict) and entry.get("status") in ("QUEUED", "RUNNING"):
                for cid in entry.get("candidate_ids") or []:
                    if cid:
                        queued.add(str(cid))
    except Exception:
        pass
    return queued


def _extract_bundle_base(fname: str) -> str:
    for suf in ALLOWED_BUNDLE_SUFFIXES:
        if fname.endswith(suf):
            return fname[:-len(suf)]
    for ext in ALLOWED_WEIGHT_EXTS:
        if fname.endswith(ext):
            return fname[:-len(ext)]
    return ""


def _valid_staging_bases(staging_path: Path, queued_ids: Set[str]) -> Set[str]:
    files = {p.name for p in staging_path.iterdir() if p.is_file()}
    valid: Set[str] = set()
    for fname in files:
        if not fname.endswith("_threshold.json") or fname.startswith("."):
            continue
        base = fname[:-len("_threshold.json")]
        if not base or base.startswith("PF_"):
            continue
        has_weight = (
            "allocator" in base.lower()
            or any(f"{base}{ext}" in files for ext in ALLOWED_WEIGHT_EXTS)
        )
        if has_weight or base in queued_ids:
            valid.add(base)
    return valid


def clean_staging_directory(
    staging_dir: str = "models_staging",
    archive_dir: str | None = None,
    lock_file: str = os.path.join("cache", "cloud_candidate_staging.lock"),
    queue_file: str = os.path.join("cache", "autonomous_pipeline_queue.json"),
    apply: bool = False,
) -> Dict[str, Any]:
    """Inspect and optionally clean polluted files in models_staging/ under staging FileLock."""
    stg = Path(staging_dir)
    if not stg.exists():
        return {"staging_dir": str(stg), "kept": [], "deleted_secret_paths": [], "archived_paths": [], "deleted_secrets": 0, "archived_files": 0, "applied": apply}

    if archive_dir is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_dir = os.path.join(".abi_cache", "tmp", f"staging_cleanup_archive_{ts}")

    os.makedirs(os.path.dirname(os.path.abspath(lock_file)), exist_ok=True)
    kept: List[str] = []
    secrets_to_delete: List[Path] = []
    junk_to_archive: List[Path] = []

    with FileLock(lock_file, timeout=15.0):
        queued_ids = _load_queued_candidate_ids(queue_file)
        valid_bases = _valid_staging_bases(stg, queued_ids)

        for entry in sorted(stg.iterdir(), key=lambda p: p.name.lower()):
            if not entry.is_file():
                continue
            fname = entry.name
            if fname.lower() in SECRET_EXACT_NAMES:
                secrets_to_delete.append(entry)
                continue
            base = _extract_bundle_base(fname)
            if base and base in valid_bases and not fname.startswith("."):
                kept.append(fname)
            else:
                junk_to_archive.append(entry)

        if apply:
            for sp in secrets_to_delete:
                if sp.exists():
                    sp.unlink()
            if junk_to_archive:
                os.makedirs(archive_dir, exist_ok=True)
                for jp in junk_to_archive:
                    if jp.exists():
                        shutil.move(str(jp), os.path.join(archive_dir, jp.name))

    return {
        "staging_dir": str(stg),
        "archive_dir": str(archive_dir),
        "valid_bases": sorted(valid_bases),
        "kept": kept,
        "deleted_secret_paths": [p.name for p in secrets_to_delete],
        "archived_paths": [p.name for p in junk_to_archive],
        "deleted_secrets": len(secrets_to_delete),
        "archived_files": len(junk_to_archive),
        "applied": bool(apply),
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clean non-candidate & secret files from models_staging/")
    parser.add_argument("--staging-dir", default="models_staging")
    parser.add_argument("--archive-dir", default=None)
    parser.add_argument("--apply", action="store_true", help="Apply deletions/archives (default is dry-run)")
    args = parser.parse_args(argv)

    res = clean_staging_directory(staging_dir=args.staging_dir, archive_dir=args.archive_dir, apply=args.apply)
    mode_lbl = "APPLIED" if args.apply else "DRY-RUN"
    print(f"[{mode_lbl}] staging={res['staging_dir']} valid_bundles={len(res.get('valid_bases', []))} kept={len(res['kept'])} secrets_deleted={res['deleted_secrets']} archived={res['archived_files']}")
    if res["deleted_secret_paths"]:
        print("Secrets:", ", ".join(res["deleted_secret_paths"]))
    if res["archived_paths"]:
        print("Archived/Junk:", ", ".join(res["archived_paths"][:20]), ("..." if len(res["archived_paths"]) > 20 else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
