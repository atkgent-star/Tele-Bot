import os
import json
import pandas as pd
from src.strategy.avatar_evolution import AvatarEvolutionGym

# Giả lập: Thư viện tính Bát Tự (Trong thực tế sẽ gọi sang Vanly API)
def calculate_bazi_missing_element(name, dob):
    """
    Hàm này mô phỏng việc gọi API Vanly để lấy Dụng Thần (Ngũ hành khuyết)
    dựa vào Ngày/Tháng/Năm/Giờ sinh.
    """
    # Dummy logic để demo (Thực tế sẽ phân tích Tứ Trụ)
    hash_val = sum([ord(c) for c in name])
    elements = ["Kim", "Mộc", "Thủy", "Hỏa", "Thổ"]
    return elements[hash_val % 5]

def run_user_backtest(users):
    """
    Chạy Backtest và Học máy (cá nhân hóa) cho danh sách người chơi.
    """
    gym = AvatarEvolutionGym()
    
    # Giả lập danh sách tín hiệu dự báo của AI (Từ Tầng 3) trong 30 ngày qua
    historical_signals = [
        {"date": "2026-05-01", "stream": "de", "region": "MB", "numbers": ["15", "87"], "bet_amount": 20000, "actual_pnl": 50000},
        {"date": "2026-05-02", "stream": "lo", "region": "MN", "numbers": ["24", "49"], "bet_amount": 46000, "actual_pnl": -46000},
        {"date": "2026-05-03", "stream": "de", "region": "MB", "numbers": ["11", "66"], "bet_amount": 20000, "actual_pnl": 90000},
        {"date": "2026-05-04", "stream": "xien", "region": "MT", "numbers": ["35", "53"], "bet_amount": 10000, "actual_pnl": -10000},
    ]
    
    print("=========================================================")
    print("🔮 AVATAR BACKTESTER: ĐÁNH GIÁ HIỆU QUẢ CÁ NHÂN HÓA")
    print("=========================================================\n")
    
    for user in users:
        name = user['name']
        dob = user['dob']
        
        # Bước 1: Tính toán Bát tự
        missing_element = calculate_bazi_missing_element(name, dob)
        print(f"👤 Khách hàng: {name} (Sinh: {dob})")
        print(f"   => Phân tích Bát tự: Khuyết {missing_element.upper()}")
        
        # Bước 2: Chạy Backtest (Cho lịch sử tín hiệu đi qua màng lọc Tầng 5)
        total_bets = 0
        total_pnl = 0
        
        for sig in historical_signals:
            # Lọc tín hiệu cho riêng user này
            filtered = gym.filter_signals_for_user([sig], missing_element, daily_luck_score=1.0)
            
            if filtered:
                # Nếu có Allocate, tính PnL giả lập
                f_sig = filtered[0]
                total_bets += 1
                
                # Tính PnL dựa trên tỷ lệ vốn bị bóp bởi Tầng 5
                # Giả sử actual_pnl ban đầu là PnL của base_bet.
                ratio = f_sig["bet_amount"] / sig["bet_amount"] if sig["bet_amount"] > 0 else 0
                personalized_pnl = sig["actual_pnl"] * ratio
                total_pnl += personalized_pnl
                
        print(f"   => Kết quả Backtest: Vào {total_bets}/{len(historical_signals)} lệnh.")
        print(f"   => Lợi nhuận (PnL) cá nhân hóa: {total_pnl:,.0f} VND\n")

if __name__ == "__main__":
    # NƠI NHẬP DANH SÁCH NGƯỜI CHƠI ĐỂ HỆ THỐNG HỌC VÀ TEST
    test_users = [
        {"name": "Trần Kiên", "dob": "1990-05-15 08:30"},
        {"name": "Nguyễn Văn A", "dob": "1985-10-20 14:00"},
        {"name": "Lê Thị B", "dob": "2000-01-01 12:00"}
    ]
    
    run_user_backtest(test_users)
