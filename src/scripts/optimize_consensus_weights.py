import json
import optuna
from sqlalchemy.orm import Session
from src.data.database import SessionLocal, DailyDraw, VLTKSignal, UserVLTKSignal, SimulatedUser
from src.strategy.vltk.consensus_router import ConsensusRouter
from collections import defaultdict

# Tắt log rác của optuna
optuna.logging.set_verbosity(optuna.logging.WARNING)

def calculate_pnl(signals, actual_prizes):
    actual_2d = [prize[-2:] for prize in actual_prizes if len(prize) >= 2]
    cost_per_number = 23
    reward_per_hit = 80
    
    total_cost = 0
    total_reward = 0
    hits = 0
    
    bet_signals = [s for s in signals if s["action"] == "BET"]
    for sig in bet_signals:
        num = sig["number"]
        total_cost += cost_per_number
        nhay = actual_2d.count(num)
        if nhay > 0:
            hits += 1
            total_reward += reward_per_hit * nhay
            
    pnl = total_reward - total_cost
    return pnl, total_cost, total_reward, hits

def run_simulation(db, user_hash, draws, weights):
    # Thay thế tạm thời trọng số của ConsensusRouter
    ConsensusRouter.ENGINE_WEIGHTS = weights
    
    total_pnl = 0
    total_bets = 0
    total_wins = 0
    total_days = 0
    
    for draw in draws:
        date_str = draw.date
        consensus_result = ConsensusRouter.calculate_consensus(
            db, date_str=date_str, region="MB", user_id_hash=user_hash, top_k=10
        )
        
        if not consensus_result:
            continue
            
        # Gán nhãn hành động dựa trên Confidence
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
            
        try:
            prizes_dict = draw.get_all_prizes()
            actual_prizes = []
            for numbers in prizes_dict.values():
                for num in numbers:
                    actual_prizes.append(num)
        except:
            continue
            
        pnl, cost, reward, hits = calculate_pnl(consensus_result, actual_prizes)
        total_pnl += pnl
        total_bets += len(bet_signals)
        total_days += 1
        if hits > 0:
            total_wins += 1
            
    return total_pnl, total_bets, total_wins, total_days

def objective(trial):
    # Tạo không gian tìm kiếm trọng số [0.0, 3.0] cho 8 Engines
    weights = {
        "NUM": trial.suggest_float("NUM", 0.0, 3.0),
        "WX": trial.suggest_float("WX", 0.0, 3.0),
        "MH": trial.suggest_float("MH", 0.0, 3.0),
        "IC": trial.suggest_float("IC", 0.0, 3.0),
        "LS": trial.suggest_float("LS", 0.0, 3.0),
        "BZ-Time": trial.suggest_float("BZ-Time", 0.0, 3.0),
        "QM-Time": trial.suggest_float("QM-Time", 0.0, 3.0),
        "MH-Time": trial.suggest_float("MH-Time", 0.0, 3.0),
    }
    
    db = SessionLocal()
    draws = db.query(DailyDraw).all()
    first_user = db.query(SimulatedUser).first()
    user_hash = first_user.user_id_hash
    
    pnl, total_bets, total_wins, total_days = run_simulation(db, user_hash, draws, weights)
    db.close()
    
    # Chúng ta muốn tối đa hóa PnL, đồng thời phạt nếu không Allocate lệnh nào
    if total_bets < 100:
        return -999999
        
    return pnl

def optimize():
    print("🔮 ĐANG TỐI ƯU HÓA TRỌNG SỐ CHO 8 ENGINES QUA OPTUNA...")
    study = optuna.create_study(direction="maximize")
    study.optimize(objective, n_trials=50) # Chạy 50 vòng lặp tìm trọng số tối ưu
    
    print("\n" + "="*50)
    print("🏆 BỘ TRỌNG SỐ TỐI ƯU NHẤT:")
    best_weights = study.best_params
    for engine, val in best_weights.items():
        print(f"  - {engine}: {round(val, 3)}")
    print(f"💵 PnL Ước Tính Sau Tối Ưu: {study.best_value}k VND")
    print("="*50)
    
    # Ghi đè vào file cấu hình hoặc cập nhật trực tiếp vào router
    print("\n✍️ Đang cập nhật trọng số mới vào ConsensusRouter...")
    # Cập nhật code của ConsensusRouter bằng cách chỉnh sửa trực tiếp (hoặc lưu config)
    # Để đơn giản và nhanh gọn, ta sẽ Top xuất lưu vào file cấu hình.

if __name__ == "__main__":
    optimize()
