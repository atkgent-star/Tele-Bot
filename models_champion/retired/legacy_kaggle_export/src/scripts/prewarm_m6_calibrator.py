import sqlite3
import json
import pickle
import os
import sys
import pandas as pd
import numpy as np
import optuna
from datetime import datetime
from collections import defaultdict
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
log = logging.getLogger("M6_Calibrator")

# Fix unicode error in Windows console
try:
    sys.stdout.reconfigure(encoding='utf-8')
except:
    pass

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.vltk.meihua_engine import MeihuaEngine
from src.strategy.vltk.iching_engine import IchingEngine
from src.strategy.vltk.wuxing_engine import WuxingEngine

DB_PATH = "dinhso.db"
CACHE_PATH = "cache/m6_prewarm_state.pkl"

def get_historical_data(days=1000):
    if not os.path.exists(DB_PATH):
        log.error("Database not found!")
        return pd.DataFrame()
        
    conn = sqlite3.connect(DB_PATH)
    query = """
        SELECT date, all_prizes, special_prize
        FROM daily_draws
        ORDER BY date ASC
    """
    df = pd.read_sql(query, conn)
    conn.close()
    
    return df.tail(days).reset_index(drop=True)

def simulate_window(df: pd.DataFrame, target_month: str, window_size: int) -> tuple:
    """
    Simulate performance of engines using a specific lookback window_size.
    We test this window_size on the validation period (e.g., the month before target_month).
    """
    # Extract year-month
    df['ym'] = df['date'].apply(lambda x: x[:7])
    
    # Validation data is the month prior to target_month (simple proxy for Walk-Forward)
    # To truly be Walk-Forward, we should pick a val_month < target_month
    val_df = df[df['ym'] < target_month].tail(30).reset_index(drop=True) # last 30 days before target
    train_df = df[df['date'] < val_df['date'].iloc[0] if not val_df.empty else target_month].tail(window_size).reset_index(drop=True)
    
    if val_df.empty or train_df.empty:
        return 0.0, 0.0 # No data
        
    # Baseline weights based on window_size training
    hits_record = {'MH': 0, 'IC': 0, 'WX': 0}
    total_record = {'MH': 0, 'IC': 0, 'WX': 0}
    
    # 1. Mồi dữ liệu (Train window)
    for i in range(1, len(train_df)):
        prev_special = str(train_df.loc[i-1, 'special_prize'])
        try: today_prizes = json.loads(train_df.loc[i, 'all_prizes'])
        except: today_prizes = eval(train_df.loc[i, 'all_prizes']) if isinstance(train_df.loc[i, 'all_prizes'], str) else train_df.loc[i, 'all_prizes']
            
        all_winning_2d = [str(num_str)[-2:] if len(str(num_str)) >= 2 else f"{int(num_str):02d}" 
                          for prize_list in today_prizes.values() for num_str in prize_list]
                          
        predictions = {
            'MH': MeihuaEngine.generate_signals(prev_special).get('signals', []),
            'IC': IchingEngine.generate_signals(prev_special).get('signals', []),
            'WX': WuxingEngine.generate_signals(prev_special).get('signals', [])
        }
        
        for engine, preds in predictions.items():
            total_record[engine] += 1
            if any(str(p)[-2:] in all_winning_2d for p in preds):
                hits_record[engine] += 1
                
    # Calculate initial weights
    weights = {}
    for engine in ['MH', 'IC', 'WX']:
        if total_record[engine] > 0:
            weights[engine] = hits_record[engine] / total_record[engine]
        else:
            weights[engine] = 0.0
            
    # 2. Đánh giá (Val window) - Giả lập Allocate lệnh dùng weights
    daily_returns = []
    total_bets = 0
    total_wins = 0
    
    for i in range(1, len(val_df)):
        prev_special = str(val_df.loc[i-1, 'special_prize'])
        try: today_prizes = json.loads(val_df.loc[i, 'all_prizes'])
        except: today_prizes = eval(val_df.loc[i, 'all_prizes']) if isinstance(val_df.loc[i, 'all_prizes'], str) else val_df.loc[i, 'all_prizes']
            
        all_winning_2d = [str(num_str)[-2:] if len(str(num_str)) >= 2 else f"{int(num_str):02d}" 
                          for prize_list in today_prizes.values() for num_str in prize_list]
                          
        predictions = {
            'MH': MeihuaEngine.generate_signals(prev_special).get('signals', []),
            'IC': IchingEngine.generate_signals(prev_special).get('signals', []),
            'WX': WuxingEngine.generate_signals(prev_special).get('signals', [])
        }
        
        daily_cost = 0
        daily_revenue = 0
        
        for engine, preds in predictions.items():
            # Chỉ theo engine nếu weight > 0.40 (tỷ lệ thắng tốt)
            if weights[engine] > 0.40:
                for p in preds:
                    daily_cost += 1 # 1 lệnh
                    total_bets += 1
                    if str(p)[-2:] in all_winning_2d:
                        hits = all_winning_2d.count(str(p)[-2:])
                        daily_revenue += hits * 4 # Giả định payout 1 ăn 4 (Net ratio)
                        total_wins += 1
                        
        if daily_cost > 0:
            daily_returns.append((daily_revenue - daily_cost) / daily_cost)
        else:
            daily_returns.append(0)
            
    win_rate = total_wins / max(1, total_bets)
    
    if len(daily_returns) > 0 and np.std(daily_returns) > 0:
        sharpe = np.mean(daily_returns) / np.std(daily_returns) * np.sqrt(30)
    else:
        sharpe = -1.0
        
    return win_rate, sharpe

