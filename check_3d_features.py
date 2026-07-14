import os
import pandas as pd

data_dir = os.path.join('e:/GrowMindset/Dinh so/docs/data')

try:
    m2_df = pd.read_parquet(os.path.join(data_dir, 'm2_signals_3d.parquet'))
    print("m2 shape:", m2_df.shape)
    print("m2 regions:", m2_df['region'].unique() if 'region' in m2_df.columns else "No region column")
except Exception as e:
    print("m2 error:", e)
    
try:
    m3_df = pd.read_parquet(os.path.join(data_dir, 'm3_signals_3d.parquet'))
    print("m3 shape:", m3_df.shape)
    print("m3 regions:", m3_df['region'].unique() if 'region' in m3_df.columns else "No region column")
except Exception as e:
    print("m3 error:", e)
