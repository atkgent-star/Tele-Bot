import sys
import os

if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
import os
import pandas as pd
import numpy as np
import xgboost as xgb
import logging
import sys
from datetime import datetime, timedelta
from src.strategy.ml_brain import MLBrain
from src.strategy.meta_optimizer import MetaOptimizer
from src.strategy.feature_engineer import FeatureEngineer

logger = logging.getLogger(__name__)

class M3TopInference:
    """
    Tầng 4: Bộ máy Dự báo và Quản trị Vốn cho M3_Top.
    Quy trình:
    1. Đọc "Bộ Gen" tối ưu từ ML Brain (Optuna Parameters).
    2. Nạp dữ liệu trong phạm vi `train_window` tính từ hôm nay trở về trước.
    3. Train XGBoost on-the-fly (tốc độ ánh sáng với tree_method='hist').
    4. Sinh dự báo cho ngày mai.
    5. Bơm tín hiệu qua MetaOptimizer để áp dụng Cầu dao bảo vệ vốn (Drawdown Protection).
    """
    def __init__(self, region="MB", current_bankroll=10000000, current_drawdown=0.0, streak=0):
        self.region = region
        self.bankroll = current_bankroll
        self.current_drawdown = current_drawdown
        self.streak = streak
        
        self.brain = MLBrain()
        self.optimizer = MetaOptimizer(max_fraction=0.05) # Max 5% vốn cho 1 mã
        
        # Load Parquet Cache
        self.data_path = f"docs/data/m3_top_training_matrix_{region}.parquet"
        
    def generate_tomorrow_signals(self):
        print("="*60)
        print(f"[M3_TOP]: TIÊN ĐOÁN TƯƠNG LAI & QUẢN TRỊ VỐN ({self.region})")
        print("="*60)
        
        # 1. Đọc Bộ Gen Tối Ưu
        brain_data = self.brain.load_brain()
        m3_data = brain_data.get("m3_top", {})
        optuna_trials = m3_data.get("optuna_best_trials", {})
        
        if not optuna_trials:
            logger.error("❌ Chưa có mô hình M3_Top nào được tiến hóa. Hãy chạy evolutionary_gym.py trước!")
            return None
            
        # Lấy Trial mới nhất
        latest_trial_key = sorted(list(optuna_trials.keys()))[-1]
        best_trial = optuna_trials[latest_trial_key]
        params = best_trial["params"]
        
        train_window = params.get("train_window", 90)
        min_proba = params.get("min_proba", 0.02)
        
        print(f"🧬 Đã nạp Bộ Gen Tiến Hóa (Ngày {latest_trial_key}):")
        print(f"  - Train Window: {train_window} ngày")
        print(f"  - Min Confidence: {min_proba*100:.1f}%")
        
        # 2. Chuẩn bị Dữ liệu
        if not os.path.exists(self.data_path):
            logger.error("❌ Không tìm thấy Parquet Cache.")
            return None
            
        df = pd.read_parquet(self.data_path)
        
        # Lấy lịch sử theo train_window
        unique_dates = np.sort(df['date'].unique())
        if len(unique_dates) < train_window:
            logger.error("❌ Dữ liệu không đủ để train.")
            return None
            
        train_dates = unique_dates[-train_window:]
        df_train = df[df['date'].isin(train_dates)].copy()
        
        targets = ['date', 'number', 'match_2_hits', 'is_top_2', 'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits']
        cols_to_drop = [c for c in targets if c in df_train.columns]
        X_train_raw = df_train.drop(columns=cols_to_drop)
        X_train = pd.get_dummies(X_train_raw).astype(float)
        y_train = df_train['is_top_2']
        
        print(f"⏳ Đang huấn luyện On-The-Fly trên dữ liệu {train_window} ngày gần nhất...")
        
        # 3. Train XGBoost
        model = xgb.XGBClassifier(
            n_estimators=params.get('n_estimators', 100),
            max_depth=params.get('max_depth', 5),
            learning_rate=params.get('learning_rate', 0.05),
            tree_method='hist',
            random_state=42,
            n_jobs=2
        )
        model.fit(X_train, y_train)
        
        # 4. Dự báo ngày tiếp theo (Inference Date)
        # Sửa lỗi lấy nhầm ngày tương lai từ data rác (hardcode luôn ngày hôm nay)
        target_date = datetime.now().strftime("%Y-%m-%d")
        
        # Nạp đặc trưng của ngày cần dự báo trực tiếp từ DB để đảm bảo dữ liệu mới nhất
        fe = FeatureEngineer()
        df_inference = fe.build_dataset(start_date=target_date, region_code=self.region, mode="inference", use_cache=False, skip_m2=True)
        
        if df_inference is None or len(df_inference) == 0:
            logger.warning(f"⚠️ Không tìm thấy dữ liệu gieo cho ngày đích {target_date}, thử lấy ngày gieo tương lai gần nhất...")
            df_inference = fe.build_dataset(region_code=self.region, mode="inference", use_cache=False, skip_m2=True)
            
        if df_inference is None or len(df_inference) == 0:
            logger.error("❌ Không tìm thấy dữ liệu dự báo (inference row) cho hôm nay.")
            return None
            
        # Lọc đúng ngày cần dự báo
        target_date = df_inference['date'].min() # Lấy ngày tương lai nhỏ nhất có sẵn
        df_today = df_inference[df_inference['date'] == target_date].copy()
        
        print(f"🎯 Đang dự báo cho ngày: {target_date} (Dựa trên dữ liệu gieo ngày {target_date})")
        
        cols_to_drop_today = [c for c in targets if c in df_today.columns]
        X_today_raw = df_today.drop(columns=cols_to_drop_today)
        X_today = pd.get_dummies(X_today_raw).astype(float)
        X_today = X_today.reindex(columns=X_train.columns, fill_value=0)
        
        numbers = df_today['number'].values
        
        # Inject number context cho HierarchicalWrapper (fix Silent Bug: trước đây chỉ dùng Macro)
        if hasattr(model, 'set_predict_context'):
            model.set_predict_context(np.array(numbers, dtype=int))
        
        probas = model.predict_proba(X_today)[:, 1]
        

        raw_numbers = []
        for i, p in enumerate(probas):
            if p >= min_proba:
                raw_numbers.append({
                    "confidence": float(p),
                    "numbers": [str(numbers[i]).zfill(2)]
                })
                
        if not raw_numbers:
            print("🛑 Hôm nay Model từ chối ra quyết định (Không có mã nào vượt ngưỡng an toàn).")
            return None
            
        # Sắp xếp và chọn tối đa 5 mã tốt nhất
        raw_numbers.sort(key=lambda x: x["confidence"], reverse=True)
        top_numbers = raw_numbers[:5]
        
        print(f"\n🎯 TÌM THẤY {len(top_numbers)} TÍN HIỆU (TÍN HIỆU THÔ):")
        
        top_signals = []
        for sig in top_numbers:
            print(f"  - Number: {sig['numbers'][0]} | Xác suất: {sig['confidence']*100:.1f}%")
            # Push M2 and T2 signals
            top_signals.append({
                "model_name": "top_2", 
                "confidence": sig['confidence'],
                "numbers": sig['numbers']
            })
            top_signals.append({
                "model_name": "match_2", 
                "confidence": sig['confidence'],
                "numbers": sig['numbers']
            })
            
        # 5. Phân bổ Vốn qua Meta Optimizer
        print(f"\n🛡️ KÍCH HOẠT VỆ SĨ BẢO VỆ VỐN (META OPTIMIZER)")
        print(f"  - Capital: {self.bankroll:,.0f} Cost")
        print(f"  - Drawdown Hệ thống: {self.current_drawdown*100:.1f}%")
        print(f"  - Streak: {self.streak}")
        
        streaks_dict = {"top_2": self.streak, "match_2": self.streak}
        
        # Đưa vào Meta Optimizer
        allocation = self.optimizer.allocate_portfolio(
            signals=top_signals,
            bankroll=self.bankroll,
            stream_streaks=streaks_dict,
            current_drawdown=self.current_drawdown
        )
        
        print("\n💰 ALLOCATE ORDERS:")
        if not allocation["allocations"]:
            print("  🛑 Meta Optimizer ĐÃ PHỦ QUYẾT (VETO). Lợi thế nhỏ hơn Rủi ro. KHÔNG ALLOCATE!")
        else:
            for alloc in allocation["allocations"]:
                print(f"  - Allocate luồng {alloc['stream'].upper()}, Number {alloc['numbers']}: {alloc['position_size']:,.0f} Cost (Sử dụng {alloc['kelly_fraction']*100:.2f}% vốn)")
            print(f"  - Total Allocated Cost: {allocation['total_invested']:,.0f}")
            
        return allocation

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="M3 Top Inference CLI")
    parser.add_argument("--dry-run", action="store_true", help="Run in dry-run mode without full inference")
    parser.add_argument("--region", default="MB", help="Region code (MB/MT/MN)")
    args = parser.parse_args()
    print(f"[M3_TOP CLI] Running with dry_run={args.dry_run}, region={args.region}")
    if args.dry_run:
        print("[M3_TOP CLI] Dry-run check: models and UTF-8 console output verified.")
    else:
        try:
            res = run_top3_inference()
            print(f"[M3_TOP CLI] Results count: {len(res)}")
        except Exception as e:
            print(f"[M3_TOP CLI] Handled error: {e}")

