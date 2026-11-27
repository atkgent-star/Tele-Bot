import os
import json
import glob
import xgboost as xgb
import pandas as pd
import numpy as np
import warnings
import sys

sys.stdout.reconfigure(encoding='utf-8')
warnings.filterwarnings('ignore')

from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import PAYOUT_CONFIG, get_payout_config
from src.strategy.trainers.trainer_vip_ensemble import VIPEnsembleTrainer

class HoldoutValidator:
    """
    Tool Kiểm Chứng Holdout — Lấy các Model đã chiến thắng từ kho models/
    và đem thi đấu trên tập Holdout (Dữ liệu bí mật chưa ai từng chạm tới).
    Chỉ Model nào sống sót mới được phong "Champion" và copy sang models_champion/.
    """
    def __init__(self, region="MB", initial_balance=10000000, top_n=20, bookmaker="offline"):
        self.region = region
        self.bookmaker = bookmaker
        self.config = get_payout_config(region, bookmaker)
        self.initial_balance = initial_balance
        if self.initial_balance >= 1000000:
            if self.config.get('match2_cost', 115.0) < 1000:
                self.config['match2_cost'] = float(self.config.get('match2_cost', 115.0)) * 1000.0
            if self.config.get('match2_payout', 400.0) < 1000:
                self.config['match2_payout'] = float(self.config.get('match2_payout', 400.0)) * 1000.0
        self.top_n = top_n
        # Dùng VIPEnsembleTrainer để tái sử dụng logic Vanly Filter
        self.vip_helper = VIPEnsembleTrainer(region=region, bookmaker=bookmaker)

    def _find_candidate_models(self):
        """Quét kho models/ tìm các cặp (model XGBoost + allocation rules) đã chiến thắng."""
        models_dir = "models"
        candidates = []

        # Tìm tất cả file XGBoost ensemble 
        xgb_files = glob.glob(os.path.join(models_dir, "xgb_ensemble_v2_win_*.json"))
        # Thêm các file VIP ensemble (V1)
        xgb_files += glob.glob(os.path.join(models_dir, f"{self.region}_xgb_vip_ensemble_win_*.json"))
        # Thêm các file VIP ensemble (V2)
        xgb_files += glob.glob(os.path.join(models_dir, f"{self.region}_xgb_vip_ensemble_v2_win_*.json"))
        # Thêm các file MT ensemble
        xgb_files += glob.glob(os.path.join(models_dir, f"{self.region}_xgb_ensemble_v2_win_*.json"))
        # Hỗ trợ thêm artifact .joblib / .pkl cho secondary holdout validator
        for _ext in ("*.joblib", "*.pkl"):
            xgb_files += [
                p for p in glob.glob(os.path.join(models_dir, _ext))
                if "win_" in os.path.basename(p) and not p.endswith(("_pca_encoder.pkl", "_regime_scaler.pkl", "_element_router.joblib"))
            ]
        
        # Loại trùng lặp (Unique path)
        xgb_files = list(set(xgb_files))
        
        for model_path in xgb_files:
            basename = os.path.basename(model_path)
            # Trích xuất PnL từ tên file
            try:
                pnl_str = os.path.splitext(basename)[0].split("win_")[1]
                pnl = int(pnl_str.split("_")[0])
            except:
                continue
            
            # Tìm file allocation rules tương ứng (nếu có)
            rules_path = None
            # Thử tìm allocation_rules_win_{pnl}.json
            candidate_rules = os.path.join(models_dir, f"allocation_rules_win_{pnl}.json")
            if os.path.exists(candidate_rules):
                rules_path = candidate_rules
            # Thử tìm {REGION}_allocation_rules_win_{pnl}.json (V1)
            candidate_rules_v1 = os.path.join(models_dir, f"{self.region}_allocation_rules_win_{pnl}.json")
            if os.path.exists(candidate_rules_v1):
                rules_path = candidate_rules_v1
            # Thử tìm {REGION}_allocation_rules_v2_win_{pnl}.json (V2)
            candidate_rules_v2 = os.path.join(models_dir, f"{self.region}_allocation_rules_v2_win_{pnl}.json")
            if os.path.exists(candidate_rules_v2):
                rules_path = candidate_rules_v2
                
            candidates.append({
                "model_path": model_path,
                "rules_path": rules_path,
                "test_pnl": pnl
            })
        
        # Sắp xếp theo PnL cao nhất và lấy top_n
        candidates.sort(key=lambda x: x["test_pnl"], reverse=True)
        return candidates[:self.top_n]

    def run_validation(self):
        print("="*60)
        print(f"🏆 GIẢI ĐẤU HOLDOUT — VÒNG CHUNG KẺT ({self.region})")
        print(f"   Lấy Top {self.top_n} Model từ kho models/ ra thi đấu")
        print("="*60)

        # EARLY-EXIT: Kiểm tra trước khi load data — tránh tốn RAM vô ích (Fix RAM Guard)
        candidates = self._find_candidate_models()
        if not candidates:
            print("❌ Không tìm thấy model nào trong kho models/. SKIP để tiết kiệm RAM.")
            return

        print(f"\n📋 Đã tìm thấy {len(candidates)} thí sinh từ kho models/:")
        for i, c in enumerate(candidates):
            print(f"   #{i+1}: {os.path.basename(c['model_path'])} (Test PnL: +{c['test_pnl']:,} VND)")

        # 1. Chuẩn bị dữ liệu (Chia 4 phần)
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        df_filtered = self.vip_helper.apply_vanly_filter(df_raw)

        if len(df_filtered) < 1000:
            print("❌ Dữ liệu quá ít.")
            return

        X_raw = df_filtered.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number'], errors='ignore')

        # FIX RAM: Thay pd.get_dummies() bằng Label Encoding nhẹ hơn — giảm 10-20x RAM
        # pd.get_dummies() tạo dense int64 matrix tốn ~73MB+, Label Encoding chỉ tốn ~5-7MB
        X = X_raw.copy()
        for col in X.select_dtypes(include=['object', 'category']).columns:
            X[col] = X[col].astype('category').cat.codes.astype('int16')
        # Đảm bảo tất cả column đều là numeric (float32 tiết kiệm hơn float64)
        X = X.astype('float32', errors='ignore')

        hits_all = df_filtered['match_2_hits'].values

        # Chia 4 phần: Train(50%) | Val(20%) | Test(15%) | Holdout(15%)
        total = len(df_filtered)
        s1 = int(total * 0.50)
        s2 = int(total * 0.70)
        s3 = int(total * 0.85)

        # HOLDOUT = 15% cuối cùng (Dữ liệu gần nhất — chưa ai đụng)
        X_holdout = X.iloc[s3:]
        hits_holdout = hits_all[s3:]
        holdout_dates = df_filtered.iloc[s3:]

        print(f"📦 Tập HOLDOUT (Bí mật): {len(X_holdout)} mẫu")
        print(f"   Khoảng thời gian: {holdout_dates['date'].iloc[0]} → {holdout_dates['date'].iloc[-1]}")

        # GC sau khi chia dữ liệu — giải phóng RAM trước khi predict
        import gc
        del df_raw, df_filtered, X
        gc.collect()

        
