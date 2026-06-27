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
    bot = M3TopInference(
        current_bankroll=10000000, 
        current_drawdown=0.0, 
        streak=0
    )
    bot.generate_tomorrow_signals()
