import os
import sys

# Đảm bảo root directory luôn nằm trong sys.path
sys.path.insert(0, os.path.abspath('.'))

import pandas as pd
from typing import Tuple
from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer

class Combo2Trainer(BaseStreamTrainer):
    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name="combo2", module_name=module_name)
        
    def prepare_data(self, df: pd.DataFrame, target_col: str = "combo_2_hits", fit_encoders: bool = True) -> Tuple[pd.DataFrame, pd.Series]:
        return super().prepare_data(df, target_col, fit_encoders=fit_encoders)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--region", type=str, default="MB")
    parser.add_argument("--module", type=str, default="m1", choices=["m1", "m2", "m3"],
                        help="Module variant: m1=Statistical, m2=VLTK Personal, m3=Autoregressive")
    parser.add_argument("--budget", type=float, default=0, help="Time budget (giay)")
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy: forward (default) or cpcv")
    args = parser.parse_args()
    
    trainer = Combo2Trainer(module_name=args.module)
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget, fold_strategy=args.fold_strategy)
