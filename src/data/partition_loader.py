import json
import random
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path

MANIFEST_PATH = Path("src/data/partition_manifest.json")
AUDIT_LOG_PATH = Path("logs/partition_audit.log")

class PartitionViolationError(Exception):
    pass

class PartitionGuardedLoader:
    """
    DataLoader chống Data Leakage.
    Bất kỳ code ML nào cố load data thuộc tập Holdout (khi chưa unlock) sẽ bị ném lỗi.
    """
    def __init__(self, manifest_path: Path = MANIFEST_PATH):
        if not manifest_path.exists():
            raise FileNotFoundError(f"Không tìm thấy {manifest_path}. Vui lòng chạy PartitionGuardedLoader.generate_manifest() trước.")
        
        with open(manifest_path, 'r', encoding='utf-8') as f:
            self.manifest = json.load(f)
            
        self.holdout_blocks = set(self.manifest["holdout_blocks"])
        self._ml_mode = True  # Mặc định: Bật chế độ ML (Khóa tập Holdout)
        
        # Đảm bảo thư mục logs tồn tại
        AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    def is_date_in_holdout(self, date_str: str) -> bool:
        """Kiểm tra xem 1 ngày cụ thể có nằm trong bất kỳ Holdout Block nào không"""
        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        
        for block_idx_str, block_info in self.manifest["blocks_definition"].items():
            if block_idx_str in self.holdout_blocks:
                start = datetime.strptime(block_info["start"], "%Y-%m-%d").date()
                end = datetime.strptime(block_info["end"], "%Y-%m-%d").date()
                if start <= target_date <= end:
                    return True
        return False

    def validate_dataframe(self, df: pd.DataFrame, date_col: str = 'date'):
        """Kiểm tra toàn bộ DataFrame xem có chứa ngày thuộc tập Holdout không"""
        if not self._ml_mode:
            return # Đã unlock, cho phép qua
            
        dates = df[date_col].unique()
        for date_str in dates:
            if self.is_date_in_holdout(str(date_str)):
                raise PartitionViolationError(
                    f"⛔ BLOCKED: Phát hiện Data Leakage! Ngày {date_str} thuộc tập Holdout đang bị rò rỉ vào luồng ML.\n"
                    f"Nếu bạn đang chạy Backtest thực tế, hãy gọi loader.unlock_for_live_evaluation() trước."
                )

    def filter_train_data(self, df: pd.DataFrame, date_col: str = 'date') -> pd.DataFrame:
        """Chỉ lọc và trả về data thuộc tập Train Pool"""
        valid_dates = [d for d in df[date_col] if not self.is_date_in_holdout(str(d))]
        return df[df[date_col].isin(valid_dates)].copy()

    def filter_holdout_data(self, df: pd.DataFrame, date_col: str = 'date') -> pd.DataFrame:
        """Chỉ lọc và trả về data thuộc tập Holdout_Live"""
        self.unlock_for_live_evaluation("Evaluating Holdout metrics via backtest_runner")
        valid_dates = [d for d in df[date_col] if self.is_date_in_holdout(str(d))]
        return df[df[date_col].isin(valid_dates)].copy()

    def unlock_for_live_evaluation(self, reason: str):
        """
        Mở khóa tập Holdout để chạy Backtest thực tế.
        Hành động này bắt buộc phải có lý do (reason) và sẽ bị ghi log.
        """
        self._ml_mode = False
        self._log_audit(f"PARTITION UNLOCKED: {reason}")
        print(f"[UNLOCKED] Da mo khoa tap Holdout_Live. Ly do: {reason}")

    def _log_audit(self, message: str):
        with open(AUDIT_LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(f"{datetime.now().isoformat()} | {message}\n")

    @staticmethod
    def generate_manifest(start_date: str = "2014-01-01", end_date: str = "2024-01-01", block_size_days: int = 30, random_seed: int = 42):
        """
        Băm toàn bộ 10 năm thành các Block (vd: 30 ngày/block).
        Bốc ngẫu nhiên 50% số Block cho Train Pool, 50% cho Holdout Live.
        Lưu cấu hình vào partition_manifest.json.
        """
        print(f"Dang sinh Random Block Partition tu {start_date} den {end_date}...")
        random.seed(random_seed)
        
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d")
        
        current = start
        blocks = {}
        block_idx = 0
        
        while current <= end:
            block_end = current + timedelta(days=block_size_days - 1)
            if block_end > end:
                block_end = end
                
            blocks[str(block_idx)] = {
                "start": current.strftime("%Y-%m-%d"),
                "end": block_end.strftime("%Y-%m-%d")
            }
            current = block_end + timedelta(days=1)
            block_idx += 1
            
        all_block_ids = list(blocks.keys())
        random.shuffle(all_block_ids)
        
        split_point = len(all_block_ids) // 2
        train_blocks = all_block_ids[:split_point]
        holdout_blocks = all_block_ids[split_point:]
        
        manifest = {
            "metadata": {
                "created_at": datetime.now().isoformat(),
                "time_range": f"{start_date} to {end_date}",
                "block_size_days": block_size_days,
                "total_blocks": len(blocks),
                "train_blocks_count": len(train_blocks),
                "holdout_blocks_count": len(holdout_blocks),
                "random_seed": random_seed,
                "locked": True,
                "lock_reason": "Sprint 19 - Holdout partition sealed before any ML training."
            },
            "train_blocks": sorted(train_blocks, key=int),
            "holdout_blocks": sorted(holdout_blocks, key=int),
            "blocks_definition": blocks
        }
        
        with open(MANIFEST_PATH, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=4)
            
        print(f"Da luu Partition Manifest vao {MANIFEST_PATH}")
        print(f"Tong so blocks: {len(blocks)} | Train: {len(train_blocks)} blocks | Holdout: {len(holdout_blocks)} blocks.")

if __name__ == "__main__":
    # Chạy lần đầu để khởi tạo ổ khóa
    PartitionGuardedLoader.generate_manifest()
