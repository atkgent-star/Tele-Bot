import os
import sys
import pandas as pd
import numpy as np
from sklearn.feature_selection import mutual_info_classif
import logging

# Ensure project root is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def run_mi_screening(target_col='match_2_hits', n_shuffles=5):
    logger.info("Loading feature matrix...")
    df = FeatureEngineer.build_dataset(mode='train', use_cache=True)
    
    if df.empty:
        logger.error("Empty dataframe returned by FeatureEngineer.")
        return
    
    # Sample 50,000 rows to speed up MI classif
    if len(df) > 50000:
        df = df.sample(n=50000, random_state=42)
        
    logger.info(f"Loaded {len(df)} rows. Filtering and preparing features...")
    
    # Drop identifying or leaky columns
    exclude_cols = ['date', 'number', 'is_inference', target_col, 'match_2_hits', 'match_2_hits_next_3_days', 
                    'is_top_2', 'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits', '_top_signal_5d']
    
    features = [c for c in df.columns if c not in exclude_cols]
    
    # Fill NAs
    X = df[features].fillna(0)
    
    # Convert categorical to codes if any
    for col in X.select_dtypes(include=['object', 'category']).columns:
        X[col] = X[col].astype('category').cat.codes
        
    y = df[target_col].fillna(0).astype(int)
    
    # Binarize target for MI classification (if not already binary)
    if y.nunique() > 2:
        logger.info(f"Target {target_col} is not binary. Binarizing > 0 as 1.")
        y = (y > 0).astype(int)
    
    logger.info(f"Calculating Real Mutual Information for {len(features)} features...")
    real_mi = mutual_info_classif(X, y, random_state=42)
    
    # Calculate Noise Floor via permutations
    logger.info(f"Calculating Noise Floor ({n_shuffles} shuffles)...")
    noise_mi_scores = np.zeros((n_shuffles, len(features)))
    
    y_shuffled = np.array(y)
    for i in range(n_shuffles):
        np.random.shuffle(y_shuffled)
        noise_mi_scores[i, :] = mutual_info_classif(X, y_shuffled, random_state=42)
        if (i+1) % 1 == 0:
            logger.info(f"  Completed {i+1}/{n_shuffles} shuffles")
            
    noise_floor_p95 = np.percentile(noise_mi_scores, 95, axis=0)
    
    # Compile results
    results = pd.DataFrame({
        'feature': features,
        'mi_score': real_mi,
        'noise_floor_p95': noise_floor_p95
    })
    
    results['above_noise_floor'] = results['mi_score'] > results['noise_floor_p95']
    results = results.sort_values(by='mi_score', ascending=False)
    
    # Ensure output directory exists
    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../docs/analysis/features'))
    os.makedirs(output_dir, exist_ok=True)
    
    output_path = os.path.join(output_dir, 'epic0_mi_results.csv')
    results.to_csv(output_path, index=False)
    
    logger.info(f"Done! {results['above_noise_floor'].sum()} features passed the noise floor.")
    logger.info(f"Results saved to {output_path}")
    
    print("\nTop 10 Features:")
    print(results.head(10).to_string(index=False))

if __name__ == "__main__":
    run_mi_screening(target_col='match_2_hits', n_shuffles=5)
