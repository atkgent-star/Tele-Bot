import os
import glob
import json
import logging
import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit

from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
from src.mlops.caruana_ensemble_selector import CaruanaGreedySelector, EnsembleWeights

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

    def compute_caruana_portfolio_weights(
        self,
        stream_oof_preds: dict,
        y_true: np.ndarray,
        n_iterations: int = 25,
        use_bagging: bool = True,
    ) -> EnsembleWeights:
        """
        Tính trọng số tối ưu Caruana Greedy Stacking cho Portfolio Allocation (Phase 10).
        """
        selector = CaruanaGreedySelector(n_iterations=n_iterations, loss_fn="brier")
        if use_bagging and len(y_true) > 20:
            return selector.select_bagged(stream_oof_preds, y_true, n_bags=5, frac=0.8)
        return selector.select(stream_oof_preds, y_true)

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
            if mod not in ["m1", "m2", "m3"] or st not in ["match2", "top2"]:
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
            logger.info("⚠️ [A_Allocator Fallback] Không tìm thấy file JSONL audit. Kích hoạt Tuyến 2: Nạp dữ liệu an toàn từ DB (Bảo vệ The Vault 120d)...")
            try:
                from src.data.database import SessionLocal, DailyDraw
                from datetime import datetime, timedelta
                db = SessionLocal()
                draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
                db.close()
                if draws:
                    max_d = max(d.date for d in draws)
                    max_dt = datetime.strptime(str(max_d), "%Y-%m-%d")
                    # Khóa cứng bảo vệ The Vault Holdout 120 ngày (Blocks 121-124)
                    vault_cutoff_dt = max_dt - timedelta(days=120)
                    vault_cutoff = vault_cutoff_dt.strftime("%Y-%m-%d")
                    
                    active_draws = [d for d in draws if str(d.date) < vault_cutoff]
                    logger.info(f"✅ [A_Allocator Fallback] Nạp được {len(active_draws)} ngày từ DB (Đã cô lập The Vault: date < {vault_cutoff})")
                    
                    # S53 FIX: Triệt tiêu mock proba=0.5 và hit giả lập.
                    # Tính toán dựa trên tần suất thực tế và kết quả thật của DB (Zero Lookahead)
                    draw_cache = {}
                    for d in active_draws:
                        d_s = str(d.date)
                        sp_s = str(d.special_prize) if d.special_prize else ""
                        m2_nums = []
                        if d.all_prizes:
                            try:
                                ap = json.loads(d.all_prizes) if isinstance(d.all_prizes, str) else d.all_prizes
                                if isinstance(ap, dict):
                                    for pk in ["DB", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]:
                                        for pv in ap.get(pk, []):
                                            pstr = str(pv).strip()
                                            if len(pstr) >= 2 and pstr[-2:].isdigit():
                                                m2_nums.append(int(pstr[-2:]))
                            except Exception:
                                pass
                        t2_val = int(sp_s[-2:]) if len(sp_s) >= 2 and sp_s[-2:].isdigit() else None
                        if not m2_nums and t2_val is not None:
                            m2_nums.append(t2_val)
                        draw_cache[d_s] = {"top2": t2_val, "match2": m2_nums}

                    for i_idx, d in enumerate(active_draws):
                        if i_idx < 30:
                            continue
                        d_str = str(d.date)
                        actual = draw_cache[d_str]
                        actual_t2 = actual["top2"]
                        actual_m2 = actual["match2"]

                        # Lịch sử 30 ngày trước (Zero Lookahead)
                        past_30 = [draw_cache[str(active_draws[k].date)] for k in range(max(0, i_idx - 30), i_idx)]
                        f30 = np.zeros(100)
                        for p in past_30:
                            for n in p["match2"]:
                                if 0 <= n < 100:
                                    f30[n] += 1.0
                        f30_sum = np.sum(f30)
                        p_emp_m2 = (f30 + 1.0) / (f30_sum + 100.0) * 27.0 if f30_sum > 0 else np.full(100, 0.27)
                        p_emp_m2 = np.clip(p_emp_m2, 0.05, 0.95)

                        f30_t2 = np.zeros(100)
                        for p in past_30:
                            if p["top2"] is not None and 0 <= p["top2"] < 100:
                                f30_t2[p["top2"]] += 1.0
                        f30_t2_sum = np.sum(f30_t2)
                        p_emp_t2 = (f30_t2 + 1.0) / (f30_t2_sum + 100.0) if f30_t2_sum > 0 else np.full(100, 0.01)
                        p_emp_t2 = np.clip(p_emp_t2, 0.001, 0.08)

                        # Chọn Top 5 số có xác suất cao nhất để ghi nhận PnL thực
                        top5_m2 = np.argsort(-p_emp_m2)[:5]
                        top2_t2 = np.argsort(-p_emp_t2)[:2]

                        for num in top5_m2:
                            is_hit_m2 = 1 if num in actual_m2 else 0
                            pnl_m2 = (80.0 - 23.0) if is_hit_m2 else -23.0
                            for mod in ["m1", "m2", "m3"]:
                                records.append({
                                    "date": d_str,
                                    "number": int(num),
                                    "module": mod,
                                    "stream": "match2",
                                    "proba": float(p_emp_m2[num]),
                                    "hit": is_hit_m2,
                                    "pnl": pnl_m2,
                                    "drawdown": 0.0,
                                })

                        for num in top2_t2:
                            is_hit_t2 = 1 if (actual_t2 is not None and num == actual_t2) else 0
                            pnl_t2 = (700.0 - 10.0) if is_hit_t2 else -10.0
                            for mod in ["m1", "m2", "m3"]:
                                records.append({
                                    "date": d_str,
                                    "number": int(num),
                                    "module": mod,
                                    "stream": "top2",
                                    "proba": float(p_emp_t2[num]),
                                    "hit": is_hit_t2,
                                    "pnl": pnl_t2,
                                    "drawdown": 0.0,
                                })
            except Exception as e_db:
                logger.error(f"❌ [A_Allocator Fallback] Lỗi khi nạp từ DB: {e_db}")
                
        if not records:
            logger.warning("Không có dữ liệu OOS audit hoặc DB. Trả về DataFrame rỗng.")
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
                f"m3_{st}_streak", f"m3_{st}_win_rate_7d", f"m3_{st}_win_rate_30d", f"m3_{st}_pnl_7d_momentum", f"m3_{st}_drawdown"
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
        from src.strategy.evolutionary_gym import get_payout_config, resolve_payout_mode
        
        active_payout_mode = resolve_payout_mode()
        payout_cfg = get_payout_config("MB", active_payout_mode)
        
        # 6 targets (chuẩn hóa đơn vị k-VNĐ: Match 115k -> 115.0, 400k -> 400.0, Top 10k -> 10.0, 700k -> 700.0)
        c_m2 = float(payout_cfg.get("match2_cost", 115.0))
        if c_m2 >= 1000:
            c_m2 /= 1000.0
        p_m2 = float(payout_cfg.get("match2_payout", 400.0))
        if p_m2 >= 1000:
            p_m2 /= 1000.0
        c_t2 = float(payout_cfg.get("top2_cost", 10.0))
        if c_t2 >= 1000:
            c_t2 /= 1000.0
        p_t2 = float(payout_cfg.get("top2_payout", 700.0))
        if p_t2 >= 1000:
            p_t2 /= 1000.0
        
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

        for fold in folds:
            # FIX BUG #6: Reset bankroll trong từng fold để chống rò rỉ vốn chéo (Zero Cross-Fold Contamination)
            running_bankroll = INITIAL_BANKROLL
            peak_bankroll = INITIAL_BANKROLL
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
                    "kelly_fraction":   trial.suggest_float("kelly_fraction",  0.01, 0.15, log=True),
                    "max_dd_limit":     trial.suggest_float("max_dd_limit",    0.15, 0.60),
                }
                
                if isinstance(trial.study.sampler, CemeteryAwareSampler) and trial.study.sampler.dead_genes:
                    _space = {
                        "max_depth": {"low": 2, "high": 6, "log": False},
                        "lr": {"low": 0.01, "high": 0.15, "log": True},
                        "sub": {"low": 0.6, "high": 1.0, "log": False},
                        "col": {"low": 0.6, "high": 1.0, "log": False},
                        "lambda": {"low": 0.5, "high": 5.0, "log": False},
                        "kelly_fraction": {"low": 0.01, "high": 0.15, "log": True},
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
                "schema_hash": schema_hash,  # FIX #2: Lưu schema_hash để detect drift
                "payout_mode": active_payout_mode,
                "gate_metrics": {
                    "payout_mode": active_payout_mode,
                    "oos_pnl": total_oos_pnl,
                    "max_dd": max_dd,
                    "max_lose_streak": max_l_streak,
                    "activity_rate": activity_rate,
                },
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

if __name__ == "__main__" and False:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--budget", type=float, default=0)
    parser.add_argument("--stream", type=str, default="unified", nargs="?", help="Stream name (e.g. match2, top2, unified)")
    args = parser.parse_args()
    
    trainer = AllocatorTrainer(stream_name="unified")
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)


