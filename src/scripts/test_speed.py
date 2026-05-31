import asyncio
import time
from datetime import date, timedelta, datetime
from src.data.database import SessionLocal, DailyDraw
from src.strategy.statistical_strategy import StatisticalStrategy
from src.astro.astro_synthesis import AstroSynthesisLite
from src.backtest.sequence_backtester import SequenceBacktester

async def main():
    print("Preloading data from DB...")
    db = SessionLocal()
    draws = db.query(DailyDraw).order_by(DailyDraw.date.desc()).limit(362).all()
    db.close()
    
    dates_to_test = [d.date for d in draws]
    dates_to_test.reverse() # Oldest to newest
    
    print(f"Testing speed over {len(dates_to_test)} days...")
    
    start_time = time.time()
    
    history_data = []
    
    # Simulate Optuna trial
    for i, target_date_str in enumerate(dates_to_test[90:]): # skip first 90 days to have history
        strategy = StatisticalStrategy(history_days=90)
        analysis = strategy.analyze(target_date=target_date_str, gan_threshold=25)
        top_candidates = analysis.get("top_candidates", [])
        
        target_dt = datetime.fromisoformat(target_date_str).replace(hour=18, minute=15)
        astro_res = await AstroSynthesisLite.calculate(target_dt)
        boost_map = astro_res["boost_map"]
        
        WEIGHT_STAT = 0.6
        WEIGHT_ASTRO = 0.4
        
        for candidate in top_candidates:
            num = candidate["number"]
            last_digit = int(num[-1])
            astro_boost = boost_map.get(last_digit, 0)
            astro_score = 50 + (astro_boost * 2)
            final_score = candidate["stat_score"] * WEIGHT_STAT + astro_score * WEIGHT_ASTRO
            candidate["final_score"] = final_score
            
        sorted_candidates = sorted(top_candidates, key=lambda x: x.get("final_score", 0), reverse=True)
        top_numbers = [c["number"] for c in sorted_candidates]
        if len(top_numbers) < 5: top_numbers = ["12", "45", "89", "06", "34"]
        
        broad_preds = top_numbers[:5]
        exact_preds = top_numbers[:2]
        
        # We don't need triple/quad for speed test if we just want to measure base loop
        day_data = {
            "date": target_date_str,
            "results": {}, # Need actual results to backtest
            "broad_matches": broad_preds,
            "exact_matches": exact_preds
        }
        history_data.append(day_data)
        
    end_time = time.time()
    print(f"Time taken to generate predictions for {len(history_data)} days: {end_time - start_time:.2f} seconds")

if __name__ == "__main__":
    asyncio.run(main())
