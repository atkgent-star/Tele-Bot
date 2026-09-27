# -*- coding: utf-8 -*-
import sys
import io

# Ép stdout xuất ra UTF-8 để hiển thị được Emoji trên cmd/powershell
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import asyncio
import logging
from datetime import date, timedelta
from src.services.sequence_scraper import SequenceScraper
from src.data.database import init_db, save_daily_draw, SessionLocal, DailyDraw, DailyDrawMT, DailyDrawMN
from src.data.feature_cache import FeatureCacheManager

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

async def bulk_scrape(days: int = 365, region: str = "ALL", skip_existing: bool = True) -> dict:
    """
    Cào dữ liệu Match hàng loạt theo cơ chế Smart Incremental.
    - skip_existing=True: Chỉ cào những ngày còn thiếu trong DB.
    - skip_existing=False: Full rescrape / debug mode.
    """
    init_db()
    
    end_date = date.today()
    start_date = end_date - timedelta(days=days)
    
    print(f"🚀 BẮT ĐẦU BULK SCRAPE {days} NGÀY ({'Incremental/Skip' if skip_existing else 'Force/Full'})")
    print(f"Từ: {start_date} Đến: {end_date}")
    print(f"Target Region: {region}")
    print("=" * 60)
    
    existing_mb = set()
    existing_mt = set()
    existing_mn = set()

    # Pre-fetch existing dates từ DB 1 lần duy nhất trước vòng lặp (AC-001)
    if skip_existing:
        db = SessionLocal()
        try:
            start_str = start_date.isoformat()
            if region in ["ALL", "MB"]:
                existing_mb = set(
                    r[0] for r in db.query(DailyDraw.date).filter(DailyDraw.date >= start_str).all() if r[0]
                )
            if region in ["ALL", "MT"]:
                existing_mt = set(
                    r[0] for r in db.query(DailyDrawMT.date).filter(DailyDrawMT.date >= start_str).all() if r[0]
                )
            if region in ["ALL", "MN"]:
                existing_mn = set(
                    r[0] for r in db.query(DailyDrawMN.date).filter(DailyDrawMN.date >= start_str).all() if r[0]
                )
            logger.info(f"📊 Pre-fetched existing dates: MB={len(existing_mb)}, MT={len(existing_mt)}, MN={len(existing_mn)}")
        except Exception as e:
            logger.warning(f"⚠️ Không thể pre-fetch dates: {e}. Sẽ fallback sang cào bình thường.")
        finally:
            db.close()

    scraped = 0
    skipped = 0
    failed = 0
    
    # Duyệt từ ngày cũ đến ngày mới
    current_date = start_date
    while current_date <= end_date:
        date_str = current_date.isoformat()
        try:
            # 1. Cào Miền Bắc (MB)
            if region in ["ALL", "MB"]:
                if skip_existing and date_str in existing_mb:
                    logger.info(f"[SKIP] MB ngày {date_str} (đã có trong DB)")
                    skipped += 1
                else:
                    logger.info(f"[SCRAPE] Bắt đầu cào MB ngày {date_str}...")
                    res_mb = await SequenceScraper.fetch_results(current_date, "MB")
                    if res_mb.get("success"):
                        save_daily_draw(date_str, res_mb["results"], "MB", invalidate_cache=False)
                        existing_mb.add(date_str)
                        scraped += 1
                    else:
                        failed += 1
                        logger.warning(f"[FAIL] MB ngày {date_str}: Không có kết quả hoặc lỗi scraper")

            # 2. Cào Miền Trung (MT)
            if region in ["ALL", "MT"]:
                if skip_existing and date_str in existing_mt:
                    logger.info(f"[SKIP] MT ngày {date_str} (đã có trong DB)")
                    skipped += 1
                else:
                    logger.info(f"[SCRAPE] Bắt đầu cào MT ngày {date_str}...")
                    res_mt = await SequenceScraper.fetch_results(current_date, "MT")
                    if res_mt.get("success"):
                        save_daily_draw(date_str, res_mt["results"], "MT", invalidate_cache=False)
                        existing_mt.add(date_str)
                        scraped += 1
                    else:
                        failed += 1
                        logger.warning(f"[FAIL] MT ngày {date_str}: Không có kết quả hoặc lỗi scraper")

            # 3. Cào Miền Nam (MN)
            if region in ["ALL", "MN"]:
                if skip_existing and date_str in existing_mn:
                    logger.info(f"[SKIP] MN ngày {date_str} (đã có trong DB)")
                    skipped += 1
                else:
                    logger.info(f"[SCRAPE] Bắt đầu cào MN ngày {date_str}...")
                    res_mn = await SequenceScraper.fetch_results(current_date, "MN")
                    if res_mn.get("success"):
                        save_daily_draw(date_str, res_mn["results"], "MN", invalidate_cache=False)
                        existing_mn.add(date_str)
                        scraped += 1
                    else:
                        failed += 1
                        logger.warning(f"[FAIL] MN ngày {date_str}: Không có kết quả hoặc lỗi scraper")

        except Exception as e:
            failed += 1
            print(f"❌ Crash tại ngày {date_str}: {e}")
            
        current_date += timedelta(days=1)
        # Nghỉ nhẹ để tránh bão hòa request
        await asyncio.sleep(0.3)
        
    print("=" * 60)
    print(f"✅ Hoàn thành Bulk Scrape: Cào mới {scraped} ngày | Đã bỏ qua {skipped} ngày | Lỗi {failed} ngày")

    # Chỉ xóa cache đúng 1 lần sau khi cào xong toàn bộ batch (AC-004)
    if scraped > 0:
        try:
            FeatureCacheManager().invalidate_all()
            logger.info(f"🧹 Feature Cache đã được làm mới một lần duy nhất sau khi cào thêm {scraped} ngày.")
        except Exception as cache_err:
            logger.warning(f"⚠️ Lỗi invalidate cache sau batch: {cache_err}")

    return {"scraped": scraped, "skipped": skipped, "failed": failed}

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Bulk Scraper cho Dinh So (Smart Incremental)")
    parser.add_argument("--days", type=int, default=3650, help="Số ngày cào lùi về quá khứ (Mặc định 3650 ngày = 10 năm)")
    parser.add_argument("--region", type=str, default="ALL", choices=["ALL", "MB", "MT", "MN"], help="Miền cần cào")
    parser.add_argument("--force", action="store_true", help="Cào đè toàn bộ kể cả ngày đã có trong DB")
    parser.add_argument("--skip-existing", dest="skip_existing", action="store_true", default=True, help="Bỏ qua ngày đã có trong DB (Mặc định)")
    parser.add_argument("--no-skip-existing", dest="skip_existing", action="store_false", help="Không bỏ qua ngày đã có trong DB")
    
    args = parser.parse_args()
    skip = not args.force if args.force else args.skip_existing
    asyncio.run(bulk_scrape(days=args.days, region=args.region, skip_existing=skip))
