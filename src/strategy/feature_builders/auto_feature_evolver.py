"""
auto_feature_evolver.py — Tự động khám phá feature phi tuyến bằng OpenFE / Residual Discovery.
Nền tảng Genetic AutoFE (Phase 7).
Bảo vệ tuyệt đối Vault Isolation với assert_active_pool_only (C4 FIX).
Ghi file an toàn đa tiến trình với state_utils (C2 FIX).
"""
import os
import json
import hashlib
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
from datetime import date
import pandas as pd
import numpy as np

from src.mlops.vault_guard import assert_active_pool_only
from src.mlops.state_utils import atomic_write, file_lock, load_json_safe

logger = logging.getLogger(__name__)

OPENFE_CONFIG = {
    "n_data_blocks": 8,
    "feature_boosting": True,
    "n_jobs": 2,
    "top_k_features": 30,
}


class AutoFeatureEvolver:
    """
    Tự động sinh và tuyển chọn feature phi tuyến cho một luồng dự báo.
    Đầu ra lưu tại: cache/auto_features_{stream_key}.json
    """

    def __init__(self, stream_key: str, cache_dir: Union[Path, str] = "cache"):
        self.stream_key = stream_key
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.candidates_path = self.cache_dir / f"auto_features_{stream_key}.json"
        self.lock_path = self.candidates_path.with_suffix(".lock")

    def discover_features(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        X_val: pd.DataFrame,
        y_val: pd.Series,
        vault_cutoff_date: Optional[Union[date, str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Khám phá feature phi tuyến từ X_train và đánh giá gain trên X_val.
        Chặn đứng tuyệt đối Data Leakage và Vault Breach.
        """
        # C4 FIX: Chặn Vault Breach runtime assertion
        assert_active_pool_only(X_train.index, vault_cutoff_date=vault_cutoff_date, context="AutoFeatureEvolver.X_train")
        assert_active_pool_only(X_val.index, vault_cutoff_date=vault_cutoff_date, context="AutoFeatureEvolver.X_val")

        # Walk-Forward Guard (chống Lookahead / Overlap)
        if hasattr(X_train.index, "max") and hasattr(X_val.index, "min"):
            tr_max = X_train.index.max()
            val_min = X_val.index.min()
            if val_min <= tr_max:
                raise ValueError(
                    f"[AutoFeatureEvolver] Data Leakage! "
                    f"X_val.index.min() ({val_min}) phải hoàn toàn SAU X_train.index.max() ({tr_max})."
                )

        candidates = []

        # 1. Thử dùng OpenFE nếu đã cài đặt
        openfe_success = False
        try:
            from openfe import OpenFE
            ofe = OpenFE()
            features = ofe.fit(
                data=X_train,
                label=y_train,
                n_data_blocks=OPENFE_CONFIG["n_data_blocks"],
                feature_boosting=OPENFE_CONFIG["feature_boosting"],
                n_jobs=OPENFE_CONFIG["n_jobs"],
                verbose=False,
            )
            top_features = features[:OPENFE_CONFIG["top_k_features"]]
            for feat in top_features:
                name = str(getattr(feat, "name", repr(feat)))
                gain = float(getattr(feat, "gain", 0.0))
                candidates.append({
                    "feature_hash": hashlib.md5(name.encode("utf-8")).hexdigest()[:8],
                    "feature_name": name,
                    "stream": self.stream_key,
                    "discovered_at": pd.Timestamp.now().isoformat(),
                    "gain": gain,
                    "method": "openfe_two_stage",
                })
            openfe_success = True
        except ImportError:
            logger.debug("[AutoFE] OpenFE package chưa cài, chuyển sang Native Non-linear Interaction Generator")
        except Exception as _ofe_err:
            logger.warning(f"[AutoFE] OpenFE runtime warning: {_ofe_err}")

        # 2. Native Fallback Interaction Generator nếu OpenFE không khả dụng
        if not openfe_success or len(candidates) == 0:
            candidates = self._generate_native_interactions(X_train, y_train, X_val, y_val)

        self._merge_save(candidates)
        return candidates

    def _generate_native_interactions(
        self, X_train: pd.DataFrame, y_train: pd.Series, X_val: pd.DataFrame, y_val: pd.Series
    ) -> List[Dict[str, Any]]:
        """Sinh các tương tác phi tuyến (tích, thương, bình phương, hiệu) và lọc theo tương quan nhãn."""
        numeric_cols = [c for c in X_train.columns if pd.api.types.is_numeric_dtype(X_train[c])]
        if len(numeric_cols) < 2:
            return []

        generated = []
        # Sample subset of columns to avoid explosion
        cols = numeric_cols[:15]
        y_val_clean = y_val.values.astype(float)

        for i in range(len(cols)):
            c1 = cols[i]
            s1_tr = X_train[c1].values.astype(float)
            s1_val = X_val[c1].values.astype(float)

            # Polynomial
            name_sq = f"({c1})^2"
            val_sq = s1_val ** 2
            corr = np.corrcoef(val_sq, y_val_clean)[0, 1] if np.std(val_sq) > 1e-6 else 0.0
            if not np.isnan(corr) and abs(corr) > 0.05:
                generated.append({
                    "feature_hash": hashlib.md5(name_sq.encode("utf-8")).hexdigest()[:8],
                    "feature_name": name_sq,
                    "stream": self.stream_key,
                    "discovered_at": pd.Timestamp.now().isoformat(),
                    "gain": abs(float(corr)),
                    "method": "native_poly",
                })

            for j in range(i + 1, len(cols)):
                c2 = cols[j]
                s2_val = X_val[c2].values.astype(float)

                # Product interaction
                name_prod = f"({c1} * {c2})"
                val_prod = s1_val * s2_val
                corr = np.corrcoef(val_prod, y_val_clean)[0, 1] if np.std(val_prod) > 1e-6 else 0.0
                if not np.isnan(corr) and abs(corr) > 0.05:
                    generated.append({
                        "feature_hash": hashlib.md5(name_prod.encode("utf-8")).hexdigest()[:8],
                        "feature_name": name_prod,
                        "stream": self.stream_key,
                        "discovered_at": pd.Timestamp.now().isoformat(),
                        "gain": abs(float(corr)),
                        "method": "native_product",
                    })

        # Sắp xếp theo gain và lấy top K
        generated.sort(key=lambda x: x["gain"], reverse=True)
        return generated[:OPENFE_CONFIG["top_k_features"]]

    def _merge_save(self, new_cands: List[Dict[str, Any]]) -> None:
        """Ghi an toàn với file_lock và atomic_write."""
        with file_lock(str(self.lock_path)):
            existing = load_json_safe(str(self.candidates_path), [])
            if not isinstance(existing, list):
                existing = []
            hashes = {c["feature_hash"] for c in existing if isinstance(c, dict) and "feature_hash" in c}
            merged = existing + [c for c in new_cands if c.get("feature_hash") not in hashes]
            atomic_write(str(self.candidates_path), merged)
