import pandas as pd
import numpy as np
import sqlite3
conn = sqlite3.connect('dinhso.db')
query = "SELECT date, model_name, confidence_score, status FROM table_model_signals WHERE status IN ('WIN', 'LOSE') AND (model_name LIKE '%m1%' OR model_name LIKE '%m2%' OR model_name LIKE '%m3%')"
df = pd.read_sql(query, conn)
df['status'] = df['status'].apply(lambda x: 1 if x == 'WIN' else 0)
df[['module', 'stream']] = df['model_name'].str.split('_', n=1, expand=True)
df = df[df['module'].isin(['m1', 'm2', 'm3'])]
for stream in df['stream'].dropna().unique():
    df_stream = df[df['stream'] == stream].copy()
    pivot_df = df_stream.pivot_table(index='date', columns='module', values=['confidence_score', 'status'], aggfunc='first')
    for mod in ['m1', 'm2', 'm3']:
        if ('confidence_score', mod) not in pivot_df.columns:
            pivot_df[('confidence_score', mod)] = 0.0
    pivot_df.columns = [f'{c[0]}_{c[1]}' for c in pivot_df.columns]
    status_cols = [c for c in pivot_df.columns if c.startswith('status_')]
    if not status_cols: continue
    y = pivot_df[status_cols].max(axis=1).values
    X = pivot_df[['confidence_score_m1', 'confidence_score_m2', 'confidence_score_m3']].fillna(0.0).values
    print(f'Stream {stream}: X shape {X.shape}, y uniques: {np.unique(y)}')