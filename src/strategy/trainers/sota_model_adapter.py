# -*- coding: utf-8 -*-
"""
sota_model_adapter.py — Unified SOTA Multi-Family Model Adapter (Sprint 60 T-60-04).
======================================================================================
Cầu nối thống nhất cho các họ mô hình đơn lẻ (CatBoost Poisson, LightGBM Poisson,
ExtraTrees Shallow, XGB Poisson, XGB RankPair, XGB RankNDCG, XGB Binary) với giao diện
tương thích 100% giữa Inner CV, WFO Stitched OOS, Pre-Vault, Final Retrain,
RealityGapEvaluator, post_train_audit, leakage_scan và Live ModelInference.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List, Optional, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

ALL_MODEL_FAMILIES: tuple[str, ...] = (
    "catboost_poisson",
    "lgbm_poisson",
    "extra_trees",
    "xgb_poisson",
    "xgb_rankpair",
    "xgb_rankndcg",
    "xgb_binary",
)

COUNT_OBJECTIVE_FAMILIES = frozenset({
    "catboost_poisson",
    "lgbm_poisson",
    "extra_trees",
    "xgb_poisson",
    "poisson",
})

RANKING_FAMILIES = frozenset({
    "xgb_rankpair",
    "xgb_rankndcg",
    "rank_pairwise",
    "rank_ndcg",
})

LEGACY_XGB_FAMILIES: tuple[str, ...] = ("xgb_binary", "xgb_rankpair", "xgb_rankndcg")


def is_count_objective(mode_or_family: Optional[str]) -> bool:
    """Return True when the objective/family models non-negative hit counts (Poisson/ExtraTrees)."""
    val = str(mode_or_family or "").strip().lower()
    return val in COUNT_OBJECTIVE_FAMILIES or val.endswith("_poisson")


def resolve_early_stopping_rounds(
    model_family: Optional[str] = None,
    explicit_rounds: Optional[Any] = None,
) -> int:
    """Resolve canonical early_stopping_rounds across Inner CV and Outer/Final train.
    (Chuẩn hóa early_stopping_rounds đồng nhất giữa Inner CV và Outer/Final train.)
    """
    if explicit_rounds is not None:
        try:
            val = int(explicit_rounds)
            if val > 0:
                return val
        except (TypeError, ValueError):
            pass
    return 40 if is_count_objective(model_family) else 25


def objective_mode_for_family(model_family: Optional[str]) -> str:
    """Map canonical model_family to canonical objective_mode."""
    fam = str(model_family or "xgb_binary").strip().lower()
    if fam == "xgb_rankpair":
        return "rank_pairwise"
    if fam == "xgb_rankndcg":
        return "rank_ndcg"
    if is_count_objective(fam):
        return "poisson"
    return "binary"


def get_available_families(allowlist: Optional[Sequence[str]] = None) -> List[str]:
    """Probe installed ML libraries safely (offline-safe) and filter by optional allowlist.
    (Kiểm tra an toàn thư viện cài đặt; nếu allowlist là [] thì quay về họ xgb_* legacy.)
    """
    available = set()
    try:
        import xgboost  # noqa: F401
        available.update({"xgb_poisson", "xgb_rankpair", "xgb_rankndcg", "xgb_binary"})
    except Exception:
        pass
    try:
        import lightgbm  # noqa: F401
        available.add("lgbm_poisson")
    except Exception:
        pass
    try:
        import catboost  # noqa: F401
        available.add("catboost_poisson")
    except Exception:
        pass
    try:
        from sklearn.ensemble import ExtraTreesRegressor  # noqa: F401
        available.add("extra_trees")
    except Exception:
        pass

    if allowlist is not None:
        if len(allowlist) == 0:
            # R4-4 Kill-switch: empty allowlist reverts to legacy xgb_* only
            return [f for f in LEGACY_XGB_FAMILIES if f in available]
        allowed_set = {str(f).strip().lower() for f in allowlist if str(f).strip()}
        return [f for f in ALL_MODEL_FAMILIES if f in available and f in allowed_set]

    return [f for f in ALL_MODEL_FAMILIES if f in available]


class MultiFamilyModelAdapter:
    """Unified sklearn/joblib-serializable wrapper across SOTA tabular model families."""

    def __init__(
        self,
        model_family: str = "xgb_binary",
        random_state: int = 42,
        n_jobs: int = 1,
        **params: Any,
    ):
        self.model_family = str(model_family or "xgb_binary").strip().lower()
        self.random_state = int(random_state)
        self.n_jobs = max(1, int(n_jobs))
        self.params: Dict[str, Any] = dict(params)
        self.estimator_: Any = None
        self._feature_names: List[str] = []
        self.objective_mode: str = objective_mode_for_family(self.model_family)
        self.best_iteration: Optional[int] = None

    @property
    def feature_names(self) -> List[str]:
        return list(self._feature_names)

    @property
    def feature_names_in_(self) -> np.ndarray:
        return np.asarray(self._feature_names, dtype=object)

    @property
    def is_xgb_native(self) -> bool:
        return self.model_family in ("xgb_binary", "xgb_poisson")

    @property
    def feature_importances_(self) -> Dict[str, float]:
        """Return feature importance dict across all supported families without .get_booster()."""
        names = list(self._feature_names)
        if self.estimator_ is None or not names:
            return {}
        try:
            if hasattr(self.estimator_, "get_feature_importance"):
                vals = np.asarray(self.estimator_.get_feature_importance(), dtype=float)
            elif hasattr(self.estimator_, "feature_importances_"):
                vals = np.asarray(self.estimator_.feature_importances_, dtype=float)
            elif hasattr(self.estimator_, "ranker_") and hasattr(self.estimator_.ranker_, "feature_importances_"):
                vals = np.asarray(self.estimator_.ranker_.feature_importances_, dtype=float)
            else:
                return {}
            return {str(c): float(v) for c, v in zip(names, vals)}
        except Exception:
            return {}

    def _align_X(self, X: Any) -> pd.DataFrame:
        if isinstance(X, pd.DataFrame):
            work = X.copy()
        else:
            arr = np.asarray(X, dtype=np.float64)
            cols = self._feature_names if len(self._feature_names) == arr.shape[1] else [f"f_{i}" for i in range(arr.shape[1])]
            work = pd.DataFrame(arr, columns=cols)
        if self._feature_names:
            work = work.reindex(columns=self._feature_names, fill_value=0.0)
        return work.apply(pd.to_numeric, errors="coerce").fillna(0.0).astype(np.float64)

    def fit(
        self,
        X: Any,
        y: Any,
        eval_set: Optional[List[tuple]] = None,
        sample_weight: Optional[np.ndarray] = None,
        dates: Optional[np.ndarray] = None,
        eval_dates: Optional[np.ndarray] = None,
        feature_weights: Optional[np.ndarray] = None,
    ) -> "MultiFamilyModelAdapter":
        if isinstance(X, pd.DataFrame):
            self._feature_names = [str(c) for c in X.columns]
        else:
            arr_tmp = np.asarray(X)
            self._feature_names = [f"f_{i}" for i in range(arr_tmp.shape[1])]

        X_tr = self._align_X(X)
        y_arr = np.asarray(y, dtype=np.float64)
        has_eval = bool(eval_set and len(eval_set) > 0 and len(eval_set[0][0]) > 0)
        X_ev = self._align_X(eval_set[0][0]) if has_eval else None
        y_ev = np.asarray(eval_set[0][1], dtype=np.float64) if has_eval else None

        max_depth = int(self.params.get("max_depth") or 3)
        lr = float(self.params.get("learning_rate") or self.params.get("lr") or 0.05)
        subsample = float(self.params.get("subsample") or self.params.get("sub") or 0.8)
        colsample = float(self.params.get("colsample_bytree") or self.params.get("col") or 0.7)
        reg_lambda = float(self.params.get("reg_lambda") or self.params.get("lambda") or 3.0)
        min_child = int(self.params.get("min_child_weight") or 20)
        n_estimators = int(self.params.get("n_estimators") or 220)
        fam = self.model_family
        es_rounds = resolve_early_stopping_rounds(fam, self.params.get("early_stopping_rounds"))

        if fam == "lgbm_poisson":
            from lightgbm import LGBMRegressor, early_stopping

            num_leaves = max(2, min(31, 2 ** max(1, min(max_depth, 5))))
            est = LGBMRegressor(
                objective="poisson",
                n_estimators=n_estimators,
                max_depth=max_depth,
                num_leaves=num_leaves,
                learning_rate=lr,
                min_child_samples=max(10, min_child),
                subsample=subsample,
                subsample_freq=1,
                colsample_bytree=colsample,
                reg_lambda=reg_lambda,
                random_state=self.random_state,
                n_jobs=self.n_jobs,
                verbose=-1,
            )
            fit_kw: Dict[str, Any] = {}
            if sample_weight is not None:
                fit_kw["sample_weight"] = np.asarray(sample_weight, dtype=np.float64)
            if has_eval and X_ev is not None and y_ev is not None:
                fit_kw["eval_set"] = [(X_ev, np.maximum(0.0, y_ev))]
                fit_kw["callbacks"] = [early_stopping(es_rounds, verbose=False)]
            est.fit(X_tr, np.maximum(0.0, y_arr), **fit_kw)
            self.estimator_ = est
            self.best_iteration = getattr(est, "best_iteration_", n_estimators)

        elif fam == "catboost_poisson":
            from catboost import CatBoostRegressor

            est = CatBoostRegressor(
                loss_function="Poisson",
                iterations=n_estimators,
                depth=max(2, min(6, max_depth)),
                learning_rate=lr,
                l2_leaf_reg=max(1.0, reg_lambda),
                random_seed=self.random_state,
                thread_count=self.n_jobs,
                allow_writing_files=False,
                verbose=0,
            )
            fit_kw = {}
            if sample_weight is not None:
                fit_kw["sample_weight"] = np.asarray(sample_weight, dtype=np.float64)
            if has_eval and X_ev is not None and y_ev is not None:
                fit_kw["eval_set"] = (X_ev, np.maximum(0.0, y_ev))
                fit_kw["early_stopping_rounds"] = es_rounds
            est.fit(X_tr, np.maximum(0.0, y_arr), **fit_kw)
            self.estimator_ = est
            self.best_iteration = est.get_best_iteration() if hasattr(est, "get_best_iteration") else n_estimators

        elif fam == "extra_trees":
            from sklearn.ensemble import ExtraTreesRegressor

            est = ExtraTreesRegressor(
                n_estimators=max(50, min(250, n_estimators)),
                max_depth=max(3, min(8, max_depth + 2)),
                min_samples_leaf=max(10, min_child),
                max_features=max(0.2, min(1.0, colsample)),
                random_state=self.random_state,
                n_jobs=self.n_jobs,
            )
            fit_kw = {}
            if sample_weight is not None:
                fit_kw["sample_weight"] = np.asarray(sample_weight, dtype=np.float64)
            est.fit(X_tr, np.maximum(0.0, y_arr), **fit_kw)
            self.estimator_ = est
            self.best_iteration = getattr(est, "n_estimators", n_estimators)

        elif fam == "xgb_poisson":
            import xgboost as xgb

            xgb_kw: Dict[str, Any] = {
                "objective": "count:poisson",
                "n_estimators": n_estimators,
                "max_depth": max_depth,
                "learning_rate": lr,
                "subsample": subsample,
                "colsample_bytree": colsample,
                "reg_lambda": reg_lambda,
                "min_child_weight": min_child,
                "random_state": self.random_state,
                "n_jobs": self.n_jobs,
                "nthread": self.n_jobs,
                "tree_method": "hist",
            }
            if has_eval:
                xgb_kw["early_stopping_rounds"] = es_rounds
            est = xgb.XGBRegressor(**xgb_kw)
            fit_kw = {"verbose": False}
            if sample_weight is not None:
                fit_kw["sample_weight"] = np.asarray(sample_weight, dtype=np.float64)
            if feature_weights is not None and len(feature_weights) == X_tr.shape[1]:
                est.set_params(feature_weights=feature_weights)
            if has_eval and X_ev is not None and y_ev is not None:
                fit_kw["eval_set"] = [(X_ev, np.maximum(0.0, y_ev))]
            est.fit(X_tr, np.maximum(0.0, y_arr), **fit_kw)
            self.estimator_ = est
            self.best_iteration = getattr(est, "best_iteration", n_estimators)

        elif fam in ("xgb_rankpair", "xgb_rankndcg"):
            from src.strategy.trainers.daily_ranker import DailyRankerClassifierAdapter

            rk_mode = "rank_pairwise" if fam == "xgb_rankpair" else "rank_ndcg"
            rk_kw: Dict[str, Any] = {
                "n_estimators": n_estimators,
                "max_depth": max_depth,
                "learning_rate": lr,
                "subsample": subsample,
                "colsample_bytree": colsample,
                "reg_lambda": reg_lambda,
                "min_child_weight": min_child,
                "random_state": self.random_state,
                "n_jobs": self.n_jobs,
                "nthread": self.n_jobs,
            }
            if has_eval:
                rk_kw["early_stopping_rounds"] = es_rounds
            est = DailyRankerClassifierAdapter(
                objective_mode=rk_mode,
                eval_metric=str(self.params.get("eval_metric") or "ndcg@5"),
                **rk_kw,
            )
            est.fit(
                X_tr,
                np.maximum(0.0, y_arr),
                dates=dates,
                eval_set=[(X_ev, np.maximum(0.0, y_ev))] if has_eval else None,
                eval_dates=eval_dates if has_eval else None,
                sample_weight=sample_weight,
                feature_weights=feature_weights,
                verbose=False,
            )
            self.estimator_ = est
            self.best_iteration = getattr(est, "best_iteration", n_estimators)

        else:  # xgb_binary
            import xgboost as xgb

            y_bin = (y_arr > 0).astype(int)
            pos = int(y_bin.sum())
            neg = max(0, len(y_bin) - pos)
            spw = float(self.params.get("scale_pos_weight") or (neg / pos if pos > 0 else 1.0))
            eval_metric = "aucpr" if (has_eval and y_ev is not None and len(np.unique((y_ev > 0).astype(int))) >= 2) else "logloss"
            xgb_kw = {
                "n_estimators": n_estimators,
                "max_depth": max_depth,
                "learning_rate": lr,
                "subsample": subsample,
                "colsample_bytree": colsample,
                "reg_lambda": reg_lambda,
                "min_child_weight": min_child,
                "scale_pos_weight": spw,
                "eval_metric": eval_metric,
                "random_state": self.random_state,
                "n_jobs": self.n_jobs,
                "nthread": self.n_jobs,
            }
            if has_eval:
                xgb_kw["early_stopping_rounds"] = es_rounds
            est = xgb.XGBClassifier(**xgb_kw)
            fit_kw = {"verbose": False}
            if sample_weight is not None:
                fit_kw["sample_weight"] = np.asarray(sample_weight, dtype=np.float64)
            if feature_weights is not None and len(feature_weights) == X_tr.shape[1]:
                est.set_params(feature_weights=feature_weights)
            if has_eval and X_ev is not None and y_ev is not None:
                fit_kw["eval_set"] = [(X_ev, (y_ev > 0).astype(int))]
            est.fit(X_tr, y_bin, **fit_kw)
            self.estimator_ = est
            self.best_iteration = getattr(est, "best_iteration", n_estimators)

        return self

    def predict_raw(self, X: Any) -> np.ndarray:
        """Predict raw scores deterministically (R4-5: single-thread predict for reproducibility)."""
        if self.estimator_ is None:
            raise RuntimeError("MultiFamilyModelAdapter chưa được fit trước khi predict.")
        X_in = self._align_X(X)

        if self.model_family == "catboost_poisson":
            return np.asarray(self.estimator_.predict(X_in, thread_count=1), dtype=np.float64)

        if self.model_family in ("lgbm_poisson", "extra_trees"):
            try:
                if hasattr(self.estimator_, "set_params"):
                    self.estimator_.set_params(n_jobs=1)
            except Exception:
                pass
            return np.asarray(self.estimator_.predict(X_in), dtype=np.float64)

        if self.model_family == "xgb_poisson":
            try:
                if hasattr(self.estimator_, "set_params"):
                    self.estimator_.set_params(n_jobs=1, nthread=1)
            except Exception:
                pass
            return np.asarray(self.estimator_.predict(X_in), dtype=np.float64)

        if hasattr(self.estimator_, "predict_raw"):
            return np.asarray(self.estimator_.predict_raw(X_in), dtype=np.float64)

        # xgb_binary fallback: return class-1 probabilities as raw score
        probs = np.asarray(self.estimator_.predict_proba(X_in), dtype=np.float64)
        return probs[:, 1] if probs.ndim == 2 else probs

    def predict_proba(self, X: Any) -> np.ndarray:
        """Predict 2-column calibrated/bounded probabilities in (0, 1).
        Poisson/count families use exact p = 1 - exp(-clip(lambda_hat, 0, 20)).
        """
        if self.estimator_ is None:
            raise RuntimeError("MultiFamilyModelAdapter chưa được fit trước khi predict_proba.")
        X_in = self._align_X(X)

        if is_count_objective(self.model_family):
            raw = self.predict_raw(X_in)
            lam = np.clip(raw, 0.0, 20.0)
            p1 = np.clip(1.0 - np.exp(-lam), 1e-6, 1.0 - 1e-6)
            return np.column_stack([1.0 - p1, p1])

        probs = np.asarray(self.estimator_.predict_proba(X_in), dtype=np.float64)
        if probs.ndim == 1:
            p1 = np.clip(probs, 1e-6, 1.0 - 1e-6)
            return np.column_stack([1.0 - p1, p1])
        p1 = np.clip(probs[:, 1], 1e-6, 1.0 - 1e-6)
        return np.column_stack([1.0 - p1, p1])

    def predict(self, X: Any) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)
