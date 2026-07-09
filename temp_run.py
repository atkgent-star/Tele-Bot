import sys
import pandas as pd
sys.path.append('.')
from src.pipeline.model_inference import run_combo_meta_inference
run_combo_meta_inference(pd.Timestamp.now().strftime("%Y-%m-%d"))
