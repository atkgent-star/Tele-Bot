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
        print(f"🔮 M3_TOP: TIÊN ĐOÁN TƯƠNG LAI & QUẢN TRỊ VỐN ({self.region})")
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
    # Test thử giả lập với trạng thái thị trường bình thường (Không bị Drawdown)
    # bot = M3TopInference(
    #     current_bankroll=10000000, 
    #     current_drawdown=0.0, 
    #     streak=0
    # )
    # bot.generate_tomorrow_signals()
    pass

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
    Chạy inference cho Top3 và Match3 trên không gian 1000 số (000–999).
    Trả về Top K số theo score giảm dần, kèm allocation.
    """
    # 1. Load Champions
    top3_files = [f for f in glob.glob("models_champion/MB_*_top3_win_*.json") if "threshold" not in f and "encode_maps" not in f]
    top3_files = sorted(top3_files,
                        key=lambda f: float(f.split("_win_")[1].replace(".json","").replace("_golden","")),
                        reverse=True)
    match3_files = [f for f in glob.glob("models_champion/MB_*_match3_win_*.json") if "threshold" not in f and "encode_maps" not in f]
    match3_files = sorted(match3_files,
                          key=lambda f: float(f.split("_win_")[1].replace(".json","").replace("_golden","")),
                          reverse=True)

    if not top3_files or not match3_files:
        logger.warning("Champion Top3/Match3 not found. Có thể chưa đủ dữ liệu train.")
        return []

    top3_model    = xgb.XGBClassifier(); top3_model.load_model(top3_files[0])
    match3_model  = xgb.XGBRegressor(); match3_model.load_model(match3_files[0])

    # 2. Load thresholds
    top3_threshold_file = top3_files[0].replace(".json", "_threshold.json")
    try:
        with open(top3_threshold_file) as f:
            top3_threshold = json.load(f).get("threshold", 0.99)
    except:
        top3_threshold = 0.99

    # 3. Load inference features (1000 dòng)
    df_inf = FeatureEngineer.build_3digit_dataset(
        region_code="MB", mode="inference", use_cache=False
    )
    if df_inf.empty:
        return []
        
    features = [c for c in df_inf.columns if c not in
                {"date", "number_3d", "center", "last2", "is_inference", "is_top3", "match3_hits"}]
                
    X_inf = df_inf[features].copy()
    try:
        X_inf = X_inf.astype(float)
    except Exception:
        X_inf = pd.get_dummies(X_inf).astype(float)

    # 4. Predict
    try:
        if hasattr(top3_model, "feature_names_in_"):
            X_inf_top3 = X_inf.reindex(columns=top3_model.feature_names_in_, fill_value=0)
        else:
            X_inf_top3 = X_inf
            
        if hasattr(match3_model, "feature_names_in_"):
            X_inf_match3 = X_inf.reindex(columns=match3_model.feature_names_in_, fill_value=0)
        else:
            X_inf_match3 = X_inf
            
        top3_probs     = top3_model.predict_proba(X_inf_top3)[:, 1]    # P(is_top3=1) cho 1000 số
        match3_lambdas = match3_model.predict(X_inf_match3)            # Expected hits cho 1000 số
    except ValueError as e:
        if "feature_names mismatch" in str(e):
            logger.error(f"❌ Feature mismatch khi inference 3-Digit. Cần train lại model. Lỗi: {e}")
            return []
        raise e

    # 5. Filter theo threshold
    df_signals = df_inf[["number_3d", "center", "last2"]].copy()
    df_signals["top3_prob"]       = top3_probs
    df_signals["match3_lambda"]   = match3_lambdas
    # ⚠️ zfill(3) bắt buộc để format 3 ký tự chuẩn
    df_signals["number_str"]      = df_signals["number_3d"].apply(lambda n: str(n).zfill(3))

    # Filter: chỉ lấy số có top3_prob > top3_threshold (uncalibrated threshold từ training)
    df_signals = df_signals[df_signals["top3_prob"] > top3_threshold]
    
    if df_signals.empty:
        return []

    # 5.5. PROBABILITY CALIBRATION (Chống ảo giác xác suất do scale_pos_weight=999.0)
    # XGBoost binary:logistic bị lạm phát xác suất khi dùng trọng số. Cần khôi phục về true probability.
    w = 999.0
    df_signals["top3_prob_calibrated"] = df_signals["top3_prob"] / (df_signals["top3_prob"] + w * (1 - df_signals["top3_prob"]))
    df_signals["top3_prob"] = df_signals["top3_prob_calibrated"] # Ghi đè để dùng cho Kelly

    # 6. Composite Score: kết hợp Top3 prob và Match3 lambda
    max_lambda = df_signals["match3_lambda"].max()
    if max_lambda == 0 or pd.isna(max_lambda):
        max_lambda = 1.0
        
    df_signals["composite_score"] = (
        0.7 * df_signals["top3_prob"] +
        0.3 * df_signals["match3_lambda"] / max_lambda
    )

    # 7. Rank và lấy Top K
    df_signals = df_signals.sort_values("composite_score", ascending=False).head(top_k)

    # 8. Kelly Allocation
    results = []
    for _, row in df_signals.iterrows():
        kelly_pct = compute_fractional_kelly(
            win_prob=row["top3_prob"],
            win_payout=400.0,       # Top 3-Digit (Top3): Hit Top giải, cost 1 đơn vị, payout 400x
            fraction=0.25           # Quarter Kelly
        )
        results.append({
            "number":          row["number_str"],
            "top3_prob":       round(row["top3_prob"], 4),
            "match3_lambda":   round(row["match3_lambda"], 4),
            "composite_score": round(row["composite_score"], 4),
            "kelly_pct":       round(kelly_pct * 100, 2),
        })

    return results

