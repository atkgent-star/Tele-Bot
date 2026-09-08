import pandas as pd
import numpy as np
import sys
sys.stdout.reconfigure(encoding='utf-8')

df = pd.read_parquet("docs/data/m3_top_training_matrix_MB.parquet")
last_date = df['date'].max()
df_today = df[df['date'] == last_date]

# Tìm số 33
row_33 = df_today[df_today['number'] == 33]
if len(row_33) == 0:
    # Thử dạng string
    row_33 = df_today[df_today['number'] == '33']

print(f"Ngày cuối cùng trong Parquet: {last_date}")
if len(row_33) > 0:
    row = row_33.iloc[0]
    print("--- CÁC FEATURE CỦA SỐ 33 HÔM NAY ---")
    for col in df.columns:
        val = row[col]
        # Nếu là feature của sub-model (bắt đầu bằng m3_ hoặc mn_ hoặc mt_) hoặc bazi/qimen/stats
        if col.startswith('m3_') or col.startswith('mn_') or col.startswith('mt_') or col in ['gan', 'trending_score']:
            if val != 0 and not pd.isna(val):
                print(f"  - {col}: {val}")
else:
    print("Không tìm thấy dòng cho số 33 hôm nay!")
