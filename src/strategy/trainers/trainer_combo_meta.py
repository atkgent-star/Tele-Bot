import os
import json
import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from typing import Tuple
from datetime import datetime
from sklearn.metrics import roc_auc_score, log_loss

from src.utils.logger import get_logger
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.combo_feature_engineer import ComboFeatureEngineer
from src.strategy.combo_pnl_evaluator import evaluate_combo_pnl
from src.strategy.evolutionary_gym import get_payout_config
from src.strategy.purged_time_series_split import PurgedTimeSeriesSplit

logger = get_logger("trainer_combo_meta")

class ComboMetaTrainer(BaseStreamTrainer):
    """
    Trainer cho Combo Meta-Learner (Layer 2).
    Sử dụng Guided Sampling và evaluate PnL theo đúng luật tổ hợp.
    """
    def __init__(self, module_name: str = "m1", stream_name: str = "cb2"):
        # cb2 hoặc cb3
        super().__init__(stream_name=stream_name, module_name=module_name)
        self.combo_fe = ComboFeatureEngineer()
        
    def run_infinite_loop(self, loops: int = 1):
        if loops == 0:
            logger.info("loops=0: Chỉ load checkpoint, không train.")
            return

        logger.info(f"Đang chuẩn bị data cho {self.stream_name.upper()}...")
        if self.stream_name == "cb2":
            df_full = self.combo_fe.build_cb2_dataset()
        else:
            logger.error("Chỉ hỗ trợ cb2 ở sprint này.")
            return
            
        if df_full.empty:
            logger.error("Dataset rỗng.")
            return
            
        try:
            payout_cfg = get_payout_config("MB", "offline")
            # Xiên 2 payout thường là 170k, cost 23k (hoặc theo cấu hình, ở MB thường xiên 2 cost ~ 10-23k tuỳ sàn)
            # Theo chuẩn: Xiên 2 cost = 2 * 23 = 46, hoặc cost cố định = 23.
            # Ta lấy từ payout_config.json
            cost_per_bet = float(payout_cfg.get(f"{self.stream_name}_cost", 46.0))
            win_payout   = float(payout_cfg.get(f"{self.stream_name}_payout", 170.0))
        except Exception:
            cost_per_bet, win_payout = 46.0, 170.0
            
        unique_dates = np.array(sorted(df_full['date'].unique()))
        n_total_days = len(unique_dates)
        logger.info(f"✅ Combo Dataset: {len(df_full):,} dòng | {n_total_days} ngày")

        best_holdout_pnl = float('-inf')

        for i in range(loops):
            logger.info(f"\n🔄 ===== META CHUYÊN GIA #{i+1}/{loops} | seed={42+i} ====")

            # Walk-Forward Sampling
            rng = np.random.default_rng(seed=42 + i)
            n_select = int(n_total_days * 0.85)
            selected_idx = np.sort(rng.choice(n_total_days, size=n_select, replace=False))
            selected_dates = unique_dates[selected_idx]

            df_subset = df_full[df_full['date'].isin(selected_dates)].sort_values('date')
            
            # Label
            target_col = f"{self.stream_name}_won"
            
            # Tách features
            exclude_cols = ["date", "num_a", "num_b", target_col]
            features = [c for c in df_subset.columns if c not in exclude_cols]
            
            X = df_subset[features]
            y = df_subset[target_col]

            if len(X) < 500:
                logger.warning("Dữ liệu quá ít (< 500 mẫu). Bỏ qua vòng này.")
                continue

            try:
                splitter = PurgedTimeSeriesSplit(n_splits=5, purge_days=7, min_train_days=180)
                folds = list(splitter.split(df_subset))
                if not folds:
                    logger.warning("Dữ liệu không đủ để tạo Walk-Forward Folds.")
                    continue
            except Exception as e:
                logger.warning(f"Bỏ qua vòng này do lỗi Split: {e}")
                continue
                
            fold_idx = rng.choice(len(folds))
            train_idx, val_idx = folds[fold_idx]
            
            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]
            
            val_dates = df_subset.iloc[val_idx]['date'].values
            pair_labels = df_subset.iloc[val_idx][target_col].values
            
            # num_a, num_b for reporting
            num_as = df_subset.iloc[val_idx]["num_a"].values
            num_bs = df_subset.iloc[val_idx]["num_b"].values
            pair_indices = list(zip(num_as, num_bs))

            logger.info(f"  Train: {len(X_train)} mẫu | Val (OOS): {len(X_val)} mẫu | Fold: {fold_idx + 1}/{len(folds)}")

            metrics = self.train(X_train, y_train, X_val, y_val, loop_id=i)
            val_auc = metrics.get("val_auc", 0.0)

            # === PNL EVALUATOR ĐÚNG LUẬT TỔ HỢP ===
            holdout_pnl = 0
            best_top_k = None
            if self.model is not None:
                try:
                    val_preds = self.model.predict_proba(X_val)[:, 1]
                    
                    # Quét top_k (1, 2, 3, 5) để tìm cấu hình lãi nhất
                    candidate_top_k = [1, 2, 3, 5]
                    best_pnl_scan = float('-inf')
                    
                    for k in candidate_top_k:
                        res = evaluate_combo_pnl(
                            val_preds, pair_labels, val_dates, pair_indices,
                            top_k=k, cost_per_ticket=cost_per_bet, win_payout=win_payout
                        )
                        if res["total_pnl"] > best_pnl_scan:
                            best_pnl_scan = res["total_pnl"]
                            best_top_k = k
                            best_n_bets = res["n_bets"]
                            best_n_wins = res["n_wins"]
                            best_win_rate = res["win_rate"]
                            
                    if best_top_k is not None and best_pnl_scan > 0:
                        holdout_pnl = best_pnl_scan
                        logger.info(
                            f"  AUC={val_auc:.4f} | PnL(OOS)={holdout_pnl:,}d "
                            f"| WR={best_win_rate}% | Bet={best_n_bets} "
                            f"| Top-K={best_top_k} (ML-decided)"
                        )
                    else:
                        logger.info(f"  AUC={val_auc:.4f} | PnL(OOS)=Không tìm được cấu hình sinh lãi.")
                except Exception as e:
                    logger.warning(f"  Không tính được Holdout PnL: {e}")

            # Lưu meta champion
            if holdout_pnl > 0 and holdout_pnl >= best_holdout_pnl:
                best_holdout_pnl = holdout_pnl
                os.makedirs("models_champion", exist_ok=True)
                
                # [CLEANUP RÁC] Dọn dẹp meta champion cũ của nhánh này
                import glob as _glob
                old_files = _glob.glob(f"models_champion/{self.stream_name.upper()}_meta_{self.module_name}_*.json")
                for old_f in old_files:
                    try:
                        os.remove(old_f)
                    except:
                        pass

                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                champion_json_path = f"models_champion/{self.stream_name.upper()}_meta_{self.module_name}_{ts}_pnl{int(holdout_pnl)}.json"
                try:
                    self.model.get_booster().save_model(champion_json_path)
                    logger.info(f"  🏆 Meta Champion saved → {champion_json_path}")
                    
                    strategy_path = champion_json_path.replace(".json", "_strategy.json")
                    with open(strategy_path, "w") as _tf:
                        json.dump({
                            "top_k": best_top_k,
                            "holdout_pnl": holdout_pnl,
                            "stream": self.stream_name,
                            "module": self.module_name,
                            "win_rate": best_win_rate,
                            "features": features
                        }, _tf, indent=2)
                except Exception as e:
                    logger.warning(f"  ⚠️ Không save được JSON meta champion: {e}")

            import gc
            gc.collect()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--module", type=str, default="m1")
    parser.add_argument("--stream", type=str, default="cb2")
    args = parser.parse_args()
    
    trainer = ComboMetaTrainer(module_name=args.module, stream_name=args.stream)
    trainer.run_infinite_loop(loops=args.loops)
