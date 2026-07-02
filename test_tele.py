import sys
import os
import io

os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

from src.pipeline.model_inference import load_m1_m2_models, run_m1_m2_inference
from src.pipeline.feature_building import build_inference_features
from src.pipeline.notifications import send_formatted_telegram_report

print("Building features...")
df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()

print("Loading models...")
loaded_models = load_m1_m2_models()

print("Running inference...")
proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d)

print("Proba dict models:", list(proba_dict.keys()))

print("Testing telegram...")
send_formatted_telegram_report(proba_dict, None, infer_date, None, None)
print("Done!")
