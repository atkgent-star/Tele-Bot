import sys
import io

# Ép stdout xuất ra UTF-8 để hiển thị được Emoji trên cmd/powershell
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import asyncio
import optuna
import logging
from datetime import datetime
from src.data.database import SessionLocal, DailyDraw
from src.strategy.statistical_strategy import StatisticalStrategy
from src.astro.astro_synthesis import AstroSynthesisLite
from src.backtest.sequence_backtester import SequenceBacktester

logging.basicConfig(level=logging.WARNING) # Ẩn bớt log để Optuna in kết quả cho rõ

def get_historical_dates():
    db = SessionLocal()
    draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
    db.close()
    return [d.date for d in draws], {d.date: d.get_all_prizes() for d in draws}

DATES_LIST, DAILY_RESULTS = get_historical_dates()

async def run_single_trial(params, test_dates):
    """Chạy 1 kịch bản Backtest với bộ tham số cho trước."""
    history_data = []
    AstroSynthesisLite.load_cache()
    
    for date_str in test_dates:
        # Tầng 1: Thống kê nâng cao (6 tín hiệu)
        strategy = StatisticalStrategy(history_days=params['history_days'])
        analysis = strategy.analyze(
            target_date=date_str,
            gan_threshold=params['gan_threshold'],
            hot_window=params['hot_window'],
            w_freq=params['w_freq'],
            w_hot=params['w_hot'],
            w_gan=params['w_gan'],
            w_pairs=params['w_pairs'],
            w_headtail=params['w_headtail'],
            w_streak=params['w_streak']
        )
        top_candidates = analysis.get("top_candidates", [])
        
        # Tầng 2: Huyền học (Cache)
        target_dt = datetime.fromisoformat(date_str).replace(hour=18, minute=15)
        astro_res = await AstroSynthesisLite.calculate(target_dt)
        boost_map = astro_res["boost_map"]
        
        # Tầng 3: Ensemble
        weight_stat = params['weight_stat']
        weight_astro = round(1.0 - weight_stat, 2)
        
        for candidate in top_candidates:
            num = candidate["number"]
            last_digit = int(num[-1])
            astro_boost = boost_map.get(last_digit, 0)
            astro_score = 50 + (astro_boost * 2)
            final_score = candidate["stat_score"] * weight_stat + astro_score * weight_astro
            candidate["final_score"] = final_score
            
        sorted_candidates = sorted(top_candidates, key=lambda x: x.get("final_score", 0), reverse=True)
        top_numbers = [c["number"] for c in sorted_candidates]
        if len(top_numbers) < 5: top_numbers = ["12", "45", "89", "06", "34"]
        
        broad_preds = top_numbers[:5]
        exact_preds = top_numbers[:2]
        
        # Combo 2 (chỉ 1 cặp mạnh nhất, không rải mồi)
        cross_2 = [[broad_preds[0], broad_preds[1]]] if len(broad_preds) >= 2 else []
        
        history_data.append({
            "date": date_str,
            "results": DAILY_RESULTS[date_str],
            "broad_matches": broad_preds,
            "exact_matches": exact_preds,
            "triple_matches": [],
            "quad_matches": [],
            "cross_matches_2": cross_2,
            "cross_matches_3": [],
            "cross_matches_4": []
        })
        
    return SequenceBacktester.run_backtest_series(history_data)


