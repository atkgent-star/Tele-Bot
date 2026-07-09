import sys
import os
sys.path.insert(0, '.')
import pandas as pd
import numpy as np
import xgboost as xgb
import glob

# 1. Get L1 Scores for today
from src.strategy.combo_score_exporter import ComboScoreExporter
exporter = ComboScoreExporter()

# Use inference mode to save memory
df_full = exporter.fe.build_dataset(region_code="MB", use_cache=True, mode="inference")
df_today = df_full[df_full['date'] == '2026-07-03'].copy()

base_models = exporter._find_base_models()
scores_df = df_today[["date", "number"]].copy()

X_infer = df_today.drop(columns=["date"], errors="ignore").copy()
targets = ["match_2_hits", "is_top_2", "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits", "is_inference", "is_winner"]
for t in targets:
    if t in X_infer.columns:
        X_infer = X_infer.drop(columns=[t])
        
X_infer = pd.get_dummies(X_infer).astype(float)

for model_path in base_models:
    parts = os.path.basename(model_path).split('_win_')
    col_name = parts[0].replace("MB_", "").replace("MN_", "").replace("MT_", "")
    
    if model_path.endswith(".json"):
        model = xgb.Booster()
        model.load_model(model_path)
        feats = model.feature_names
        if feats is not None:
            X_input = X_infer.reindex(columns=feats, fill_value=0.0)
        else:
            X_input = X_infer
        dmatrix = xgb.DMatrix(X_input)
        preds = model.predict(dmatrix)
    else:
        import joblib
        model = joblib.load(model_path)
        feats = getattr(model, "feature_names_in_", None)
        if feats is not None:
            X_input = X_infer.reindex(columns=feats, fill_value=0.0)
        else:
            X_input = X_infer
        preds = model.predict_proba(X_input)[:, 1]
        
    scores_df[f"score_{col_name}"] = preds

print("Got L1 Scores!")

# 2. Build pairs
score_cols = [c for c in scores_df.columns if c.startswith("score_")]
scores_df["mean_L1"] = scores_df[score_cols].mean(axis=1)

top_scores = scores_df.sort_values(["date", "mean_L1"], ascending=[True, False]).groupby("date").head(35)
top_scores = top_scores[["date", "number", "mean_L1"]]

pairs_df = pd.merge(top_scores, top_scores, on="date", suffixes=("_a", "_b"))
pairs_df = pairs_df[pairs_df["number_a"] < pairs_df["number_b"]].copy()
pairs_df = pairs_df.rename(columns={"number_a": "num_a", "number_b": "num_b"})

pairs_df["mean_score_a"] = pairs_df["mean_L1_a"]
pairs_df["mean_score_b"] = pairs_df["mean_L1_b"]
pairs_df["mean_pair"] = (pairs_df["mean_score_a"] + pairs_df["mean_score_b"]) / 2.0
pairs_df["min_pair"] = np.minimum(pairs_df["mean_score_a"], pairs_df["mean_score_b"])
pairs_df["max_pair"] = np.maximum(pairs_df["mean_score_a"], pairs_df["mean_score_b"])

cb2_df = pairs_df[["date", "num_a", "num_b", "mean_score_a", "mean_score_b", "mean_pair", "min_pair", "max_pair"]].copy()

# Add fake co_occur_30d just to make the model run if it needs it
cb2_df["co_occur_30d"] = 0.0
cb2_df["sum_mod_10"] = (cb2_df["num_a"] + cb2_df["num_b"]) % 10
cb2_df["is_double_head"] = (cb2_df["num_a"] // 10 == cb2_df["num_b"] // 10).astype(int)

# 3. Predict with the 3 Combo Champions
champ_files = [f for f in glob.glob("models_champion/*_combo2_win_*.json") if "_threshold" not in f]
print("Found champs:", champ_files)

for c_file in champ_files:
    model = xgb.Booster()
    model.load_model(c_file)
    feats = model.feature_names
    
    X_input = cb2_df.drop(columns=["date", "num_a", "num_b"]).copy()
    if feats is not None:
        X_input = X_input.reindex(columns=feats, fill_value=0.0)
        
    preds = model.predict(xgb.DMatrix(X_input))
    cb2_df[f"pred_{os.path.basename(c_file)}"] = preds

for c_file in champ_files:
    col = f"pred_{os.path.basename(c_file)}"
    top3 = cb2_df.sort_values(col, ascending=False).head(3)
    print(f"\n--- {os.path.basename(c_file)} ---")
    for _, r in top3.iterrows():
        print(f"Combo: {int(r['num_a']):02d} - {int(r['num_b']):02d} | Score: {r[col]:.4f}")
