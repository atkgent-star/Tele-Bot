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

async def run_astro_aggregator(days: int = 3650):
    """
    Chạy ngược thời gian để tạo Data Labeling cho Machine Learning offline sử dụng Vanly engine.
    """
    import os
    import subprocess
    init_db()
    db = SessionLocal()
    
    end_date = date.today() + timedelta(days=365) # Tính luôn 365 ngày tương lai để dự báo (1 năm)
    start_date = end_date - timedelta(days=days)
    
    print("=" * 60)
    print(f"🔮 BẮT ĐẦU ASTRO AGGREGATOR OFFLINE BATCH (DATA LABELING CHO ML)")
    print(f"Từ: {start_date} Đến: {end_date}")
    print("=" * 60)
    
    current_date = start_date
    inputs_to_calc = []
    
    # Lấy nhanh tất cả cache hiện tại dưới dạng set để tránh SQL loop
    existing_caches = set(
        db.query(RegionalAstroCache.date, RegionalAstroCache.region)
          .filter(RegionalAstroCache.ziwei_features.isnot(None))
          .all()
    )
    
    while current_date <= end_date:
        date_str = current_date.isoformat()
        for region_code, info in REGIONS.items():
            if (date_str, region_code) not in existing_caches:
                inputs_to_calc.append({
                    "date": date_str,
                    "region": region_code,
                    "datetimeStr": f"{date_str}T{info['time']}+07:00"
                })
        current_date += timedelta(days=1)
        
    if not inputs_to_calc:
        print("⏩ Tất cả ngày đã có trong cache. Không có gì cần tính toán.")
        db.close()
        return

    print(f"⏳ Cần tính toán {len(inputs_to_calc)} records ngày x miền...")
    
    # Ghi danh sách đầu vào ra file JSON tạm
    os.makedirs(".abi_cache/tmp", exist_ok=True)
    input_file_path = os.path.abspath(".abi_cache/tmp/batch_inputs.json")
    with open(input_file_path, "w", encoding="utf-8") as f:
        json.dump(inputs_to_calc, f, ensure_ascii=False, indent=2)
        
    # Gọi Node.js chạy script batch offline
    ts_script = os.path.abspath("src/scripts/calculate_astro_batch.ts")
    print("🚀 Đang chạy tính toán hàng loạt qua Node.js (Vanly engine)...")
    
    cmd = ["npx", "tsx", ts_script, input_file_path]
    
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, shell=True, encoding="utf-8")
        if res.returncode != 0:
            print(f"❌ Script batch trả về lỗi (exit code {res.returncode}):")
            print(res.stderr)
            db.close()
            return
            
        results = json.loads(res.stdout)
    except Exception as e:
        print(f"❌ Lỗi khi thực hiện tính toán batch: {e}")
        if 'res' in locals() and res.stderr:
            print(f"Chi tiết lỗi: {res.stderr}")
        db.close()
        return
        
    # Ghi kết quả vào SQLite
    success = 0
    update_mappings = []
    new_entries = []
    
    # Lấy map ID để update
    existing_map = {}
    for row in db.query(RegionalAstroCache.id, RegionalAstroCache.date, RegionalAstroCache.region).all():
        existing_map[(row.date, row.region)] = row.id
        
    for r in results:
        if r.get("success") and r.get("data"):
            data_block = r["data"]
            key = (r["date"], r["region"])
            if key in existing_map:
                update_mappings.append({
                    "id": existing_map[key],
                    "qimen_features": json.dumps(data_block, ensure_ascii=False),
                    "bazi_features": json.dumps(data_block.get("siZhu", {}), ensure_ascii=False),
                    "ziwei_features": json.dumps(data_block.get("ziwei", {}), ensure_ascii=False),
                    "full_astro_matrix": json.dumps({"source": "vanly-offline", "raw": data_block}, ensure_ascii=False)
                })
            else:
                cache_entry = RegionalAstroCache(
                    date=r["date"],
                    region=r["region"],
                    qimen_features=json.dumps(data_block, ensure_ascii=False),
                    bazi_features=json.dumps(data_block.get("siZhu", {}), ensure_ascii=False),
                    ziwei_features=json.dumps(data_block.get("ziwei", {}), ensure_ascii=False),
                    full_astro_matrix=json.dumps({"source": "vanly-offline", "raw": data_block}, ensure_ascii=False)
                )
                new_entries.append(cache_entry)
            success += 1
        else:
            print(f"⚠️ Lỗi tính toán cho ngày {r.get('date')} | {r.get('region')}: {r.get('error')}")
            
    if update_mappings:
        db.bulk_update_mappings(RegionalAstroCache, update_mappings)
    if new_entries:
        db.bulk_save_objects(new_entries)
    db.commit()
    print(f"💾 Đã lưu/cập nhật thành công {success} records vào database.")
        
    db.close()
    print("=" * 60)
    print(f"🎉 Hoàn thành Aggregator Offline. Đã lưu mới {success} ngày.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Astro Aggregator cho Dinh So")
    parser.add_argument("--days", type=int, default=3650, help="Số ngày cào lùi về quá khứ (Mặc định 3650 ngày = 10 năm)")
    
    args = parser.parse_args()
    # Chạy `days` ngày quá khứ + 365 ngày tương lai
    asyncio.run(run_astro_aggregator(args.days + 365))
