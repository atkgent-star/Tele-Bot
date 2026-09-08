import os
import sys

# Đảm bảo Python nhận diện được thư mục gốc của Project để import src.*
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from typing import List, Set
from src.strategy.feature_engineer import FeatureEngineer

class EnsemblePipeline:
    def __init__(self):
        # Bảng tra cứu Ngũ Hành của Thiên Can (Chữ Hán)
        self.stem_elements = {
            "甲": "Mộc", "乙": "Mộc",
            "丙": "Hỏa", "丁": "Hỏa",
            "戊": "Thổ", "己": "Thổ",
            "庚": "Kim", "辛": "Kim",
            "壬": "Thủy", "癸": "Thủy",
            "Unknown": "Unknown"
        }
        
        # Bảng tra cứu Ngũ Hành của Địa Chi (Chữ Hán)
        self.branch_elements = {
            "寅": "Mộc", "卯": "Mộc",
            "巳": "Hỏa", "午": "Hỏa",
            "辰": "Thổ", "戌": "Thổ", "丑": "Thổ", "未": "Thổ",
            "申": "Kim", "酉": "Kim",
            "亥": "Thủy", "子": "Thủy",
            "Unknown": "Unknown"
        }
        
        # Tiên thiên Bát Quái / Hà Đồ Số lý
        self.element_numbers = {
            "Mộc": ["3", "8"],
            "Hỏa": ["2", "7"],
            "Thổ": ["0", "5"],
            "Kim": ["4", "9"],
            "Thủy": ["1", "6"],
            "Unknown": []
        }
        
        # Quy luật Tương Sinh (Để lấy thêm số trợ lực)
        self.sheng_cycle = {
            "Mộc": "Hỏa", "Hỏa": "Thổ", "Thổ": "Kim", "Kim": "Thủy", "Thủy": "Mộc"
        }
        self.born_from = {
            "Mộc": "Thủy", "Hỏa": "Mộc", "Thổ": "Hỏa", "Kim": "Thổ", "Thủy": "Kim"
        }

    def get_vanly_numbers(self, stem: str, branch: str) -> Set[str]:
        """
        Bước 1: Vận Lý Màng Lọc
        Lấy ra các con số (0-9) phù hợp với Can Chi ngày hôm nay.
        Bao gồm: Số của Can, Số của Chi, Số Tương Sinh (Mẹ sinh Con).
        """
        valid_digits = set()
        
        stem_elem = self.stem_elements.get(stem, "Unknown")
        branch_elem = self.branch_elements.get(branch, "Unknown")
        
        if stem_elem != "Unknown":
            valid_digits.update(self.element_numbers[stem_elem])
            # Thêm hành sinh ra Can (Ví dụ: Can Mộc thì Thủy sinh Mộc -> lấy số Thủy)
            mother_elem = self.born_from[stem_elem]
            valid_digits.update(self.element_numbers[mother_elem])
            
        if branch_elem != "Unknown":
            valid_digits.update(self.element_numbers[branch_elem])
            
        return valid_digits

    def run_backtest(self, mode="intraday"):
        """Chạy mô phỏng chiến lược Giao thoa Tín hiệu"""
        print("⏳ Đang tải dữ liệu Thống kê & Vận lý từ Database...")
        fe = FeatureEngineer()
        df = fe.build_dataset(region_code="MB")
        
        dates = sorted(df['date'].unique())
        
        balance = 10000000 # 10 Triệu VND
        cost_per_bet = 23000
        payout_per_hit = 80000
        
        total_bets = 0
        total_wins = 0
        
        print("\n🚀 BẮT ĐẦU CHẠY ENSEMBLE PIPELINE (VẬN LÝ + THỐNG KÊ)")
        print(f"Chiến lược: {mode.upper()}")
        print("-" * 50)
        
        for date_str in dates:
            day_data = df[df['date'] == date_str]
            if day_data.empty: continue
            
            # 1. Lọc Vận Lý
            stem = day_data.iloc[0].get("bazi_day_stem", "Unknown")
            branch = day_data.iloc[0].get("bazi_day_branch", "Unknown")
            
            lucky_digits = self.get_vanly_numbers(stem, branch)
            if not lucky_digits:
                continue # Ngày không có dữ liệu vận lý, bỏ qua
                
            # Tạo "Vùng phục kích" Siêu hẹp: Yêu cầu CẢ ĐẦU VÀ ĐUÔI đều phải nằm trong số Hợp Mệnh
            vanly_pool = day_data[
                (day_data['head'].isin(lucky_digits)) & 
                (day_data['tail'].isin(lucky_digits))
            ]
            
            # 2. Lọc Thống Kê Siêu Cấp
            # Tiêu chí: Mức độ Gan chạm 95% Kỷ lục (Sát điểm nổ) HOẶC nổ 4 nháy trong 7 ngày
            final_picks = vanly_pool[
                (vanly_pool['gan_ratio'] >= 0.95) | 
                (vanly_pool['freq_7'] >= 4)
            ]
            
            # 3. Xuống tiền & Tính PnL
            for _, row in final_picks.iterrows():
                total_bets += 1
                
                if mode == "intraday":
                    balance -= cost_per_bet
                    hits = row['match_2_hits']
                else: # khung3
                    balance -= cost_per_bet * 3 # Ứng 3 ngày
                    hits = row['match_2_hits_next_3_days']
                    
                if hits > 0:
                    total_wins += 1
                    balance += hits * payout_per_hit
                    
        # Báo cáo
        pnl = balance - 10000000
        win_rate = (total_wins / total_bets * 100) if total_bets > 0 else 0
        
        print(f"\n📊 KẾT QUẢ BACKTEST 5 NĂM ({mode.upper()}):")
        print(f"   - Tổng số lệnh Allocate: {total_bets:,}")
        print(f"   - Số lệnh thắng: {total_wins:,}")
        print(f"   - Win Rate: {win_rate:.2f}%")
        print(f"   - LỢI NHUẬN RÒNG: {pnl:,} VND")
        print(f"   - Số dư cuối: {balance:,} VND")

if __name__ == "__main__":
    pipeline = EnsemblePipeline()
    # Chạy 2 chế độ để so sánh
    pipeline.run_backtest(mode="intraday")
    pipeline.run_backtest(mode="khung3")
