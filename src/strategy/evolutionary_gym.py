import pandas as pd
import numpy as np
from sklearn.tree import DecisionTreeClassifier, _tree
from src.strategy.feature_engineer import FeatureEngineer
import logging

# ⚙️ BẢNG PHẾ NHÀ CÁI TRUYỀN THỐNG (OFFLINE) - CÓ THỂ THAY ĐỔI
PAYOUT_CONFIG = {
    "MB": {
        "lo_cost": 23000, 
        "lo_payout": 80000,
        "de_cost": 1000, 
        "de_payout": 70000,
        "xien2_cost": 1000, 
        "xien2_payout": 10000,
    },
    "MT": {
        "lo_cost": 14000, 
        "lo_payout": 70000,
        "de_cost": 1000, 
        "de_payout": 70000,
        "xien2_cost": 1000, 
        "xien2_payout": 10000,
    },
    "MN": {
        "lo_cost": 14000, 
        "lo_payout": 70000,
        "de_cost": 1000, 
        "de_payout": 70000,
        "xien2_cost": 1000, 
        "xien2_payout": 10000,
    }
}

class EvolutionaryGym:
    def __init__(self, region="MB", initial_balance=10000000):
        self.region = region
        self.config = PAYOUT_CONFIG[region]
        self.initial_balance = initial_balance

    def extract_rules(self, tree, feature_names):
        """Trích xuất TẤT CẢ các ngã rẽ thành các Quy luật Tiếng Việt"""
        tree_ = tree.tree_
        feature_name = [
            feature_names[i] if i != _tree.TREE_UNDEFINED else "undefined!"
            for i in tree_.feature
        ]
        rules = []

        def recurse(node, current_rule):
            if tree_.feature[node] != _tree.TREE_UNDEFINED:
                name = feature_name[node]
                threshold = tree_.threshold[node]
                
                # Đi xuống cành trái
                rule_left = current_rule.copy()
                rule_left.append(f"{name} <= {threshold:.2f}")
                recurse(tree_.children_left[node], rule_left)
                
                # Đi xuống cành phải
                rule_right = current_rule.copy()
                rule_right.append(f"{name} > {threshold:.2f}")
                recurse(tree_.children_right[node], rule_right)
            else:
                rules.append(" VÀ ".join(current_rule))

        recurse(0, [])
        return rules

    def evaluate_rule(self, rule_str, df, target_type="lo"):
        """Chấm điểm PnL của 1 câu quy luật dựa trên Bảng Phế Offline"""
        # Chuyển câu luật thành điều kiện lọc Pandas
        query_str = rule_str.replace(" VÀ ", " and ")
        
        try:
            subset = df.query(query_str)
        except Exception:
            return -1, 0, 0
            
        if len(subset) == 0:
            return 0, 0, 0

        bets = len(subset)
        wins = 0
        pnl = 0

        if target_type == "lo":
            # Đánh Lô: Tổng chi phí = Số lệnh đánh * Giá 1 điểm
            cost = bets * self.config["lo_cost"]
            # Số nháy trúng (Trúng 2 nháy ăn x2 tiền)
            total_hits = subset["match_2_hits"].sum()
            wins = len(subset[subset["match_2_hits"] > 0]) # Số lần lệnh có lãi
            pnl = (total_hits * self.config["lo_payout"]) - cost
            
        elif target_type == "de":
            # Đánh Đề: Tổng chi phí = Số lệnh đánh * Giá 1 điểm Đề
            cost = bets * self.config["de_cost"]
            wins = subset["is_top_2"].sum() # Trúng giải đặc biệt
            pnl = (wins * self.config["de_payout"]) - cost

        return pnl, bets, wins

    def run(self):
        print("="*60)
        print(f"🧬 KHỞI ĐỘNG HỆ THỐNG TIẾN HÓA QUY LUẬT ({self.region})")
        print("="*60)
        
        print("📥 Bóc tách Nhãn ĐỀ và LÔ...")
        fe = FeatureEngineer()
        df_raw = fe.build_dataset(region_code=self.region)
        
        # Mã hóa cột String thành 0/1 (Bát tự, Kỳ môn)
        X_raw = df_raw.drop(columns=['date', 'match_2_hits', 'is_top_2', 'number', 'match_2_hits_next_3_days', 'is_winner'], errors='ignore')
        X = pd.get_dummies(X_raw)
        
        # Gắn lại vào DF để chấm điểm
        df = pd.concat([X, df_raw[['match_2_hits', 'is_top_2']]], axis=1)
        
        # Chia quá khứ / tương lai
        split_idx = int(len(df) * 0.8)
        train_df = df.iloc[:split_idx]
        test_df = df.iloc[split_idx:]
        
        print(f"🏋️ Tập Train (Quá khứ): {len(train_df)} mẫu | 🧪 Tập Test (Tương lai): {len(test_df)} mẫu\n")
        
        # ===============================================
        # 1. ĐÀO TẠO & TÌM QUY LUẬT LÔ (BAO LÔ)
        # ===============================================
        print("🔍 Đang Khai Phá Quy Luật cho [ LÔ 2 SỐ ]...")
        clf_lo = DecisionTreeClassifier(max_depth=5, min_samples_leaf=50, random_state=42)
        y_train_lo = (train_df['match_2_hits'] > 0).astype(int)
        clf_lo.fit(train_df.drop(columns=['match_2_hits', 'is_top_2'], errors='ignore'), y_train_lo)
        
        lo_rules = self.extract_rules(clf_lo, X.columns)
        
        # Bộ lọc sinh tồn: Chỉ giữ lại luật có lãi > 0 (Khắc nghiệt)
        best_lo_rules = []
        for r in lo_rules:
            if not r: continue
            pnl, bets, wins = self.evaluate_rule(r, train_df, "lo")
            if pnl > 0 and bets > 50: 
                best_lo_rules.append((r, pnl, bets, wins))
                
        best_lo_rules = sorted(best_lo_rules, key=lambda x: x[1], reverse=True)[:3]
        
        print(f"🏆 Top 3 Quy luật LÔ sinh lãi cao nhất (Lọc qua phế {self.config['lo_cost']}-{self.config['lo_payout']}):")
        for i, (r, pnl, bets, wins) in enumerate(best_lo_rules):
            win_rate = (wins/bets)*100
            print(f"   L{i+1}: NẾU [ {r} ]")
            print(f"       => Đánh: {bets} lệnh | Trúng: {wins} ({win_rate:.1f}%) | LÃI: +{pnl:,} VND")
            
        # ===============================================
        # 2. ĐÀO TẠO & TÌM QUY LUẬT ĐỀ (GIẢI ĐẶC BIỆT)
        # ===============================================
        print("\n🔍 Đang Khai Phá Quy Luật cho [ ĐỀ (Giải Đặc Biệt) ]...")
        clf_de = DecisionTreeClassifier(max_depth=5, min_samples_leaf=20, random_state=42)
        y_train_de = train_df['is_top_2']
        clf_de.fit(train_df.drop(columns=['match_2_hits', 'is_top_2'], errors='ignore'), y_train_de)
        
        de_rules = self.extract_rules(clf_de, X.columns)
        
        # Bộ lọc sinh tồn: Chỉ giữ lại luật có lãi > 0
        best_de_rules = []
        for r in de_rules:
            if not r: continue
            pnl, bets, wins = self.evaluate_rule(r, train_df, "de")
            if pnl > 0 and bets > 15: # Đề khó trúng nên hạ số lệnh tối thiểu
                best_de_rules.append((r, pnl, bets, wins))
                
        best_de_rules = sorted(best_de_rules, key=lambda x: x[1], reverse=True)[:3]
        
        print(f"🏆 Top 3 Quy luật ĐỀ sinh lãi cao nhất (Lọc qua phế 1 ăn 70):")
        if not best_de_rules:
            print("   ⚠️ Không tìm thấy quy luật ĐỀ nào có Lãi! Hệ thống tự động từ chối đánh Đề để bảo vệ vốn.")
        else:
            for i, (r, pnl, bets, wins) in enumerate(best_de_rules):
                win_rate = (wins/bets)*100
                print(f"   Đ{i+1}: NẾU [ {r} ]")
                print(f"       => Đánh: {bets} lệnh | Trúng: {wins} ({win_rate:.1f}%) | LÃI: +{pnl:,} VND")

        # ===============================================
        # 3. THỰC CHIẾN TẬP TEST (TƯƠNG LAI)
        # ===============================================
        print("\n" + "="*60)
        print("🎮 BÊ QUY LUẬT TỐT NHẤT RA ĐÁNH THỰC TẾ (TẬP TEST OOS)")
        print("="*60)
        
        if best_lo_rules:
            r, _, _, _ = best_lo_rules[0]
            pnl, bets, wins = self.evaluate_rule(r, test_df, "lo")
            print(f"▶️ Bê Luật LÔ số 1 ra đánh:")
            if bets > 0:
                print(f"   => Đánh: {bets} lệnh | Trúng: {wins} | PnL: {pnl:,} VND")
            else:
                print("   => Quy luật này chưa từng xuất hiện ở Tương lai (Không có lệnh nào được đánh).")
            
        if best_de_rules:
            r, _, _, _ = best_de_rules[0]
            pnl, bets, wins = self.evaluate_rule(r, test_df, "de")
            print(f"▶️ Bê Luật ĐỀ số 1 ra đánh:")
            if bets > 0:
                print(f"   => Đánh: {bets} lệnh | Trúng: {wins} | PnL: {pnl:,} VND")
            else:
                 print("   => Quy luật này chưa từng xuất hiện ở Tương lai (Không có lệnh nào được đánh).")

if __name__ == "__main__":
    gym = EvolutionaryGym()
    gym.run()