async def objective(trial):
    """Hàm mục tiêu cho Optuna — TỐI ĐA HÓA PnL."""
    
    # === KHÔNG GIAN SIÊU THAM SỐ (Search Space) ===
    
    # Tham số cấu trúc
    history_days = trial.suggest_int('history_days', 30, 150, step=10)
    hot_window = trial.suggest_int('hot_window', 3, 14)
    gan_threshold = trial.suggest_int('gan_threshold', 10, 35)
    
    # Trọng số giữa Stat vs Astro (Tầng 3)
    weight_stat = trial.suggest_float('weight_stat', 0.5, 1.0, step=0.05)
    
    # Trọng số 6 tín hiệu bên trong Tầng 1 (Internal Signal Weights)
    w_freq = trial.suggest_float('w_freq', 0.05, 0.50, step=0.05)
    w_hot = trial.suggest_float('w_hot', 0.05, 0.40, step=0.05)
    w_gan = trial.suggest_float('w_gan', 0.0, 0.30, step=0.05)
    w_pairs = trial.suggest_float('w_pairs', 0.0, 0.30, step=0.05)
    w_headtail = trial.suggest_float('w_headtail', 0.0, 0.20, step=0.05)
    w_streak = trial.suggest_float('w_streak', 0.0, 0.30, step=0.05)
    
    params = {
        'history_days': history_days,
        'hot_window': hot_window,
        'gan_threshold': gan_threshold,
        'weight_stat': weight_stat,
        'w_freq': w_freq,
        'w_hot': w_hot,
        'w_gan': w_gan,
        'w_pairs': w_pairs,
        'w_headtail': w_headtail,
        'w_streak': w_streak
    }
    
    test_dates = DATES_LIST[150:]
    report = await run_single_trial(params, test_dates)
    
    # Chỉ tối ưu PnL của Match (mode sinh lời tốt nhất)
    lo_pnl = report["summary"]["broad"]["pnl"]
    return lo_pnl


def run_optimization(n_trials=30):
    print("="*60)
    print("🧠 AI OPTIMIZER v2 (6 SIGNALS + OPTUNA) - SPRINT 3")
    print(f"   Đang chạy {n_trials} kịch bản trên {len(DATES_LIST)} ngày data...")
    print("="*60)
    
    study = optuna.create_study(direction='maximize', study_name="DinhSo_v2")
    func = lambda trial: asyncio.run(objective(trial))
    study.optimize(func, n_trials=n_trials)
    
    # === KẾT QUẢ ===
    print("\n" + "="*60)
    print("🏆 KẾT QUẢ TỐI ƯU HÓA")
    print("="*60)
    best = study.best_trial
    print(f"PnL Match Tốt Nhất: {best.value:,} Units")
    print("Bộ tham số:")
    for key, value in best.params.items():
        print(f"  + {key}: {value}")
    
    # === BÁO CÁO CHI TIẾT ===
    print("\n" + "="*60)
    print("📊 BÁO CÁO CHI TIẾT CỦA CẤU HÌNH TỐT NHẤT")
    print("="*60)
    
    test_dates = DATES_LIST[150:]
    report = asyncio.run(run_single_trial(best.params, test_dates))
    summary = report["summary"]
    
    mode_names = {
        "broad": "Match (Broad)",
        "exact": "Top 2 (Exact)",
        "cross_2": "Combo 2"
    }
    
    for mode_key, mode_title in mode_names.items():
        s = summary.get(mode_key)
        if s and s["trades"] > 0:
            color = "🟢" if s["pnl"] > 0 else ("🔴" if s["pnl"] < 0 else "⚪")
            print(f"- {mode_title}:")
            print(f"    Win Rate: {s['win_rate']}% ({s['wins']}/{s['trades']} ngày)")
            print(f"    Đầu tư  : {s['total_bet']:,} Units")
            print(f"    Doanh thu: {s['total_revenue']:,} Units")
            print(f"    PnL     : {s['pnl']:,} Units {color}")
            print("-" * 40)
    
    total_pnl = report["total_pnl_all_strategies"]
    color = "🟢" if total_pnl > 0 else ("🔴" if total_pnl < 0 else "⚪")
    print("="*60)
    print(f"💰 TỔNG PnL: {total_pnl:,} Units {color}")
    print("="*60)

if __name__ == "__main__":
    # Tăng lên 1000 vòng để lùng sục Chén Thánh qua đêm
    run_optimization(n_trials=1000)
