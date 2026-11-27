# -*- coding: utf-8 -*-
"""
TrainerTop2Sniper — Huấn luyện mô hình Top2 Sniper dựa trên không gian 1000 số (Sprint 58).
Trains in 1000-digit space (is_top_3), marginalizes to 100 2-digit numbers, and scores by Top2 PnL (x70).
"""

import logging
from typing import Tuple, Dict, Any, List, Optional
import numpy as np
import pandas as pd

from src.strategy.trainers.trainer_top3 import TrainerTop3
from src.strategy.top2_marginalizer import Top2Marginalizer

logger = logging.getLogger(__name__)


class TrainerTop2Sniper(TrainerTop3):
    """
    Sprint 58 — Top2 Sniper Unified Ranker.
    Giữ nguyên nguồn Alpha từ không gian 1000 số (build_3digit_dataset),
    gộp xác suất bằng sum_normalized Top2Marginalizer về 100 số với float32 RAM cap < 4GB,
    và đánh giá theo tỷ lệ trả thưởng Top2 (1 ăn 70).
    """

    STREAM_NAME = "top2"
    MAX_WINDOW_DAYS = 1500
    MAX_RAM_GB = 4.0
    MARGINALIZE_METHOD = "sum_normalized"

    def __init__(self, module_name: str = "m4"):
        super().__init__(module_name=module_name)
        # Ghi đè stream_name thành 'top2' để đúng metadata hệ thống & bảng trả thưởng
        self.stream_name = self.STREAM_NAME
        self.train_space = 1000
        self.target_col = "is_top_3"
        self.payout_ratio = 70.0
        self.marginalizer = Top2Marginalizer()

    @staticmethod
    def enforce_float32_memory_cap(
        df: pd.DataFrame, max_ram_gb: float = MAX_RAM_GB
    ) -> pd.DataFrame:
        """Downcast float64/int64 numeric columns to compact float32/int32 and guard < 4GB RAM.
        (Ép kiểu float32/int32 cho ma trận 3D và kiểm tra giới hạn bộ nhớ < 4 GB.)
        """
        if df is None or df.empty:
            return df
        float64_cols = df.select_dtypes(include=["float64"]).columns
        if len(float64_cols) > 0:
            for col in float64_cols:
                df[col] = df[col].astype(np.float32)
        int64_cols = df.select_dtypes(include=["int64"]).columns
        for col in int64_cols:
            col_min = int(df[col].min()) if len(df) > 0 else 0
            col_max = int(df[col].max()) if len(df) > 0 else 0
            if col_min >= -2147483648 and col_max <= 2147483647:
                df[col] = df[col].astype(np.int32)
        mem_bytes = int(df.memory_usage(deep=True).sum())
        max_bytes = int(max_ram_gb * (1024 ** 3))
        if mem_bytes >= max_bytes:
            raise MemoryError(
                f"3D DataFrame vượt ngưỡng RAM {max_ram_gb:.1f}GB: {mem_bytes / (1024 ** 3):.2f}GB"
            )
        return df

    def _get_dataframe(self) -> pd.DataFrame:
        """Load 1000-digit dataset bounded to <=1500 days and cast to float32 (<4GB)."""
        from src.strategy.feature_engineer import FeatureEngineer

        df = FeatureEngineer.build_3digit_dataset(
            region_code="MB",
            use_cache=True,
            max_days=self.MAX_WINDOW_DAYS,
        )
        return self.enforce_float32_memory_cap(df, max_ram_gb=self.MAX_RAM_GB)

    def marginalize_fold_predictions(
        self,
        df_slice: pd.DataFrame,
        raw_probs_1000: np.ndarray,
        thr_pct: float = 95.0,
        p_abs: float = 0.015,
        cost: float = 10.0,
        win_payout: float = 700.0,
        fold_id: int = 0,
        train_period: str = "",
        gene: Optional[dict] = None,
    ) -> Tuple[Dict[str, Dict[str, int]], List[Dict[str, Any]]]:
        """Marginalize 1000-digit predictions into 100 2-digit numbers via sum_normalized.
        (Gộp xác suất 1000 số thành 100 số 2D bằng sum_normalized và chấm PnL Top2 thực tế.)
        """
        if df_slice is None or df_slice.empty or len(raw_probs_1000) == 0:
            return {}, []

        work_df = pd.DataFrame({
            "date": df_slice["date"].astype(str).values,
            "proba": np.asarray(raw_probs_1000, dtype=np.float32),
        })
        if "last2" in df_slice.columns:
            work_df["last2"] = df_slice["last2"].astype(str).str.zfill(2).values
        elif "number_3d" in df_slice.columns:
            work_df["last2"] = (df_slice["number_3d"].astype(int) % 100).astype(str).str.zfill(2).values
        else:
            work_df["last2"] = "00"

        if "is_top_2" in df_slice.columns:
            work_df["hit2"] = (df_slice["is_top_2"].astype(float) > 0).astype(np.int8).values
        elif "is_top_3" in df_slice.columns:
            work_df["hit2"] = (df_slice["is_top_3"].astype(float) > 0).astype(np.int8).values
        else:
            work_df["hit2"] = 0

        daily_results: Dict[str, Dict[str, int]] = {}
        oos_log: List[Dict[str, Any]] = []

        for date_str, day_df in work_df.groupby("date", sort=False):
            winning_last2 = set(day_df.loc[day_df["hit2"] > 0, "last2"].tolist())
            ranked_100 = self.marginalizer.marginalize(
                day_df[["last2", "proba"]],
                proba_col="proba",
                last2_col="last2",
                method=self.MARGINALIZE_METHOD,
            )
            if not ranked_100:
                continue

            probs_100 = np.array([p for _num_s, p in ranked_100], dtype=np.float64)
            pct_th = float(np.percentile(probs_100, thr_pct)) if len(probs_100) > 0 else 0.0
            day_th = max(pct_th, float(p_abs)) if float(p_abs) > 0 else pct_th

            daily_results[date_str] = {"bets": 0, "hits": 0}
            for num_str, comb_prob in ranked_100:
                allocated = bool(comb_prob >= day_th)
                is_hit = bool(num_str in winning_last2)
                if allocated:
                    daily_results[date_str]["bets"] += 1
                    if is_hit:
                        daily_results[date_str]["hits"] += 1
                pnl = (float(win_payout) - float(cost)) if (allocated and is_hit) else (-float(cost) if allocated else 0.0)
                oos_log.append({
                    "date": date_str,
                    "number": int(num_str),
                    "fold_id": fold_id,
                    "proba": round(float(comb_prob), 6),
                    "threshold": round(float(day_th), 6),
                    "allocated": allocated,
                    "hit": is_hit,
                    "raw_hit_count": 1 if is_hit else 0,
                    "pnl": float(pnl),
                    "train_period": train_period,
                    "gene_used": gene or {},
                })

        return daily_results, oos_log

    def build_outer_gate_eval(
        self,
        df_slice: pd.DataFrame,
        kept_idx: Any,
        raw_probs: np.ndarray,
        gene: dict,
        cost: float,
        win_payout: float,
        fold_id: int = 0,
        train_period: str = "",
    ) -> Tuple[Dict[str, Dict[str, int]], List[Dict[str, Any]]]:
        """Outer Gate hook: evaluate Top2 Sniper candidates after sum_normalized 100-number marginalization.
        (Cổng Outer Gate đánh giá trên không gian 100 số sau gộp sum_normalized.)
        """
        from src.strategy.trainers.base_stream_trainer import resolve_effective_thr_pct

        raw_thr = gene.get("thr_pct", gene.get("threshold_pct", 95))
        thr_pct = float(resolve_effective_thr_pct(raw_thr, self.stream_name))
        p_abs = float(gene.get("p_abs", 0.0))
        sub_df = df_slice.loc[kept_idx]
        return self.marginalize_fold_predictions(
            df_slice=sub_df,
            raw_probs_1000=np.asarray(raw_probs, dtype=np.float32),
            thr_pct=thr_pct,
            p_abs=p_abs,
            cost=cost,
            win_payout=win_payout,
            fold_id=fold_id,
            train_period=train_period,
            gene=gene,
        )

    def _inner_cv(
        self,
        df_train,
        target_col: str,
        params: dict,
        cost: float,
        win_payout: float,
        n_inner: int = 3,
        return_detail: bool = False,
    ) -> list:
        """Inner CV for Top2 Sniper: fits in float32 1000-digit space, evaluates Top2 after sum_normalized marginalization.
        (Inner CV gộp sum_normalized về 100 số và chấm PnL Top2 với RAM float32.)
        """
        import copy
        import os
        from src.strategy.trainers.base_stream_trainer import PurgedTimeSeriesSplit, resolve_effective_thr_pct

        _backup_maps = copy.deepcopy(getattr(self, "encode_maps", None))
        _backup_pca = copy.deepcopy(getattr(self, "pca_encoder", None))
        try:
            n_unique_days = len(df_train["date"].unique()) if "date" in df_train.columns else len(df_train)
            min_tr_days = max(30, int(n_unique_days * 0.35))
            purge_d = 16
            if min_tr_days + n_inner * purge_d >= n_unique_days:
                purge_d = max(3, (n_unique_days - min_tr_days) // (n_inner + 1))

            purged_splitter = PurgedTimeSeriesSplit(n_splits=n_inner, purge_days=purge_d, min_train_days=min_tr_days)
            pnls = []
            raw_thr = params.get("thr_pct", params.get("threshold_pct", 95))
            thr_pct = float(params.get("_thr_pct_pct", resolve_effective_thr_pct(raw_thr, self.stream_name)))
            p_abs = float(params.get("p_abs", 0.0))

            for tr_idx, val_idx in purged_splitter.split(df_train):
                df_inner_tr = df_train.iloc[tr_idx]
                df_inner_val = df_train.iloc[val_idx]

                X_tr, y_tr = self.prepare_data(df_inner_tr, target_col, fit_encoders=True)
                X_v, y_v, val_kept_idx = self.prepare_data_with_index(df_inner_val, target_col, fit_encoders=False)

                X_tr = X_tr.astype(np.float32)
                X_v = X_v.astype(np.float32)

                _inner_seed = int(os.environ.get("HUB_RUN_SEED", 42))
                tmp_params = {"verbosity": 0, "random_state": _inner_seed, "n_jobs": 1}
                tmp_params.update(self.get_hyperparams())
                tmp_params.update({
                    "max_depth": params.get("max_depth", 4),
                    "min_child_weight": int(params.get("min_child_weight", 10)),
                    "learning_rate": params.get("lr", 0.05),
                    "subsample": params.get("sub", 0.85),
                    "colsample_bytree": params.get("col", 0.85),
                    "reg_lambda": params.get("lambda", 2.0),
                })

                raw_preds_1000 = self._fit_and_predict_inner_fold(
                    X_tr, y_tr, X_v, y_v, df_inner_tr, df_inner_val, val_kept_idx,
                    tmp_params, sample_weight_train=None,
                )
                sub_val = df_inner_val.loc[val_kept_idx]
                daily_results, _ = self.marginalize_fold_predictions(
                    df_slice=sub_val,
                    raw_probs_1000=np.asarray(raw_preds_1000, dtype=np.float32),
                    thr_pct=thr_pct,
                    p_abs=p_abs,
                    cost=cost,
                    win_payout=win_payout,
                )
                _eval = self._evaluate_gene_on_daily_results(daily_results, params, win_payout, cost)
                if return_detail:
                    pnls.append({
                        "net_pnl": _eval["net_pnl"],
                        "kelly_pnl": _eval.get("kelly_pnl", _eval["net_pnl"]),
                        "fitness": _eval["fitness"],
                        "win_rate": _eval["win_rate"],
                        "max_dd": _eval.get("max_dd", 0.0),
                        "max_l_streak": _eval.get("max_l_streak", 0),
                    })
                else:
                    pnls.append(_eval["fitness"])
            return pnls
        finally:
            if hasattr(self, "encode_maps"):
                self.encode_maps = _backup_maps
            self.pca_encoder = _backup_pca

    def get_target_col(self) -> str:
        """Nhãn mục tiêu trên không gian 1000 số (build_3digit_dataset) là is_top_3 (Target label is is_top_3)."""
        return "is_top_3"

    def get_payout(self) -> float:
        """Tỷ lệ trả thưởng chuẩn cho Top giải đặc biệt miền Bắc (1 ăn 70)."""
        return self.payout_ratio

    def get_min_pnl_to_promote(self) -> float:
        """
        Bảo vệ rủi ro: Chỉ thăng hạng Champion khi PnL thực dương (> 0).
        Không thăng hạng model lỗ như luồng Top3 gốc.
        """
        return 0.0

    def get_threshold_scan_range(self) -> Tuple[int, int]:
        """Scan ngưỡng độ tin cậy từ P80 đến P99.9."""
        return (80, 100)

    def get_hyperparams(self) -> dict:
        """
        Khởi tạo siêu tham số ban đầu.
        Kế thừa cấu trúc imbalanced của Top3 nhưng tăng cường Regularization.
        """
        base = super().get_hyperparams()
        base.update({
            "max_depth":        4,      # Độ sâu cân bằng giữa 2 (underfit) và 6 (overfit)
            "reg_lambda":       2.0,    # L2 penalty
            "reg_alpha":        1.0,    # L1 penalty
            "scale_pos_weight": 999.0,  # Bù mất cân bằng 1:999 trong không gian 1000 số
            "subsample":        0.85,
            "colsample_bytree": 0.85,
            "tree_method":      "hist",
        })
        return base


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Sprint 58 — Top2 Sniper Trainer")
    parser.add_argument("--module", type=str, default="m4", help="Module variant (default: m4)")
    parser.add_argument("--loops", type=int, default=1, help="Optimization loops")
    parser.add_argument("--budget", type=float, default=0, help="Time budget in seconds (0 = unlimited)")
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy: forward (default) or cpcv")
    args = parser.parse_args()

    trainer = TrainerTop2Sniper(module_name=args.module)
    logger.info(f"Khởi chạy TrainerTop2Sniper (stream={trainer.STREAM_NAME}, module={trainer.module_name})...")
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget, fold_strategy=args.fold_strategy)
