import sqlite3
import pandas as pd

conn = sqlite3.connect('dinhso.db')
tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table'", conn)
print("=== DATABASE TABLES ===")
print(tables)

print("\n=== SAMPLE DATA ===")
for t in tables['name']:
    if t != 'sqlite_sequence':
        print(f"\n--- Table: {t} ---")
        try:
            df = pd.read_sql(f'SELECT * FROM {t} LIMIT 2', conn)
            print(df.to_string())
        except Exception as e:
            print(f"Error: {e}")
