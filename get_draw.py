import sqlite3
import json
import asyncio
from datetime import date
from src.services.sequence_scraper import SequenceScraper
from src.data.database import save_daily_draw, init_db

def get_today_draw():
    date_str = "2026-06-06"
    conn = sqlite3.connect("dinhso.db")
    cur = conn.cursor()
    cur.execute("SELECT all_prizes FROM daily_draws WHERE date = ?", (date_str,))
    row = cur.fetchone()
    
    if not row:
        init_db()
        loop = asyncio.get_event_loop()
        res = loop.run_until_complete(SequenceScraper.fetch_results(date.fromisoformat(date_str), "MB"))
        if res and res.get("success"):
            save_daily_draw(date_str, res["results"], "MB")
            cur.execute("SELECT all_prizes FROM daily_draws WHERE date = ?", (date_str,))
            row = cur.fetchone()
            
    if row:
        with open(".abi_cache/tmp/today_draw.txt", "w", encoding="utf-8") as f:
            f.write(str(row[0]))
    else:
        with open(".abi_cache/tmp/today_draw.txt", "w", encoding="utf-8") as f:
            f.write("NO_DATA")

if __name__ == "__main__":
    get_today_draw()
