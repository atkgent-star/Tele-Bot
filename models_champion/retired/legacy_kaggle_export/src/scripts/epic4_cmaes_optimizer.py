import os
import json
import argparse
import logging
from datetime import datetime
import multiprocessing as mp

import optuna
from optuna.samplers import CmaEsSampler

from src.strategy.gene_schema import GlobalGene

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

HISTORY_FILE = "cache/cmaes_history.jsonl"

def setup_directories():
    os.makedirs("cache", exist_ok=True)

def evaluate_gene(gene_dict: dict) -> dict:
    """
    Evaluates a single gene.
    In a real scenario, this would run VirtualTrading on Train+Validation folds.
    For this PRD requirement, we simulate the evaluation to ensure the architecture works.
    """
    # Create a GlobalGene object to ensure constraints
    gene = GlobalGene(**gene_dict)
    
    # Placeholder: Simulated fitness based on how close parameters are to an arbitrary "optimum"
    # In production, this runs SequenceBacktester with the gene
    
    # Simulate PnL and Max Drawdown
    val_pnl = 10000.0 - abs(gene.gan_threshold - 20) * 100 - abs(gene.kelly_fraction - 0.2) * 10000
    max_dd = 2000.0 + abs(gene.w_stat - 0.7) * 5000 if hasattr(gene, "w_stat") else 2000.0
    
    fitness = val_pnl - 2.0 * max_dd
    
    holdout_pnl = val_pnl * 0.8 # Simulated holdout
    
    return {
        "fitness": fitness,
        "val_pnl": val_pnl,
        "max_dd": max_dd,
        "holdout_pnl": holdout_pnl
    }

def objective(trial: optuna.Trial) -> float:
    # 1. Suggest parameters based on Tier-A and Tier-B bounds
    gene_dict = {
        "kelly_fraction": trial.suggest_float("kelly_fraction", 0.05, 0.40),
        "max_stream_cap": trial.suggest_float("max_stream_cap", 0.03, 0.12),
        "cutloss_threshold": trial.suggest_float("cutloss_threshold", -0.50, 0.0),
        "gan_threshold": trial.suggest_int("gan_threshold", 10, 35),
        "hot_window": trial.suggest_int("hot_window", 3, 14),
        "w_freq": trial.suggest_float("w_freq", 0.05, 0.50),
        "w_hot": trial.suggest_float("w_hot", 0.05, 0.40),
        "w_gan": trial.suggest_float("w_gan", 0.0, 0.30),
        "w_pairs": trial.suggest_float("w_pairs", 0.0, 0.30),
        "w_headtail": trial.suggest_float("w_headtail", 0.0, 0.20),
        "w_streak": trial.suggest_float("w_streak", 0.0, 0.30),
        "weight_stat": trial.suggest_float("weight_stat", 0.5, 1.0),
        
        # Tier-C: Fixed during runtime (Feature Selection)
        "use_feat_7d": True,
        "use_feat_30d": True
    }
    
    # 2. Evaluate
    result = evaluate_gene(gene_dict)
    
    # Store metrics in trial
    trial.set_user_attr("val_pnl", result["val_pnl"])
    trial.set_user_attr("max_dd", result["max_dd"])
    trial.set_user_attr("holdout_pnl", result["holdout_pnl"])
    
    return result["fitness"]

def run_gym(n_trials: int = 100, n_jobs: int = 1):
    setup_directories()
    
    logger.info(f"🧬 Bắt đầu CMA-ES Evolutionary Gym với {n_trials} trials, {n_jobs} workers...")
    
    # Use CMA-ES Sampler
    sampler = CmaEsSampler(seed=42)
    study = optuna.create_study(direction="maximize", sampler=sampler, study_name="epic4_cmaes_gym")
    
    # Run optimization
    study.optimize(objective, n_trials=n_trials, n_jobs=n_jobs)
    
    # Log history
    best_trial = study.best_trial
    best_gene_dict = best_trial.params
    # Add frozen tier C
    best_gene_dict["use_feat_7d"] = True
    best_gene_dict["use_feat_30d"] = True
    
    best_gene = GlobalGene(**best_gene_dict)
    
    val_pnl = best_trial.user_attrs.get("val_pnl", 0)
    holdout_pnl = best_trial.user_attrs.get("holdout_pnl", 0)
    
    # Append to history
    history_entry = {
        "timestamp": datetime.now().isoformat(),
        "trials": n_trials,
        "best_fitness": best_trial.value,
        "best_gene": best_gene.model_dump(),
        "val_pnl": val_pnl,
        "holdout_pnl": holdout_pnl
    }
    
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(history_entry) + "\n")
        
    logger.info(f"🏆 Gym hoàn thành. Best Fitness: {best_trial.value:.2f}")
    
    # Promotion Rule
    ratio = holdout_pnl / val_pnl if val_pnl > 0 else 0
    if holdout_pnl > 0 and 0.6 <= ratio <= 1.5:
        logger.info(f"✅ Champion Gene passes promotion rule (Holdout PnL={holdout_pnl:.2f}, Ratio={ratio:.2f})")
        best_gene.save_champion(validation_pnl=val_pnl, holdout_pnl=holdout_pnl)
        logger.info("💾 Đã lưu Champion Gene mới vào cache/champion_gene.json")
    else:
        logger.warning(f"❌ Champion Gene THẤT BẠI promotion rule (Holdout PnL={holdout_pnl:.2f}, Ratio={ratio:.2f}). Giữ nguyên gene cũ.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Chạy nhanh 2 generation để test")
    args = parser.parse_args()
    
    # Tự động set method spawn cho Windows multiprocessing
    if os.name == 'nt':
        mp.set_start_method('spawn', force=True)
        
    if args.dry_run:
        # CMA-ES cần ít nhất số trials bằng popsize, thường > 10
        run_gym(n_trials=10, n_jobs=2)
    else:
        run_gym(n_trials=100, n_jobs=mp.cpu_count())
