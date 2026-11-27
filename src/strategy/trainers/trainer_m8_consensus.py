from __future__ import annotations
# src/strategy/trainers/trainer_m8_consensus.py
"""
M8 Trainer — Multi-Output XGBoost với Block Random Split 50/50.
Kế thừa BaseStreamTrainer để đảm bảo chuẩn MLOps V2.
"""
import sys
import os
from pathlib import Path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../")))
import json
import numpy as np
import pandas as pd
import joblib
from sklearn.multioutput import MultiOutputClassifier
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import roc_auc_score
from xgboost import XGBClassifier

from src.config.gene_schema import INITIAL_BANKROLL

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.m8_consensus_engineer import (
    get_champions, build_consensus_matrix, assign_block_ids, FIXED_M8_FEATURE_COLUMNS,
)


class DualOutputXGBClassifier:
    """Wrapper dual-head XGBoost chuẩn joblib với scale_pos_weight độc lập cho match2 và top2."""

    def __init__(self, spw_match2: float = 1.0, spw_top2: float = 1.0, random_state: int = 42):
        self.spw_match2 = float(spw_match2)
        self.spw_top2 = float(spw_top2)
        self.random_state = int(random_state)
        self.feature_names_: list[str] = []
        self.estimators_: list[XGBClassifier] = []

    def fit(self, X: pd.DataFrame, y: pd.DataFrame):
        self.feature_names_ = list(X.columns) if hasattr(X, "columns") else []
        y_df = y if isinstance(y, pd.DataFrame) else pd.DataFrame(y, columns=["match_2_hits", "is_top_2"])
        y_m2 = (pd.to_numeric(y_df["match_2_hits"], errors="coerce").fillna(0) > 0).astype(int).values
        y_t2 = (pd.to_numeric(y_df["is_top_2"], errors="coerce").fillna(0) > 0).astype(int).values

        def _make_clf(spw: float) -> XGBClassifier:
            return XGBClassifier(
                objective="binary:logistic",
                eval_metric="auc",
                scale_pos_weight=spw,
                n_estimators=300,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                random_state=self.random_state,
                verbosity=0,
            )

        est_m2 = _make_clf(self.spw_match2).fit(X, y_m2)
        est_t2 = _make_clf(self.spw_top2).fit(X, y_t2)
        self.estimators_ = [est_m2, est_t2]
        return self

    def predict_proba(self, X) -> list[np.ndarray]:
        if self.feature_names_ and hasattr(X, "reindex"):
            X = X.reindex(columns=self.feature_names_, fill_value=0.0)
        return [est.predict_proba(X) for est in self.estimators_]
from src.config.m8_constants import (
    M8_TOP_K_M2, M8_TOP_K_T2,
    M8_BLOCK_SIZE_DAYS, M8_TRAIN_RATIO, M8_RANDOM_SEED,
    M8_MIN_AUC, M8_MIN_BETS, M8_MAX_DRAWDOWN,
    M8_MODEL_PATH,
)
from src.pipeline.model_inference import load_champion_by_filename
from src.mlops.caruana_ensemble_selector import CaruanaGreedySelector, EnsembleWeights


