import sqlite3, os, glob

print("=== DB TABLES ===")
conn = sqlite3.connect('dinhso.db')
cur = conn.cursor()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cur.fetchall()]
print(tables)

for t in tables:
    cur.execute(f"SELECT COUNT(*) FROM {t}")
    print(f"  {t}: {cur.fetchone()[0]} rows")

print("\n=== PARQUET FILES ===")
parquet_files = glob.glob("**/*.parquet", recursive=True)
print(f"Total parquet files: {len(parquet_files)}")
for f in sorted(parquet_files)[:5]:
    size = os.path.getsize(f)
    print(f"  {f} ({size:,} bytes)")

print("\n=== CACHE DIR ===")
for root, dirs, files in os.walk("cache"):
    for f in files:
        fpath = os.path.join(root, f)
        print(f"  {fpath} ({os.path.getsize(fpath):,} bytes)")

conn.close()
