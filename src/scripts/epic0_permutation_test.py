import os
import sys
import json
import pandas as pd
import numpy as np
from datetime import datetime
from xgboost import XGBClassifier
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import roc_auc_score
import logging

# Ensure project root is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def evaluate_model(X, y, tscv):
    auc_scores = []
    
    # We use a shallow model to prevent overfitting and speed up permutations
    model = XGBClassifier(
        n_estimators=50,
        max_depth=3,
        learning_rate=0.1,
        eval_metric='logloss',
        use_label_encoder=False,
        random_state=42,
        n_jobs=1
    )
    
    for train_idx, test_idx in tscv.split(X):
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        
        if y_train.nunique() < 2 or y_test.nunique() < 2:
            continue
            
        model.fit(X_train, y_train)
        preds = model.predict_proba(X_test)[:, 1]
        auc = roc_auc_score(y_test, preds)
        auc_scores.append(auc)
        
    return np.mean(auc_scores) if auc_scores else 0.5

def run_permutation_test(target_cols=['is_top_2', 'match_2_hits'], n_permutations=10):
    logger.info("Loading feature matrix...")
    df = FeatureEngineer.build_dataset(mode='train', use_cache=True)
    
    if df.empty:
        logger.error("Empty dataframe returned by FeatureEngineer.")
        return
        
    # Sort by date for TimeSeriesSplit
    df = df.sort_values(by='date').reset_index(drop=True)
    
    # Take the last 100,000 rows (~3 years) to speed up testing
    if len(df) > 100000:
        df = df.tail(100000).reset_index(drop=True)
    
    exclude_cols = ['date', 'number', 'is_inference', 'match_2_hits', 'match_2_hits_next_3_days', 
                    'is_top_2', 'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits', '_top_signal_5d']
    
    features = [c for c in df.columns if c not in exclude_cols]
    
    X = df[features].fillna(0)
    for col in X.select_dtypes(include=['object', 'category']).columns:
        X[col] = X[col].astype('category').cat.codes
        
    tscv = TimeSeriesSplit(n_splits=3)
    
    results_dict = {}
    signal_verdicts = []
    
    for target in target_cols:
        logger.info(f"\n--- Running Permutation Test for {target} ---")
        y = df[target].fillna(0).astype(int)
        
        if y.nunique() > 2:
            y = (y > 0).astype(int)
            
        logger.info("Calculating Real Score (AUC)...")
        real_score = evaluate_model(X, y, tscv)
        logger.info(f"Real AUC: {real_score:.4f}")
        
        logger.info(f"Calculating Permutation Scores ({n_permutations} shuffles)...")
        perm_scores = []
        for i in range(n_permutations):
            # Shuffle targets while keeping X intact
            y_shuffled = pd.Series(np.random.permutation(y))
            score = evaluate_model(X, y_shuffled, tscv)
            perm_scores.append(score)
            
            if (i+1) % 5 == 0:
                logger.info(f"  Completed {i+1}/{n_permutations} shuffles")
                
        p_value = np.mean([1 if s >= real_score else 0 for s in perm_scores])
        logger.info(f"Permutation p-value: {p_value:.4f}")
        
        if p_value < 0.05:
            verdict = "SIGNAL_DETECTED"
        elif p_value <= 0.15:
            verdict = "INCONCLUSIVE"
        else:
            verdict = "NO_SIGNAL"
            
        logger.info(f"Verdict for {target}: {verdict}")
        
        signal_verdicts.append(p_value)
        results_dict[target] = {
            "real_auc": float(real_score),
            "mean_perm_auc": float(np.mean(perm_scores)),
            "p_value": float(p_value),
            "verdict": verdict
        }
        
    # Determine Overall Verdict
    min_p_value = min(signal_verdicts)
    if min_p_value < 0.05:
        overall_verdict = "SIGNAL_DETECTED"
        unlocked = ["Epic 3: Hierarchical 2-Stage", "Epic 4: CMA-ES Evolutionary Gym", "Epic 9: Cross-Stream Portfolio"]
        paused = []
    elif min_p_value <= 0.15:
        overall_verdict = "INCONCLUSIVE"
        unlocked = ["Epic 7: Feature Intelligence (Interaction Features)"]
        paused = ["Epic 3", "Epic 4", "Epic 9"]
    else:
        overall_verdict = "NO_SIGNAL"
        unlocked = []
        paused = ["Epic 2", "Epic 3", "Epic 4", "Epic 5", "Epic 9", "Epic 10"]
        
    report = {
        "run_at": datetime.now().isoformat(),
        "n_permutations": n_permutations,
        "streams_tested": target_cols,
        "results": results_dict,
        "overall_verdict": overall_verdict,
        "epics_unlocked": unlocked,
        "epics_paused": paused
    }
    
    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../docs/analysis/features'))
    os.makedirs(output_dir, exist_ok=True)
    
    output_path = os.path.join(output_dir, 'epic0_validation_report.json')
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=4, ensure_ascii=False)
        
    logger.info(f"\nFinal Overall Verdict: {overall_verdict}")
    logger.info(f"Report saved to {output_path}")

if __name__ == "__main__":
    run_permutation_test(target_cols=['is_top_2', 'match_2_hits'], n_permutations=20)
