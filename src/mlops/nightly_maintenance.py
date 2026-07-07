import logging
import time
from datetime import datetime
import schedule
from src.data.feature_cache import FeatureCacheManager
from src.mlops.backtest_runner import BacktestRunner
from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class NightlyMaintenance:
    """
    Quy trình tự động hóa MLOps ban đêm (Chạy lúc 02:00 sáng).
    1. Xóa bỏ Feature Cache cũ.
    2. Cập nhật dữ liệu từ ngày mới vào DB (do luồng ETL khác đảm nhận).
    3. Re-build Feature Matrix mới.
    4. Kích hoạt BacktestRunner để huấn luyện lại 6 model nhánh.
    5. Các model nếu có AUC > 0.52 sẽ được tự động đè lên bản Production (Hot Swap).
    """
    def __init__(self):
        self.cache_mgr = FeatureCacheManager()
        self.runner = BacktestRunner(start_date="2014-01-01")

    def execute_pipeline(self):
        logger.info("=========================================")
        logger.info("🌙 KÍCH HOẠT NIGHTLY MAINTENANCE PIPELINE")
        logger.info("=========================================")
        
        try:
            # Bước 1: Invalidate Cache
            logger.info("Bước 1: Dọn dẹp Feature Cache cũ...")
            self.cache_mgr.invalidate_all()
            
            # Bước 2: Build Cache mới (Mất 1-2 phút)
            logger.info("Bước 2: Nạp dữ liệu ngày hôm nay và Build Matrix...")
            FeatureEngineer.build_dataset(mode="train", use_cache=False)
            FeatureEngineer.build_3digit_dataset(mode="train", use_cache=False)
            
            # Bước 3: Incremental Training & Evaluate
            logger.info("Bước 3: Huấn luyện lại Model và Đánh giá (Promote Gate)...")
            results = self.runner.run_full_backtest()
            
            # Bước 4: Hoàn thành
            success_count = sum(1 for r in results.values() if r.get('auc', 0) >= 0.52)
            logger.info(f"✅ Hoàn tất Nightly Pipeline. Có {success_count}/6 model được Promote lên Production.")
            
        except Exception as e:
            logger.error(f"❌ Nightly Pipeline thất bại nghiêm trọng: {e}", exc_info=True)
            # Tích hợp gửi cảnh báo Telegram ở đây
            # TelegramNotifier.send_alert(f"🚨 Lỗi Auto-Retrain: {e}")

def run_job():
    maintenance = NightlyMaintenance()
    maintenance.execute_pipeline()

if __name__ == "__main__":
    # Để test thủ công, uncomment dòng dưới:
    # run_job()
    
    # Chế độ chạy ngầm
    logger.info("🕒 Đang khởi động Scheduler chờ đến 02:00 AM...")
    schedule.every().day.at("02:00").do(run_job)
    
    while True:
        schedule.run_pending()
        time.sleep(60)
