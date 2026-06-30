import json
import datetime
from sqlalchemy.orm import Session
from src.data.database import SessionLocal, DailyDraw, SimulatedUser
from src.strategy.vltk.consensus_router import ConsensusRouter
from src.strategy.vltk.portfolio_optimizer import PortfolioOptimizer

def evaluate_portfolio_wins(portfolio, actual_prizes, special_prize):
    """
    Đánh giá kết quả của từng vị thế (Match, Top 2, Combo) trong danh mục
    """
    actual_2d = [prize[-2:] for prize in actual_prizes if len(prize) >= 2]
    special_2d = special_prize[-2:] if special_prize and len(special_prize) >= 2 else None
    
    total_reward = 0
    hit_details = []
    
    for position in portfolio:
        num = position["number"]
        ptype = position["type"]
        bet_amount = position["bet_amount"]
        
        if ptype == "LO":
            # Đếm số match_hit Match
            nhay = actual_2d.count(num)
            if nhay > 0:
                reward = position["points"] * 80000 * nhay
                total_reward += reward
                hit_details.append(f"Match {num}(x{nhay}): +{round(reward/1000, 1)}k")
        
        elif ptype == "DE":
            # So giải đặc biệt
            if special_2d and num == special_2d:
                reward = bet_amount * 70 # Top 2 ăn 70
                total_reward += reward
                hit_details.append(f"Top 2 {num}: +{round(reward/1000, 1)}k")
                
        elif ptype == "XIEN_2":
            # So cả 2 con trong Combo
            num1, num2 = num.split("-")
            if num1 in actual_2d and num2 in actual_2d:
                reward = bet_amount * 10 # Combo 2 ăn 10
                total_reward += reward
                hit_details.append(f"Combo {num}: +{round(reward/1000, 1)}k")
     def run_portfolio_backtest(target_threshold=None):
    db: Session = SessionLocal()
    try:
        # Load Simulated User
        first_user = db.query(SimulatedUser).first()
        if not first_user:
            return None
        user_hash = first_user.user_id_hash
        
        # Lấy danh sách kết quả lottery draw
        draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
        if not draws:
            return None
            
        # Khởi tạo Vốn
        initial_capital = 10000000.0  # 10 triệu VND khởi điểm
        capital = initial_capital
        peak_capital = initial_capital
        max_drawdown = 0.0
        
        optimizer = PortfolioOptimizer(initial_capital=initial_capital, max_drawdown_limit=0.20)
        
        trade_days = 0
        winning_days = 0
        total_bets_placed = 0
        
        for draw in draws:
            date_str = draw.date
            
            # 1. Tính toán Giao Tập
            consensus_result = ConsensusRouter.calculate_consensus(
                db, date_str=date_str, region="MB", user_id_hash=user_hash, top_k=10
            )
            if not consensus_result:
                continue
                
            # Gán nhãn hành động dựa trên Threshold động
            for p in consensus_result:
                if p["confidence"] >= target_threshold:
                    p["action"] = "BET"
                elif p["confidence"] >= 40:
                    p["action"] = "OBSERVE"
                else:
                    p["action"] = "SKIP"
            
            # 2. Định tuyến danh mục vốn (Position Routing)
            portfolio_decision = optimizer.route_positions(consensus_result, capital)
            
            if portfolio_decision["action"] == "OBSERVE":
                continue
                
            portfolio = portfolio_decision["portfolio"]
            cost = portfolio_decision["total_bet_amount"]
            
            if not portfolio or cost == 0:
                continue
                
            # Đảm bảo đủ vốn để vào lệnh
            if cost > capital:
                scale_ratio = capital / cost
                for pos in portfolio:
                    pos["bet_amount"] = int(pos["bet_amount"] * scale_ratio)
                    pos["points"] = max(1, int(pos["points"] * scale_ratio))
                cost = sum(pos["bet_amount"] for pos in portfolio)
                
            # 3. Lấy giải thưởng thực tế
            try:
                prizes_dict = draw.get_all_prizes()
                actual_prizes = []
                for numbers in prizes_dict.values():
                    for num in numbers:
                        actual_prizes.append(num)
                special_prize = draw.special_prize
            except:
                continue
                
            # 4. Trừ tiền vốn đầu tư
            capital -= cost
            
            # 5. So kết quả Hit giải
            reward, hit_details = evaluate_portfolio_wins(portfolio, actual_prizes, special_prize)
            capital += reward
            
            # Cập nhật Max Drawdown
            if capital > peak_capital:
                peak_capital = capital
            current_dd = (peak_capital - capital) / peak_capital
            if current_dd > max_drawdown:
                max_drawdown = current_dd
                
            trade_days += 1
            total_bets_placed += len(portfolio)
            if reward > 0:
                winning_days += 1
                
        return {
            "threshold": target_threshold,
            "final_capital": capital,
            "pnl": capital - initial_capital,
            "pnl_pct": ((capital - initial_capital) / initial_capital) * 100,
            "win_rate": (winning_days / trade_days * 100) if trade_days > 0 else 0.0,
            "trade_days": trade_days,
            "total_bets": total_bets_placed,
            "max_drawdown": max_drawdown * 100
        }
    finally:
        db.close()

if __name__ == "__main__":
    print("🔮 ĐANG QUÉT THAM SỐ THRESHOLD TỐI ƯU CHO PORTFOLIO OPTIMIZER...")
    print("=" * 80)
    print(f"{'Threshold':<12}{'Trade Days':<12}{'Total Bets':<12}{'Win Rate %':<12}{'Max DD %':<12}{'Final Capital':<15}{'Net PnL':<12}")
    print("-" * 80)
    
    thresholds = [50.0, 55.0, 60.0, 65.0, 70.0, 75.0]
    best_run = None
    
    for ts in thresholds:
        res = run_portfolio_backtest(target_threshold=ts)
        if res:
            pnl_str = f"{round(res['pnl']/1000, 1)}k ({round(res['pnl_pct'], 1)}%)"
            print(f"{res['threshold']:<12.1f}{res['trade_days']:<12}{res['total_bets']:<12}{round(res['win_rate'], 2):<12}{round(res['max_drawdown'], 2):<12}{round(res['final_capital']/1000, 1):<15.1f}{pnl_str:<12}")
            
            if best_run is None or res['pnl'] > best_run['pnl']:
                best_run = res
                
    print("=" * 80)
    if best_run:
        print(f"🏆 NGƯỠNG TỐI ƯU NHẤT: {best_run['threshold']}%")
        print(f"  - Lợi nhuận ròng: {round(best_run['pnl']/1000, 1)}k VND ({round(best_run['pnl_pct'], 2)}%)")
        print(f"  - Max Drawdown: {round(best_run['max_drawdown'], 2)}%")
    print("=" * 80)
