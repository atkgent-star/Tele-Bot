import asyncio
import json
import os
from datetime import datetime
from src.data.database import SessionLocal, DailyDraw
from src.astro.astro_synthesis import AstroSynthesisLite

CACHE_FILE = "astro_cache.json"

async def build_cache():
    print("Loading dates from database...")
    db = SessionLocal()
    draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
    db.close()
    
    dates_to_cache = [d.date for d in draws]
    print(f"Found {len(dates_to_cache)} days to cache.")
    
    cache_data = {}
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "r") as f:
            try:
                cache_data = json.load(f)
            except:
                pass
                
    new_count = 0
    for date_str in dates_to_cache:
        if date_str in cache_data:
            continue
            
        print(f"Fetching astro data for {date_str}...")
        target_dt = datetime.fromisoformat(date_str).replace(hour=18, minute=15)
        
        # Calculate calls Vanly and Meihua
        astro_res = await AstroSynthesisLite.calculate(target_dt)
        
        # We only cache the dominant element and meihua base data
        # so that Optuna can still tune the BOOST scores!
        cache_data[date_str] = {
            "dominant_element": astro_res["dominant_element"],
            "meihua_ti": astro_res["meihua_ti"],
            "meihua_yong": astro_res["meihua_yong"]
        }
        new_count += 1
        
        # Throttling to not kill the Vanly server
        await asyncio.sleep(0.1)
        
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache_data, f, ensure_ascii=False, indent=2)
        
    print(f"Done! Added {new_count} new entries to {CACHE_FILE}.")

if __name__ == "__main__":
    asyncio.run(build_cache())
