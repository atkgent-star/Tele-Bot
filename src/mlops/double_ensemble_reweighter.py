"""
DoubleEnsemble Sample Reweighter theo Microsoft Qlib & TRA (KDD 2021).
H-value: Sample không học được qua T vòng boosting = Irreducible Noise -> hạ weight.
DinhSo: Ngày lễ/Tết/sự kiện đặc biệt thường là Irreducible Noise.
"""
from typing import List, Tuple, Any, Optional, Union
import os
import numpy as np
import pandas as pd
from scipy.stats import rankdata
import joblib

from src.mlops.artifact_naming import double_ensemble_artifact_path


class DoubleEnsembleSampleReweighter:
    """
    DoubleEnsemble: Sample Reweighting (SR) + Feature Selection (FS).
    Tối ưu hóa khả năng chống suy giảm (Anti-Decay) của Champion qua thời gian.
    """

    def __init__(
        self,
        n_models: int = 6,
        alpha1: float = 1.0,
        alpha2: float = 1.0,
        bins_sr: int = 10,
        decay: float = 0.9,
    ):
        self.n_models = n_models
        self.alpha1 = alpha1
        self.alpha2 = alpha2
        self.bins_sr = bins_sr
        self.decay = decay

    def compute_sample_weights(self, loss_trajectories: np.ndarray) -> np.ndarray:
        """
        loss_trajectories: (n_samples, T_rounds) — MSE của từng sample qua T sub-models.
        Returns: sample_weights (n_samples,) cho XGBoost sample_weight param.
        """
        if loss_trajectories.ndim == 1:
            loss_trajectories = loss_trajectories[:, np.newaxis]

        n_samples, T = loss_trajectories.shape
        if n_samples == 0:
            return np.array([])
        if T == 0:
            return np.ones(n_samples)

        l_std = loss_trajectories.std(axis=0) + 1e-8
        l_norm = (loss_trajectories - loss_trajectories.mean(axis=0)) / l_std

        start_idx = max(1, int(0.1 * T))
        end_idx = max(1, int(0.9 * T))
        l_start = l_norm[:, :start_idx].mean(axis=1) if T > 1 else l_norm.squeeze()
        l_end = l_norm[:, end_idx:].mean(axis=1) if T > 1 else l_norm.squeeze()
        l_ensemble = loss_trajectories.mean(axis=1)

        ratio = np.where(np.abs(l_start) > 1e-8, l_end / (l_start + 1e-8), 1.0)
        h_value = (self.alpha1 * rankdata(l_ensemble) + self.alpha2 * rankdata(ratio)) / max(1, n_samples)
        h_max = h_value.max() if len(h_value) > 0 else 1.0
        h_value = h_value / (h_max + 1e-8)

        bins = np.digitize(h_value, np.linspace(0, 1, self.bins_sr + 1)[:-1])
        weights = np.ones(n_samples)
        for b in range(1, self.bins_sr + 1):
            mask = bins == b
            bh = float(h_value[mask].mean()) if mask.any() else 0.5
            weights[mask] = 1.0 / (self.decay ** (bh * 10) * bh + 0.1)

        mean_w = weights.mean()
        return weights / (mean_w if mean_w > 1e-8 else 1.0)


def predict_double_ensemble(
    sub_models: List[Tuple[Any, Any]],
    X_test: Any,
) -> np.ndarray:
    """
    Dự báo xác suất tổng hợp từ tập hợp các sub-models (H5 FIX).
    Mỗi sub-model là tuple (fitted_model, selected_features/indices).
    """
    if not sub_models:
        n_rows = len(X_test) if hasattr(X_test, "__len__") else 0
        return np.zeros(n_rows)

    if isinstance(X_test, pd.DataFrame):
        X_mat = X_test.values
    else:
        X_mat = np.asarray(X_test)

    preds_list = []
    for model, sel in sub_models:
        if sel is not None:
            if isinstance(sel, (list, np.ndarray)):
                X_sub = X_mat[:, sel]
            else:
                X_sub = X_mat
        else:
            X_sub = X_mat

        if hasattr(model, "predict_proba"):
            p = model.predict_proba(X_sub)
            p_val = p[:, 1] if p.ndim > 1 and p.shape[1] > 1 else p.ravel()
        else:
            p_val = model.predict(X_sub)

        preds_list.append(np.asarray(p_val, dtype=float))

    if not preds_list:
        return np.zeros(len(X_mat))

    # Trung bình xác suất từ 6 sub-models
    return np.mean(preds_list, axis=0)


def save_double_ensemble_artifact(
    sub_models: List[Tuple[Any, Any]],
    stream: str,
    fold_id: Union[int, str],
    feature_mask_hash: str,
    module: str = "MB",
    output_dir: str = "models_champion",
) -> str:
    """
    Lưu artifact DoubleEnsemble chuẩn format định danh có hash feature mask (H5 FIX).
    """
    os.makedirs(output_dir, exist_ok=True)
    out_path = double_ensemble_artifact_path(
        module=module,
        stream=stream,
        fold_id=fold_id,
        mask_hash=feature_mask_hash,
        base_dir=output_dir,
    )
    joblib.dump(sub_models, str(out_path), compress=3)
    return str(out_path)


def load_double_ensemble_artifact(filepath: str) -> List[Tuple[Any, Any]]:
    """
    Nạp danh sách sub-models từ file artifact.
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"DoubleEnsemble artifact not found: {filepath}")
    return joblib.load(filepath)
