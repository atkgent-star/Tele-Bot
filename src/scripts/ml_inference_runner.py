# === RESOURCE GOVERNOR — PHẢI ĐỨNG TRƯỚC MỌI IMPORT ===
import os, multiprocessing as _mp

# FIX-1: Thread cap toàn cục cho OMP/MKL/OpenBLAS (H1 fix: dùng tên biến riêng)
_INFERENCE_MAX_THREADS = int(os.environ.get(
    "INFERENCE_MAX_THREADS",
    str(max(1, _mp.cpu_count() // 2))
))
os.environ.setdefault("OMP_NUM_THREADS",          str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("MKL_NUM_THREADS",          str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("OPENBLAS_NUM_THREADS",     str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("NUMEXPR_NUM_THREADS",      str(_INFERENCE_MAX_THREADS))
os.environ.setdefault("VECLIB_MAXIMUM_THREADS",   str(_INFERENCE_MAX_THREADS))

# FIX-4: Biến RIÊNG cho nthread của từng XGBoost Booster khi predict (H1 fix: tách khỏi INFERENCE_MAX_THREADS)
# Predict không cần nhiều thread như train — 2 là đủ, tránh thread explosion trong vòng lặp model
_BOOSTER_PREDICT_NTHREAD = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))
os.environ.setdefault("INFERENCE_BOOSTER_NTHREAD", str(_BOOSTER_PREDICT_NTHREAD))
# === END RESOURCE GOVERNOR ===

import sys
import io
import json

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
from src.pipeline.notifications import send_formatted_telegram_report, send_allocator_telegram_report

def main(send_telegram: bool = True, force: bool = False):
    # RAM_PREFLIGHT_GUARD (C1 & Council fix: ngưỡng ràng buộc với Peak RAM ước tính theo Phase)
    import psutil
    from src.config.inference_config import (
        EXPECTED_PEAK_RAM_MB,
        get_expected_peak_ram_mb,
        get_ram_min_mb,
        DEFAULT_SPRINT56_PHASE,
    )

    _current_phase = os.environ.get("SPRINT56_PHASE", DEFAULT_SPRINT56_PHASE)
    _RAM_MIN_MB = get_ram_min_mb(_current_phase)
    _peak_ram = get_expected_peak_ram_mb(_current_phase)

    _free_mb = psutil.virtual_memory().available / (1024 * 1024)
    if _free_mb < _RAM_MIN_MB:
        _msg = (
            f"⚠️ [RAM GUARD] Huỷ Inference: RAM khả dụng {_free_mb:.0f}MB < "
            f"ngưỡng {_RAM_MIN_MB}MB (Phase={_current_phase}, Peak ước tính={_peak_ram}MB).\n"
            f"Trainer đang chạy? Inference sẽ retry ở scheduling cycle tiếp theo."
        )
        print(_msg)
        try:
            from src.notifications.telegram_notifier import send_telegram_alert
            send_telegram_alert(_msg)
        except Exception:
            pass
        return  # Abort ngay, không crash

    # IDEMPOTENCY GUARD — OPTION B (telegram_sent_at-aware)
    # Phân biệt 3 trạng thái:
    #   1. Chưa có signal                        → chạy bình thường
    #   2. Có signal, telegram_sent_at IS NULL   → chưa gửi TG → chạy lại nếu có champion mới (--force)
    #   3. Có signal, telegram_sent_at IS NOT NULL → LOCK cứng, chỉ --force mới qua được
    _force_run = force or os.environ.get("INFERENCE_FORCE", "").strip() in ("1", "true", "yes")
    try:
        from src.pipeline.feature_building import _resolve_target_date
        from src.data.database import SessionLocal, ModelSignal
        _target_date_check = _resolve_target_date()
        _db_guard = SessionLocal()
        try:
            _existing = _db_guard.query(ModelSignal).filter(
                ModelSignal.date == _target_date_check,
                ModelSignal.region == "MB",
                ModelSignal.status.in_(["PENDING", "NO_TRADE"])
            ).all()
        finally:
            _db_guard.close()

        _telegram_locked = bool(_existing) and all(getattr(s, "telegram_sent_at", None) is not None for s in _existing)

        if _existing and _telegram_locked and not _force_run:
            # Case 3: Đã gửi Telegram → LOCK cứng
            print("="*60)
            print(f"🔒 [IDEMPOTENCY GUARD] Signal ngày {_target_date_check} đã gửi Telegram.")
            print(f"    Bỏ qua để bảo toàn số đã chốt. Dùng --force để ghi đè bắt buộc.")
            print("="*60)
            import json as _json
            for _s in _existing:
                _nums = _json.loads(_s.predicted_numbers) if _s.predicted_numbers else []
                _label = "🛡️ NO_TRADE" if _s.status == "NO_TRADE" else "✅ PENDING"
                print(f"  {_label} | {_s.model_name:<15} conf={_s.confidence_score:.4f} | nums={_nums}")
            return
        elif _existing and not _telegram_locked and not _force_run:
            # Case 2: Có signal nhưng chưa gửi TG → cảnh báo nhưng vẫn block (caller thủ công)
            print("="*60)
            print(f"⚠️  [IDEMPOTENCY GUARD] Đã có {len(_existing)} signal cho ngày {_target_date_check} (chưa gửi Telegram).")
            print(f"    Bỏ qua để tránh xáo trộn. Dùng --force hoặc INFERENCE_FORCE=1 để ghi đè.")
            print("="*60)
            import json as _json
            for _s in _existing:
                _nums = _json.loads(_s.predicted_numbers) if _s.predicted_numbers else []
                _label = "🛡️ NO_TRADE" if _s.status == "NO_TRADE" else "⏳ PENDING (chưa gửi TG)"
                print(f"  {_label} | {_s.model_name:<15} conf={_s.confidence_score:.4f} | nums={_nums}")
            return
        elif _existing and _force_run:
            _lock_info = "ĐÃ gửi TG" if _telegram_locked else "chưa gửi TG"
            print(f"⚡ [IDEMPOTENCY GUARD] --force: OVERWRITE {len(_existing)} signal ngày {_target_date_check} ({_lock_info}).")
    except Exception as _ig_err:
        print(f"⚠️  [IDEMPOTENCY GUARD] Không kiểm tra được DB: {_ig_err} — tiếp tục chạy.")


    print("="*60)
    print("🚀 KHỞI ĐỘNG ML INFERENCE RUNNER (UNIFIED ENGINE)")
    print("="*60)
    
    # PHASE 0: B3 Circuit Breaker Pre-flight Check
    try:
        from src.strategy.b3_circuit_breaker import B3_CircuitBreaker
        b3 = B3_CircuitBreaker()
        if b3.state.get("status") == "TRIPPED":
            print("⚠️ [B3 CIRCUIT BREAKER ACTIVE] Cầu dao tổng đang ngắt để bảo vệ an toàn danh mục.")
    except Exception:
        pass

    # PHASE 1: Load M1+M2 từ ModelRegistry
    loaded_models = load_m1_m2_models()
        
    # PHASE 2: Chạy M3 On-The-Fly
    m3_allocation = run_m3_on_the_fly()
        
    # PHASE 3: Thu thập probabilities từ M1+M2
    df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()
    
    if df_infer is None or df_infer.empty:
        return
        
    proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d)
            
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

    # PHASE 4: Đẩy vào Module1Allocator để tính Kelly dựa trên xác suất đã hiệu chuẩn B2 & Allocator
    kelly_allocations, drawdown_warnings = run_kelly_allocation(proba_dict)

    
    # PHASE 4.6: Combo Meta-Learner (Layer 2)
    combo_written = set()
    try:
        combo_results = run_combo_meta_inference(infer_date)
        if combo_results:
            combo_written = {"m1_combo2", "m2_combo2", "m3_combo2"}
    except Exception as e:
        print(f"Lỗi Combo Meta Inference: {e}")
        combo_results = []

    # PHASE 5: Lưu vào DB (Lưu M1/M2/M3, skip các combo2 đã được Meta-Learner xử lý)
    save_all_signals_to_db(proba_dict, m3_allocation, infer_date, skip_models=combo_written)

    # PHASE 4.8: M8 Top-K Consensus
    m8_results = run_m8_phase(df_infer, day_data_numbers, infer_date)
    
    # PHASE 6: Gửi Telegram (Gửi sau khi đã chạy xong toàn bộ M8/Combo để hiển thị đủ)
    if send_telegram:
        send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations, drawdown_warnings)
        
        # Tự động gửi bản tin đa mục tiêu chi tiết A_Allocator 2.0
        allocator_cache_file = "cache/a_allocator_latest.json"
        if os.path.exists(allocator_cache_file):
            try:
                with open(allocator_cache_file, "r", encoding="utf-8") as af:
                    alloc_data = json.load(af)
                if alloc_data and alloc_data.get("success"):
                    send_allocator_telegram_report(alloc_data, infer_date=infer_date)
            except Exception as _e:
                print(f"⚠️ Lỗi gửi bản tin Allocator Telegram: {_e}")
    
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
    import argparse as _argparse
    _parser = _argparse.ArgumentParser(description="ML Inference Runner")
    _parser.add_argument(
        "--force", action="store_true",
        help="Bắt buộc chạy lại, ghi đè signal đã tồn tại trong DB cho ngày mục tiêu."
    )
    _parser.add_argument(
        "--no-telegram", action="store_true",
        help="Không gửi Telegram (chạy thử/debug)."
    )
    _args = _parser.parse_args()
    main(send_telegram=not _args.no_telegram, force=_args.force)
