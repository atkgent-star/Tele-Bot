"""Safe quarantine cleanup for corrupt e2e fixtures and audit-FAIL ML models (W1-05).

Usage:
  .venv/Scripts/python.exe -m src.scripts.quarantine_failed_champions --dry-run
  .venv/Scripts/python.exe -m src.scripts.quarantine_failed_champions --apply
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parents[2]
CORRUPT_E2E_PREFIX = "MB_m1_match2_e2e_champion"
WEIGHT_EXTS = (".joblib", ".json", ".ubj", ".pkl")


def _collect_sibling_files(champion_dir: Path, model_name: str) -> List[Path]:
    """Return all artifact and sidecar files belonging strictly to model_name."""
    siblings: List[Path] = []
    for entry in champion_dir.iterdir():
        if not entry.is_file():
            continue
        name = entry.name
        if any(name == f"{model_name}{ext}" for ext in WEIGHT_EXTS) or name.startswith(f"{model_name}_"):
            siblings.append(entry)
    return sorted(siblings)


def run_quarantine_cleanup(
    champion_dir: Path | str = "models_champion",
    config_path: Path | str = "config/trade_champions.json",
    apply: bool = False,
) -> Dict[str, Any]:
    """Identify and optionally quarantine corrupt e2e artifacts and FAIL ML champions.
    (Xác định và cách ly file e2e lỗi cùng các ML champion FAIL kiểm toán.)
    """
    champ_path = Path(champion_dir)
    cfg_path = Path(config_path)
    if not champ_path.exists():
        return {"corrupt_targets": [], "fail_targets": [], "moved_files": [], "applied": apply}

    corrupt_targets: List[str] = []
    fail_targets: List[str] = []
    target_reasons: Dict[str, tuple[str, Path]] = {}

    quarantine_root = champ_path / "quarantine"
    corrupt_dir = quarantine_root / "corrupt_e2e_test"

    # 1. Explicitly detect corrupt e2e test artifact or any < 64B weight file with _threshold.json
    e2e_files = [
        p for p in champ_path.iterdir()
        if p.is_file() and (p.stem == CORRUPT_E2E_PREFIX or p.name.startswith(f"{CORRUPT_E2E_PREFIX}_"))
    ]
    if e2e_files:
        corrupt_targets.append(CORRUPT_E2E_PREFIX)
        target_reasons[CORRUPT_E2E_PREFIX] = ("corrupt_e2e_test_artifact", corrupt_dir)

    # 2. Scan ML models having _threshold.json (never touch PF_* portfolio audits)
    for thr_file in sorted(champ_path.glob("*_threshold.json")):
        if "_audit" in thr_file.name:
            continue
        model_name = thr_file.name.replace("_threshold.json", "")
        if model_name == CORRUPT_E2E_PREFIX or model_name.startswith("PF_"):
            continue

        # Check corrupt weights (< 64B across existing weight files)
        weight_files = [champ_path / f"{model_name}{ext}" for ext in WEIGHT_EXTS if (champ_path / f"{model_name}{ext}").exists()]
        if weight_files and all(p.stat().st_size < 64 for p in weight_files):
            corrupt_targets.append(model_name)
            target_reasons[model_name] = ("corrupt_weight_under_64B", corrupt_dir)
            continue

        # Check _audit.json FAIL / production_safe == False
        audit_path = champ_path / f"{model_name}_audit.json"
        if audit_path.exists():
            try:
                audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
                status = str(audit_data.get("status", "")).upper()
                prod_safe = audit_data.get("production_safe")
                if status == "FAIL" or prod_safe is False:
                    fail_targets.append(model_name)
                    target_reasons[model_name] = (f"audit_fail (status={status}, safe={prod_safe})", quarantine_root)
            except Exception:
                fail_targets.append(model_name)
                target_reasons[model_name] = ("malformed_audit_json", quarantine_root)

    planned_moves: List[Dict[str, str]] = []
    for model_name, (reason, dest_dir) in target_reasons.items():
        for src in _collect_sibling_files(champ_path, model_name):
            planned_moves.append({
                "model": model_name,
                "reason": reason,
                "src": str(src),
                "dest": str(dest_dir / src.name),
            })

    moved_files: List[str] = []
    if apply:
        for item in planned_moves:
            src_p = Path(item["src"])
            dest_p = Path(item["dest"])
            dest_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src_p), str(dest_p))
            moved_files.append(item["src"])

        # Atomically update trade_champions.json (remove exact model names & dead stream keys)
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                selected = list(cfg.get("selected_models", []))
                quarantined = list(cfg.get("quarantined", []))
                existing_q = {q.get("model") if isinstance(q, dict) else str(q) for q in quarantined}

                # Remove any exact quarantined model name from selected_models
                selected = [s for s in selected if s not in target_reasons]

                # Also untick a stream key if ALL non-quarantined ML models for that stream are now gone
                remaining_streams = set()
                for thr in champ_path.glob("*_threshold.json"):
                    m_base = thr.name.replace("_threshold.json", "")
                    if m_base.startswith("PF_") or m_base in target_reasons:
                        continue
                    for part_stream in ("m1_match2", "m2_match2", "m3_match2", "m1_combo2", "m2_combo2", "m3_combo2", "m4_top2", "a_allocator"):
                        if part_stream in m_base:
                            remaining_streams.add(part_stream)

                final_selected = []
                for s in selected:
                    if s in ("m1_match2", "m2_match2", "m3_match2", "m1_combo2", "m2_combo2", "m3_combo2", "m4_top2"):
                        if s in remaining_streams:
                            final_selected.append(s)
                    else:
                        final_selected.append(s)

                now_iso = datetime.now().isoformat()
                for m_name, (reason, _) in target_reasons.items():
                    if m_name not in existing_q:
                        quarantined.append({
                            "model": m_name,
                            "quarantined_at": now_iso,
                            "reason": reason,
                        })
                        existing_q.add(m_name)

                cfg["selected_models"] = final_selected
                cfg["quarantined"] = quarantined
                cfg["_last_updated"] = now_iso
                tmp_cfg = cfg_path.with_suffix(".json.tmp")
                tmp_cfg.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
                os.replace(str(tmp_cfg), str(cfg_path))
            except Exception as err:
                raise RuntimeError(f"Failed to update {cfg_path}: {err}") from err

    return {
        "corrupt_targets": sorted(set(corrupt_targets)),
        "fail_targets": sorted(set(fail_targets)),
        "planned_moves": planned_moves,
        "moved_files": moved_files,
        "applied": apply,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quarantine corrupt e2e artifacts & FAIL champions")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Preview targets without moving files (default)")
    group.add_argument("--apply", action="store_true", help="Move target artifacts into models_champion/quarantine/")
    args = parser.parse_args(argv)

    result = run_quarantine_cleanup(
        champion_dir=ROOT / "models_champion",
        config_path=ROOT / "config" / "trade_champions.json",
        apply=bool(args.apply),
    )
    print(json.dumps({
        "applied": result["applied"],
        "corrupt_targets": result["corrupt_targets"],
        "fail_targets": result["fail_targets"],
        "file_count": len(result["planned_moves"]),
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
