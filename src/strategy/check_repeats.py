import pandas as pd
import numpy as np
import sys
sys.stdout.reconfigure(encoding='utf-8')

df = pd.read_parquet("docs/data/m3_top_training_matrix_MB.parquet")
# Lọc duy nhất mỗi ngày
dates = sorted(df['date'].unique())

repeats = 0
total = 0
prev_winner = None

for d in dates:
    day_df = df[df['date'] == d]
    winner_row = day_df[day_df['is_top_2'] == 1]
    if len(winner_row) > 0:
        winner = winner_row['number'].iloc[0]
        if prev_winner is not None:
            total += 1
            if winner == prev_winner:
                repeats += 1
                print(f"Lặp lại vào ngày {d}: {winner} (ngày trước đó cũng là {prev_winner})")
        prev_winner = winner

print(f"Tổng số ngày so sánh: {total}")
print(f"Số lần lặp lại: {repeats}")
print(f"Tỷ lệ lặp lại thực tế: {repeats / total * 100:.2f}%" if total > 0 else "N/A")
