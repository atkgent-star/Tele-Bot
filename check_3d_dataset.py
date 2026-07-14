import sys, os
import pandas as pd

sys.path.append(os.path.abspath(os.path.dirname(__file__)))
from src.strategy.feature_engineer import FeatureEngineer

def check():
    print("Building dataset...")
    df = FeatureEngineer.build_3digit_dataset('MB', use_cache=True)
    if df is None or df.empty:
        print("DataFrame is empty!")
        return

    m2_cols = [c for c in df.columns if c.startswith('m2_')]
    m3_cols = [c for c in df.columns if c.startswith('m3_')]
    print(f"Total columns: {len(df.columns)}")
    print(f"M2 columns count: {len(m2_cols)}")
    print(f"M3 columns count: {len(m3_cols)}")
    print(f"M2 columns: {m2_cols[:5]}...")
    print(f"M3 columns: {m3_cols[:5]}...")

if __name__ == '__main__':
    check()
