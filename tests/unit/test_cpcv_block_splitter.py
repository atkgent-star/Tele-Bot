import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from src.strategy.cpcv_block_splitter import (
    CombinatorialPurgedBlockSplitter,
    BlockFold,
    build_contiguous_groups,
    assign_groups_to_train_val,
    validate_block_coverage_balance,
    GROUP_SIZE_BLOCKS,
    CPCV_SPLIT_SEED
)


@pytest.fixture
def mock_10y_dataframe():
    """Tạo mock DataFrame 10.2 năm (3,728 ngày, 2016-06-01 đến 2026-08-15) với 100 số/ngày."""
    dates = pd.date_range(start="2016-06-01", end="2026-08-15", freq="D").strftime("%Y-%m-%d")
    # Mỗi ngày có 5 dòng (mô phỏng 5 số)
    df_list = []
    for d in dates:
        for num in range(5):
            df_list.append({"date": d, "number": num, "feature_1": np.random.randn()})
    return pd.DataFrame(df_list)


class TestCombinatorialPurgedBlockSplitter:
    """Bộ kiểm định Unit Tests cho CPCV Splitter (Sprint 48 Architecture)."""

    def test_cpcv_split_structure_and_properties(self, mock_10y_dataframe):
        """Xác nhận cấu trúc và các property aliases của BlockFold."""
        splitter = CombinatorialPurgedBlockSplitter(n_folds=5, block_size_days=30, purge_days=7, vault_days=180)
        folds = list(splitter.split(mock_10y_dataframe))

        assert len(folds) == 5, "Phải sinh ra chính xác 5 Folds"

        for fold in folds:
            assert isinstance(fold, BlockFold)
            assert fold.fold_id in [1, 2, 3, 4, 5]
            # Kiểm tra property aliases (Drop-in replacement for WFOFold)
            assert isinstance(fold.train_idx, np.ndarray)
            assert isinstance(fold.val_idx, np.ndarray)
            assert isinstance(fold.vault_idx, np.ndarray)
            assert fold.n_train == len(fold.train_indices)
            assert fold.n_val == len(fold.val_indices)
            assert fold.n_vault == len(fold.vault_indices)
            assert fold.n_train > 0
            assert fold.n_val > 0
            assert fold.n_vault > 0
            assert len(fold.train_dates) > 0
            assert len(fold.val_dates) > 0
            assert len(fold.vault_dates) == 180

    def test_purge_overhead_within_acceptable_range(self, mock_10y_dataframe):
        """
        Xác nhận Purge Overhead < 10% Active Pool nhờ áp dụng Contiguous Grouping (GROUP_SIZE_BLOCKS=10).
        """
        splitter = CombinatorialPurgedBlockSplitter(n_folds=5, block_size_days=30, group_size_blocks=10, purge_days=7, vault_days=180)
        
        for fold in splitter.split(mock_10y_dataframe):
            # Tính tổng số ngày dự kiến nếu không purge
            total_active_days = len(set(fold.train_dates) | set(fold.val_dates))
            # Số ngày bị purge là các ngày bị cắt ở ranh giới
            expected_days = (fold.n_train_blocks + fold.n_val_blocks) * 30
            purged_days = expected_days - total_active_days
            purge_pct = max(0, purged_days) / expected_days

            assert purge_pct < 0.10, (
                f"Fold {fold.fold_id}: purge overhead {purge_pct:.1%} vượt ngưỡng 10%! "
                f"Cần kiểm tra lại contiguous grouping."
            )

    def test_zero_leakage_and_purge_distance(self, mock_10y_dataframe):
        """Xác nhận 0% rò rỉ dữ liệu (0% index overlap, 0% date overlap)."""
        splitter = CombinatorialPurgedBlockSplitter(n_folds=5, block_size_days=30, purge_days=7, vault_days=180)
        folds = list(splitter.split(mock_10y_dataframe))

        # Gọi hàm kiểm định validation chính thức
        splitter.validate_no_leakage(folds, mock_10y_dataframe)

        for fold in folds:
            # 1. Không giao thoa index
            assert len(set(fold.train_indices) & set(fold.val_indices)) == 0
            assert len(set(fold.train_indices) & set(fold.vault_indices)) == 0
            assert len(set(fold.val_indices) & set(fold.vault_indices)) == 0

            # 2. Không giao thoa ngày
            assert len(set(fold.train_dates) & set(fold.val_dates)) == 0
            assert len(set(fold.train_dates) & set(fold.vault_dates)) == 0

    def test_block_coverage_balance(self, mock_10y_dataframe):
        """Xác nhận thuật toán phân bổ bao phủ tốt toàn bộ 10 năm."""
        splitter = CombinatorialPurgedBlockSplitter(n_folds=5, block_size_days=30, purge_days=7, vault_days=180)
        folds = list(splitter.split(mock_10y_dataframe))

        # Tổng số active blocks trong 10.2 năm là ~119 blocks
        total_active_blocks = folds[0].n_train_blocks + folds[0].n_val_blocks
        balance = validate_block_coverage_balance(folds, total_active_blocks)

        assert isinstance(balance, dict)
        assert "never_trained" in balance
        assert "never_validated" in balance
        # Đảm bảo hầu hết các block đều được học và kiểm định
        assert len(balance["never_trained"]) < total_active_blocks * 0.15
