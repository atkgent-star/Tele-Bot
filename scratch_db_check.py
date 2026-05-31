import sqlite3
import pandas as pd

conn = sqlite3.connect('dinhso.db')

print('--- DAILY DRAWS ---')
try:
    print(pd.read_sql_query('SELECT region, COUNT(*) as count, MIN(date) as min_date, MAX(date) as max_date FROM daily_draws GROUP BY region', conn).to_string(index=False))
except Exception as e:
    print("Error:", e)

print('\n--- ASTRO CACHE ---')
try:
    print(pd.read_sql_query('SELECT region, COUNT(*) as count, MIN(date) as min_date, MAX(date) as max_date FROM regional_astro_cache GROUP BY region', conn).to_string(index=False))
except Exception as e:
    print("Error:", e)

conn.close()
