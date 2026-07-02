import os
import time
import logging
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from clickhouse_driver import Client
from src.data.feature_cache import FeatureCacheManager
from src.data.partition_loader import PartitionGuardedLoader

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

NUM_ROWS = 1000000
CACHE_KEY = "benchmark_data.parquet"
START_DATE = "2014-01-01"
END_DATE = "2024-01-01"

def generate_dummy_data(num_rows: int) -> pd.DataFrame:
    logger.info(f"Generating {num_rows} rows of dummy data...")
    dates = [datetime.strptime(START_DATE, "%Y-%m-%d") + timedelta(days=x % 3650) for x in range(num_rows)]
    
    df = pd.DataFrame({
        'date': pd.to_datetime(dates),
        'region': ['MB'] * num_rows,
        'feature_1': np.random.rand(num_rows).astype(np.float32),
        'feature_2': np.random.rand(num_rows).astype(np.float32),
        'feature_3': np.random.rand(num_rows).astype(np.float32),
        'feature_4': np.random.rand(num_rows).astype(np.float32),
        'target': np.random.randint(0, 100, num_rows).astype(np.int32)
    })
    df['year'] = df['date'].dt.year.astype('int16')
    return df

def setup_clickhouse(client: Client):
    logger.info("Setting up ClickHouse table...")
    client.execute('DROP TABLE IF EXISTS feature_matrix')
    client.execute('''
        CREATE TABLE feature_matrix (
            date DateTime,
            year Int16,
            region String,
            feature_1 Float32,
            feature_2 Float32,
            feature_3 Float32,
            feature_4 Float32,
            target Int32
        ) ENGINE = MergeTree()
        PARTITION BY year
        ORDER BY (date, region)
    ''')

def insert_to_clickhouse(client: Client, df: pd.DataFrame):
    logger.info("Inserting dummy data into ClickHouse...")
    # Chuyển đổi DataFrame thành list of tuples cho clickhouse_driver
    data = df.to_dict('records')
    client.execute('INSERT INTO feature_matrix VALUES', data)

def benchmark():
    # 1. Unlock Data Leakage Guard
    try:
        loader = PartitionGuardedLoader()
        loader.unlock_for_live_evaluation("Benchmark ClickHouse vs Parquet")
    except Exception as e:
        logger.warning(f"Could not unlock loader, continuing anyway: {e}")

    # 2. Generate Data
    df = generate_dummy_data(NUM_ROWS)
    
    # 3. Save to Parquet
    cache_manager = FeatureCacheManager()
    logger.info("Saving dummy data to Parquet cache...")
    start_time = time.time()
    cache_manager.save_cache(CACHE_KEY, df, START_DATE, END_DATE, "MB", "benchmark")
    parquet_write_time = time.time() - start_time
    
    # 4. Setup and Insert to ClickHouse
    try:
        client = Client(host='localhost', port=9000, user='default', password='', database='default')
        setup_clickhouse(client)
        start_time = time.time()
        insert_to_clickhouse(client, df)
        ch_write_time = time.time() - start_time
    except Exception as e:
        logger.error(f"Failed to connect or insert to ClickHouse: {e}")
        logger.error("Please ensure ClickHouse is running via docker-compose.")
        return

    # 5. Benchmark Read
    logger.info("Benchmarking Parquet read...")
    start_time = time.time()
    df_parquet = cache_manager.get_cache(CACHE_KEY)
    parquet_read_time = time.time() - start_time
    logger.info(f"Parquet Read Time: {parquet_read_time:.4f}s (Shape: {df_parquet.shape})")
    
    logger.info("Benchmarking ClickHouse read...")
    start_time = time.time()
    result = client.query_dataframe('SELECT * FROM feature_matrix')
    ch_read_time = time.time() - start_time
    logger.info(f"ClickHouse Read Time: {ch_read_time:.4f}s (Shape: {result.shape})")

    # 6. Results and Decision Gate
    ratio = parquet_read_time / ch_read_time if ch_read_time > 0 else float('inf')
    
    logger.info("="*50)
    logger.info("BENCHMARK RESULTS")
    logger.info(f"Parquet Write: {parquet_write_time:.4f}s | Read: {parquet_read_time:.4f}s")
    logger.info(f"ClickHouse Write: {ch_write_time:.4f}s | Read: {ch_read_time:.4f}s")
    logger.info(f"Performance Ratio (Parquet / ClickHouse): {ratio:.2f}x")
    
    if ratio < 2.0:
        logger.info("DECISION: ✅ Đóng Epic 8. Giữ Parquet. Không migrate.")
    elif 2.0 <= ratio < 5.0:
        logger.info("DECISION: 🟡 Defer. Ghi nhận, tái đánh giá khi data volume tăng 10x.")
    else:
        logger.info("DECISION: 🟢 Tiến hành Migration (V5-8.2).")
    logger.info("="*50)

if __name__ == "__main__":
    benchmark()
