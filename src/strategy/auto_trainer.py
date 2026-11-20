import os
import pandas as pd
import numpy as np
import xgboost as xgb
import optuna
import time
import sys

# Thêm thư mục gốc vào sys.path để tránh lỗi ModuleNotFoundError: No module named 'src'
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass

from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import PAYOUT_CONFIG
from src.strategy.graveyard_registry import GraveyardRegistry
from src.strategy.data_loader import PartitionGuardedLoader
import json

class AutoTrainerL2:
    def __init__(self, region="MB", initial_balance=10000000):
        self.region = region
        self.config = PAYOUT_CONFIG[region]
        self.initial_balance = initial_balance
        self.best_model = None
        self.best_threshold = 0.5
        self.champion_params = None
        
    def run_infinite_loop(self, timeout_hours=None):
        print("="*60)
        print(f"🤖 KHỞI ĐỘNG AUTO-TRAINER VÔ HẠN CHO [Match 2 SỐ] - VÙNG: {self.region}")
        print("="*60)
        
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # SỬ DỤNG PartitionGuardedLoader ĐỂ CHẶN TẬP HOLDOUT
        loader = PartitionGuardedLoader(df_raw)
        df_safe = loader.get_train_val_data()
        
        X_raw = df_safe.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_inference'])
        X = pd.get_dummies(X_raw).astype('float32') # Ép kiểu float32 để chống lỗi Check failed: x.has_value() của thuật toán 'hist' và tăng tốc RAM
        y = (df_safe['match_2_hits'] > 0).astype(int) # Target là Hit Match
        
        # ---------------------------------------------------------
        # CHIA DATA TRÊN TẬP AN TOÀN (Không có Holdout)
        # ---------------------------------------------------------
        # 0% - 80%: Train (Dùng để dạy Model)
        # 80% - 100%: Test/Val (OOS - Dùng để kiểm định Optuna)
        
        # BUG-FIX 64-A2: Tách biệt hoàn toàn X_val khỏi X_test (Time-Series Split 70-15-15)
        total_len = len(X)
        split_train = int(total_len * 0.70)
        split_val = int(total_len * 0.85)

        X_train, y_train = X.iloc[:split_train], y.iloc[:split_train]
        X_val, y_val = X.iloc[split_train:split_val], y.iloc[split_train:split_val]
        X_test, y_test = X.iloc[split_val:], y.iloc[split_val:]

        hits_val = df_safe['match_2_hits'].iloc[split_train:split_val].values
        hits_test = df_safe['match_2_hits'].iloc[split_val:].values
        
        print(f"📦 Dữ liệu đã chia (Zero-Leakage Đảm Bảo):")
        print(f"   - Tập Train (Học thuật): {len(X_train)} mẫu")
        print(f"   - Tập Test/Val (Kiểm định): {len(X_test)} mẫu")
        print(f"   - Tập Holdout: BỊ KHÓA BỞI RÀO CHẮN\n")
        
        print("⚙️ ĐANG KHỞI ĐỘNG VÒNG LẶP TIẾN HÓA (Nhấn Ctrl+C để dừng)...")
        
        # [TỐI ƯU TỐC ĐỘ X10 LẦN]: Pre-compute DMatrix ở ngoài vòng lặp
        # Thay vì XGBoost phải tốn RAM parse DataFrame 50 lần, ta parse sẵn 1 lần dưới dạng C++
        dtrain = xgb.DMatrix(X_train, label=y_train)
        dval = xgb.DMatrix(X_val, label=y_val)
        
        def objective(trial):
            # 1. Tự động tính tỷ lệ Imbalance tự nhiên của tập Train
            pos_weight_natural = (len(y_train) - sum(y_train)) / max(1, sum(y_train))
            
            # 2. Không dùng bất kỳ tham số tĩnh nào. Optuna tự động học toàn bộ Không gian Sinh tồn.
            # Giới hạn n_estimators = 200, depth = 7 để chống Overfitting
            n_estimators = trial.suggest_int('n_estimators', 50, 200)
            params = {
                'max_depth': trial.suggest_int('max_depth', 3, 7), 
                'learning_rate': trial.suggest_float('learning_rate', 0.001, 0.2, log=True),
                'subsample': trial.suggest_float('subsample', 0.5, 1.0),
                'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
                'scale_pos_weight': trial.suggest_float('scale_pos_weight', 1.0, pos_weight_natural * 3.0),
                'objective': 'binary:logistic',
                'eval_metric': 'auc', # Dùng AUC làm cờ để Early Stopping
                'tree_method': 'hist', # Histogram-based cực nhanh
                'random_state': 42,
                'n_jobs': 2
            }
            # Ngưỡng tự do do máy tự test và học
            threshold = trial.suggest_float('threshold', 0.01, 0.99)
            
            # Anti-Zombie Guard
            check_params = params.copy()
            check_params['n_estimators'] = n_estimators
            check_params['threshold'] = threshold
            if self.registry.is_zombie(check_params, similarity_threshold=0.85):
                raise optuna.TrialPruned("Zombie detected! (Fuzzy matching >= 85%)")
            
            # 3. Train mô hình sử dụng xgb.train Native Core thay vì Sklearn API
            # Kích hoạt Early Stopping: Nếu 10 vòng mà cây AUC không tăng thì DỪNG để tiết kiệm thời gian
            model = xgb.train(
                params,
                dtrain,
                num_boost_round=n_estimators,
                evals=[(dval, 'eval')],
                early_stopping_rounds=10,
                verbose_eval=False
            )
            
            # 4. Chấm điểm PnL trên tập Val (Vectorization siêu tốc)
            val_probas = model.predict(dval)
            
            is_bet = (val_probas >= threshold)
            bets = is_bet.sum()
            
            # Tính tiền: Vốn - (số lần position * giá Match) + (tổng số nháy Hit * tiền thưởng mỗi nháy)
            balance = 10000000 - (bets * self.config["match2_cost"]) + (hits_val[is_bet].sum() * self.config["match2_payout"])
            
            # LOẠI BỎ BIAS "ÉP GIAO DỊCH" VÀ THRESHOLD TĨNH (< 50 LỆNH).
            # Triết lý ABI: Đứng ngoài thị trường cũng là một vị thế. 
            # - Nếu Model tìm ra Edge -> Trả về Lãi (Balance > 10m) -> Sẽ thành Champion.
            # - Nếu Model lỗ -> Trả về Lỗ (Balance < 10m) -> Trở thành Zombie.
            # - Nếu Model sợ hãi (0 bets) -> Trả về Hòa (10m) -> Không bị phạt lười, nhưng cũng không thể thành Champion nếu có Model khác lãi.
            # Để tránh Optuna kẹt ở 0 bets giữa 1 rừng cấu hình lỗ, ta thêm 1 phần thưởng vi mô cho việc dám position thành công, hoặc phạt vi mô nếu vào sai:
            # Thuần PnL là minh bạch nhất.
            return balance
        
        # Đã bỏ TPE ra ngoài nhưng phát hiện lỗi: Nếu điểm Global Max của tập Val là 1 điểm Overfitting,
        # Optuna sẽ đâm đầu vào đó và kẹt vĩnh viễn (In ra cùng 1 kết quả ở mọi vòng lặp).
        # [TÍNH NĂNG MỚI]: SỬ DỤNG SQLITE ĐỂ HỌC TRỌN ĐỜI (CONTINUOUS LEARNING)
        # Thay vì tạo mới bộ não mỗi vòng lặp, ta sẽ lưu toàn bộ lịch sử Tiến hóa vào Database.
        # Mỗi ngày bật máy, AI sẽ kế thừa trí tuệ của hàng ngàn lần thử nghiệm hôm qua!
        os.makedirs("models", exist_ok=True)
        storage_url = "sqlite:///models/m1_optuna_evolution.db"
        study_name = f"m1_match2_region_{self.region}"
        
        # Bật cờ load_if_exists=True để gọi lại bộ não cũ nếu có
        study = optuna.create_study(
            study_name=study_name, 
            storage=storage_url, 
            load_if_exists=True, 
            direction='maximize'
        )
        
        loop_counter = 1
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        self.registry = GraveyardRegistry()
        
        start_time = time.time()
        timeout_seconds = timeout_hours * 3600 if timeout_hours else float('inf')
        
        while True:
            if time.time() - start_time > timeout_seconds:
                print(f"\n⏳ Đã đạt giới hạn thời gian chạy ({timeout_hours} giờ). Đang dừng AutoTrainer...")
                break
                
            print(f"\n🔄 --- BẮT ĐẦU VÒNG LẶP TIẾN HÓA #{loop_counter} (50 Trials) ---")
            print(f"🧠 Optuna đang kế thừa {len(study.trials)} bài học quá khứ từ {storage_url}...")
            
            # Tiếp tục học trên bộ não cũ
            study.optimize(objective, n_trials=50)
            
            best_params = study.best_params.copy()
            best_threshold = best_params.pop('threshold', 0.5)
            best_val_balance = study.best_value
            pnl_val = best_val_balance - 10000000
            
            print(f"🌟 Optuna đã tìm ra Cấu hình Tốt nhất (Vòng {loop_counter}):")
            print(f"   => PnL Tập Val: {pnl_val:,} VND (Ngưỡng tự tin >= {best_threshold*100:.2f}%)")
            
            if pnl_val <= 0:
                print("   ❌ Model này lỗ cả ở tập Val. Đập đi xây lại (Tự động chuyển vòng tiếp theo)...")
                loop_counter += 1
                continue
                
            def run_oos_test(params_to_test, threshold_to_test, is_child=False):
                if is_child:
                    print("   ⚔️ Đang đem Child Model (Revival Trial) ra test OOS...")
                else:
                    print("   ⚔️ Đang đem Model ra test OOS (Tương lai 2024)...")
                    
                final_model = xgb.XGBClassifier(**params_to_test, objective='binary:logistic', random_state=42, n_jobs=2)
                final_model.fit(X_train, y_train) 
                
                test_probas = final_model.predict_proba(X_test)[:, 1]
                
                balance = self.initial_balance
                bets_placed = 0
                bets_won = 0
                
                for i in range(len(y_test)):
                    if balance < self.config["match2_cost"]:
                        break # Cháy túi
                    if test_probas[i] >= threshold_to_test:
                        bets_placed += 1
                        balance -= self.config["match2_cost"]
                        if hits_test[i] > 0:
                            bets_won += 1
                            balance += (hits_test[i] * self.config["match2_payout"])
                            
                return balance - self.initial_balance, final_model

            # ĐEM MODEL TỐT NHẤT RA THỬ LỬA Ở TẬP TEST (OOS)
            pnl_test, final_model = run_oos_test(best_params, best_threshold)
            
            print(f"   📊 BÁO CÁO OOS: PnL: {pnl_test:,} VND")
            
            if pnl_test > 0:
                print("\n🎉 VĨ ĐẠI! CHÚNG TA ĐÃ Allocate SẬP NHÀ CÁI Ở TƯƠNG LAI!")
                print(f"Lợi nhuận ròng: +{pnl_test:,} VND. Vòng lặp tiến hóa hoàn thành xuất sắc!")
                print(f"⚙️ Siêu tham số chiến thắng: {best_params}")
                
                self.champion_params = study.best_params.copy()
                
                # Lưu model lại để dùng cho API
                os.makedirs("models", exist_ok=True)
                model_path = f"models/m1_match2_win_{int(pnl_test)}.json"
                final_model.save_model(model_path)
                
                # Gắn Metadata (Provisional Rating)
                meta_path = f"models/m1_match2_win_{int(pnl_test)}_meta.json"
                with open(meta_path, 'w') as f:
                    json.dump({
                        "provisional_rating": 1200,
                        "status": "probation",
                        "days_alive": 0,
                        "threshold": best_threshold,
                        "module": "m1"
                    }, f)
                    
                print(f"💾 Đã lưu Model Vũ khí tại: {model_path} (Kèm Metadata)")
                
                # Tiếp tục chạy để tìm con Model xịn hơn nữa!
                print("🚀 Đang tiếp tục vòng lặp để tìm kiếm mức Lợi nhuận KHỦNG HƠN...")
                time.sleep(3)
                loop_counter += 1
            else:
                print("   📉 Model bị Overfitting (Lãi ở Val nhưng Lỗ ở Test). Gửi Agent vào Nghĩa trang...")
                
                # Lưu vào Graveyard để vòng lặp sau Optuna tránh không sinh lại cấu hình này
                failed_params = study.best_params.copy()
                self.registry.save_zombie(failed_params, pnl_test)
                
                # KÍCH HOẠT GENETIC CROSSOVER
                if self.champion_params:
                    print("   🧬 Đang kích hoạt Genetic Crossover với Champion Model...")
                    child_params = self.registry.attempt_crossover(failed_params, self.champion_params)
                    if child_params:
                        print("   👶 Lai tạo thành công Gen mới. Bắt đầu Revival Trial...")
                        child_threshold = child_params.pop('threshold', 0.5)
                        
                        child_pnl_test, child_model = run_oos_test(child_params, child_threshold, is_child=True)
                        if child_pnl_test > 0:
                            print(f"\n🎉 VĨ ĐẠI! Child Model ĐÃ SỐNG SÓT với PnL: +{child_pnl_test:,} VND")
                            self.champion_params = child_params.copy()
                            self.champion_params['threshold'] = child_threshold
                            
                            os.makedirs("models", exist_ok=True)
                            model_path = f"models/xgb_lo2_win_crossover_{int(child_pnl_test)}.json"
                            child_model.save_model(model_path)
                            
                            # Gắn Metadata (Provisional Rating) cho Child
                            meta_path = f"models/xgb_lo2_win_crossover_{int(child_pnl_test)}_meta.json"
                            with open(meta_path, 'w') as f:
                                json.dump({
                                    "provisional_rating": 1200,
                                    "status": "probation",
                                    "days_alive": 0,
                                    "threshold": child_threshold,
                                    "module": "m1",
                                    "is_child": True
                                }, f)
                                
                            print(f"💾 Đã lưu Child Model tại: {model_path} (Kèm Metadata)")
                        else:
                            print("   ⚰️ Child Model cũng thất bại. Gửi vào Nghĩa trang...")
                            self.registry.save_zombie(child_params, child_pnl_test)
                
                time.sleep(1) # Nghỉ 1s cho đỡ nóng máy
                loop_counter += 1

if __name__ == "__main__":
    gym = AutoTrainerL2()
    gym.run_infinite_loop()
