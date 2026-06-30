import os
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from itertools import combinations
from typing import Dict, List, Tuple

def calculate_combo_bets_wins(basket_with_consensus_counts: Dict[str, int], all_lo_2d: List[str]) -> Tuple[int, int]:
    """
    Tính số lượng vé position và số vé Hit cho Combo 2 (Combo 2) dựa trên Consensus Approach B.
    Bảo vệ chống nổ chi phí bằng Hard Cap (tối đa 20 position).
    
    Args:
        basket_with_consensus_counts: Dict chứa số và số lượng engine đồng thuận, vd: {"01": 3, "25": 1}
        all_lo_2d: Danh sách các số Hit Match thực tế của ngày hôm đó
        
    Returns:
        Tuple[bets, wins]: Số lượng position và số position Hit.
    """
    MAX_COMBO2 = 20
    min_cons = 2
    
    while True:
        # Lọc các số đạt số phiếu bầu tối thiểu
        high_conf = [num for num, count in basket_with_consensus_counts.items() if count >= min_cons]
        
        # Sinh tổ hợp chập 2
        pairs = list(combinations(high_conf, 2))
        
        # Nếu số vé <= MAX_COMBO2 hoặc min_cons > 10 (chặn lặp vô hạn), dừng vòng lặp
        if len(pairs) <= MAX_COMBO2 or min_cons > 10:
            break
            
        # Nếu vẫn quá nhiều vé position, tăng tiêu chuẩn lên
        min_cons += 1
        
    # Tính số position thực tế
    bets = len(pairs)
    
    # Tính số position Hit (cả 2 con Match đều nổ)
    lo_set = set(all_lo_2d)
    wins = sum(1 for a, b in pairs if a in lo_set and b in lo_set)
    
    return bets, wins

def get_processed_dates(output_file: str) -> set:
    """Chỉ đọc đúng 1 cột 'date' từ file output — không load cả file."""
    if not os.path.exists(output_file):
        return set()
    try:
        existing_df = pq.read_table(output_file, columns=['date']).to_pandas()
        return set(existing_df['date'].astype(str).tolist())
    except Exception:
        return set()

def process_chunk(df_chunk: pd.DataFrame, kqxs_lookup: dict) -> pd.DataFrame:
    """
    Đếm Multi-Target (Top2, Match2) cho từng dòng trong chunk.
    """
    results = []
    
    for _, row in df_chunk.iterrows():
        date_str = str(row['date'])
        
        # Nếu ngày không có trong kqxs_lookup, skip
        if date_str not in kqxs_lookup:
            continue
            
        kqxs_data = kqxs_lookup[date_str]
        de_2d = kqxs_data.get('de_2d')
        all_lo_2d = kqxs_data.get('all_lo_2d', [])
        signals = row['signals']
        
        if isinstance(signals, str):
            signals = [signals]
        elif not isinstance(signals, (list, tuple, set)) and not hasattr(signals, '__iter__'):
            signals = []
        else:
            try:
                signals = list(signals)
            except Exception:
                signals = []
            
        hit_top2 = 1 if de_2d in signals else 0
        
        signals_set = set(signals)
        lo_set = set(all_lo_2d)
        
        # Xử lý list Match đếm nháy
        # Cần đếm số nháy, tức là một số có thể về nhiều nháy trong all_lo_2d
        hit_match2 = sum(1 for lo in all_lo_2d if lo in signals_set)
        
        results.append({
            'date': date_str,
            'engine': row['engine'],
            'user_id': row['user_id'],
            'hit_top2': hit_top2,
            'hit_match2': hit_match2
        })
        
    return pd.DataFrame(results)

def scan_with_chunked_streaming(signals_path: str, kqxs_lookup: dict, output_path: str, batch_size: int = 50_000):
    processed_dates = get_processed_dates(output_path)
    
    parquet_file = pq.ParquetFile(signals_path)
    schema = None
    writer = None
    
    # Ghi ra file tạm để tránh overwrite file chính
    temp_output_path = output_path + ".tmp"
    
    try:
        for batch in parquet_file.iter_batches(batch_size=batch_size):
            df_chunk = batch.to_pandas()
            
            # Đảm bảo cột date có kiểu string để so sánh
            df_chunk['date'] = df_chunk['date'].astype(str)
            
            # Skip những ngày đã xử lý
            df_chunk = df_chunk[~df_chunk['date'].isin(processed_dates)]
            
            if df_chunk.empty:
                continue
                
            # Xử lý từng chunk
            results_chunk = process_chunk(df_chunk, kqxs_lookup)
            
            if results_chunk.empty:
                continue
                
            # Ghi streaming ra file tạm
            table_chunk = pa.Table.from_pandas(results_chunk)
            
            if writer is None:
                schema = table_chunk.schema
                writer = pq.ParquetWriter(temp_output_path, schema, compression='snappy')
                
            writer.write_table(table_chunk)
            
            del df_chunk, results_chunk  # Giải phóng RAM
            
    finally:
        if writer:
            writer.close()
            
        # Merge file tạm vào file chính (CHỐNG TRÀN RAM: Stream to Final File)
        if os.path.exists(temp_output_path):
            if os.path.exists(output_path):
                final_output_path = output_path + ".final.tmp"
                final_writer = None
                
                # Stream copy file cũ
                with open(output_path, 'rb') as f_old:
                    pf_old = pq.ParquetFile(f_old)
                    for b in pf_old.iter_batches(batch_size=batch_size):
                        tbl = pa.Table.from_batches([b])
                        if final_writer is None:
                            final_writer = pq.ParquetWriter(final_output_path, tbl.schema, compression='snappy')
                        final_writer.write_table(tbl)
                
                # Stream copy file tạm (data mới)
                with open(temp_output_path, 'rb') as f_new:
                    pf_new = pq.ParquetFile(f_new)
                    for b in pf_new.iter_batches(batch_size=batch_size):
                        tbl = pa.Table.from_batches([b])
                        if final_writer is None:
                            final_writer = pq.ParquetWriter(final_output_path, tbl.schema, compression='snappy')
                        final_writer.write_table(tbl)
                    
                if final_writer:
                    final_writer.close()
                
                # Cập nhật file chính
                os.replace(final_output_path, output_path)
            else:
                os.rename(temp_output_path, output_path)
            
            if os.path.exists(temp_output_path):
                os.remove(temp_output_path)

