import os
import time
import logging
from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.executors.pool import ProcessPoolExecutor, ThreadPoolExecutor
from apscheduler.triggers.cron import CronTrigger
from tenacity import retry, stop_after_attempt, wait_exponential

# Cấu hình Logging cho Master Process
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("dinhso_engine.log", encoding="utf-8")
    ]
)
logger = logging.getLogger("DinhSo-MasterEngine")

class DinhSoEngine:
    """
    Tầng 7: Production Runtime (DinhSo Master Engine)
    Trái tim của hệ thống DestinyQuant. 
    Quản lý lịch trình tự động thu thập data, huấn luyện AI, và phát tín hiệu.
    """
    def __init__(self):
        # Bọc các tác vụ nặng vào ProcessPool để không block Main Thread
        executors = {
            'default': ThreadPoolExecutor(5),
            'processpool': ProcessPoolExecutor(2)
        }
        self.scheduler = BlockingScheduler(executors=executors, timezone="Asia/Ho_Chi_Minh")
        self.setup_schedules()

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    def job_daily_data_ingestion(self):
        """Job 1: Cào dữ liệu xổ số, bát tự, tin tức (Chạy vào 19:00 hàng ngày)"""
        logger.info("🟢 BẮT ĐẦU: Thu thập Dữ liệu Xổ số & Vận lý mới...")
        # TODO: Tích hợp logic gọi Astro Aggregator & News Crawler
        # os.system("python -m src.scripts.astro_aggregator")
        logger.info("✅ HOÀN THÀNH: Thu thập dữ liệu.")

    def job_nightly_model_training(self):
        """Job 2: Đào tạo lại các Mô hình (Chạy vào 00:00 hàng ngày)"""
        logger.info("🟢 BẮT ĐẦU: Huấn luyện lại các luồng (Continuous Learning)...")
        # Quá trình này sẽ gọi trainer_de, trainer_3_cang, trainer_xien, v.v.
        # Ở môi trường thực, ta nên đẩy vào Background Worker (Celery/Thread)
        # os.system("python -m src.strategy.trainers.trainer_de")
        logger.info("✅ HOÀN THÀNH: Huấn luyện AI xong.")

    def job_morning_inference(self):
        """Job 3: Dự báo và Đẩy tín hiệu vào SignalDB (Chạy vào 08:00 sáng)"""
        logger.info("🟢 BẮT ĐẦU: Inference Bot dự báo các đài hôm nay...")
        # TODO: Load các models tốt nhất từ /models, nạp Features của ngày hôm nay, 
        # chạy predict và ghi vào bảng table_model_signals trong DB.
        logger.info("✅ HOÀN THÀNH: Đã đẩy tín hiệu lên SignalDB.")

    def job_evaluate_pnl(self):
        """Job 4: Cập nhật Kết quả Thắng/Thua (Chạy vào 18:45 hàng ngày)"""
        logger.info("🟢 BẮT ĐẦU: Đánh giá PnL và cập nhật SignalDB...")
        # Quét lại bảng SignalDB, dò kết quả xổ số vừa ra, chốt PnL (Actual_PnL).
        logger.info("✅ HOÀN THÀNH: Chốt sổ PnL.")

    def setup_schedules(self):
        """Đăng ký các lịch trình chạy tự động."""
        
        # 1. 19:00 - Thu thập KQXS và Bát Tự sau khi xổ xong
        self.scheduler.add_job(
            self.job_daily_data_ingestion, 
            CronTrigger(hour=19, minute=0),
            id='data_ingestion'
        )
        
        # 2. 00:00 (Nửa đêm) - Train lại Model với data mới nhất (Tác vụ cực nặng)
        self.scheduler.add_job(
            self.job_nightly_model_training, 
            CronTrigger(hour=0, minute=0),
            id='model_training',
            executor='processpool' # Chuyển sang tiến trình độc lập
        )
        
        # 3. 08:00 (Sáng) - Chạy Inference để chốt số sớm phục vụ MetaOptimizer
        self.scheduler.add_job(
            self.job_morning_inference, 
            CronTrigger(hour=8, minute=0),
            id='morning_inference'
        )
        
        # 4. 18:45 - Chốt PnL (Sau khi MB xổ xong lúc 18:30)
        self.scheduler.add_job(
            self.job_evaluate_pnl, 
            CronTrigger(hour=18, minute=45),
            id='pnl_evaluation'
        )
        
        logger.info("===============================================")
        logger.info("🤖 DINHSO MASTER ENGINE (TẦNG 7) ĐÃ KHỞI ĐỘNG")
        logger.info("===============================================")
        logger.info("Lịch trình đã đăng ký:")
        self.scheduler.print_jobs()

    def run(self):
        """Vòng lặp chính của Master Process"""
        try:
            self.scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("🛑 DinhSo Engine bị dừng thủ công.")

if __name__ == "__main__":
    engine = DinhSoEngine()
    engine.run()
