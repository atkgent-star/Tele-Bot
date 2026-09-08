import pandas as pd
import numpy as np
from typing import Generator, Tuple
import logging

logger = logging.getLogger(__name__)

class PurgedTimeSeriesSplit:
    """
    Công cụ Purged Walk-Forward Block Split.
    Thay thế cho thuật toán Random Split cũ gây rò rỉ dữ liệu (Look-ahead bias).
    Đảm bảo:
    1. Tập Train luôn nằm TRƯỚC tập Test về mặt thời gian.
    2. Có một khoảng Purge (Xóa bỏ) giữa Train và Test để ngắt quãng hoàn toàn các Feature có tính chất Rolling (VD: M2_Hit_Rate_3D, Trending_3D).
    """
    def __init__(self, n_splits: int = 5, purge_days: int = 7, min_train_days: int = 180):
        self.n_splits = n_splits
        self.purge_days = purge_days
        self.min_train_days = min_train_days

    def split(self, df: pd.DataFrame, date_col: str = 'date') -> Generator[Tuple[np.ndarray, np.ndarray], None, None]:
        """
        Sinh ra các index cho Train và Test.
        """
        if date_col not in df.columns:
            raise ValueError(f"Không tìm thấy cột thời gian '{date_col}' trong DataFrame.")

        # Lấy danh sách các ngày duy nhất và sắp xếp
        unique_dates = np.sort(df[date_col].unique())
        total_days = len(unique_dates)

        if total_days < self.min_train_days + self.n_splits * self.purge_days:
            raise ValueError("Dữ liệu quá ngắn để thực hiện Time-Series Split.")

        # Kích thước của mỗi khối Test
        test_size = (total_days - self.min_train_days) // self.n_splits

        for i in range(self.n_splits):
            # Tính toán chỉ mục (index) của ngày
            train_end_idx = self.min_train_days + i * test_size
            test_start_idx = train_end_idx + self.purge_days
            test_end_idx = test_start_idx + test_size

            # Chống tràn mảng cho vòng lặp cuối cùng
            if i == self.n_splits - 1:
                test_end_idx = total_days

            if test_start_idx >= total_days:
                break

            train_dates = unique_dates[:train_end_idx]
            test_dates = unique_dates[test_start_idx:test_end_idx]

            # Chuyển đổi ngày thành index của DataFrame
            train_indices = np.where(df[date_col].isin(train_dates))[0]
            test_indices = np.where(df[date_col].isin(test_dates))[0]

            yield train_indices, test_indices

if __name__ == "__main__":
    # Test thử thuật toán
    print("Test Purged Time-Series Split:")
    dates = pd.date_range(start="2020-01-01", periods=1000).strftime("%Y-%m-%d")
    df_mock = pd.DataFrame({'date': dates, 'value': range(1000)})
    
    splitter = PurgedTimeSeriesSplit(n_splits=5, purge_days=7, min_train_days=180)
    for i, (train_idx, test_idx) in enumerate(splitter.split(df_mock)):
        train_start, train_end = df_mock.iloc[train_idx[0]]['date'], df_mock.iloc[train_idx[-1]]['date']
        test_start, test_end = df_mock.iloc[test_idx[0]]['date'], df_mock.iloc[test_idx[-1]]['date']
        print(f"Split {i+1}: Train [{train_start} -> {train_end}] | Purge 7 days | Test [{test_start} -> {test_end}]")
