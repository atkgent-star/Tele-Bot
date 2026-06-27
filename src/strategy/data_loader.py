import pandas as pd
import logging

logger = logging.getLogger(__name__)

class PartitionGuardedLoader:
    """
    Rào chắn Dữ liệu (Zero-Leakage Data Loader).
    Đảm bảo ML Models (M1-M3) KHÔNG THỂ đọc dữ liệu thuộc tập Holdout.
    Chỉ trả về tập Train và Validation.
    Tập Holdout (15% cuối) bị cắt hoàn toàn, chỉ dùng cho quá trình Validation thực tế (Swarm Tournament).
    """
    
    def __init__(self, df_raw: pd.DataFrame):
        """
        Nhận vào DataFrame tổng thể (sau khi FeatureEngineer đã chạy).
        """
        self.df = df_raw.sort_values('date').reset_index(drop=True)
        self.total_len = len(self.df)
        
        # Chia cắt cứng (Hard Partitions)
        # Train = 0 -> 70%
        # Val = 70% -> 85%
        # Holdout = 85% -> 100% (Bị khóa)
        
        self.s2 = int(self.total_len * 0.70)
        self.s3 = int(self.total_len * 0.85)

    def get_train_val_data(self) -> pd.DataFrame:
        """
        Dùng cho Trainer. Trả về 85% dữ liệu đầu (Train + Val).
        Tuyệt đối không rò rỉ 15% Holdout.
        """
        safe_df = self.df.iloc[:self.s3].copy()
        logger.info(f"[PartitionGuardedLoader] Đã cấp {len(safe_df)} dòng dữ liệu (Train + Val). Đã khóa {self.total_len - self.s3} dòng Holdout.")
        return safe_df

    def get_holdout_data(self) -> pd.DataFrame:
        """
        CHỈ DÙNG CHO HOLDOUT VALIDATOR / TOURNAMENT.
        Các hàm train model gọi hàm này sẽ bị nghiêm cấm.
        """
        logger.warning("[PartitionGuardedLoader] CẢNH BÁO: Đang truy xuất tập HOLDOUT. Tuyệt đối không dùng để train model!")
        return self.df.iloc[self.s3:].copy()
