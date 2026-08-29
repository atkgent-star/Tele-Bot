"""
Caruana Greedy Ensemble Selection (ICML 2004).
Tìm trọng số tối ưu w >= 0 và sum(w) = 1 không cần hyperparameter tuning phức tạp.
Hỗ trợ Bagged Ensemble Selection chống overfitting khi tập OOF / Validation nhỏ (H4 FIX).
"""
from typing import Dict, List, Any, Optional, Union
from dataclasses import dataclass
import numpy as np
import pandas as pd


@dataclass
class EnsembleWeights:
    model_names: List[str]
    weights: np.ndarray
    val_loss_final: float
    n_selected_per_model: Dict[str, int]


class CaruanaGreedySelector:
    """
    Thuật toán Caruana Greedy Ensemble Selection với sampling có hoàn lại (sampling with replacement).
    """

    def __init__(self, n_iterations: int = 25, loss_fn: str = "brier"):
        self.n_iterations = n_iterations
        self.loss_fn = loss_fn.lower()

    def select(
        self,
        oof_predictions: Dict[str, Any],
        y_true: Union[np.ndarray, pd.Series, List[float]],
    ) -> EnsembleWeights:
        """
        Chọn tham lam mô hình làm giảm loss tập validation nhiều nhất qua từng vòng lặp.
        """
        model_names = list(oof_predictions.keys())
        if not model_names:
            return EnsembleWeights(
                model_names=[],
                weights=np.array([]),
                val_loss_final=0.0,
                n_selected_per_model={},
            )

        y_arr = np.asarray(y_true, dtype=float).ravel()
        preds_matrix = np.column_stack([np.asarray(oof_predictions[m], dtype=float).ravel() for m in model_names])
        M = len(model_names)
        selection_counts = {m: 0 for m in model_names}
        ensemble_preds = np.zeros(len(y_arr))

        for s in range(1, self.n_iterations + 1):
            best_loss, best_idx = float("inf"), -1
            for m_idx in range(M):
                cand = (s - 1) / s * ensemble_preds + (1 / s) * preds_matrix[:, m_idx]
                loss = self._loss(cand, y_arr)
                if loss < best_loss:
                    best_loss, best_idx = loss, m_idx

            if best_idx >= 0:
                selection_counts[model_names[best_idx]] += 1
                ensemble_preds = (s - 1) / s * ensemble_preds + (1 / s) * preds_matrix[:, best_idx]

        weights = np.array([selection_counts[m] / self.n_iterations for m in model_names], dtype=float)
        final_loss = self._loss(ensemble_preds, y_arr)

        return EnsembleWeights(
            model_names=model_names,
            weights=weights,
            val_loss_final=final_loss,
            n_selected_per_model=selection_counts,
        )

    def select_bagged(
        self,
        oof_predictions: Dict[str, Any],
        y_true: Union[np.ndarray, pd.Series, List[float]],
        n_bags: int = 5,
        frac: float = 0.8,
        max_iter: Optional[int] = None,
    ) -> EnsembleWeights:
        """
        Bagged Caruana Greedy Selection (H4 FIX):
        Chạy ensemble selection trên nhiều tập con ngẫu nhiên (Bootstrap/Subsample) để chống overfit.
        """
        model_names = list(oof_predictions.keys())
        if not model_names:
            return EnsembleWeights(
                model_names=[],
                weights=np.array([]),
                val_loss_final=0.0,
                n_selected_per_model={},
            )

        y_arr = np.asarray(y_true, dtype=float).ravel()
        n_samples = len(y_arr)
        sub_size = max(10, int(n_samples * frac))
        iterations = max_iter or self.n_iterations

        bag_weights_list = []
        total_counts = {m: 0 for m in model_names}

        for bag_idx in range(n_bags):
            idx = np.random.choice(n_samples, size=sub_size, replace=False)
            bag_oof = {m: np.asarray(oof_predictions[m]).ravel()[idx] for m in model_names}
            bag_y = y_arr[idx]

            selector = CaruanaGreedySelector(n_iterations=iterations, loss_fn=self.loss_fn)
            ew = selector.select(bag_oof, bag_y)
            bag_weights_list.append(ew.weights)
            for m, count in ew.n_selected_per_model.items():
                total_counts[m] += count

        avg_weights = np.mean(bag_weights_list, axis=0)
        # Chuẩn hóa tổng trọng số về 1.0
        w_sum = avg_weights.sum()
        if w_sum > 1e-8:
            avg_weights = avg_weights / w_sum

        # Tính full validation loss với trọng số bagged
        preds_matrix = np.column_stack([np.asarray(oof_predictions[m], dtype=float).ravel() for m in model_names])
        full_ensemble_preds = preds_matrix @ avg_weights
        final_loss = self._loss(full_ensemble_preds, y_arr)

        return EnsembleWeights(
            model_names=model_names,
            weights=avg_weights,
            val_loss_final=final_loss,
            n_selected_per_model=total_counts,
        )

    def predict_weighted(
        self,
        oof_predictions: Dict[str, Any],
        weights: Union[np.ndarray, List[float], Dict[str, float]],
    ) -> np.ndarray:
        """
        Tổng hợp xác suất dự báo từ các model theo vector trọng số.
        """
        model_names = list(oof_predictions.keys())
        if not model_names:
            return np.array([])

        preds_matrix = np.column_stack([np.asarray(oof_predictions[m], dtype=float).ravel() for m in model_names])
        if isinstance(weights, dict):
            w_arr = np.array([weights.get(m, 0.0) for m in model_names], dtype=float)
        else:
            w_arr = np.asarray(weights, dtype=float)

        w_sum = w_arr.sum()
        if w_sum > 1e-8:
            w_arr = w_arr / w_sum

        return preds_matrix @ w_arr

    def _loss(self, preds: np.ndarray, y_true: np.ndarray) -> float:
        if self.loss_fn == "brier":
            return float(np.mean((preds - y_true) ** 2))
        eps = 1e-7
        p = np.clip(preds, eps, 1 - eps)
        return float(-np.mean(y_true * np.log(p) + (1 - y_true) * np.log(1 - p)))


# Alias tương thích ngược chống lỗi chính tả cũ (H4 FIX)
CasuanaGreedySelector = CaruanaGreedySelector
