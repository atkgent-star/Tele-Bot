import os
import pandas as pd
import numpy as np
import xgboost as xgb
import optuna
from src.strategy.feature_engineer import FeatureEngineer
import logging

class XGBoostTradingGym:
    def __init__(self, initial_balance=10000000, bet_cost=23000, payout=80000):
        self.initial_balance = initial_balance
        self.bet_cost = bet_cost
        self.payout = payout
        self.best_threshold = 0.5
        
    def run(self):
        print("="*60)
        print("🚀 KHỞI ĐỘNG ĐẤU TRƯỜNG ẢO (XGBOOST + OPTUNA)")
        print("="*60)
        
        # 1. Load Data
        print("📥 Đang tải và xây dựng Feature Matrix (Kèm 3 Vũ khí mới)...")
        fe = FeatureEngineer()
        df_raw = fe.build_dataset()
        
        X_raw = df_raw.drop(columns=['date', 'is_winner', 'number'])
        X = pd.get_dummies(X_raw)
        y = df_raw['is_winner']
        
        # Time-Series Split (80% Train, 20% Test)
        split_idx = int(len(X) * 0.8)
        X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
        
        print(f"🏋️ Tập Train: {len(X_train)} mẫu | 🧪 Tập Test: {len(X_test)} mẫu")
        
        # 2. Train XGBoost
        print("\n🔍 Đang Train XGBoost bằng dữ liệu Lịch sử...")
        model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.05,
            objective='binary:logistic',
            random_state=42,
            n_jobs=2
        )
        # Không dùng scale_pos_weight vì ta cần Xác suất thuần túy (Raw Probability)
        model.fit(X_train, y_train)
        
        # 3. Optuna: Tìm Ngưỡng cắt lệnh (Threshold) tối ưu trên tập Train
        print("\n🧠 Optuna đang giả lập hàng vạn trận Allocate để tìm Ngưỡng cắt lệnh (Threshold) sinh lãi tối đa...")
        train_probas = model.predict_proba(X_train)[:, 1]
        
        def objective(trial):
            # Ngưỡng allocate position dao động từ 28% đến 45% (Chắc chắn phải > 27% baseline)
            threshold = trial.suggest_float('threshold', 0.28, 0.45) 
            balance = 10000000 # 10 Triệu vốn giả lập
            for i in range(len(y_train)):
                if train_probas[i] >= threshold:
                    balance -= self.bet_cost
                    if y_train.iloc[i] == 1:
                        balance += self.payout
            return balance
            
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        study = optuna.create_study(direction='maximize')
        study.optimize(objective, n_trials=50) # Thử 50 mốc threshold khác nhau
        
        self.best_threshold = study.best_params['threshold']
        best_train_balance = study.best_value
        print(f"🎯 Ngưỡng cắt lệnh tối ưu tìm được: Tự tin >= {self.best_threshold*100:.2f}% mới xuống tiền.")
        print(f"   => PnL giả lập ở tập Train: {(best_train_balance - 10000000):,} VND")
        
        # 4. THỰC CHIẾN TẬP TEST (Mô phỏng tương lai 2024)
        print("\n🎮 BẮT ĐẦU MÔ PHỎNG GIAO DỊCH (TẬP TEST OOS)...")
        test_probas = model.predict_proba(X_test)[:, 1]
        
        balance = self.initial_balance
        bets_placed = 0
        bets_won = 0
        
        for i in range(len(y_test)):
            if balance < self.bet_cost:
                print("💥 CHÁY TÀI KHOẢN!")
                break
                
            if test_probas[i] >= self.best_threshold:
                bets_placed += 1
                balance -= self.bet_cost
                if y_test.iloc[i] == 1:
                    bets_won += 1
                    balance += self.payout
                    
        # 5. Báo cáo kết quả
        print("\n" + "="*60)
        print("📈 BÁO CÁO KẾT QUẢ GIAO DỊCH TẬP TEST")
        print("="*60)
        print(f"Tổng lệnh Allocate: {bets_placed}")
        if bets_placed > 0:
            win_rate = (bets_won/bets_placed)*100
            print(f"Lệnh thắng: {bets_won} ({win_rate:.1f}%)")
            pnl = balance - self.initial_balance
            pnl_percent = (pnl / self.initial_balance) * 100
            print(f"Vốn cuối: {balance:,} VND")
            if pnl > 0:
                print(f"🟢 LỢI NHUẬN (PnL): +{pnl:,} VND (+{pnl_percent:.1f}%)")
            else:
                print(f"🔴 LỖ (PnL): {pnl:,} VND ({pnl_percent:.1f}%)")
        else:
            print("Máy không tìm thấy kèo nào đủ an toàn để vào lệnh. Đứng ngoài thị trường!")

if __name__ == "__main__":
    gym = XGBoostTradingGym()
    gym.run()
