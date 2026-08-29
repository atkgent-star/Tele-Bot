import sys
import io
import os

# Fix encoding UTF-8 cho Windows (cp1252 không hỗ trợ Emoji) (Fix Unicode for Windows)
os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from src.pipeline.model_inference import (
    load_m1_m2_models,
    run_m3_on_the_fly,
    run_m1_m2_inference,
    run_allocator,
    run_m8_phase,
    run_combo_meta_inference
)
from src.pipeline.feature_building import build_inference_features
from src.pipeline.allocation import run_kelly_allocation
from src.pipeline.db_persistence import save_all_signals_to_db
from src.pipeline.notifications import send_formatted_telegram_report

def main(send_telegram: bool = True):
    print("="*60)
    print("🚀 KHỞI ĐỘNG ML INFERENCE RUNNER (UNIFIED ENGINE)")
    print("="*60)
    
    # PHASE 1: Load M1+M2 từ ModelRegistry
    loaded_models = load_m1_m2_models()
        
    # PHASE 2: Chạy M3 On-The-Fly
    m3_allocation = run_m3_on_the_fly()
        
    # PHASE 3: Thu thập probabilities từ M1+M2
    df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()
    
    if df_infer is None or df_infer.empty:
        return
        
    proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d)
            
    # PHASE 4: Đẩy vào Module1Allocator để tính Kelly
    kelly_allocations, drawdown_warnings = run_kelly_allocation(proba_dict)
        
    try:
        # PHASE 4.4: B2 Calibrator (Nắn chỉnh xác suất)
        from src.strategy.b2_calibrator import B2_Calibrator
        b2 = B2_Calibrator()
        b2.fit()
        proba_dict = b2.calibrate(proba_dict)
        
        # PHASE 4.5: A Allocator 2.0 (Autonomous Swarm Commander)
        proba_dict = run_allocator(proba_dict, infer_date=infer_date)
    except Exception as e:
        import traceback
        print("EXCEPTION IN B2 OR ALLOCATOR:", e)
        traceback.print_exc()

    
    # PHASE 5: Lưu vào DB (Lưu M1/M2/M3 trước)
    save_all_signals_to_db(proba_dict, m3_allocation, infer_date)
    
    # PHASE 4.6: Combo Meta-Learner (Layer 2)
    try:
        combo_results = run_combo_meta_inference(infer_date)
    except Exception as e:
        print(f"Lỗi Combo Meta Inference: {e}")
        combo_results = []

    # PHASE 4.8: M8 Top-K Consensus
    m8_results = run_m8_phase(df_infer, day_data_numbers, infer_date)
    
    # PHASE 6: Gửi Telegram (Gửi sau khi đã chạy xong toàn bộ M8/Combo để hiển thị đủ)
    if send_telegram:
        send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations, drawdown_warnings)
    
    # Auto-trigger grading
    print("\n💯 Đang tự động chấm điểm cho các ngày có kết quả mới...")
    try:
        from src.strategy.grading_engine import evaluate_daily_predictions
        graded_cnt = evaluate_daily_predictions()
        print(f"✅ Đã chấm điểm xong {graded_cnt} tín hiệu PENDING.")
    except Exception as e:
        print(f"❌ Lỗi khi tự động chấm điểm: {e}")

run_inference = main

if __name__ == "__main__":
    main()
