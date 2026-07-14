import sqlite3
import os

def clean_db():
    db_path = r'E:\GrowMindset\Dinh so\export_to_kaggle\dinhso.db'
    if not os.path.exists(db_path):
        print(f"File not found: {db_path}")
        return
        
    print(f"Original size: {os.path.getsize(db_path) / (1024*1024):.2f} MB")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # List of tables to empty
    tables_to_clear = [
        'table_user_vltk_signals',
        'table_user_vltk_signals_3d',
        'table_vltk_signals',
        'table_vltk_signals_3d',
        'regional_astro_cache',
        'table_user_astro_cache',
        'audit_log'
    ]
    
    for table in tables_to_clear:
        try:
            print(f"Clearing {table}...")
            cursor.execute(f"DELETE FROM {table};")
        except Exception as e:
            print(f"Could not clear {table}: {e}")
            
    conn.commit()
    
    print("Running VACUUM to reclaim space...")
    cursor.execute("VACUUM;")
    conn.commit()
    conn.close()
    
    print(f"New size: {os.path.getsize(db_path) / (1024*1024):.2f} MB")

if __name__ == '__main__':
    clean_db()
