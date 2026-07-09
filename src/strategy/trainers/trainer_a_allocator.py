import os
import glob
import json
import logging
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

logger = logging.getLogger(__name__)

class AllocatorTrainer(BaseStreamTrainer):
    """
    Portfolio Commander — Layer 2 Meta-Learner.
    Kế thừa WFO + Optuna pipeline từ BaseStreamTrainer.
    Override _get_dataframe() để đọc OOS Audit của M1/M2/M3 và pivot thành Feature Matrix.
    """
    def __init__(self, stream_name: str = "match2", module_name: str = "a"):
        super().__init__(stream_name=stream_name, module_name=module_name)
        # stream_name có thể là 'match2' hoặc 'top2' để báo cho A_Allocator biết nó đang học cách trade luồng nào.

    def _get_dataframe(self) -> pd.DataFrame:
        """
        Đọc tất cả models_champion/*_oos_audit.jsonl (cả match2 và top2 của m1, m2, m3).
        Pivot thành DataFrame có đủ 12 features.
        """
        logger.info("A_Allocator: Bắt đầu build Feature Matrix từ 8 năm OOS Audit (M1, M2, M3)...")
        records = []
        audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
        
        if not audit_files:
            logger.warning("Không tìm thấy file OOS audit nào. Trả về DataFrame rỗng.")
            return pd.DataFrame()
            
        for audit_path in audit_files:
            basename = os.path.basename(audit_path)
            # Parse tên file: MB_m1_match2_win_1234_oos_audit.jsonl -> m1, match2
            parts = basename.split('_')
            # Thường tên file có dạng MB_m1_match2_...
            # parts[0] = MB, parts[1] = m1, parts[2] = match2
            if len(parts) >= 3:
                mod = parts[1] # m1, m2, m3
                st  = parts[2] # match2, top2
            else:
                continue
                
            if mod not in ["m1", "m2", "m3"] or st not in ["match2", "top2"]:
                continue
                
            with open(audit_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        t = json.loads(line.strip())
                    except:
                        continue
                    if t.get("_type") == "AUDIT_HEADER":
                        continue
                    
                    records.append({
                        "date": t.get("date", ""),
                        "number": t.get("number", -1),
                        "module": mod,
                        "stream": st,
                        "proba": t.get("proba", 0.0),
                        "hit": 1 if t.get("hit", False) else 0,
                    })
                    
        if not records:
            return pd.DataFrame()
            
        df_raw = pd.DataFrame(records)
        df_raw = df_raw[df_raw['number'] != -1]
        
        # Pivot table để mỗi (date, number) là 1 dòng
        # Cột: m1_match2_proba, hit_match2, v.v...
        pivot_df = df_raw.pivot_table(
            index=['date', 'number'],
            columns=['module', 'stream'],
            values=['proba', 'hit'],
            aggfunc='first'
        ).reset_index()
        
        # Flatten multi-index columns
        # ['date', 'number', ('proba', 'm1', 'match2'), ...] -> date, number, m1_match2_proba...
        new_cols = []
        for col in pivot_df.columns:
            if isinstance(col, tuple) and len(col) == 3:
                val_type, mod, st = col
                if val_type == 'proba':
                    new_cols.append(f"{mod}_{st}_proba")
                elif val_type == 'hit':
                    new_cols.append(f"hit_{mod}_{st}")
            else:
                new_cols.append(col)
        pivot_df.columns = new_cols
        
        # Điền 0.0 cho các giá trị proba bị thiếu (nếu model không có OOS audit cho ngày đó)
        proba_cols = [c for c in pivot_df.columns if '_proba' in c]
        for c in ['m1_match2_proba', 'm2_match2_proba', 'm3_match2_proba', 'm1_top2_proba', 'm2_top2_proba', 'm3_top2_proba']:
            if c not in pivot_df.columns:
                pivot_df[c] = 0.0
            pivot_df[c] = pivot_df[c].fillna(0.0)
            
        # Xử lý hit (Label): Nếu có 1 module có hit=1 thì là 1, không thì 0
        hit_match2_cols = [c for c in pivot_df.columns if c.startswith('hit_') and 'match2' in c]
        hit_top2_cols   = [c for c in pivot_df.columns if c.startswith('hit_') and 'top2' in c]
        
        if hit_match2_cols:
            pivot_df['hit_match2'] = pivot_df[hit_match2_cols].max(axis=1)
        else:
            pivot_df['hit_match2'] = 0
            
        if hit_top2_cols:
            pivot_df['hit_top2'] = pivot_df[hit_top2_cols].max(axis=1)
        else:
            pivot_df['hit_top2'] = 0
            
        # Xóa các cột hit trung gian
        cols_to_drop = hit_match2_cols + hit_top2_cols
        pivot_df.drop(columns=[c for c in cols_to_drop if c in pivot_df.columns], inplace=True)
        
        # Sinh 6 derived features
        pivot_df['consensus_match2'] = pivot_df[['m1_match2_proba', 'm2_match2_proba', 'm3_match2_proba']].mean(axis=1)
        pivot_df['consensus_top2']   = pivot_df[['m1_top2_proba', 'm2_top2_proba', 'm3_top2_proba']].mean(axis=1)
        
        # threshold tạm coi là > 0.5 là đồng ý
        pivot_df['agreement_score'] = (
            (pivot_df['m1_match2_proba'] > 0.5).astype(int) + 
            (pivot_df['m2_match2_proba'] > 0.5).astype(int) + 
            (pivot_df['m3_match2_proba'] > 0.5).astype(int) +
            (pivot_df['m1_top2_proba'] > 0.5).astype(int) + 
            (pivot_df['m2_top2_proba'] > 0.5).astype(int) + 
            (pivot_df['m3_top2_proba'] > 0.5).astype(int)
        )
        
        pivot_df['max_proba'] = pivot_df[['m1_match2_proba', 'm2_match2_proba', 'm3_match2_proba', 
                                          'm1_top2_proba', 'm2_top2_proba', 'm3_top2_proba']].max(axis=1)
                                          
        # Expected value normalized (giả sử cost 23k, win 80k match2; cost 10k, win 700k top2)
        # normalize để đưa về range khoảng [-1, 1]
        p_m2 = pivot_df['consensus_match2']
        pivot_df['ev_match2'] = (p_m2 * 80 - (1 - p_m2) * 23) / 100.0
        
        p_t2 = pivot_df['consensus_top2']
        pivot_df['ev_top2'] = (p_t2 * 700 - (1 - p_t2) * 10) / 700.0
        
        # Sắp xếp theo thời gian để đảm bảo temporal ordering
        pivot_df = pivot_df.sort_values('date').reset_index(drop=True)
        
        logger.info(f"✅ Hoàn thành build Feature Matrix: {len(pivot_df)} rows, từ {pivot_df['date'].min()} đến {pivot_df['date'].max()}")
        return pivot_df

    def get_target_col(self) -> str:
        return f"hit_{self.stream_name}"

    def get_features(self, df_columns: list) -> list:
        # A_Allocator dùng 12 features này
        return [
            'm1_match2_proba', 'm2_match2_proba', 'm3_match2_proba',
            'm1_top2_proba', 'm2_top2_proba', 'm3_top2_proba',
            'consensus_match2', 'consensus_top2', 'agreement_score',
            'max_proba', 'ev_match2', 'ev_top2'
        ]
        
    def get_hyperparams(self) -> dict:
        # Giữ max_depth nhỏ do chỉ có 12 features
        return {
            "max_depth": 3,
            "learning_rate": 0.05,
            "colsample_bytree": 0.8,
            "subsample": 0.8,
            "reg_lambda": 5.0, # Cao để chống overfit
            "reg_alpha": 0.5
        }

    def _inner_cv(
        self, df_train, target_col: str, params: dict,
        cost: float, win_payout: float, n_inner: int = 3
    ) -> list:
        """
        Ghi đè _inner_cv để tối ưu PnL kết hợp với Kelly Sizing.
        """
        import os
        from sklearn.model_selection import TimeSeriesSplit
        
        tss = TimeSeriesSplit(n_splits=n_inner)
        X, y = self.prepare_data(df_train, target_col)
        pnls = []

        for tr_idx, val_idx in tss.split(X):
            X_tr, y_tr = X.iloc[tr_idx], y.iloc[tr_idx]
            X_v, y_v   = X.iloc[val_idx], y.iloc[val_idx]

            safe_n_jobs = 1
            env_threads = os.environ.get("DINHSO_MAX_THREADS")
            if env_threads and env_threads.isdigit():
                safe_n_jobs = int(env_threads)

            tmp_params = {"verbosity": 0, "random_state": 42, "n_jobs": safe_n_jobs}
            tmp_params.update(self.get_hyperparams())
            tmp_params.update({
                "max_depth":        params.get("max_depth", 3),
                "learning_rate":    params.get("lr", 0.05),
                "subsample":        params.get("sub", 0.8),
                "colsample_bytree": params.get("col", 0.8),
                "reg_lambda":       params.get("lambda", 5.0),
            })
            
            spw = self.compute_scale_pos_weight(y_tr)
            tmp_params["scale_pos_weight"] = spw

            tmp = xgb.XGBClassifier(**tmp_params)
            tmp.fit(X_tr, y_tr, eval_set=[(X_v, y_v)], verbose=False)

            preds = tmp.predict_proba(X_v)[:, 1]
            
            # Lấy threshold từ Optuna
            thr_pct = params.get("thr_pct", 85)
            threshold = float(np.percentile(preds, thr_pct))
            
            # MỚI: Lấy kelly_fraction từ Optuna (nếu không có mặc định 0.25)
            kelly_f = params.get("kelly_f", 0.25)
            
            fold_pnl = 0
            
            # Tính PnL dựa trên Capital Sizing (giả lập)
            # Nếu p > threshold, ta bet với lượng vốn tỉ lệ với kelly_f
            for i, pred in enumerate(preds):
                if pred > threshold:
                    # Giả lập Fractional Kelly (ước tính)
                    # p = pred, q = 1-p, b = odds = (win_payout - cost)/cost
                    b = (win_payout - cost) / cost
                    kelly_full = (b * pred - (1 - pred)) / b if b > 0 else 0
                    stake_ratio = max(0.0, kelly_full * kelly_f)
                    
                    # Assume 1 unit of max bet = 100k
                    bet_size = stake_ratio * 100000 
                    # Nếu bet_size < 1 vé thì làm tròn 1 vé (cost)
                    bet_size = max(cost, bet_size)
                    
                    tickets = int(bet_size / cost)
                    actual_cost = tickets * cost
                    
                    hit = int(y_v.iloc[i]) > 0
                    if hit:
                        fold_pnl += tickets * (win_payout - cost)
                    else:
                        fold_pnl -= actual_cost
                        
            pnls.append(fold_pnl)

        return pnls

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--stream", type=str, default="match2", choices=["match2", "top2"])
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--budget", type=float, default=0)
    args = parser.parse_args()
    
    trainer = AllocatorTrainer(stream_name=args.stream)
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
