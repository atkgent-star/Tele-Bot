import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys
import gc
sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer

from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config

class Trainer3Cang:
    """
    Luồng 3: Trainer 3 Càng (Dự báo chữ số Hàng Trăm - Càng của Giải Đặc Biệt)
    """
    def __init__(self, region="MB", bookmaker="offline"):
        self.region = region
        self.bookmaker = bookmaker
        self.config = get_payout_config(region, bookmaker)
        self.config["n_trials_per_loop"] = 50

    def start_evolution(self, max_loops=300):
        fe = FeatureEngineer()
        df_raw = fe.build_cang_dataset(region_code=self.region)
        
        if len(df_raw) < 1000:
            print("Dữ liệu quá ít để train 3 Càng.")
            return

        # Prepare Features
        # Target: is_cang
        X_raw = df_raw.drop(columns=['date', 'is_cang', 'cang_number'])
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        y = df_raw['is_cang'].astype(int) 
        
        # Split Data (Time-series)
        total_rows = len(df_raw)
        split_1 = int(total_rows * 0.6)
        split_2 = int(total_rows * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        hits_val = y_val.values
        hits_test = y_test.values
        
        print(f"📦 Dữ liệu Càng đã chia:")
        print(f"   - Train: {len(X_train)} mẫu")
        print(f"   - Val: {len(X_val)} mẫu")
        print(f"   - Test: {len(X_test)} mẫu")
        
        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA CÀNG #{loop_counter} ---")
            
            def objective(trial):
                params = {
                    'n_estimators': trial.suggest_int('n_estimators', 50, 300),
                    'max_depth': trial.suggest_int('max_depth', 3, 10),
                    'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3),
                    'subsample': trial.suggest_float('subsample', 0.5, 1.0),
                    'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
                    'gamma': trial.suggest_float('gamma', 0, 5),
                    # Tỷ lệ 1/10 => weight = 9
                    'scale_pos_weight': trial.suggest_float('scale_pos_weight', 5, 20),
                    'random_state': np.random.randint(0, 10000)
                }
                
                model = xgb.XGBClassifier(**params, eval_metric='logloss', n_jobs=2)
                model.fit(X_train, y_train)
                
                val_probas = model.predict_proba(X_val)[:, 1]
                threshold = trial.suggest_float('threshold', 0.10, 0.90)
                
                balance = 10000000
                bets_placed = 0
                for i in range(len(y_val)):
                    if val_probas[i] >= threshold:
                        bets_placed += 1
                        balance -= self.config["de3_cost"]
                        if hits_val[i] > 0:
                            balance += self.config["de3_payout"]
                
                if bets_placed < 20:
                    return -99999999
                return balance - 10000000
            
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(study_name="optuna_trainer_3_cang", storage="sqlite:///models/optuna_memory.db", load_if_exists=True, direction="maximize")
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=self.config["n_trials_per_loop"], n_jobs=2)
            
            best_trial = study.best_trial
            best_val_pnl = best_trial.value
            
            print(f"🌟 Vòng {loop_counter} tốt nhất (Tập Val): Lợi nhuận {best_val_pnl:,.0f} VND")
            
            if best_val_pnl <= 0:
                print("   ❌ Model Càng lỗ ở tập Val. Khởi tạo lại tiến hóa...")
                
                continue
                
            print("   ✅ Vượt qua Val. Chuyển sang cọ xát Test Set (OOS)...")
            best_params = best_trial.params.copy()
            best_threshold = best_params.pop('threshold')
            
            final_model = xgb.XGBClassifier(**best_params, eval_metric='logloss', n_jobs=2)
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            
            test_probas = final_model.predict_proba(X_test)[:, 1]
            
            balance = 10000000
            bets_placed = 0
            bets_won = 0
            
            for i in range(len(y_test)):
                if balance < self.config["de3_cost"]:
                    break
                if test_probas[i] >= best_threshold:
                    bets_placed += 1
                    balance -= self.config["de3_cost"]
                    if hits_test[i] > 0:
                        bets_won += 1
                        balance += self.config["de3_payout"]
                        
            pnl_test = balance - 10000000
            print(f"   => Test OOS: Đánh {bets_placed} lệnh Càng, Trúng {bets_won} Càng.")
            print(f"   => PnL Tương lai: {pnl_test:,.0f} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! ĐÃ TÌM RA MODEL ĐÁNH CÀNG CÓ LÃI!")
                print(f"Lợi nhuận ròng: +{pnl_test:,.0f} VND.")
                
                os.makedirs("models", exist_ok=True)
                model_path = f"models/xgb_3cang_intraday_win_{int(pnl_test)}.json"
                tmp_path = model_path.replace(".json", "_tmp.json")
                final_model.save_model(tmp_path)
                import os
                os.replace(tmp_path, model_path)
                
                config_path = f"models/xgb_3cang_intraday_win_{int(pnl_test)}_config.json"
                with open(config_path, "w", encoding="utf-8") as f:
                    json.dump({"threshold": best_threshold, "features": list(X_train.columns)}, f)
                    
                print(f"💾 Đã lưu Model Càng tại: {model_path}")
            else:
                print("   ❌ Overfitting! Lãi ở Val nhưng xịt ở Test. Tiếp tục tiến hóa...\n")
                
            # Giải phóng RAM chủ động sau mỗi vòng (Phòng tránh OOM)
            del study
            gc.collect()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=300)
    args = parser.parse_args()
    
    trainer = Trainer3Cang()
    trainer.start_evolution(max_loops=args.loops)
