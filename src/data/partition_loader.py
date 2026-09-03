import json
import logging
import random
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Set, Tuple

logger = logging.getLogger(__name__)

MANIFEST_PATH = Path("src/data/partition_manifest.json")
AUDIT_LOG_PATH = Path("logs/partition_audit.log")
CPCV_SPLIT_SEED = 4208


class PartitionViolationError(Exception):
    """Ngoại lệ ném ra khi phát hiện vi phạm rò rỉ dữ liệu phân vùng."""
    pass


class PartitionGuardedLoader:
    """
    DataLoader chống Data Leakage chuẩn CPCV 10 năm (Sprint 48 Architecture).
    Bảo vệ tập Holdout và Vault Holdout (180 ngày gần nhất) không bị rò rỉ vào luồng huấn luyện.
    """
    def __init__(self, manifest_path: Path = MANIFEST_PATH):
        if not manifest_path.exists():
            raise FileNotFoundError(
                f"Không tìm thấy {manifest_path}. Vui lòng chạy PartitionGuardedLoader.generate_manifest() trước."
            )
        
        with open(manifest_path, 'r', encoding='utf-8') as f:
            self.manifest = json.load(f)
            
        self.holdout_blocks: Set[str] = set(self.manifest.get("holdout_blocks", []))
        self.vault_blocks: Set[str] = set(self.manifest.get("vault_holdout_blocks", []))
        self.train_blocks: Set[str] = set(self.manifest.get("train_blocks", []))
        self.blocks_definition: Dict[str, dict] = self.manifest.get("blocks_definition", {})
        self._ml_mode: bool = True  # Mặc định: Bật chế độ ML (Khóa tập Holdout & Vault)
        
        # Đảm bảo thư mục logs tồn tại
        AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    def is_date_in_vault(self, date_str: str) -> bool:
        """Kiểm tra xem 1 ngày cụ thể có nằm trong tập Vault Holdout (180 ngày gần nhất) không."""
        target_date = datetime.strptime(str(date_str).split()[0], "%Y-%m-%d").date()
        for b_id in self.vault_blocks:
            b_info = self.blocks_definition.get(b_id)
            if b_info:
                start = datetime.strptime(b_info["start"], "%Y-%m-%d").date()
                end = datetime.strptime(b_info["end"], "%Y-%m-%d").date()
                if start <= target_date <= end:
                    return True
        return False

    def is_date_in_holdout(self, date_str: str) -> bool:
        """Kiểm tra xem 1 ngày cụ thể có nằm trong bất kỳ Holdout Block nào (kể cả Vault) không."""
        target_date = datetime.strptime(str(date_str).split()[0], "%Y-%m-%d").date()
        
        # Check active holdout blocks
        for b_id in (self.holdout_blocks | self.vault_blocks):
            b_info = self.blocks_definition.get(b_id)
            if b_info:
                start = datetime.strptime(b_info["start"], "%Y-%m-%d").date()
                end = datetime.strptime(b_info["end"], "%Y-%m-%d").date()
                if start <= target_date <= end:
                    return True
        return False

    def is_date_in_train(self, date_str: str) -> bool:
        """Kiểm tra xem 1 ngày cụ thể có nằm trong tập Train Blocks không."""
        target_date = datetime.strptime(str(date_str).split()[0], "%Y-%m-%d").date()
        for b_id in self.train_blocks:
            b_info = self.blocks_definition.get(b_id)
            if b_info:
                start = datetime.strptime(b_info["start"], "%Y-%m-%d").date()
                end = datetime.strptime(b_info["end"], "%Y-%m-%d").date()
                if start <= target_date <= end:
                    return True
        return False

    def get_active_blocks(self) -> Dict[str, dict]:
        """Lấy danh sách các blocks thuộc Active Pool (không bao gồm Vault)."""
        return {b_id: info for b_id, info in self.blocks_definition.items() if b_id not in self.vault_blocks}

    def get_vault_blocks(self) -> Dict[str, dict]:
        """Lấy danh sách các blocks thuộc Vault Holdout."""
        return {b_id: info for b_id, info in self.blocks_definition.items() if b_id in self.vault_blocks}

    def validate_dataframe(self, df: pd.DataFrame, date_col: str = 'date'):
        """Kiểm tra toàn bộ DataFrame xem có chứa ngày thuộc tập Holdout/Vault không."""
        if not self._ml_mode:
            return  # Đã unlock, cho phép qua
            
        dates = df[date_col].unique()
        for date_str in dates:
            if self.is_date_in_holdout(str(date_str)):
                raise PartitionViolationError(
                    f"⛔ BLOCKED: Phát hiện Data Leakage! Ngày {date_str} thuộc tập Holdout/Vault đang bị rò rỉ vào luồng ML.\n"
                    f"Nếu bạn đang chạy Backtest thực tế, hãy gọi loader.unlock_for_live_evaluation() trước."
                )

    def filter_train_data(self, df: pd.DataFrame, date_col: str = 'date') -> pd.DataFrame:
        """Chỉ lọc và trả về data thuộc tập Train Pool (không dính Holdout và Vault)."""
        unique_dates = df[date_col].unique()
        valid_dates = {d for d in unique_dates if not self.is_date_in_holdout(str(d))}
        return df[df[date_col].isin(valid_dates)].copy()

    def filter_holdout_data(self, df: pd.DataFrame, date_col: str = 'date') -> pd.DataFrame:
        """Chỉ lọc và trả về data thuộc tập Holdout_Live (Active Holdout, không tính Vault)."""
        self.unlock_for_live_evaluation("Evaluating Holdout metrics via backtest_runner")
        unique_dates = df[date_col].unique()
        valid_dates = {d for d in unique_dates if self.is_date_in_holdout(str(d)) and not self.is_date_in_vault(str(d))}
        return df[df[date_col].isin(valid_dates)].copy()

    def filter_vault_data(self, df: pd.DataFrame, date_col: str = 'date') -> pd.DataFrame:
        """Chỉ lọc và trả về data thuộc tập The Vault Holdout (120 ngày gần nhất)."""
        self.unlock_for_live_evaluation("Evaluating Vault Tier-2 metrics via Two-Tier Outer Gate")
        unique_dates = df[date_col].unique()
        valid_dates = {d for d in unique_dates if self.is_date_in_vault(str(d))}
        return df[df[date_col].isin(valid_dates)].copy()


    def unlock_for_live_evaluation(self, reason: str):
        """
        Mở khóa tập Holdout để chạy Backtest thực tế.
        Hành động này bắt buộc phải có lý do (reason) và sẽ bị ghi log.
        """
        self._ml_mode = False
        self._log_audit(f"PARTITION UNLOCKED: {reason}")

    def _log_audit(self, message: str):
        with open(AUDIT_LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(f"{datetime.now().isoformat()} | {message}\n")

    @staticmethod
    def generate_manifest(
        start_date: str = "2016-06-01",
        end_date: str = "2026-08-15",
        block_size_days: int = 30,
        vault_days: int = 120,
        purge_days: int = 7,
        group_size_blocks: int = 10,
        random_seed: int = CPCV_SPLIT_SEED,
        output_path: Path = MANIFEST_PATH
    ) -> dict:
        """
        Băm toàn bộ 10.2 năm thành các Block (30 ngày/block).
        - 120 ngày gần nhất: Gán nhãn vault_holdout_blocks (Outer Gate Tier-2).
        - Toàn bộ các block còn lại (Active Pool): Chia 50% Train / 50% Holdout rải đều.
        Lưu cấu hình vào partition_manifest.json.
        """
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d")
        vault_start = end - timedelta(days=vault_days - 1)
        active_end = vault_start - timedelta(days=1)
        
        blocks = {}
        block_idx = 0
        active_blocks = []
        vault_blocks = []
        
        # 1. Sinh các block thuộc Active Pool
        current = start
        while current <= active_end:
            b_end = current + timedelta(days=block_size_days - 1)
            if b_end > active_end:
                b_end = active_end
            b_id = str(block_idx)
            blocks[b_id] = {
                "start": current.strftime("%Y-%m-%d"),
                "end": b_end.strftime("%Y-%m-%d"),
                "is_vault": False
            }
            active_blocks.append(b_id)
            current = b_end + timedelta(days=1)
            block_idx += 1
            
        # 2. Sinh các block thuộc The Vault Holdout (chính xác 180 ngày)
        current = vault_start
        while current <= end:
            b_end = current + timedelta(days=block_size_days - 1)
            if b_end > end:
                b_end = end
            b_id = str(block_idx)
            blocks[b_id] = {
                "start": current.strftime("%Y-%m-%d"),
                "end": b_end.strftime("%Y-%m-%d"),
                "is_vault": True
            }
            vault_blocks.append(b_id)
            current = b_end + timedelta(days=1)
            block_idx += 1
            
        # Chia 50/50 ngẫu nhiên các active blocks
        rng = random.Random(random_seed)
        shuffled_active = list(active_blocks)
        rng.shuffle(shuffled_active)
        
        split_point = len(shuffled_active) // 2
        train_blocks = sorted(shuffled_active[:split_point], key=int)
        holdout_blocks = sorted(shuffled_active[split_point:], key=int)
        
        manifest = {
            "metadata": {
                "created_at": datetime.now().isoformat(),
                "time_range": f"{start_date} to {end_date}",
                "block_size_days": block_size_days,
                "vault_days": vault_days,
                "purge_days": purge_days,
                "group_size_blocks": group_size_blocks,
                "total_blocks": len(blocks),
                "active_blocks_count": len(active_blocks),
                "vault_blocks_count": len(vault_blocks),
                "train_blocks_count": len(train_blocks),
                "holdout_blocks_count": len(holdout_blocks),
                "random_seed": random_seed,
                "locked": True,
                "lock_reason": "Sprint 48 - 10-Year CPCV Partition Manifest with 180-day Vault Holdout."
            },
            "train_blocks": train_blocks,
            "holdout_blocks": holdout_blocks,
            "vault_holdout_blocks": sorted(vault_blocks, key=int),
            "blocks_definition": blocks
        }
        
        # Ghi ra file
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        logger.info(f"[PARTITION] Manifest generated: {len(blocks)} blocks → {output_path}")
        
        return manifest



def get_vault_cutoff_date(manifest_path: str = "src/data/partition_manifest.json") -> str:
    """
    Single-Source-of-Truth cho Vault cutoff date (Sprint 53 - Task S53-6).
    Luon doc tu partition_manifest.json -- khong tinh lai bang cong thuc rieng.
    """
    p = Path(manifest_path)
    if not p.exists():
        alt_p = Path(__file__).parent / "partition_manifest.json"
        if alt_p.exists():
            p = alt_p
        else:
            raise FileNotFoundError(f"Không tìm thấy manifest tại {manifest_path} hoặc {alt_p}")
            
    with open(p, "r", encoding="utf-8") as f:
        manifest = json.load(f)
        
    vault_blocks = manifest.get("vault_holdout_blocks", [])
    if not vault_blocks:
        vault_blocks = manifest.get("vault_blocks", [])
        
    blocks_def = manifest.get("blocks_definition", {})
    if vault_blocks and str(vault_blocks[0]) in blocks_def:
        return blocks_def[str(vault_blocks[0])]["start"]
        
    if "vault_start_date" in manifest:
        return manifest["vault_start_date"]
        
    raise ValueError("Không thể xác định vault_cutoff_date từ partition_manifest.json.")


if __name__ == "__main__":
    PartitionGuardedLoader.generate_manifest()

