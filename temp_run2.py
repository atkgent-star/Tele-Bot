import sys
import pandas as pd
import asyncio
sys.path.append('.')

print("1. Running ComboScoreExporter...")
from src.strategy.combo_score_exporter import ComboScoreExporter
ComboScoreExporter().export_historical_scores()

print("2. Running ComboMetaInference...")
from src.pipeline.model_inference import run_combo_meta_inference
run_combo_meta_inference(pd.Timestamp.now().strftime("%Y-%m-%d"))

print("DONE.")
