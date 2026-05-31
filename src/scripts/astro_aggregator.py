import sys
import io
import asyncio
import logging

# Ép stdout xuất ra UTF-8 để hiển thị được Emoji trên cmd/powershell
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from datetime import date, timedelta
import json
import httpx
from src.data.database import SessionLocal, RegionalAstroCache, init_db
from tenacity import retry, stop_after_attempt, wait_exponential

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

VANLY_API_URL = "http://localhost:5173/api/metaphysics/qimen"

REGIONS = {
    "MB": {"time": "18:15:00", "lat": 21.0285, "lng": 105.8542}, # Hà Nội
    "MT": {"time": "17:15:00", "lat": 16.0544, "lng": 108.2022}, # Đà Nẵng
    "MN": {"time": "16:15:00", "lat": 10.8231, "lng": 106.6297}  # TP.HCM
}

@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10), reraise=True)
async def fetch_vanly_features(target_date: str, region_code: str) -> dict:
    """
    Gọi Vanly API để lấy các features của Bát tự, Kỳ môn theo Tọa độ & Giờ của từng Miền.
    """
    region_info = REGIONS.get(region_code, REGIONS["MB"])
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            payload = {
                "datetime": f"{target_date}T{region_info['time']}+07:00",
                "system": "zhaoyao",
                "location": {
                    "lat": region_info["lat"],
                    "lng": region_info["lng"]
                }
            }
            response = await client.post(VANLY_API_URL, json=payload)
            response.raise_for_status()
            return response.json()
    except Exception as e:
        logger.error(f"❌ Error fetching from Vanly for {region_code}: {e}")
        raise e

async def run_astro_aggregator(days: int = 730):
    """
    Chạy ngược thời gian để tạo Data Labeling cho Machine Learning.
    """
    init_db()
    db = SessionLocal()
    
    end_date = date.today() + timedelta(days=30) # Tính luôn 30 ngày tương lai để dự báo
    start_date = end_date - timedelta(days=days)
    
    print("=" * 60)
    print(f"🔮 BẮT ĐẦU ASTRO AGGREGATOR (DATA LABELING CHO ML)")
    print(f"Từ: {start_date} Đến: {end_date}")
    print("=" * 60)
    
    current_date = start_date
    success = 0
    
    while current_date <= end_date:
        date_str = current_date.isoformat()
        
        for region_code in REGIONS.keys():
            # Kiểm tra xem (ngày, miền) này đã cache chưa
            existing = db.query(RegionalAstroCache).filter(
                RegionalAstroCache.date == date_str,
                RegionalAstroCache.region == region_code
            ).first()
            
            if not existing:
                # Gọi Vanly để lấy feature
                try:
                    vanly_data = await fetch_vanly_features(date_str, region_code)
                except Exception:
                    vanly_data = None
                
                # Sửa lỗi Câm (Silent Failure): Phải kiểm tra cờ success và data_block
                if vanly_data and vanly_data.get("success") == True:
                    # Bóc tách và lưu DB theo schema API mới
                    data_block = vanly_data.get("data", {})
                    if not data_block or len(data_block.keys()) == 0:
                        print(f"[{current_date} | {region_code}] ⚠️ Data rỗng, bỏ qua lưu.")
                        continue
                    cache_entry = RegionalAstroCache(
                        date=date_str,
                        region=region_code,
                        qimen_features=json.dumps(data_block),
                        bazi_features=json.dumps(data_block.get("siZhu", {})),
                        full_astro_matrix=json.dumps({"source": "vanly", "raw": vanly_data})
                    )
                    db.add(cache_entry)
                    db.commit()
                    success += 1
                    print(f"[{current_date} | {region_code}] ✅ Đã tạo Feature Matrix.")
                else:
                    error_msg = vanly_data.get("error") if vanly_data else "No response"
                    print(f"[{current_date} | {region_code}] ⚠️ Failed to fetch Vanly: {error_msg}")
                    # Nếu gặp lỗi hệ thống từ Vanly, có thể cân nhắc dừng luôn hoặc chỉ in ra lỗi.
                    # Tạm thời cứ print ra để Dev biết.
            else:
                print(f"[{current_date} | {region_code}] ⏩ Đã có trong Cache, bỏ qua.")
            
            await asyncio.sleep(0.05) # Tránh nghẽn port 5173
            
        current_date += timedelta(days=1)
        
    db.close()
    print("=" * 60)
    print(f"🎉 Hoàn thành Aggregator. Đã lưu mới {success} ngày.")

if __name__ == "__main__":
    # Chạy 1825 ngày quá khứ + 30 ngày tương lai
    asyncio.run(run_astro_aggregator(1855))
