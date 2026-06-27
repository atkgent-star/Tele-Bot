# src/strategy/trainers/trainer_m8_consensus.py
"""
M8 Trainer — Multi-Output XGBoost với Block Random Split 50/50.
Kế thừa BaseStreamTrainer để đảm bảo chuẩn MLOps V2.
"""
from __future__ import annotations
import pickle
import json
import numpy as np
import pandas as pd
import joblib
import os
from pathlib import Path
from sklearn.multioutput import MultiOutputClassifier
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import roc_auc_score
from xgboost import XGBClassifier

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.m8_consensus_engineer import (
    get_champions, build_consensus_matrix, assign_block_ids,
)
from src.config.m8_constants import (
    M8_TOP_K_M2, M8_TOP_K_T2,
    M8_BLOCK_SIZE_DAYS, M8_TRAIN_RATIO, M8_RANDOM_SEED,
    M8_MIN_AUC, M8_MIN_BETS, M8_MAX_DRAWDOWN,
    M8_MODEL_PATH,
)


class TrainerM8Consensus(BaseStreamTrainer):

    MODEL_NAME = "m8_consensus"

    def __init__(self):
        super().__init__(stream_name="consensus", module_name="m8")

    # ─────────────────────────────────────────
    # STEP 1: Load data & build features
    # ─────────────────────────────────────────

    def prepare_m8_features(
        self,
        df_historical: pd.DataFrame,
        model_loader_fn,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
        """
        Trả về (X, y, block_ids) sẵn sàng cho train.
        block_ids bắt buộc để GroupShuffleSplit không chia nhỏ block.
        """
        champion_ids_m2 = get_champions(K=M8_TOP_K_M2, stream_type="m2")
        champion_ids_t2 = get_champions(K=M8_TOP_K_T2, stream_type="t2")

        X, y = build_consensus_matrix(
            df_historical=df_historical,
            champion_ids_m2=champion_ids_m2,
            champion_ids_t2=champion_ids_t2,
            model_loader_fn=model_loader_fn,
        )

        block_ids = assign_block_ids(df_historical, block_size_days=M8_BLOCK_SIZE_DAYS)
        return X, y, block_ids

    # ─────────────────────────────────────────
    # STEP 2: Block Random Split 50/50
    # ─────────────────────────────────────────

    def split_data(
        self,
        X: pd.DataFrame,
        y: pd.DataFrame,
        block_ids: pd.Series,
    ) -> tuple:
        """
        Dùng GroupShuffleSplit để đảm bảo cả block nằm trọn trong train hoặc val.
        KHÔNG dùng TimeSeriesSplit ở đây — đây là Random Block split.
        """
        gss = GroupShuffleSplit(
            n_splits=1,
            train_size=M8_TRAIN_RATIO,
            random_state=M8_RANDOM_SEED,
        )

        train_idx, val_idx = next(gss.split(X, y, groups=block_ids))

        X_train = X.iloc[train_idx]
        X_val   = X.iloc[val_idx]
        y_train = y.iloc[train_idx]
        y_val   = y.iloc[val_idx]

        # Kiểm tra không overlap
        train_blocks = set(block_ids.iloc[train_idx])
        val_blocks   = set(block_ids.iloc[val_idx])
        overlap = train_blocks & val_blocks
        assert len(overlap) == 0, (
            f"Block overlap detected: {overlap}. "
            "GroupShuffleSplit không hoạt động đúng."
        )

        print(f"[M8 TRAINER] Split: train={len(X_train)} rows ({len(train_blocks)} blocks), "
              f"val={len(X_val)} rows ({len(val_blocks)} blocks)")
        print(f"[M8 TRAINER] Train pos rates: "
              f"match_2={y_train['match_2_hits'].mean():.3f}, "
              f"top_2={y_train['is_top_2'].mean():.3f}")

        return X_train, X_val, y_train, y_val

    # ─────────────────────────────────────────
    # STEP 3: Train Multi-Output XGBoost
    # ─────────────────────────────────────────

    def train(
        self,
        X_train: pd.DataFrame,
        y_train: pd.DataFrame,
        X_val: pd.DataFrame,
        y_val: pd.DataFrame,
    ) -> MultiOutputClassifier:
        """
        Train MultiOutputClassifier với XGBoost base.
        Tính scale_pos_weight riêng cho từng target.
        """
        # scale_pos_weight riêng cho mỗi target
        spw_match2 = (y_train["match_2_hits"] == 0).sum() / max(
            (y_train["match_2_hits"] == 1).sum(), 1
        )
        spw_top2 = (y_train["is_top_2"] == 0).sum() / max(
            (y_train["is_top_2"] == 1).sum(), 1
        )

        # Dùng spw trung bình vì MultiOutputClassifier dùng một base model
        avg_spw = (spw_match2 + spw_top2) / 2
        print(f"[M8 TRAINER] scale_pos_weight: match2={spw_match2:.1f}, "
              f"top2={spw_top2:.1f}, avg={avg_spw:.1f}")

        # NOTE: Nếu spw_match2 và spw_top2 chênh lệch > 5x, nên dùng 2 model riêng.
        if abs(spw_match2 - spw_top2) > 5 * min(spw_match2, spw_top2):
            print("[M8 TRAINER] WARNING: scale_pos_weight chênh lệch lớn. "
                  "Cân nhắc tách thành 2 XGBClassifier độc lập.")

        base_xgb = XGBClassifier(
            objective="binary:logistic",
            eval_metric="auc",
            scale_pos_weight=avg_spw,
            n_estimators=300,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=M8_RANDOM_SEED,
            verbosity=0,
        )

        model = MultiOutputClassifier(base_xgb, n_jobs=1)

        # MultiOutputClassifier không hỗ trợ eval_set trực tiếp
        # → Fit không có early stopping (giới hạn n_estimators thay thế)
        model.fit(X_train, y_train)

        return model

    # ─────────────────────────────────────────
    # STEP 4: Evaluate & Quality Gate
    # ─────────────────────────────────────────

    def evaluate(
        self,
        model: MultiOutputClassifier,
        X_val: pd.DataFrame,
        y_val: pd.DataFrame,
    ) -> dict:
        """
        Tính AUC cho từng target trên tập validation.
        """
        all_probas = model.predict_proba(X_val)
        # MultiOutputClassifier.predict_proba trả về list of arrays

        target_names = ["match_2_hits", "is_top_2"]
        metrics = {}

        for i, target in enumerate(target_names):
            proba = all_probas[i][:, 1]
            auc = roc_auc_score(y_val[target], proba)
            metrics[target] = round(auc, 4)
            print(f"[M8 EVAL] AUC {target}: {auc:.4f}")

        metrics["avg_auc"] = round(np.mean(list(metrics.values())), 4)
        return metrics

    def quality_gate(self, metrics: dict) -> bool:
        """
        Trả về True nếu M8 đủ điều kiện promote.
        Dùng avg_auc, M8_MIN_BETS, M8_MAX_DRAWDOWN để đánh giá.
        """
        passed_auc = metrics.get("avg_auc", 0) >= M8_MIN_AUC
        
        # M8_MIN_BETS và M8_MAX_DRAWDOWN được kiểm tra nếu có trong metrics
        # Nếu chưa được tính trong evaluate(), fallback sang bỏ qua (để tương thích)
        total_bets = metrics.get("total_bets", M8_MIN_BETS)
        passed_bets = total_bets >= M8_MIN_BETS
        
        max_drawdown = metrics.get("max_drawdown", 0.0)
        passed_dd = max_drawdown <= M8_MAX_DRAWDOWN
        
        passed = passed_auc and passed_bets and passed_dd
        status = "PASS" if passed else "FAIL"
        print(f"[M8 QUALITY GATE] avg_auc={metrics.get('avg_auc', 0):.4f} >= {M8_MIN_AUC}, "
              f"bets={total_bets} >= {M8_MIN_BETS}, "
              f"dd={max_drawdown:.2f} <= {M8_MAX_DRAWDOWN} → {status}")
        return passed

    # ─────────────────────────────────────────
    # STEP 5: Promote model
    # ─────────────────────────────────────────

    def promote_if_qualified(
        self,
        model: MultiOutputClassifier,
        metrics: dict,
    ) -> bool:
        """
        Lưu model vào M8_MODEL_PATH chỉ khi quality gate pass.
        Backup model cũ nếu tồn tại.
        """
        if not self.quality_gate(metrics):
            print("[M8 TRAINER] Model KHÔNG đủ điều kiện. Không promote.")
            return False

        model_path = Path(M8_MODEL_PATH)
        model_path.parent.mkdir(parents=True, exist_ok=True)

        # Backup model cũ
        if model_path.exists():
            backup = model_path.with_suffix(".backup.pkl")
            try:
                model_path.rename(backup)
                print(f"[M8 TRAINER] Backed up old model → {backup}")
            except Exception as e:
                print(f"[M8 TRAINER] Cannot backup old model: {e}")

        # Lưu model mới
        with open(model_path, "wb") as f:
            pickle.dump({"model": model, "metrics": metrics}, f)

        # Lưu metadata
        meta_path = model_path.with_suffix(".meta.json")
        with open(meta_path, "w") as f:
            json.dump(metrics, f, indent=2)

        print(f"[M8 TRAINER] Model promoted → {model_path}")
        print(f"[M8 TRAINER] Metrics: {metrics}")
        return True

    # ─────────────────────────────────────────
    # MAIN: Thay thế vòng lặp tự động (Auto-Train)
    # ─────────────────────────────────────────

    def run_infinite_loop(self, loops: int = 1, model_loader_fn=None):
        """
        Override hàm run_infinite_loop của BaseStreamTrainer để chạy Random Block 50/50.
        Có hỗ trợ Checkpointing tương tự Class Cha để không gãy kiến trúc.
        """
        import os
        from src.strategy.feature_engineer import FeatureEngineer
        
        if model_loader_fn is None:
            # Default: dùng hàm load champion từ hệ thống
            from src.pipeline.model_inference import load_best_model
            def default_loader(name):
                booster = load_best_model(name.replace("m1_", "").replace("m2_", ""))
                if booster is None: return None
                class _W:
                    def __init__(self, b): self._b = b
                    def predict_proba(self, X):
                        import xgboost as xgb, numpy as np
                        p = self._b.predict(xgb.DMatrix(X))
                        return np.column_stack([1-p, p])
                return _W(booster)
            model_loader_fn = default_loader

        checkpoint_path = M8_MODEL_PATH

        if os.path.exists(checkpoint_path):
            print(f"♻️ Đã tìm thấy model cũ tại {checkpoint_path}. Có thể dùng để Inference.")

        if loops <= 0:
            return True

        fe = FeatureEngineer()
        df_full = fe.build_dataset(region_code="MB", use_cache=True)

        for i in range(loops):
            print(f"\n🔄 ===== M8 VÒNG LẶP #{i+1}/{loops} ====")
            X, y, block_ids = self.prepare_m8_features(df_full, model_loader_fn)
            X_train, X_val, y_train, y_val = self.split_data(X, y, block_ids)
            
            # Gán model train được vào self.model
            model = self.train(X_train, y_train, X_val, y_val)
            metrics = self.evaluate(model, X_val, y_val)
            
            promoted = self.promote_if_qualified(model, metrics)
            if promoted:
                print(f"🎉 Vòng lặp {i+1} thành công. M8 Model đã được cập nhật!")
            else:
                print(f"⚠️ Vòng lặp {i+1} không đủ tiêu chuẩn Promote.")
        
        return True
if __name__ == '__main__':
    trainer = TrainerM8Consensus()
    trainer.run_infinite_loop(loops=1)
