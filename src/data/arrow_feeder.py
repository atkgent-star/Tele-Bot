import os
import pandas as pd
import pyarrow.parquet as pq

def load_features_fast(parquet_path: str, columns: list = None) -> pd.DataFrame:
    """
    Arrow-based Feature Pipeline wrapper.
    Đọc Parquet data siêu tốc và tối ưu Memory nhờ cơ chế self_destruct.
    
    Args:
        parquet_path: Đường dẫn tới file Parquet (features_*.parquet)
        columns: (Optional) Danh sách các cột cần load (Pushdown filter).
                 Chỉ load những gì XGBoost cần để tránh ngập RAM.
                 
    Returns:
        pd.DataFrame đã được giải phóng khỏi Arrow pool.
    """
    if not os.path.exists(parquet_path):
        raise FileNotFoundError(f"Không tìm thấy file parquet: {parquet_path}")
        
    print(f"[ARROW FEEDER] Đang load Parquet từ {parquet_path}...")
    
    try:
        # Load via PyArrow (tối ưu IO)
        table = pq.read_table(parquet_path, columns=columns)
        
        # Chuyển đổi siêu tốc sang Pandas
        # self_destruct=True: Giải phóng chunk RAM của Arrow ngay khi DataFrame hình thành
        # split_blocks=True: Tách các khối memory giúp Garbage Collector thu gom rác tốt hơn
        df = table.to_pandas(split_blocks=True, self_destruct=True)
        
        # Downcast float64 -> float32 để khớp với XGBoost chuẩn và giảm một nửa RAM
        float_cols = df.select_dtypes(include=['float64']).columns
        if len(float_cols) > 0:
            df[float_cols] = df[float_cols].astype('float32')
        
        print(f"[ARROW FEEDER] Đã load thành công {df.shape[0]:,} dòng. RAM: ~{df.memory_usage(deep=True).sum() / 1e6:.1f} MB")
        return df
        
    except Exception as e:
        print(f"[ARROW FEEDER] Lỗi khi đọc Parquet: {e}")
        raise
