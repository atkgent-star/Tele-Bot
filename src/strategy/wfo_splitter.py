from dataclasses import dataclass, field
from typing import Iterator, List
import pandas as pd
import numpy as np

@dataclass
class WFOFold:
    fold_id:     int
    train_start: str
    train_end:   str
    val_start:   str
    val_end:     str
    train_idx:   np.ndarray = field(repr=False)
    val_idx:     np.ndarray = field(repr=False)

    @property
    def n_train(self) -> int: return len(self.train_idx)

    @property
    def n_val(self) -> int:   return len(self.val_idx)


class WFOSplitter:
    """
    Expanding Window Walk-Forward Splitter.
    Là nguồn DUY NHẤT của mọi logic Data Split trong hệ thống.
    
    Quy tắc:
    - Train window: expanding (bắt đầu từ ngày đầu tiên)
    - Val window:   cố định, KHÔNG overlap giữa các fold
    - Purge gap:    gap_days (mặc định 16) giữa train_end và val_start (chống leakage)
    - Holdout gap:  gap_days (mặc định 16) ngày cuối dataset TUYỆT ĐỐI không được đụng vào
    """
    def __init__(
        self,
        n_folds:         int = 5,
        val_window_days: int = 365,
        gap_days:        int = 16,
        min_train_days:  int = 730,   # Tối thiểu 2 năm train
    ):
        self.n_folds         = n_folds
        self.val_window_days = val_window_days
        self.gap_days        = gap_days
        self.min_train_days  = min_train_days

    def split(self, df: pd.DataFrame) -> Iterator[WFOFold]:
        dates = pd.to_datetime(df['date'].values)
        min_d = dates.min()
        max_d = dates.max()

        # === HOLDOUT GUARD: Cấm tuyệt đối 16 ngày cuối ===
        cutoff = max_d - pd.Timedelta(days=self.gap_days)

        # Tính toán ngày sớm nhất mà một val_end có thể đạt được
        # để đảm bảo train_days >= min_train_days
        start_val_end = min_d + pd.Timedelta(days=self.min_train_days + self.gap_days + self.val_window_days)

        if self.n_folds > 1:
            total_valid_days = (cutoff - start_val_end).days
            if total_valid_days <= 0:
                step = 0
            else:
                step = total_valid_days // (self.n_folds - 1)
        else:
            step = 0

        fold_count = 0

        for i in range(self.n_folds):
            # Tính ngược từ cutoff để đảm bảo fold cuối luôn end tại cutoff
            val_end = cutoff - pd.Timedelta(days=step * (self.n_folds - 1 - i))
            
            val_start   = val_end - pd.Timedelta(days=self.val_window_days)
            train_end   = val_start - pd.Timedelta(days=self.gap_days)

            train_days = (train_end - min_d).days

            if train_days < self.min_train_days:
                continue
            if val_start >= val_end:
                continue

            train_idx = np.where((dates >= min_d)    & (dates < train_end))[0]
            val_idx   = np.where((dates >= val_start) & (dates <= val_end))[0]

            # Bỏ qua nếu dữ liệu quá ít do missing dates
            if len(train_idx) < 100 or len(val_idx) < 30:
                continue

            fold_count += 1
            yield WFOFold(
                fold_id     = fold_count,
                train_start = str(min_d.date()),
                train_end   = str(train_end.date()),
                val_start   = str(val_start.date()),
                val_end     = str(val_end.date()),
                train_idx   = train_idx,
                val_idx     = val_idx,
            )

    def validate_no_leakage(self, folds: List[WFOFold], df: pd.DataFrame) -> bool:
        """
        Assertion: Không có ngày nào xuất hiện trong cả train_idx và val_idx.
        Gọi sau khi generate folds để tự kiểm tra (Anti-leakage guard).
        """
        dates = pd.to_datetime(df['date'].values)
        for fold in folds:
            train_dates = set(dates[fold.train_idx].astype(str))
            val_dates   = set(dates[fold.val_idx].astype(str))
            overlap     = train_dates & val_dates
            if overlap:
                raise AssertionError(
                    f"DATA LEAKAGE at fold {fold.fold_id}: {len(overlap)} dates overlap! "
                    f"Sample: {list(overlap)[:3]}"
                )
        return True
