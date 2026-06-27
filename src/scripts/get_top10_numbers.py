import os
import sys
import io
import glob
import json
import pandas as pd
import xgboost as xgb

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer
from src.scripts.report_top10_experts import adapt_dmatrix_for_model

def main():
    fe = FeatureEngineer()
    
    # Load feature structures and datasets
    df_raw = fe.build_dataset(region_code="MB", use_cache=False)
    X_raw = df_raw.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner'], errors='ignore')
    X_train_cols = pd.get_dummies(X_raw).columns

    df_infer = fe.build_dataset(region_code="MB", mode="inference", use_cache=False)
    if df_infer.empty:
        print("❌ Lỗi: Không có dữ liệu Inference.")
        return
        
    infer_date = df_infer['date'].iloc[0]
    X_infer_raw = df_infer.drop(columns=['date', 'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2', 'number', 'is_winner', 'is_inference'], errors='ignore')
    X_infer = pd.get_dummies(X_infer_raw)
    X_infer = X_infer.reindex(columns=X_train_cols, fill_value=0)

    df_infer_today = df_infer[df_infer['date'] == infer_date].copy()
    X_infer_today = X_infer.loc[df_infer_today.index]

    # Find champion models
    model_files = glob.glob("models_champion/*_win_*.json")
    models_info = []
    
    for f in model_files:
        if "allocation_rules" in f: continue
        try:
            pnl_str = f.split("_win_")[-1].replace(".json", "")
            test_pnl = int(pnl_str)
            parts = os.path.basename(f).split('_')
            champ_id = parts[1]
            models_info.append({'file': f, 'pnl': test_pnl})
        except: pass

    # Get top 10 models by PnL
    models_info = sorted(models_info, key=lambda x: x['pnl'], reverse=True)[:10]

    # Initialize a dict to store probabilities for each number (00 to 99)
    num_probs = {num: [] for num in range(100)}

    for info in models_info:
        model = xgb.Booster()
        model.load_model(info['file'])
        preds = model.predict(adapt_dmatrix_for_model(X_infer_today, model))
        df_infer_today['proba'] = preds
        
        for _, r in df_infer_today.iterrows():
            num = int(r['number'])
            proba = float(r['proba'])
            num_probs[num].append(proba)

    # Calculate average probability and min/max for each number
    results = []
    for num, probs in num_probs.items():
        if probs:
            avg_prob = sum(probs) / len(probs)
            max_prob = max(probs)
            min_prob = min(probs)
            results.append({
                'number': num,
                'avg_prob': avg_prob,
                'max_prob': max_prob,
                'min_prob': min_prob
            })

    # Sort by average probability descending
    results = sorted(results, key=lambda x: x['avg_prob'], reverse=True)

    print(f"RESULTS_JSON_START")
    print(json.dumps({"date": infer_date, "top_10": results[:10]}, ensure_ascii=False))
    print(f"RESULTS_JSON_END")

if __name__ == "__main__":
    main()