# =====================================================================
# SPRINT 51 - EPIC 4: ALLOCATOR TRAINER V2 & TWO-TIER SOFT-GATE
# =====================================================================
from typing import Dict, List, Any, Optional, Tuple, Union
from dataclasses import dataclass
from src.strategy.swarm_consensus_matrix import SwarmConsensusMatrix, SwarmGeneticHarvester
from src.strategy.combinatorial_portfolio_engine import CombinatorialPortfolioEngine, TargetType
from src.strategy.dynamic_leverage_policy import (
    DynamicLeveragePolicy,
    TradingMode,
    MAX_EFFECTIVE_EXPOSURE,
    compute_stream_divergence
)


def compute_allocator_fitness(
    sharpe: float,
    true_roi: float,
    drawdown_penalty: float,
    activity_rate: float = 1.0
) -> float:
    """
    Hàm mục tiêu chuẩn hóa A_Allocator (Sprint 51 - Task 51.7 + Hotfix v2.0).
    Cấu trúc bất biến dấu (Non-Canceling Sign Function):
    - Nếu activity_rate < 20% -> Hard block: return -100.0 (chặn gene tê liệt / Reward Hacking).
    - Nếu Sharpe < 0 hoặc True ROI < 0 -> Penalty luôn âm và tăng theo độ lớn thua lỗ.
    - Nếu cả Sharpe >= 0 và True ROI >= 0 -> Tính Sharpe * True ROI * (1 - DD_Penalty).
    """
    # ANTI-PARALYSIS GATE (Hotfix v2.0): Phạt nặng gene chọn đứng ngoài quá nhiều
    MIN_ACTIVITY_RATE = 0.20  # Bắt buộc trade ít nhất 20% số phiên
    if activity_rate < MIN_ACTIVITY_RATE:
        penalty_scale = (MIN_ACTIVITY_RATE - activity_rate) * 300.0
        return float(-100.0 - penalty_scale)  # Vd: activity=5% -> -145.0

    if sharpe < 0 or true_roi < 0:
        neg_penalty = -(abs(min(sharpe, 0.0)) + abs(min(true_roi, 0.0)))
        return float(neg_penalty * (1.0 + drawdown_penalty))

    # Bonus nhỏ khi tỷ lệ hoạt động cao (khuyến khích tham gia thị trường)
    activity_bonus = min(activity_rate / 0.50, 1.0) * 0.15
    base_fitness = sharpe * true_roi * max(0.0, 1.0 - drawdown_penalty)
    return float(base_fitness * (1.0 + activity_bonus))


def compute_vault_confidence_bound(
    pnl_array: Any,
    n_resamples: int = 1000,
    confidence_level: float = 0.95
) -> Dict[str, Any]:
    """
    Tính toán chặn dưới tin cậy Bootstrap 95% trên The Vault Holdout (Sprint 51 - Task 51.8).
    """
    arr = np.asarray(pnl_array, dtype=np.float64)
    if len(arr) == 0:
        return {
            "mean_pnl": 0.0,
            "lower_bound_95": 0.0,
            "upper_bound_95": 0.0,
            "prob_positive": 0.0,
            "n_samples": 0
        }
    
    rng = np.random.default_rng(42)
    resamples = rng.choice(arr, size=(n_resamples, len(arr)), replace=True)
    mean_resamples = np.mean(resamples, axis=1)
    
    alpha = (1.0 - confidence_level) / 2.0
    lower_val = float(np.percentile(mean_resamples, alpha * 100))
    upper_val = float(np.percentile(mean_resamples, (1.0 - alpha) * 100))
    mean_val = float(np.mean(arr))
    prob_pos = float(np.mean(mean_resamples > 0))
    
    return {
        "mean_pnl": mean_val,
        "lower_bound_95": lower_val,
        "upper_bound_95": upper_val,
        "prob_positive": prob_pos,
        "n_samples": len(arr)
    }


@dataclass
class PolicyGene:
    """Bộ Gen Siêu Tham Số Chính Sách A_Allocator V2."""
    threshold_pct: int = 95
    base_kelly_fraction: float = 0.08
    leverage_cap: float = 2.5
    divergence_gate: float = 0.35
    regime_gate: float = 0.40
    synergy_boost_weight: float = 0.20
    anti_sniper_gate: float = 0.50


OOS_AUDIT_SUMMARY_PATH = "cache/oos_audit_summary.parquet"
OOS_AUDIT_SUMMARY_MAX_BYTES = 5 * 1024 * 1024  # 5 MB hard cap for Cloud Train parity


