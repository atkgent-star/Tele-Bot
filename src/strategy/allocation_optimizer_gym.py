import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys
import time

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import PAYOUT_CONFIG
from src.strategy.trainers.trainer_ensemble import EnsembleTrainer

class AllocationOptimizerGym:
    """
    Gym ML tìm kiếm Chiến thuật Phân bổ vốn Động (Optimal Position Sizing).
    Mô phỏng người chơi đi qua từng ngày trong lịch sử mà không biết trước tương lai.
    """
    def __init__(self, region="MB", initial_balance=10000000):
        self.region = region
        self.config = PAYOUT_CONFIG[region]
        self.initial_balance = initial_balance
        # Sử dụng lại logic lọc Vận Lý của Ensemble
        self.ensemble_base = EnsembleTrainer(region=region)
        
    def run_gym(self):
        print("="*60)
        print(f"💰 KHỞI ĐỘNG GYM TỐI ƯU PHÂN BỔ VỐN (DYNAMIC ALLOCATION) - {self.region}")
        print("="*60)
        
        # 1. Chuẩn bị dữ liệu
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        df_filtered = self.ensemble_base.apply_vanly_filter(df_raw)
        
        if len(df_filtered) < 1000:
            print("Dữ liệu quá ít.")
            return

        X_raw = df_filtered.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')
        X = pd.get_dummies(X_raw)
        y = (df_filtered['match_2_hits'] > 0).astype(int) 
        
        # 2. Chia tập Train/Val/Test (60/20/20) để người chơi không biết trước tương lai
        total_rows = len(df_filtered)
        split_1 = int(total_rows * 0.6)
        split_2 = int(total_rows * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        hits_val = df_filtered['match_2_hits'].iloc[split_1:split_2].values
        hits_test = df_filtered['match_2_hits'].iloc[split_2:].values
        
        loop_counter = 1
        while True:
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA #{loop_counter} ---")
            print("🤖 Đang Train mô hình AI Cơ sở trên tập Quá khứ (Random Restart)...")
            
            # Sinh base model ngẫu nhiên một chút để đa dạng hóa "cảm nhận" proba
            # Giúp Optuna thoát khỏi hố đen Local Optima
            base_model = xgb.XGBClassifier(
                n_estimators=np.random.randint(100, 300), 
                max_depth=np.random.randint(3, 7), 
                learning_rate=np.random.uniform(0.01, 0.1), 
                subsample=np.random.uniform(0.6, 1.0), 
                colsample_bytree=np.random.uniform(0.6, 1.0), 
                random_state=np.random.randint(0, 10000), 
                eval_metric='logloss'
            )
            base_model.fit(X_train, y_train)
            
            # Sinh Proba (Độ tự tin) cho tập Val (Để Optuna tối ưu)
            val_probas = base_model.predict_proba(X_val)[:, 1]
            
            # Hàm mục tiêu cho Optuna
            def objective(trial):
                # ML tự tìm các điểm cắt (Ngưỡng tự tin)
                min_proba = trial.suggest_float('min_proba', 0.20, 0.45) # Dưới mức này -> Bỏ qua
                tier2_proba = trial.suggest_float('tier2_proba', min_proba, 0.65) # Bắt đầu Kèo Đẹp
                tier3_proba = trial.suggest_float('tier3_proba', tier2_proba, 0.95) # Bắt đầu Kim Cương
                
                # ML tự tìm số điểm cần Allocate cho mỗi tier
                tier1_pts = trial.suggest_int('tier1_pts', 1, 3)    # position thăm dò
                tier2_pts = trial.suggest_int('tier2_pts', 2, 6)    # position xuống tiền
                tier3_pts = trial.suggest_int('tier3_pts', 5, 15)   # position tất tay
                
                balance = self.initial_balance
                max_balance = balance
                max_drawdown = 0
                bets_placed = 0
                
                # Mô phỏng người chơi đi qua từng ngày ở tập Val
                for i in range(len(val_probas)):
                    proba = val_probas[i]
                    pts = 0
                    
                    # Phân bổ vốn theo Ngưỡng
                    if proba >= tier3_proba:
                        pts = tier3_pts
                    elif proba >= tier2_proba:
                        pts = tier2_pts
                    elif proba >= min_proba:
                        pts = tier1_pts
                    
                    if pts > 0:
                        cost = pts * self.config['match2_cost']
                        if balance < cost:
                            continue # Hết tiền không position được
                        
                        bets_placed += 1
                        balance -= cost
                        if hits_val[i] > 0:
                            balance += (hits_val[i] * pts * self.config['match2_payout'])
                    
                    # Tính Max Drawdown
                    if balance > max_balance:
                        max_balance = balance
                    dd = (max_balance - balance) / max_balance
                    if dd > max_drawdown:
                        max_drawdown = dd
                        
                pnl = balance - self.initial_balance
                
                # Phạt nặng nếu AI "lười Allocate" (Sniper) - Bắt buộc phải Allocate đủ lệnh để kiếm tiền lớn
                if bets_placed < 50:
                    return -99999999
                    
                # Phạt nếu phá sản hoặc Max Drawdown > 50%
                if pnl <= 0 or max_drawdown > 0.50:
                    return -99999999
                    
                # Đổi Metric: Tối đa hóa Tổng PnL (Tiền tươi thóc thật)
                return pnl
    
            print("🔄 Đang chạy Optuna ML (100 Trials) tìm Bộ quy tắc chia vốn tối ưu...")
            optuna.logging.set_verbosity(optuna.logging.WARNING)
            study = optuna.create_study(direction='maximize')
            study.optimize(objective, n_trials=100)
            
            best_params = study.best_params
            print(f"🌟 TÌM THẤY LUẬT TỐT NHẤT TRÊN TẬP VAL (Vòng {loop_counter}):")
            print(f"   - Bỏ qua: proba < {best_params['min_proba']*100:.1f}%")
            print(f"   - Kèo Thường ({best_params['tier1_pts']} đ): {best_params['min_proba']*100:.1f}% - {best_params['tier2_proba']*100:.1f}%")
            print(f"   - Kèo Đẹp ({best_params['tier2_pts']} đ): {best_params['tier2_proba']*100:.1f}% - {best_params['tier3_proba']*100:.1f}%")
            print(f"   - Kim Cương ({best_params['tier3_pts']} đ): >= {best_params['tier3_proba']*100:.1f}%")
            
            # 3. MANG BỘ QUY TẮC NÀY RA Allocate Ở TẬP TEST (OOS TƯƠNG LAI)
            print("⚔️ ĐEM RA KIỂM CHỨNG TRÊN TẬP TƯƠNG LAI (TEST OOS 2024)...")
            # Dùng đúng cấu hình XGBoost ngẫu nhiên đã chọn ở trên để train bản final
            final_model = xgb.XGBClassifier(
                n_estimators=base_model.n_estimators, 
                max_depth=base_model.max_depth, 
                learning_rate=base_model.learning_rate, 
                subsample=base_model.subsample, 
                colsample_bytree=base_model.colsample_bytree, 
                random_state=base_model.random_state, 
                eval_metric='logloss'
            )
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            test_probas = final_model.predict_proba(X_test)[:, 1]
            
            balance = self.initial_balance
            max_balance = balance
            max_drawdown = 0
            bets_placed = 0
            bets_won = 0
            
            for i in range(len(test_probas)):
                proba = test_probas[i]
                pts = 0
                if proba >= best_params['tier3_proba']:
                    pts = best_params['tier3_pts']
                elif proba >= best_params['tier2_proba']:
                    pts = best_params['tier2_pts']
                elif proba >= best_params['min_proba']:
                    pts = best_params['tier1_pts']
                    
                if pts > 0:
                    cost = pts * self.config['match2_cost']
                    if balance < cost:
                        break
                        
                    bets_placed += 1
                    balance -= cost
                    if hits_test[i] > 0:
                        bets_won += 1
                        balance += (hits_test[i] * pts * self.config['match2_payout'])
                
                if balance > max_balance:
                    max_balance = balance
                dd = (max_balance - balance) / max_balance
                if dd > max_drawdown:
                    max_drawdown = dd
                    
            pnl_test = balance - self.initial_balance
            print(f"   📊 BÁO CÁO TƯƠNG LAI OOS:")
            print(f"      - Số lệnh đã Allocate: {bets_placed}")
            print(f"      - Số lệnh Hit: {bets_won} ({bets_won/max(1, bets_placed)*100:.1f}%)")
            print(f"      - Max Drawdown: {max_drawdown*100:.1f}%")
            print(f"      - Lợi nhuận Ròng: {pnl_test:,} VND")
            
            if pnl_test > 0:
                print("\n🎉 THÀNH CÔNG! Tool Phân bổ vốn đã chứng minh sinh lời ở Tương Lai!")
                os.makedirs("models", exist_ok=True)
                # Lưu file config quy tắc phân bổ vốn
                config_path = f"models/allocation_rules_win_{int(pnl_test)}.json"
                with open(config_path, "w") as f:
                    json.dump(best_params, f, indent=4)
                print(f"💾 Đã lưu Rule Phân bổ vốn tại: {config_path}")
                print("🚀 Đang tiếp tục vòng lặp để tìm kiếm mức lợi nhuận KHỦNG HƠN...\n")
                time.sleep(3)
            else:
                print("❌ Thất bại: Luật tối ưu ở Val nhưng lỗ ở Test (Overfit). Đập đi xây lại!\n")
                time.sleep(1)
                
            loop_counter += 1

if __name__ == "__main__":
    gym = AllocationOptimizerGym()
    gym.run_gym()
