import os
import json
import sqlite3
import numpy as np
import pandas as pd
from typing import List, Tuple, Optional
import logging
from itertools import combinations
from src.strategy.feature_engineer import FeatureEngineer
from src.data.prize_contract import PrizeContract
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
        
    def _load_draw_history(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        db_path: str = "dinhso.db"
    ) -> pd.DataFrame:
        """
        Tái cấu trúc lịch sử mở thưởng thành ma trận nhị phân [date x 100].
        Sử dụng PrizeContract làm SSoT từ database daily_draws đã được làm sạch.
        Không hardcode số ngày lookback.
        """
        print(f"      -> [DEBUG CB2] _load_draw_history: Loading draws (start={start_date}, end={end_date})...")
        if not os.path.exists(db_path):
            logger.error(f"[CB2-LOAD] db_path không tồn tại: '{db_path}' -> fail-safe: DataFrame rỗng.")
            return pd.DataFrame()

        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            c = conn.cursor()
            
            query = "SELECT date, all_prizes FROM daily_draws WHERE all_prizes IS NOT NULL AND all_prizes != ''"
            params = []
            if start_date:
                query += " AND date >= ?"
                params.append(start_date)
            if end_date:
                query += " AND date <= ?"
                params.append(end_date)
            query += " ORDER BY date ASC"
            
            rows = c.execute(query, tuple(params)).fetchall()
            conn.close()
            
            if rows:
                dates = []
                matrix_rows = []
                for r in rows:
                    d_str = str(r["date"])
                    p_raw = r["all_prizes"]
                    try:
                        p_data = json.loads(p_raw) if isinstance(p_raw, str) else p_raw
                    except Exception:
                        continue
                    
                    if isinstance(p_data, dict):
                        res = PrizeContract.parse_draw(d_str, region=self.region, raw_prizes=p_data)
                    elif isinstance(p_data, list):
                        res = PrizeContract.parse_flat_tokens(d_str, region=self.region, flat_tokens=p_data)
                    else:
                        continue
                    
                    # Vector 100 chiều: 1 nếu số 2D xuất hiện trong prize_set_2d, 0 nếu không
                    row_vec = np.zeros(100, dtype=int)
                    for token in res.prize_set_2d:
                        try:
                            num = int(token)
                            if 0 <= num < 100:
                                row_vec[num] = 1
                        except ValueError:
                            pass
                    
                    dates.append(d_str)
                    matrix_rows.append(row_vec)
                    
                if matrix_rows:
                    hit_df = pd.DataFrame(matrix_rows, index=dates, columns=list(range(100)))
                    hit_df.index.name = "date"
                    print(f"      -> [DEBUG CB2] _load_draw_history: Loaded {len(hit_df)} days via PrizeContract!")
                    return hit_df
            return pd.DataFrame()
        except Exception as e:
            logger.error(
                f"[CB2-LOAD] Lỗi đọc daily_draws ({db_path}): {e} "
                f"-> fail-safe (KHÔNG fallback sang FeatureEngineer)."
            )
            return pd.DataFrame()
        
    def _compute_rolling_co_occur(self, hit_df: pd.DataFrame, num_a: int, num_b: int, window: int) -> pd.Series:
        """Tính số lần 2 số cùng nổ trong window N ngày trước đó (không tính ngày hiện tại)."""
        co_hit = hit_df[num_a] & hit_df[num_b]
        # Shift(1) để không bị leakage (không lấy tương lai/hiện tại)
        return co_hit.shift(1).rolling(window=window, min_periods=1).sum().fillna(0)
        
    def build_cb2_dataset(
        self,
        module_name: str = None,
        max_pairs_per_day: int = 500,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> pd.DataFrame:
        logger.info("Đang xây dựng dataset CB2...")
        
        scores_df = self._load_base_scores()
        if scores_df.empty:
            return pd.DataFrame()
            
        if start_date is None and "date" in scores_df.columns:
            start_date = str(scores_df["date"].min())
        if end_date is None and "date" in scores_df.columns:
            end_date = str(scores_df["date"].max())
            
        hit_df = self._load_draw_history(start_date=start_date, end_date=end_date)
        
        if hit_df.empty:
            return pd.DataFrame()
            
        dates = sorted(scores_df["date"].unique())
        # Nếu có ngày inference (chưa quay thưởng) trong scores_df, bổ sung hàng rỗng (toàn 0)
        # để phép tính shift(1).rolling(30) tính đúng co_occur_30d từ lịch sử trước đó
        for d in dates:
            if d not in hit_df.index:
                hit_df.loc[d] = np.zeros(100, dtype=int)
        all_score_cols = [c for c in scores_df.columns if c.startswith("score_")]
        if not all_score_cols:
            logger.error("❌ scores_df không có cột score_* nào! Vui lòng chạy lại ComboScoreExporter để tạo dữ liệu chuẩn.")
            return pd.DataFrame()

        score_cols = all_score_cols
        if module_name:
            score_cols = [c for c in all_score_cols if c.startswith(f"score_{module_name}_")]
            logger.info(f"Filtered {len(score_cols)} score columns for module {module_name}")
            if not score_cols:
                logger.warning(
                    f"⚠️ Không có cột score_{module_name}_* nào trong scores_df "
                    f"(chưa có L1 base model active cho module {module_name}) -> Bỏ qua build CB2."
                )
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
        
        # Lưu parquet với fallback an toàn giữa pyarrow và fastparquet (tương thích Kaggle)
        try:
            cb2_df.to_parquet(out_path, index=False, engine="pyarrow")
        except Exception:
            try:
                cb2_df.to_parquet(out_path, index=False, engine="fastparquet")
            except Exception:
                cb2_df.to_parquet(out_path, index=False)
        
        logger.info(f"Hoàn tất CB2 dataset: {out_path}")
        return cb2_df

if __name__ == "__main__":
    cfe = ComboFeatureEngineer()
    cfe.build_cb2_dataset()
