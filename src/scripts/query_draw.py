import sqlite3
import json
import sys
from datetime import date
import os
import asyncio
from src.services.sequence_scraper import SequenceScraper
from src.data.database import save_daily_draw, init_db

def get_draw(date_str=None, region="MB"):
    if not date_str:
        date_str = date.today().isoformat()
        
    db_path = "dinhso.db"
    if not os.path.exists(db_path):
        print(json.dumps({"success": False, "message": "Database dinhso.db không tồn tại."}))
        return
        
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    
    table_name = "daily_draws"
    if region.upper() == "MT": table_name = "daily_draws_mt"
    if region.upper() == "MN": table_name = "daily_draws_mn"
    
    try:
        cur.execute(f"SELECT all_prizes FROM {table_name} WHERE date = ?", (date_str,))
        row = cur.fetchone()
        
        # Tự động cào dữ liệu nếu chưa có (Để không phải chạy lệnh riêng)
        if not row:
            init_db()
            today_date = date.fromisoformat(date_str)
            loop = asyncio.get_event_loop()
            res = loop.run_until_complete(SequenceScraper.fetch_results(today_date, region.upper()))
            if res and res.get("success"):
                save_daily_draw(today_date.isoformat(), res["results"], region.upper())
                # Query lại sau khi lưu
                cur.execute(f"SELECT all_prizes FROM {table_name} WHERE date = ?", (date_str,))
                row = cur.fetchone()
        
        if row:
            try:
                numbers = json.loads(row[0])
            except:
                numbers = eval(row[0]) if isinstance(row[0], str) else row[0]
            print(json.dumps({"success": True, "date": date_str, "region": region.upper(), "raw_numbers": numbers}))
        else:
            print(json.dumps({"success": False, "message": f"Không tìm thấy và không thể cào dữ liệu cho ngày {date_str}"}))
    except Exception as e:
        print(json.dumps({"success": False, "message": f"Lỗi truy vấn DB: {e}"}))
    finally:
        conn.close()

if __name__ == "__main__":
    d = sys.argv[1] if len(sys.argv) > 1 else None
    r = sys.argv[2] if len(sys.argv) > 2 else "MB"
    get_draw(d, r)
