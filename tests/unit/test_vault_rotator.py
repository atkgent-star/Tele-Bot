import unittest
import json
import os
import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.data.vault_rotator import (
    MonthlyVaultRotator,
    run_monthly_rotation,
    MonthlyRotationError
)


class TestMonthlyVaultRotator(unittest.TestCase):
    """Kiểm thử chu trình trượt The Vault và chuỗi Retrain 6 bước (Sprint 49 Task S49-3)."""

    def setUp(self):
        self.temp_manifest_dir = Path(".abi_cache/tmp/test_manifest")
        self.temp_manifest_dir.mkdir(parents=True, exist_ok=True)
        self.temp_manifest_path = self.temp_manifest_dir / "partition_manifest_test.json"

        # Khởi tạo mock manifest
        mock_manifest = {
            "metadata": {
                "created_at": "2026-08-16T00:00:00",
                "time_range": "2016-06-01 to 2026-08-15",
                "block_size_days": 30,
                "vault_days": 120,
                "purge_days": 7,
                "group_size_blocks": 10,
                "total_blocks": 125,
                "active_blocks_count": 121,
                "vault_blocks_count": 4,
                "train_blocks_count": 60,
                "holdout_blocks_count": 61,
                "random_seed": 4208,
                "locked": True,
                "lock_reason": "Sprint 49 test"
            },
            "train_blocks": ["0", "1"],
            "holdout_blocks": ["2", "3"],
            "vault_holdout_blocks": ["121", "122", "123", "124"],
            "blocks_definition": {
                "121": {"start": "2026-04-18", "end": "2026-05-17", "is_vault": True},
                "122": {"start": "2026-05-18", "end": "2026-06-16", "is_vault": True},
                "123": {"start": "2026-06-17", "end": "2026-07-16", "is_vault": True},
                "124": {"start": "2026-07-17", "end": "2026-08-15", "is_vault": True},
            }
        }
        with open(self.temp_manifest_path, "w", encoding="utf-8") as f:
            json.dump(mock_manifest, f)

    def tearDown(self):
        if self.temp_manifest_dir.exists():
            shutil.rmtree(self.temp_manifest_dir)

    def test_shift_manifest_window(self):
        """Xác nhận phương thức shift_manifest_window tính toán đúng ngày tháng khi trượt."""
        rotator = MonthlyVaultRotator(manifest_path=self.temp_manifest_path)
        new_manifest = rotator.shift_manifest_window(new_end_date="2026-09-15")
        
        meta = new_manifest["metadata"]
        self.assertEqual(meta["vault_days"], 120)
        self.assertIn("2026-09-15", meta["time_range"])

    @patch("subprocess.run")
    @patch("src.strategy.feature_builders.market_regime_builder.MarketRegimeVectorBuilder.fit_pca")
    @patch("src.strategy.feature_builders.market_regime_builder.MarketRegimeVectorBuilder.save_pca_snapshot")
    @patch("src.strategy.cio_confidence_advisor.CIOConfidenceAdvisor.run_full_advisory")
    def test_run_monthly_rotation_successful_pipeline(
        self,
        mock_cio_advisory,
        mock_save_pca,
        mock_fit_pca,
        mock_subprocess
    ):
        """Xác nhận chuỗi 6 bước chạy tuần tự và thành công khi tất cả các gates pass."""
        mock_subprocess.return_value = MagicMock(returncode=0)
        
        rotator = MonthlyVaultRotator(manifest_path=self.temp_manifest_path)
        
        result = rotator.run_monthly_rotation(
            new_end_date="2026-09-15",
            skip_training_in_test=True
        )
        
        self.assertTrue(result["success"])
        self.assertEqual(len(result["completed_steps"]), 6)
        self.assertEqual(result["completed_steps"][0], "STEP_1_MANIFEST_SHIFT")
        self.assertEqual(result["completed_steps"][1], "STEP_2_PCA_REFIT")
        self.assertEqual(result["completed_steps"][2], "STEP_3_RETRAIN_M1_M2_M3")
        self.assertEqual(result["completed_steps"][3], "STEP_4_RETRAIN_M8_CONSENSUS")
        self.assertEqual(result["completed_steps"][4], "STEP_5_RETRAIN_ALLOCATOR")
        self.assertEqual(result["completed_steps"][5], "STEP_6_CIO_ADVISORY")

    @patch("subprocess.run")
    @patch("src.strategy.feature_builders.market_regime_builder.MarketRegimeVectorBuilder.fit_pca")
    @patch("src.strategy.feature_builders.market_regime_builder.MarketRegimeVectorBuilder.save_pca_snapshot")
    def test_run_monthly_rotation_aborts_on_gate_failure(self, mock_save_pca, mock_fit_pca, mock_subprocess):
        """Xác nhận chu trình DỪNG NGAY LẬP TỨC nếu bất kỳ bước nào bị fail gate."""
        # Giả lập verify script fail (returncode = 1)
        mock_subprocess.return_value = MagicMock(returncode=1)
        
        rotator = MonthlyVaultRotator(manifest_path=self.temp_manifest_path)
        
        with self.assertRaises(MonthlyRotationError) as exc_info:
            rotator.run_monthly_rotation(
                new_end_date="2026-09-15",
                skip_training_in_test=False
            )
        
        self.assertIn("Gate verification failed", str(exc_info.exception))

