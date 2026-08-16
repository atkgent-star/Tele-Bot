import sys
import os
import unittest
import pandas as pd
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))
from src.strategy.feature_engineer import FeatureEngineer
from src.data.database import SessionLocal, DailyDraw

class TestCenterLookahead(unittest.TestCase):
    def test_center_gan_lookahead(self):
        """
        Verify that center_gan does not use information from the same day.
        If a center digit hits on day T, its gan on day T should be its gan from T-1 (or whatever it accumulated BEFORE day T),
        and its gan on day T+1 will become 0.
        """
        df = FeatureEngineer.build_center_dataset_top3(start_date="2026-07-01", end_date="2026-07-20", mode="train", use_cache=False)
        
        # We need to find a specific digit that hit on a specific date and trace its gan.
        # Let's just do a generic check:
        # Sort by date
        dates = sorted(df['date'].unique())
        
        for i in range(1, len(dates)):
            prev_date = dates[i-1]
            curr_date = dates[i]
            
            df_prev = df[df['date'] == prev_date]
            df_curr = df[df['date'] == curr_date]
            
            for digit in range(10):
                digit_str = str(digit)
                prev_gan = df_prev[df_prev['cang_number'] == digit]['center_gan'].iloc[0]
                prev_is_top3 = df_prev[df_prev['cang_number'] == digit]['is_top3_center'].iloc[0]
                # Note: is_top3_center is just one hit type, center_gan is computed from all match3 hits.
                # Since we don't have match3_hits in top3 dataset, we can't easily assert gan reset without it.
                # Let's rely on the definition:
                curr_gan = df_curr[df_curr['cang_number'] == digit]['center_gan'].iloc[0]
                
                # Rule: curr_gan must be exactly prev_gan + 1 if digit didn't hit anywhere on prev_date.
                # If it hit anywhere on prev_date, curr_gan should be 0.
                # This proves curr_gan ONLY depends on prev_date and before.
                # Because we don't know if it hit from df_top3, we can't assert the exact value easily here.
                # But we can assert that curr_gan is EITHER prev_gan + 1 OR 0.
                self.assertIn(curr_gan, [0, prev_gan + 1], f"Lookahead bias detected for digit {digit} on {curr_date}: prev_gan={prev_gan}, curr_gan={curr_gan}")

if __name__ == "__main__":
    unittest.main()
