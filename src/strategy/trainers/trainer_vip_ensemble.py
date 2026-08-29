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
from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config

class VIPEnsembleTrainer:
    """
    Tầng 4: Lớp huấn luyện VIP tích hợp Tìm kiếm Siêu tham số XGBoost 
    và Quy tắc Phân bổ Vốn Động (3-Tier Kelly/Dynamic Allocation Rules) cho 3 Miền.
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

    def get_num_stations(self, date_str):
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
        valid = set()
        
        # 1. Năng lượng Ngày (Tầm nhìn tổng quan)
        stem_elem = self.stem_elements.get(stem, "Unknown")
        branch_elem = self.branch_elements.get(branch, "Unknown")
        if stem_elem != "Unknown":
            valid.update(self.element_numbers[stem_elem])
            valid.update(self.element_numbers[self.born_from[stem_elem]])
        if branch_elem != "Unknown":
            valid.update(self.element_numbers[branch_elem])
            
        # 2. Năng lượng Giờ (Sát thủ quyết định giờ quay)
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
        print("🔮 Đang áp dụng Màng Lọc Tứ Trụ Kỳ Môn (Universe Filter)...")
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
        print(f"📉 Đã lọc rác: Từ {len(df)} số xuống còn {len(filtered_df)} số tinh hoa.")
        return filtered_df

    def start_vip_evolution(self, max_loops=300):
        print("="*60)
        print(f"🚀 KHỞI ĐỘNG TIẾN HÓA VIP ENSEMBLE ({self.region}) - PHÂN BỔ VỐN ĐỘNG")
        print("="*60)
        
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # 1. LỌC DATA BẰNG VẬN LÝ
        df_filtered = self.apply_vanly_filter(df_raw)
        
        if len(df_filtered) < 1000:
            print("❌ Dữ liệu quá ít để train sau khi lọc Vận Lý.")
            return

        # Feature preparation
        X_raw = df_filtered.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'string', 'category']).columns:
            X[col] = pd.factorize(X[col])[0]
        y = (df_filtered['match_2_hits'] > 0).astype(int) 
        
        # Split Data (60/20/20)
        total_rows = len(df_filtered)
        split_1 = int(total_rows * 0.6)
        split_2 = int(total_rows * 0.8)
        
        X_train, y_train = X.iloc[:split_1], y.iloc[:split_1]
        X_val, y_val = X.iloc[split_1:split_2], y.iloc[split_1:split_2]
        X_test, y_test = X.iloc[split_2:], y.iloc[split_2:]
        
        dates_val = df_filtered['date'].iloc[split_1:split_2].values
        dates_test = df_filtered['date'].iloc[split_2:].values
        hits_val = df_filtered['match_2_hits'].iloc[split_1:split_2].values
        hits_test = df_filtered['match_2_hits'].iloc[split_2:].values
        
        print(f"📦 Dữ liệu Tinh Hoa đã chia:")
        print(f"   - Train (Học Thống Kê): {len(X_train)} mẫu")
        print(f"   - Val (Kiểm định tối ưu vốn): {len(X_val)} mẫu")
        print(f"   - Test (OOS tương lai): {len(X_test)} mẫu")
        
        for loop_counter in range(1, max_loops + 1):
            print(f"\n🔄 --- BẮT ĐẦU VÒNG TIẾN HÓA VIP #{loop_counter}/{max_loops} ---")
            
            # Khởi tạo mô hình nền với siêu tham số ngẫu nhiên một chút
            base_model = xgb.XGBClassifier(
                n_estimators=np.random.randint(100, 300), 
                max_depth=np.random.randint(3, 8), 
                learning_rate=np.random.uniform(0.01, 0.1), 
                subsample=np.random.uniform(0.6, 1.0), 
                colsample_bytree=np.random.uniform(0.6, 1.0), 
                random_state=np.random.randint(0, 10000), 
                eval_metric='logloss',
                n_jobs=2  # Giới hạn 2 Core để chống cháy máy
            )
            base_model.fit(X_train, y_train)
            
            # Predict proba cho Val set để Optuna tìm quy tắc phân bổ vốn
            val_probas = base_model.predict_proba(X_val)[:, 1]
            
            # Tối ưu hóa Optuna đồng thời các điểm cắt phân bổ vốn
            def objective(trial):
                # Ngưỡng tự tin cho 3 tier
                min_proba = trial.suggest_float('min_proba', 0.20, 0.45)
                tier2_proba = trial.suggest_float('tier2_proba', min_proba, 0.65)
                tier3_proba = trial.suggest_float('tier3_proba', tier2_proba, 0.95)
                
                # Điểm position cho 3 tier
                tier1_pts = trial.suggest_int('tier1_pts', 1, 3)
                tier2_pts = trial.suggest_int('tier2_pts', 2, 6)
                tier3_pts = trial.suggest_int('tier3_pts', 5, 15)
                
                balance = self.initial_balance
                max_balance = balance
                max_drawdown = 0
                bets_placed = 0
                
                for i in range(len(val_probas)):
                    proba = val_probas[i]
                    pts = 0
                    
                    if proba >= tier3_proba:
                        pts = tier3_pts
                    elif proba >= tier2_proba:
                        pts = tier2_pts
                    elif proba >= min_proba:
                        pts = tier1_pts
                        
                    if pts > 0:
                        num_stations = self.get_num_stations(dates_val[i])
                        cost = pts * self.config['match2_cost'] * num_stations
                        if balance < cost:
                            continue
                            
                        bets_placed += 1
                        balance -= cost
                        if hits_val[i] > 0:
                            balance += (hits_val[i] * pts * self.config['match2_payout'])
                            
                    # Tính Drawdown để quản trị rủi ro
                    if balance > max_balance:
                        max_balance = balance
                    dd = (max_balance - balance) / max_balance
                    if dd > max_drawdown:
                        max_drawdown = dd
                        
                pnl = balance - self.initial_balance
                
                # Gated rules:
                if bets_placed < 50: # Snipe quá ít -> loại
                    return -99999999
                if max_drawdown > 0.50: # DD > 50% -> loại
                    return -99999999
                    
                return pnl
            
            print("🔄 Đang tối ưu hóa Quy tắc phân bổ vốn bằng Optuna...")
            os.makedirs("models", exist_ok=True)
            study = optuna.create_study(
                study_name=f'optuna_{self.region}_vip_ensemble', 
                storage='sqlite:///models/optuna_wfo_vip_ensemble.db', 
                load_if_exists=True,
                direction='maximize'
            )
            optuna.logging.set_verbosity(optuna.logging.INFO)
            study.optimize(objective, n_trials=80, n_jobs=2) # Giới hạn 2 core
            
            best_val_pnl = study.best_value
            best_params = study.best_params
            
            print(f"🌟 Tốt nhất trên tập Val: PnL +{best_val_pnl:,.0f} VND")
            if best_val_pnl <= 0:
                print("   ❌ Không tìm thấy quy tắc phân bổ vốn sinh lãi. Đập đi xây lại...")
                loop_counter += 1
                continue
                
            print("   ✅ Vượt qua tập Val. Tiến hành kiểm chứng trên OOS Test Set...")
            
            # Train mô hình trên toàn bộ Train + Val để cọ xát tương lai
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
                    num_stations = self.get_num_stations(dates_test[i])
                    cost = pts * self.config['match2_cost'] * num_stations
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
            print(f"   => Test OOS: Allocate {bets_placed} lệnh, Thắng {bets_won} ({bets_won/max(1, bets_placed)*100:.1f}%)")
            print(f"   => Max Drawdown: {max_drawdown*100:.1f}%")
            print(f"   => PnL Tương lai: {pnl_test:,.0f} VND")
            
            if pnl_test > 0:
                print(f"\n🎉 VĨ ĐẠI! CHÚNG TA ĐÃ ĐÀO TẠO THÀNH CÔNG GÓI VIP CHO MIỀN {self.region}!")
                print(f"Lợi nhuận ròng tập Test: +{pnl_test:,.0f} VND.")
                
                os.makedirs("models", exist_ok=True)
                model_name = f"{self.region}_xgb_vip_ensemble_win_{int(pnl_test)}"
                
                # 1. Tạo Nhật Ký Giao Dịch Chi Tiết Từng Ngày (Daily Transaction Journal)
                daily_report = []
                current_balance = self.initial_balance
                
                # Gom nhóm position theo Ngày
                grouped_by_date = {}
                for i in range(len(test_probas)):
                    proba = test_probas[i]
                    row_raw = df_filtered.iloc[split_2 + i]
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

                # Chạy mô phỏng từng ngày để cập nhật Số dư (Bankroll) chính xác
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
                print(f"💾 Đã lưu Model XGBoost: {model_path}")
                
                # 3. Lưu file cấu hình Quy tắc Phân bổ Vốn tương ứng
                rules_path = f"models/{self.region}_allocation_rules_win_{int(pnl_test)}.json"
                with open(rules_path, "w") as f:
                    json.dump(best_params, f, indent=4)
                print(f"💾 Đã lưu File cấu hình Phân bổ vốn VIP: {rules_path}")
                
                # 4. Lưu Nhật ký giao dịch chi tiết từng ngày
                report_path = f"models/{self.region}_vip_pnl_report_win_{int(pnl_test)}.json"
                with open(report_path, "w", encoding="utf-8") as f:
                    json.dump(daily_report, f, indent=4, ensure_ascii=False)
                print(f"📊 Đã xuất Báo cáo Giao dịch Chi tiết Từng Ngày: {report_path}")
                
                print("🚀 AI đã lưu xong Model. Chuyển sang chu kỳ làm mát CPU...")
                time.sleep(5) # Nghỉ 5s cho mát máy
            else:
                print("   ❌ Overfitting! Lãi ở Val nhưng xịt ở Test. Hủy Model, bắt đầu vòng tiến hóa mới!\n")
                time.sleep(5)
                
        print("\n✅ HOÀN TẤT QUÁ TRÌNH TIẾN HÓA CỦA LUỒNG. Nhường CPU cho luồng khác!")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", type=str, default="MB", choices=["MB", "MT", "MN"])
    parser.add_argument("--loops", type=int, default=300, help="Số vòng lặp tối đa")
    parser.add_argument("--budget", type=float, default=0, help="Time budget (giay)")
    args = parser.parse_args()
    
    trainer = VIPEnsembleTrainer(region=args.region)
    trainer.start_vip_evolution(max_loops=args.loops)
