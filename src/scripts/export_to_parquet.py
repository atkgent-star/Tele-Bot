import os
import sys
import pandas as pd
import sqlite3
import logging

# Setup path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../dinhso.db'))
OUTPUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../docs/data/'))

def export_to_parquet():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    conn = sqlite3.connect(DB_PATH)
    
    tables_to_export = [
        ("table_vltk_signals", "table_vltk_signals.parquet"), # M3
        ("table_user_vltk_signals", "table_user_vltk_signals.parquet"), # M2
        ("regional_astro_cache", "regional_astro_cache.parquet") # Astro/Ziwei
    ]
    
    for table_name, file_name in tables_to_export:
        try:
            logger.info(f"Đang đọc bảng {table_name} từ SQLite...")
            df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
            
            output_path = os.path.join(OUTPUT_DIR, file_name)
            logger.info(f"Đang lưu {len(df)} dòng sang {output_path}...")
            
            # Lưu bằng fastparquet hoặc pyarrow
            df.to_parquet(output_path, engine='pyarrow', index=False)
            logger.info(f"✅ Đã xuất {table_name} thành công.")
            
        except Exception as e:
            logger.error(f"❌ Lỗi khi xuất {table_name}: {e}")
            
    conn.close()
    logger.info("🎉 Hoàn tất quá trình Export to Parquet.")

if __name__ == "__main__":
    export_to_parquet()
