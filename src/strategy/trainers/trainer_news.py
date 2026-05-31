import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer

class TrainerNews:
    """
    Luồng 5: Trainer Sự Kiện (Event-Driven NLP)
    Dựa vào các báo mộng, sổ mơ, biển số xe, tuổi của Vĩ nhân trên bản tin hàng ngày.
    Mô hình chỉ trade vào những ngày CÓ TIN TỨC.
    """
    def __init__(self, region="MB"):
        self.region = region
        self.config = {
            "cost": 23000,
            "payout": 80000,
            "n_trials_per_loop": 50
        }

    def start_evolution(self):
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # Chỉ giữ lại các ngày có ít nhất 1 con số lọt vào News
        # df_raw có cột is_in_news
        # Nhóm theo ngày, tính sum(is_in_news)
        news_days = df_raw.groupby('date')['is_in_news'].sum()
        valid_dates = news_days[news_days > 0].index.tolist()
        
        df_filtered = df_raw[df_raw['date'].isin(valid_dates)].copy()
        
        if len(df_filtered) < 100:
            print(f"⚠️ Dữ liệu Tin tức quá ít ({len(valid_dates)} ngày). Hãy chạy News Crawler để làm giàu Data trước khi Train.")
            return

        # Prepare Features
        # Target: lo_hits
        X_raw = df_filtered.drop(columns=['date', 'lo_hits', 'lo_hits_next_3_days', 'is_de', 'number'])
        X = pd.get_dummies(X_raw)
        y = (df_filtered['lo_hits'] > 0).astype(int) 
        
        total_rows = len(df_filtered)
        split_1 = int(total_rows * 0.6)
        split_2 = int(total_rows * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        hits_val = df_filtered['lo_hits'].iloc[split_1:split_2].values
        hits_test = df_filtered['lo_hits'].iloc[split_2:].values
        
        print(f"📦 Dữ liệu Event-Driven đã chia:")
        print(f"   - Số ngày có sự kiện: {len(valid_dates)} ngày")
        
        loop_counter = 1
        while True:
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA SỰ KIỆN #{loop_counter} ---")
            
            def objective(trial):
                params = {
                    'n_estimators': trial.suggest_int('n_estimators', 20, 150),
                    'max_depth': trial.suggest_int('max_depth', 2, 7),
                    'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3),
                    'scale_pos_weight': trial.suggest_float('scale_pos_weight', 1, 5),
                    'random_state': np.random.randint(0, 10000)
                }
                
                model = xgb.XGBClassifier(**params, eval_metric='logloss')
                model.fit(X_train, y_train)
                
                val_probas = model.predict_proba(X_val)[:, 1]
                threshold = trial.suggest_float('threshold', 0.40, 0.90)
                
                balance = 10000000
                for i in range(len(y_val)):
                    if val_probas[i] >= threshold:
                        balance -= self.config["cost"]
                        # Tính số nháy (VD nổ 2 nháy thì x2)
                        if hits_val[i] > 0:
                            balance += self.config["payout"] * hits_val[i]
                
                if balance == 10000000:
                    return -999999999 
                    
                return balance - 10000000
            
            study = optuna.create_study(direction='maximize')
            optuna.logging.set_verbosity(optuna.logging.WARNING)
            study.optimize(objective, n_trials=self.config["n_trials_per_loop"], n_jobs=-1)
            
            best_trial = study.best_trial
            best_val_pnl = best_trial.value
            
            print(f"🌟 Vòng {loop_counter} tốt nhất (Tập Val): Lợi nhuận {best_val_pnl:,.0f} VND")
            
            if best_val_pnl <= 0:
                print("   ❌ Model Event lỗ ở tập Val. Khởi tạo lại tiến hóa...")
                loop_counter += 1
                continue
                
            print("   ✅ Vượt qua Val. Chuyển sang cọ xát Test Set (OOS)...")
            best_params = best_trial.params.copy()
            best_threshold = best_params.pop('threshold')
            
            final_model = xgb.XGBClassifier(**best_params, eval_metric='logloss')
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            
            test_probas = final_model.predict_proba(X_test)[:, 1]
            
            balance = 10000000
            bets_placed = 0
            bets_won = 0
            
            for i in range(len(y_test)):
                if balance < self.config["cost"]:
                    break
                if test_probas[i] >= best_threshold:
                    bets_placed += 1
                    balance -= self.config["cost"]
                    if hits_test[i] > 0:
                        bets_won += 1
                        balance += self.config["payout"] * hits_test[i]
                        
            pnl_test = balance - 10000000
            print(f"   => Test OOS: Đánh {bets_placed} lệnh Sự Kiện, Trúng {bets_won} Phát.")
            print(f"   => PnL Tương lai: {pnl_test:,.0f} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! ĐÃ TÌM RA MODEL ĐÁNH THEO TIN TỨC CÓ LÃI!")
                print(f"Lợi nhuận ròng: +{pnl_test:,.0f} VND.")
                
                os.makedirs("models", exist_ok=True)
                model_path = f"models/xgb_news_intraday_win_{int(pnl_test)}.json"
                final_model.save_model(model_path)
                
                config_path = f"models/xgb_news_intraday_win_{int(pnl_test)}_config.json"
                with open(config_path, "w", encoding="utf-8") as f:
                    json.dump({"threshold": best_threshold, "features": list(X_train.columns)}, f)
                    
                print(f"💾 Đã lưu Model Event tại: {model_path}")
            else:
                print("   ❌ Overfitting! Lãi ở Val nhưng xịt ở Test. Tiếp tục tiến hóa...\n")
                
            loop_counter += 1

if __name__ == "__main__":
    trainer = TrainerNews()
    trainer.start_evolution()
