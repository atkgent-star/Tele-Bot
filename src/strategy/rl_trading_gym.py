import os
import pandas as pd
import numpy as np
from datetime import datetime
from src.strategy.feature_engineer import FeatureEngineer
from sklearn.tree import DecisionTreeClassifier, _tree

class RLTradingGym:
    def __init__(self, initial_balance=10000000, bet_cost=23000, payout=80000):
        self.initial_balance = initial_balance
        self.bet_cost = bet_cost
        self.payout = payout
        self.rules = []
        
    def extract_rules(self, tree, feature_names, min_win_rate=0.32, min_samples=20):
        """Trích xuất các luật bằng tiếng Việt từ Cây quyết định"""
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
                
                # Cành trái (<= threshold)
                rule_left = current_rule.copy()
                rule_left.append(f"{name} <= {threshold:.2f}")
                recurse(tree_.children_left[node], rule_left)
                
                # Cành phải (> threshold)
                rule_right = current_rule.copy()
                rule_right.append(f"{name} > {threshold:.2f}")
                recurse(tree_.children_right[node], rule_right)
            else:
                # Nút lá (Leaf)
                samples = tree_.n_node_samples[node]
                values = tree_.value[node][0]
                class_0 = values[0] # Số lần trượt
                class_1 = values[1] # Số lần Hit
                
                if samples >= min_samples:
                    win_rate = class_1 / (class_0 + class_1)
                    if win_rate >= min_win_rate:
                        rules.append({
                            'rule_text': " VÀ ".join(current_rule),
                            'win_rate': win_rate,
                            'samples': samples
                        })

        recurse(0, [])
        return rules

    def run(self):
        print("="*60)
        print("🤖 KHỞI ĐỘNG ĐẤU TRƯỜNG ẢO (RL TRADING GYM)")
        print("="*60)
        
        # 1. Load Dữ liệu
        print("📥 Đang tải và xây dựng Feature Matrix từ Database...")
        fe = FeatureEngineer()
        df_raw = fe.build_dataset()
        
        # Scikit-learn Decision Tree yêu cầu dữ liệu là Số (Numeric)
        # Ta phải mã hóa One-Hot (get_dummies) cho các cột String (Thiên Can, Địa Chi...)
        X_raw = df_raw.drop(columns=['date', 'is_winner', 'number'])
        X = pd.get_dummies(X_raw)
        y = df_raw['is_winner']
        
        df = pd.concat([X, y.rename('target')], axis=1)
        
        print(f"📊 Tổng số mẫu dữ liệu: {len(df)}")
        
        # 2. Time-Series Split (Chống nhìn trộm tương lai)
        # Giả sử dữ liệu đã được sort theo ngày (từ cũ đến mới) do FeatureEngineer lấy từ SQLite
        split_idx = int(len(df) * 0.8)
        train_df = df.iloc[:split_idx].copy()
        test_df = df.iloc[split_idx:].copy()
        
        print(f"🏋️ Tập Train (Để dò luật): {len(train_df)} mẫu")
        print(f"🧪 Tập Test (Để Allocate thực tế): {len(test_df)} mẫu")
        
        X_train = train_df.drop('target', axis=1)
        y_train = train_df['target']
        X_test = test_df.drop('target', axis=1)
        y_test = test_df['target']
        
        # 3. Rule Mining (Khai phá luật)
        print("\n🔍 Đang cày xới tập Train để tìm Quy Luật Vàng...")
        # Dùng Decision Tree nông để sinh ra luật dễ hiểu. TUYỆT ĐỐI KHÔNG dùng class_weight='balanced' 
        # vì nó sẽ làm méo mó xác suất thực tế (biến 27% thành 50% ảo).
        clf = DecisionTreeClassifier(criterion='entropy', max_depth=5, min_samples_leaf=200, random_state=42)
        clf.fit(X_train, y_train)
        
        feature_names = X_train.columns.tolist()
        
        # Base win rate là ~ 27% (do lottery draw có 27 giải). Ta tìm các luật có win rate >= 31% (vượt fee nhà cái)
        self.rules = self.extract_rules(clf, feature_names, min_win_rate=0.31, min_samples=200)
        
        print(f"🏆 Tìm thấy {len(self.rules)} Bộ Quy Luật ưu tú có tỷ lệ thắng áp đảo:")
        for i, r in enumerate(self.rules):
            print(f"   Luật {i+1}: NẾU [ {r['rule_text']} ]")
            print(f"   => Tỷ lệ Hit: {r['win_rate']*100:.1f}% (Đã test trên {r['samples']} trường hợp)")
        
        if not self.rules:
            print("⚠️ Không tìm thấy luật nào đủ an toàn. Dừng giao dịch.")
            return

        # 4. Trading Simulator (Paper Trading trên tập Test)
        print("\n🎮 BẮT ĐẦU MÔ PHỎNG GIAO DỊCH (TẬP TEST)...")
        print(f"💰 Vốn ban đầu: {self.initial_balance:,} VND")
        
        balance = self.initial_balance
        bets_placed = 0
        bets_won = 0
        
        # Dùng predict_proba để lấy xác suất thật
        probas = clf.predict_proba(X_test)[:, 1]
        
        for i in range(len(test_df)):
            if balance < self.bet_cost:
                print("💥 CHÁY TÀI KHOẢN! Dừng mô phỏng.")
                break
                
            # Nếu AI quyết định Allocate (Xác suất >= 31%)
            if probas[i] >= 0.31:
                bets_placed += 1
                balance -= self.bet_cost # allocate position
                
                # Check kết quả thực tế
                if y_test.iloc[i] == 1:
                    bets_won += 1
                    balance += self.payout # Ăn thưởng
        
        # 5. Báo cáo kết quả
        print("\n" + "="*60)
        print("📈 BÁO CÁO KẾT QUẢ GIAO DỊCH (RL GYM REPORT)")
        print("="*60)
        print(f"Tổng số lệnh đã Allocate: {bets_placed}")
        if bets_placed > 0:
            win_rate = (bets_won / bets_placed) * 100
            print(f"Số lệnh Thắng: {bets_won} ({win_rate:.1f}%)")
            
            pnl = balance - self.initial_balance
            pnl_percent = (pnl / self.initial_balance) * 100
            
            print(f"Vốn cuối cùng: {balance:,} VND")
            if pnl > 0:
                print(f"🟢 LỢI NHUẬN (PnL): +{pnl:,} VND (+{pnl_percent:.1f}%)")
            else:
                print(f"🔴 LỖ (PnL): {pnl:,} VND ({pnl_percent:.1f}%)")
        else:
            print("Không có lệnh nào được thực thi.")
            
if __name__ == "__main__":
    gym = RLTradingGym()
    gym.run()
