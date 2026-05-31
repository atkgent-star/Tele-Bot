import sys
import io

# Ép stdout xuất ra UTF-8 để hiển thị được Emoji trên cmd/powershell
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import asyncio
import logging
from datetime import date, timedelta
from src.services.sequence_scraper import SequenceScraper
from src.data.database import init_db, save_daily_draw

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

async def bulk_scrape(days: int = 365):
    init_db()
    
    end_date = date.today() - timedelta(days=1)
    start_date = end_date - timedelta(days=days)
    
    print(f"🚀 BẮT ĐẦU BULK SCRAPE {days} NGÀY")
    print(f"Từ: {start_date} Đến: {end_date}")
    print("=" * 60)
    
    success_count = 0
    fail_count = 0
    
    # Duyệt từ ngày cũ đến ngày mới
    current_date = start_date
    while current_date <= end_date:
        try:
            # 1. Cào Miền Bắc (MB)
            res_mb = await SequenceScraper.fetch_results(current_date, "MB")
            if res_mb.get("success"):
                save_daily_draw(current_date.isoformat(), res_mb["results"], "MB")
                success_count += 1
            else:
                fail_count += 1
                
            # 2. Cào Miền Trung (MT)
            res_mt = await SequenceScraper.fetch_results(current_date, "MT")
            if res_mt.get("success"):
                save_daily_draw(current_date.isoformat(), res_mt["results"], "MT")
                
            # 3. Cào Miền Nam (MN)
            res_mn = await SequenceScraper.fetch_results(current_date, "MN")
            if res_mn.get("success"):
                save_daily_draw(current_date.isoformat(), res_mn["results"], "MN")
                
            print(f"[{success_count}/{days}] Đã cào 3 miền: {current_date.isoformat()}")
            
        except Exception as e:
            fail_count += 1
            print(f"[{success_count+fail_count}/{days}] ❌ Crash tại ngày {current_date.isoformat()}: {e}")
            
        current_date += timedelta(days=1)
        # Nghỉ 1 chút để tránh bị block
        await asyncio.sleep(0.3)
        
    print("=" * 60)
    print(f"✅ Hoàn thành Bulk Scrape: Thành công {success_count} ngày | Không có giải/Lỗi {fail_count} ngày")

if __name__ == "__main__":
    # Cào 1825 ngày (5 năm) để phục vụ Machine Learning
    asyncio.run(bulk_scrape(1825))
