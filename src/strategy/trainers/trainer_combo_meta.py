import os
import sys
from pathlib import Path

# Đảm bảo root workspace có trong sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from typing import Tuple
from datetime import datetime
from sklearn.metrics import roc_auc_score, log_loss
import logging

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.combo_feature_engineer import ComboFeatureEngineer
from src.strategy.combo_pnl_evaluator import evaluate_combo_pnl
from src.strategy.evolutionary_gym import get_payout_config
from src.strategy.random_split_validator import PurgedTimeSeriesSplit

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger("trainer_combo_meta")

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
            df_full = self.combo_fe.build_cb2_dataset(module_name=self.module_name)
        else:
            logger.error("Chỉ hỗ trợ cb2 ở sprint này.")
            return
            
        if df_full.empty:
            logger.error("Dataset rỗng.")
            return
            
        try:
            payout_cfg = get_payout_config("MB", "offline")
            mapped_stream = "combo2" if self.stream_name == "cb2" else "combo3"
            cost_per_bet = float(payout_cfg.get(f"{mapped_stream}_cost", 1.0))
            win_payout   = float(payout_cfg.get(f"{mapped_stream}_payout", 10.0))
        except Exception:
            cost_per_bet, win_payout = 1.0, 10.0
            
        unique_dates = np.array(sorted(df_full['date'].unique()))
        n_total_days = len(unique_dates)
        logger.info(f"✅ Combo Dataset: {len(df_full):,} dòng | {n_total_days} ngày")

        best_holdout_pnl = float('-inf')
        
        # Áp dụng CombinatorialPurgedBlockSplitter thay vì Sequential WFO
        try:
            from src.strategy.cpcv_block_splitter import CombinatorialPurgedBlockSplitter, CPCV_SPLIT_SEED
            splitter = CombinatorialPurgedBlockSplitter(n_folds=5, group_size_blocks=10, purge_days=7, vault_days=180, seed=CPCV_SPLIT_SEED)
            folds = list(splitter.split(df_full))
            logger.info("🧬 [COMBO_META] Đã kích hoạt CombinatorialPurgedBlockSplitter 10 năm thành công!")
        except Exception as e:
            logger.warning(f"⚠️ [COMBO_META] Fallback sang WFOSplitter do lỗi: {e}")
            try:
                from src.strategy.wfo_splitter import WFOSplitter
                splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=180)
                folds = list(splitter.split(df_full))
            except Exception as e2:
                logger.warning(f"⚠️ [COMBO_META] Dữ liệu < 561 ngày. Fallback sang PurgedTimeSeriesSplit: {e2}")
                from collections import namedtuple
                SimpleFold = namedtuple("SimpleFold", ["fold_id", "train_idx", "val_idx"])
                min_train = max(20, int(n_total_days * 0.5))
                purge = 3 if n_total_days > 40 else 1
                n_splits = 3 if n_total_days < 100 else 5
                pts_splitter = PurgedTimeSeriesSplit(n_splits=n_splits, purge_days=purge, min_train_days=min_train)
                folds = [
                    SimpleFold(fold_id=idx + 1, train_idx=tr, val_idx=va)
                    for idx, (tr, va) in enumerate(pts_splitter.split(df_full))
                ]
        
        if not folds:
            logger.warning("Dữ liệu không đủ để tạo Cross-Validation Folds.")
            return

        for i, fold in enumerate(folds):
            logger.info(f"\n🔄 ===== META CHUYÊN GIA Fold {fold.fold_id}/{len(folds)} ====")

            df_subset = df_full  # WFO Splitter dùng trực tiếp toàn bộ dữ liệu
            train_idx, val_idx = fold.train_idx, fold.val_idx
            
            target_col = f"{self.stream_name}_won"
            exclude_cols = ["date", "num_a", "num_b", target_col]
            features = [c for c in df_subset.columns if c not in exclude_cols]
            
            X = df_subset[features]
            y = df_subset[target_col]

            if len(X.iloc[train_idx]) < 500:
                logger.warning("Dữ liệu quá ít (< 500 mẫu). Bỏ qua fold này.")
                continue

            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]
            
            val_dates = df_subset.iloc[val_idx]['date'].values
            pair_labels = df_subset.iloc[val_idx][target_col].values
            
            num_as = df_subset.iloc[val_idx]["num_a"].values
            num_bs = df_subset.iloc[val_idx]["num_b"].values
            pair_indices = list(zip(num_as, num_bs))

            logger.info(f"  Train: {len(X_train)} mẫu | Val (OOS): {len(X_val)} mẫu")

            metrics = self.train(X_train, y_train, X_val, y_val, loop_id=i)
            val_auc = metrics.get("val_auc", 0.0)

            # === PNL EVALUATOR ĐÚNG LUẬT TỔ HỢP ===
            holdout_pnl = 0
            best_top_k = None
            if self.model is not None:
                try:
                    val_preds = self.model.predict_proba(X_val)[:, 1]
                    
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
                            best_trades = res["trades"]
                            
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

            min_trades = 30 if n_total_days >= 180 else 10
            if (
                holdout_pnl > 0
                and val_auc > 0.51
                and len(best_trades) >= min_trades
                and holdout_pnl >= best_holdout_pnl
            ):
                best_holdout_pnl = holdout_pnl
                staging_dir = Path("models_staging")
                staging_dir.mkdir(parents=True, exist_ok=True)
                
                mapped_stream = "combo2" if self.stream_name == "cb2" else "combo3"

                from datetime import datetime
                import hashlib
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                candidate_id = f"MB_{self.module_name}_{mapped_stream}_win_{int(holdout_pnl)}_{ts}"
                model_path = staging_dir / f"{candidate_id}.json"
                encode_maps_path = staging_dir / f"{candidate_id}_encode_maps.json"
                preproc_path = staging_dir / f"{candidate_id}_preprocessing.json"
                strategy_path = staging_dir / f"{candidate_id}_threshold.json"
                audit_path = staging_dir / f"{candidate_id}_oos_audit.jsonl"

                try:
                    self.model.get_booster().save_model(str(model_path))
                    logger.info(f"  🏆 Candidate staged → {model_path}")
                    
                    with open(encode_maps_path, "w", encoding="utf-8") as _ef:
                        json.dump({"pair_features": features, "version": 2}, _ef, indent=2)

                    def _calc_sha256(p: Path) -> str:
                        h = hashlib.sha256()
                        with open(p, "rb") as _bf:
                            for chunk in iter(lambda: _bf.read(1024 * 1024), b""):
                                h.update(chunk)
                        return h.hexdigest()

                    preproc_manifest = {
                        "version": 2,
                        "candidate_id": candidate_id,
                        "architecture": "ComboMeta",
                        "stream": mapped_stream,
                        "module": self.module_name,
                        "feature_columns": features,
                        "sha256": {
                            "model": _calc_sha256(model_path),
                            "encode_maps": _calc_sha256(encode_maps_path),
                        },
                    }
                    with open(preproc_path, "w", encoding="utf-8") as _pf:
                        json.dump(preproc_manifest, _pf, indent=2)

                    trade_probas = [float(t["proba"]) for t in best_trades if "proba" in t]
                    p_abs_p10 = float(np.percentile(trade_probas, 10)) if trade_probas else 0.5

                    with open(strategy_path, "w", encoding="utf-8") as _tf:
                        json.dump({
                            "architecture": "ComboMeta",
                            "top_k": int(best_top_k),
                            "n_combos_target": int(best_top_k),  # Gap-5 fix: consumer đọc field này, không fallback 3
                            "holdout_pnl": float(holdout_pnl),
                            "oos_pnl": float(holdout_pnl * 1000.0),
                            "pnl": float(holdout_pnl * 1000.0),
                            "trades": len(best_trades),
                            "n_trades": len(best_trades),
                            "stream": mapped_stream,
                            "module": self.module_name,
                            "win_rate": float(best_win_rate),
                            "features": features,
                            "is_pair_bet_mode": True,
                            "settlement_version": "ONCE_PER_DAY",
                            "metrics_unit": "vnd",
                            "p_abs_oos_p10": p_abs_p10,
                        }, _tf, indent=2)
                        
                    # Ghi OOS AUDIT LOG CHI TIẾT
                    with open(audit_path, "w", encoding="utf-8") as _af:
                        # Header
                        _af.write(json.dumps({
                            "_type": "AUDIT_HEADER",
                            "n_rows_expected": len(best_trades),
                            "total_pnl_expected": int(holdout_pnl),
                            "schema_version": "v2.5_wfo",
                            "settlement_version": "ONCE_PER_DAY"
                        }) + "\n")
                        # Ghi từng lệnh
                        for trade in best_trades:
                            _af.write(json.dumps(trade) + "\n")
                except Exception as e:
                    logger.warning(f"  ⚠️ Không stage được bundle combo meta: {e}")

            import gc
            gc.collect()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--module", type=str, default="m1")
    parser.add_argument("--stream", type=str, default="cb2")
    parser.add_argument("--budget", type=float, default=0, help="Time budget (giay)")
    args = parser.parse_args()
    
    trainer = ComboMetaTrainer(module_name=args.module, stream_name=args.stream)
    trainer.run_infinite_loop(loops=args.loops)
