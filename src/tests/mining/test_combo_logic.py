import pytest
from src.mining.matrix_cross_reference import calculate_combo_bets_wins

def test_combo_logic_basic():
    # Giả lập 1 rổ số với các số và số lượt consensus (phiếu bầu)
    basket_counts = {
        "01": 2, # Được 2 engine chốt
        "05": 3, # Được 3 engine chốt
        "10": 2, # Được 2 engine chốt
        "99": 1  # Bị loại vì chỉ 1 engine
    }
    all_lo_2d = ["01", "05", "20", "30"] # Hôm nay Match về 01 và 05
    
    # 01, 05, 10 đều >= 2 votes -> C(3, 2) = 3 cặp combo
    # Cặp Hit: (01, 05) -> 1 win
    bets, wins = calculate_combo_bets_wins(basket_counts, all_lo_2d)
    
    assert bets == 3
    assert wins == 1

def test_combo_logic_auto_increase_min_cons():
    # Rổ số có quá nhiều số được 2 phiếu bầu
    # MAX_COMBO2 = 20 -> Nếu lấy C(N, 2) <= 20 thì N lớn nhất là 6
    # Nếu có 7 số được 2 phiếu -> C(7, 2) = 21 -> Bị nổ chi phí, phải tăng min_cons lên 3
    
    basket_counts = {
        f"{i:02d}": 2 for i in range(1, 10) # 9 số có 2 votes
    }
    # Thêm 5 số có 3 votes
    for i in range(10, 15):
        basket_counts[f"{i:02d}"] = 3
        
    all_lo_2d = ["10", "11", "20"]
    
    bets, wins = calculate_combo_bets_wins(basket_counts, all_lo_2d)
    
    # Ở min_cons=2, có 14 số -> C(14, 2) = 91 (Vượt 20)
    # Tăng min_cons=3, có 5 số -> C(5, 2) = 10 (Thỏa mãn <= 20)
    # 5 số có 3 votes: 10, 11, 12, 13, 14
    # Pairs từ 5 số này có (10, 11) cùng nằm trong all_lo_2d -> 1 win
    
    assert bets == 10
    assert wins == 1

def test_combo_logic_cap_max_consensus():
    # Trường hợp không thể nào thỏa mãn <= 20 dù min_cons > 10 (ví dụ rất hiếm)
    basket_counts = {
        f"{i:02d}": 11 for i in range(1, 10) # 9 số đều có 11 votes
    }
    all_lo_2d = ["01", "02"]
    
    # Hàm sẽ break khi min_cons > 10 và lấy tất cả, lúc này N=9 -> C(9, 2) = 36 bets
    bets, wins = calculate_combo_bets_wins(basket_counts, all_lo_2d)
    
    assert bets == 36
    assert wins == 1 # cặp (01, 02)
