import os
import logging
import pandas as pd
from typing import Dict, Optional
from src.data.partition_loader import PartitionGuardedLoader
from src.data.feature_cache import FeatureCacheManager
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.trainers.trainer_match2 import Match2Trainer
from src.strategy.trainers.trainer_top2 import Top2Trainer
from src.strategy.trainers.trainer_combo2 import Combo2Trainer
from src.strategy.trainers.trainer_combo3 import Combo3Trainer

logger = logging.getLogger(__name__)

STREAM_TARGET_MAP = {
    "match2": "match_2_hits",
    "top2": "is_top_2",
    "combo2": "combo_2_hits",
    "combo3": "combo_3_hits",
}

class BacktestRunner:
    """
    Trình mô phỏng đánh giá sức mạnh của các Base Models (Level 0) sử dụng kỹ thuật OOF (Out-Of-Fold) 
    dựa trên 120 Random Blocks Partition.
    Ngăn chặn tuyệt đối hiện tượng Data Leakage.
    Hỗ trợ Warm Start qua load_latest() để tiếp tục học từ checkpoint/champion mới nhất.
    """
    def __init__(self, start_date: str = "2014-01-01", streams: Optional[list] = None):
        self.start_date = start_date
        self.cache_mgr = FeatureCacheManager()
        self.loader = PartitionGuardedLoader()
        
        self.trainers = {}
        modules = ["m1", "m2", "m3"]
        trainer_classes = {
            "match2": Match2Trainer,
            "top2": Top2Trainer,
            "combo2": Combo2Trainer,
            "combo3": Combo3Trainer,
        }
        
        target_streams = streams or ["match2", "top2"]
        for module in modules:
            for s in target_streams:
                if s in trainer_classes:
                    self.trainers[f"{module}_{s}"] = trainer_classes[s](module_name=module)
        
    def run_full_backtest(self, use_warm_start: bool = True) -> Dict[str, dict]:
        """
        Thực thi Backtest.
        Lưu ý: Để test nhanh, ta chia tập dữ liệu thành Train_Pool và Holdout_Live dựa trên Manifest.
        use_warm_start: Nếu True, nạp mô hình checkpoint gần nhất qua load_latest() trước khi train.
        """
        logger.info(f"⚙️ Bắt đầu Full Backtest MLOps v2.0 (Warm Start: {use_warm_start})...")
        
        # 1. Load Data
        df = FeatureEngineer.build_dataset(start_date=self.start_date, mode="train")
        
        # 2. Áp dụng Tường lửa Random Block (Chia đôi 50/50 Train và Holdout ngẫu nhiên trên 10 năm)
        df_train = self.loader.filter_train_data(df)
        df_holdout = self.loader.filter_holdout_data(df)
        
        logger.info(f"📊 Kích thước Train: {len(df_train)} rows | Holdout: {len(df_holdout)} rows")
        
        results = {}
        
        # 3. Huấn luyện và Test độc lập từng luồng
        for stream_name, trainer in self.trainers.items():
            logger.info(f"--- Đang test nhánh: {stream_name.upper()} ---")
            
            try:
                # Nạp Memory (Warm Start) nếu được yêu cầu
                warm_start_active = False
                if use_warm_start and hasattr(trainer, "load_latest"):
                    try:
                        warm_start_active = trainer.load_latest()
                        if warm_start_active:
                            logger.info(f"🧠 [WARM START] Đã nạp thành công mô hình gần nhất cho {stream_name}.")
                        else:
                            logger.info(f"🌱 [COLD START] Chưa có checkpoint hợp lệ hoặc version drift, train từ đầu cho {stream_name}.")
                    except Exception as e_load:
                        logger.warning(f"⚠️ Không thể nạp warm start cho {stream_name}: {e_load}. Chuyển sang cold start.")
                        warm_start_active = False

                # Prepare data với target_col chuẩn xác
                stream_type = getattr(trainer, "stream_name", stream_name.split("_")[-1])
                target_col = STREAM_TARGET_MAP.get(stream_type, "match_2_hits")
                
                X_train, y_train = trainer.prepare_data(df_train, target_col)
                X_val, y_val = trainer.prepare_data(df_holdout, target_col)
                
                # Train model
                metrics = trainer.train(X_train, y_train, X_val, y_val)
                val_auc = metrics.get('val_auc', 0.0)
                
                logger.info(f"Kết quả {stream_name}: AUC = {val_auc:.4f} (Warm Start: {warm_start_active})")
                
                # Ghi nhận kết quả
                results[stream_name] = {
                    "auc": val_auc,
                    "log_loss": metrics.get('val_log_loss', 0.0),
                    "warm_start": warm_start_active
                }
                
                # Thử Promote lên Production nếu AUC đạt chuẩn
                if hasattr(trainer, "promote_if_qualified"):
                    trainer.promote_if_qualified(val_auc)
                
            except Exception as e:
                logger.error(f"❌ Lỗi khi test nhánh {stream_name}: {e}", exc_info=True)
                results[stream_name] = {"error": str(e), "warm_start": False}
                
        self._generate_report(results)
        return results
        
    def _generate_report(self, results: Dict[str, dict], report_path: str = "docs/reports/backtest_mlops_v2.md"):
        """Sinh báo cáo tổng hợp Markdown"""
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        
        lines = [
            "# Báo cáo Backtest MLOps v2.0",
            "*(Phân chia dữ liệu: Random Block Subsampling)*",
            "",
            "| Nhánh (Stream) | Đánh giá AUC (Holdout) | Log Loss | Warm Start | Trạng thái Promote |",
            "|----------------|------------------------|----------|------------|-------------------|"
        ]
        
        from src.mlops.model_registry import MIN_AUC_TO_PROMOTE
        
        for stream, r in results.items():
            if "error" in r:
                lines.append(f"| {stream} | LỖI | LỖI | N/A | LỖI ({r['error']}) |")
                continue
                
            auc = r.get('auc', 0.0)
            loss = r.get('log_loss', 0.0)
            warm = "✅ Có" if r.get('warm_start') else "🌱 Không"
            promoted = "✅ PASSED" if auc >= MIN_AUC_TO_PROMOTE else "❌ REJECTED"
            lines.append(f"| {stream.upper()} | {auc:.4f} | {loss:.4f} | {warm} | {promoted} |")
            
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
            
        logger.info(f"📝 Đã xuất báo cáo Backtest ra: {report_path}")

if __name__ == "__main__":
    runner = BacktestRunner()
    runner.run_full_backtest()
