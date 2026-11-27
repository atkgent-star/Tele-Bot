import pandas as pd
from typing import Optional, Tuple
from src.strategy.trainers.hierarchical_trainer import HierarchicalStreamTrainer

class Match2Trainer(HierarchicalStreamTrainer):
    def __init__(self, module_name: str = "m1"):
        super().__init__(stream_name="match2", module_name=module_name)
        
    def prepare_data(
        self,
        df: pd.DataFrame,
        target_col: str = "match_2_hits",
        fit_encoders: bool = True,
        schema_profile: Optional[str] = None,
    ) -> Tuple[pd.DataFrame, pd.Series]:
        return super().prepare_data(df, target_col, fit_encoders=fit_encoders, schema_profile=schema_profile)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--region", type=str, default="MB")
    parser.add_argument("--module", type=str, default="m1", choices=["m1", "m2", "m3"],
                        help="Module variant: m1=Statistical, m2=VLTK Personal, m3=Autoregressive")
    parser.add_argument("--budget", type=float, default=0,
                        help="Time budget (giay). 0 = khong gioi han")
    parser.add_argument("--fold-strategy", type=str, default="forward", choices=["forward", "cpcv"],
                        help="WFO fold strategy: forward (default) or cpcv")
    args = parser.parse_args()

    trainer = Match2Trainer(module_name=args.module)
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget, fold_strategy=args.fold_strategy)
