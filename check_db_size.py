import sqlite3
import pandas as pd

def check_db():
    conn = sqlite3.connect('dinhso.db')
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    
    print(f"Total tables: {len(tables)}")
    sizes = []
    for (table,) in tables:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            sizes.append((table, count))
        except Exception as e:
            pass
            
    sizes.sort(key=lambda x: x[1], reverse=True)
    for table, count in sizes[:20]:
        print(f"{table}: {count} rows")
        
    conn.close()

if __name__ == '__main__':
    check_db()
