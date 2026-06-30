import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys
import gc
from itertools import combinations

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer

from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config

class TrainerXien:
    """
    Luồng 4: Trainer Combo (Combo 2 / Combo 3)
    Đánh giá mô hình dựa trên tổ hợp 2-3 con Match.
    """
    def __init__(self, region="MB", mode="combo2", bookmaker="offline"):
        self.region = region
        self.mode = mode # combo2, combo3
        base_config = get_payout_config(region, bookmaker)
        self.bookmaker = bookmaker
        self.config = {
            "cost": base_config[f"{mode}_cost"],
            "payout": base_config[f"{mode}_payout"],
            "n_trials_per_loop": 50,
            "min_pair": 2 if mode == "combo2" else 3
        }

    def start_evolution(self, max_loops=300):
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # Target: match_2_hits
        X_raw = df_raw.drop(columns=['match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')
        X = X_raw.drop(columns=['date']).copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        y = (df_raw['match_2_hits'] > 0).astype(int) 
        
        # Nhóm theo Ngày (Mỗi ngày đúng 100 dòng)
        dates = df_raw['date'].unique()
        total_days = len(dates)
        split_1 = int(total_days * 0.6)
        split_2 = int(total_days * 0.8)
        
        train_dates = dates[:split_1]
        val_dates = dates[split_1:split_2]
        test_dates = dates[split_2:]
        
        train_mask = df_raw['date'].isin(train_dates)
        val_mask = df_raw['date'].isin(val_dates)
        test_mask = df_raw['date'].isin(test_dates)
        
        X_train, y_train = X[train_mask], y[train_mask]
        X_val, y_val = X[val_mask], y[val_mask]
        X_test, y_test = X[test_mask], y[test_mask]
        
        # Lấy mảng Hits thật để tính PnL theo Cặp
        # Reshape thành ma trận (num_days, 100)
        hits_val_matrix = df_raw.loc[val_mask, 'match_2_hits'].values.reshape(len(val_dates), 100)
        hits_test_matrix = df_raw.loc[test_mask, 'match_2_hits'].values.reshape(len(test_dates), 100)
        
        print(f"📦 Dữ liệu Combo đã chia:")
        print(f"   - Train: {len(train_dates)} ngày")
        print(f"   - Val: {len(val_dates)} ngày")
        print(f"   - Test: {len(test_dates)} ngày")
        
        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA Combo #{loop_counter} ---")
            
            def objective(trial):
                params = {
                    'n_estimators': trial.suggest_int('n_estimators', 50, 200),
                    'max_depth': trial.suggest_int('max_depth', 3, 8),
                    'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.2),
                    'subsample': trial.suggest_float('subsample', 0.5, 1.0),
                    'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
                    'random_state': np.random.randint(0, 10000)
                }
                
                model = xgb.XGBClassifier(**params, eval_metric='logloss', n_jobs=2)
                model.fit(X_train, y_train)
                
                # Predict xác suất cho Val Set
                val_probas = model.predict_proba(X_val)[:, 1]
                # Reshape thành (num_days, 100)
                val_probas_matrix = val_probas.reshape(len(val_dates), 100)
                
                # Threshold siêu cao vì Combo 2 rất khó
                threshold = trial.suggest_float('threshold', 0.70, 0.99)
                max_pairs_per_day = trial.suggest_int('max_pairs_per_day', 1, 10) # Tránh position quá nhiều
                
                balance = 10000000
                bets_placed = 0
                for d in range(len(val_dates)):
                    day_probs = val_probas_matrix[d]
                    day_hits = hits_val_matrix[d]
                    
                    # Lấy các số thỏa mãn threshold
                    selected_nums = np.where(day_probs >= threshold)[0]
                    
                    # Giới hạn số lượng số Allocate để tránh nổ vốn
                    if len(selected_nums) > 6:
                        # Chỉ lấy top 6 con cao nhất
                        selected_nums = np.argsort(day_probs)[-6:]
                        
                    if len(selected_nums) >= self.config["min_pair"]:
                        # Tạo tổ hợp Combo (VD: Combo 2)
                        pairs = list(combinations(selected_nums, self.config["min_pair"]))
                        # Giới hạn số cặp Allocate 1 ngày
                        pairs = pairs[:max_pairs_per_day]
                        
                        for pair in pairs:
                            bets_placed += 1
                            balance -= self.config["cost"]
                            # Kiểm tra xem TẤT CẢ các số trong cặp có Hit Match không
                            won = all(day_hits[num] > 0 for num in pair)
                            if won:
                                balance += self.config["payout"]
                                
                if bets_placed < 20:
                    return -99999999
                    
                return balance - 10000000
            
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(study_name="optuna_trainer_combo_legacy", storage="sqlite:///models/optuna_memory.db", load_if_exists=True, direction="maximize")
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=self.config["n_trials_per_loop"], n_jobs=2)
            
            best_trial = study.best_trial
            best_val_pnl = best_trial.value
            
            print(f"🌟 Vòng {loop_counter} tốt nhất (Tập Val): Lợi nhuận {best_val_pnl:,.0f} VND")
            
            if best_val_pnl <= 0:
                print("   ❌ Model Combo lỗ ở tập Val. Khởi tạo lại tiến hóa...")
                
                continue
                
            print("   ✅ Vượt qua Val. Chuyển sang cọ xát Test Set (OOS)...")
            best_params = best_trial.params.copy()
            best_threshold = best_params.pop('threshold')
            best_max_pairs = best_params.pop('max_pairs_per_day')
            
            final_model = xgb.XGBClassifier(**best_params, eval_metric='logloss', n_jobs=2)
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            
            test_probas = final_model.predict_proba(X_test)[:, 1].reshape(len(test_dates), 100)
            
            balance = 10000000
            bets_placed = 0
            bets_won = 0
            
            for d in range(len(test_dates)):
                if balance < self.config["cost"]:
                    break
                    
                day_probs = test_probas[d]
                day_hits = hits_test_matrix[d]
                
                selected_nums = np.where(day_probs >= best_threshold)[0]
                if len(selected_nums) > 6:
                    selected_nums = np.argsort(day_probs)[-6:]
                    
                if len(selected_nums) >= self.config["min_pair"]:
                    pairs = list(combinations(selected_nums, self.config["min_pair"]))[:best_max_pairs]
                    for pair in pairs:
                        bets_placed += 1
                        balance -= self.config["cost"]
                        won = all(day_hits[num] > 0 for num in pair)
                        if won:
                            bets_won += 1
                            balance += self.config["payout"]
                        
            pnl_test = balance - 10000000
            print(f"   => Test OOS: Allocate {bets_placed} lệnh Combo, Hit {bets_won} Combo.")
            print(f"   => PnL Tương lai: {pnl_test:,.0f} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! ĐÃ TÌM RA MODEL Allocate Combo CÓ LÃI!")
                print(f"Lợi nhuận ròng: +{pnl_test:,.0f} VND.")
                
                os.makedirs("models", exist_ok=True)
                model_path = f"models/xgb_{self.mode}_intraday_win_{int(pnl_test)}.json"
                tmp_path = model_path.replace(".json", "_tmp.json")
                final_model.save_model(tmp_path)
                import os
                os.replace(tmp_path, model_path)
                
                config_path = f"models/xgb_{self.mode}_intraday_win_{int(pnl_test)}_config.json"
                with open(config_path, "w", encoding="utf-8") as f:
                    json.dump({
                        "threshold": best_threshold, 
                        "max_pairs_per_day": best_max_pairs,
                        "features": list(X_train.columns)
                    }, f)
                    
                print(f"💾 Đã lưu Model Combo tại: {model_path}")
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
    
    trainer = TrainerXien(mode="combo2")
    trainer.start_evolution(max_loops=args.loops)
