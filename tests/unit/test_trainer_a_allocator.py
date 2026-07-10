import pytest
import os
import json
import tempfile
import pandas as pd
from unittest.mock import patch, MagicMock

from src.strategy.trainers.trainer_a_allocator import AllocatorTrainer

@pytest.fixture
def temp_audit_files():
    """Tạo các file audit giả lập trong một thư mục tạm."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # File m1_match2 cũ
        old_m1_path = os.path.join(tmpdir, "MB_m1_match2_win_100_oos_audit.jsonl")
        with open(old_m1_path, "w") as f:
            f.write(json.dumps({"_type": "AUDIT_HEADER", "stream": "match2"}) + "\n")
            f.write(json.dumps({"date": "2026-01-01", "number": 12, "proba": 0.8, "hit": True, "pnl": 80000}) + "\n")
            
        # File m1_match2 MỚI
        # Chỉnh mtime để chắc chắn file này mới hơn
        new_m1_path = os.path.join(tmpdir, "MB_m1_match2_win_500_oos_audit.jsonl")
        with open(new_m1_path, "w") as f:
            f.write(json.dumps({"_type": "AUDIT_HEADER", "stream": "match2"}) + "\n")
            f.write(json.dumps({"date": "2026-01-01", "number": 12, "proba": 0.9, "hit": True, "pnl": 80000}) + "\n")
            
        # File m2_top2
        m2_path = os.path.join(tmpdir, "MB_m2_top2_win_200_oos_audit.jsonl")
        with open(m2_path, "w") as f:
            f.write(json.dumps({"_type": "AUDIT_HEADER", "stream": "top2"}) + "\n")
            f.write(json.dumps({"date": "2026-01-01", "number": 12, "proba": 0.6, "hit": False, "pnl": -10000}) + "\n")
            
        # Điều chỉnh timestamp file cũ lùi về quá khứ
        os.utime(old_m1_path, (1000000000, 1000000000))
        os.utime(new_m1_path, (2000000000, 2000000000))
        os.utime(m2_path, (2000000000, 2000000000))
        
        yield tmpdir, [old_m1_path, new_m1_path, m2_path]

@patch("src.strategy.trainers.trainer_a_allocator.glob.glob")
def test_get_dataframe_empty_files(mock_glob):
    """Test khi không có file audit nào thì trả về DataFrame rỗng."""
    mock_glob.return_value = []
    trainer = AllocatorTrainer(stream_name="match2")
    df = trainer._get_dataframe()
    assert isinstance(df, pd.DataFrame)
    assert df.empty

@patch("src.strategy.trainers.trainer_a_allocator.glob.glob")
def test_get_dataframe_oom_prevention_logic(mock_glob, temp_audit_files):
    """
    Test tính năng chống tràn RAM (OOM P1 Fix):
    Chỉ đọc file audit mới nhất của mỗi (module, stream).
    """
    tmpdir, mock_files = temp_audit_files
    mock_glob.return_value = mock_files
    
    trainer = AllocatorTrainer(stream_name="match2")
    df = trainer._get_dataframe()
    
    # 1. Đảm bảo df không rỗng
    assert not df.empty
    
    # 2. Đảm bảo tính năng pivot hoạt động tạo ra dòng
    assert "date" in df.columns
    
    # 3. Đảm bảo CHỈ có dữ liệu từ file mới nhất được nạp
    # File cũ có proba = 0.8, file mới có proba = 0.9. Nếu chỉ load file mới, proba sẽ là 0.9.
    assert "m1_match2_proba" in df.columns
    # Lấy giá trị của m1_match2_proba
    m1_proba = df['m1_match2_proba'].iloc[0]
    assert m1_proba == 0.9, f"Lỗi chống OOM! Kỳ vọng proba = 0.9 từ file mới, nhưng nhận được {m1_proba} (Có thể đã load file cũ)"
    
    # Đảm bảo m2_top2 cũng được nạp
    assert "m2_top2_proba" in df.columns
    assert df['m2_top2_proba'].iloc[0] == 0.6
    
def test_get_target_col():
    """Test cột mục tiêu của Allocator."""
    trainer = AllocatorTrainer(stream_name="match2")
    targets = trainer.get_target_col()
    assert isinstance(targets, list)
    assert "pnl_m1_match2" in targets
    assert "pnl_m2_match2" in targets
    assert "pnl_m3_match2" in targets

@patch("src.strategy.trainers.trainer_a_allocator.AllocatorTrainer._get_dataframe")
def test_run_infinite_loop_insufficient_data(mock_get_df):
    """Test WFO dừng sớm nếu không đủ 100 rows."""
    mock_get_df.return_value = pd.DataFrame({'date': []})
    trainer = AllocatorTrainer()
    
    # Mock return None from run_infinite_loop explicitly just in case it doesn't return
    with patch("src.strategy.trainers.trainer_a_allocator.logger.error") as mock_log:
        trainer.run_infinite_loop(loops=1)
        # Should exit early and log error
        mock_log.assert_called_with("Không đủ data (cần >100 rows).")
