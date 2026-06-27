import logging
import pandas as pd
from typing import Dict
from src.data.partition_loader import PartitionGuardedLoader
from src.data.feature_cache import FeatureCacheManager
from src.strategy.trainers.trainer_match2 import Match2Trainer
from src.strategy.trainers.trainer_match3 import Match3Trainer
from src.strategy.trainers.trainer_top2 import Top2Trainer
from src.strategy.trainers.trainer_top3 import Top3Trainer
from src.strategy.trainers.trainer_combo2 import Combo2Trainer
from src.strategy.trainers.trainer_combo3 import Combo3Trainer

logger = logging.getLogger(__name__)

class BacktestRunner:
    """
    Trình mô phỏng đánh giá sức mạnh của 6 Base Models (Level 0) sử dụng kỹ thuật OOF (Out-Of-Fold) 
    dựa trên 120 Random Blocks Partition.
    Ngăn chặn tuyệt đối hiện tượng Data Leakage.
    """
    def __init__(self, start_date: str = "2014-01-01"):
        self.start_date = start_date
        self.cache_mgr = FeatureCacheManager()
        self.loader = PartitionGuardedLoader()
        
        self.trainers = {}
        for module in ["m1", "m2", "m3"]:
            self.trainers[f"{module}_match2"] = Match2Trainer(module_name=module)
            # self.trainers[f"{module}_match3"] = Match3Trainer(module_name=module)
            self.trainers[f"{module}_top2"] = Top2Trainer(module_name=module)
            # self.trainers[f"{module}_top3"] = Top3Trainer(module_name=module)
            # self.trainers[f"{module}_combo2"] = Combo2Trainer(module_name=module)
            # self.trainers[f"{module}_combo3"] = Combo3Trainer(module_name=module)
        
    def run_full_backtest(self) -> Dict[str, dict]:
        """
        Thực thi Backtest.
        Lưu ý: Để test nhanh, ta chia tập dữ liệu thành Train_Pool và Holdout_Live dựa trên Manifest.
        """
        logger.info("⚙️ Bắt đầu Full Backtest MLOps v2.0...")
        
        # 1. Load Data
        df = self.cache_mgr.get_or_build(start_date=self.start_date, mode="train")
        
        # 2. Áp dụng Tường lửa Random Block (Chia đôi 50/50 Train và Holdout ngẫu nhiên trên 10 năm)
        df_train = self.loader.filter_train_data(df)
        df_holdout = self.loader.filter_holdout_data(df)
        
        logger.info(f"📊 Kích thước Train: {len(df_train)} rows | Holdout: {len(df_holdout)} rows")
        
        results = {}
        
        # 3. Huấn luyện và Test độc lập từng luồng
        for stream_name, trainer in self.trainers.items():
            logger.info(f"--- Đang test nhánh: {stream_name.upper()} ---")
            
            try:
                # Prepare data
                target_col = trainer.prepare_data.__defaults__[0] # Hacky way to get default target_col
                X_train, y_train = trainer.prepare_data(df_train, target_col)
                X_val, y_val = trainer.prepare_data(df_holdout, target_col)
                
                # Train model
                metrics = trainer.train(X_train, y_train, X_val, y_val)
                val_auc = metrics['val_auc']
                
                logger.info(f"Kết quả {stream_name}: AUC = {val_auc:.4f}")
                
                # Ghi nhận kết quả
                results[stream_name] = {
                    "auc": val_auc,
                    "log_loss": metrics['val_log_loss']
                }
                
                # Thử Promote lên Production nếu AUC đạt chuẩn
                trainer.promote_if_qualified(val_auc)
                
            except Exception as e:
                logger.error(f"❌ Lỗi khi test nhánh {stream_name}: {e}")
                results[stream_name] = {"error": str(e)}
                
        self._generate_report(results)
        return results
        
    def _generate_report(self, results: Dict[str, dict]):
        """Sinh báo cáo tổng hợp Markdown"""
        report_path = "docs/reports/backtest_mlops_v2.md"
        
        lines = [
            "# Báo cáo Backtest MLOps v2.0",
            "*(Phân chia dữ liệu: Random Block Subsampling)*",
            "",
            "| Nhánh (Stream) | Đánh giá AUC (Holdout) | Log Loss | Trạng thái Promote |",
            "|----------------|------------------------|----------|-------------------|"
        ]
        
        from src.mlops.model_registry import MIN_AUC_TO_PROMOTE
        
        for stream, r in results.items():
            if "error" in r:
                lines.append(f"| {stream} | LỖI | LỖI | LỖI ({r['error']}) |")
                continue
                
            auc = r['auc']
            loss = r['log_loss']
            promoted = "✅ PASSED" if auc >= MIN_AUC_TO_PROMOTE else "❌ REJECTED"
            lines.append(f"| {stream.upper()} | {auc:.4f} | {loss:.4f} | {promoted} |")
            
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
            
        logger.info(f"📝 Đã xuất báo cáo Backtest ra: {report_path}")

if __name__ == "__main__":
    runner = BacktestRunner()
    runner.run_full_backtest()
