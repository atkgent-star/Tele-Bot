import os
import json
import numpy as np
import pandas as pd
from typing import List, Tuple
import logging
from itertools import combinations
from src.strategy.feature_engineer import FeatureEngineer
logger = logging.getLogger("combo_feature_engineer")
logger.setLevel(logging.INFO)

class ComboFeatureEngineer:
    def __init__(self, region: str = "MB"):
        self.region = region
        self.cache_dir = "cache/combo_scores"
        os.makedirs(self.cache_dir, exist_ok=True)
        self.fe = FeatureEngineer()
        
    def _load_base_scores(self) -> pd.DataFrame:
        score_path = os.path.join(self.cache_dir, "scores_history.parquet")
        if not os.path.exists(score_path):
            logger.error("Chưa có scores_history.parquet. Hãy chạy ComboScoreExporter trước.")
            return pd.DataFrame()
        return pd.read_parquet(score_path)
        
    def _load_draw_history(self) -> pd.DataFrame:
        print("      -> [DEBUG CB2] _load_draw_history: Calculating start_date...")
        # Tái cấu trúc draw dictionary thành ma trận [date x 100] (1 nếu có nổ, 0 nếu ko)
        import datetime
        start_date = (datetime.date.today() - datetime.timedelta(days=90)).isoformat()
        
        print("      -> [DEBUG CB2] _load_draw_history: Calling build_dataset(mode='all')...")
        df_full = self.fe.build_dataset(region_code=self.region, start_date=start_date, use_cache=False, mode="all")
        print("      -> [DEBUG CB2] _load_draw_history: DONE build_dataset(mode='all')")
        
        # df_full có cột 'date', 'number', 'match_2_hits'
        if df_full.empty:
            return pd.DataFrame()
            
        print("      -> [DEBUG CB2] _load_draw_history: Pivoting dataframe...")
        # Pivot: index=date, columns=number, values=match_2_hits > 0
        hit_df = df_full.pivot_table(index="date", columns="number", values="match_2_hits", aggfunc="sum").fillna(0)
        hit_df = (hit_df > 0).astype(int)
        print("      -> [DEBUG CB2] _load_draw_history: DONE Pivoting!")
        return hit_df
        
    def _compute_rolling_co_occur(self, hit_df: pd.DataFrame, num_a: int, num_b: int, window: int) -> pd.Series:
        """Tính số lần 2 số cùng nổ trong window N ngày trước đó (không tính ngày hiện tại)."""
        co_hit = hit_df[num_a] & hit_df[num_b]
        # Shift(1) để không bị leakage (không lấy tương lai/hiện tại)
        return co_hit.shift(1).rolling(window=window, min_periods=1).sum().fillna(0)
        
    def build_cb2_dataset(self, module_name: str = None, max_pairs_per_day: int = 500) -> pd.DataFrame:
        logger.info("Đang xây dựng dataset CB2...")
        
        scores_df = self._load_base_scores()
        hit_df = self._load_draw_history()
        
        if scores_df.empty or hit_df.empty:
            return pd.DataFrame()
            
        dates = sorted(scores_df["date"].unique())
        score_cols = [c for c in scores_df.columns if c.startswith("score_")]
        
        if module_name:
            score_cols = [c for c in score_cols if c.startswith(f"score_{module_name}_")]
            logger.info(f"Filtered {len(score_cols)} score columns for module {module_name}")
        
        if not score_cols:
            logger.error("❌ scores_df không có cột score_* nào! Vui lòng chạy lại ComboScoreExporter để tạo dữ liệu chuẩn.")
            return pd.DataFrame()
            
        # Tính mean L1 cho toàn bộ dataframe một lần duy nhất để tối ưu tốc độ
        scores_df["mean_L1"] = scores_df[score_cols].mean(axis=1)
        
        # Giữ lại top 35 số mạnh nhất mỗi ngày
        top_scores = scores_df.sort_values(["date", "mean_L1"], ascending=[True, False]).groupby("date").head(35)
        
        # CHỈ giữ lại các cột cần thiết trước khi merge để tránh MemoryError (giảm hàng chục GB RAM)
        top_scores = top_scores[["date", "number", "mean_L1"]].copy()
        top_scores["date"] = top_scores["date"].astype(str)
        top_scores["number"] = top_scores["number"].astype(int)
        top_scores["mean_L1"] = top_scores["mean_L1"].astype('float64')
        
        # Self-join để tạo ra mọi cặp có thể trong ngày
        pairs_df = pd.merge(top_scores, top_scores, on="date", suffixes=("_a", "_b"))
        
        # Lọc ra các cặp unique (num_a < num_b) (tương đương combinations(2))
        pairs_df = pairs_df[pairs_df["number_a"] < pairs_df["number_b"]].copy()
        
        # Đổi tên cột cho chuẩn
        pairs_df = pairs_df.rename(columns={"number_a": "num_a", "number_b": "num_b"})
        
        # Tính các feature pair
        pairs_df["mean_score_a"] = pairs_df["mean_L1_a"]
        pairs_df["mean_score_b"] = pairs_df["mean_L1_b"]
        pairs_df["mean_pair"] = (pairs_df["mean_score_a"] + pairs_df["mean_score_b"]) / 2.0
        pairs_df["min_pair"] = np.minimum(pairs_df["mean_score_a"], pairs_df["mean_score_b"])
        pairs_df["max_pair"] = np.maximum(pairs_df["mean_score_a"], pairs_df["mean_score_b"])
        
        # Ghép nhãn cb2_won (nếu cả 2 số đều nổ = 1)
        # Chuyển hit_df từ dạng pivot sang dạng melt để join
        hit_melt = hit_df.reset_index().melt(id_vars=["date"], var_name="number", value_name="hit")
        hit_melt["number"] = hit_melt["number"].astype(int)
        
        # [CRITICAL FIX] Ép kiểu date sang object (native Python) trên cả 2 DF để tránh PyArrow C++ Segfault!
        pairs_df["date"] = pairs_df["date"].astype("object")
        hit_melt["date"] = hit_melt["date"].astype("object")
        
        pairs_df = pairs_df.merge(hit_melt, left_on=["date", "num_a"], right_on=["date", "number"], how="left")
        pairs_df = pairs_df.rename(columns={"hit": "hit_a"}).drop(columns=["number"])
        
        pairs_df = pairs_df.merge(hit_melt, left_on=["date", "num_b"], right_on=["date", "number"], how="left")
        pairs_df = pairs_df.rename(columns={"hit": "hit_b"}).drop(columns=["number"])
        
        pairs_df["cb2_won"] = ((pairs_df["hit_a"] == 1) & (pairs_df["hit_b"] == 1)).astype(int)
        
        # Chọn ra các cột cần thiết (bỏ bớt các cột L1 thô nếu không cần thiết, hoặc giữ lại tùy model)
        keep_cols = ["date", "num_a", "num_b", "cb2_won", "mean_score_a", "mean_score_b", "mean_pair", "min_pair", "max_pair"]
        cb2_df = pairs_df[keep_cols].copy()
        
        # Group cb2_df theo từng cặp để map giá trị rolling sum (Tránh OOM do Merge)
        co_occur_col = pd.Series(0.0, index=cb2_df.index)
        grouped_pairs = cb2_df.groupby(["num_a", "num_b"])
        
        for (a, b), group_idx in grouped_pairs.groups.items():
            # Tính rolling sum cho toàn bộ lịch sử của cặp này (Rất nhanh trên 1 series)
            co_hit = (hit_df[a] & hit_df[b]).shift(1).rolling(window=30, min_periods=1).sum().fillna(0)
            
            # Map trực tiếp vào các hàng của cặp này trong dataset (dùng reindex để tránh KeyError khi date ngoài window)
            dates = cb2_df.loc[group_idx, "date"]
            co_occur_col.loc[group_idx] = co_hit.reindex(dates).fillna(0).values
            
        cb2_df["co_occur_30d"] = co_occur_col
        
        # Các feature logic khác
        cb2_df["sum_mod_10"] = (cb2_df["num_a"] + cb2_df["num_b"]) % 10
        cb2_df["is_double_head"] = (cb2_df["num_a"] // 10 == cb2_df["num_b"] // 10).astype(int)
        
        suffix = f"_{module_name}" if module_name else ""
        out_path = os.path.join(self.cache_dir, f"cb2_dataset{suffix}.parquet")
        
        # Sử dụng fastparquet để tránh lỗi pyarrow backend
        cb2_df.to_parquet(out_path, index=False, engine="fastparquet")
        
        logger.info(f"Hoàn tất CB2 dataset: {out_path}")
        return cb2_df

if __name__ == "__main__":
    cfe = ComboFeatureEngineer()
    cfe.build_cb2_dataset()
