"""
daily_ranker.py — Daily Top-K Learning-to-Rank Adapter (XGBRanker) cho DinhSo.

Tối ưu trực tiếp thứ hạng Top-K trong từng ngày giao dịch (`qid` = ngày, 100 số 00..99 hoặc 50 số Micro)
bằng `rank:ndcg` / `rank:pairwise` thay vì chỉ phân loại logloss toàn cục.
Tương thích 100% giao diện `predict_proba(X)` của `HierarchicalWrapper`, `B2Calibrator`,
`RealityGapEvaluator`, `model_inference.py` và `joblib` serialization.
"""

from typing import Any, Dict, Optional, Tuple
import numpy as np
import pandas as pd
import xgboost as xgb


VALID_RANKING_OBJECTIVES = {
    "rank_ndcg": "rank:ndcg",
    "rank_pairwise": "rank:pairwise",
}


def is_ranking_objective(objective_mode: Optional[str]) -> bool:
    """Kiểm tra xem objective_mode có thuộc nhóm Daily Top-K Ranking hay không."""
    return str(objective_mode or "binary").strip().lower() in VALID_RANKING_OBJECTIVES


def build_daily_qid(dates: Optional[np.ndarray], n_rows: int) -> Tuple[np.ndarray, np.ndarray]:
    """Build stable sort order and contiguous non-decreasing integer query IDs per date.
    (Tạo thứ tự sắp xếp ổn định và mảng qid nguyên tăng dần liên tục theo từng ngày cho XGBRanker.)
    """
    if dates is None or len(dates) != n_rows:
        order = np.arange(n_rows, dtype=np.int64)
        qids = (order // 100).astype(np.int32)
        return order, qids

    dates_str = np.asarray(dates, dtype=str)
    order = np.argsort(dates_str, kind="mergesort")
    sorted_dates = dates_str[order]
    _, qids = np.unique(sorted_dates, return_inverse=True)
    return order, qids.astype(np.int32)


def _aggregate_group_weights(sample_weight: Optional[np.ndarray], order: np.ndarray, qids: np.ndarray) -> Optional[np.ndarray]:
    """Aggregate per-row sample weights into per-query weights required by XGBRanker.
    (Gộp trọng số mẫu từng dòng thành trọng số theo nhóm ngày qid theo chuẩn XGBRanker 3.x.)
    """
    if sample_weight is None:
        return None
    w = np.asarray(sample_weight, dtype=np.float64)
    if len(w) != len(order):
        return None
    w_ord = w[order]
    unique_qids, first_idx, counts = np.unique(qids, return_index=True, return_counts=True)
    # Compute mean weight per query group (Tính trọng số trung bình cho mỗi ngày)
    group_w = np.empty(len(unique_qids), dtype=np.float64)
    for idx, (start, cnt) in enumerate(zip(first_idx, counts)):
        val = float(np.mean(w_ord[start : start + cnt]))
        group_w[idx] = val if np.isfinite(val) and val > 0.0 else 1.0
    return group_w


class DailyRankerClassifierAdapter:
    """Scikit-learn/XGBClassifier-compatible wrapper around xgb.XGBRanker.
    (Lớp bọc XGBRanker tương thích 100% giao diện predict_proba của HierarchicalWrapper & Inference.)
    """

    def __init__(
        self,
        objective_mode: str = "rank_ndcg",
        eval_metric: str = "ndcg@5",
        **xgb_params: Any,
    ):
        mode = str(objective_mode or "rank_ndcg").strip().lower()
        if mode not in VALID_RANKING_OBJECTIVES:
            mode = "rank_ndcg"
        self.objective_mode = mode
        self.xgb_objective = VALID_RANKING_OBJECTIVES[mode]
        self.eval_metric = eval_metric

        # Filter out binary-only params that XGBRanker ignores or rejects (Lọc tham số riêng của binary)
        clean_params: Dict[str, Any] = {
            k: v for k, v in xgb_params.items()
            if k not in ("scale_pos_weight", "objective_mode") and v is not None
        }
        clean_params["objective"] = self.xgb_objective
        clean_params["eval_metric"] = eval_metric
        self.xgb_params = clean_params
        self.ranker_ = xgb.XGBRanker(**clean_params)
        self.score_mean_: float = 0.0
        self.score_std_: float = 1.0
        self.feature_names_in_: Optional[np.ndarray] = None
        self.best_iteration: Optional[int] = None

    def get_params(self, deep: bool = True) -> Dict[str, Any]:
        params = dict(self.ranker_.get_params(deep=deep))
        params["objective_mode"] = self.objective_mode
        return params

    def set_params(self, **params: Any) -> "DailyRankerClassifierAdapter":
        if "objective_mode" in params:
            mode = str(params.pop("objective_mode") or "rank_ndcg").strip().lower()
            if mode in VALID_RANKING_OBJECTIVES:
                self.objective_mode = mode
                self.xgb_objective = VALID_RANKING_OBJECTIVES[mode]
                params["objective"] = self.xgb_objective
        params.pop("scale_pos_weight", None)
        if params:
            self.ranker_.set_params(**params)
            self.xgb_params.update(params)
        return self

    def get_booster(self):
        return self.ranker_.get_booster()

    def fit(
        self,
        X,
        y,
        dates: Optional[np.ndarray] = None,
        eval_set=None,
        eval_dates: Optional[np.ndarray] = None,
        sample_weight=None,
        feature_weights=None,
        verbose: bool = False,
        **kwargs: Any,
    ) -> "DailyRankerClassifierAdapter":
        """Fit XGBRanker grouped by daily qid and calibrate monotonic train-only z-score sigmoid.
        (Huấn luyện XGBRanker theo nhóm ngày qid và hiệu chuẩn mean/std chỉ trên tập Train — Zero Leakage.)
        """
        n_rows = len(X)
        if isinstance(X, pd.DataFrame):
            self.feature_names_in_ = np.array(X.columns)

        order, qids = build_daily_qid(dates, n_rows)
        X_ord = X.iloc[order] if isinstance(X, pd.DataFrame) else np.asarray(X)[order]
        # Non-negative relevance labels: supports multi-hit counts (0, 1, 2, 3+) or binary (0/1)
        y_arr = np.maximum(0.0, np.asarray(y, dtype=np.float64))[order]

        if feature_weights is not None:
            try:
                self.ranker_.set_params(feature_weights=feature_weights)
            except Exception:
                pass

        fit_kwargs: Dict[str, Any] = {
            "qid": qids,
            "verbose": verbose,
        }

        group_w = _aggregate_group_weights(sample_weight, order, qids)
        if group_w is not None:
            fit_kwargs["sample_weight"] = group_w

        if eval_set and len(eval_set) > 0:
            X_ev, y_ev = eval_set[0]
            ev_order, ev_qids = build_daily_qid(eval_dates, len(X_ev))
            X_ev_ord = X_ev.iloc[ev_order] if isinstance(X_ev, pd.DataFrame) else np.asarray(X_ev)[ev_order]
            y_ev_ord = np.maximum(0.0, np.asarray(y_ev, dtype=np.float64))[ev_order]
            fit_kwargs["eval_set"] = [(X_ev_ord, y_ev_ord)]
            fit_kwargs["eval_qid"] = [ev_qids]

        self.ranker_.fit(X_ord, y_arr, **fit_kwargs)
        self.best_iteration = getattr(self.ranker_, "best_iteration", None)

        # Calibrate monotonic sigmoid scaling strictly on training predictions (Chỉ fit trên tập Train)
        raw_tr = np.asarray(self.ranker_.predict(X_ord), dtype=np.float64)
        self.score_mean_ = float(np.mean(raw_tr)) if len(raw_tr) > 0 else 0.0
        std_val = float(np.std(raw_tr)) if len(raw_tr) > 1 else 1.0
        self.score_std_ = std_val if np.isfinite(std_val) and std_val > 1e-6 else 1.0
        return self

    def predict_raw(self, X) -> np.ndarray:
        """Return raw ranking margin scores (Trả về điểm xếp hạng thô)."""
        return np.asarray(self.ranker_.predict(X), dtype=np.float64)

    def predict_proba(self, X) -> np.ndarray:
        """Return rank-preserving 2-column probabilities (N, 2) via bounded monotonic sigmoid.
        (Chuyển điểm xếp hạng sang xác suất (N, 2) giữ 100% thứ hạng và tương thích B2_Calibrator / PROBABILITY_CEILING.)
        """
        raw = self.predict_raw(X)
        z_norm = (raw - self.score_mean_) / max(self.score_std_, 1e-6)
        # Bounded logit in [-1.90, +1.20] -> p1 in [0.130, 0.768]
        # After B2_Calibrator(w=3.17 for match2): [0.045, 0.511] (< 0.65 ceiling)
        # After B2_Calibrator(w=99.0 for top2): [0.0015, 0.0324]
        z = 1.55 * np.tanh(z_norm * 0.55) - 0.35
        p1 = 1.0 / (1.0 + np.exp(-z))
        p0 = 1.0 - p1
        return np.column_stack([p0, p1])

    def predict(self, X) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)
