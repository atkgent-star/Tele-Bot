"""
Unit Tests for Sprint 52 Epic 1: Champion Quarantine Gatekeeper
Kiểm tra khả năng lọc bỏ 100% Champion âm vốn và chỉ nạp Active Champions (oos_pnl > 0).
"""

import unittest
import os
import json
import shutil
import sys

from src.strategy.swarm_consensus_matrix import SwarmGeneticHarvester


class TestChampionQuarantine(unittest.TestCase):
    """Test suite cho bộ lọc Champion Quarantine."""

    def setUp(self):
        """Tạo thư mục giả lập models_champion trong .abi_cache/tmp/."""
        self.test_dir = ".abi_cache/tmp/test_quarantine_champions"
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)
        os.makedirs(self.test_dir, exist_ok=True)
        
        # 1. Champion sinh lời (+47M)
        pnl_pos_1 = {
            "champion_id": "MB_m2_combo2_win_46894495",
            "stream": "combo2",
            "oos_pnl": 47236071.0,
            "threshold_pct": 95,
            "wfo_certified": True
        }
        with open(os.path.join(self.test_dir, "MB_m2_combo2_win_46894495.json"), "w", encoding="utf-8") as f:
            json.dump(pnl_pos_1, f)
            
        # 2. Champion sinh lời nhỏ (+256)
        pnl_pos_2 = {
            "champion_id": "MB_m1_match2_win_-11814",
            "stream": "match2",
            "oos_pnl": 256.0,
            "threshold_pct": 90,
            "wfo_certified": True
        }
        with open(os.path.join(self.test_dir, "MB_m1_match2_win_-11814.json"), "w", encoding="utf-8") as f:
            json.dump(pnl_pos_2, f)

        # 3. Champion âm vốn lớn (-118k) - Match3
        pnl_neg_1 = {
            "champion_id": "MB_m1_match3_win_-1133777",
            "stream": "match3",
            "oos_pnl": -118059.0,
            "threshold_pct": 85,
            "wfo_certified": False
        }
        with open(os.path.join(self.test_dir, "MB_m1_match3_win_-1133777.json"), "w", encoding="utf-8") as f:
            json.dump(pnl_neg_1, f)

        # 4. Champion âm vốn vừa (-38.6k) - Match2
        pnl_neg_2 = {
            "champion_id": "MB_m2_match2_win_-66614",
            "stream": "match2",
            "oos_pnl": -38675.0,
            "threshold_pct": 90,
            "wfo_certified": False
        }
        with open(os.path.join(self.test_dir, "MB_m2_match2_win_-66614.json"), "w", encoding="utf-8") as f:
            json.dump(pnl_neg_2, f)

    def tearDown(self):
        """Dọn dẹp thư mục test."""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_harvester_active_only_filters_negative_pnl(self):
        """Đảm bảo khi active_only=True, SwarmGeneticHarvester chỉ nạp champion oos_pnl > 0."""
        harvester = SwarmGeneticHarvester(champions_dir=self.test_dir, active_only=True)
        res = harvester.harvest_all_genes(force_reload=True)
        
        grand_champs = res["grand_champions"]
        self.assertEqual(len(grand_champs), 2, f"Kỳ vọng 2 champions dương, nhận được {len(grand_champs)}")
        
        for champ in grand_champs:
            self.assertGreater(champ["pnl"], 0.0, f"Champion {champ['champion_id']} có PnL <= 0!")
            self.assertEqual(champ["status"], "ACTIVE")
            self.assertGreater(champ["weight"], 0.0)

    def test_harvester_inactive_included_when_flag_false(self):
        """Khi active_only=False, nạp đủ 4 champions nhưng champion âm có status=QUARANTINED và weight=0.0."""
        harvester = SwarmGeneticHarvester(champions_dir=self.test_dir, active_only=False)
        res = harvester.harvest_all_genes(force_reload=True)
        
        grand_champs = res["grand_champions"]
        self.assertEqual(len(grand_champs), 4)
        
        quarantined = [c for c in grand_champs if c["status"] == "QUARANTINED"]
        self.assertEqual(len(quarantined), 2)
        for q in quarantined:
            self.assertEqual(q["weight"], 0.0)

    def test_harvester_metadata_counts(self):
        """Kiểm tra metadata đếm đúng số active và quarantined champions."""
        harvester = SwarmGeneticHarvester(champions_dir=self.test_dir, active_only=True)
        res = harvester.harvest_all_genes(force_reload=True)
        
        self.assertEqual(res["total_active_champions"], 2)
        self.assertEqual(res["total_quarantined_champions"], 2)


if __name__ == "__main__":
    unittest.main()
