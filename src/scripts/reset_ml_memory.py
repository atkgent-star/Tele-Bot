"""
Reset ML Memory (Optuna WFO databases & Evolution Cemetery) with safe archival.
(Lưu trữ an toàn bộ nhớ ML trước khi đặt lại cho chu kỳ huấn luyện mới.)

PROTECTED PATHS (Never touched / Không bao giờ chạm tới):
- models_champion/
- dinhso.db
- cache/holdout_results.json
"""

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


def reset_ml_memory(
    dry_run: bool = True,
    cemetery_path: str = "cache/evolution_cemetery.jsonl",
    models_dir: str = "models",
    archive_root: str = ".abi_cache/tmp",
) -> Dict[str, Any]:
    """
    Archive evolution_cemetery.jsonl and models/optuna_wfo_*.db, then optionally clear them.

    When dry_run=True, inspects targets and returns planned actions without modifying files.
    When dry_run=False, copies targets into <archive_root>/ml_memory_archive_<YYYYmmdd_HHMMSS>/,
    writes archive_manifest.json, deletes archived optuna_wfo_*.db files, and resets
    cemetery_path to empty.
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_dir = Path(archive_root) / f"ml_memory_archive_{timestamp}"
    cemetery_file = Path(cemetery_path)
    models_path = Path(models_dir)

    optuna_dbs: List[Path] = []
    if models_path.exists() and models_path.is_dir():
        optuna_dbs = sorted(p for p in models_path.glob("optuna_wfo_*.db") if p.is_file())

    cemetery_exists = cemetery_file.exists() and cemetery_file.is_file()
    cemetery_bytes = cemetery_file.stat().st_size if cemetery_exists else 0
    db_entries = [{"path": str(p), "size_bytes": p.stat().st_size} for p in optuna_dbs]
    total_bytes = cemetery_bytes + sum(item["size_bytes"] for item in db_entries)

    manifest: Dict[str, Any] = {
        "timestamp": timestamp,
        "dry_run": bool(dry_run),
        "archive_dir": str(archive_dir),
        "protected_untouched": [
            "models_champion/",
            "dinhso.db",
            "cache/holdout_results.json",
        ],
        "cemetery": {
            "source": str(cemetery_file),
            "exists": cemetery_exists,
            "size_bytes": cemetery_bytes,
            "archived_to": str(archive_dir / cemetery_file.name) if cemetery_exists else None,
        },
        "optuna_wfo_dbs": [
            {
                "source": str(p),
                "size_bytes": p.stat().st_size,
                "archived_to": str(archive_dir / "models" / p.name),
            }
            for p in optuna_dbs
        ],
        "total_bytes": total_bytes,
        "deleted_dbs": [],
        "cemetery_reset": False,
    }

    if dry_run:
        return manifest

    # Create archive folder and copy targets (Tạo thư mục lưu trữ và sao chép dữ liệu)
    archive_dir.mkdir(parents=True, exist_ok=True)
    if cemetery_exists:
        shutil.copy2(cemetery_file, archive_dir / cemetery_file.name)

    if optuna_dbs:
        archived_models_dir = archive_dir / "models"
        archived_models_dir.mkdir(parents=True, exist_ok=True)
        for db_path in optuna_dbs:
            shutil.copy2(db_path, archived_models_dir / db_path.name)

    manifest_path = archive_dir / "archive_manifest.json"

    # Delete archived optuna_wfo_*.db and truncate cemetery (Xóa DB đã lưu trữ và làm rỗng cemetery)
    deleted_dbs: List[str] = []
    for db_path in optuna_dbs:
        db_path.unlink()
        deleted_dbs.append(str(db_path))

    cemetery_file.parent.mkdir(parents=True, exist_ok=True)
    cemetery_file.write_text("", encoding="utf-8")

    manifest["deleted_dbs"] = deleted_dbs
    manifest["cemetery_reset"] = True
    manifest["manifest_path"] = str(manifest_path)

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Archive and reset ML memory (optuna_wfo_*.db & evolution_cemetery.jsonl)."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview targets without modifying files (default).",
    )
    mode_group.add_argument(
        "--execute",
        action="store_true",
        help="Execute archival and reset.",
    )
    parser.add_argument("--cemetery-path", default="cache/evolution_cemetery.jsonl")
    parser.add_argument("--models-dir", default="models")
    parser.add_argument("--archive-root", default=".abi_cache/tmp")
    args = parser.parse_args()

    dry_run = not args.execute
    result = reset_ml_memory(
        dry_run=dry_run,
        cemetery_path=args.cemetery_path,
        models_dir=args.models_dir,
        archive_root=args.archive_root,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
