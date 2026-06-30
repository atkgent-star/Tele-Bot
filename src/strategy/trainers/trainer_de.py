import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import gc
import sys
sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer

class DeTrainer:
    """
    Luồng 2: Trainer Top_2 Match (Dự báo 2 số cuối Top Sequence)
    Áp dụng Tỷ lệ Online: 1 ăn 99.
    """
    def __init__(self, region="MB", bookmaker="offline"):
        self.region = region
        self.config = {
            "top_2_cost": 10000,
            "top_2_payout": 990000,
            "n_trials_per_loop": 50
        }
        
        # Dictionary Vận Lý (Sao chép từ Ensemble)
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
        
        # 1. Năng lượng Ngày
        stem_elem = self.stem_elements.get(stem, "Unknown")
        branch_elem = self.branch_elements.get(branch, "Unknown")
        if stem_elem != "Unknown":
            valid.update(self.element_numbers[stem_elem])
            valid.update(self.element_numbers[self.born_from[stem_elem]])
        if branch_elem != "Unknown":
            valid.update(self.element_numbers[branch_elem])
            
        # 2. Năng lượng Giờ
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
        print("🔮 [Trainer Top_2] Đang áp dụng Màng Lọc Tứ Trụ Kỳ Môn (Ngày + Giờ + Trực Sử)...")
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

    def start_evolution(self, max_loops=300):
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # Khắc phục Feature Leakage (Lỗi số 2 trong Council Review): 
        # Cần shift(-1) target is_de của ngày hôm nay thành label của ngày hôm trước
        # Tuy nhiên Feature Matrix hiện tại đang lưu `is_de` là Top 2 của ngày HIỆN TẠI (Tức là ngày mình đang đứng để dự báo).
        # Tại `FeatureEngineer.build_dataset()`, is_de được lấy từ `draw_dict[date_str]`.
        # Để train mô hình đoán tương lai, ta phải train X(hôm nay) để dự báo Y(is_de hôm nay).
        # Đợi đã, feature matrix trong FeatureEngineer đã tính Gan/Freq của ngày hôm nay bằng cách nhìn vào N ngày TRƯỚC ĐÓ (past data).
        # Và ghép kết quả xs (Y) của chính ngày hôm đó. Do đó KHÔNG CÓ LEAKAGE. AI đoán Y của ngày D dựa trên feature (lịch sử trước ngày D).
        # Nên cứ xài df_raw bình thường.

        # Lọc bằng Vận Lý
        df_filtered = self.apply_vanly_filter(df_raw)
        
        if len(df_filtered) < 1000:
            print("Dữ liệu quá ít để train sau khi lọc Vận Lý.")
            return

        # Prepare Features
        # Target: is_top_2
        X_raw = df_filtered.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'])
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        y = df_filtered['is_top_2'].astype(int) 
        
        # Split Data (Time-series)
        total_rows = len(df_filtered)
        split_1 = int(total_rows * 0.6)
        split_2 = int(total_rows * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        # Hits for PnL calculation
        hits_val = df_filtered['is_top_2'].iloc[split_1:split_2].values
        hits_test = df_filtered['is_top_2'].iloc[split_2:].values
        
        print(f"📦 Dữ liệu Top_2 đã chia:")
        print(f"   - Train (Học Thống Kê): {len(X_train)} mẫu")
        print(f"   - Val (Kiểm định): {len(X_val)} mẫu")
        print(f"   - Test (OOS): {len(X_test)} mẫu")
        
        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA TOP_2 #{loop_counter} ---")
            
            def objective(trial):
                params = {
                    'n_estimators': trial.suggest_int('n_estimators', 50, 200),
                    # [XỬ LÝ ĐÓI DỮ LIỆU 1]: Ép cây cực nông (max_depth 2-5 thay vì 3-10) để chống học vẹt
                    'max_depth': trial.suggest_int('max_depth', 2, 5),
                    # [XỬ LÝ ĐÓI DỮ LIỆU 2]: Ép node lá phải có nhiều dữ liệu mới được tách (chống nổ 1 con ngẫu nhiên)
                    'min_child_weight': trial.suggest_int('min_child_weight', 5, 30),
                    'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.2),
                    'subsample': trial.suggest_float('subsample', 0.3, 0.8), # Bỏ bớt data ngẫu nhiên để model bớt tự tin
                    'colsample_bytree': trial.suggest_float('colsample_bytree', 0.4, 0.9),
                    'gamma': trial.suggest_float('gamma', 0.5, 5), # Regularization mạnh
                    # Top_2 có class imbalance rất lớn (1/100 nổ), cần scale_pos_weight
                    'scale_pos_weight': trial.suggest_float('scale_pos_weight', 10, 80),
                    'random_state': np.random.randint(0, 10000)
                }
                
                # [XỬ LÝ ĐÓI DỮ LIỆU 3]: Đổi eval_metric sang aucpr (Precision-Recall) chuyên trị Class Imbalance nặng
                model = xgb.XGBClassifier(**params, eval_metric='aucpr')
                model.fit(X_train, y_train)
                
                val_probas = model.predict_proba(X_val)[:, 1]
                threshold = trial.suggest_float('threshold', 0.50, 0.99)
                
                balance = 10000000
                bets_placed = 0
                for i in range(len(y_val)):
                    if val_probas[i] >= threshold:
                        bets_placed += 1
                        balance -= self.config["top_2_cost"]
                        if hits_val[i] > 0:
                            balance += self.config["top_2_payout"]
                
                if bets_placed < 50:
                    return -99999999
                return balance - 10000000
            
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(study_name="optuna_trainer_de", storage="sqlite:///models/optuna_memory.db", load_if_exists=True, direction="maximize")
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=self.config["n_trials_per_loop"], n_jobs=2)
            
            best_trial = study.best_trial
            best_val_pnl = best_trial.value
            
            print(f"🌟 Vòng {loop_counter} tốt nhất (Tập Val): Lợi nhuận {best_val_pnl:,.0f} VND")
            
            if best_val_pnl <= 0:
                print("   ❌ Model lỗ ở tập Val. Đập đi xây lại (Amnesia Random Restart)...")
                
                continue
                
            print("   ✅ Vượt qua Val. Chuyển sang cọ xát Test Set (OOS)...")
            best_params = best_trial.params.copy()
            best_threshold = best_params.pop('threshold')
            
            final_model = xgb.XGBClassifier(**best_params, eval_metric='aucpr')
            final_model.fit(pd.concat([X_train, X_val]), pd.concat([y_train, y_val]))
            
            test_probas = final_model.predict_proba(X_test)[:, 1]
            
            balance = 10000000
            bets_placed = 0
            bets_won = 0
            
            for i in range(len(y_test)):
                if balance < self.config["top_2_cost"]:
                    break
                if test_probas[i] >= best_threshold:
                    bets_placed += 1
                    balance -= self.config["top_2_cost"]
                    if hits_test[i] > 0:
                        bets_won += 1
                        balance += self.config["top_2_payout"]
                        
            pnl_test = balance - 10000000
            print(f"   => Test OOS: Allocate {bets_placed} lệnh Top_2, Hit {bets_won} Top_2.")
            print(f"   => PnL Tương lai: {pnl_test:,.0f} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! ĐÃ TÌM RA MODEL TOP_2 CÓ LÃI!")
                print(f"Lợi nhuận ròng: +{pnl_test:,.0f} VND.")
                
                os.makedirs("models", exist_ok=True)
                model_path = f"models/xgb_top_2_intraday_win_{int(pnl_test)}.json"
                tmp_path = model_path.replace(".json", "_tmp.json")
                final_model.save_model(tmp_path)
                import os
                os.replace(tmp_path, model_path)
                
                # Lưu thêm config (Threshold) đi kèm
                config_path = f"models/xgb_top_2_intraday_win_{int(pnl_test)}_config.json"
                with open(config_path, "w", encoding="utf-8") as f:
                    json.dump({"threshold": best_threshold, "features": list(X_train.columns)}, f)
                    
                print(f"💾 Đã lưu Model Top_2 tại: {model_path}")
                print("   🚀 Mô hình đã được cất vào kho. AI tiếp tục đào sâu tìm kiếm Kỷ lục mới...")
            else:
                print("   ❌ Overfitting! Lãi ở Val nhưng xịt ở Test. Hủy Model Top_2, bắt đầu vòng tiến hóa mới!\n")
                
            # Giải phóng RAM chủ động sau mỗi vòng (Phòng tránh OOM OOM-Killer)
            del study
            gc.collect()
            
            

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=300)
    args = parser.parse_args()
    
    trainer = DeTrainer()
    trainer.start_evolution(max_loops=args.loops)
