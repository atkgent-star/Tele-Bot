import os
import sys
import optuna
import pandas as pd
import numpy as np
import xgboost as xgb
import sys
sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.random_split_validator import PurgedTimeSeriesSplit

PAYOUT_CONFIG = {
    "MB": {
        "match2_cost": 23000, "match2_payout": 80000,
        "top2_cost": 1000, "top2_payout": 70000,
    }
}

def evaluate_top_5():
    region = "MB"
    config = PAYOUT_CONFIG["MB"]
    
    # Load data
    data_path = f"docs/data/m3_top_training_matrix_{region}.parquet"
    if not os.path.exists(data_path):
        print(f"Không tìm thấy {data_path}")
        return
        
    df = pd.read_parquet(data_path)
    for col in df.select_dtypes(include=['object', 'string']).columns:
        df[col] = df[col].astype('category')
        
    # Load study
    db_path = 'sqlite:///models/m3_top_optuna.db'
    study = optuna.load_study(study_name='m3_top_evolutionary_gym', storage=db_path)
    
    # Get top 5 valid trials
    valid_trials = [t for t in study.trials if t.value is not None and t.value != -9999999]
    valid_trials.sort(key=lambda t: t.value, reverse=True)
    top_5 = valid_trials[:5]
    
    print("="*80)
    print("🏆 BÁO CÁO CHI TIẾT TOP 5 BỘ GEN MẠNH NHẤT (M3_TOP) 🏆")
    print("="*80)
    
    for rank, trial in enumerate(top_5, 1):
        params = trial.params
        train_window = params['train_window']
        predict_window = params['predict_window']
        min_proba = params['min_proba']
        
        # XGBoost params
        n_estimators = params['n_estimators']
        max_depth = params['max_depth']
        learning_rate = params['learning_rate']
        
        # Metrics
        m2_orders = 0
        m2_hits = 0
        m2_cost = 0
        m2_pnl = 0
        
        t2_orders = 0
        t2_hits = 0
        t2_cost = 0
        t2_pnl = 0
        
        splitter = PurgedTimeSeriesSplit(n_splits=5, purge_days=7, min_train_days=180)
        
        for train_idx, test_idx in splitter.split(df):
            # Cắt Train Window
            train_block_dates = np.sort(df.iloc[train_idx]['date'].unique())
            recent_train_dates = train_block_dates[-train_window:]
            df_train = df[df['date'].isin(recent_train_dates)]
            
            # Cắt Predict Window
            test_block_dates = np.sort(df.iloc[test_idx]['date'].unique())
            target_test_dates = test_block_dates[:predict_window]
            df_test = df[df['date'].isin(target_test_dates)]
            
            if len(df_train) == 0 or len(df_test) == 0:
                continue
                
            X_train = df_train.drop(columns=['date', 'match_2_hits', 'is_top_2', 'number'])
            y_train = df_train['is_top_2'] 
            
            X_test = df_test.drop(columns=['date', 'match_2_hits', 'is_top_2', 'number'])
            y_test_top2 = df_test['is_top_2'].values
            y_test_match2 = df_test['match_2_hits'].values
            
            model = xgb.XGBClassifier(
                n_estimators=n_estimators,
                max_depth=max_depth,
                learning_rate=learning_rate,
                tree_method='hist', 
                enable_categorical=True,
                random_state=42,
                n_jobs=2
            )
            model.fit(X_train, y_train)
            
            probas = model.predict_proba(X_test)[:, 1]
            
            for i, p in enumerate(probas):
                if p >= min_proba:
                    # Allocate Top_2
                    t2_orders += 1
                    t2_cost += config['top2_cost']
                    if y_test_top2[i] > 0:
                        t2_hits += 1
                        t2_pnl += config['top2_payout']
                    
                    # Allocate Match_2
                    m2_orders += 1
                    m2_cost += config['match2_cost']
                    hits = y_test_match2[i]
                    if hits > 0:
                        m2_hits += hits
                        m2_pnl += config['match2_payout'] * hits
                        
        # Trừ đi vốn (Cost) khỏi Payout để ra Net PnL
        m2_net_pnl = m2_pnl - m2_cost
        t2_net_pnl = t2_pnl - t2_cost
        total_pnl = m2_net_pnl + t2_net_pnl
        
        m2_hit_rate = (m2_hits / m2_orders * 100) if m2_orders > 0 else 0
        t2_hit_rate = (t2_hits / t2_orders * 100) if t2_orders > 0 else 0
        
        print(f"🌟 TOP {rank} | Trial {trial.number} | TỔNG PNL: {total_pnl:,.0f} Cost")
        print(f"   [+] MATCH_2: Vốn Allocate: {m2_cost:,.0f} | Số Lệnh: {m2_orders} | Nháy: {m2_hits} ({(m2_hits/m2_orders)*100 if m2_orders>0 else 0:.1f}%) | PnL M2: {m2_net_pnl:,.0f}")
        print(f"   [+] TOP_2  : Vốn Allocate: {t2_cost:,.0f} | Số Lệnh: {t2_orders} | Hit: {t2_hits} ({t2_hit_rate:.1f}%) | PnL T2: {t2_net_pnl:,.0f}")
        print(f"   [!] Params: Train_Win={train_window}, Pred_Win={predict_window}, Min_Proba={min_proba*100:.1f}%")
        print("-" * 80)

if __name__ == "__main__":
    evaluate_top_5()
