import pandas as pd
import xgboost as xgb
from src.scripts.ml_inference_runner import load_best_model, adapt_dmatrix_for_model
from src.strategy.feature_engineer import FeatureEngineer
from src.strategy.evolutionary_gym import PAYOUT_CONFIG
import json

def run():
    model = load_best_model('xgb_ensemble_v2')
    fe = FeatureEngineer()
    df_raw = fe.build_dataset(region_code='MB')
    X_raw = df_raw.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner'], errors='ignore')
    X = pd.get_dummies(X_raw)
    
    df_raw['proba_ensemble'] = model.predict(adapt_dmatrix_for_model(X, model))
    
    config = PAYOUT_CONFIG['MB']
    
    max_profit = 0
    best_day_info = {}
    
    for date_str in sorted(df_raw['date'].unique()):
        day_data = df_raw[df_raw['date'] == date_str]
        top5 = day_data.sort_values(by='proba_ensemble', ascending=False).head(5)
        
        daily_cost = 0
        daily_rev = 0
        bets = []
        
        for _, row in top5.iterrows():
            if row['proba_ensemble'] >= 0.33:
                daily_cost += config['lo_cost']
                hits = row['match_2_hits']
                if hits > 0:
                    daily_rev += hits * config['lo_payout']
                bets.append({
                    "number": str(row['number']), 
                    "proba": float(row['proba_ensemble']), 
                    "hits": int(hits)
                })
                
        profit = daily_rev - daily_cost
        if profit > max_profit:
            max_profit = profit
            best_day_info = {
                "date": date_str,
                "profit": profit,
                "cost": daily_cost,
                "bets": bets
            }
            
    with open("best_day_stats.json", "w") as f:
        json.dump(best_day_info, f, indent=4)
    print("Done")

if __name__ == '__main__':
    run()