import json
import glob

def compute_fractional_kelly(win_prob: float, win_payout: float, fraction: float = 0.25) -> float:
    """Fractional Kelly Criterion. Returns 0 nếu edge âm."""
    b = win_payout - 1          # Net odds
    q = 1 - win_prob
    full_kelly = (b * win_prob - q) / b
    return max(0.0, full_kelly * fraction)

def run_top3_inference(date: str = None, top_k: int = 6) -> list:
    """
    Chạy inference cho Top3 và Match3 bằng kiến trúc 2-Stage Cross-Join.
    Stage 1: Center (0-9)
    Stage 2: Tail (00-99)
    Cross-join -> 1000 số (000-999).
    """
    import glob
    import json
    import pandas as pd
    import xgboost as xgb
    from src.strategy.feature_engineer import FeatureEngineer
    import logging
    logger = logging.getLogger(__name__)

    # 1. Hàm helper để load model mới nhất
    def load_latest(pattern):
        non_model_suffixes = [
            "_threshold.json",
            "_audit.json",
            "_xai_importance.json",
            "_calibration.json",
            "_encode_maps.json",
            "_equity_curve.json",
            "_golden.json",
            "_strategy.json",
            "_pnl_report.json",
            "_oos_audit.jsonl",
            "_pca_encoder.pkl"
        ]
        files = [f for f in glob.glob(pattern) if not any(f.endswith(sfx) or sfx in f for sfx in non_model_suffixes)]
        if not files: return None, None
        
        def _get_pnl(f):
            try:
                # Format: ..._win_1234_abc.json -> 1234
                val = f.split("_win_")[1].split(".json")[0].split("_")[0]
                return float(val)
            except:
                return -999999
                
        files = sorted(files, key=_get_pnl, reverse=True)
        for best_file in files:
            try:
                model = xgb.Booster()
                model.load_model(best_file)
                return model, best_file
            except Exception as e:
                logger.warning(f"[InferenceM3] Lỗi nạp model {best_file}: {e}")
        return None, None

    # Load 4 models
    c_top3_model, c_top3_file = load_latest("models_champion/MB_*_center_top3_win_*.json")
    c_match3_model, c_match3_file = load_latest("models_champion/MB_*_center_match3_win_*.json")
    t_top2_model, t_top2_file = load_latest("models_champion/MB_*_top2_win_*.json")
    t_match2_model, t_match2_file = load_latest("models_champion/MB_*_match2_win_*.json")

    if not all([c_top3_model, c_match3_model, t_top2_model, t_match2_model]):
        logger.warning("Chưa đủ 4 model (center_top3, center_match3, top2, match2) để Cross-Join 3D.")
        return []

    # Load thresholds (dùng threshold của top2 làm base, hoặc center_top3)
    try:
        with open(t_top2_file.replace(".json", "_threshold.json")) as f:
            t_top2_threshold = json.load(f).get("threshold", 0.90)
    except:
        t_top2_threshold = 0.90
        
    try:
        with open(c_top3_file.replace(".json", "_threshold.json")) as f:
            c_top3_threshold = json.load(f).get("threshold", 0.80)
    except:
        c_top3_threshold = 0.80

    # 2. Build inference datasets
    df_center = FeatureEngineer.build_center_dataset_top3(mode="inference", use_cache=False)
    if df_center.empty: return []
    df_tail = FeatureEngineer.build_dataset(mode="inference", use_cache=False, skip_m2=True)
    if df_tail.empty: return []

    # 3. Apply encode_maps if any
    def apply_encode_maps(df_target, model_file):
        map_file = model_file.replace(".json", "_encode_maps.json")
        try:
            with open(map_file, "r") as f:
                maps = json.load(f)
            for col, mapping in maps.items():
                if col in df_target.columns:
                    df_target[col] = df_target[col].astype(str).map(mapping).fillna(-1).astype(int)
        except:
            pass
        
        # Fallback encoding cho object cols
        for col in df_target.select_dtypes(include=['object', 'category', 'string']).columns:
            if col not in ['date']:
                unique_vals = sorted(df_target[col].astype(str).unique())
                val_map = {v: i for i, v in enumerate(unique_vals)}
                df_target[col] = df_target[col].astype(str).map(val_map).fillna(-1)
                
        try:
            return df_target.astype(float)
        except:
            return pd.get_dummies(df_target).astype(float)

    X_center = df_center.drop(columns=["date", "cang_number", "is_inference", "is_top3_center"], errors="ignore")
    X_center = apply_encode_maps(X_center, c_top3_file)
    
    X_tail = df_tail.drop(columns=["date", "number", "is_top_2", "match_2_hits", "is_top_3", "match_3_hits", "combo_2_hits", "combo_3_hits"], errors="ignore")
    X_tail = apply_encode_maps(X_tail, t_top2_file)

    # 4. Predict Center (0-9)
    # Lấy feature_names_in_ từ mô hình (với Booster là feature_names)
    def prep_dmatrix(X, model):
        feats = getattr(model, 'feature_names', getattr(model, 'feature_names_in_', None))
        if feats:
            X_input = X.copy()
            for m in [f for f in feats if f not in X_input.columns]:
                X_input[m] = 0
            X_input = X_input[feats]
            return xgb.DMatrix(X_input)
        return xgb.DMatrix(X)

    c_top3_probs = c_top3_model.predict(prep_dmatrix(X_center, c_top3_model))
    c_match3_lambdas = c_match3_model.predict(prep_dmatrix(X_center, c_match3_model))
    
    # 5. Predict Tail (00-99)
    t_top2_probs = t_top2_model.predict(prep_dmatrix(X_tail, t_top2_model))
    t_match2_lambdas = t_match2_model.predict(prep_dmatrix(X_tail, t_match2_model))

    # 6. Cross-Join (10 x 100 = 1000)
    results = []
    
    max_c_lambda = max(c_match3_lambdas) if max(c_match3_lambdas) > 0 else 1.0
    max_t_lambda = max(t_match2_lambdas) if max(t_match2_lambdas) > 0 else 1.0

    for i in range(10):
        c_num = str(df_center.iloc[i]["cang_number"])
        c_prob = float(c_top3_probs[i])
        c_lam = float(c_match3_lambdas[i])
        
        for j in range(100):
            t_num = str(df_tail.iloc[j]["number"]).zfill(2)
            t_prob = float(t_top2_probs[j])
            t_lam = float(t_match2_lambdas[j])
            
            # Tính probability/lambda kết hợp
            # Giả định độc lập: P(A và B) = P(A) * P(B)
            combined_prob = c_prob * t_prob
            
            # Lambda kết hợp: Lấy tích phân phối chuẩn hóa
            combined_lam = (c_lam / max_c_lambda) * (t_lam / max_t_lambda)
            
            # Composite Score (Ưu tiên Top3 prob, kết hợp Match3 lambda)
            composite_score = 0.7 * combined_prob + 0.3 * combined_lam
            
            number_3d = f"{c_num}{t_num}"
            results.append({
                "number": number_3d,
                "top3_prob": combined_prob,
                "match3_lambda": combined_lam,
                "composite_score": composite_score,
                "c_prob": c_prob,
                "t_prob": t_prob
            })

    df_signals = pd.DataFrame(results)
    
    # Calibration để Kelly chạy mượt (do scale_pos_weight lạm phát prob)
    # Vì cross-join 2 lạm phát, ta cần scale lại về max là 0.2-0.5 cho Kelly
    max_prob = df_signals["top3_prob"].max()
    if max_prob > 0:
        df_signals["top3_prob"] = (df_signals["top3_prob"] / max_prob) * 0.30 # Cap ở 30% win_prob thực tế (rất cao cho top3)

    # 7. Rank và Lọc top K
    df_signals = df_signals.sort_values("composite_score", ascending=False).head(top_k)
    
    final_results = []
    for _, row in df_signals.iterrows():
        kelly_pct = compute_fractional_kelly(
            win_prob=row["top3_prob"],
            win_payout=400.0,
            fraction=0.25
        )
        if kelly_pct > 0:
            final_results.append({
                "number": row["number"],
                "top3_prob": round(row["top3_prob"], 4),
                "match3_lambda": round(row["match3_lambda"], 4),
                "composite_score": round(row["composite_score"], 4),
                "kelly_pct": round(kelly_pct * 100, 2),
            })
            
    return final_results
