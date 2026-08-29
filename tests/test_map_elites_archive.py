import pytest
import os
import json
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
import multiprocessing

from src.mlops.map_elites_archive import (
    MapElitesArchive,
    EliteEntry,
    BehavioralDescriptor,
    MAP_ELITES_CONFIG,
)


def test_map_elites_config_grid():
    assert MAP_ELITES_CONFIG["archive_type"] == "grid"
    assert MAP_ELITES_CONFIG["n_cells"] == 125
    assert MAP_ELITES_CONFIG["n_bins"] == 5


def test_feature_mask_hash_is_hash_not_float(tmp_path):
    archive_file = tmp_path / "archive.json"
    archive = MapElitesArchive(archive_path=archive_file)

    bd = BehavioralDescriptor(trade_frequency=3.5, max_drawdown=0.15, temporal_corr=0.4)
    entry = EliteEntry(
        champion_hash="hash_champ_01",
        stream="MB_m1_match2",
        dsr=0.965,
        pnl_vault=150.0,
        behavioral_descriptor=bd,
        feature_mask_hash="4a2b8c1d",
        promoted_at=datetime.now().isoformat(),
    )

    accepted, reason = archive.try_add(entry)
    assert accepted is True
    assert "new_niche" in reason or "discovered" in reason

    # Reload from disk and verify
    archive_reloaded = MapElitesArchive(archive_path=archive_file)
    saved_entry = list(archive_reloaded.cells.values())[0]
    assert saved_entry.feature_mask_hash == "4a2b8c1d"
    assert len(saved_entry.feature_mask_hash) == 8
    assert not saved_entry.feature_mask_hash.replace(".", "").isnumeric()


def test_niche_replacement_improvement_policy(tmp_path):
    archive_file = tmp_path / "archive.json"
    archive = MapElitesArchive(archive_path=archive_file)

    bd = BehavioralDescriptor(trade_frequency=2.0, max_drawdown=0.1, temporal_corr=0.2)
    entry1 = EliteEntry(
        champion_hash="hash_01",
        stream="MB_m1_match2",
        dsr=0.960,
        pnl_vault=100.0,
        behavioral_descriptor=bd,
        feature_mask_hash="11111111",
        promoted_at=datetime.now().isoformat(),
    )
    acc1, _ = archive.try_add(entry1)
    assert acc1 is True

    # Same niche, lower DSR -> rejected
    entry2 = EliteEntry(
        champion_hash="hash_02",
        stream="MB_m1_match2",
        dsr=0.955,
        pnl_vault=90.0,
        behavioral_descriptor=bd,
        feature_mask_hash="22222222",
        promoted_at=datetime.now().isoformat(),
    )
    acc2, reason2 = archive.try_add(entry2)
    assert acc2 is False
    assert "occupied" in reason2

    # Same niche, higher DSR -> accepted
    entry3 = EliteEntry(
        champion_hash="hash_03",
        stream="MB_m1_match2",
        dsr=0.975,
        pnl_vault=120.0,
        behavioral_descriptor=bd,
        feature_mask_hash="33333333",
        promoted_at=datetime.now().isoformat(),
    )
    acc3, reason3 = archive.try_add(entry3)
    assert acc3 is True
    assert "improve" in reason3.lower()

    # Verify coverage uses 125
    assert archive.get_coverage() == 1 / 125
    assert archive.get_empty_niches_count() == 124


def test_age_aware_discount_spares_new_elites(tmp_path):
    archive_file = tmp_path / "archive.json"
    archive = MapElitesArchive(archive_path=archive_file)

    now = datetime.now()
    # Elite mới: promoted 2 ngày trước
    new_elite = EliteEntry(
        champion_hash="new_champ",
        stream="MB_m1_match2",
        dsr=0.98,
        pnl_vault=150.0,
        behavioral_descriptor=BehavioralDescriptor(1.0, 0.05, 0.1),
        feature_mask_hash="aaaaaaaa",
        promoted_at=(now - timedelta(days=2)).isoformat(),
    )
    # Elite cũ: promoted 90 ngày trước
    old_elite = EliteEntry(
        champion_hash="old_champ",
        stream="MB_m1_match2",
        dsr=0.97,
        pnl_vault=140.0,
        behavioral_descriptor=BehavioralDescriptor(8.0, 0.45, 0.9),
        feature_mask_hash="bbbbbbbb",
        promoted_at=(now - timedelta(days=90)).isoformat(),
    )

    archive.try_add(new_elite)
    archive.try_add(old_elite)

    # Apply regime shift discount
    archive.apply_regime_discount(regime_shift_detected=True)

    reloaded = MapElitesArchive(archive_path=archive_file)
    cells_list = list(reloaded.cells.values())
    new_e = [e for e in cells_list if e.champion_hash == "new_champ"][0]
    old_e = [e for e in cells_list if e.champion_hash == "old_champ"][0]

    # New elite (<14 days) should have discount_weight near 1.0 (minimal/no penalty)
    assert new_e.discount_weight == pytest.approx(1.0, rel=1e-3)
    # Old elite (>90 days) should receive full decay (0.95)
    assert old_e.discount_weight < 0.96