class AllocatorTrainerV2:
    """
    Bộ Huấn Luyện & Thẩm Định Chính Sách A_Allocator V2 (Meta-Trainer WFO CPCV).
    Tích hợp 100-D Swarm Consensus Matrix, Combinatorial Solver 6 Targets,
    Dynamic Leverage Policy và kiểm định Two-Tier Soft-Gate.
    """

    def __init__(
        self,
        region: str = "MB",
        mode: Optional[str] = None,
        bankroll_vnd: float = 10_000_000.0,
        harvester: Optional[SwarmGeneticHarvester] = None,
        gate_strictness: float = 0.80
    ):
        from src.strategy.evolutionary_gym import resolve_payout_mode
        resolved_mode = resolve_payout_mode(explicit_mode=mode)
        self.region = region
        self.mode = resolved_mode
        self.bankroll_vnd = bankroll_vnd
        self.harvester = harvester or SwarmGeneticHarvester()
        self.gate_strictness = gate_strictness
        self.matrix_engine = SwarmConsensusMatrix(harvester=self.harvester)
        self.combinatorial_engine = CombinatorialPortfolioEngine(region=region, mode=resolved_mode)
        self.leverage_policy = DynamicLeveragePolicy(
            max_exposure_cap=MAX_EFFECTIVE_EXPOSURE,
            base_kelly_fraction=0.08
        )

    def _match_draw_payout(
        self,
        portfolio: Dict[str, Any],
        actual_draw: Dict[str, Any]
    ) -> Tuple[float, Dict[str, Any]]:
        """
        Khớp lệnh danh mục với kết quả mở thưởng thực tế (Zero Lookahead).
        Hỗ trợ Top2, Top3, Match2 và Combos (CB2, CB3, CB4).
        """
        targets = portfolio.get("targets", {})
        gross_payout = 0.0
        hit_details = {}

        # 1. Khớp Top2 (Giải Đặc Biệt)
        actual_top2 = actual_draw.get("top2")
        if "top2" in targets and actual_top2 is not None:
            top2_res = targets["top2"]
            top2_orders = top2_res.orders if hasattr(top2_res, "orders") else top2_res.get("orders", [])
            for ord_item in top2_orders:
                if ord_item.get("number") == actual_top2:
                    payout_val = (ord_item["cost_vnd"] / self.combinatorial_engine.top2_cost) * self.combinatorial_engine.top2_payout
                    gross_payout += payout_val
                    hit_details["top2_hit"] = True

        # 2. Khớp Top3 (3 Chữ Số)
        actual_top3 = str(actual_draw.get("top3", ""))
        if "top3" in targets and actual_top3:
            top3_res = targets["top3"]
            top3_orders = top3_res.orders if hasattr(top3_res, "orders") else top3_res.get("orders", [])
            for ord_item in top3_orders:
                if ord_item.get("selection") == actual_top3:
                    payout_val = (ord_item["cost_vnd"] / self.combinatorial_engine.top3_cost) * self.combinatorial_engine.top3_payout
                    gross_payout += payout_val
                    hit_details["top3_hit"] = True

        # 3. Khớp Match2 (Combo 27 giải)
        actual_match2_list = actual_draw.get("match2_list", [])
        if "match2" in targets and actual_match2_list:
            match2_res = targets["match2"]
            match2_orders = match2_res.orders if hasattr(match2_res, "orders") else match2_res.get("orders", [])
            cost_per_contract = (self.combinatorial_engine.match2_cost / 5.0) * 1_000.0
            payout_per_contract = (self.combinatorial_engine.match2_payout / 5.0) * 1_000.0

            for ord_item in match2_orders:
                num = ord_item.get("number")
                if num in actual_match2_list:
                    times = actual_match2_list.count(num)
                    contracts = int(ord_item["cost_vnd"] / cost_per_contract) if cost_per_contract > 0 else 0
                    payout_val = contracts * times * payout_per_contract
                    gross_payout += payout_val
                    hit_details[f"match2_{num}"] = times

        # 4. Khớp Combos (CB2, CB3, CB4)
        for cb_key, cb_cost, cb_payout in [
            ("cb2", self.combinatorial_engine.cb2_cost, self.combinatorial_engine.cb2_payout),
            ("cb3", self.combinatorial_engine.cb3_cost, self.combinatorial_engine.cb3_payout),
            ("cb4", self.combinatorial_engine.cb4_cost, self.combinatorial_engine.cb4_payout),
        ]:
            if cb_key in targets and actual_match2_list:
                cb_res = targets[cb_key]
                cb_orders = cb_res.orders if hasattr(cb_res, "orders") else cb_res.get("orders", [])
                for ord_item in cb_orders:
                    combo_nums = ord_item.get("combo", [])
                    if combo_nums and all(cn in actual_match2_list for cn in combo_nums):
                        payout_val = (ord_item["cost_vnd"] / cb_cost) * cb_payout
                        gross_payout += payout_val
                        hit_details[f"{cb_key}_hit"] = combo_nums

        return gross_payout, hit_details

    def export_oos_audit_summary(
        self,
        output_path: str = OOS_AUDIT_SUMMARY_PATH,
        audit_dir: str = "models_champion",
        max_size_bytes: int = OOS_AUDIT_SUMMARY_MAX_BYTES,
        apply_calibration: bool = True,
    ) -> Optional[str]:
        """Build compact (<5MB) calibrated OOS summary Parquet from clean root champions only.
        (Đóng gói tóm tắt OOS đã hiệu chuẩn < 5MB, chỉ lấy champion hợp lệ ở root models_champion/.)
        """
        import glob
        audit_candidates = [
            f for f in glob.glob(os.path.join(audit_dir, "*_oos_audit.jsonl"))
            if "allocator" not in os.path.basename(f).lower()
            and "quarantine" not in os.path.basename(f).lower()
        ]
        if not audit_candidates:
            logger.warning(f"⚠️ [OOS-SUMMARY] Không tìm thấy *_oos_audit.jsonl sạch trong {audit_dir}")
            return None

        latest_map: Dict[Tuple[str, str], Tuple[str, float]] = {}
        for af in audit_candidates:
            parts = os.path.basename(af).split("_")
            if len(parts) >= 3 and parts[0].upper() in ("MB", "MT", "MN"):
                mod, st = parts[1].lower(), parts[2].lower()
            elif len(parts) >= 2 and parts[0].lower() in ("m1", "m2", "m3", "m8"):
                mod, st = parts[0].lower(), parts[1].lower()
            else:
                continue
            if mod not in ("m1", "m2", "m3", "m8") or st not in ("match2", "top2", "consensus"):
                continue
            mtime = os.path.getmtime(af)
            key = (mod, "match2" if "match2" in st else "top2")
            if key not in latest_map or mtime > latest_map[key][1]:
                latest_map[key] = (af, mtime)

        rows = []
        calibrator = None
        if apply_calibration:
            try:
                from src.strategy.b2_calibrator import B2_Calibrator
                calibrator = B2_Calibrator()
            except Exception as cal_err:
                logger.warning(f"⚠️ [OOS-SUMMARY] Bỏ qua B2 calibration ({cal_err})")

        for (mod, st), (af, _mtime) in sorted(latest_map.items()):
            stream_key = f"{mod}_{st}"
            already_calibrated = False
            per_file_rows = []
            try:
                with open(af, "r", encoding="utf-8") as f:
                    for line in f:
                        s_line = line.strip()
                        if not s_line:
                            continue
                        try:
                            rec = json.loads(s_line)
                        except Exception:
                            continue
                        if rec.get("_type") == "AUDIT_HEADER":
                            already_calibrated = bool(rec.get("calibrated", False))
                            continue
                        d_str = str(rec.get("date", ""))
                        num_val = rec.get("number")
                        if not d_str or not isinstance(num_val, int) or not (0 <= num_val < 100):
                            continue
                        per_file_rows.append((d_str, stream_key, num_val, float(rec.get("proba", 0.0))))
            except Exception as e_read:
                logger.warning(f"⚠️ [OOS-SUMMARY] Lỗi đọc {af}: {e_read}")
                continue

            if not per_file_rows:
                continue
            raw_probs = np.array([r[3] for r in per_file_rows], dtype=np.float64)
            if calibrator is not None and not already_calibrated:
                try:
                    raw_probs = np.asarray(calibrator.calibrate_array(stream_key, raw_probs), dtype=np.float64)
                except Exception as cal_arr_err:
                    logger.debug(f"[OOS-SUMMARY] calibrate_array fallback cho {stream_key}: {cal_arr_err}")
            for idx_r, (d_str, s_k, num_val, _orig_p) in enumerate(per_file_rows):
                rows.append({
                    "date": d_str,
                    "stream_key": s_k,
                    "number": int(num_val),
                    "proba": float(raw_probs[idx_r]),
                })

        # Also merge newer strict OOS tickets from root *_audit.json (phủ đầy đủ cửa sổ The Vault gần nhất)
        audit_json_files = [
            f for f in glob.glob(os.path.join(audit_dir, "*_audit.json"))
            if not os.path.basename(f).upper().startswith("PF_")
            and "allocator" not in os.path.basename(f).lower()
            and "quarantine" not in os.path.basename(f).lower()
        ]
        for aj in sorted(audit_json_files):
            parts = os.path.basename(aj).split("_")
            if len(parts) >= 3 and parts[0].upper() in ("MB", "MT", "MN"):
                mod, st = parts[1].lower(), parts[2].lower()
            elif len(parts) >= 2 and parts[0].lower() in ("m1", "m2", "m3", "m8"):
                mod, st = parts[0].lower(), parts[1].lower()
            else:
                continue
            if mod not in ("m1", "m2", "m3", "m8") or st not in ("match2", "top2", "consensus"):
                continue
            stream_key = f"{mod}_{'match2' if 'match2' in st else 'top2'}"
            try:
                with open(aj, "r", encoding="utf-8") as f_aj:
                    ad = json.load(f_aj)
                if str(ad.get("status", "PASS")).upper() == "FAIL":
                    continue
                tickets = (ad.get("ledger") or {}).get("tickets") or []
                ticket_rows = []
                for tk in tickets:
                    d_str = str(tk.get("date", ""))[:10]
                    p_val = float(tk.get("proba", 0.0))
                    pair = tk.get("pair") or []
                    for tok in pair:
                        tok_s = str(tok).strip()
                        if d_str and tok_s.isdigit():
                            n_i = int(tok_s) % 100
                            ticket_rows.append((d_str, stream_key, n_i, p_val))
                if not ticket_rows:
                    continue
                t_probs = np.array([r[3] for r in ticket_rows], dtype=np.float64)
                if calibrator is not None:
                    try:
                        t_probs = np.asarray(calibrator.calibrate_array(stream_key, t_probs), dtype=np.float64)
                    except Exception:
                        pass
                for idx_t, (d_str, s_k, n_i, _p) in enumerate(ticket_rows):
                    rows.append({
                        "date": d_str,
                        "stream_key": s_k,
                        "number": int(n_i),
                        "proba": float(t_probs[idx_t]),
                    })
            except Exception as e_aj:
                logger.debug(f"[OOS-SUMMARY] Bỏ qua audit json {aj}: {e_aj}")

        if not rows:
            return None

        df_sum = pd.DataFrame(rows)
        df_sum["number"] = df_sum["number"].astype(np.uint8)
        df_sum["proba"] = df_sum["proba"].astype(np.float32)
        df_sum = (
            df_sum.sort_values(["date", "stream_key", "number"])
            .drop_duplicates(subset=["date", "stream_key", "number"], keep="last")
            .reset_index(drop=True)
        )

        out_dir = os.path.dirname(output_path) or "."
        os.makedirs(out_dir, exist_ok=True)
        df_sum.to_parquet(output_path, index=False)

        # Hard cap guard: trim oldest dates if file exceeds max_size_bytes (5 MB)
        while os.path.exists(output_path) and os.path.getsize(output_path) >= max_size_bytes:
            uniq_dates = sorted(df_sum["date"].unique())
            if len(uniq_dates) <= 60:
                break
            drop_cutoff = uniq_dates[max(1, len(uniq_dates) // 5)]
            df_sum = df_sum[df_sum["date"] >= drop_cutoff].reset_index(drop=True)
            df_sum.to_parquet(output_path, index=False)

        size_mb = os.path.getsize(output_path) / (1024.0 * 1024.0)
        logger.info(f"✅ [OOS-SUMMARY] Đã xuất {output_path}: {len(df_sum)} rows, {size_mb:.2f} MB")
        return output_path

    def _build_raw_daily_eval_cache(
        self,
        dates: List[str],
        sample_preds_cache: Dict[str, Dict[str, np.ndarray]],
        draw_map: Dict[str, Dict[str, Any]],
        regime_parquet_path: Optional[str] = None,
        prior_peak_history: Optional[List[float]] = None,
    ) -> Dict[str, np.ndarray]:
        """
        Precompute ma trận danh mục giải tổ hợp 6 Targets cho tất cả các ngày (FIX-3 Vectorize).
        Bổ sung regime_scores (nhân quả từ regime_stats_12d), anti_sniper_penalties và signal_conf_pcts z-score theo ngày.
        """
        div_vals = []
        has_synergies = []
        n_aks = []
        raw_costs = []
        raw_pnls = []
        regime_scores = []
        anti_sniper_penalties = []
        signal_conf_pcts = []
        daily_peak_vals = []
        peak_history: List[float] = [
            float(x) for x in (prior_peak_history or []) if np.isfinite(x) and float(x) > 0.0
        ]
        consecutive_raw_losses = 0

        # Load causal Market Regime history (strictly < d_str percentile rank of regime_dim_1)
        reg_pq = regime_parquet_path if regime_parquet_path is not None else f"cache/regime_stats_12d_{self.region}.parquet"
        causal_regime_map: Dict[str, float] = {}
        if reg_pq and os.path.exists(reg_pq):
            try:
                _rdf = pd.read_parquet(reg_pq)
                if not _rdf.empty and "date" in _rdf.columns and "regime_dim_1" in _rdf.columns:
                    _rdf = _rdf.assign(_d10=_rdf["date"].astype(str).str.slice(0, 10)).sort_values("_d10").drop_duplicates("_d10")
                    _d_list = _rdf["_d10"].tolist()
                    _h_vals = pd.to_numeric(_rdf["regime_dim_1"], errors="coerce").ffill().fillna(0.986).values
                    for idx_r, d10 in enumerate(_d_list):
                        if idx_r >= 5:
                            hist = _h_vals[:idx_r]
                            pct_rank = float(np.mean(hist <= _h_vals[idx_r]))
                            # Lower Shannon Entropy H => higher regime health score (R4-1 causal)
                            causal_regime_map[d10] = float(np.clip(1.0 - pct_rank, 0.05, 0.95))
                        else:
                            causal_regime_map[d10] = 0.50
            except Exception as _re:
                logger.debug(f"[A_Allocator V2] Không đọc được regime parquet {reg_pq}: {_re}")

        for idx_d, d_str in enumerate(dates):
            if (idx_d + 1) % 250 == 0 or idx_d == len(dates) - 1:
                logger.info(f"  ⚡ Precomputing ma trận: {idx_d + 1}/{len(dates)} ngày ({((idx_d + 1)/len(dates))*100:.1f}%)...")

            preds = sample_preds_cache.get(d_str, {})
            actual = draw_map.get(d_str, {})
            tensor_res = self.matrix_engine.compute_number_tensor(preds, date=d_str)
            div_val = compute_stream_divergence(preds)
            raw_portfolio = self.combinatorial_engine.solve_all_targets(tensor_res)
            raw_cost = float(raw_portfolio.get("total_portfolio_cost", 0.0))

            synergy = tensor_res.get("synergy_signals", {})
            alpha_kings = synergy.get("alpha_king_match2", [])
            super_snipers = synergy.get("super_sniper_top2", [])
            has_strong_synergy = len(alpha_kings) > 0 or len(super_snipers) > 0
            n_ak = len(alpha_kings)

            # Causal regime score (from 16-D MarketRegime parquet) & scale-invariant z-score signal conviction
            t_mat = tensor_res.get("tensor_matrix")
            d10_key = str(d_str)[:10]
            regime_sc = causal_regime_map.get(d10_key, 0.70)
            conf_pct = 50.0
            if t_mat is not None and len(t_mat) > 0:
                p_col = np.asarray(t_mat[:, 0], dtype=np.float64)
                p_std = float(np.std(p_col))
                if d10_key not in causal_regime_map:
                    p_sum = float(np.sum(p_col))
                    if p_sum > 0:
                        p_norm = p_col / p_sum
                        p_pos = p_norm[p_norm > 0]
                        entropy_val = float(-np.sum(p_pos * np.log2(p_pos)))
                        norm_ent = min(1.0, max(0.0, entropy_val / 6.643856))
                        regime_sc = float(np.clip(0.95 - 0.60 * norm_ent, 0.25, 0.95))
                if p_std > 1e-7:
                    peak_val = float(np.max(p_col))
                    # Causal expanding percentile rank of daily peak conviction (Xếp hạng phân vị nhân quả không nhìn trước)
                    if len(peak_history) >= 5:
                        hist_arr = np.asarray(peak_history, dtype=np.float64)
                        pct_rank = float(np.mean(hist_arr <= peak_val))
                        conf_pct = float(np.clip(25.0 + 70.0 * pct_rank, 20.0, 95.0))
                    else:
                        z_top = float((peak_val - np.median(p_col)) / (p_std + 1e-8))
                        conf_pct = float(np.clip(45.0 + min(z_top, 4.0) * 8.0, 25.0, 85.0))
                    peak_history.append(peak_val)
                    day_peak_out = peak_val
                else:
                    conf_pct = 40.0
                    day_peak_out = np.nan
            else:
                day_peak_out = np.nan

            # Causal anti-sniper penalty strictly BEFORE evaluating day idx_d
            anti_pen = float(max(0.30, 1.0 - 0.15 * consecutive_raw_losses))

            raw_gross_payout, _ = self._match_draw_payout(raw_portfolio, actual)
            raw_pnl = raw_gross_payout - raw_cost
            if raw_cost > 0:
                if raw_pnl <= 0:
                    consecutive_raw_losses += 1
                else:
                    consecutive_raw_losses = 0

            div_vals.append(div_val)
            has_synergies.append(has_strong_synergy)
            n_aks.append(n_ak)
            raw_costs.append(raw_cost)
            raw_pnls.append(raw_pnl)
            regime_scores.append(regime_sc)
            anti_sniper_penalties.append(anti_pen)
            signal_conf_pcts.append(conf_pct)
            daily_peak_vals.append(day_peak_out)

        return {
            "div_vals": np.asarray(div_vals, dtype=np.float64),
            "has_synergies": np.asarray(has_synergies, dtype=bool),
            "n_aks": np.asarray(n_aks, dtype=np.int32),
            "raw_costs": np.asarray(raw_costs, dtype=np.float64),
            "raw_pnls": np.asarray(raw_pnls, dtype=np.float64),
            "regime_scores": np.asarray(regime_scores, dtype=np.float64),
            "anti_sniper_penalties": np.asarray(anti_sniper_penalties, dtype=np.float64),
            "signal_conf_pcts": np.asarray(signal_conf_pcts, dtype=np.float64),
            "peak_vals": np.asarray(daily_peak_vals, dtype=np.float64),
        }

    def _batch_evaluate_policy_gene(
        self,
        gene: PolicyGene,
        eval_cache: Dict[str, np.ndarray],
        bankroll_vnd: float = 10_000_000.0
    ) -> Dict[str, Any]:
        """
        Đánh giá PolicyGene song song với toàn bộ 7 tham số PolicyGene & Drawdown Circuit Breaker.
        (Evaluates all 7 PolicyGene parameters cleanly + causal Drawdown Circuit Breaker.)
        """
        div_vals = eval_cache["div_vals"]
        has_synergies = eval_cache["has_synergies"]
        n_aks = eval_cache["n_aks"]
        raw_costs = eval_cache["raw_costs"]
        raw_pnls = eval_cache["raw_pnls"]
        N = len(div_vals)

        if N == 0:
            return {
                "fitness": -100.0,
                "daily_pnls": np.array([]),
                "daily_costs": np.array([]),
                "sharpe": 0.0,
                "true_roi": 0.0,
                "dd_penalty": 1.0,
                "activity_rate": 0.0
            }

        regime_scores = eval_cache.get("regime_scores", np.full(N, 0.70, dtype=np.float64))
        anti_sniper_penalties = eval_cache.get("anti_sniper_penalties", np.ones(N, dtype=np.float64))
        signal_conf_pcts = eval_cache.get("signal_conf_pcts", np.full(N, 90.0, dtype=np.float64))

        # 1. Activate ALL PolicyGene gates cleanly (Kích hoạt đủ bộ gen PolicyGene)
        no_trade = (
            (div_vals > gene.divergence_gate)
            | (regime_scores < gene.regime_gate)
            | (anti_sniper_penalties < gene.anti_sniper_gate)
            | (signal_conf_pcts < float(gene.threshold_pct))
        )
        sniper = (~no_trade) & has_synergies & (div_vals <= min(0.15, gene.divergence_gate))
        defensive = (~no_trade) & (~sniper) & (div_vals > 0.25)
        balanced = (~no_trade) & (~sniper) & (~defensive)

        synergy_mult = 1.0 + max(0.0, float(gene.synergy_boost_weight))
        leverages = np.zeros(N, dtype=np.float64)
        sniper_lev = np.where(n_aks >= 2, 2.5, 2.0) * synergy_mult
        leverages[sniper] = np.minimum(gene.leverage_cap, sniper_lev[sniper])
        leverages[defensive] = np.minimum(gene.leverage_cap, 0.5)
        balanced_lev = np.where(has_synergies, 1.0 + 0.5 * max(0.0, float(gene.synergy_boost_weight)), 1.0)
        leverages[balanced] = np.minimum(gene.leverage_cap, balanced_lev[balanced])

        raw_exposures = gene.base_kelly_fraction * leverages
        base_effective_exps = np.minimum(raw_exposures, MAX_EFFECTIVE_EXPOSURE)

        # 2. Causal Drawdown Circuit Breaker across sequence t = 0..N-1 (Chốt chặn Drawdown thực tế)
        daily_pnls = np.zeros(N, dtype=np.float64)
        daily_costs = np.zeros(N, dtype=np.float64)
        scale_factors = np.zeros(N, dtype=np.float64)
        equity = float(bankroll_vnd)
        peak = float(bankroll_vnd)
        safe_raw_costs = np.maximum(raw_costs, 1e-8)

        for t in range(N):
            if no_trade[t]:
                continue
            recent_dd = (peak - equity) / peak if peak > 0 else 0.0
            if recent_dd >= 0.30:
                cb_mult = 0.0
            elif recent_dd >= 0.20:
                cb_mult = 0.25
            elif recent_dd >= 0.10:
                cb_mult = 0.50
            else:
                cb_mult = 1.0

            eff_exp = float(base_effective_exps[t]) * cb_mult
            if eff_exp <= 0.0:
                continue
            budget_ceiling = equity * eff_exp
            desired_cost = float(raw_costs[t] * leverages[t])
            if desired_cost > budget_ceiling:
                sf = budget_ceiling / float(safe_raw_costs[t])
            else:
                sf = float(leverages[t]) * cb_mult

            scale_factors[t] = sf
            d_pnl = float(raw_pnls[t]) * sf
            d_cost = float(raw_costs[t]) * sf
            daily_pnls[t] = d_pnl
            daily_costs[t] = d_cost
            equity += d_pnl
            if equity > peak:
                peak = equity

        n_active_days = int(np.sum(scale_factors > 0))
        activity_rate = n_active_days / max(N, 1)

        mean_p = float(np.mean(daily_pnls))
        std_p = float(np.std(daily_pnls))
        sharpe = (mean_p / (std_p + 1e-8)) * np.sqrt(252) if std_p > 0 else 0.0

        total_cost = float(np.sum(daily_costs))
        true_roi = (float(np.sum(daily_pnls)) / (total_cost + 1e-8)) if total_cost > 0 else 0.0

        # Vectorized Peak-to-Trough Drawdown
        equity_curve = bankroll_vnd + np.cumsum(daily_pnls)
        peaks = np.maximum.accumulate(equity_curve)
        drawdowns = (peaks - equity_curve) / np.maximum(peaks, 1e-8)
        max_dd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0
        dd_penalty = min(max_dd, 1.0)

        fitness = compute_allocator_fitness(sharpe, true_roi, dd_penalty, activity_rate=activity_rate)
        return {
            "fitness": float(fitness),
            "daily_pnls": daily_pnls,
            "daily_costs": daily_costs,
            "sharpe": sharpe,
            "true_roi": true_roi,
            "dd_penalty": dd_penalty,
            "activity_rate": activity_rate
        }

    def simulate_single_day(
        self,
        date: str,
        model_predictions: Dict[str, np.ndarray],
        actual_draw: Dict[str, Any],
        gene: PolicyGene,
        bankroll_vnd: Optional[float] = None,
        recent_drawdown_pct: float = 0.0,
        stake_frac: Optional[float] = None,
        regime_score: float = 0.70,
        anti_sniper_penalty: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Mô phỏng giao dịch thực tế cho 1 ngày với danh mục 6 Targets.
        Tích hợp đầy đủ 7 tham số của PolicyGene + Drawdown Circuit Breaker.
        """
        bankroll = bankroll_vnd or self.bankroll_vnd

        # 1. Tính toán ma trận đồng thuận 100 số
        tensor_res = self.matrix_engine.compute_number_tensor(model_predictions, date=date)

        # Triệt tiêu hiện tượng std xuyên luồng gây divergence = 0.80
        divergence_val = compute_stream_divergence(model_predictions)

        # Áp dụng base_kelly_fraction từ PolicyGene đang tối ưu
        self.leverage_policy.base_kelly_fraction = float(gene.base_kelly_fraction)

        # 2. Đánh giá trạng thái giao dịch với đầy đủ 7 tham số của Gene & recent_drawdown_pct
        stance = self.leverage_policy.evaluate_trading_stance(
            tensor_result=tensor_res,
            divergence_score=divergence_val,
            anti_sniper_penalty=anti_sniper_penalty,
            regime_score=regime_score,
            p_abs_threshold=float(gene.threshold_pct) / 100.0,
            recent_drawdown_pct=recent_drawdown_pct,
            divergence_gate=float(gene.divergence_gate),
            regime_gate=float(gene.regime_gate),
            anti_sniper_gate=float(gene.anti_sniper_gate),
            leverage_cap=float(gene.leverage_cap),
            synergy_boost_weight=float(gene.synergy_boost_weight),
        )

        # Apply external stake_frac cap from caller if supplied (Áp dụng trần stake_frac nếu caller truyền vào)
        if stake_frac is not None:
            if float(stake_frac) <= 0.0:
                stance["mode"] = TradingMode.NO_TRADE
                stance["leverage_multiplier"] = 0.0
                stance["effective_exposure_fraction"] = 0.0
                stance["risk_gate_passed"] = False
            else:
                stance["effective_exposure_fraction"] = min(
                    float(stance.get("effective_exposure_fraction", 0.0)),
                    float(stake_frac),
                )

        # 3. Sinh danh mục 6 Targets
        raw_portfolio = self.combinatorial_engine.solve_all_targets(tensor_res)

        # 4. Áp dụng đòn bẩy và điều chỉnh vốn
        scaled_portfolio = self.leverage_policy.apply_leverage_to_portfolio(
            master_portfolio=raw_portfolio,
            stance_result=stance,
            bankroll_vnd=bankroll
        )

        # Nếu NO_TRADE -> PnL = 0
        if stance.get("mode") == TradingMode.NO_TRADE:
            return {
                "date": date,
                "portfolio_cost": 0.0,
                "realized_pnl": 0.0,
                "return_pct": 0.0,
                "stance": stance,
                "hit_details": {}
            }

        # 5. Khớp kết quả thực tế để tính PnL thực (Realized PnL)
        gross_payout, hit_details = self._match_draw_payout(scaled_portfolio, actual_draw)
        total_cost = scaled_portfolio.get("total_portfolio_cost", 0.0)
        realized_pnl = gross_payout - total_cost
        ret_pct = (realized_pnl / (total_cost + 1e-8)) * 100.0 if total_cost > 0 else 0.0

        return {
            "date": date,
            "portfolio_cost": total_cost,
            "gross_payout": gross_payout,
            "realized_pnl": realized_pnl,
            "return_pct": ret_pct,
            "stance": stance,
            "hit_details": hit_details
        }

    def run_chronological_cpcv(
        self,
        raw_tuning_cache: Dict[str, np.ndarray],
        n_folds: int = 5,
        n_trials_per_fold: int = 20,
        purge_days: int = 5,
        time_budget_seconds: float = 0.0,
        storage_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run genuine N-fold chronological CPCV with strictly disjoint train/val folds.
        (Chạy N-fold CPCV theo đúng thứ tự thời gian, tối ưu Optuna trên train_idx và chấm OOS trên val_idx tách biệt.)
        """
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        N = len(raw_tuning_cache.get("div_vals", []))
        if N < 4:
            raise ValueError(f"CPCV cần tối thiểu 4 mẫu, hiện có {N}")

        eff_folds = min(int(n_folds), max(2, N // 6))
        if eff_folds > N:
            eff_folds = max(2, N)

        fold_bounds = np.array_split(np.arange(N), eff_folds)
        oos_daily_pnls: List[float] = []
        fold_results: List[Dict[str, Any]] = []
        total_trials = 0
        per_fold_timeout = (time_budget_seconds / eff_folds) if time_budget_seconds > 0 else None

        def _slice_cache(idx_arr: np.ndarray) -> Dict[str, np.ndarray]:
            return {k: v[idx_arr] for k, v in raw_tuning_cache.items()}

        for fold_id, val_idx in enumerate(fold_bounds):
            if len(val_idx) == 0:
                continue
            val_start = int(val_idx[0])
            val_end = int(val_idx[-1]) + 1
            eff_purge = int(purge_days)
            train_idx = np.concatenate([
                np.arange(0, max(0, val_start - eff_purge)),
                np.arange(min(N, val_end + eff_purge), N),
            ])
            while len(train_idx) < 4 and eff_purge > 0:
                eff_purge -= 1
                train_idx = np.concatenate([
                    np.arange(0, max(0, val_start - eff_purge)),
                    np.arange(min(N, val_end + eff_purge), N),
                ])
            if len(train_idx) == 0:
                continue

            # Guarantee 100% disjointness between Optuna fit set and OOS val set
            assert set(train_idx.tolist()).isdisjoint(set(val_idx.tolist())), "CPCV train/val overlap detected"

            train_cache = _slice_cache(train_idx)
            val_cache = _slice_cache(val_idx)

            def _fold_obj(trial, _tc=train_cache):
                gene = PolicyGene(
                    threshold_pct=trial.suggest_int("threshold_pct", 40, 82),
                    base_kelly_fraction=trial.suggest_float("base_kelly_fraction", 0.03, 0.10, log=True),
                    leverage_cap=trial.suggest_float("leverage_cap", 0.5, 2.5),
                    divergence_gate=trial.suggest_float("divergence_gate", 0.20, 0.50),
                    regime_gate=trial.suggest_float("regime_gate", 0.25, 0.70),
                    synergy_boost_weight=trial.suggest_float("synergy_boost_weight", 0.05, 0.35),
                    anti_sniper_gate=trial.suggest_float("anti_sniper_gate", 0.25, 0.70),
                )
                return float(self._batch_evaluate_policy_gene(gene, _tc, self.bankroll_vnd)["fitness"])

            # Persist fold Optuna trials to SQLite when storage_url is provided (Lưu trials CPCV vào SQLite khi có storage_url)
            study_kwargs: Dict[str, Any] = {
                "direction": "maximize",
                "sampler": optuna.samplers.TPESampler(seed=42 + fold_id),
            }
            if storage_url:
                study_kwargs["study_name"] = f"allocator_v2_policy_wfo_fold{fold_id}"
                study_kwargs["storage"] = storage_url
                study_kwargs["load_if_exists"] = True
            fold_study = optuna.create_study(**study_kwargs)
            fold_study.optimize(
                _fold_obj,
                n_trials=max(1, int(n_trials_per_fold)),
                timeout=per_fold_timeout,
                n_jobs=1,
                show_progress_bar=False,
            )
            total_trials += len(fold_study.trials)
            fold_gene = PolicyGene(**fold_study.best_params)
            val_eval = self._batch_evaluate_policy_gene(fold_gene, val_cache, self.bankroll_vnd)
            fold_oos = val_eval["daily_pnls"].tolist()
            oos_daily_pnls.extend(fold_oos)
            fold_results.append({
                "fold_id": fold_id,
                "train_idx": train_idx.tolist(),
                "val_idx": val_idx.tolist(),
                "best_gene": fold_gene,
                "val_fitness": float(val_eval["fitness"]),
                "val_sharpe": float(val_eval["sharpe"]),
                "val_mean_pnl": float(np.mean(fold_oos)) if fold_oos else 0.0,
            })

        if not fold_results:
            raise RuntimeError("CPCV không tạo được fold hợp lệ nào")

        # Select winning fold's PolicyGene by strictly Out-of-Sample val_fitness
        best_fold = max(fold_results, key=lambda r: r["val_fitness"])
        return {
            "best_gene": best_fold["best_gene"],
            "oos_daily_pnls": oos_daily_pnls,
            "fold_results": fold_results,
            "total_trials": total_trials,
            "n_folds": len(fold_results),
        }

    def verify_two_tier_soft_gate(
        self,
        cpcv_daily_pnls: List[float],
        vault_daily_pnls: List[float],
        strictness: Optional[float] = None,
        n_trials: int = 1,
        min_cpcv_sharpe: float = 0.70,
        max_cpcv_dd: float = 0.35,
        min_cpcv_dsr: float = 0.85,
    ) -> Dict[str, Any]:
        """
        Kiểm định Cổng 2 Tầng (Two-Tier Soft-Gate) — Hotfix v2.0 + Forensic Gate (Sharpe>=0.70, MaxDD<=0.35, DSR>=0.85).
        """
        from scipy.stats import skew, kurtosis
        from src.strategy.trainers.base_stream_trainer import compute_deflated_sharpe_ratio

        target_strictness = strictness if strictness is not None else getattr(self, "gate_strictness", 0.80)
        cpcv_arr = np.asarray(cpcv_daily_pnls, dtype=np.float64)
        cpcv_mean = float(np.mean(cpcv_arr)) if len(cpcv_arr) > 0 else 0.0
        cpcv_std = float(np.std(cpcv_arr)) if len(cpcv_arr) > 0 else 1.0
        cpcv_sharpe = (cpcv_mean / (cpcv_std + 1e-8)) * np.sqrt(252) if cpcv_std > 0 else 0.0

        # Peak-to-trough MaxDD & DSR trên chuỗi OOS CPCV
        if len(cpcv_arr) > 0:
            eq_curve = float(self.bankroll_vnd) + np.cumsum(cpcv_arr)
            pk_curve = np.maximum.accumulate(np.maximum(eq_curve, 1e-8))
            dd_curve = (pk_curve - eq_curve) / np.maximum(pk_curve, 1e-8)
            cpcv_max_dd = float(np.max(dd_curve))
            skew_val = float(skew(cpcv_arr)) if len(cpcv_arr) >= 3 and cpcv_std > 1e-9 else 0.0
            kurt_val = float(kurtosis(cpcv_arr, fisher=False)) if len(cpcv_arr) >= 4 and cpcv_std > 1e-9 else 3.0
            cpcv_dsr = float(
                compute_deflated_sharpe_ratio(
                    sharpe_observed=cpcv_sharpe,
                    n_trials=max(1, int(n_trials)),
                    n_obs=len(cpcv_arr),
                    skew=skew_val,
                    kurtosis=kurt_val,
                )
            )
        else:
            cpcv_max_dd = 1.0
            cpcv_dsr = 0.0

        # Tier 1: CPCV activity + PnL + Sharpe + MaxDD + DSR
        cpcv_active_days = sum(1 for p in cpcv_daily_pnls if p != 0.0)
        cpcv_activity_rate = cpcv_active_days / max(len(cpcv_daily_pnls), 1)
        tier1_passed = bool(
            cpcv_mean > 0.0
            and cpcv_sharpe >= float(min_cpcv_sharpe)
            and cpcv_max_dd <= float(max_cpcv_dd)
            and cpcv_dsr >= float(min_cpcv_dsr)
            and cpcv_activity_rate >= 0.20
        )

        # Tier 2: Vault Bootstrap + Activity Guard (Hotfix v2.0)
        vault_arr = np.asarray(vault_daily_pnls, dtype=np.float64)
        vault_active_days = sum(1 for p in vault_daily_pnls if p != 0.0)
        vault_activity_rate = vault_active_days / max(len(vault_daily_pnls), 1)
        vault_mean_pnl = float(np.mean(vault_arr)) if len(vault_arr) > 0 else 0.0

        # Chặn gene toàn-0 vượt cổng: yêu cầu tối thiểu 15% phiên có giao dịch THỰC
        if vault_activity_rate < 0.15 or vault_active_days < 10:
            tier2_passed = False
            vault_res = {"lower_bound_95": 0.0, "prob_positive": 0.0, "mean_pnl": vault_mean_pnl,
                         "n_samples": len(vault_arr), "note": f"FAIL: vault_activity={vault_activity_rate:.1%} < 15%"}
        else:
            vault_res = compute_vault_confidence_bound(vault_daily_pnls, n_resamples=1000, confidence_level=0.95)
            # lower_bound_95 phải > 0 (không cho phép bằng 0 — bẫy gene toàn-0)
            tier2_passed = bool(
                (vault_res["lower_bound_95"] > 0.0 and vault_mean_pnl > 0.0)
                or vault_res["prob_positive"] >= target_strictness
            )

        all_passed = tier1_passed and tier2_passed

        return {
            "passed": all_passed,
            "tier1_cpcv_passed": tier1_passed,
            "tier2_vault_passed": tier2_passed,
            "cpcv_metrics": {
                "mean_pnl": cpcv_mean,
                "sharpe": cpcv_sharpe,
                "max_dd": cpcv_max_dd,
                "dsr": cpcv_dsr,
                "total_days": len(cpcv_arr),
                "activity_rate": cpcv_activity_rate
            },
            "vault_metrics": {
                "activity_rate": vault_activity_rate,
                "active_days": vault_active_days,
                "mean_pnl": vault_mean_pnl
            },
            "vault_bootstrap": vault_res
        }

    def _build_real_preds_cache(
        self,
        eval_dates: List[str],
        active_dates: List[str],
        draw_map: Dict[str, Dict[str, Any]],
        vault_cutoff: str,
        summary_parquet_path: str = OOS_AUDIT_SUMMARY_PATH,
    ) -> Dict[str, Dict[str, np.ndarray]]:
        """
        Xây dựng cache dự đoán tín hiệu đã hiệu chuẩn (Zero Lookahead) cho A_Allocator V2.
        Ưu tiên 1: Đọc cache/oos_audit_summary.parquet (< 5MB, tương thích Cloud GPU Kaggle).
        Ưu tiên 2: Đọc từ root models_champion/*_oos_audit.jsonl sạch (KHÔNG đọc retired/legacy_zombies),
                   hiệu chuẩn qua B2_Calibrator để đồng nhất phân phối Live Serve.
        """
        import glob
        preds_cache: Dict[str, Dict[str, np.ndarray]] = {}
        audit_data: Dict[str, Dict[str, Dict[int, float]]] = {}
        loaded_from_parquet = False

        # Priority 1: Compact Calibrated OOS Summary Parquet (tự động refresh nếu cũ hơn vault_cutoff và local có *_audit.json mới hơn)
        if summary_parquet_path and os.path.exists(summary_parquet_path):
            try:
                df_sum = pd.read_parquet(summary_parquet_path)
                if (
                    summary_parquet_path == OOS_AUDIT_SUMMARY_PATH
                    and not df_sum.empty
                    and "date" in df_sum.columns
                    and str(df_sum["date"].astype(str).max())[:10] < str(vault_cutoff)[:10]
                    and glob.glob("models_champion/*_audit.json")
                ):
                    refreshed = self.export_oos_audit_summary(output_path=summary_parquet_path, apply_calibration=True)
                    if refreshed and os.path.exists(summary_parquet_path):
                        df_sum = pd.read_parquet(summary_parquet_path)
                if not df_sum.empty and {"date", "stream_key", "number", "proba"}.issubset(df_sum.columns):
                    for d_str, s_k, num_val, p_val in zip(
                        df_sum["date"].astype(str),
                        df_sum["stream_key"].astype(str),
                        df_sum["number"].astype(int),
                        df_sum["proba"].astype(float),
                    ):
                        if 0 <= num_val < 100:
                            audit_data.setdefault(d_str, {}).setdefault(s_k, {})[num_val] = p_val
                    loaded_from_parquet = bool(audit_data)
                    if loaded_from_parquet:
                        logger.info(f"✅ [A_ALLOCATOR V2] Đã nạp OOS calibrated cache từ {summary_parquet_path} ({len(audit_data)} ngày)")
            except Exception as pq_err:
                logger.warning(f"⚠️ [A_ALLOCATOR V2] Không đọc được {summary_parquet_path}, fallback sang JSONL: {pq_err}")

        # Priority 2: Clean root models_champion/*_oos_audit.jsonl + B2_Calibrator (bỏ retired/legacy_zombies)
        if not loaded_from_parquet:
            audit_files = [
                f for f in glob.glob("models_champion/*_oos_audit.jsonl")
                if "allocator" not in os.path.basename(f).lower()
                and "quarantine" not in os.path.basename(f).lower()
            ]
            calibrator = None
            try:
                from src.strategy.b2_calibrator import B2_Calibrator
                calibrator = B2_Calibrator()
            except Exception:
                pass

            for af in audit_files:
                bname = os.path.basename(af)
                parts = bname.split("_")
                if len(parts) >= 3 and parts[0].upper() in ("MB", "MT", "MN"):
                    mod, st = parts[1].lower(), parts[2].lower()
                elif len(parts) >= 2 and parts[0].lower() in ("m1", "m2", "m3", "m8"):
                    mod, st = parts[0].lower(), parts[1].lower()
                else:
                    continue
                if mod not in ["m1", "m2", "m3", "m8"] or st not in ["match2", "top2", "consensus"]:
                    continue
                key_st = "match2" if "match2" in st else "top2"
                key_name = f"{mod}_{key_st}"
                raw_records = []
                already_cal = False
                try:
                    with open(af, "r", encoding="utf-8") as f:
                        for line in f:
                            if "AUDIT_HEADER" in line:
                                try:
                                    hdr = json.loads(line.strip())
                                    already_cal = bool(hdr.get("calibrated", False))
                                except Exception:
                                    pass
                                continue
                            t = json.loads(line.strip())
                            d_str = str(t.get("date", ""))
                            num_val = t.get("number")
                            if d_str and isinstance(num_val, int) and 0 <= num_val < 100:
                                raw_records.append((d_str, num_val, float(t.get("proba", 0.0))))
                except Exception as e_af:
                    logger.debug(f"Lỗi đọc file audit {af}: {e_af}")
                    continue

                if raw_records:
                    probs_arr = np.array([r[2] for r in raw_records], dtype=np.float64)
                    if calibrator is not None and not already_cal:
                        try:
                            probs_arr = np.asarray(calibrator.calibrate_array(key_name, probs_arr), dtype=np.float64)
                        except Exception:
                            pass
                    for idx_r, (d_str, num_val, _p) in enumerate(raw_records):
                        audit_data.setdefault(d_str, {}).setdefault(key_name, {})[num_val] = float(probs_arr[idx_r])

            if audit_data and summary_parquet_path == OOS_AUDIT_SUMMARY_PATH:
                try:
                    self.export_oos_audit_summary(output_path=summary_parquet_path, apply_calibration=True)
                except Exception:
                    pass

        # 2. Chỉ giữ lại các ngày có OOS Audit thực tế từ Champion Models (M1/M2/M3/M8)
        for d_str in eval_dates:
            if d_str not in audit_data:
                continue

            day_aud = audit_data[d_str]
            # Khởi tạo uniform prior cho stream vắng mặt; stream có sparse picks (<50 số) sẽ hạ nền xuống dưới min_sel bên dưới
            p_m1_m2 = np.full(100, 0.27, dtype=np.float64)
            p_m2_m2 = np.full(100, 0.27, dtype=np.float64)
            p_m3_m2 = np.full(100, 0.27, dtype=np.float64)
            p_m1_t2 = np.full(100, 0.01, dtype=np.float64)
            p_m2_t2 = np.full(100, 0.01, dtype=np.float64)
            p_m3_t2 = np.full(100, 0.01, dtype=np.float64)

            for st_k, p_arr, is_m2 in [
                ("m1_match2", p_m1_m2, True), ("m2_match2", p_m2_m2, True), ("m3_match2", p_m3_m2, True),
                ("m1_top2", p_m1_t2, False), ("m2_top2", p_m2_t2, False), ("m3_top2", p_m3_t2, False),
            ]:
                if st_k in day_aud and day_aud[st_k]:
                    if len(day_aud[st_k]) < 50:
                        min_sel = float(min(day_aud[st_k].values()))
                        bg_floor = min(0.18, min_sel * 0.75) if is_m2 else min(0.005, min_sel * 0.50)
                        p_arr[:] = max(1e-4, bg_floor)
                    for n_val, prob_val in day_aud[st_k].items():
                        p_arr[n_val] = prob_val

            preds_cache[d_str] = {
                "m1_match2": p_m1_m2,
                "m2_match2": p_m2_m2,
                "m3_match2": p_m3_m2,
                "m1_top2": p_m1_t2,
                "m2_top2": p_m2_t2,
                "m3_top2": p_m3_t2,
            }

        return preds_cache

    def save_champion_gene(
        self,
        gene: PolicyGene,
        gate_result: Dict[str, Any],
        output_path: str = "models_champion/MB_a_allocator_v2_threshold.json"
    ) -> Optional[str]:
        """
        Lưu Champion Gene đã thẩm định qua Two-Tier Soft-Gate vào models_champion/.
        Nếu gate_result['passed'] == False: Tuyệt đối không lưu vào production,
        chuyển vào models_champion/staging/gate_fail/ để debug.
        """
        passed = gate_result.get("passed", False)
        gene_data = {
            "champion_id": "MB_a_allocator_v2",
            "stream": "unified_allocator",
            "region": self.region,
            "payout_mode": self.mode,
            "version": "2.0.0",
            "best_gene": {
                "threshold_pct": gene.threshold_pct,
                "base_kelly_fraction": gene.base_kelly_fraction,
                "leverage_cap": gene.leverage_cap,
                "divergence_gate": gene.divergence_gate,
                "regime_gate": gene.regime_gate,
                "synergy_boost_weight": gene.synergy_boost_weight,
                "anti_sniper_gate": gene.anti_sniper_gate
            },
            "wfo_certified": bool(gate_result.get("tier1_cpcv_passed", False)),
            "cpcv_certified": bool(gate_result.get("tier1_cpcv_passed", False)),
            "two_tier_passed": bool(passed),
            "gate_verification": gate_result
        }

        if not passed:
            logger.warning("⛔ [GATE GUARD] Two-Tier Soft-Gate FAILED — chặn lưu Champion Gene vào production!")
            out_dir = os.path.dirname(output_path)
            out_base = os.path.basename(output_path)
            staging_dir = os.path.join(out_dir, "staging", "gate_fail")
            os.makedirs(staging_dir, exist_ok=True)
            import time
            staging_file = os.path.join(staging_dir, out_base.replace(".json", f"_{int(time.time())}.json"))
            with open(staging_file, "w", encoding="utf-8") as f:
                json.dump(gene_data, f, indent=2, ensure_ascii=False)
            logger.info(f"  → Đã lưu failed gene vào staging: {staging_file}")
            return None

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(gene_data, f, indent=2, ensure_ascii=False)
            
        logger.info(f"🏆 Đã lưu A_Allocator V2 Champion Gene tại {output_path}")
        return output_path


    def run_infinite_loop(self, loops: int = 100, time_budget_seconds: int = 0):
        """
        Huấn luyện tối ưu siêu tham số PolicyGene qua CPCV 10 năm và kiểm định Two-Tier Soft-Gate.
        Tuân thủ tuyệt đối trần an toàn MAX_EFFECTIVE_EXPOSURE = 0.15 của Dynamic Leverage Policy.
        """
        import time as _time
        import optuna
        from datetime import datetime, timedelta
        from src.data.database import SessionLocal, DailyDraw
        
        logger.info(f"🧬 [A_Allocator V2] Bắt đầu WFO Meta-Evolution (loops={loops}, budget={time_budget_seconds}s)...")
        
        # 1. Nạp dữ liệu lịch sử kết quả từ DB
        db = SessionLocal()
        draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
        db.close()
        
        if not draws or len(draws) < 200:
            logger.error("❌ Không đủ dữ liệu lịch sử trong DB để huấn luyện A_Allocator V2.")
            return
            
        from src.data.data_loader import get_vault_cutoff_date
        vault_cutoff = get_vault_cutoff_date()
        
        active_draws = [d for d in draws if str(d.date) < vault_cutoff]
        vault_draws = [d for d in draws if str(d.date) >= vault_cutoff]
        
        # Assertion bắt buộc — fail loudly nếu Active Pool bị nhiễm Vault
        if any(str(d.date) >= vault_cutoff for d in active_draws):
            os.makedirs("audit_log", exist_ok=True)
            with open("audit_log/vault_breach.jsonl", "a", encoding="utf-8") as bf:
                bf.write(json.dumps({
                    "event": "VAULT_BREACH_DETECTED",
                    "module": "A_Allocator_V2",
                    "vault_cutoff": vault_cutoff,
                    "max_active_date": max(str(d.date) for d in active_draws),
                    "timestamp": str(pd.Timestamp.now())
                }) + "\n")
            raise AssertionError(f"VAULT BREACH: Active Pool chứa dữ liệu Vault (cutoff={vault_cutoff}) — dừng training ngay.")
        
        logger.info(f"📊 Tập Active CPCV: {len(active_draws)} ngày (< {vault_cutoff}) | The Vault: {len(vault_draws)} ngày")
        
        # Tạo map ngày -> actual_draw dict
        draw_map = {}
        for d in draws:
            d_str = str(d.date)
            sp = str(d.special_prize) if d.special_prize else ""
            fp = str(d.first_prize) if d.first_prize else ""
            
            top2_str = sp[-2:] if len(sp) >= 2 else ""
            top3_str = sp[-3:] if len(sp) >= 3 else ""
            top2_num = int(top2_str) if top2_str.isdigit() else None
            
            m2_list = []
            if d.all_prizes:
                try:
                    all_p = json.loads(d.all_prizes) if isinstance(d.all_prizes, str) else d.all_prizes
                    if isinstance(all_p, dict):
                        for p_key in ["DB", "G1", "G2", "G3", "G4", "G5", "G6", "G7"]:
                            for p_val in all_p.get(p_key, []):
                                p_s = str(p_val).strip()
                                if len(p_s) >= 2 and p_s[-2:].isdigit():
                                    m2_list.append(int(p_s[-2:]))
                except Exception:
                    pass
            if not m2_list:
                if top2_num is not None:
                    m2_list.append(top2_num)
                if len(fp) >= 2 and fp[-2:].isdigit():
                    m2_list.append(int(fp[-2:]))
                
            draw_map[d_str] = {
                "top2": top2_num,
                "top3": top3_str,
                "match2_list": m2_list
            }
            
        active_dates = [str(d.date) for d in active_draws]
        vault_dates = [str(d.date) for d in vault_draws]
        
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        db_path = "sqlite:///models/optuna_a_allocator_v2.db"
        os.makedirs("models", exist_ok=True)
        os.makedirs("models_champion", exist_ok=True)
        
        # FIX BUG #7: Tự động dọn dẹp study cũ bị ô nhiễm bởi Bug #1 (100% trials có value = 0.0)
        try:
            old_study = optuna.load_study(study_name="allocator_v2_policy_wfo", storage=db_path)
            old_vals = [t.value for t in old_study.trials if t.value is not None]
            if old_vals and all(v == 0.0 for v in old_vals):
                logger.warning("🧹 [A_ALLOCATOR V2] Phát hiện study cũ chứa 100% trials = 0.0 do Bug #1. Đang reset study...")
                optuna.delete_study(study_name="allocator_v2_policy_wfo", storage=db_path)
        except Exception:
            pass

        study = optuna.create_study(
            direction="maximize",
            study_name="allocator_v2_policy_wfo",
            storage=db_path,
            load_if_exists=True
        )
        
        all_candidate_dates = active_dates + vault_dates
        logger.info(f"[A_Allocator V2] Xây dựng cache dự đoán tín hiệu thực tế (Zero Lookahead)...")
        sample_preds_cache = self._build_real_preds_cache(
            eval_dates=all_candidate_dates,
            active_dates=active_dates,
            draw_map=draw_map,
            vault_cutoff=vault_cutoff
        )

        # Option A Strict: Chỉ nạp ngày có OOS Audit thực tế từ Champion Models
        tuning_dates = [d for d in active_dates if d in sample_preds_cache]
        vault_dates = [d for d in vault_dates if d in sample_preds_cache]

        logger.info(f"📊 [A_Allocator V2] Tập Active CPCV (Strict OOS): {len(tuning_dates)} ngày (< {vault_cutoff}) | The Vault: {len(vault_dates)} ngày")
        if not tuning_dates:
            logger.error("❌ Không tìm thấy ngày nào có OOS Audit hợp lệ để huấn luyện.")
            return

        # FIX-3: Precompute ma trận danh mục giải tổ hợp 6 Targets 1 lần duy nhất (Vectorize Acceleration)
        logger.info(f"⚡ [A_Allocator V2] Đang precompute ma trận danh mục cho {len(tuning_dates)} ngày Active CPCV...")
        raw_tuning_cache = self._build_raw_daily_eval_cache(tuning_dates, sample_preds_cache, draw_map)
        logger.info(f"⚡ [A_Allocator V2] Đang precompute ma trận danh mục cho {len(vault_dates)} ngày The Vault...")
        active_peaks = raw_tuning_cache.get("peak_vals")
        raw_vault_cache = self._build_raw_daily_eval_cache(
            vault_dates,
            sample_preds_cache,
            draw_map,
            prior_peak_history=active_peaks.tolist() if active_peaks is not None and len(active_peaks) > 0 else None,
        )

        # Run genuine 5-fold chronological CPCV (Optuna chỉ fit train_idx, chấm Tier 1 trên OOS val_idx)
        n_trials_per_fold = max(5, int(loops) // 5) if loops else 20
        logger.info(f"🚀 [A_Allocator V2] Bắt đầu 5-Fold Chronological CPCV ({n_trials_per_fold} trials/fold, budget={time_budget_seconds}s)...")
        cpcv_res = self.run_chronological_cpcv(
            raw_tuning_cache=raw_tuning_cache,
            n_folds=5,
            n_trials_per_fold=n_trials_per_fold,
            purge_days=5,
            time_budget_seconds=float(time_budget_seconds or 0.0),
            storage_url=db_path,
        )
        best_gene = cpcv_res["best_gene"]
        cpcv_pnls = cpcv_res["oos_daily_pnls"]
        logger.info(f"🏆 CPCV OOS Best PolicyGene: {best_gene} (folds={cpcv_res['n_folds']}, total_trials={cpcv_res['total_trials']})")

        # Chạy kiểm định Two-Tier Soft-Gate: Tier 1 = CPCV OOS thuần, Tier 2 = Vault độc lập
        vault_eval = self._batch_evaluate_policy_gene(best_gene, raw_vault_cache, self.bankroll_vnd)
        vault_pnls = vault_eval["daily_pnls"].tolist()

        gate_res = self.verify_two_tier_soft_gate(
            cpcv_pnls,
            vault_pnls,
            strictness=self.gate_strictness,
            n_trials=cpcv_res["total_trials"],
        )
        logger.info(f"🛡️ Kết quả Two-Tier Soft-Gate: passed={gate_res['passed']} (Tier1={gate_res['tier1_cpcv_passed']}, Tier2={gate_res['tier2_vault_passed']})")

        self.save_champion_gene(best_gene, gate_res)
        logger.info("✅ Hoàn tất chu trình WFO A_Allocator V2!")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="A_Allocator Trainer Runner")
    parser.add_argument("--loops", type=int, default=100, help="Số vòng Optuna")
    parser.add_argument("--region", type=str, default="MB")
    parser.add_argument("--module", type=str, default="a")
    parser.add_argument("--stream", type=str, default="unified_v2", help="Stream/Target: match2, top2, unified, unified_v2")
    parser.add_argument("--budget", type=float, default=0, help="Time budget (giây)")
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy (CLI compatibility)")
    args = parser.parse_args()

    if args.stream in ["unified_v2", "a_allocator_v2", "v2"]:
        from src.strategy.evolutionary_gym import resolve_payout_mode
        resolved_mode = resolve_payout_mode()
        logger.info(f"🚀 Khởi chạy A_Allocator V2 Policy Trainer (region={args.region}, mode={resolved_mode}, loops={args.loops}, budget={args.budget}s)...")
        trainer_v2 = AllocatorTrainerV2(region=args.region, mode=resolved_mode)
        trainer_v2.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
    else:
        logger.info(f"🚀 Khởi chạy A_Allocator Trainer V1 (stream={args.stream}, loops={args.loops}, budget={args.budget}s)...")
        trainer = AllocatorTrainer(stream_name=args.stream, module_name=args.module)
        trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)