def build_historical_window_matrix():
    log.info("🚀 [M6 MLOps] KÍCH HOẠT WALK-FORWARD OPTUNA CHO M6 CALIBRATOR")
    df = get_historical_data(1000)
    if df.empty:
        return
        
    df['ym'] = df['date'].apply(lambda x: x[:7])
    unique_months = sorted(df['ym'].unique())
    
    # Chỉ tính cho 6 tháng gần nhất để mồi (Cold Start)
    target_months = unique_months[-6:] 
    
    historical_window_matrix = {}
    
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    
    for month in target_months:
        log.info(f"🔍 Đang chạy Walk-Forward Optimize cho tháng: {month}")
        
        # Chỉ dùng data TRƯỚC tháng `month` (Zero-Leakage)
        allowed_df = df[df['ym'] < month].reset_index(drop=True)
        if len(allowed_df) < 100:
            log.warning(f"   => Dữ liệu trước {month} quá ít. Bỏ qua.")
            historical_window_matrix[month] = 30 # Default
            continue
            
        def objective(trial):
            # Window size từ 7 ngày đến 180 ngày
            window_size = trial.suggest_int('window_size', 7, 180)
            win_rate, sharpe = simulate_window(allowed_df, month, window_size)
            return win_rate, sharpe
            
        study = optuna.create_study(directions=["maximize", "maximize"])
        study.optimize(objective, n_trials=30) # 30 trials per month
        
        # Lấy kết quả Pareto Front tốt nhất (ưu tiên Sharpe)
        best_trials = study.best_trials
        if not best_trials:
            best_window = 30
        else:
            # Chọn trial có Sharpe lớn nhất trong tập Pareto
            best_trial = max(best_trials, key=lambda t: t.values[1])
            best_window = best_trial.params['window_size']
            
        historical_window_matrix[month] = best_window
        log.info(f"   ✅ [Zero-Leakage] Tháng {month} -> Optimal Window: {best_window} ngày (WinRate={best_trial.values[0]:.2f}, Sharpe={best_trial.values[1]:.2f})")
        
    os.makedirs('cache', exist_ok=True)
    with open(CACHE_PATH, 'wb') as f:
        pickle.dump(historical_window_matrix, f)
        
    log.info(f"💾 Đã lưu Historical Window Matrix vào: {CACHE_PATH}")
    log.info(f"Matrix: {historical_window_matrix}")
    
def get_current_optimal_window(date_str: str) -> int:
    """Tra cứu Ma trận để lấy Window an toàn theo thời gian thực (Zero Leakage)"""
    ym = date_str[:7]
    try:
        with open(CACHE_PATH, 'rb') as f:
            matrix = pickle.load(f)
        # Lấy tháng gần nhất <= ym
        valid_months = [m for m in matrix.keys() if m <= ym]
        if valid_months:
            return matrix[max(valid_months)]
    except:
        pass
    return 30 # Default Fallback

if __name__ == "__main__":
    build_historical_window_matrix()
