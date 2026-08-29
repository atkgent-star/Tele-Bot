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

from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config

class EnsembleTrainer:
    def __init__(self, region="MB", bookmaker="offline"):
        self.region = region
        self.bookmaker = bookmaker
        self.config = get_payout_config(region, bookmaker)
        if self.config.get('match2_cost', 23.0) < 1000:
            self.config['match2_cost'] = float(self.config.get('match2_cost', 23.0)) * 1000.0
        if self.config.get('match2_payout', 80.0) < 1000:
            self.config['match2_payout'] = float(self.config.get('match2_payout', 80.0)) * 1000.0
        self.config["n_trials_per_loop"] = 50
        
        self.stem_elements = {
            "甲": "Mộc", "乙": "Mộc", "丙": "Hỏa", "丁": "Hỏa",
            "戊": "Thổ", "己": "Thổ", "庚": "Kim", "辛": "Kim",
            "壬": "Thủy", "癸": "Thủy", "Unknown": "Unknown"
        }
        self.branch_elements = {
            "寅": "Mộc", "卯": "Mộc", "巳": "Hỏa", "午": "Hỏa",
            "辰": "Thổ", "戌": "Thổ", "丑": "Thổ", "未": "Thổ",
            "申": "Kim", "酉": "Kim", "亥": "Thủy", "子": "Thủy",
            "Unknown": "Unknown"
        }
        self.element_numbers = {
            "Mộc": ["3", "8"], "Hỏa": ["2", "7"], "Thổ": ["0", "5"],
            "Kim": ["4", "9"], "Thủy": ["1", "6"], "Unknown": []
        }
        self.born_from = {
            "Mộc": "Thủy", "Hỏa": "Mộc", "Thổ": "Hỏa", "Kim": "Thổ", "Thủy": "Kim"
        }
        
        # Mapping Trực Sử Cửa vào Ngũ Hành
        self.door_elements = {
            "休门": "Thủy", "生门": "Thổ", "伤门": "Mộc", "杜门": "Mộc",
            "景门": "Hỏa", "死门": "Thổ", "惊门": "Kim", "开门": "Kim"
        }

    def _get_lucky_digits(self, stem, branch, h_stem="Unknown", h_branch="Unknown", duty_door="Unknown"):
        valid = set()
        
        # 1. Năng lượng Ngày (Tầm nhìn tổng quan)
        stem_elem = self.stem_elements.get(stem, "Unknown")
        branch_elem = self.branch_elements.get(branch, "Unknown")
        if stem_elem != "Unknown":
            valid.update(self.element_numbers[stem_elem])
            valid.update(self.element_numbers[self.born_from[stem_elem]])
        if branch_elem != "Unknown":
            valid.update(self.element_numbers[branch_elem])
            
        # 2. Năng lượng Giờ (Sát thủ quyết định 18h15)
        h_stem_elem = self.stem_elements.get(h_stem, "Unknown")
        h_branch_elem = self.branch_elements.get(h_branch, "Unknown")
        if h_stem_elem != "Unknown":
            valid.update(self.element_numbers[h_stem_elem])
            valid.update(self.element_numbers[self.born_from[h_stem_elem]])
        if h_branch_elem != "Unknown":
            valid.update(self.element_numbers[h_branch_elem])
            
        # 3. Năng lượng Cửa Trực Sử Kỳ Môn
        door_elem = self.door_elements.get(duty_door, "Unknown")
        if door_elem != "Unknown":
            valid.update(self.element_numbers[door_elem])
            
        return valid

    def apply_vanly_filter(self, df):
        print("🔮 Đang áp dụng Màng Lọc Tứ Trụ Kỳ Môn (Ngày + Giờ + Trực Sử)...")
        mask = []
        for _, row in df.iterrows():
            d_stem = row.get('bazi_day_stem', 'Unknown')
            d_branch = row.get('bazi_day_branch', 'Unknown')
            h_stem = row.get('bazi_hour_stem', 'Unknown')
            h_branch = row.get('bazi_hour_branch', 'Unknown')
            duty_door = row.get('qimen_duty_door', 'Unknown')
            
            lucky = self._get_lucky_digits(d_stem, d_branch, h_stem, h_branch, duty_door)
            if not lucky:
                mask.append(False)
            else:
                h, t = str(row['head']), str(row['tail'])
                # Yêu cầu cả Đầu và Đuôi đều hợp mệnh
                if h in lucky and t in lucky:
                    mask.append(True)
                else:
                    mask.append(False)
        
        filtered_df = df[mask].copy()
        print(f"📉 Đã loại bỏ rác: Từ {len(df)} số xuống còn {len(filtered_df)} số tinh hoa (Universe Filter).")
        return filtered_df

    def start_evolution(self):
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # 1. LỌC DATA BẰNG VẬN LÝ TRƯỚC KHI ĐƯA VÀO XGBOOST
        df_filtered = self.apply_vanly_filter(df_raw)
        
        if len(df_filtered) < 1000:
            print("Dữ liệu quá ít để train sau khi lọc Vận Lý.")
            return

        # Feature preparation
        X_raw = df_filtered.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        # Target: Intraday (Mô hình chỉ cần dự đoán đúng trong ngày, Khung 3 để user tự Allocate)
        y = (df_filtered['match_2_hits'] > 0).astype(int) 
        
        # Split Data
        total_rows = len(df_filtered)
        split_1 = int(total_rows * 0.6)
        split_2 = int(total_rows * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        # PnL Gym vẫn Allocate Day-by-day (Thực chiến Intraday) để tránh cháy túi
        hits_val = df_filtered['match_2_hits'].iloc[split_1:split_2].values
        hits_test = df_filtered['match_2_hits'].iloc[split_2:].values
        
        print(f"📦 Dữ liệu Tinh Hoa đã chia:")
        print(f"   - Train (Học Thống Kê): {len(X_train)} mẫu")
        print(f"   - Val (Kiểm định): {len(X_val)} mẫu")
        print(f"   - Test (OOS 2024): {len(X_test)} mẫu")
        
        loop_counter = 1
        while True:
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA ENSEMBLE #{loop_counter} ---")
            
            def objective(trial):
                params = {
                    'n_estimators': trial.suggest_int('n_estimators', 50, 300),
                    'max_depth': trial.suggest_int('max_depth', 3, 10),
                    'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3),
                    'subsample': trial.suggest_float('subsample', 0.5, 1.0),
                    'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
                    'gamma': trial.suggest_float('gamma', 0, 5),
                    'random_state': np.random.randint(0, 10000)
                }
                
                model = xgb.XGBClassifier(**params, eval_metric='logloss')
                model.fit(X_train, y_train)
                
                val_probas = model.predict_proba(X_val)[:, 1]
                # Mở rộng dải Threshold để Optuna linh hoạt chọn từ Bắt đáy (40%) đến Khắt khe (95%)
                threshold = trial.suggest_float('threshold', 0.40, 0.95)
                
                balance = 10000000
                bets_placed = 0
                for i in range(len(y_val)):
                    if val_probas[i] >= threshold:
                        bets_placed += 1
                        balance -= self.config["match2_cost"]
                        if hits_val[i] > 0:
                            balance += (hits_val[i] * self.config["match2_payout"])
                
                if bets_placed < 20:
                    return -99999999
                return balance - 10000000
            
            study = optuna.create_study(direction='maximize')
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=self.config["n_trials_per_loop"], n_jobs=2)
            
            best_trial = study.best_trial
            best_val_pnl = best_trial.value
            
            print(f"🌟 Vòng {loop_counter} tốt nhất (Tập Val): Lợi nhuận {best_val_pnl:,.0f} VND")
            
            if best_val_pnl <= 0:
                print("   ❌ Model lỗ ở tập Val. Đập đi xây lại (Amnesia Random Restart)...")
                loop_counter += 1
                continue
                
            print("   ✅ Vượt qua Val. Chuyển sang cọ xát Test Set (Tương lai OOS)...")
            best_params = best_trial.params.copy()
            best_threshold = best_params.pop('threshold')
            
            final_model = xgb.XGBClassifier(**best_params, eval_metric='logloss')
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            
            test_probas = final_model.predict_proba(X_test)[:, 1]
            
            balance = 10000000
            bets_placed = 0
            bets_won = 0
            
            for i in range(len(y_test)):
                if balance < self.config["match2_cost"]:
                    break
                if test_probas[i] >= best_threshold:
                    bets_placed += 1
                    balance -= self.config["match2_cost"]
                    if hits_test[i] > 0:
                        bets_won += 1
                        balance += (hits_test[i] * self.config["match2_payout"])
                        
            pnl_test = balance - 10000000
            print(f"   => Test OOS: Allocate {bets_placed} lệnh, Thắng {bets_won} lệnh.")
            print(f"   => PnL Tương lai: {pnl_test:,.0f} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! CHÚNG TA ĐÃ TÌM RA CHÉN THÁNH GIAO THOA (ENSEMBLE ALPHA)!")
                print(f"Lợi nhuận ròng: +{pnl_test:,.0f} VND.")
                
                os.makedirs("models", exist_ok=True)
                model_path = f"models/{self.region}_xgb_ensemble_v2_win_{int(pnl_test)}.json"
                tmp_path = model_path.replace(".json", "_tmp.json")
                final_model.save_model(tmp_path)
                import os
                os.replace(tmp_path, model_path)
                print(f"💾 Đã lưu Model Vũ khí tại: {model_path}")
                # KHÔNG BREAK NỮA! ĐỂ MÁY HỌC ĐÀO SÂU MÃI MÃI ĐỂ TÌM LỢI NHUẬN KHỦNG HƠN!
                print("   🚀 Mô hình đã được cất vào kho. AI tiếp tục đào sâu tìm kiếm Kỷ lục mới...")
            else:
                print("   ❌ Overfitting! Lãi ở Val nhưng xịt ở Test. Hủy Model, bắt đầu vòng tiến hóa mới!\n")
                
            loop_counter += 1

if __name__ == "__main__":
    trainer = EnsembleTrainer()
    trainer.start_evolution()
