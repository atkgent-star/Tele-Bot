import pandas as pd
import xgboost as xgb
from typing import Tuple, Dict
from scipy.stats import spearmanr
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.feature_engineer import FeatureEngineer

class TrainerMatch3(BaseStreamTrainer):
    """
    V3.0 Poisson Ranker cho Match3 (Đếm số lần xuất hiện của 3 chữ số).
    Huấn luyện trên không gian 1000 số (000-999).
    Objective: count:poisson | Metric: Spearman Rank Correlation.

    ⚠️ Đặc thù: Target là Count data — KHÔNG dùng XGBClassifier, KHÔNG clip về 0/1.
    """
    STREAM_NAME = "match3"

    def _make_inner_estimator(self, params: dict):
        params = dict(params)
        params.pop("scale_pos_weight", None)
        params["objective"] = "count:poisson"
        return xgb.XGBRegressor(**params)

    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name=self.STREAM_NAME, module_name=module_name)

    def get_min_pnl_to_promote(self) -> float:
        """Cho phép PnL âm vì tỷ lệ thắng Match3 tự nhiên rất thấp (-60% EV).
        Mục tiêu là chọn model có loss thấp nhất/Rank Correlation cao nhất."""
        return -999999999.0

    def _get_dataframe(self) -> pd.DataFrame:
        """Override: Load 1000 dòng/ngày."""
        return FeatureEngineer.build_3digit_dataset(region_code="MB", use_cache=True)

    def prepare_data(self, df: pd.DataFrame, target_col: str, fit_encoders: bool = True) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Override bắt buộc: Giữ nguyên Count target.
        Base class dùng np.clip(y, 0, 1) — sai hoàn toàn với Poisson.
        """
        features = self.get_features(df.columns.tolist())
        missing_cols = [col for col in features if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Thiếu các cột Feature sau: {missing_cols}")
            
        X = df[features].copy()
        X = pd.get_dummies(X).astype(float)
        if fit_encoders:
            self._match3_feature_columns = list(X.columns)
        else:
            fitted_columns = getattr(self, "_match3_feature_columns", None)
            if fitted_columns is None:
                raise RuntimeError("Match3 feature schema chưa được fit trên tập train.")
            X = X.reindex(columns=fitted_columns, fill_value=0.0)
        y = df[target_col].astype(float)   # Count: 0, 1, 2, 3... KHÔNG clip
        return X, y

    def train(self, X_train, y_train, X_val, y_val, loop_id: int = 0, sample_weight_train=None, **kwargs) -> Dict:
        """
        Override bắt buộc: Dùng XGBRegressor + Poisson objective.
        Base class dùng XGBClassifier → ValueError với objective Poisson.
        Metric: Spearman Rank Correlation thay AUC (AUC không có nghĩa với Count data).
        """


        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"🚀 Bắt đầu train nhánh [{self.module_name}_{self.stream_name}] với XGBRegressor (Poisson)...")
        
        params = self.get_hyperparams()
        existing_model = getattr(self, "model", None)
        
        self.model = xgb.XGBRegressor(
            objective="count:poisson",
            eval_metric="poisson-nloglik",
            n_estimators=params.get("n_estimators", 200),
            max_depth=params.get("max_depth", 3),
            learning_rate=params.get("learning_rate", 0.05),
            subsample=params.get("subsample", 0.8),
            colsample_bytree=params.get("colsample_bytree", 0.7),
            reg_lambda=params.get("reg_lambda", 2.0),
            reg_alpha=params.get("reg_alpha", 0.5),
            tree_method="hist",
            random_state=42 + loop_id,
            verbosity=0,
            n_jobs=4
        )
        
        fit_params = {
            'eval_set': [(X_val, y_val)],
            'verbose': False
        }
        
        if existing_model is not None and hasattr(existing_model, "get_booster"):
            try:
                fit_params['xgb_model'] = existing_model.get_booster()
                logger.info("🧠 Warm Start: Tiếp tục học từ Memory trước đó (Checkpoint)!")
            except Exception as e:
                logger.warning(f"Không thể warm start: {e}")

        try:
            self.model.fit(X_train, y_train, **fit_params)
        except ValueError as e:
            if "feature_names mismatch" in str(e) and 'xgb_model' in fit_params:
                logger.warning(f"⚠️ Feature mismatch với Checkpoint cũ. Lỗi: {e}")
                del fit_params['xgb_model']
                self.model.fit(X_train, y_train, **fit_params)
            else:
                raise e
        val_preds = self.model.predict(X_val)
        corr, _ = spearmanr(val_preds, y_val)
        if pd.isna(corr):
            corr = 0.0
            
        return {
            "val_auc": max(corr, 0),
            "val_metric_name": "spearman_rank",
            "val_log_loss": 0,
        }
        
    def predict_proba(self, X: pd.DataFrame) -> pd.Series:
        """
        Override: XGBRegressor dùng predict() trả về 1D array thay vì predict_proba() 2D.
        Cả BaseStreamTrainer inference và pipeline đều expect 1D array.
        """
        if self.model is None:
            raise ValueError("Mô hình chưa được khởi tạo!")
            
        features = self.get_features(X.columns.tolist())
        X_infer = X[features].copy()
        # Đảm bảo format đồng nhất với lúc train (float)
        try:
            X_infer = X_infer.astype(float)
        except Exception:
            X_infer = pd.get_dummies(X_infer).astype(float)
            
        # Đảm bảo khớp với model's feature_names
        if self.model and hasattr(self.model, "feature_names_in_"):
            expected_cols = self.model.feature_names_in_
            X_infer = X_infer.reindex(columns=expected_cols, fill_value=0)
                
        # Trả về 1D array lambda (expected counts)
        return self.model.predict(X_infer)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", type=str, default="m1", help="m1, m2 or m3")
    parser.add_argument("--loops", type=int, default=1, help="(deprecated) kept for backward compat")
    parser.add_argument("--budget", type=float, default=0,
                        help="Time budget (giay). 0 = khong gioi han (n_folds=5, n_trials=50)")
    args = parser.parse_args()

    trainer = TrainerMatch3(module_name=args.module)
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
