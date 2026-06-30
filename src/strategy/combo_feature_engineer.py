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
        # Tái cấu trúc draw dictionary thành ma trận [date x 100] (1 nếu có nổ, 0 nếu ko)
        df_full = self.fe.build_dataset(region_code=self.region, use_cache=True)
        # df_full có cột 'date', 'number', 'match_2_hits'
        if df_full.empty:
            return pd.DataFrame()
            
        pivot_df = df_full.pivot(index='date', columns='number', values='match_2_hits').fillna(0)
        # Chuyển hits thành binary (1 nếu nổ >= 1, 0 nếu xịt)
        hit_df = (pivot_df > 0).astype(int)
        return hit_df
        
    def _compute_rolling_co_occur(self, hit_df: pd.DataFrame, num_a: int, num_b: int, window: int) -> pd.Series:
        """Tính số lần 2 số cùng nổ trong window N ngày trước đó (không tính ngày hiện tại)."""
        co_hit = hit_df[num_a] & hit_df[num_b]
        # Shift(1) để không bị leakage (không lấy tương lai/hiện tại)
        return co_hit.shift(1).rolling(window=window, min_periods=1).sum().fillna(0)
        
    def build_cb2_dataset(self, max_pairs_per_day: int = 500) -> pd.DataFrame:
        """
        Xây dựng dataset cho Combo 2.
        Vì C(100, 2) = 4,950 cặp mỗi ngày là quá lớn, ta sẽ dùng "Guided Sampling":
        Chỉ lấy top K số có điểm trung bình cao nhất từ Layer 1, rồi ghép cặp.
        Hoặc ngẫu nhiên sample. Ở đây kết hợp cả hai.
        """
        logger.info("Đang xây dựng dataset CB2...")
        scores_df = self._load_base_scores()
        hit_df = self._load_draw_history()
        
        if scores_df.empty or hit_df.empty:
            return pd.DataFrame()
            
        dates = sorted(scores_df["date"].unique())
        score_cols = [c for c in scores_df.columns if c.startswith("score_")]
        
        if not score_cols:
            logger.error("❌ scores_df không có cột score_* nào! Vui lòng chạy lại ComboScoreExporter để tạo dữ liệu chuẩn.")
            return pd.DataFrame()
            
        all_rows = []
        
        # Guided sampling: ta chỉ ghép cặp từ top 40 số mạnh nhất mỗi ngày
        # C(40, 2) = 780 cặp.
        
        for d in dates:
            day_scores = scores_df[scores_df["date"] == d].copy()
            if day_scores.empty:
                continue
                
            day_scores["mean_L1"] = day_scores[score_cols].mean(axis=1)
            top_nums = day_scores.nlargest(35, "mean_L1")["number"].values
            pairs = list(combinations(top_nums, 2))
            
            day_hit = hit_df.loc[d] if d in hit_df.index else None
            if day_hit is None:
                continue
                
            # O(1) lookup
            day_scores_idx = day_scores.set_index("number")[score_cols]
            
            for num_a, num_b in pairs:
                row = {"date": d, "num_a": num_a, "num_b": num_b}
                row["cb2_won"] = int(day_hit[num_a] == 1 and day_hit[num_b] == 1)
                
                a_scores = day_scores_idx.loc[num_a].values
                b_scores = day_scores_idx.loc[num_b].values
                
                row["mean_score_a"] = np.mean(a_scores)
                row["mean_score_b"] = np.mean(b_scores)
                row["mean_pair"] = (row["mean_score_a"] + row["mean_score_b"]) / 2
                row["min_pair"] = min(row["mean_score_a"], row["mean_score_b"])
                row["max_pair"] = max(row["mean_score_a"], row["mean_score_b"])
                
                all_rows.append(row)
                
        cb2_df = pd.DataFrame(all_rows)
        
        # Merge rolling co-occurrence
        # Để nhanh hơn, ta có thể precompute 100x100 rolling sum, nhưng sẽ tốn RAM.
        # Ở đây ta sẽ tính theo demand hoặc precompute những cặp xuất hiện trong dataset.
        logger.info(f"Đã tạo CB2 dataset với {len(cb2_df)} rows. Bắt đầu tính co-occurrence...")
        
        # Tính rolling co-occur cho các cặp unique
        unique_pairs = cb2_df[["num_a", "num_b"]].drop_duplicates().values
        co_occur_30d_dict = {}
        
        # Precompute co-occurrence (có thể mất vài chục giây)
        for a, b in unique_pairs:
            co_occur_30d_dict[(a, b)] = self._compute_rolling_co_occur(hit_df, a, b, 30)
            
        def get_co_occur(row, dict_map, date_val):
            s = dict_map.get((row["num_a"], row["num_b"]))
            if s is not None and date_val in s.index:
                return s.loc[date_val]
            return 0.0
            
        cb2_df["co_occur_30d"] = cb2_df.apply(lambda r: get_co_occur(r, co_occur_30d_dict, r["date"]), axis=1)
        
        # Các feature logic khác
        cb2_df["sum_mod_10"] = (cb2_df["num_a"] + cb2_df["num_b"]) % 10
        cb2_df["is_double_head"] = (cb2_df["num_a"] // 10 == cb2_df["num_b"] // 10).astype(int)
        
        out_path = os.path.join(self.cache_dir, "cb2_dataset.parquet")
        cb2_df.to_parquet(out_path, index=False)
        logger.info(f"Hoàn tất CB2 dataset: {out_path}")
        return cb2_df

if __name__ == "__main__":
    cfe = ComboFeatureEngineer()
    cfe.build_cb2_dataset()
