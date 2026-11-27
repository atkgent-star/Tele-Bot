import unittest
import json
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

from src.data.partition_loader import (
    PartitionGuardedLoader,
    PartitionViolationError,
    MANIFEST_PATH,
    CPCV_SPLIT_SEED
)


class TestPartitionManifest10Y(unittest.TestCase):
    """Bộ kiểm định Unit Tests cho Partition Manifest 10 năm (Sprint 49 Architecture)."""

    def test_manifest_metadata_and_structure(self):
        """Xác nhận cấu trúc và metadata của partition_manifest.json."""
        self.assertTrue(MANIFEST_PATH.exists(), f"Không tìm thấy manifest tại {MANIFEST_PATH}")
        
        with open(MANIFEST_PATH, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
            
        meta = manifest["metadata"]
        self.assertGreaterEqual(meta["total_blocks"], 120, f"Tổng số blocks {meta['total_blocks']} phải >= 120")
        self.assertEqual(meta["vault_days"], 60, f"Vault days {meta['vault_days']} phải bằng 60 (Sprint 59 SSoT)")
        self.assertEqual(meta["vault_blocks_count"], 2, f"Vault blocks {meta['vault_blocks_count']} phải bằng 2 (60 ngày)")
        self.assertEqual(meta["block_size_days"], 30)
        self.assertEqual(meta["purge_days"], 7)
        self.assertEqual(meta["group_size_blocks"], 10)

        assert meta["random_seed"] == CPCV_SPLIT_SEED
        assert meta["locked"] is True
        
        train_blocks = set(manifest["train_blocks"])
        holdout_blocks = set(manifest["holdout_blocks"])
        vault_blocks = set(manifest["vault_holdout_blocks"])
        
        # 1. Không giao thoa giữa Train và Holdout trong Active Pool
        assert len(train_blocks & holdout_blocks) == 0, "Train và Holdout trong Active Pool không được trùng lặp"
        # 2. Không giao thoa giữa Active Pool và Vault
        assert len((train_blocks | holdout_blocks) & vault_blocks) == 0, "Active Pool và Vault không được trùng lặp"
        # 3. Tổng hợp 3 tập hợp phải đúng bằng toàn bộ blocks
        all_blocks = set(manifest["blocks_definition"].keys())
        assert (train_blocks | holdout_blocks | vault_blocks) == all_blocks

    def test_vault_holdout_date_coverage(self):
        """Xác nhận tập Vault bao phủ chính xác 60 ngày gần nhất của dataset."""
        loader = PartitionGuardedLoader()
        vault_blocks = loader.get_vault_blocks()
        assert len(vault_blocks) == 2
        
        # Ngày kết thúc của block cuối cùng khớp metadata.time_range của manifest hiện hành
        expected_end = loader.manifest["metadata"]["time_range"].split(" to ")[1].strip()
        last_block_id = str(len(loader.blocks_definition) - 1)
        assert last_block_id in vault_blocks
        assert vault_blocks[last_block_id]["end"] == expected_end
        
        # Ngày kết thúc gần nhất phải nằm trong Vault
        assert loader.is_date_in_vault(expected_end) is True
        # Ngày 2018-01-01 không được nằm trong Vault
        assert loader.is_date_in_vault("2018-01-01") is False

    def test_partition_guarded_loader_filtering(self):
        """Kiểm tra chức năng lọc dữ liệu Train, Holdout, và Vault."""
        loader = PartitionGuardedLoader()
        
        # Mock DataFrame bao phủ đúng time_range của manifest hiện hành
        start_s, end_s = [p.strip() for p in loader.manifest["metadata"]["time_range"].split(" to ")]
        dates = pd.date_range(start=start_s, end=end_s, freq="D").strftime("%Y-%m-%d")
        df_mock = pd.DataFrame({"date": dates, "val": range(len(dates))})
        
        # 1. Lọc Train Data
        df_train = loader.filter_train_data(df_mock)
        assert len(df_train) > 0
        for d in df_train["date"]:
            assert loader.is_date_in_holdout(d) is False
            assert loader.is_date_in_vault(d) is False
            
        # 2. Lọc Vault Data
        df_vault = loader.filter_vault_data(df_mock)
        assert len(df_vault) >= 55  # ~60 ngày (Sprint 59 SSoT)
        for d in df_vault["date"]:
            assert loader.is_date_in_vault(d) is True


    def test_data_leakage_protection(self):
        """Kiểm tra chốt chặn ném lỗi PartitionViolationError khi có ngày Holdout/Vault lọt vào."""
        loader = PartitionGuardedLoader()
        loader._ml_mode = True
        
        # Lấy trực tiếp 1 ngày thuộc block Vault cuối cùng từ manifest
        last_vault_id = str(max(int(b) for b in loader.vault_blocks))
        vault_sample_date = loader.blocks_definition[last_vault_id]["end"]
        df_leaked = pd.DataFrame({"date": ["2016-07-01", vault_sample_date], "val": [1, 2]})
        
        with self.assertRaises(PartitionViolationError) as exc_info:
            loader.validate_dataframe(df_leaked)
            
        self.assertIn("BLOCKED: Phát hiện Data Leakage", str(exc_info.exception))

    def test_partition_manifest_calendar_continuity(self):
        """Xác nhận KHÔNG có gap và KHÔNG có overlap giữa các block liên tiếp."""
        with open(MANIFEST_PATH, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
        blocks_def = manifest["blocks_definition"]
        sorted_ids = sorted(blocks_def.keys(), key=int)
        for i in range(len(sorted_ids) - 1):
            cur_end = datetime.strptime(blocks_def[sorted_ids[i]]["end"], "%Y-%m-%d").date()
            nxt_start = datetime.strptime(blocks_def[sorted_ids[i+1]]["start"], "%Y-%m-%d").date()
            self.assertEqual(
                (nxt_start - cur_end).days, 1,
                f"Gap/Overlap phát hiện giữa Block {sorted_ids[i]} ({cur_end}) và Block {sorted_ids[i+1]} ({nxt_start})!"
            )

    def test_block_count_consistency(self):
        """Xác nhận Active Blocks + Vault Blocks khớp tổng blocks kỳ vọng."""
        with open(MANIFEST_PATH, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
        n_active = manifest["metadata"]["active_blocks_count"]
        n_vault = manifest["metadata"]["vault_blocks_count"]
        expected_total = manifest["metadata"]["total_blocks"]
        self.assertEqual(
            n_active + n_vault, expected_total,
            f"Tổng block ({n_active + n_vault}) không khớp tổng kỳ vọng ({expected_total})."
        )
        self.assertGreaterEqual(n_active, 121)
        self.assertEqual(n_vault, 2)
        self.assertGreaterEqual(expected_total, 125)

