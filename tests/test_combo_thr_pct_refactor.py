#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_combo_thr_pct_refactor.py
====================================
Unit tests cho việc định nghĩa lại siêu tham số thr_pct trong Combo streams.
Kiểm tra:
1. Toán học tổ hợp ngược: _inverse_comb(target_combos, k)
2. Chuyển đổi n_combos sang phân vị: _n_combos_to_thr_pct(n_combos, k)
3. Bộ giải mã vạn năng: resolve_effective_thr_pct(val, stream_name)
4. Tính lũy đẳng của migration script: migrate_combo_threshold_file
"""

import os
import json
import tempfile
import pytest
import math

from src.strategy.trainers.base_stream_trainer import (
    _inverse_comb,
    _n_combos_to_thr_pct,
    resolve_effective_thr_pct,
)
from tools.migrate_combo_champions import migrate_combo_threshold_file

# =======================================================================
# 1. TOÁN TỔ HỢP NGƯỢC: _inverse_comb
# =======================================================================
class TestInverseComb:
    def test_inverse_comb_combo2(self):
        """C(N, 2) >= target -> N nhỏ nhất."""
        assert _inverse_comb(1, 2) == 2   # C(2, 2) = 1
        assert _inverse_comb(2, 2) == 3   # C(3, 2) = 3 >= 2
        assert _inverse_comb(3, 2) == 3   # C(3, 2) = 3 == 3
        assert _inverse_comb(4, 2) == 4   # C(4, 2) = 6 >= 4
        assert _inverse_comb(5, 2) == 4   # C(4, 2) = 6 >= 5
        assert _inverse_comb(6, 2) == 4   # C(4, 2) = 6 == 6
        assert _inverse_comb(7, 2) == 5   # C(5, 2) = 10 >= 7
        assert _inverse_comb(10, 2) == 5  # C(5, 2) = 10 == 10
        assert _inverse_comb(15, 2) == 6  # C(6, 2) = 15 == 15

    def test_inverse_comb_combo3(self):
        """C(N, 3) >= target -> N nhỏ nhất."""
        assert _inverse_comb(1, 3) == 3   # C(3, 3) = 1
        assert _inverse_comb(2, 3) == 4   # C(4, 3) = 4 >= 2
        assert _inverse_comb(4, 3) == 4   # C(4, 3) = 4 == 4
        assert _inverse_comb(5, 3) == 5   # C(5, 3) = 10 >= 5
        assert _inverse_comb(10, 3) == 5  # C(5, 3) = 10 == 10

    def test_inverse_comb_edge_cases(self):
        """Cận biên: target <= 0, k <= 0."""
        assert _inverse_comb(0, 2) == 2
        assert _inverse_comb(-5, 2) == 2


# =======================================================================
# 2. CHUYỂN ĐỔI N_COMBOS SANG PHÂN VỊ: _n_combos_to_thr_pct
# =======================================================================
class TestNCombosToThrPct:
    def test_combo2_conversion(self):
        # 1 cặp -> N=2 số -> phân vị 100 - 2 = 98.0
        assert _n_combos_to_thr_pct(1, 2) == 98.0
        # 3 cặp -> N=3 số -> phân vị 100 - 3 = 97.0
        assert _n_combos_to_thr_pct(3, 2) == 97.0
        # 6 cặp -> N=4 số -> phân vị 100 - 4 = 96.0
        assert _n_combos_to_thr_pct(6, 2) == 96.0
        # 10 cặp -> N=5 số -> phân vị 100 - 5 = 95.0
        assert _n_combos_to_thr_pct(10, 2) == 95.0
        # 15 cặp -> N=6 số -> phân vị 100 - 6 = 94.0
        assert _n_combos_to_thr_pct(15, 2) == 94.0

    def test_combo3_conversion(self):
        # 1 bộ -> N=3 số -> phân vị 100 - 3 = 97.0
        assert _n_combos_to_thr_pct(1, 3) == 97.0
        # 4 bộ -> N=4 số -> phân vị 100 - 4 = 96.0
        assert _n_combos_to_thr_pct(4, 3) == 96.0
        # 10 bộ -> N=5 số -> phân vị 100 - 5 = 95.0
        assert _n_combos_to_thr_pct(10, 3) == 95.0


# =======================================================================
# 3. GIẢI MÃ VẠN NĂNG: resolve_effective_thr_pct
# =======================================================================
class TestResolveEffectiveThrPct:
    def test_non_combo_stream_untouched(self):
        """Với match2, top2, match3: giữ nguyên giá trị kể cả khi <= 20."""
        assert resolve_effective_thr_pct(85.0, "match2") == 85.0
        assert resolve_effective_thr_pct(90.0, "top2") == 90.0
        assert resolve_effective_thr_pct(10.0, "match2") == 10.0
        assert resolve_effective_thr_pct(50.0, "m1_match2") == 50.0

    def test_combo_stream_new_values(self):
        """Với combo: giá trị <= 20 được hiểu là số vé combo mục tiêu."""
        # Combo 2:
        assert resolve_effective_thr_pct(1, "combo2") == 98.0
        assert resolve_effective_thr_pct(3, "m2_combo2") == 97.0
        assert resolve_effective_thr_pct(6, "MB_m1_combo2_win_100") == 96.0
        assert resolve_effective_thr_pct(10, "combo2") == 95.0
        assert resolve_effective_thr_pct(15, "cb2") == 94.0
        # Combo 3:
        assert resolve_effective_thr_pct(1, "combo3") == 97.0
        assert resolve_effective_thr_pct(4, "m2_combo3") == 96.0
        assert resolve_effective_thr_pct(10, "cb3") == 95.0

    def test_combo_stream_legacy_values(self):
        """Với combo: giá trị > 20 được hiểu là phân vị cũ (giữ nguyên)."""
        assert resolve_effective_thr_pct(95.0, "combo2") == 95.0
        assert resolve_effective_thr_pct(97.0, "m2_combo2") == 97.0
        assert resolve_effective_thr_pct(99.0, "combo2") == 99.0

    def test_fallback_on_none_or_invalid(self):
        assert resolve_effective_thr_pct(None, "combo2") == 85.0
        assert resolve_effective_thr_pct("invalid", "match2") == 85.0


# =======================================================================
# 4. MIGRATION SCRIPT TEST
# =======================================================================
class TestMigrationScript:
    def test_migration_and_idempotency(self):
        """Kiểm tra migrate file threshold JSON của Combo và tính lũy đẳng."""
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_file = os.path.join(tmpdir, "MB_m2_combo2_win_1000_threshold.json")
            initial_data = {
                "model_name": "MB_m2_combo2_win_1000",
                "threshold_pct": 95.0,
                "gene": {
                    "thr_pct": 99.0,
                    "lr": 0.05
                },
                "best_gene": {
                    "thr_pct": 99.0,
                    "lr": 0.05
                }
            }
            with open(sample_file, "w", encoding="utf-8") as f:
                json.dump(initial_data, f)

            # Lần 1: Chạy migration
            res1 = migrate_combo_threshold_file(sample_file, dry_run=False)
            assert res1["status"] == "MIGRATED"
            assert res1["new_n_combos"] == 10
            assert res1["new_threshold_pct"] == 95.0

            # Kiểm tra nội dung sau lần 1
            with open(sample_file, "r", encoding="utf-8") as f:
                migrated_data = json.load(f)
            assert migrated_data["thr_pct"] == 10
            assert migrated_data["threshold_pct"] == 95.0
            assert migrated_data["gene"]["thr_pct"] == 10
            assert migrated_data["gene"]["thr_pct_v2"] is True
            assert migrated_data["best_gene"]["thr_pct"] == 10
            assert migrated_data["best_gene"]["thr_pct_v2"] is True
            assert os.path.exists(f"{sample_file}.bak")

            # Lần 2: Chạy lại -> Phải trả về ALREADY_MIGRATED
            res2 = migrate_combo_threshold_file(sample_file, dry_run=False)
            assert res2["status"] == "ALREADY_MIGRATED"
            assert res2["thr_pct"] == 10
