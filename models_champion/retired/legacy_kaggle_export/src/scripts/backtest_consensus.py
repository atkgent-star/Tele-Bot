import json
import sys
import io
from sqlalchemy.orm import Session
from src.data.database import SessionLocal, DailyDraw
from src.strategy.vltk.consensus_router import ConsensusRouter
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def calculate_pnl(signals, actual_prizes):
    """
    Tính PnL dựa trên luật Top 2 (Allocate 2 số cuối của Giải Đặc Biệt)
    Hoặc Match (2 số cuối của tất cả 27 giải MB).
    Giả định: Allocate Match. 1 điểm = 23k, Hit = 80k.
    """
    # Lấy 2 số cuối của tất cả các giải
    actual_2d = [prize[-2:] for prize in actual_prizes if len(prize) >= 2]
    
    cost_per_number = 23  # 23k
    reward_per_hit = 80   # 80k
    
    total_cost = 0
    total_reward = 0
    hits = 0
    hit_numbers = []
    
    # Chỉ Allocate những con số có lệnh "BET"
    bet_signals = [s for s in signals if s["action"] == "BET"]
    
    for sig in bet_signals:
        num = sig["number"]
        total_cost += cost_per_number
        
        # Đếm số nháy (Có thể Hit nhiều nháy)
        nhay = actual_2d.count(num)
        if nhay > 0:
            hits += 1
            total_reward += reward_per_hit * nhay
            hit_numbers.append(f"{num}(x{nhay})")
            
    pnl = total_reward - total_cost
    return pnl, total_cost, total_reward, hits, hit_numbers

def run_backtest():
    db: Session = SessionLocal()
    print("🚀 BẮT ĐẦU BACKTEST GIAO TẬP (CONSENSUS) - LAYER 2")
    
    # Lấy những ngày đã có dữ liệu trong DailyDraw (Và có tín hiệu từ Vanly)
    # Vì Terminal của anh vừa cào được một ít từ tháng 6-9/2016 nên ta sẽ test khúc này
    draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
    
    total_days_tested = 0
    total_pnl = 0
    total_wins = 0
    total_bets = 0
    
    # Lấy user đầu tiên làm đại diện cá nhân hóa
    from src.data.database import SimulatedUser
    first_user = db.query(SimulatedUser).first()
    if not first_user:
        print("⚠️ Không tìm thấy User.")
        return
        
    user_hash = first_user.user_id_hash
    
    for draw in draws:
        date_str = draw.date
        
        # Gọi thuật toán Giao tập cho ngày này (MB)
        consensus_result = ConsensusRouter.calculate_consensus(
            db, date_str=date_str, region="MB", user_id_hash=user_hash, top_k=10
        )
        
        # Nếu chưa có cào data Vanly ngày này thì bỏ qua
        if not consensus_result:
            continue
            
        # Gán nhãn hành động (BET/OBSERVE/SKIP) dựa trên Confidence
        for p in consensus_result:
            if p["confidence"] >= 60:
                p["action"] = "BET"
            elif p["confidence"] >= 40:
                p["action"] = "OBSERVE"
            else:
                p["action"] = "SKIP"
            
        bet_signals = [s for s in consensus_result if s["action"] == "BET"]
        if not bet_signals:
            continue
            
        # Parse giải thưởng thực tế từ JSON dict (Giải quyết bug draw.prizes không tồn tại)
        prizes_dict = draw.get_all_prizes()
        actual_prizes = []
        for numbers in prizes_dict.values():
            for num in numbers:
                actual_prizes.append(num)
            
        # Tính PnL
        pnl, cost, reward, hits, hit_numbers = calculate_pnl(consensus_result, actual_prizes)
        
        total_days_tested += 1
        total_pnl += pnl
        total_bets += len(bet_signals)
        
        if hits > 0:
            total_wins += 1
            print(f"✅ {date_str} | Win {hits}/{len(bet_signals)} số! Lãi: {pnl}k | Các số Hit: {', '.join(hit_numbers)}")
        else:
            print(f"❌ {date_str} | Thua toàn tập! Lỗ: {pnl}k")
            
    if total_days_tested == 0:
        print("⚠️ Không tìm thấy tín hiệu nào đã được đồng bộ. Hãy chạy lệnh 'python -m src.scripts.sync_vanly_to_vltk' trước!")
    else:
        print("\n" + "="*50)
        print("📊 TỔNG KẾT BACKTEST:")
        print(f"Tổng số ngày trade: {total_days_tested}")
        print(f"Tổng số lệnh đã Allocate: {total_bets}")
        print(f"Tỷ lệ ngày Win: {round(total_wins/total_days_tested*100, 2)}% ({total_wins}/{total_days_tested})")
        print(f"💵 TỔNG PNL: {'+' if total_pnl > 0 else ''}{total_pnl}k VND")
        print("="*50)
        
    db.close()

if __name__ == "__main__":
    run_backtest()
