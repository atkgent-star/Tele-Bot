"""
RegimeRouter: Lightweight TRA (Temporal Routing Adaptation) cho DinhSo.
K=3 chuyên gia: TrendingUp / HighVolatility / Sideways.
XGBoost + KMeans + Temperature-Scaled Softmax.
"""
from typing import List, Tuple, Dict, Any, Optional
import os
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
import xgboost as xgb

from src.mlops.vault_guard import assert_active_pool_only

REGIME_FEATURE_COLUMNS = [
    "rolling_volatility_7d",
    "hit_rate_trend_14d",
    "volume_ma_ratio_5d",
    "streak_intensity_7d",
]


class RegimeRouter:
    """
    Router phân phối xác suất cho 3 chuyên gia mô hình theo từng trạng thái thị trường (Regime).
    """

    def __init__(self, k_experts: int = 3, temperature: float = 0.5):
        self.k_experts = k_experts
        self.temperature = temperature
        self.expert_models: List[Tuple[int, Any]] = []
        self.router_model: Optional[Any] = None
        self.cluster_labels_map: Dict[int, str] = {}
        self.kmeans: Optional[KMeans] = None

    def _label_clusters(
        self,
        cluster_centers: np.ndarray,
        regime_df: pd.DataFrame,
        cluster_labels: np.ndarray,
    ) -> Dict[int, str]:
        """
        Gán nhãn ngữ nghĩa (TrendingUp, HighVolatility, Sideways) theo thống kê cluster (M4 FIX).
        """
        label_map: Dict[int, str] = {}
        n_clusters = len(cluster_centers)
        if n_clusters < 2:
            return {0: "Sideways"}

        # Tìm cluster có độ biến động (volatility) cao nhất
        vol_col_idx = 0
        trend_col_idx = 1 if cluster_centers.shape[1] > 1 else 0

        vol_ranks = np.argsort(cluster_centers[:, vol_col_idx])
        high_vol_k = int(vol_ranks[-1])
        label_map[high_vol_k] = "HighVolatility"

        remaining = [k for k in range(n_clusters) if k != high_vol_k]
        if remaining:
            trend_scores = [cluster_centers[k, trend_col_idx] for k in remaining]
            best_trend_idx = int(np.argmax(trend_scores))
            high_trend_k = remaining[best_trend_idx]
            label_map[high_trend_k] = "TrendingUp"

            for k in remaining:
                if k not in label_map:
                    label_map[k] = "Sideways"

        return label_map

    def fit(
        self,
        X_train: Any,
        y_train: Any,
        regime_features: Any,
        dates: Optional[Any] = None,
        vault_cutoff_date: Optional[Any] = None,
    ) -> "RegimeRouter":
        """
        Fit K chuyên gia và Router Model trên tập dữ liệu Active Pool (C4 FIX).
        """
        # C4 FIX: Chặn rò rỉ The Vault
        if dates is not None:
            assert_active_pool_only(dates, vault_cutoff_date)
        elif isinstance(X_train, pd.DataFrame) and isinstance(X_train.index, pd.DatetimeIndex):
            assert_active_pool_only(X_train.index, vault_cutoff_date)

        if isinstance(X_train, pd.DataFrame):
            X_mat = X_train.values
        else:
            X_mat = np.asarray(X_train)

        if isinstance(y_train, (pd.Series, pd.DataFrame)):
            y_arr = y_train.values.ravel()
        else:
            y_arr = np.asarray(y_train).ravel()

        if isinstance(regime_features, pd.DataFrame):
            regime_df = regime_features
            reg_mat = regime_features.values
        else:
            reg_mat = np.asarray(regime_features)
            regime_df = pd.DataFrame(reg_mat, columns=REGIME_FEATURE_COLUMNS[:reg_mat.shape[1]])

        n_samples = len(X_mat)
        if n_samples < 30:
            # Fallback đơn lẻ nếu mẫu quá nhỏ
            m = xgb.XGBClassifier(n_estimators=50, max_depth=3, eval_metric="logloss", verbosity=0)
            m.fit(X_mat, y_arr)
            self.expert_models = [(0, m)]
            self.cluster_labels_map = {0: "Sideways"}
            return self

        actual_k = min(self.k_experts, max(1, n_samples // 20))
        self.kmeans = KMeans(n_clusters=actual_k, random_state=42, n_init=10)
        cluster_labels = self.kmeans.fit_predict(reg_mat)

        self.cluster_labels_map = self._label_clusters(
            self.kmeans.cluster_centers_,
            regime_df,
            cluster_labels,
        )

        self.expert_models = []
        for k in range(actual_k):
            mask = (cluster_labels == k)
            if mask.sum() < 10:
                continue
            m = xgb.XGBClassifier(
                n_estimators=100,
                max_depth=4,
                eval_metric="logloss",
                verbosity=0,
                random_state=42,
            )
            m.fit(X_mat[mask], y_arr[mask])
            self.expert_models.append((k, m))

        if not self.expert_models:
            m = xgb.XGBClassifier(n_estimators=50, max_depth=3, eval_metric="logloss", verbosity=0)
            m.fit(X_mat, y_arr)
            self.expert_models = [(0, m)]

        if actual_k > 1 and len(set(cluster_labels)) > 1:
            self.router_model = xgb.XGBClassifier(
                n_estimators=50,
                max_depth=3,
                eval_metric="mlogloss",
                verbosity=0,
                random_state=42,
            )
            self.router_model.fit(reg_mat, cluster_labels)
        else:
            self.router_model = None

        return self

    def predict_proba_weighted(
        self,
        X_test: Any,
        regime_features_test: Any,
    ) -> np.ndarray:
        """
        Dự báo xác suất ensemble qua trọng số softmax có nhiệt độ (Temperature-scaled Softmax).
        """
        if isinstance(X_test, pd.DataFrame):
            X_mat = X_test.values
        else:
            X_mat = np.asarray(X_test)

        if isinstance(regime_features_test, pd.DataFrame):
            reg_mat = regime_features_test.values
        else:
            reg_mat = np.asarray(regime_features_test)

        n_samples = len(X_mat)
        if n_samples == 0:
            return np.array([])

        if self.router_model is None or len(self.expert_models) == 1:
            _, model = self.expert_models[0]
            p = model.predict_proba(X_mat)
            return p[:, 1] if p.ndim > 1 and p.shape[1] > 1 else p.ravel()

        raw_router_probs = self.router_model.predict_proba(reg_mat)
        # Softmax with temperature
        scaled = np.exp(np.clip(raw_router_probs / max(self.temperature, 1e-4), -50, 50))
        router_weights = scaled / np.sum(scaled, axis=1, keepdims=True)

        final_proba = np.zeros(n_samples)
        for k, m in self.expert_models:
            if k < router_weights.shape[1]:
                p = m.predict_proba(X_mat)
                p_k = p[:, 1] if p.ndim > 1 and p.shape[1] > 1 else p.ravel()
                final_proba += router_weights[:, k] * p_k

        return final_proba
