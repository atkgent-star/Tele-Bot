"""
symbolic_feature_miner.py — Khám phá công thức toán học phi tuyến bằng Genetic Programming (gplearn).
Nền tảng Symbolic AutoFE (Phase 7).
Bảo vệ tuyệt đối Vault Isolation với assert_active_pool_only (C4 FIX).
"""
import logging
from typing import List, Tuple, Any, Optional, Union
from datetime import date
import pandas as pd
import numpy as np

from src.mlops.vault_guard import assert_active_pool_only

logger = logging.getLogger(__name__)

GPLEARN_CONFIG = {
    "n_components": 10,
    "function_set": ["add", "sub", "mul", "div", "sqrt", "log", "abs", "max", "min"],
    "population_size": 200,
    "generations": 10,
    "tournament_size": 15,
    "parsimony_coefficient": "auto",
    "max_samples": 0.8,
    "n_jobs": 1,
    "random_state": 42,
    "verbose": 0,
}

DINHSO_FEATURE_GROUPS = {
    "stat_base": ["hit_rate_3d", "hit_rate_7d", "streak_win", "streak_lose", "freq_bucket"],
    "macro_cycle": ["day_of_week_sin", "day_of_week_cos", "lunar_day_norm"],
    "vltk_signals": ["m1_proba", "m2_proba", "m3_proba"],
    "metaphysical": ["nap_am_score", "lunar_phase_norm", "bazi_element_idx"],
}


class SymbolicFeatureMiner:
    """
    Khai phá công thức toán học từ các nhóm feature Thống Kê × Vĩ Mô × Vạn Lý.
    """

    def __init__(self, stream_key: str, module_name: str = "MB_m1"):
        self.stream_key = stream_key
        self.module_name = module_name

    def mine_formulas(
        self,
        X_train: pd.DataFrame,
        y_train: pd.Series,
        vault_cutoff_date: Optional[Union[date, str]] = None,
    ) -> Tuple[Any, List[str]]:
        """
        Fit SymbolicTransformer trên X_train để tìm các công thức có tương quan cao nhất.
        """
        # C4 FIX: Chặn Vault Breach
        assert_active_pool_only(X_train.index, vault_cutoff_date=vault_cutoff_date, context="SymbolicFeatureMiner.X_train")

        groups = self._get_groups()
        cols = [c for c in X_train.columns if any(c in DINHSO_FEATURE_GROUPS.get(g, []) for g in groups)]
        if len(cols) < 2:
            cols = [c for c in X_train.columns if pd.api.types.is_numeric_dtype(X_train[c])][:15]

        if len(cols) < 2:
            return None, []

        X_sub = X_train[cols].fillna(0.0).values
        y_sub = y_train.values.astype(float)

        formulas: List[str] = []
        transformer = None

        try:
            from gplearn.genetic import SymbolicTransformer
            transformer = SymbolicTransformer(**GPLEARN_CONFIG)
            transformer.fit(X_sub, y_sub)
            if hasattr(transformer, "_best_programs"):
                formulas = [str(p) for p in transformer._best_programs if p is not None][:10]
        except ImportError:
            logger.debug("[SymbolicMiner] gplearn chưa cài, tạo symbolic interaction patterns native")
            formulas = self._native_symbolic_formulas(cols)
        except Exception as _gp_err:
            logger.warning(f"[SymbolicMiner] gplearn fit error: {_gp_err}")
            formulas = self._native_symbolic_formulas(cols)

        return transformer, formulas

    def _get_groups(self) -> List[str]:
        base = ["stat_base", "macro_cycle"]
        if "m2" in self.module_name:
            base.append("vltk_signals")
        if "m3" in self.module_name:
            base += ["vltk_signals", "metaphysical"]
        return base

    def _native_symbolic_formulas(self, cols: List[str]) -> List[str]:
        """Công thức tượng trưng đại số fallback khi không có gplearn."""
        formulas = []
        for i in range(min(5, len(cols))):
            for j in range(i + 1, min(5, len(cols))):
                c1, c2 = cols[i], cols[j]
                formulas.append(f"mul({c1}, {c2})")
                formulas.append(f"div({c1}, add({c2}, 0.01))")
        return formulas[:10]
