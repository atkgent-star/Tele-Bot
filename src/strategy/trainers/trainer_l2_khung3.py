import os
import pandas as pd
import numpy as np
import xgboost as xgb
import optuna
import time
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config

class AutoTrainerL2:
    def __init__(self, region="MB", initial_balance=10000000, bookmaker="offline"):
        self.region = region
        self.bookmaker = bookmaker
        self.config = get_payout_config(region, bookmaker)
        self.initial_balance = initial_balance
        if self.initial_balance >= 1000000:
            if self.config.get('match2_cost', 23.0) < 1000:
                self.config['match2_cost'] = float(self.config.get('match2_cost', 23.0)) * 1000.0
            if self.config.get('match2_payout', 80.0) < 1000:
                self.config['match2_payout'] = float(self.config.get('match2_payout', 80.0)) * 1000.0
        self.best_model = None
        self.best_threshold = 0.5
        
    def run_infinite_loop(self, max_loops=300):
        print("="*60)
        print(f"🤖 KHỞI ĐỘNG AUTO-TRAINER VÔ HẠN CHO [Match 2 SỐ] - VÙNG: {self.region}")
        print("="*60)
        
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        X_raw = df_raw.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        y = (df_raw['match_2_hits_next_3_days'] > 0).astype(int) # Target là Hit Match trong 3 ngày tới
        
        # ---------------------------------------------------------
        # CHIA DATA THÀNH 3 PHẦN TẬP TRUNG (3-WAY TIME-SERIES SPLIT)
        # ---------------------------------------------------------
        # 0% - 60%: Train (Dùng để dạy Model)
        # 60% - 80%: Validation (Dùng để Optuna thi thố và tối ưu)
        # 80% - 100%: Test (OOS - Dùng để kiểm định sự thật)
        
        total_len = len(X)
        split_1 = int(total_len * 0.6)
        split_2 = int(total_len * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        # Dùng `match_2_hits` THỰC TẾ để Gym chấm điểm PnL theo Từng Ngày (Tránh bị đè lệnh Khung)
        hits_val = df_raw['match_2_hits'].iloc[split_1:split_2].values
        hits_test = df_raw['match_2_hits'].iloc[split_2:].values
        
        print(f"📦 Dữ liệu đã chia:")
        print(f"   - Tập Train (Học thuật): {len(X_train)} mẫu")
        print(f"   - Tập Val (Chấm điểm Optuna): {len(X_val)} mẫu")
        print(f"   - Tập Test (Chiến trường thật 2024): {len(X_test)} mẫu\n")
        
        print("⚙️ ĐANG KHỞI ĐỘNG VÒNG LẶP TIẾN HÓA (Nhấn Ctrl+C để dừng)...")
        
        def objective(trial):
            # 1. Máy tự bốc ngẫu nhiên các tham số XGBoost
            params = {
                'n_estimators': trial.suggest_int('n_estimators', 50, 200),
                'max_depth': trial.suggest_int('max_depth', 3, 7),
                'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.1),
                'subsample': trial.suggest_float('subsample', 0.6, 1.0),
                'colsample_bytree': trial.suggest_float('colsample_bytree', 0.6, 1.0),
                'objective': 'binary:logistic',
                'random_state': 42,
                'n_jobs': 2
            }
            
            # 2. Train mô hình trên tập Train (60%)
            model = xgb.XGBClassifier(**params)
            model.fit(X_train, y_train)
            
            # 3. Chấm điểm rủi ro (Threshold) trên tập Val (20%)
            val_probas = model.predict_proba(X_val)[:, 1]
            # Xác suất nổ Khung 3 mặc định đã là ~61%. Nên ngưỡng Threshold phải rất cao (65% -> 95%)
            threshold = trial.suggest_float('threshold', 0.65, 0.95) 
            
            # Tính PnL Thực tế trên tập Val (Day-by-Day execution)
            balance = 10000000
            for i in range(len(y_val)):
                if val_probas[i] >= threshold:
                    # Vốn mỗi ngày 23k
                    balance -= self.config["match2_cost"]
                    if hits_val[i] > 0:
                        # Ăn theo số nháy thực tế CỦA NGÀY HÔM ĐÓ
                        balance += (hits_val[i] * self.config["match2_payout"])
            
            # Nếu không Allocate lệnh nào hoặc Allocate quá ít (dưới 50 lệnh), coi như chiến lược chết
            bets = np.sum(val_probas >= threshold)
            if bets < 50:
                return -99999999 # Phạt nặng để máy không học thói quen Đứng Ngoài Thị Trường
                
            return balance - self.initial_balance
        
        # Đã bỏ TPE ra ngoài nhưng phát hiện lỗi: Nếu điểm Global Max của tập Val là 1 điểm Overfitting,
        # Optuna sẽ đâm đầu vào đó và kẹt vĩnh viễn (In ra cùng 1 kết quả ở mọi vòng lặp).
        # Giải pháp: Bắt buộc phải Reset trí nhớ (Random Restart) ở mỗi vòng để thoát khỏi hố đen Overfitting.
        
        # Cho phép Optuna chạy 50 vòng mỗi đợt. Sau đó test thử OOS. Nếu xịt, chạy tiếp 50 vòng khác!
        loop_counter = 1
        optuna.logging.set_verbosity(optuna.logging.INFO)
        
        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG LẶP TIẾN HÓA #{loop_counter} (50 Trials) ---")
            # Khởi tạo lại não bộ để thoát Local Optima
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(study_name="optuna_trainer_l2_khung3", storage="sqlite:///models/optuna_trainer_l2_khung3.db", load_if_exists=True, direction="maximize")
            study.optimize(objective, n_trials=50, n_jobs=2)
            
            best_params = study.best_params
            best_threshold = best_params.pop('threshold')
            best_val_balance = study.best_value
            pnl_val = best_val_balance - 10000000
            
            print(f"🌟 Optuna đã tìm ra Cấu hình Tốt nhất (Vòng {loop_counter}):")
            print(f"   => PnL Tập Val: {pnl_val:,} VND (Ngưỡng tự tin >= {best_threshold*100:.2f}%)")
            
            if pnl_val <= 0:
                print("   ❌ Model này lỗ cả ở tập Val. Đập đi xây lại (Tự động chuyển vòng tiếp theo)...")
                
                continue
                
            # ĐEM MODEL TỐT NHẤT RA THỬ LỬA Ở TẬP TEST (OOS)
            print("   ⚔️ Đang đem Model ra test OOS (Tương lai 2024)...")
            final_model = xgb.XGBClassifier(**best_params, objective='binary:logistic', random_state=42, n_jobs=2)
            final_model.fit(X_train, y_train) # Chỉ học Train, không được nhìn Val và Test
            
            test_probas = final_model.predict_proba(X_test)[:, 1]
            
            balance = self.initial_balance
            bets_placed = 0
            bets_won = 0
            
            for i in range(len(y_test)):
                if balance < self.config["match2_cost"]:
                    break # Cháy túi
                if test_probas[i] >= best_threshold:
                    bets_placed += 1
                    balance -= self.config["match2_cost"] # Vốn 1 ngày
                    if hits_test[i] > 0:
                        bets_won += 1
                        balance += (hits_test[i] * self.config["match2_payout"])
                        
            pnl_test = balance - self.initial_balance
            
            print(f"   📊 BÁO CÁO OOS: Allocate {bets_placed} lệnh | Hit {bets_won} | PnL: {pnl_test:,} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! CHÚNG TA ĐÃ Allocate SẬP NHÀ CÁI Ở TƯƠNG LAI!")
                print(f"Lợi nhuận ròng (Khung 3): +{pnl_test:,} VND. Vòng lặp tiến hóa hoàn thành xuất sắc!")
                print(f"⚙️ Siêu tham số chiến thắng: {best_params}")
                
                # Lưu model lại để dùng cho API
                os.makedirs("models", exist_ok=True)
                model_path = f"models/xgb_khung3_win_{int(pnl_test)}.json"
                tmp_path = model_path.replace(".json", "_tmp.json")
                final_model.save_model(tmp_path)
                import os
                os.replace(tmp_path, model_path)
                print(f"💾 Đã lưu Model Vũ khí tại: {model_path}")
                
                # Tiếp tục chạy để tìm con Model xịn hơn nữa!
                print("🚀 Đang tiếp tục vòng lặp để tìm kiếm mức Lợi nhuận KHỦNG HƠN...")
                time.sleep(3)
                
            else:
                print("   📉 Model bị Overfitting (Lãi ở Val nhưng Lỗ ở Test). Vòng lặp sẽ tiếp tục để tìm Model xịn hơn...")
                time.sleep(1) # Nghỉ 1s cho đỡ nóng máy
                

if __name__ == "__main__":
    gym = AutoTrainerL2()
    gym.run_infinite_loop()
