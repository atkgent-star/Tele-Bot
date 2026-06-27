import pandas as pd

class MatrixPartitionGuard:
    """
    Bảo vệ chống rò rỉ dữ liệu (Data Leakage Guard).
    Đảm bảo tất cả dữ liệu từ 2024-01-01 trở đi bị khóa lại trong các Phase 1->4 (Chỉ mở khóa ở Phase 5 Live Tournament).
    """
    HOLDOUT_START = "2024-01-01"
    
    def __init__(self):
        self._unlocked = False
        
    def load_training_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Lọc DataFrame để loại bỏ dữ liệu Out-of-Sample.
        Nếu truyền vào DataFrame có cột 'date', nó sẽ drop toàn bộ dữ liệu >= HOLDOUT_START.
        """
        if 'date' not in df.columns:
            raise ValueError("DataFrame must contain a 'date' column.")
            
        if not self._unlocked:
            # Đảm bảo cột date được so sánh chuẩn
            cutoff_date = pd.to_datetime(self.HOLDOUT_START)
            df_date = pd.to_datetime(df['date'])
            return df[df_date < cutoff_date].copy()
            
        return df.copy()
        
    def unlock_for_final(self):
        """
        CHỈ GỌI Ở PHASE 5: Mở khóa dữ liệu Holdout cho Live Tournament.
        """
        self._unlocked = True
