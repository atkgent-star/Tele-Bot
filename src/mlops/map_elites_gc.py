"""
map_elites_gc.py — Dọn dẹp định kỳ Champions không còn được Archive hoặc Trade tham chiếu.
H3 FIX: Di chuyển an toàn vào models_champion_archive/ thay vì xóa thẳng (cho phép rollback).
"""
import glob
import json
import os
import logging
from pathlib import Path
from typing import Dict, List, Any

from src.mlops.map_elites_archive import MapElitesArchive

logger = logging.getLogger(__name__)


def gc_orphaned_champions(
    archive_path: str = "cache/map_elites_archive.json",
    trade_champions_path: str = "config/trade_champions.json",
    champ_dir: str = "models_champion",
    archive_dest: str = "models_champion_archive",
    dry_run: bool = True,
) -> Dict[str, Any]:
    """
    Quét models_champion/ và di chuyển các file mồ côi (không nằm trong archive và trade active).
    """
    archive = MapElitesArchive(archive_path)
    referenced = {e.champion_hash for e in archive.cells.values()}

    active = set()
    trade_path = Path(trade_champions_path)
    if trade_path.exists():
        try:
            trade_data = json.loads(trade_path.read_text(encoding="utf-8"))
            if isinstance(trade_data, dict):
                active = set(trade_data.keys())
            elif isinstance(trade_data, list):
                active = set(trade_data)
        except Exception as _e:
            logger.warning(f"[GC] Không thể đọc trade_champions: {_e}")

    keep = referenced | active

    dest_path = Path(archive_dest)
    dest_path.mkdir(parents=True, exist_ok=True)

    moved: List[str] = []
    kept: List[str] = []

    champ_path = Path(champ_dir)
    if not champ_path.exists():
        return {"moved": moved, "kept": kept, "dry_run": dry_run}

    for json_file in champ_path.glob("*.json"):
        fname = json_file.name
        if any(k in fname for k in ["_threshold", "_encode_maps", "swarm_correlation", "_manifest", "_equity_curve", "_oos_audit"]):
            continue

        try:
            meta = {}
            # Try to read gene_hash from threshold file if exists, or json itself
            thresh_f = champ_path / f"{json_file.stem}_threshold.json"
            if thresh_f.exists():
                try:
                    loaded_t = json.loads(thresh_f.read_text(encoding="utf-8"))
                    if isinstance(loaded_t, dict):
                        meta = loaded_t
                except Exception:
                    pass
            if not meta:
                try:
                    loaded_j = json.loads(json_file.read_text(encoding="utf-8"))
                    if isinstance(loaded_j, dict):
                        meta = loaded_j
                except Exception:
                    pass

            champ_hash = meta.get("gene_hash", "")
            if not champ_hash:
                champ_hash = json_file.stem.split("_")[-1]

            if champ_hash and champ_hash not in keep:
                if not dry_run:
                    # Move json and associated files (.joblib, .pkl, _threshold.json, etc.)
                    prefix = json_file.stem
                    for f_match in champ_path.glob(f"{prefix}*"):
                        target = dest_path / f_match.name
                        os.replace(f_match, target)
                moved.append(champ_hash)
            else:
                kept.append(champ_hash)
        except Exception as _e:
            logger.warning(f"[GC] Lỗi xử lý file {json_file.name}: {_e}")

    logger.info(f"[GC] Hoàn tất quét: {len(moved)} moved, {len(kept)} kept (dry_run={dry_run})")
    return {"moved": moved, "kept": kept, "dry_run": dry_run}
