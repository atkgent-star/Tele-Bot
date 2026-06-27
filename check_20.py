import sqlite3
import datetime

try:
    c = sqlite3.connect('dinhso.db')
    count = c.execute("SELECT COUNT(*) FROM table_model_signals WHERE date='2026-06-20'").fetchone()[0]
    print(f"Signals for 2026-06-20: {count}")
    
    last_log = c.execute("SELECT date, model_name, status FROM table_model_signals ORDER BY date DESC LIMIT 5").fetchall()
    print(f"Last 5 signals: {last_log}")
except Exception as e:
    print(f"Error: {e}")
