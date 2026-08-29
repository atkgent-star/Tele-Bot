import pytest
import json
import os
from pathlib import Path
from src.mlops.map_elites_archive import MapElitesArchive, EliteEntry, BehavioralDescriptor
from src.mlops.map_elites_gc import gc_orphaned_champions


def test_gc_moves_orphaned_champions_only(tmp_path):
    champ_dir = tmp_path / "models_champion"
    champ_dir.mkdir()
    archive_file = tmp_path / "archive.json"
    trade_champs_file = tmp_path / "trade_champions.json"
    archive_dest = tmp_path / "models_champion_archive"

    # Create an active elite in archive
    archive = MapElitesArchive(archive_path=archive_file)
    entry = EliteEntry(
        champion_hash="active_archive_champ",
        stream="MB_m1_match2",
        dsr=0.97,
        pnl_vault=100.0,
        behavioral_descriptor=BehavioralDescriptor(1.0, 0.1, 0.2),
        feature_mask_hash="11111111",
        promoted_at="2026-01-01T00:00:00",
    )
    archive.try_add(entry)

    # Active champion in trade_champions
    trade_champs_file.write_text(json.dumps({"trade_champ_01": {}}), encoding="utf-8")

    # Files in models_champion:
    # 1. Active in archive
    (champ_dir / "MB_m1_match2_win_100_active_archive_champ.json").write_text(json.dumps({"gene_hash": "active_archive_champ"}))
    (champ_dir / "MB_m1_match2_win_100_active_archive_champ.joblib").write_text("model_data")

    # 2. Active in trade_champions
    (champ_dir / "MB_m1_match2_win_100_trade_champ_01.json").write_text(json.dumps({"gene_hash": "trade_champ_01"}))

    # 3. Orphaned champion (not in archive, not in trade_champions)
    (champ_dir / "MB_m1_match2_win_50_orphaned_champ.json").write_text(json.dumps({"gene_hash": "orphaned_champ"}))
    (champ_dir / "MB_m1_match2_win_50_orphaned_champ.joblib").write_text("orphan_model_data")

    # Run GC
    res = gc_orphaned_champions(
        archive_path=str(archive_file),
        trade_champions_path=str(trade_champs_file),
        champ_dir=str(champ_dir),
        archive_dest=str(archive_dest),
        dry_run=False,
    )

    assert "orphaned_champ" in res["moved"]
    assert "active_archive_champ" in res["kept"]
    assert "trade_champ_01" in res["kept"]

    # Check disk
    assert not (champ_dir / "MB_m1_match2_win_50_orphaned_champ.json").exists()
    assert (archive_dest / "MB_m1_match2_win_50_orphaned_champ.json").exists()
    assert (archive_dest / "MB_m1_match2_win_50_orphaned_champ.joblib").exists()

    # Active files must remain intact in champ_dir
    assert (champ_dir / "MB_m1_match2_win_100_active_archive_champ.json").exists()
    assert (champ_dir / "MB_m1_match2_win_100_trade_champ_01.json").exists()