# 3. Cho từng Model thi đấu trên Holdout
        champions = []
        print(f"\n{'='*60}")
        print("⚔️ BẮT ĐẦU THI ĐẤU HOLDOUT!")
        print(f"{'='*60}")
        
        for i, candidate in enumerate(candidates):
            model_path = candidate["model_path"]
            rules_path = candidate["rules_path"]
            
            print(f"\n--- Thí sinh #{i+1}: {os.path.basename(model_path)} ---")
            
            try:
                # Nạp Model (.joblib / .pkl / XGBoost .json)
                if model_path.endswith((".joblib", ".pkl")):
                    import joblib as _joblib
                    model = _joblib.load(model_path)
                else:
                    model = xgb.XGBClassifier()
                    model.load_model(model_path)
                
                # Kiểm tra feature compatibility
                try:
                    holdout_probas = model.predict_proba(X_holdout)[:, 1]
                except Exception as e:
                    print(f"   ⚠️ Feature mismatch, bỏ qua: {e}")
                    continue
                
                # Nạp quy tắc phân bổ vốn (nếu có)
                if rules_path and os.path.exists(rules_path):
                    with open(rules_path, "r") as f:
                        alloc_rules = json.load(f)
                    use_allocation = True
                else:
                    # Không có allocation rules → dùng threshold mặc định 0.5
                    alloc_rules = {"min_proba": 0.5}
                    use_allocation = False
                
                # Chạy mô phỏng PnL trên Holdout
                balance = self.initial_balance
                max_balance = balance
                max_drawdown = 0
                bets_placed = 0
                bets_won = 0
                
                for j in range(len(holdout_probas)):
                    proba = holdout_probas[j]
                    date_str = holdout_dates.iloc[j]['date']
                    pts = 1  # Mặc định 1 điểm
                    should_bet = False
                    
                    if use_allocation:
                        if proba >= alloc_rules.get('tier3_proba', 99):
                            pts = alloc_rules.get('tier3_pts', 10)
                            should_bet = True
                        elif proba >= alloc_rules.get('tier2_proba', 99):
                            pts = alloc_rules.get('tier2_pts', 5)
                            should_bet = True
                        elif proba >= alloc_rules.get('min_proba', 0.5):
                            pts = alloc_rules.get('tier1_pts', 1)
                            should_bet = True
                    else:
                        if proba >= alloc_rules.get('min_proba', 0.5):
                            should_bet = True
                    
                    if should_bet:
                        num_stations = self.vip_helper.get_num_stations(date_str)
                        cost = pts * self.config['match2_cost'] * num_stations
                        if balance < cost:
                            break
                        bets_placed += 1
                        balance -= cost
                        if hits_holdout[j] > 0:
                            bets_won += 1
                            balance += (hits_holdout[j] * pts * self.config['match2_payout'])
                    
                    if balance > max_balance:
                        max_balance = balance
                    dd = (max_balance - balance) / max_balance if max_balance > 0 else 0
                    if dd > max_drawdown:
                        max_drawdown = dd
                
                pnl_holdout = balance - self.initial_balance
                win_rate = bets_won / max(1, bets_placed) * 100
                
                print(f"   Lệnh Allocate: {bets_placed} | Thắng: {bets_won} ({win_rate:.1f}%)")
                print(f"   Max Drawdown: {max_drawdown*100:.1f}%")
                print(f"   PnL Holdout: {pnl_holdout:+,.0f} VND")
                
                # Tạo report cơ bản
                report_data = {
                    "model_path": model_path,
                    "rules_path": rules_path,
                    "test_pnl": candidate["test_pnl"],
                    "holdout_pnl": int(pnl_holdout),
                    "holdout_bets": bets_placed,
                    "holdout_wins": bets_won,
                    "holdout_win_rate": round(win_rate, 1),
                    "holdout_max_dd": round(max_drawdown * 100, 1)
                }
                
                # Lưu report ngay tại models/ để ModelEvaluator có thể scan sau này
                report_path = os.path.splitext(model_path)[0] + "_holdout_report.json"
                with open(report_path, "w", encoding="utf-8") as f:
                    json.dump(report_data, f, indent=4, ensure_ascii=False)
                
                if pnl_holdout > 0 and bets_placed >= 20:
                    print(f"   ✅ SỐNG SÓT! Model này là CHAMPION thực sự!")
                    champions.append(report_data)
                else:
                    if pnl_holdout <= 0:
                        print(f"   ❌ LOẠI! Lỗ ở Holdout → Đây là KẺ ĂN MAY.")
                    else:
                        print(f"   ❌ LOẠI! Quá ít lệnh ({bets_placed} < 20) → Không đủ ý nghĩa thống kê.")
                        
            except Exception as e:
                print(f"   ❌ Lỗi khi nạp model: {e}")
                continue
        
        # 4. Tổng kết & Copy Champion sang kho mới
        print(f"\n{'='*60}")
        print(f"🏅 KẾT QUẢ GIẢI ĐẤU HOLDOUT")
        print(f"{'='*60}")
        print(f"Tổng thí sinh: {len(candidates)} | Sống sót: {len(champions)}")
        
        if not champions:
            print("⚠️ KHÔNG CÓ MODEL NÀO SỐNG SÓT QUA HOLDOUT!")
            print("   → Toàn bộ model trong kho đều là Ăn May (Selection Bias).")
            print("   → Cần train lại với cơ chế Holdout tích hợp sẵn.")
            return
        
        # Sắp xếp Champion theo Holdout PnL
        champions.sort(key=lambda x: x["holdout_pnl"], reverse=True)
        
        # Copy file sang models_champion/
        champion_dir = "models_champion"
        os.makedirs(champion_dir, exist_ok=True)
        
        for rank, champ in enumerate(champions):
            print(f"\n🥇 Hạng {rank+1}:")
            print(f"   Model: {os.path.basename(champ['model_path'])}")
            print(f"   Test PnL: +{champ['test_pnl']:,} VND")
            print(f"   Holdout PnL: +{champ['holdout_pnl']:,} VND")
            print(f"   Win Rate: {champ['holdout_win_rate']}% | Max DD: {champ['holdout_max_dd']}%")
            
            # Copy model file
            import shutil
            dest_model = os.path.join(champion_dir, f"champion_{rank+1}_{os.path.basename(champ['model_path'])}")
            shutil.copy2(champ['model_path'], dest_model)
            
            # Copy rules file (nếu có)
            if champ['rules_path'] and os.path.exists(champ['rules_path']):
                dest_rules = os.path.join(champion_dir, f"champion_{rank+1}_{os.path.basename(champ['rules_path'])}")
                shutil.copy2(champ['rules_path'], dest_rules)
            
            # Lưu báo cáo kết quả
            report_path = os.path.join(champion_dir, f"champion_{rank+1}_holdout_report.json")
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(champ, f, indent=4, ensure_ascii=False)
        
        print(f"\n💾 Đã lưu {len(champions)} Champion vào thư mục: {champion_dir}/")
        print("🎉 Chỉ những Model trong thư mục này mới đáng tin cậy để Allocate tiền thật!")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", type=str, default="MB", choices=["MB", "MT", "MN"])
    parser.add_argument("--top", type=int, default=20, help="Số lượng Model Top N đem thi đấu")
    args = parser.parse_args()
    
    validator = HoldoutValidator(region=args.region, top_n=args.top)
    validator.run_validation()
