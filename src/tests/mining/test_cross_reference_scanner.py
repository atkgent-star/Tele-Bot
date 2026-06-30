import os
import pytest
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from src.mining.matrix_cross_reference import scan_with_chunked_streaming, get_processed_dates

@pytest.fixture
def setup_test_files(tmp_path):
    # Tạo dummy signals parquet file
    signals_file = tmp_path / "test_signals.parquet"
    df_signals = pd.DataFrame({
        "date": ["2023-01-01", "2023-01-01", "2023-01-02", "2023-01-02"],
        "engine": ["MH", "NUM", "MH", "NUM"],
        "user_id": ["u1", "u1", "u1", "u1"],
        "signals": [["01", "05"], ["05", "10"], ["99"], ["01", "02"]]
    })
    df_signals.to_parquet(signals_file)
    
    # Tạo dummy draw_result lookup
    kqxs_lookup = {
        "2023-01-01": {"de_2d": "05", "de_3d": "305", "all_lo_2d": ["01", "05", "10", "20"]},
        "2023-01-02": {"de_2d": "99", "de_3d": "999", "all_lo_2d": ["99", "01", "02"]}
    }
    
    output_file = tmp_path / "test_output.parquet"
    
    return str(signals_file), kqxs_lookup, str(output_file)

def test_get_processed_dates_empty(tmp_path):
    assert get_processed_dates(str(tmp_path / "non_existent.parquet")) == set()

def test_chunked_streaming_logic(setup_test_files):
    signals_file, kqxs_lookup, output_file = setup_test_files
    
    # Run the scanner
    scan_with_chunked_streaming(signals_file, kqxs_lookup, output_file, batch_size=2)
    
    # Verify the output file
    assert os.path.exists(output_file)
    df_out = pd.read_parquet(output_file)
    
    # Must contain 4 rows
    assert len(df_out) == 4
    
    # Verify row: date=2023-01-01, engine=MH
    row_mh_1 = df_out[(df_out['date'] == '2023-01-01') & (df_out['engine'] == 'MH')].iloc[0]
    assert row_mh_1['hit_top2'] == 1 # "05" is in MH's signals
    assert row_mh_1['hit_match2'] == 2 # "01" and "05" are in all_lo_2d
    
    # Verify row: date=2023-01-01, engine=NUM
    row_num_1 = df_out[(df_out['date'] == '2023-01-01') & (df_out['engine'] == 'NUM')].iloc[0]
    assert row_num_1['hit_top2'] == 1 # "05"
    assert row_num_1['hit_match2'] == 2 # "05" and "10"
    
    # Check processed dates
    processed = get_processed_dates(output_file)
    assert processed == {"2023-01-01", "2023-01-02"}

def test_skip_processed_dates(setup_test_files):
    signals_file, kqxs_lookup, output_file = setup_test_files
    
    # Giả lập output file đã xử lý ngày 2023-01-01
    df_existing = pd.DataFrame({
        "date": ["2023-01-01"],
        "engine": ["MH"],
        "user_id": ["u1"],
        "hit_top2": [1],
        "hit_match2": [2]
    })
    df_existing.to_parquet(output_file)
    
    # Run the scanner again
    scan_with_chunked_streaming(signals_file, kqxs_lookup, output_file, batch_size=2)
    
    # It should skip 2023-01-01 from signals, and only process 2023-01-02 (2 rows)
    # The output file should now have 1 (existing) + 2 (new) = 3 rows
    df_out = pd.read_parquet(output_file)
    assert len(df_out) == 3
    assert set(df_out['date'].tolist()) == {"2023-01-01", "2023-01-02"}
