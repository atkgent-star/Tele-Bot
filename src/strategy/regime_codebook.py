# -*- coding: utf-8 -*-
"""
regime_codebook.py — Causal Market Regime Codebook (K=6 KMeans OOD Sensor, Sprint 62 T-62-04).
================================================================================================
Gate-Only Invariant:
  - Computes day-level `cb_min_dist` and `cb_cluster_id` strictly from causal 16-D `regime_dim_0..15`.
  - Fitted ONLY on dates < cutoff_date (Zero Data Leakage).
  - STRICTLY FORBIDDEN from entering L1 tree X_train features (used solely as a day-level OOD Gate / Risk sensor).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Union

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)

REGIME_CODEBOOK_COLS: tuple[str, ...] = tuple(f"regime_dim_{i}" for i in range(16))
FORBIDDEN_CODEBOOK_TREE_PREFIXES: tuple[str, ...] = (
    "cb_min_dist",
    "cb_cluster_id",
    "cb_dist_",
    "cb_cond_hit_rate",
    "pat_vq_",
)


def is_forbidden_codebook_tree_col(col_name: str) -> bool:
    """Return True if column belongs to forbidden Codebook/VQ raw tree feature prefixes."""
    s = str(col_name or "").strip()
    return s.startswith(FORBIDDEN_CODEBOOK_TREE_PREFIXES)


class MarketRegimeCodebook:
    """Strictly causal StandardScaler + KMeans(K=6) Market Regime OOD Sensor.
    (Cảm biến Codebook phân cụm trạng thái thị trường K=6 nhân quả dùng riêng cho L1 Gate.)
    """

    def __init__(
        self,
        n_clusters: int = 6,
        random_state: int = 42,
        clip_z: float = 6.0,
        regime_cols: Optional[Sequence[str]] = None,
    ):
        self.n_clusters = max(2, int(n_clusters))
        self.random_state = int(random_state)
        self.clip_z = float(clip_z)
        self.regime_cols: tuple[str, ...] = tuple(regime_cols) if regime_cols else REGIME_CODEBOOK_COLS
        self.scaler_: Optional[StandardScaler] = None
        self.kmeans_: Optional[KMeans] = None
        self.cutoff_date: Optional[str] = None
        self.train_min_dists_: Optional[np.ndarray] = None

    @property
    def is_fitted_(self) -> bool:
        """Return True when both scaler_ and kmeans_ are fitted."""
        return self.scaler_ is not None and self.kmeans_ is not None

    @staticmethod
    def _to_matrix(
        regime_input: Any,
        regime_cols: Sequence[str],
    ) -> tuple[np.ndarray, np.ndarray]:
        """Convert DataFrame / Series / dict / ndarray to (N, D) float64 matrix and finite-row mask."""
        if regime_input is None:
            return np.zeros((0, len(regime_cols)), dtype=np.float64), np.zeros(0, dtype=bool)

        if isinstance(regime_input, pd.DataFrame):
            if regime_input.empty:
                return np.zeros((0, len(regime_cols)), dtype=np.float64), np.zeros(0, dtype=bool)
            mat = np.full((len(regime_input), len(regime_cols)), np.nan, dtype=np.float64)
            for j, c in enumerate(regime_cols):
                if c in regime_input.columns:
                    mat[:, j] = pd.to_numeric(regime_input[c], errors="coerce").values
        elif isinstance(regime_input, dict):
            row = [pd.to_numeric(regime_input.get(c, np.nan), errors="coerce") for c in regime_cols]
            mat = np.asarray([row], dtype=np.float64)
        elif isinstance(regime_input, pd.Series):
            row = [pd.to_numeric(regime_input.get(c, np.nan), errors="coerce") for c in regime_cols]
            mat = np.asarray([row], dtype=np.float64)
        else:
            arr = np.asarray(regime_input, dtype=np.float64)
            if arr.ndim == 1:
                arr = arr.reshape(1, -1)
            mat = np.full((arr.shape[0], len(regime_cols)), np.nan, dtype=np.float64)
            cols_copy = min(arr.shape[1], len(regime_cols))
            mat[:, :cols_copy] = arr[:, :cols_copy]

        valid_mask = np.isfinite(mat).any(axis=1)
        mat = np.nan_to_num(mat, nan=0.0, posinf=0.0, neginf=0.0)
        return mat, valid_mask

    def fit(
        self,
        regime_df: pd.DataFrame,
        cutoff_date: Optional[str] = None,
    ) -> "MarketRegimeCodebook":
        """Fit StandardScaler + KMeans strictly on unique causal dates < cutoff_date.
        (Khớp Codebook K=6 chỉ trên dữ liệu ngày duy nhất trước mốc cutoff_date.)
        """
        if regime_df is None or not isinstance(regime_df, pd.DataFrame) or regime_df.empty:
            raise ValueError("regime_df cannot be empty when fitting MarketRegimeCodebook.")

        work = regime_df.copy()
        resolved_cut = str(cutoff_date)[:10] if cutoff_date else None
        if "date" in work.columns:
            work["_d10"] = work["date"].astype(str).str.slice(0, 10)
            work = work.sort_values("_d10").drop_duplicates(subset=["_d10"], keep="last")
            if resolved_cut is not None:
                sub = work[work["_d10"] < resolved_cut]
                if sub.empty:
                    raise ValueError(f"No causal regime rows found before cutoff_date={resolved_cut}.")
                work = sub

        mat, valid_mask = self._to_matrix(work, self.regime_cols)
        if valid_mask.sum() < 2:
            raise ValueError("Insufficient valid regime rows (< 2) to fit MarketRegimeCodebook.")
        mat = mat[valid_mask]

        k_eff = min(self.n_clusters, len(mat))
        scaler = StandardScaler()
        z_mat = np.clip(scaler.fit_transform(mat), -self.clip_z, self.clip_z)

        km = KMeans(n_clusters=k_eff, random_state=self.random_state, n_init=20)
        dists = km.fit_transform(z_mat)

        self.scaler_ = scaler
        self.kmeans_ = km
        self.cutoff_date = resolved_cut
        self.train_min_dists_ = np.min(dists, axis=1).astype(np.float64)
        return self

    def transform_distance(self, regime_input: Any) -> np.ndarray:
        """Compute Euclidean cb_min_dist to nearest codebook centroid; NaN for invalid rows (fail-closed)."""
        if self.scaler_ is None or self.kmeans_ is None:
            raise RuntimeError("MarketRegimeCodebook is not fitted.")
        mat, valid_mask = self._to_matrix(regime_input, self.regime_cols)
        if len(mat) == 0:
            return np.zeros(0, dtype=np.float64)
        z_mat = np.clip(self.scaler_.transform(mat), -self.clip_z, self.clip_z)
        dists = np.min(self.kmeans_.transform(z_mat), axis=1).astype(np.float64)
        return np.where(valid_mask, dists, np.nan)

    def predict_cluster(self, regime_input: Any) -> np.ndarray:
        """Return nearest codebook cluster IDs (-1 for invalid rows)."""
        if self.scaler_ is None or self.kmeans_ is None:
            raise RuntimeError("MarketRegimeCodebook is not fitted.")
        mat, valid_mask = self._to_matrix(regime_input, self.regime_cols)
        if len(mat) == 0:
            return np.zeros(0, dtype=np.int32)
        z_mat = np.clip(self.scaler_.transform(mat), -self.clip_z, self.clip_z)
        cids = self.kmeans_.predict(z_mat).astype(np.int32)
        return np.where(valid_mask, cids, -1)

    def calibrate_ood_threshold(self, percentile: float = 70.0) -> float:
        """Calibrate cb_min_dist OOD threshold strictly from fitted training distances."""
        if self.train_min_dists_ is None or len(self.train_min_dists_) == 0:
            raise RuntimeError("MarketRegimeCodebook has no fitted training distances.")
        pct = float(percentile)
        if pct >= 100.0:
            return float("inf")
        return float(np.percentile(self.train_min_dists_, max(1.0, pct)))

    def save(self, path: Union[str, Path]) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, target, compress=3)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "MarketRegimeCodebook":
        obj = joblib.load(Path(path))
        if not isinstance(obj, cls):
            raise TypeError(f"Expected MarketRegimeCodebook, got {type(obj)}")
        return obj
