import sys
import traceback
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
sys.path.insert(0, '.')

from src.pipeline.model_inference import run_combo_meta_inference

try:
    res = run_combo_meta_inference('2026-07-03')
    print('RESULT:', res)
except Exception as e:
    traceback.print_exc()
