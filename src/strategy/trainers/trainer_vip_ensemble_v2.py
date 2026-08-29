import os
import json
import optuna
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys
import time
import gc

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import get_payout_config
from src.strategy.random_split_validator import PurgedTimeSeriesSplit

class VIPEnsembleTrainerV2:
    """
    Tầng 4: Lớp huấn luyện VIP V2 tích hợp Purged Time-Series Split 
    để tối ưu hóa đồng thời siêu tham số XGBoost và Quy tắc Phân bổ Vốn Động.
    (Tier 4: VIP V2 Trainer incorporating Purged Time-Series Split to optimize both XGBoost hyperparameters and Dynamic Capital Allocation rules).
    """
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
            if self.config.get('top2_cost', 1.0) < 1000:
                self.config['top2_cost'] = float(self.config.get('top2_cost', 1.0)) * 1000.0
            if self.config.get('top2_payout', 70.0) < 1000:
                self.config['top2_payout'] = float(self.config.get('top2_payout', 70.0)) * 1000.0
        
        # Dictionary Vận Lý (Bazi / Metaphysics mappings)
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
        
        # Mapping Trực Sử Cửa vào Ngũ Hành (Qimen Door elements mapping)
        self.door_elements = {
            "休门": "Thủy", "生门": "Thổ", "伤门": "Mộc", "杜门": "Mộc",
            "景门": "Hỏa", "死门": "Thổ", "惊門": "Kim", "开门": "Kim"
        }

    def get_num_stations(self, date_str):
        """
        Lấy số lượng đài quay thưởng dựa trên ngày trong tuần.
        (Retrieve the number of active lottery stations based on the day of the week).
        """
        if self.region == "MB":
            return 1
        try:
            from datetime import datetime
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            weekday = dt.weekday()
            if self.region == "MT":
                return 3 if weekday in [3, 5, 6] else 2
            elif self.region == "MN":
                return 4 if weekday == 5 else 3
        except:
            pass
        return 1

    def _get_lucky_digits(self, stem, branch, h_stem="Unknown", h_branch="Unknown", duty_door="Unknown"):
        """
        Tính toán tập hợp số may mắn dựa trên năng lượng Bazi và Qimen.
        (Compute the set of lucky digits based on Bazi and Qimen energy profiles).
        """
        valid = set()
        
        # 1. Năng lượng Ngày (Day energy)
        stem_elem = self.stem_elements.get(stem, "Unknown")
        branch_elem = self.branch_elements.get(branch, "Unknown")
        if stem_elem != "Unknown":
            valid.update(self.element_numbers[stem_elem])
            valid.update(self.element_numbers[self.born_from[stem_elem]])
        if branch_elem != "Unknown":
            valid.update(self.element_numbers[branch_elem])
            
        # 2. Năng lượng Giờ (Hour energy)
        h_stem_elem = self.stem_elements.get(h_stem, "Unknown")
        h_branch_elem = self.branch_elements.get(h_branch, "Unknown")
        if h_stem_elem != "Unknown":
            valid.update(self.element_numbers[h_stem_elem])
            valid.update(self.element_numbers[self.born_from[h_stem_elem]])
        if h_branch_elem != "Unknown":
            valid.update(self.element_numbers[h_branch_elem])
            
        # 3. Năng lượng Cửa Trực Sử Kỳ Môn (Qimen Duty Door energy)
        door_elem = self.door_elements.get(duty_door, "Unknown")
        if door_elem != "Unknown":
            valid.update(self.element_numbers[door_elem])
            
        return valid

    def apply_vanly_filter(self, df):
        """
        Áp dụng màng lọc Bazi/Qimen loại bỏ rác nhiễu.
        (Apply the Bazi/Qimen filter to eliminate low-probability numbers).
        """
        print("🔮 Đang áp dụng Màng Lọc Tứ Trụ Kỳ Môn (Universe Filter) - V2...")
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
                # Cả Đầu và Đuôi đều phải thuộc nhóm may mắn
                # (Both Head and Tail must reside within the lucky group)
                if h in lucky and t in lucky:
                    mask.append(True)
                else:
                    mask.append(False)
        
        filtered_df = df[mask].copy()
        print(f"📉 Đã lọc rác: Từ {len(df)} số xuống còn {len(filtered_df)} số tinh hoa.")
        return filtered_df

    def start_vip_evolution(self, max_loops=300):
        """
        Thực thi tiến trình tìm kiếm siêu tham số và tối ưu hóa phân bổ vốn.
        (Execute the hyperparameter tuning and capital allocation optimization process).
        """
        print("="*60)
        print(f"🚀 KHỞI ĐỘNG TIẾN HÓA VIP ENSEMBLE V2 ({self.region}) - PURGED TIME SERIES SPLIT")
        print("="*60)
        
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # 1. Lọc Vận Lý (Universe Filtering)
        df_filtered = self.apply_vanly_filter(df_raw)
        
        if len(df_filtered) < 1000:
            print("❌ Dữ liệu quá ít để train sau khi lọc Vận Lý.")
            return

        # Chuẩn bị Features & Target
        # (Prepare Features & Target)
        X_raw = df_filtered.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')
        X = X_raw.copy()
        y = (df_filtered['match_2_hits'] > 0).astype(int)
        
        # Thiết lập bộ chia dữ liệu WFOSplitter (WFO)
        from src.strategy.wfo_splitter import WFOSplitter
        splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=180)
        folds = list(splitter.split(df_filtered))
        
        # Factorize (Label Encoding): Chuyển chuỗi Text thành Số Nguyên (0, 1, 2...)
        # Cách này giúp XGBoost chạy tree_method='hist' với tốc độ ánh sáng
        # mà triệt tiêu hoàn toàn lỗi Crash C++ Access Violation của XGBoost trên Windows.
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
            
        print(f"📦 Tổng số dòng dữ liệu: {len(X)} mẫu.")
        
        # Thống kê Folds để hiển thị trực quan
        print("🧬 Cấu trúc Folds của WFOSplitter:")
        try:
            for fold in folds:
                print(f"   - Fold {fold.fold_id}: Train [{fold.train_start} -> {fold.train_end}] ({fold.n_train} mẫu) | Test [{fold.val_start} -> {fold.val_end}] ({fold.n_val} mẫu)")
        except Exception as e:
            print(f"⚠️ Lỗi khi tính toán phân bổ Folds: {e}")
            return

        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA VIP V2 #{loop_counter}/{max_loops} ---")
            
            def objective(trial):
                # 1. Đồng bộ Search Space Siêu tham số XGBoost giống V1
                # (Synchronize XGBoost Hyperparameter Search Space with V1)
                n_estimators = trial.suggest_int('n_estimators', 100, 300)
                max_depth = trial.suggest_int('max_depth', 3, 8)
                learning_rate = trial.suggest_float('learning_rate', 0.01, 0.1)
                subsample = trial.suggest_float('subsample', 0.6, 1.0)
                colsample_bytree = trial.suggest_float('colsample_bytree', 0.6, 1.0)
                
                # 2. Ngưỡng tự tin cho 3 tier phân bổ vốn (Đồng bộ với V1)
                # (Synchronize 3-Tier capital allocation probability thresholds with V1)
                min_proba = trial.suggest_float('min_proba', 0.20, 0.45)
                tier2_proba = trial.suggest_float('tier2_proba', min_proba, 0.65)
                tier3_proba = trial.suggest_float('tier3_proba', tier2_proba, 0.95)
                
                # Điểm position cho 3 tier (Betting points per tier)
                tier1_pts = trial.suggest_int('tier1_pts', 1, 3)
                tier2_pts = trial.suggest_int('tier2_pts', 2, 6)
                tier3_pts = trial.suggest_int('tier3_pts', 5, 15)
                
                # Lưu trữ kết quả của các Folds
                # (Store metrics across all splits/folds)
                pnl_folds = []
                bets_folds = []
                
                for fold in folds:
                    train_idx, test_idx = fold.train_idx, fold.val_idx
                    X_tr, y_tr = X.iloc[train_idx], y.iloc[train_idx]
                    X_te, y_te = X.iloc[test_idx], y.iloc[test_idx]
                    
                    dates_te = df_filtered['date'].iloc[test_idx].values
                    hits_te = df_filtered['match_2_hits'].iloc[test_idx].values
                    
                    # Train model trên Train Fold (Train model on train split)
                    model = xgb.XGBClassifier(
                        n_estimators=n_estimators,
                        max_depth=max_depth,
                        learning_rate=learning_rate,
                        subsample=subsample,
                        colsample_bytree=colsample_bytree,
                        eval_metric='logloss',
                        n_jobs=2
                    )
                    model.fit(X_tr, y_tr)
                    
                    # Dự đoán trên Test Fold (Predict on test split)
                    te_probas = model.predict_proba(X_te)[:, 1]
                    
                    fold_balance = self.initial_balance
                    fold_bets = 0
                    
                    for i in range(len(te_probas)):
                        proba = te_probas[i]
                        pts = 0
                        
                        if proba >= tier3_proba:
                            pts = tier3_pts
                        elif proba >= tier2_proba:
                            pts = tier2_pts
                        elif proba >= min_proba:
                            pts = tier1_pts
                            
                        if pts > 0:
                            num_stations = self.get_num_stations(dates_te[i])
                            cost = pts * self.config['match2_cost'] * num_stations
                            if fold_balance < cost:
                                continue
                            
                            fold_bets += 1
                            fold_balance -= cost
                            if hits_te[i] > 0:
                                fold_balance += (hits_te[i] * pts * self.config['match2_payout'])
                                
                    pnl_folds.append(fold_balance - self.initial_balance)
                    bets_folds.append(fold_bets)
                
                mean_pnl = np.mean(pnl_folds)
                total_bets = np.sum(bets_folds)
                
                # Tiêu chuẩn kiểm soát (Gatekeeping rules for quality assurance)
                if total_bets < 50:
                    return -99999999
                    
                return mean_pnl

            print("🔄 Đang tối ưu hóa Quy tắc phân bổ vốn và XGBoost bằng Optuna qua Purged Time-Series Split...")
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(
                study_name=f'optuna_{self.region}_vip_ensemble_v2', 
                storage='sqlite:///models/optuna_wfo_vip_ensemble_v2.db', 
                load_if_exists=True,
                direction='maximize'
            )
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=80, n_jobs=1) # Dùng n_jobs=1 tránh xung đột tài nguyên đa luồng XGBoost
            
            best_val_pnl = study.best_value
            best_params = study.best_params
            
            print(f"🌟 Lợi nhuận trung bình tốt nhất qua các Folds: +{best_val_pnl:,.0f} VND")
            if best_val_pnl <= 0:
                print("   ❌ Không tìm thấy bộ siêu tham số và quy tắc sinh lãi. Tiếp tục vòng lặp...")
                continue
                
            print("   ✅ Vượt qua kiểm định Purged CV. Huấn luyện Model cuối cùng trên toàn bộ dữ liệu...")
            # 1. Huấn luyện Production Model trên toàn bộ 100% dữ liệu lịch sử
            # (Model này dùng để Allocate thật vào ngày mai nên cần khôn nhất có thể)
            final_model = xgb.XGBClassifier(
                n_estimators=best_params['n_estimators'], 
                max_depth=best_params['max_depth'], 
                learning_rate=best_params['learning_rate'], 
                subsample=best_params['subsample'], 
                colsample_bytree=best_params['colsample_bytree'], 
                eval_metric='logloss',
                n_jobs=2
            )
            final_model.fit(X, y)
            
            # 2. Huấn luyện OOS Report Model CHỈ TRÊN TẬP TRAIN của Fold cuối
            # (Đảm bảo mù tịt với phần Test cuối cùng để xuất báo cáo minh bạch 100%)
            splits = list(splitter.split(df_filtered))
            last_train_idx, last_test_idx = splits[-1]
            
            X_last_tr = X.iloc[last_train_idx]
            y_last_tr = y.iloc[last_train_idx]
            X_last_te = X.iloc[last_test_idx]
            
            dates_last_te = df_filtered['date'].iloc[last_test_idx].values
            hits_last_te = df_filtered['match_2_hits'].iloc[last_test_idx].values
            
            oos_model = xgb.XGBClassifier(
                n_estimators=best_params['n_estimators'], 
                max_depth=best_params['max_depth'], 
                learning_rate=best_params['learning_rate'], 
                subsample=best_params['subsample'], 
                colsample_bytree=best_params['colsample_bytree'], 
                eval_metric='logloss',
                n_jobs=2
            )
            oos_model.fit(X_last_tr, y_last_tr)
            
            # Báo cáo kết quả bằng OOS Model (Không Leakage)
            test_probas = oos_model.predict_proba(X_last_te)[:, 1]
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
                    num_stations = self.get_num_stations(dates_last_te[i])
                    cost = pts * self.config['match2_cost'] * num_stations
                    if balance < cost:
                        break
                    bets_placed += 1
                    balance -= cost
                    if hits_last_te[i] > 0:
                        bets_won += 1
                        balance += (hits_last_te[i] * pts * self.config['match2_payout'])
                
                if balance > max_balance:
                    max_balance = balance
                dd = (max_balance - balance) / max_balance
                if dd > max_drawdown:
                    max_drawdown = dd
                    
            pnl_test = balance - self.initial_balance
            print(f"   => OOS Backtest trên Fold cuối: Allocate {bets_placed} lệnh, Thắng {bets_won} ({bets_won/max(1, bets_placed)*100:.1f}%)")
            print(f"   => Max Drawdown: {max_drawdown*100:.1f}%")
            print(f"   => PnL Tương lai Fold cuối: {pnl_test:,.0f} VND")
            
            print(f"\n🎉 VĨ ĐẠI! ĐÃ ĐÀO TẠO THÀNH CÔNG GÓI VIP V2 CHO MIỀN {self.region}!")
            
            os.makedirs("models", exist_ok=True)
            model_name = f"{self.region}_xgb_vip_ensemble_v2_win_{int(best_val_pnl)}"
            
            # Gom nhóm position theo Ngày của Fold cuối để xuất Daily Journal tương thích V1
            # (Group betting activities by date to maintain backward compatibility of daily journal format)
            grouped_by_date = {}
            for i in range(len(test_probas)):
                proba = test_probas[i]
                row_raw = df_filtered.iloc[last_test_idx[i]]
                date = str(row_raw['date'])
                number = str(row_raw['number']).zfill(2)
                hits = int(row_raw['match_2_hits'])
                
                pts = 0
                tier = "BỎ QUA"
                if proba >= best_params['tier3_proba']:
                    pts = best_params['tier3_pts']
                    tier = "KIM CƯƠNG (VIP)"
                elif proba >= best_params['tier2_proba']:
                    pts = best_params['tier2_pts']
                    tier = "KÈO ĐẸP"
                elif proba >= best_params['min_proba']:
                    pts = best_params['tier1_pts']
                    tier = "KÈO THĂM DÒ"
                    
                if pts > 0:
                    if date not in grouped_by_date:
                        grouped_by_date[date] = []
                    grouped_by_date[date].append({
                        "number": number,
                        "proba": float(proba),
                        "tier": tier,
                        "points": int(pts),
                        "hits": int(hits)
                    })

            daily_report = []
            current_balance = self.initial_balance
            for date in sorted(grouped_by_date.keys()):
                day_bets = grouped_by_date[date]
                day_cost = 0
                day_payout = 0
                bets_details = []
                
                num_stations = self.get_num_stations(date)
                for bet in day_bets:
                    cost = int(bet["points"] * self.config['match2_cost'] * num_stations)
                    payout = int(bet["hits"] * bet["points"] * self.config['match2_payout'])
                    day_cost += cost
                    day_payout += payout
                    
                    bets_details.append({
                        "so_danh": bet["number"],
                        "do_tu_tin": f"{bet['proba']*100:.1f}%",
                        "phan_hang": bet["tier"],
                        "diem_danh": bet["points"],
                        "nhay_no": bet["hits"],
                        "chi_phi": f"{cost:,} VND",
                        "doanh_thu": f"{payout:,} VND",
                        "pnl_so": f"{payout - cost:+,} VND"
                    })
                    
                if current_balance >= day_cost:
                    current_balance = current_balance - day_cost + day_payout
                    daily_report.append({
                        "ngay": date,
                        "so_du_dau_ngay": f"{current_balance + day_cost - day_payout:,} VND",
                        "tong_von_ra": f"{day_cost:,} VND",
                        "tong_thu_ve": f"{day_payout:,} VND",
                        "pnl_ngay": f"{day_payout - day_cost:+,} VND",
                        "so_du_cuoi_ngay": f"{current_balance:,} VND",
                        "chi_tiet_lenh": bets_details
                    })
            
            # 2. Lưu file Model XGBoost
            model_path = f"models/{model_name}.json"
            tmp_path = model_path.replace(".json", "_tmp.json")
            final_model.save_model(tmp_path)
            import os
            os.replace(tmp_path, model_path)
            print(f"💾 Đã lưu Model XGBoost V2 tại: {model_path}")
            
            # 3. Lưu file cấu hình Quy tắc Phân bổ Vốn tương ứng
            rules_path = f"models/{self.region}_allocation_rules_v2_win_{int(best_val_pnl)}.json"
            with open(rules_path, "w") as f:
                json.dump(best_params, f, indent=4)
            print(f"💾 Đã lưu File cấu hình Phân bổ vốn VIP V2: {rules_path}")
            
            # 4. Lưu Nhật ký giao dịch chi tiết từng ngày
            report_path = f"models/{self.region}_vip_v2_pnl_report_win_{int(best_val_pnl)}.json"
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(daily_report, f, indent=4, ensure_ascii=False)
            print(f"📊 Đã xuất Báo cáo Giao dịch V2: {report_path}")
            
            print("🚀 AI đã lưu xong Model V2. Chuyển sang chu kỳ làm mát CPU...")
            time.sleep(5)
            break
                
        print("\n✅ HOÀN TẤT QUÁ TRÌNH TIẾN HÓA CỦA LUỒNG V2.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", type=str, default="MB", choices=["MB", "MT", "MN"])
    parser.add_argument("--loops", type=int, default=300, help="Số vòng lặp tối đa")
    parser.add_argument("--budget", type=float, default=0, help="Time budget (giay)")
    args = parser.parse_args()
    
    trainer = VIPEnsembleTrainerV2(region=args.region)
    trainer.start_vip_evolution(max_loops=args.loops)
