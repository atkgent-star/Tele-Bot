import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys
import logging
import gc

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.data.database import SessionLocal, RegionalAstroCache, DailyDraw, DailyDrawMT, DailyDrawMN
from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config

logger = logging.getLogger(__name__)

class TrainerL3Cang:
    """
    Luồng 5: Trainer Lô 3 Số (Càng Lô)
    Tiến hóa theo Kiến trúc 2-Stage:
    - AI không đoán 1000 số.
    - AI chỉ đoán Tâm Càng (0-9).
    - Sau này sẽ ghép với L2 Champion để tạo thành L3.
    """
    def __init__(self, region="MB", bookmaker="offline"):
        self.region = region
        self.bookmaker = bookmaker
        self.config = get_payout_config(region, bookmaker)

    def _extract_cang_features(self):
        print(f"🔮 Đang chuẩn bị dữ liệu Tâm Càng (0-9) cho miền {self.region}...")
        db = SessionLocal()
        
        if self.region == "MB": draws = db.query(DailyDraw).all()
        elif self.region == "MT": draws = db.query(DailyDrawMT).all()
        else: draws = db.query(DailyDrawMN).all()
            
        draw_dict = {}
        for draw in draws:
            prizes = draw.get_all_prizes() if hasattr(draw, "get_all_prizes") else (json.loads(draw.all_prizes) if draw.all_prizes else {})
            draw_dict[draw.date] = prizes
            
        astro_caches = db.query(RegionalAstroCache).filter(RegionalAstroCache.region == self.region).all()
        astro_dict = {}
        for cache in astro_caches:
            bazi = json.loads(cache.bazi_features) if cache.bazi_features else {}
            qimen = json.loads(cache.qimen_features) if cache.qimen_features else {}
            
            features = {}
            if "day" in bazi and len(bazi["day"]) >= 2:
                features["bazi_day_stem"] = bazi["day"][0]
                features["bazi_day_branch"] = bazi["day"][1]
            else:
                features["bazi_day_stem"] = "Unknown"
                features["bazi_day_branch"] = "Unknown"
                
            features["qimen_duty_star"] = qimen.get("zhiFuXing", "Unknown")
            features["qimen_duty_door"] = qimen.get("zhiShiMen", "Unknown")
            astro_dict[cache.date] = features

        db.close()
        
        rows = []
        sorted_dates = sorted(draw_dict.keys())
        
        for date_str in sorted_dates:
            prizes = draw_dict[date_str]
            day_features = astro_dict.get(date_str, {})
            if not day_features:
                continue
                
            # Đếm số lần xuất hiện của Tâm Càng (Hàng trăm)
            cang_counts = {str(i): 0 for i in range(10)}
            
            for prize_name, p_list in prizes.items():
                for p in p_list:
                    # Lô 3 số phải có ít nhất 3 chữ số
                    if len(p) >= 3:
                        cang_digit = p[-3] # Lấy số hàng trăm
                        cang_counts[cang_digit] += 1
                        
            for digit in range(10):
                digit_str = str(digit)
                row = {
                    "date": date_str,
                    "cang": digit_str,
                    "cang_hits": cang_counts[digit_str]
                }
                row.update(day_features)
                rows.append(row)
                
        df = pd.DataFrame(rows)
        return df

    def start_evolution(self, max_loops=300):
        print("="*60)
        print(f"🚀 KHỞI ĐỘNG TIẾN HÓA LÔ 3 (TÂM CÀNG) - {self.region}")
        print("="*60)
        
        df_raw = self._extract_cang_features()
        if len(df_raw) < 1000:
            print("❌ Dữ liệu quá ít.")
            return
            
        # One-Hot Encoding
        X_raw = df_raw.drop(columns=['date', 'cang_hits'])
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        y = df_raw['cang_hits'] # Dùng Regression để dự đoán số nháy của Tâm Càng
        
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
        
        # Matrix hits (num_days, 10)
        hits_val_matrix = df_raw.loc[val_mask, 'cang_hits'].values.reshape(len(val_dates), 10)
        hits_test_matrix = df_raw.loc[test_mask, 'cang_hits'].values.reshape(len(test_dates), 10)
        
        print(f"📦 Dữ liệu Tâm Càng đã chia: Train {len(train_dates)} ngày, Val {len(val_dates)} ngày, Test {len(test_dates)} ngày")
        
        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA #{loop_counter} ---")
            
            def objective(trial):
                params = {
                    'n_estimators': trial.suggest_int('n_estimators', 50, 300),
                    'max_depth': trial.suggest_int('max_depth', 3, 9),
                    'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.2),
                    'subsample': trial.suggest_float('subsample', 0.5, 1.0),
                    'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
                    'random_state': np.random.randint(0, 10000)
                }
                
                # Model dự báo Regression (số nháy)
                model = xgb.XGBRegressor(**params, eval_metric='rmse')
                model.fit(X_train, y_train)
                
                val_preds = model.predict(X_val).reshape(len(val_dates), 10)
                
                top_k_cang = trial.suggest_int('top_k_cang', 1, 3) # Chốt 1-3 Càng mỗi ngày
                
                # Giả lập PnL:
                # Việc L3 trúng hay không phụ thuộc vào L2. Ở đây ta đánh giá Càng Model ĐỘC LẬP.
                # Bằng cách: Điểm số = Tổng số nháy của Càng mà model chọn
                # Càng chọn càng nhiều nháy thì xác suất ghép trúng L2 càng lớn.
                # Tuy nhiên ta phạt trừ điểm dựa trên top_k_cang (chọn càng nhiều càng tốn vốn)
                
                score = 0
                for d in range(len(val_dates)):
                    day_preds = val_preds[d]
                    day_hits = hits_val_matrix[d]
                    
                    # Chọn top K càng
                    best_cangs = np.argsort(day_preds)[-top_k_cang:]
                    
                    hits_won = sum(day_hits[c] for c in best_cangs)
                    # Reward: +10 điểm cho mỗi nháy trúng
                    # Penalty: -3 điểm cho mỗi Càng mang đi đánh (Cost)
                    score += (hits_won * 10) - (top_k_cang * 3)
                    
                return score
            
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(study_name="optuna_trainer_l3_cang", storage="sqlite:///models/optuna_memory.db", load_if_exists=True, direction="maximize")
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=30, n_jobs=2)
            
            best_trial = study.best_trial
            best_score = best_trial.value
            
            print(f"🌟 Vòng {loop_counter}: Điểm số Val = {best_score:,.0f}")
            
            if best_score <= 0:
                print("   ❌ Model kém. Khởi tạo lại tiến hóa...")
                
                continue
                
            print("   ✅ Vượt qua Val. Cọ xát OOS...")
            best_params = best_trial.params.copy()
            top_k_cang = best_params.pop('top_k_cang')
            
            final_model = xgb.XGBRegressor(**best_params, eval_metric='rmse')
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            
            test_preds = final_model.predict(X_test).reshape(len(test_dates), 10)
            
            test_score = 0
            hits_collected = 0
            for d in range(len(test_dates)):
                day_preds = test_preds[d]
                day_hits = hits_test_matrix[d]
                best_cangs = np.argsort(day_preds)[-top_k_cang:]
                
                hw = sum(day_hits[c] for c in best_cangs)
                hits_collected += hw
                test_score += (hw * 10) - (top_k_cang * 3)
                
            print(f"   => Test OOS: Thu thập được {hits_collected} nháy Càng / {len(test_dates)} ngày.")
            print(f"   => Điểm OOS: {test_score:,.0f}")
            
            if test_score > 0:
                print("\n🎉 VĨ ĐẠI! ĐÃ TÌM RA MODEL ĐOÁN TÂM CÀNG ỔN ĐỊNH!")
                
                os.makedirs("models", exist_ok=True)
                model_path = f"models/{self.region}_xgb_cang_win_{int(test_score)}.json"
                tmp_path = model_path.replace(".json", "_tmp.json")
                final_model.save_model(tmp_path)
                import os
                os.replace(tmp_path, model_path)
                
                # Lưu Rule Càng
                with open(f"models/{self.region}_cang_rules_win_{int(test_score)}.json", "w") as f:
                    json.dump({"top_k_cang": top_k_cang, "features": list(X_train.columns)}, f)
                    
                print(f"💾 Đã lưu Càng Model tại: {model_path}")
            else:
                print("   ❌ Overfitting! Tiếp tục tiến hóa...\n")
                
            # Giải phóng RAM chủ động sau mỗi vòng (Phòng tránh OOM)
            del study
            gc.collect()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=300, help="Số vòng lặp tối đa")
    parser.add_argument("--region", type=str, default="MB")
    parser.add_argument("--bookmaker", type=str, default="offline", choices=["online", "offline"])
    args = parser.parse_args()
    
    trainer = TrainerL3Cang(region=args.region, bookmaker=args.bookmaker)
    trainer.start_evolution(max_loops=args.loops)
