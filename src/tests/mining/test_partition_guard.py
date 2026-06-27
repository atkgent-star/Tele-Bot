import pandas as pd
import pytest
from src.mining.partition_guard import MatrixPartitionGuard

def test_partition_guard_default_state():
    guard = MatrixPartitionGuard()
    assert guard._unlocked is False

def test_partition_guard_filters_oos_data():
    guard = MatrixPartitionGuard()
    
    # Tạo dataframe có cả ngày trong Train (trước 2024) và OOS (2024+)
    data = pd.DataFrame({
        'date': pd.to_datetime(['2023-12-30', '2023-12-31', '2024-01-01', '2024-01-02']),
        'value': [1, 2, 3, 4]
    })
    
    filtered_df = guard.load_training_data(data)
    
    # Phải drop dòng >= 2024-01-01
    assert len(filtered_df) == 2
    assert '2024-01-01' not in filtered_df['date'].astype(str).tolist()
    assert '2024-01-02' not in filtered_df['date'].astype(str).tolist()

def test_partition_guard_unlocked_for_final():
    guard = MatrixPartitionGuard()
    guard.unlock_for_final()
    assert guard._unlocked is True
    
    data = pd.DataFrame({
        'date': pd.to_datetime(['2023-12-31', '2024-01-01']),
        'value': [1, 2]
    })
    
    filtered_df = guard.load_training_data(data)
    
    # Khi đã unlock (Phase 5), không được drop data
    assert len(filtered_df) == 2