class TrainerM8Consensus(BaseStreamTrainer):

    MODEL_NAME = "m8_consensus"

    def __init__(self):
        super().__init__(stream_name="consensus", module_name="m8")

    def compute_optimal_ensemble_weights(
        self,
        champion_oof_preds: dict,
        y_true: np.ndarray,
        use_bagging: bool = True,
    ) -> EnsembleWeights:
        """
        Tính trọng số kết hợp tối ưu theo Caruana Greedy Selection (Phase 10).
        champion_oof_preds: {stream_key: OOF_preds} — True OOF.
        """
        selector = CaruanaGreedySelector(n_iterations=25, loss_fn="brier")
        if use_bagging and len(y_true) > 20:
            weights = selector.select_bagged(champion_oof_preds, y_true, n_bags=5, frac=0.8)
        else:
            weights = selector.select(champion_oof_preds, y_true)

        for m, w in zip(weights.model_names, weights.weights):
            print(f"[M8-Caruana] {m}: w={w:.3f} (selected {weights.n_selected_per_model.get(m, 0)}/25)")
        print(f"[M8-Caruana] Val Brier: {weights.val_loss_final:.6f}")
        return weights

    # ─────────────────────────────────────────
    # STEP 1: Load data & build features (Sprint 50 Swarm Upgrade)
    # ─────────────────────────────────────────

    def prepare_m8_features(
        self,
        df_historical: pd.DataFrame,
        model_loader_fn,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Trả về (X, y) sẵn sàng cho train từ Swarm Sub-Champions và Grand Champions.
        """
        try:
            from src.strategy.m8_consensus_engineer import get_consensus_agents
            swarm_agents = get_consensus_agents()
            champion_ids_m2 = [a["agent_id"] for a in swarm_agents if a.get("stream_name") == "match2"][:M8_TOP_K_M2]
            champion_ids_t2 = [a["agent_id"] for a in swarm_agents if a.get("stream_name") == "top2"][:M8_TOP_K_T2]
        except Exception as e:
            print(f"[M8 TRAINER] Warning loading swarm agents: {e}, fallback to get_champions")
            champion_ids_m2 = []
            champion_ids_t2 = []

        if not champion_ids_m2:
            try:
                champion_ids_m2 = get_champions(K=M8_TOP_K_M2, stream_type="m2")
            except Exception as e:
                print(f"[M8 TRAINER] ⚠️ Warning: M2 champions unavailable: {e}. M8 tiếp tục với các stream còn lại.")
                champion_ids_m2 = []

        if not champion_ids_t2:
            try:
                champion_ids_t2 = get_champions(K=M8_TOP_K_T2, stream_type="t2")
            except Exception as e:
                print(f"[M8 TRAINER] ⚠️ Warning: T2 champions unavailable: {e}. M8 tiếp tục với các stream còn lại.")
                champion_ids_t2 = []

        if not champion_ids_m2 and not champion_ids_t2:
            raise ValueError("[M8 TRAINER] ❌ Cả M2 và T2 đều không có Champion hợp lệ. Cần chạy WFO tạo Champion trước.")

        res = build_consensus_matrix(
            df_historical=df_historical,
            champion_ids_m2=champion_ids_m2,
            champion_ids_t2=champion_ids_t2,
            model_loader_fn=model_loader_fn,
        )
        if res is None:
            return None, None
        X, y = res

        return X, y

    # ─────────────────────────────────────────
    # STEP 2: Block Random Split 50/50 -> Walk-Forward Split
    # ─────────────────────────────────────────

    def split_data(
        self,
        X: pd.DataFrame,
        y: pd.DataFrame,
        df_historical: pd.DataFrame,
    ) -> tuple:
        """
        Dùng WFOSplitter để tránh target leakage.
        Lấy fold cuối cùng (gần nhất) làm validation.
        """
        from src.strategy.wfo_splitter import WFOSplitter
        
        splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=180)
        folds = list(splitter.split(df_historical))
        if not folds:
            raise ValueError("Không đủ dữ liệu cho WFO Folds.")
            
        last_fold = folds[-1]
        
        train_idx = last_fold.train_idx
        val_idx = last_fold.val_idx

        X_train = X.iloc[train_idx]
        X_val   = X.iloc[val_idx]
        y_train = y.iloc[train_idx]
        y_val   = y.iloc[val_idx]
        dates_val = df_historical.iloc[val_idx]["date"]

        print(f"[M8 TRAINER] WFO Split: train={len(X_train)} rows, val={len(X_val)} rows (OOS)")
        print(f"[M8 TRAINER] Train pos rates: "
              f"match_2={y_train['match_2_hits'].mean():.3f}, "
              f"top_2={y_train['is_top_2'].mean():.3f}")

        return X_train, X_val, y_train, y_val, dates_val

    # ─────────────────────────────────────────
    # STEP 3: Train Multi-Output XGBoost
    # ─────────────────────────────────────────

    def train(
        self,
        X_train: pd.DataFrame,
        y_train: pd.DataFrame,
        X_val: pd.DataFrame,
        y_val: pd.DataFrame,
        loop_id: int = 0,
        sample_weight_train=None,
        **kwargs
    ) -> DualOutputXGBClassifier:
        """
        Train DualOutputXGBClassifier với binarized targets và scale_pos_weight độc lập cho mỗi target.
        """
        y_m2_bin = (pd.to_numeric(y_train["match_2_hits"], errors="coerce").fillna(0) > 0).astype(int)
        y_t2_bin = (pd.to_numeric(y_train["is_top_2"], errors="coerce").fillna(0) > 0).astype(int)

        spw_match2 = float((y_m2_bin == 0).sum()) / max(int((y_m2_bin == 1).sum()), 1)
        spw_top2 = float((y_t2_bin == 0).sum()) / max(int((y_t2_bin == 1).sum()), 1)

        print(f"[M8 TRAINER] Independent scale_pos_weight: match2={spw_match2:.1f}, top2={spw_top2:.1f}")

        model = DualOutputXGBClassifier(
            spw_match2=spw_match2,
            spw_top2=spw_top2,
            random_state=M8_RANDOM_SEED,
        )
        model.fit(X_train, y_train)
        return model

    # ─────────────────────────────────────────
    # STEP 4: Evaluate & Quality Gate
    # ─────────────────────────────────────────

    def evaluate(
        self,
        model: DualOutputXGBClassifier,
        X_val: pd.DataFrame,
        y_val: pd.DataFrame,
        dates_val: pd.Series = None,
        X_train: pd.DataFrame = None,
    ) -> dict:
        """
        Tính AUC cho từng target trên tập validation và mô phỏng PnL.
        Ngưỡng p85 được tính từ X_train (OOS-clean) thay vì fit trên X_val.
        """
        all_probas = model.predict_proba(X_val)

        target_names = ["match_2_hits", "is_top_2"]
        metrics = {}

        for i, target in enumerate(target_names):
            proba = all_probas[i][:, 1]
            y_binary = (pd.to_numeric(y_val[target], errors="coerce").fillna(0) > 0).astype(int)
            auc = roc_auc_score(y_binary, proba) if len(np.unique(y_binary)) >= 2 else 0.5
            metrics[target] = round(float(auc), 4)
            print(f"[M8 EVAL] AUC {target}: {auc:.4f}")

        metrics["avg_auc"] = round(float(np.mean([metrics[t] for t in target_names])), 4)

        # Compute threshold from training predictions when provided (never leak X_val distribution into threshold)
        pred_m2 = all_probas[0][:, 1]
        if X_train is not None and len(X_train) > 0:
            train_m2 = model.predict_proba(X_train)[0][:, 1]
            threshold = float(np.percentile(train_m2, 85))
        else:
            threshold = 0.55
        metrics["threshold"] = round(threshold, 6)
        metrics["feature_columns"] = list(X_val.columns) if hasattr(X_val, "columns") else FIXED_M8_FEATURE_COLUMNS
        
        # Đơn vị: Lấy từ gene_schema
        bankroll = INITIAL_BANKROLL
        peak = bankroll
        bets = 0
        cost = 23.0
        win_payout = 80.0
        
        max_dd = 0.0
        current_l_streak = 0
        max_l_streak = 0
        
        audit_trades = []
        
        # Đảm bảo index trùng khớp
        dates_list = dates_val.tolist() if dates_val is not None else ["1970-01-01"] * len(pred_m2)
        hits_list = y_val["match_2_hits"].tolist()
        
        for i in range(len(pred_m2)):
            proba = float(pred_m2[i])
            allocated = proba > threshold
            hit = hits_list[i] > 0
            trade_pnl = 0
            
            if allocated:
                bets += 1
                if hit:
                    trade_pnl = (win_payout - cost)
                    bankroll += trade_pnl
                    current_l_streak = 0
                else:
                    trade_pnl = -cost
                    bankroll += trade_pnl
                    current_l_streak += 1
                    if current_l_streak > max_l_streak:
                        max_l_streak = current_l_streak
                    
                if bankroll > peak:
                    peak = bankroll
                else:
                    dd = (peak - bankroll) / peak if peak > 0 else 0
                    if dd > max_dd:
                        max_dd = dd
                        
            audit_trades.append({
                "date": str(dates_list[i]),
                "number": "combo_meta",
                "proba": round(proba, 4),
                "threshold": round(threshold, 4),
                "allocated": allocated,
                "hit": hit,
                "pnl": trade_pnl,
                "bankroll_before": bankroll - trade_pnl,
                "bankroll_after": bankroll,
                "drawdown_pct": round(max_dd, 4)
            })
                        
        metrics["total_bets"] = bets
        metrics["max_drawdown"] = round(max_dd, 4)
        metrics["max_lose_streak"] = max_l_streak
        metrics["survival_rate"] = 1.0 if max_dd < 1.0 else 0.0
        metrics["holdout_pnl"] = bankroll - INITIAL_BANKROLL
        
        print(f"[M8 SIMULATION] Bets: {bets}, Max DD: {max_dd:.2%}, Max L-Streak: {max_l_streak}, Final Bankroll: {bankroll:,.0f}k")
        
        # Stage audit log inside models_staging so unpromoted files do not pollute models_champion
        staging_dir = Path("models_staging")
        staging_dir.mkdir(parents=True, exist_ok=True)
        audit_path = staging_dir / "m8_consensus_oos_audit.jsonl"
        with open(audit_path, "w", encoding="utf-8") as f:
            header = {
                "_type":              "AUDIT_HEADER",
                "schema_version":     "v2.5_wfo",
                "n_rows_expected":    len(audit_trades),
                "n_bets_expected":    bets,
                "total_pnl_expected": metrics["holdout_pnl"],
                "stream":             self.stream_name,
                "created_at":         str(pd.Timestamp.now()),
            }
            f.write(json.dumps(header, ensure_ascii=False) + "\n")
            for trade in audit_trades:
                f.write(json.dumps(trade, ensure_ascii=False) + "\n")
                
        print(f"[M8 TRAINER] Wrote {len(audit_trades)} lines to {audit_path}")
        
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

        # Stage bundle into models_staging with _threshold.json for RGE/Cloud governance
        # (Đóng gói ứng viên vào models_staging kèm _threshold.json trước khi đưa vào Cloud/Live)
        ts = pd.Timestamp.now().strftime("%Y%m%d_%H%M%S")
        pnl_int = int(round(float(metrics.get("holdout_pnl", 0.0))))
        candidate_id = f"MB_m8_consensus_win_{pnl_int}_{ts}"
        staging_dir = Path("models_staging")
        staging_dir.mkdir(parents=True, exist_ok=True)
        staged_model_path = staging_dir / f"{candidate_id}.pkl"
        staged_thr_path = staging_dir / f"{candidate_id}_threshold.json"

        payload = {
            "model": model,
            "metrics": metrics,
            "feature_columns": metrics.get("feature_columns") or FIXED_M8_FEATURE_COLUMNS,
        }
        joblib.dump(payload, staged_model_path)
        thr_payload = {
            "candidate_id": candidate_id,
            "architecture": "M8Consensus",
            "stream": "m8_consensus",
            "module": "m8",
            "p_abs": float(metrics.get("threshold", 0.55)),
            "holdout_pnl": float(metrics.get("holdout_pnl", 0.0)),
            "avg_auc": float(metrics.get("avg_auc", 0.0)),
            "features": metrics.get("feature_columns") or FIXED_M8_FEATURE_COLUMNS,
            "settlement_version": "ONCE_PER_DAY",
        }
        staged_thr_path.write_text(json.dumps(thr_payload, indent=2), encoding="utf-8")

        # Lưu model mới bằng joblib tại M8_MODEL_PATH (Tương thích DualOutputXGBClassifier & runtime caller)
        joblib.dump(payload, model_path)

        # Lưu metadata
        meta_path = model_path.with_suffix(".meta.json")
        with open(meta_path, "w") as f:
            json.dump(metrics, f, indent=2)

        print(f"[M8 TRAINER] Model promoted → {model_path}")
        print(f"[M8 TRAINER] Metrics: {metrics}")

        # HOT-SWAP SIGNAL: Ghi marker để engine biết có champion mới → trigger inference ngầm (Không gửi Telegram spam)
        try:
            marker_path = "cache/models/.new_champion_ready"
            marker_data = {
                "stream": "m8_consensus",
                "champion_path": str(model_path),
                "oos_pnl": metrics.get("holdout_pnl", 0),
                "promoted_at": str(pd.Timestamp.now()),
            }
            with open(marker_path, "w", encoding="utf-8") as _mf:
                json.dump(marker_data, _mf)
            print(f"[HOT-SWAP] Signal written: {marker_path} → engine will update DB silently.")
        except Exception as _me:
            print(f"[HOT-SWAP] Không thể ghi marker: {_me}")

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
            # Default loader: nạp model bằng tên file đầy đủ từ models_champion/
            # get_champions() trả về tên file ngưyên vẹn, ví dụ: 'MB_m2_match2_win_362050.json'
            # load_champion_by_filename() dùng tên file đó để tìm trực tiếp trong models_champion/
            def default_loader(name):
                if not name.endswith('.json'):
                    name = name + '.json'
                booster = load_champion_by_filename(name)
                if booster is None:
                    return None
                class _BoosterWrapper:
                    def __init__(self, b): self._b = b
                    def predict_proba(self, X):
                        import xgboost as xgb, numpy as np
                        p = self._b.predict(xgb.DMatrix(X))
                        return np.column_stack([1 - p, p])
                return _BoosterWrapper(booster)
            model_loader_fn = default_loader

        from src.config.m8_constants import M8_LEADERBOARD_PATH
        if not os.path.exists(M8_LEADERBOARD_PATH):
            print(f"[SKIP] M8 requires Stage-1 holdout cache at {M8_LEADERBOARD_PATH}. Exiting gracefully.")
            import sys
            sys.exit(0)

        checkpoint_path = M8_MODEL_PATH

        if os.path.exists(checkpoint_path):
            print(f"[INFO] Found existing M8 model at {checkpoint_path}. Available for Inference.")


        if loops <= 0:
            return True

        fe = FeatureEngineer()
        df_full = fe.build_dataset(region_code="MB", use_cache=True)

        for i in range(loops):
            print(f"\n===== M8 VONG LAP #{i+1}/{loops} ====")
            X, y = self.prepare_m8_features(df_full, model_loader_fn)
            if X is None or y is None or len(X) == 0:
                # Graceful skip when no valid M2/T2 champions are loaded (Bỏ qua an toàn khi chưa có champion hợp lệ)
                print("[SKIP] M8: Không nạp được champion M2/T2 hợp lệ. Bỏ qua M8 Consensus an toàn (exit 0).")
                return True
            X_train, X_val, y_train, y_val, dates_val = self.split_data(X, y, df_full)
            
            # Gán model train được vào self.model
            model = self.train(X_train, y_train, X_val, y_val)
            metrics = self.evaluate(model, X_val, y_val, dates_val, X_train=X_train)
            
            promoted = self.promote_if_qualified(model, metrics)
            if promoted:
                print(f"Vòng lặp {i+1} thành công. M8 Model đã được cập nhật!")
            else:
                print(f"[WARNING] Vòng lặp {i+1} không đủ tiêu chuẩn Promote.")
        
        return True
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--module", type=str, default="m8", help="Module variant (ignored, for runner compatibility)")
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--budget", type=float, default=0)
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy (CLI compatibility)")
    args = parser.parse_args()

    trainer = TrainerM8Consensus()
    trainer.run_infinite_loop(loops=args.loops)

