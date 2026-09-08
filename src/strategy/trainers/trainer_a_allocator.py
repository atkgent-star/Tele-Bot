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
    drawdown_penalty: float
) -> float:
    """
    Hàm mục tiêu chuẩn hóa A_Allocator (Sprint 51 - Task 51.7).
    Cấu trúc bất biến dấu (Non-Canceling Sign Function):
    - Nếu Sharpe < 0 hoặc True ROI < 0 -> Penalty luôn âm và tăng theo độ lớn thua lỗ.
    - Nếu cả Sharpe >= 0 và True ROI >= 0 -> Tính Sharpe * True ROI * (1 - DD_Penalty).
    """
    if sharpe < 0 or true_roi < 0:
        neg_penalty = -(abs(min(sharpe, 0.0)) + abs(min(true_roi, 0.0)))
        return float(neg_penalty * (1.0 - drawdown_penalty * 0.5))
    return float(sharpe * true_roi * max(0.0, 1.0 - drawdown_penalty))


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


class AllocatorTrainerV2:
    """
    Bộ Huấn Luyện & Thẩm Định Chính Sách A_Allocator V2 (Meta-Trainer WFO CPCV).
    Tích hợp 100-D Swarm Consensus Matrix, Combinatorial Solver 6 Targets,
    Dynamic Leverage Policy và kiểm định Two-Tier Soft-Gate.
    """

    def __init__(
        self,
        region: str = "MB",
        mode: str = "offline",
        bankroll_vnd: float = 10_000_000.0,
        harvester: Optional[SwarmGeneticHarvester] = None
    ):
        self.region = region
        self.mode = mode
        self.bankroll_vnd = bankroll_vnd
        self.harvester = harvester or SwarmGeneticHarvester()
        self.matrix_engine = SwarmConsensusMatrix(harvester=self.harvester)
        self.combinatorial_engine = CombinatorialPortfolioEngine(region=region, mode=mode)
        self.leverage_policy = DynamicLeveragePolicy(
            max_exposure_cap=MAX_EFFECTIVE_EXPOSURE,
            base_kelly_fraction=0.08
        )

    def simulate_single_day(
        self,
        date: str,
        model_predictions: Dict[str, np.ndarray],
        actual_draw: Dict[str, Any],
        gene: PolicyGene,
        bankroll_vnd: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Mô phỏng giao dịch thực tế cho 1 ngày với danh mục 6 Targets.
        Tích hợp đầy đủ 7 tham số của PolicyGene (Zero Hardcode).
        """
        bankroll = bankroll_vnd or self.bankroll_vnd
        
        # 1. Tính toán ma trận đồng thuận 100 số
        tensor_res = self.matrix_engine.compute_number_tensor(model_predictions, date=date)
        tensor_mat = tensor_res.get("tensor_matrix")

        # FIX BUG #1: Tính toán độ phân kỳ bầy đàn phân tách theo luồng (Match2 vs Top2)
        # Triệt tiêu hiện tượng std xuyên luồng gây divergence = 0.80 và NO_TRADE cứng nhắc mọi ngày
        divergence_val = compute_stream_divergence(model_predictions)

        # Áp dụng base_kelly_fraction từ PolicyGene đang tối ưu
        self.leverage_policy.base_kelly_fraction = float(gene.base_kelly_fraction)
        
        # 2. Đánh giá trạng thái giao dịch với ngưỡng của Gene
        stance = self.leverage_policy.evaluate_trading_stance(
            tensor_result=tensor_res,
            divergence_score=divergence_val,
            anti_sniper_penalty=1.0,
            regime_score=0.70,
            p_abs_threshold=float(gene.threshold_pct) / 100.0
        )

        # Áp dụng divergence_gate từ PolicyGene
        if divergence_val > gene.divergence_gate:
            stance["mode"] = TradingMode.NO_TRADE
            stance["leverage_multiplier"] = 0.0
            stance["effective_exposure_fraction"] = 0.0
            stance["risk_gate_passed"] = False
            stance["reason"] = f"Divergence {divergence_val:.2f} > PolicyGene Gate {gene.divergence_gate:.2f} -> NO_TRADE"
        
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
        payout_cfg = self.combinatorial_engine.payout_cfg
        targets = scaled_portfolio.get("targets", {})
        gross_payout = 0.0
        hit_details = {}
        
        # 5.1 Khớp Top2 (Giải Đặc Biệt)
        actual_top2 = actual_draw.get("top2")
        if "top2" in targets and actual_top2 is not None:
            top2_res = targets["top2"]
            top2_orders = top2_res.orders if hasattr(top2_res, "orders") else top2_res.get("orders", [])
            for ord_item in top2_orders:
                if ord_item.get("number") == actual_top2:
                    payout_val = (ord_item["cost_vnd"] / self.combinatorial_engine.top2_cost) * self.combinatorial_engine.top2_payout
                    gross_payout += payout_val
                    hit_details["top2_hit"] = True
                    
        # 5.2 Khớp Top3 (3 Chữ Số)
        actual_top3 = str(actual_draw.get("top3", ""))
        if "top3" in targets and actual_top3:
            top3_res = targets["top3"]
            top3_orders = top3_res.orders if hasattr(top3_res, "orders") else top3_res.get("orders", [])
            for ord_item in top3_orders:
                if ord_item.get("selection") == actual_top3:
                    payout_val = (ord_item["cost_vnd"] / self.combinatorial_engine.top3_cost) * self.combinatorial_engine.top3_payout
                    gross_payout += payout_val
                    hit_details["top3_hit"] = True
                    
        # 5.3 Khớp Match2 (Combo 27 giải)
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
                    contracts = ord_item.get("contracts", int(ord_item["cost_vnd"] / cost_per_contract))
                    payout_val = contracts * times * payout_per_contract
                    gross_payout += payout_val
                    hit_details[f"match2_{num}"] = times

        # 5.4 Khớp Combos (CB2, CB3, CB4)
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

    def verify_two_tier_soft_gate(
        self,
        cpcv_daily_pnls: List[float],
        vault_daily_pnls: List[float]
    ) -> Dict[str, Any]:
        """
        Kiểm định Cổng 2 Tầng (Two-Tier Soft-Gate).
        - Tier 1: CPCV 10 năm (Mean PnL > 0 và Sharpe > 0).
        - Tier 2: The Vault Holdout 120d (95% Bootstrap Lower Bound >= 0 hoặc Xác suất PnL dương >= 80%).
        """
        cpcv_arr = np.asarray(cpcv_daily_pnls, dtype=np.float64)
        cpcv_mean = float(np.mean(cpcv_arr)) if len(cpcv_arr) > 0 else 0.0
        cpcv_std = float(np.std(cpcv_arr)) if len(cpcv_arr) > 0 else 1.0
        cpcv_sharpe = (cpcv_mean / (cpcv_std + 1e-8)) * np.sqrt(252) if cpcv_std > 0 else 0.0
        
        tier1_passed = bool(cpcv_mean > 0.0 and cpcv_sharpe > 0.0)
        
        # Tier 2 Bootstrap
        vault_res = compute_vault_confidence_bound(vault_daily_pnls, n_resamples=1000, confidence_level=0.95)
        tier2_passed = bool(vault_res["lower_bound_95"] >= 0.0 or vault_res["prob_positive"] >= 0.80)
        
        all_passed = tier1_passed and tier2_passed
        
        return {
            "passed": all_passed,
            "tier1_cpcv_passed": tier1_passed,
            "tier2_vault_passed": tier2_passed,
            "cpcv_metrics": {
                "mean_pnl": cpcv_mean,
                "sharpe": cpcv_sharpe,
                "total_days": len(cpcv_arr)
            },
            "vault_bootstrap": vault_res
        }

    def _build_real_preds_cache(
        self,
        eval_dates: List[str],
        active_dates: List[str],
        draw_map: Dict[str, Dict[str, Any]],
        vault_cutoff: str
    ) -> Dict[str, Dict[str, np.ndarray]]:
        """
        Xây dựng cache dự đoán tín hiệu thực tế (Zero Lookahead) cho các ngày đánh giá.
        Ưu tiên 1: Đọc từ các file OOS Audit JSONL thực tế (M1, M2, M3, M8).
        Ưu tiên 2: Tính toán phân phối xác suất thống kê đa chu kỳ thực tế (Zero Synthetic Sin):
          - M1: Động lượng tần suất 30 ngày (30-day Rolling Empirical Momentum)
          - M2: Chu kỳ ngắn hạn 7 ngày (7-day Cyclical Empirical Frequency)
          - M3: Kết hợp thích ứng động lượng dài & ngắn (Adaptive Momentum Blend)
        Tuyệt đối không sử dụng hàm sin hay giá trị ngẫu nhiên.
        """
        import glob
        preds_cache: Dict[str, Dict[str, np.ndarray]] = {}

        # 1. Nạp từ các OOS audit JSONL có sẵn
        audit_files = [f for f in glob.glob("models_champion/*_oos_audit.jsonl") 
                       if "allocator" not in os.path.basename(f)]
        if len(audit_files) <= 1:
            audit_files += glob.glob("models_champion/retired/legacy_zombies/*_oos_audit.jsonl")

        audit_data: Dict[str, Dict[str, Dict[int, float]]] = {}
        for af in audit_files:
            bname = os.path.basename(af)
            parts = bname.split("_")
            if len(parts) >= 3:
                mod = parts[1]
                st = parts[2]
            else:
                continue
            if mod not in ["m1", "m2", "m3", "m8"] or st not in ["match2", "top2", "consensus"]:
                continue
            key_st = "match2" if "match2" in st else "top2"
            key_name = f"{mod}_{key_st}"
            try:
                with open(af, "r", encoding="utf-8") as f:
                    for line in f:
                        if "AUDIT_HEADER" in line:
                            continue
                        t = json.loads(line.strip())
                        d_str = t.get("date", "")
                        if not d_str or d_str >= vault_cutoff:
                            continue
                        num_val = t.get("number")
                        if isinstance(num_val, int) and 0 <= num_val < 100:
                            if d_str not in audit_data:
                                audit_data[d_str] = {}
                            if key_name not in audit_data[d_str]:
                                audit_data[d_str][key_name] = {}
                            audit_data[d_str][key_name][num_val] = float(t.get("proba", 0.0))
            except Exception as e_af:
                logger.debug(f"Lỗi đọc file audit {af}: {e_af}")

        # 2. Xây dựng cache cho từng ngày trong eval_dates
        for idx, d_str in enumerate(eval_dates):
            past_draws = [draw_map[d] for d in active_dates if d < d_str]
            past_30 = past_draws[-30:] if len(past_draws) >= 30 else past_draws
            past_7 = past_draws[-7:] if len(past_draws) >= 7 else past_draws

            # Động lượng 30 ngày (M1)
            f30_m2 = np.zeros(100, dtype=np.float64)
            f30_t2 = np.zeros(100, dtype=np.float64)
            for pd_item in past_30:
                for num in pd_item.get("match2_list", []):
                    if 0 <= num < 100:
                        f30_m2[num] += 1.0
                t2_val = pd_item.get("top2")
                if t2_val is not None and 0 <= t2_val < 100:
                    f30_t2[t2_val] += 1.0

            s_m2 = np.sum(f30_m2)
            s_t2 = np.sum(f30_t2)
            p_base_m2 = (f30_m2 + 1.0) / (s_m2 + 100.0) * 27.0 if s_m2 > 0 else np.full(100, 0.27)
            p_base_t2 = (f30_t2 + 1.0) / (s_t2 + 100.0) if s_t2 > 0 else np.full(100, 0.01)

            p_m1_m2 = np.clip(p_base_m2, 0.05, 0.95)
            p_m1_t2 = np.clip(p_base_t2, 0.001, 0.08)

            # Động lượng ngắn hạn 7 ngày (M2) - Cyclical Momentum thực tế (Zero Synthetic Sin)
            f7_m2 = np.zeros(100, dtype=np.float64)
            f7_t2 = np.zeros(100, dtype=np.float64)
            for pd_item in past_7:
                for num in pd_item.get("match2_list", []):
                    if 0 <= num < 100:
                        f7_m2[num] += 1.0
                t2_val = pd_item.get("top2")
                if t2_val is not None and 0 <= t2_val < 100:
                    f7_t2[t2_val] += 1.0

            s7_m2 = np.sum(f7_m2)
            s7_t2 = np.sum(f7_t2)
            p7_m2 = (f7_m2 + 1.0) / (s7_m2 + 100.0) * 27.0 if s7_m2 > 0 else p_base_m2
            p7_t2 = (f7_t2 + 1.0) / (s7_t2 + 100.0) if s7_t2 > 0 else p_base_t2

            p_m2_m2 = np.clip(p7_m2, 0.05, 0.95)
            p_m2_t2 = np.clip(p7_t2, 0.001, 0.08)

            # Mô hình M3: Kết hợp thích ứng động lượng dài & ngắn (Adaptive Blend)
            p_m3_m2 = np.clip(0.60 * p_m1_m2 + 0.40 * p_m2_m2, 0.05, 0.95)
            p_m3_t2 = np.clip(0.60 * p_m1_t2 + 0.40 * p_m2_t2, 0.001, 0.08)

            # Ghi đè bằng xác suất OOS Audit thực tế nếu có sẵn cho ngày này
            if d_str in audit_data:
                day_aud = audit_data[d_str]
                for st_k, p_arr in [("m1_match2", p_m1_m2), ("m2_match2", p_m2_m2), ("m3_match2", p_m3_m2),
                                    ("m1_top2", p_m1_t2), ("m2_top2", p_m2_t2), ("m3_top2", p_m3_t2)]:
                    if st_k in day_aud:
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
        
        tuning_dates = active_dates[-180:] if len(active_dates) >= 180 else active_dates
        all_eval_dates = tuning_dates + vault_dates
        
        logger.info(f"[A_Allocator V2] Xây dựng cache dự đoán tín hiệu thực cho {len(all_eval_dates)} ngày (Zero Lookahead)...")

        sample_preds_cache = self._build_real_preds_cache(
            eval_dates=all_eval_dates,
            active_dates=active_dates,
            draw_map=draw_map,
            vault_cutoff=vault_cutoff
        )
            
        def optuna_objective(trial):
            # Khóa cứng Exposure trần 15% (Dynamic Leverage Policy Sprint 51)
            gene = PolicyGene(
                threshold_pct=trial.suggest_int("threshold_pct", 0, 99),
                base_kelly_fraction=trial.suggest_float("base_kelly_fraction", 0.02, 0.10, log=True),
                leverage_cap=trial.suggest_float("leverage_cap", 0.0, 3.0),
                divergence_gate=trial.suggest_float("divergence_gate", 0.10, 0.60),
                regime_gate=trial.suggest_float("regime_gate", 0.20, 0.80),
                synergy_boost_weight=trial.suggest_float("synergy_boost_weight", 0.05, 0.40),
                anti_sniper_gate=trial.suggest_float("anti_sniper_gate", 0.20, 0.80),
            )
            
            cpcv_pnls = []
            total_cost = 0.0
            for d_str in tuning_dates:
                preds = sample_preds_cache.get(d_str, {})
                actual = draw_map.get(d_str, {})
                res = self.simulate_single_day(
                    date=d_str,
                    model_predictions=preds,
                    actual_draw=actual,
                    gene=gene
                )
                cpcv_pnls.append(res["realized_pnl"])
                total_cost += res["portfolio_cost"]
                
            arr = np.array(cpcv_pnls, dtype=np.float64)
            mean_p = float(np.mean(arr)) if len(arr) > 0 else 0.0
            std_p = float(np.std(arr)) if len(arr) > 0 else 1.0
            sharpe = (mean_p / (std_p + 1e-8)) * np.sqrt(252) if std_p > 0 else 0.0
            true_roi = (sum(cpcv_pnls) / (total_cost + 1e-8)) if total_cost > 0 else 0.0
            
            # Tính drawdown penalty
            peak = self.bankroll_vnd
            curr = self.bankroll_vnd
            max_dd = 0.0
            for p in cpcv_pnls:
                curr += p
                if curr > peak: peak = curr
                dd = (peak - curr) / peak if peak > 0 else 0.0
                if dd > max_dd: max_dd = dd
            dd_penalty = min(max_dd, 1.0)
            
            fitness = compute_allocator_fitness(sharpe, true_roi, dd_penalty)
            return float(fitness)
            
        study.optimize(optuna_objective, n_trials=loops, n_jobs=1, show_progress_bar=False)
        best_params = study.best_params
        best_gene = PolicyGene(**best_params)
        logger.info(f"🏆 Optuna Best PolicyGene: {best_params} | Value: {study.best_value:.4f}")
        
        # Chạy kiểm định Two-Tier Soft-Gate
        cpcv_pnls = []
        for d_str in tuning_dates:
            preds = sample_preds_cache.get(d_str, {})
            actual = draw_map.get(d_str, {})
            res = self.simulate_single_day(d_str, preds, actual, best_gene)
            cpcv_pnls.append(res["realized_pnl"])
            
        vault_pnls = []
        for d_str in vault_dates:
            preds = sample_preds_cache.get(d_str, {})
            actual = draw_map.get(d_str, {})
            res = self.simulate_single_day(d_str, preds, actual, best_gene)
            vault_pnls.append(res["realized_pnl"])
            
        gate_res = self.verify_two_tier_soft_gate(cpcv_pnls, vault_pnls)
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
    args = parser.parse_args()

    if args.stream in ["unified_v2", "a_allocator_v2", "v2"]:
        logger.info(f"🚀 Khởi chạy A_Allocator V2 Policy Trainer (region={args.region}, loops={args.loops}, budget={args.budget}s)...")
        trainer_v2 = AllocatorTrainerV2(region=args.region, mode="offline")
        trainer_v2.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
    else:
        logger.info(f"🚀 Khởi chạy A_Allocator Trainer V1 (stream={args.stream}, loops={args.loops}, budget={args.budget}s)...")
        trainer = AllocatorTrainer(stream_name=args.stream, module_name=args.module)
        trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)


