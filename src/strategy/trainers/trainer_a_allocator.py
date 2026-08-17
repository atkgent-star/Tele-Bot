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
        import time
        from collections import defaultdict
        
        records = []
        # BUG #5 FIX (2026-07-29): Loai bo cac file audit cua chinh allocator khoi danh sach doc
        # de triet tieu Circular Dependency (model tu doc lai output PnL cua minh lam input)
        audit_files = [f for f in glob.glob("models_champion/*_oos_audit.jsonl") 
                       if "allocator" not in os.path.basename(f)]
        
        if not audit_files:
            logger.warning("Không tìm thấy file OOS audit nào. Trả về DataFrame rỗng.")
            return pd.DataFrame()
            
        # BUG #1 FIX (2026-07-29): Bo filter oos_pnl > 0 cua S44-8/GAP-4.
        # A_Allocator la Portfolio Commander — no can HOC ca data thang lan thua
        # de biet KHINAO nen tranh (M1/M2 am thi giam allocation, khong phai loai bo data).
        # Filter cu: model chi thay M3_top2 (duy nhat duong) => target pnl_m1/m2_match2 = 0 het
        # => XGBoost hoc "predict zero la tot nhat" => Champion khong phat lenh nao.
        active_audit_files = []
        for audit_path in audit_files:
            basename = os.path.basename(audit_path)
            parts = basename.split('_')
            if len(parts) >= 3:
                mod = parts[1]
                st  = parts[2]
            else:
                continue
                
            # Chi nap m1, m2, m3 (khong nap allocator chinh no vao data cua no)
            if mod not in ["m1", "m2", "m3", "m8"] or st not in ["match2", "top2"]:
                continue
            
            # Kiem tra file co du lieu hop le khong (co ton tai audit file)
            if os.path.exists(audit_path):
                active_audit_files.append((mod, st, audit_path))
        
        # Chỉ giữ lại 1 file mới nhất (theo os.path.getmtime) cho mỗi cặp (mod, st) để chống OOM và trùng lặp
        latest_files_map = {}
        for mod, st, path in active_audit_files:
            key = (mod, st)
            mtime = os.path.getmtime(path)
            if key not in latest_files_map or mtime > latest_files_map[key][1]:
                latest_files_map[key] = (path, mtime)
                
        selected_audit_files = [v[0] for v in latest_files_map.values()]
        logger.info(f"[A_Allocator] Nap {len(selected_audit_files)}/{len(audit_files)} audit files (bao gom ca am de hoc pattern tranh)")
        
        for audit_path in selected_audit_files:
            basename = os.path.basename(audit_path)
            parts = basename.split('_')
            mod = parts[1]
            st  = parts[2]
                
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
                        "pnl": t.get("pnl", 0),
                        "drawdown": t.get("drawdown_pct", 0.0),
                    })
                    
        if not records:
            return pd.DataFrame()
            
        try:
            import polars as pl
            HAS_POLARS = True
        except ImportError:
            HAS_POLARS = False

        if HAS_POLARS:
            try:
                pl_raw = pl.DataFrame(records).filter(pl.col("number") != -1)
                # Polars Fast Group-by & Aggregation
                pl_agg = pl_raw.group_by(["date", "number", "module", "stream"]).agg([
                    pl.col("proba").mean().alias("proba"),
                    pl.col("hit").max().alias("hit"),
                    pl.col("pnl").sum().alias("pnl"),
                ]).with_columns(
                    (pl.col("module") + "_" + pl.col("stream")).alias("mod_stream")
                )

                # Polars Fast Zero-Copy Pivot
                p_proba = pl_agg.pivot(on="mod_stream", index=["date", "number"], values="proba").rename(
                    lambda c: f"{c}_proba" if c not in ("date", "number") else c
                )
                p_hit = pl_agg.pivot(on="mod_stream", index=["date", "number"], values="hit").rename(
                    lambda c: f"hit_{c}" if c not in ("date", "number") else c
                )
                p_pnl = pl_agg.pivot(on="mod_stream", index=["date", "number"], values="pnl").rename(
                    lambda c: f"pnl_{c}" if c not in ("date", "number") else c
                )

                pl_pivot = p_proba.join(p_hit, on=["date", "number"], how="left").join(
                    p_pnl, on=["date", "number"], how="left"
                )
                pivot_df = pl_pivot.to_pandas()
                df_raw = pl_raw.to_pandas()
            except Exception as e:
                logger.warning(f"A_Allocator: Polars fast pivot warning ({e}), falling back to Pandas.")
                df_raw = pd.DataFrame(records)
                df_raw = df_raw[df_raw['number'] != -1]
                pivot_df = df_raw.pivot_table(
                    index=['date', 'number'],
                    columns=['module', 'stream'],
                    values=['proba', 'hit', 'pnl'],
                    aggfunc={'proba': 'mean', 'hit': 'max', 'pnl': 'sum'}
                ).reset_index()

                new_cols = []
                for col in pivot_df.columns:
                    if isinstance(col, tuple) and len(col) == 3:
                        val_type, mod, st = col
                        if val_type == 'proba':
                            new_cols.append(f"{mod}_{st}_proba")
                        elif val_type == 'hit':
                            new_cols.append(f"hit_{mod}_{st}")
                        elif val_type == 'pnl':
                            new_cols.append(f"pnl_{mod}_{st}")
                        else:
                            new_cols.append(val_type)
                    else:
                        new_cols.append(col)
                pivot_df.columns = new_cols
        else:
            df_raw = pd.DataFrame(records)
            df_raw = df_raw[df_raw['number'] != -1]
            pivot_df = df_raw.pivot_table(
                index=['date', 'number'],
                columns=['module', 'stream'],
                values=['proba', 'hit', 'pnl'],
                aggfunc={'proba': 'mean', 'hit': 'max', 'pnl': 'sum'}
            ).reset_index()

            new_cols = []
            for col in pivot_df.columns:
                if isinstance(col, tuple) and len(col) == 3:
                    val_type, mod, st = col
                    if val_type == 'proba':
                        new_cols.append(f"{mod}_{st}_proba")
                    elif val_type == 'hit':
                        new_cols.append(f"hit_{mod}_{st}")
                    elif val_type == 'pnl':
                        new_cols.append(f"pnl_{mod}_{st}")
                    else:
                        new_cols.append(val_type)
                else:
                    new_cols.append(col)
            pivot_df.columns = new_cols
        
        # 2. Build Daily Rolling Features (Step 4a: Chống Leakage)
        daily_stats = df_raw.groupby(['date', 'module', 'stream']).agg({
            'hit': 'mean',
            'pnl': 'sum',
            'drawdown': 'last'
        }).reset_index()
        
        def _add_rolling_features(group):
            group = group.sort_values('date').copy()
            is_win = (group['pnl'] > 0).astype(int)

            # Consecutive Streak chuẩn: +N = thắng N liên tiếp, -N = thua N liên tiếp
            # Thuật toán: mỗi khi đổi chiều (W->L hoặc L->W) tạo ra 1 block mới
            sign = is_win.map({1: 1, 0: -1})
            block = (sign != sign.shift()).cumsum()
            streak_raw = sign.groupby(block).cumsum()
            group['streak'] = streak_raw
            group['win_rate_7d'] = group['hit'].rolling(7).mean()
            group['win_rate_30d'] = group['hit'].rolling(30).mean()
            group['pnl_7d_momentum'] = group['pnl'].rolling(7).sum()
            
            perf_cols = ['streak', 'win_rate_7d', 'win_rate_30d', 'pnl_7d_momentum', 'drawdown']
            # BẮT BUỘC SHIFT(1) ĐỂ TRÁNH LOOKAHEAD BIAS
            group[perf_cols] = group[perf_cols].shift(1).fillna(0)
            return group
            
        groups_list = []
        for (mod, st), group in daily_stats.groupby(['module', 'stream']):
            processed_group = _add_rolling_features(group)
            groups_list.append(processed_group)
        daily_stats = pd.concat(groups_list, ignore_index=True)
        
        daily_pivot = daily_stats.pivot_table(
            index='date',
            columns=['module', 'stream'],
            values=['streak', 'win_rate_7d', 'win_rate_30d', 'pnl_7d_momentum', 'drawdown'],
            aggfunc='first'
        ).reset_index()
        
        daily_cols = []
        for col in daily_pivot.columns:
            if isinstance(col, tuple) and len(col) == 3:
                val_type, mod, st = col
                if mod in ("", None) and st in ("", None):
                    daily_cols.append(val_type)
                else:
                    daily_cols.append(f"{mod}_{st}_{val_type}")
            else:
                daily_cols.append(col)
        # BUG FIX B2: Gán lại tên cột sau khi flatten MultiIndex
        daily_pivot.columns = daily_cols
        
        # 3. Thêm tính mùa vụ (day_of_week) — thêm SAU khi columns đã được đổi tên
        daily_pivot['day_of_week'] = pd.to_datetime(daily_pivot['date']).dt.dayofweek
        
        # Merge rolling features vào pivot_df
        pivot_df = pd.merge(pivot_df, daily_pivot, on='date', how='left')

        
        # Điền 0.0 cho các giá trị proba và pnl bị thiếu
        for c in ['m1_match2_proba', 'm2_match2_proba', 'm3_match2_proba', 'm1_top2_proba', 'm2_top2_proba', 'm3_top2_proba']:
            if c not in pivot_df.columns:
                pivot_df[c] = 0.0
            pivot_df[c] = pivot_df[c].fillna(0.0)
            
        for c in ['pnl_m1_match2', 'pnl_m2_match2', 'pnl_m3_match2', 'pnl_m1_top2', 'pnl_m2_top2', 'pnl_m3_top2']:
            if c not in pivot_df.columns:
                pivot_df[c] = 0.0
            pivot_df[c] = pivot_df[c].fillna(0.0)
            
        # Xử lý hit (Label): Vẫn giữ hit để có tính tương thích nếu cần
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

    def get_target_col(self) -> list:
        # SPRINT42 STEP 4b: Target là PnL liên tục của M1, M2, M3 cho cả 2 luồng
        return [
            "pnl_m1_match2", "pnl_m2_match2", "pnl_m3_match2",
            "pnl_m1_top2", "pnl_m2_top2", "pnl_m3_top2"
        ]

    def prepare_data(self, df: pd.DataFrame, target_cols: list):
        """Override để không binarize target và trả về multi-output"""
        features = self.get_features(df.columns.tolist())
        missing_cols = [col for col in features if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Thiếu features: {missing_cols}")
            
        X = df[features].copy()
        
        # Incremental Label Encoding
        if not hasattr(self, 'encode_maps') or self.encode_maps is None:
            self.encode_maps = {}
            
        for col in X.select_dtypes(include=['object', 'category']).columns:
            X[col] = X[col].astype(str)
            if col not in self.encode_maps:
                self.encode_maps[col] = {}
            mapping = self.encode_maps[col]
            for val in X[col].unique():
                if val not in mapping:
                    mapping[val] = len(mapping)
            X[col] = X[col].map(mapping).fillna(-1).astype(int)
            
        X = X.astype(float)
        
        # KHÔNG clip(0, 1) vì đây là Regression liên tục (PnL âm/dương)
        y = df[target_cols].astype(float)
        return X, y

    def get_features(self, df_columns: list) -> list:
        # Base features
        base_features = [
            'm1_match2_proba', 'm2_match2_proba', 'm3_match2_proba',
            'm1_top2_proba', 'm2_top2_proba', 'm3_top2_proba',
            'consensus_match2', 'consensus_top2', 'agreement_score',
            'max_proba', 'ev_match2', 'ev_top2'
        ]
        
        # SPRINT42: Rolling features (Đã shift 1) + Day of week + M8
        rolling_features = ['day_of_week']
        
        for st in ["match2", "top2"]:
            rolling_features.extend([
                f"m1_{st}_streak", f"m1_{st}_win_rate_7d", f"m1_{st}_win_rate_30d", f"m1_{st}_pnl_7d_momentum", f"m1_{st}_drawdown",
                f"m2_{st}_streak", f"m2_{st}_win_rate_7d", f"m2_{st}_win_rate_30d", f"m2_{st}_pnl_7d_momentum", f"m2_{st}_drawdown",
                f"m3_{st}_streak", f"m3_{st}_win_rate_7d", f"m3_{st}_win_rate_30d", f"m3_{st}_pnl_7d_momentum", f"m3_{st}_drawdown",
                f"m8_{st}_streak", f"m8_{st}_win_rate_7d", f"m8_{st}_win_rate_30d", f"m8_{st}_pnl_7d_momentum", f"m8_{st}_drawdown"
            ])
        
        available = [f for f in (base_features + rolling_features) if f in df_columns]
        return available
        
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
        self, df_train, target_cols: list, params: dict,
        costs: list, payouts: list, n_inner: int = 3
    ) -> list:
        """
        SPRINT42 STEP 4b: Multi-Output Regressor học phân bổ vốn
        Dự đoán PnL kỳ vọng của 6 streams.
        """
        import os
        from sklearn.model_selection import TimeSeriesSplit
        from sklearn.multioutput import MultiOutputRegressor
        from xgboost import XGBRegressor
        
        tss = TimeSeriesSplit(n_splits=n_inner)
        X, y = self.prepare_data(df_train, target_cols)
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
            
            base_model = XGBRegressor(**tmp_params)
            tmp = MultiOutputRegressor(base_model)
            tmp.fit(X_tr, y_tr)

            # Dự đoán PnL kỳ vọng cho 6 streams
            preds = tmp.predict(X_v) # shape (N, 6)
            
            kelly_f = params.get("kelly_fraction", 0.25)
            
            from src.config.gene_schema import INITIAL_BANKROLL
            # FIX #3: Reset vốn độc lập CHO TỪNG inner fold — tránh tích lũy cross-fold
            inner_bankroll = INITIAL_BANKROLL
            peak_bankroll = inner_bankroll
            
            target_keys = [
                ("m1", "match2"), ("m2", "match2"), ("m3", "match2"),
                ("m1", "top2"), ("m2", "top2"), ("m3", "top2")
            ]
            
            for i, expected_pnls in enumerate(preds):
                ev_pnls = np.zeros(6)
                for j in range(6):
                    if expected_pnls[j] >= costs[j]:
                        ev_pnls[j] = expected_pnls[j]
                
                df_row_val = df_train.iloc[val_idx[i]]  # FIX WARN#1: Đổi tên biến cho rõ ngữ cảnh
                for j, (mod, st) in enumerate(target_keys):
                    pnl_7d = df_row_val.get(f"{mod}_{st}_pnl_7d_momentum", 0.0)
                    if pnl_7d < 0:
                        ev_pnls[j] *= 0.5
                
                total_expected = np.sum(ev_pnls)
                
                if total_expected > 0 and inner_bankroll > 0:
                    alloc_weights = ev_pnls / total_expected
                    total_bet_size = kelly_f * inner_bankroll
                    
                    actual_pnls = y_v.iloc[i].values
                    
                    for j in range(6):
                        w = alloc_weights[j]
                        cost_val = costs[j]
                        win_val = payouts[j]
                        
                        if w > 0:
                            mod_bet = total_bet_size * w
                            max_cap = 0.05 * inner_bankroll
                            mod_bet = min(mod_bet, max_cap)
                            
                            if mod_bet >= cost_val:
                                tickets = int(mod_bet / cost_val)
                                actual_cost = tickets * cost_val
                                if actual_pnls[j] > 0:
                                    inner_bankroll += tickets * (win_val - cost_val)
                                else:
                                    inner_bankroll -= actual_cost
                                
                # FIX WATERMARK (Take Profit 20%)
                if inner_bankroll > peak_bankroll * 1.20:
                    profit_to_withdraw = (inner_bankroll - peak_bankroll) * 0.50
                    inner_bankroll -= profit_to_withdraw
                    peak_bankroll = inner_bankroll
                elif inner_bankroll > peak_bankroll:
                    peak_bankroll = inner_bankroll
                                
            pnls.append(inner_bankroll - INITIAL_BANKROLL)

        return pnls

    def train(self, X_tr, y_tr, X_v, y_v, loop_id=1, sample_weight_train=None, **kwargs):
        """Override train to use MultiOutputRegressor"""
        from sklearn.multioutput import MultiOutputRegressor
        from xgboost import XGBRegressor
        hp = self.get_hyperparams()
        base_model = XGBRegressor(**hp, random_state=42, verbosity=0)
        self.model = MultiOutputRegressor(base_model)
        self.model.fit(X_tr, y_tr)

    def run_infinite_loop(self, loops: int = 1, time_budget_seconds: int = 0):
        """
        SPRINT42 STEP 4b: Custom WFO cho Allocator (UNIFIED).
        """
        import time as _time
        import optuna, os, json, hashlib, joblib
        import numpy as np
        from sklearn.multioutput import MultiOutputRegressor
        from xgboost import XGBRegressor
        from src.strategy.wfo_splitter import WFOSplitter
        from src.strategy.trainers.base_stream_trainer import CemeteryAwareSampler
        from src.strategy.evolutionary_gym import get_payout_config
        
        payout_cfg = get_payout_config("MB", "offline")
        
        # 6 targets
        c_m2 = float(payout_cfg.get("match2_cost", 23000)) / 1000
        p_m2 = float(payout_cfg.get("match2_payout", 80000)) / 1000
        c_t2 = float(payout_cfg.get("top2_cost", 10000)) / 1000
        p_t2 = float(payout_cfg.get("top2_payout", 700000)) / 1000
        
        costs = [c_m2, c_m2, c_m2, c_t2, c_t2, c_t2]
        payouts = [p_m2, p_m2, p_m2, p_t2, p_t2, p_t2]
        
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        os.makedirs("models", exist_ok=True)
        os.makedirs("models_champion", exist_ok=True)
        os.makedirs("cache/models", exist_ok=True)
        target_cols = self.get_target_col()
        df_full = self._get_dataframe()
        if len(df_full) < 100:
            logger.error("Không đủ data (cần >100 rows).")
            return

        schema_hash = hashlib.md5(str(df_full.columns.tolist()).encode()).hexdigest()
        try:
            from src.strategy.cpcv_block_splitter import CombinatorialPurgedBlockSplitter, CPCV_SPLIT_SEED
            splitter = CombinatorialPurgedBlockSplitter(n_folds=5, group_size_blocks=10, purge_days=7, vault_days=180, seed=CPCV_SPLIT_SEED)
            folds = list(splitter.split(df_full))
            logger.info("🧬 [A_ALLOCATOR] Đã kích hoạt CombinatorialPurgedBlockSplitter 10 năm thành công!")
        except Exception as e:
            logger.warning(f"⚠️ [A_ALLOCATOR] Fallback sang WFOSplitter do lỗi: {e}")
            splitter = WFOSplitter(n_folds=5, val_window_days=90, gap_days=7, min_train_days=180)
            folds = list(splitter.split(df_full))
        if not folds:
            return

        oos_log = []
        best_gene = None
        last_model = None  # FIX #1: Track model của fold CUỐI thành công để tránh scope leak
        db_path = f"sqlite:///models/optuna_wfo_allocator_unified.db"
        from src.config.gene_schema import INITIAL_BANKROLL
        running_bankroll = INITIAL_BANKROLL
        peak_bankroll = INITIAL_BANKROLL

        for fold in folds:
            logger.info(f"\n[ALLOCATOR WFO] Fold {fold.fold_id}/{len(folds)}: Train {fold.train_start}→{fold.train_end}")
            df_train = df_full.iloc[fold.train_idx].copy()
            df_val   = df_full.iloc[fold.val_idx].copy()

            def optuna_objective(trial):
                params = {
                    "max_depth":        trial.suggest_int("max_depth", 2, 6),
                    "lr":               trial.suggest_float("lr", 0.01, 0.15, log=True),
                    "sub":              trial.suggest_float("sub", 0.6, 1.0),
                    "col":              trial.suggest_float("col", 0.6, 1.0),
                    "lambda":           trial.suggest_float("lambda", 0.5, 5.0),
                    "kelly_fraction":   trial.suggest_float("kelly_fraction",  0.01, 0.30, log=True),
                    "max_dd_limit":     trial.suggest_float("max_dd_limit",    0.15, 0.60),
                }
                
                if isinstance(trial.study.sampler, CemeteryAwareSampler) and trial.study.sampler.dead_genes:
                    _space = {
                        "max_depth": {"low": 2, "high": 6, "log": False},
                        "lr": {"low": 0.01, "high": 0.15, "log": True},
                        "sub": {"low": 0.6, "high": 1.0, "log": False},
                        "col": {"low": 0.6, "high": 1.0, "log": False},
                        "lambda": {"low": 0.5, "high": 5.0, "log": False},
                        "kelly_fraction": {"low": 0.01, "high": 0.30, "log": True},
                        "max_dd_limit": {"low": 0.15, "high": 0.60, "log": False},
                    }
                    if not trial.study.sampler._is_safe(params, _space):
                        raise optuna.TrialPruned("Gene quá gần nghĩa trang.")

                inner_pnls = self._inner_cv(df_train, target_cols, params, costs=costs, payouts=payouts, n_inner=3)
                return float(np.mean(inner_pnls))

            study = optuna.create_study(
                direction="maximize",
                study_name=f"wfo_alloc_unified_fold{fold.fold_id}",
                storage=db_path,
                load_if_exists=True,
                sampler=CemeteryAwareSampler(stream_name="allocator_unified", seed=42)
            )
            
            existing_trials = len(study.trials)
            if existing_trials < loops:
                study.optimize(optuna_objective, n_trials=loops - existing_trials, n_jobs=1, show_progress_bar=False)

            try:
                best_gene = study.best_params
            except ValueError:
                logger.warning(
                    f"[ALLOCATOR WFO] Fold {fold.fold_id}: Tất cả trial đều bị Prune (Cemetery kill). "
                    "Bỏ qua fold này, không có best_gene."
                )
                del study
                continue

            # Re-train for Validation (OOS)
            X_tr, y_tr = self.prepare_data(df_train, target_cols)
            X_val, y_val_raw = self.prepare_data(df_val, target_cols)
            
            hp = self.get_hyperparams()
            hp.update({
                "max_depth": best_gene.get("max_depth"),
                "learning_rate": best_gene.get("lr"),
                "subsample": best_gene.get("sub"),
                "colsample_bytree": best_gene.get("col"),
                "reg_lambda": best_gene.get("lambda"),
            })
            
            base_model = XGBRegressor(**hp, random_state=42, verbosity=0)
            model = MultiOutputRegressor(base_model)
            model.fit(X_tr, y_tr)
            last_model = model  # FIX #1: Cập nhật model của fold thành công mới nhất
            
            val_preds = model.predict(X_val)
            kelly_f = best_gene.get("kelly_fraction", 0.25)
            
            target_keys = [
                ("m1", "match2"), ("m2", "match2"), ("m3", "match2"),
                ("m1", "top2"), ("m2", "top2"), ("m3", "top2")
            ]
            
            for pos in range(len(df_val)):
                df_row = df_val.iloc[pos]
                expected_pnls = val_preds[pos]
                actual_pnls = y_val_raw.iloc[pos].values
                
                ev_pnls = np.zeros(6)
                for j in range(6):
                    if expected_pnls[j] >= costs[j]:
                        ev_pnls[j] = expected_pnls[j]
                
                for j, (mod, st) in enumerate(target_keys):
                    pnl_7d = df_row.get(f"{mod}_{st}_pnl_7d_momentum", 0.0)
                    if pnl_7d < 0:
                        ev_pnls[j] *= 0.5
                
                total_expected = np.sum(ev_pnls)
                pnl_today = 0
                
                alloc_weights = np.zeros(6)
                
                if total_expected > 0 and running_bankroll > 0:
                    alloc_weights = ev_pnls / total_expected
                    total_bet_size = kelly_f * running_bankroll  # k VND
                    
                    for j in range(6):
                        w = alloc_weights[j]
                        cost_val = costs[j]
                        win_val = payouts[j]
                        
                        if w > 0:
                            mod_bet = total_bet_size * w  # k VND
                            max_cap = 0.05 * running_bankroll
                            mod_bet = min(mod_bet, max_cap)
                            
                            if mod_bet >= cost_val:
                                tickets = int(mod_bet / cost_val)
                                actual_cost = tickets * cost_val
                                if actual_pnls[j] > 0:
                                    pnl_today += tickets * (win_val - cost_val)
                                else:
                                    pnl_today -= actual_cost
                                
                running_bankroll += pnl_today
                
                # FIX WATERMARK (Take Profit 20%)
                if running_bankroll > peak_bankroll * 1.20:
                    profit_to_withdraw = (running_bankroll - peak_bankroll) * 0.50
                    running_bankroll -= profit_to_withdraw
                    peak_bankroll = running_bankroll
                elif running_bankroll > peak_bankroll:
                    peak_bankroll = running_bankroll
                                
                oos_log.append({
                    "date": str(df_row.get("date", "")),
                    "fold_id": fold.fold_id,
                    "alloc_weights": [float(w) for w in alloc_weights],
                    "expected_pnls": [float(p) for p in expected_pnls],
                    "pnl": float(pnl_today),
                })
                
        if best_gene is None or not oos_log:
            logger.error("Khong co fold nao thanh cong (tat ca deu bi Cemetery Prune). Huy WFO.")
            return
            
        total_oos_pnl = sum(t["pnl"] for t in oos_log)
        
        bankroll = 10_000.0  # = 10M VND
        peak = bankroll
        max_dd = 0.0
        current_l_streak = 0
        max_l_streak = 0
        
        for t in oos_log:
            pnl = t["pnl"]
            if pnl < 0:
                current_l_streak += 1
                if current_l_streak > max_l_streak:
                    max_l_streak = current_l_streak
            elif pnl > 0:
                current_l_streak = 0
                
            bankroll += pnl
            if bankroll > peak * 1.20:
                bankroll -= (bankroll - peak) * 0.50
                peak = bankroll
            elif bankroll > peak:
                peak = bankroll
            else:
                dd = (peak - bankroll) / peak if peak > 0 else 0
                if dd > max_dd:
                    max_dd = dd
                    
        limit_dd = best_gene.get("max_dd_limit", 0.50)
        
        active_sessions = sum(1 for t in oos_log if t.get("pnl", 0) != 0)
        activity_rate = active_sessions / len(oos_log) if oos_log else 0
        MIN_ACTIVITY_RATE = 0.05
        
        logger.info(f"\n=== ALLOCATOR WFO COMPLETION ===")
        logger.info(f"Tong OOS PnL (Multi-Agent Capital Allocation): {total_oos_pnl:,}")
        logger.info(f"Max OOS Drawdown: {max_dd:.1%} (Gene Limit: {limit_dd:.1%})")
        logger.info(f"Max Lose Streak: {max_l_streak}")
        logger.info(f"Activity Rate: {activity_rate:.1%} ({active_sessions}/{len(oos_log)} phien co lenh)")
        
        if activity_rate < MIN_ACTIVITY_RATE:
            logger.error(
                f"[OUTER GATE FAILED - LAZY MODEL] Model chi kich hoat {activity_rate:.1%} phien "
                f"({active_sessions}/{len(oos_log)}), yeu cau toi thieu {MIN_ACTIVITY_RATE:.0%}. "
                "Root cause: Data Starvation - thieu input tu M1/M2/M3. Tu hinh Champion!"
            )
            return
        
        if max_dd > limit_dd:
            logger.error(
                f"[OUTER GATE FAILED] OOS Drawdown ({max_dd:.1%}) vuot nguong an toan "
                f"cua Gene ({limit_dd:.1%}). Tu hinh Champion!"
            )
            return
            
        logger.info("🏆 Đạt chuẩn Outer Gate, lưu Champion Model...")
        
        if last_model is None:
            logger.error("[BUG GUARD] last_model là None — không có fold nào train thành công. Hủy lưu.")
            return
            
        model_filename = f"models_champion/MB_allocator_unified_champion.joblib"
        joblib.dump(last_model, model_filename)
        
        meta_filename = f"models_champion/MB_allocator_unified_champion_threshold.json"
        with open(meta_filename, "w", encoding="utf-8") as f:
            json.dump({
                "best_gene": best_gene,
                "oos_pnl": total_oos_pnl,
                "wfo_certified": True,
                "model_type": "MultiOutputRegressor",
                "features": self.get_features(df_full.columns.tolist()),
                "schema_hash": schema_hash  # FIX #2: Lưu schema_hash để detect drift
            }, f, indent=2)
        
        audit_filename = f"models_champion/MB_allocator_unified_champion_oos_audit.jsonl"
        with open(audit_filename, "w", encoding="utf-8") as f:
            f.write(json.dumps({"_type": "AUDIT_HEADER", "stream": "unified", "total_pnl": total_oos_pnl}) + "\n")
            for t in oos_log:
                f.write(json.dumps(t) + "\n")
                
        logger.info(f"✅ Đã lưu OOS Audit và Model {model_filename} cho A_Allocator.")
        
        import shutil
        os.makedirs("cache/models", exist_ok=True)
        promote_path = "cache/models/a_allocator_wfo.joblib"
        shutil.copy(model_filename, promote_path)
        logger.info(f"🚀 [PROMOTE BRIDGE] Champion da duoc phong chuc -> {promote_path}")

        marker_path = "cache/models/.new_champion_ready"
        try:
            with open(marker_path, "w", encoding="utf-8") as mf:
                json.dump({"stream": f"allocator_unified", "oos_pnl": total_oos_pnl}, mf)
            logger.info(f"🔥 [HOT-SWAP] Đã tạo marker {marker_path}")
        except Exception as e:
            logger.warning(f"Lỗi tạo marker hot-swap: {e}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--budget", type=float, default=0)
    parser.add_argument("--stream", type=str, default="unified", nargs="?", help="Stream name (e.g. match2, top2, unified)")
    args = parser.parse_args()
    
    trainer = AllocatorTrainer(stream_name="unified")
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
