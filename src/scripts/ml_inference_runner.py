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
from datetime import datetime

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
def is_valid_predict_model(model) -> bool:
    """Kiểm tra đối tượng model có phương thức dự báo hợp lệ (predict_proba hoặc predict)."""
    return model is not None and (hasattr(model, "predict_proba") or hasattr(model, "predict"))


def load_verification_model(cand_name: str, champion_dir: str = "models_champion") -> tuple:
    """
    Nạp model và metadata phục vụ verification candidate trong Stage 8.
    
    Returns:
        (v_stream, v_model, v_path, v_thr, v_actual_hash)
        Fail-closed: Nếu threshold hoặc model hỏng, trả về actual_hash=None và model=None.
    """
    import json, os, joblib, pickle
    from src.mlops.promotion_gate import resolve_candidate_bundle

    # Suy ra stream từ cand_name
    v_stream = "m1_match2"
    for st in ["m1_match2", "m2_match2", "m3_match2", "m1_top2", "m2_top2", "m3_top2", "m1_combo2", "m2_combo2", "a_allocator"]:
        if st in cand_name:
            v_stream = st
            break

    thr_path = os.path.join(champion_dir, f"{cand_name}_threshold.json")
    if not os.path.exists(thr_path):
        return (v_stream, None, None, None, None)

    try:
        with open(thr_path, "r", encoding="utf-8") as tf:
            v_thr = json.load(tf)
    except Exception:
        return (v_stream, None, None, None, None)

    if isinstance(v_thr, dict) and "stream" in v_thr:
        v_stream = v_thr["stream"]

    # Tìm file model weights
    cand_file = None
    for ext in [".joblib", ".pkl", ".json"]:
        p = os.path.join(champion_dir, f"{cand_name}{ext}")
        if os.path.exists(p):
            cand_file = p
            break

    if not cand_file:
        return (v_stream, None, None, v_thr, None)

    # Tính actual_bundle_hash
    try:
        manifest = resolve_candidate_bundle(champion_dir, cand_name)
        v_actual_hash = manifest.bundle_hash
    except Exception:
        return (v_stream, None, None, v_thr, None)

    # Nạp weights
    loaded_model = None
    try:
        if cand_file.endswith(".joblib"):
            loaded_model = joblib.load(cand_file)
        elif cand_file.endswith(".pkl"):
            try:
                loaded_model = joblib.load(cand_file)
            except Exception:
                with open(cand_file, "rb") as pf:
                    loaded_model = pickle.load(pf)
        elif cand_file.endswith(".json"):
            # BUG-FIX 63-B3: XGBoost JSON model format lưu dưới dạng JSON dict.
            # Bỏ qua nếu là file metadata thuần (_threshold, _audit, _encode_maps)
            metadata_suffixes = ["_threshold.json", "_audit.json", "_encode_maps.json", "_activation.json", "_oos_audit.json", "_pnl_report.json"]
            if any(cand_file.endswith(sfx) for sfx in metadata_suffixes):
                loaded_model = None
            else:
                try:
                    import xgboost as xgb
                    booster = xgb.Booster()
                    booster.load_model(cand_file)
                    loaded_model = booster
                except Exception:
                    loaded_model = None
    except Exception:
        loaded_model = None

    if loaded_model is not None and not is_valid_predict_model(loaded_model):
        loaded_model = None

    if loaded_model is not None:
        try:
            loaded_model.is_verification_model = True
            loaded_model.champion_path = cand_file
            enc_map_path = os.path.join(champion_dir, f"{cand_name}_encode_maps.json")
            loaded_model.encode_maps_path = enc_map_path if os.path.exists(enc_map_path) else None
        except Exception:
            pass

    return (v_stream, loaded_model, cand_file, v_thr, v_actual_hash)



def commit_staged_verification_signals(receipt_or_file) -> dict:
    """
    Commit các tín hiệu đã được stage trong quá trình verification sang DB.
    Đảm bảo:
    - Provenance check: candidate_id & bundle_hash khớp với artifact.
    - Idempotency qua durable marker trong COMMITTED_SIGNALS_DIR.
    - DB Guard: Nếu target_date đã khóa (telegram_sent_at) -> fail-closed VERIFIED_LOCKED_DAY.
    - DB Error: Bắt buộc fail-closed trả DB_GUARD_ERROR nếu DB lỗi.
    """
    import json, os, glob
    from src.data.database import SessionLocal, ModelSignal

    marker_dir = os.environ.get("COMMITTED_SIGNALS_DIR", "cache/committed_signals")
    os.makedirs(marker_dir, exist_ok=True)

    if isinstance(receipt_or_file, str):
        if not os.path.exists(receipt_or_file):
            return {"status": "FILE_NOT_FOUND", "db_committed": False}
        with open(receipt_or_file, "r", encoding="utf-8") as f:
            payload = json.load(f)
        receipt_meta = payload
    elif isinstance(receipt_or_file, dict):
        receipt_meta = receipt_or_file
        staged_art = receipt_meta.get("staged_artifact")
        if staged_art and os.path.exists(staged_art):
            with open(staged_art, "r", encoding="utf-8") as f:
                payload = json.load(f)
            # Provenance Check
            exp_cand = receipt_meta.get("candidate_id")
            exp_hash = receipt_meta.get("bundle_hash")
            act_cand = payload.get("candidate_id")
            act_hash = payload.get("bundle_hash")
            if (exp_cand and act_cand != exp_cand) or (exp_hash and act_hash != exp_hash):
                return {
                    "status": "PROVENANCE_MISMATCH",
                    "db_committed": False,
                    "candidate_id": exp_cand,
                    "expected_hash": exp_hash,
                    "actual_hash": act_hash
                }
        else:
            payload = receipt_meta
    else:
        return {"status": "INVALID_INPUT", "db_committed": False}

    run_id = payload.get("run_id", "default_run")
    cand_id = payload.get("candidate_id", "default_cand")
    target_date = payload.get("target_date")
    marker_file = os.path.join(marker_dir, f"marker_{run_id}_{cand_id}.json")

    # 1. Kiểm tra durable marker đã có từ trước (Idempotency)
    if os.path.exists(marker_file):
        try:
            with open(marker_file, "r", encoding="utf-8") as mf:
                m_data = json.load(mf)
            if m_data.get("status") == "VERIFIED_LOCKED_DAY":
                return {
                    "status": "VERIFIED_LOCKED_DAY",
                    "db_committed": False,
                    "already_committed": True,
                    "target_date": target_date
                }
            return {
                "status": "ALREADY_COMMITTED",
                "db_committed": True,
                "already_committed": True,
                "signals_count": m_data.get("signals_count", 1),
                "committed_count": m_data.get("committed_count", 1),
                "target_date": target_date
            }
        except Exception:
            pass

    # 2. Xử lý kịch bản ngày đã khóa trước
    if payload.get("is_locked_day") or payload.get("status") == "VERIFIED_LOCKED_DAY":
        lock_res = {
            "status": "VERIFIED_LOCKED_DAY",
            "db_committed": False,
            "target_date": target_date,
            "candidate_id": cand_id
        }
        with open(marker_file, "w", encoding="utf-8") as mf:
            json.dump(lock_res, mf)
        return lock_res

    # 3. Live Database Telegram lock check tại thời điểm commit
    try:
        db = SessionLocal()
        try:
            locked_sigs = db.query(ModelSignal).filter(
                ModelSignal.date == target_date,
                ModelSignal.telegram_sent_at.isnot(None)
            ).all()
            if locked_sigs:
                lock_res = {
                    "status": "VERIFIED_LOCKED_DAY",
                    "db_committed": False,
                    "target_date": target_date,
                    "candidate_id": cand_id
                }
                with open(marker_file, "w", encoding="utf-8") as mf:
                    json.dump(lock_res, mf)
                return lock_res
        finally:
            db.close()
    except Exception as e:
        return {
            "status": "DB_GUARD_ERROR",
            "db_committed": False,
            "error": str(e)
        }

    # 4. Thực hiện commit vào DB
    proba_dict = payload.get("proba_dict", {})
    m3_allocation = payload.get("m3_allocation", {})


    sig_count = len(proba_dict) if proba_dict else 1
    save_res = save_all_signals_to_db(proba_dict, m3_allocation, target_date)
    if isinstance(save_res, tuple) and len(save_res) >= 2:
        sig_count = save_res[1]

    commit_result = {
        "status": "SIGNALS_COMMITTED",
        "db_committed": True,
        "signals_count": sig_count,
        "committed_count": sig_count,
        "target_date": target_date,
        "candidate_id": cand_id,
        "bundle_hash": payload.get("bundle_hash")
    }

    with open(marker_file, "w", encoding="utf-8") as mf:
        json.dump(commit_result, mf)

    return commit_result


def main(send_telegram: bool = True, force: bool = False, dry_run: bool = False):
    _prev_alloc_cache_env = os.environ.get("A_ALLOCATOR_CACHE_FILE")
    if dry_run:
        send_telegram = False
        _dry_cache_dir = os.path.abspath(os.path.join(".abi_cache", "tmp", "dry_run_cache"))
        os.makedirs(_dry_cache_dir, exist_ok=True)
        os.environ["A_ALLOCATOR_CACHE_FILE"] = os.path.join(_dry_cache_dir, "a_allocator_latest.json")
    try:
        return _run_main_body(send_telegram=send_telegram, force=force, dry_run=dry_run)
    finally:
        if dry_run:
            if _prev_alloc_cache_env is None:
                os.environ.pop("A_ALLOCATOR_CACHE_FILE", None)
            else:
                os.environ["A_ALLOCATOR_CACHE_FILE"] = _prev_alloc_cache_env


def _run_main_body(send_telegram: bool = True, force: bool = False, dry_run: bool = False):
    target_cand = os.environ.get("INFERENCE_TARGET_CANDIDATE")
    run_id = os.environ.get("INFERENCE_RUN_ID", f"verif_{int(datetime.now().timestamp())}")
    receipt_dir = os.environ.get("INFERENCE_RECEIPT_DIR", "cache/inference_receipts")
    staging_dir = os.environ.get("VERIFICATION_STAGING_DIR", "cache/verification_staging")

    # XỬ LÝ VERIFICATION MODE (STAGE 8/8)
    if target_cand:
        v_stream, v_model, v_path, v_thr, v_actual_hash = load_verification_model(target_cand)
        if v_model is None or v_actual_hash is None:
            os.makedirs(receipt_dir, exist_ok=True)
            fail_status = "BUNDLE_HASH_RESOLVE_FAILED" if v_actual_hash is None else "VERIFICATION_MODEL_LOAD_FAILED"
            fail_rec = {
                "status": fail_status,
                "candidate_id": target_cand,
                "bundle_hash": v_actual_hash or None,
                "db_committed": False,
                "target_predicted": False,
                "run_id": run_id,
                "error": "Failed to load verification model or resolve actual bundle hash",
            }
            for rf in [os.path.join(receipt_dir, f"receipt_{run_id}.json"), os.path.join(receipt_dir, "latest_receipt.json")]:
                with open(rf, "w", encoding="utf-8") as f:
                    json.dump(fail_rec, f)
            return

        try:
            from src.pipeline.db_persistence import set_verification_threshold_override
            if v_thr:
                set_verification_threshold_override(v_stream, v_thr)
        except Exception:
            pass

        from src.pipeline.feature_building import _resolve_target_date
        from src.data.database import SessionLocal, ModelSignal
        _target_date_check = _resolve_target_date()
        _is_locked_day = False
        try:
            _db_guard = SessionLocal()
            try:
                _existing = _db_guard.query(ModelSignal).filter(
                    ModelSignal.date == _target_date_check,
                    ModelSignal.region == "MB",
                    ModelSignal.status.in_(["PENDING", "NO_TRADE"])
                ).all()
                _is_locked_day = bool(_existing) and any(getattr(s, "telegram_sent_at", None) is not None for s in _existing)
            finally:
                _db_guard.close()
        except Exception:
            pass

        loaded_models = {v_stream: v_model}
        df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()
        if df_infer is None or df_infer.empty:
            return

        proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d, infer_date=infer_date)

        try:
            from src.strategy.b2_calibrator import B2_Calibrator
            b2 = B2_Calibrator()
            b2.fit()
            proba_dict = b2.calibrate(proba_dict)
            proba_dict = run_allocator(proba_dict, infer_date=infer_date)
        except Exception:
            pass

        os.makedirs(receipt_dir, exist_ok=True)
        if _is_locked_day:
            locked_rec = {
                "status": "VERIFIED_LOCKED_DAY",
                "candidate_id": target_cand,
                "bundle_hash": v_actual_hash,
                "db_committed": False,
                "target_predicted": bool(proba_dict.get(v_stream) is not None),
                "run_id": run_id,
                "target_date": infer_date,
                "stream": v_stream,
                "verification_mode": True,
            }
            for rf in [os.path.join(receipt_dir, f"receipt_{run_id}.json"), os.path.join(receipt_dir, "latest_receipt.json")]:
                with open(rf, "w", encoding="utf-8") as f:
                    json.dump(locked_rec, f)
            return
        else:
            os.makedirs(staging_dir, exist_ok=True)
            staged_path = os.path.join(staging_dir, f"staged_{target_cand}_{run_id}.json")
            
            def _sanitize_for_json(val):
                if isinstance(val, dict):
                    return {k: _sanitize_for_json(v) for k, v in val.items()}
                if isinstance(val, (list, tuple)):
                    return [_sanitize_for_json(v) for v in val]
                if hasattr(val, "tolist"):
                    return val.tolist()
                if hasattr(val, "item"):
                    return val.item()
                return val

            staged_payload = {
                "candidate_id": target_cand,
                "bundle_hash": v_actual_hash,
                "target_date": infer_date,
                "stream": v_stream,
                "proba_dict": _sanitize_for_json(proba_dict),
                "m3_allocation": {},
            }
            with open(staged_path, "w", encoding="utf-8") as sf:
                json.dump(
                    staged_payload,
                    sf,
                    default=lambda x: x.tolist() if hasattr(x, "tolist") else (x.item() if hasattr(x, "item") else str(x))
                )

            norm_rec = {
                "status": "VERIFIED",
                "candidate_id": target_cand,
                "bundle_hash": v_actual_hash,
                "db_committed": False,
                "target_predicted": bool(proba_dict.get(v_stream) is not None),
                "run_id": run_id,
                "target_date": infer_date,
                "stream": v_stream,
                "staged_artifact": staged_path,
                "verification_mode": True,
            }
            for rf in [os.path.join(receipt_dir, f"receipt_{run_id}.json"), os.path.join(receipt_dir, "latest_receipt.json")]:
                with open(rf, "w", encoding="utf-8") as f:
                    json.dump(
                        norm_rec,
                        f,
                        default=lambda x: x.tolist() if hasattr(x, "tolist") else (x.item() if hasattr(x, "item") else str(x))
                    )
            return

    # RAM_PREFLIGHT_GUARD (C1 & Council fix: ngưỡng ràng buộc với Peak RAM ước tính theo Phase)
    import gc
    gc.collect()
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
    _force_run = force or os.environ.get("INFERENCE_FORCE", "").strip() in ("1", "true", "yes")

    _free_mb = psutil.virtual_memory().available / (1024 * 1024)
    if _free_mb < _RAM_MIN_MB:
        if _force_run:
            print(
                f"⚠️ [RAM GUARD] RAM khả dụng {_free_mb:.0f}MB < ngưỡng {_RAM_MIN_MB}MB, "
                f"nhưng phát hiện cờ --force -> Tiếp tục thực thi Inference!"
            )
        else:
            _msg = (
                f"⚠️ [RAM GUARD] Huỷ Inference: RAM khả dụng {_free_mb:.0f}MB < "
                f"ngưỡng {_RAM_MIN_MB}MB (Phase={_current_phase}, Peak ước tính={_peak_ram}MB).\n"
                f"Trainer đang chạy? Inference sẽ retry ở scheduling cycle tiếp theo."
            )
            print(_msg)
            try:
                if send_telegram:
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
    if not dry_run:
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
                # Case 2: Có signal nhưng chưa gửi TG → Gửi bù Telegram, không block im lặng (Send backlog TG report instead of silent block)
                print("="*60)
                print(f"📤 [IDEMPOTENCY GUARD] Đã có {len(_existing)} signal cho ngày {_target_date_check} (chưa gửi Telegram).")
                print(f"    Tiến hành gửi bù Telegram cho các signal đã tồn tại...")
                print("="*60)
                import json as _json
                for _s in _existing:
                    _nums = _json.loads(_s.predicted_numbers) if _s.predicted_numbers else []
                    _label = "🛡️ NO_TRADE" if _s.status == "NO_TRADE" else "⏳ PENDING (gửi bù TG)"
                    print(f"  {_label} | {_s.model_name:<15} conf={_s.confidence_score:.4f} | nums={_nums}")
                if send_telegram:
                    try:
                        send_formatted_telegram_report({}, {}, _target_date_check)
                        print(f"✅ [IDEMPOTENCY GUARD] Đã gửi bù Telegram thành công cho ngày {_target_date_check}.")
                        # Gửi kèm bản tin A_Allocator 2.0 nếu có
                        allocator_cache_file = "cache/a_allocator_latest.json"
                        if os.path.exists(allocator_cache_file):
                            try:
                                with open(allocator_cache_file, "r", encoding="utf-8") as af:
                                    alloc_data = _json.load(af)
                                if alloc_data and alloc_data.get("success"):
                                    send_allocator_telegram_report(alloc_data, infer_date=_target_date_check)
                            except Exception as _af_err:
                                print(f"⚠️ [IDEMPOTENCY GUARD] Lỗi gửi bù Allocator Telegram: {_af_err}")
                    except Exception as _tg_err:
                        print(f"❌ [IDEMPOTENCY GUARD] Lỗi khi gửi bù Telegram: {_tg_err}")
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
            print("   → Pipeline dừng hoàn toàn. Không phát tín hiệu khi đang trong trạng thái TRIPPED.")
            return {}  # B3 TRIPPED: Block signals when breaker active
    except Exception:
        pass

    # REC-30 / W4-05: Pre-Inference Freshness Guard MUST run BEFORE build_inference_features()
    # Pass latest_draw_date=None so it compares against latest settled draw in DB (not tomorrow's infer_date)
    # (Chạy Pre-Inference Freshness Gate TRƯỚC build_inference_features và đối chiếu với MAX(daily_draws.date))
    try:
        from src.pipeline.freshness_guard import ensure_pre_inference_freshness
        ensure_pre_inference_freshness(check_only=bool(dry_run), latest_draw_date=None)
    except Exception as _fe:
        logger.debug(f"[FRESHNESS-CHECK] Error: {_fe}")

    # PHASE 1: Load M1+M2 từ ModelRegistry
    loaded_models = load_m1_m2_models()
    loaded_l1_keys_snapshot = sorted(loaded_models.keys()) if isinstance(loaded_models, dict) else []
        
    # PHASE 2: Chạy M3 On-The-Fly
    m3_allocation = run_m3_on_the_fly()
        
    # PHASE 3: Thu thập probabilities từ M1+M2
    df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = build_inference_features()
    
    if df_infer is None or df_infer.empty:
        return
        
    proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d, infer_date=infer_date)

    # PHASE 4.4: B2 Calibrator (Nắn chỉnh xác suất) — REC-27: Bayesian unweighting for A_Allocator
    try:
        from src.strategy.b2_calibrator import B2_Calibrator
        b2 = B2_Calibrator()
        b2.fit()
        raw_p = proba_dict.get("_raw_probas", proba_dict)
        proba_dict = b2.calibrate(proba_dict)
        if hasattr(b2, "calibrate_full_for_allocator"):
            proba_dict["_calibrated_probas"] = b2.calibrate_full_for_allocator(raw_p)
    except Exception as e:
        import traceback
        print("EXCEPTION IN B2 CALIBRATOR:", e)
        traceback.print_exc()

    # PHASE 4.5: A Allocator 2.0 (Autonomous Swarm Commander)
    try:
        proba_dict = run_allocator(proba_dict, infer_date=infer_date)
    except Exception as e:
        import traceback
        print("EXCEPTION IN ALLOCATOR 2.0:", e)
        traceback.print_exc()

    # PHASE 4: Đẩy vào Module1Allocator để tính Kelly dựa trên xác suất đã hiệu chuẩn B2 & Allocator
    kelly_allocations, drawdown_warnings = run_kelly_allocation(proba_dict)

    if dry_run:
        # F3-04 dry-run mode: verify allocator date, L1 model isolation & PF_MB_x7 without mutating DB/cache
        # (Chế độ chạy thử không ghi DB, không ghi đè cache production, không gửi Telegram)
        alloc_cache_path = os.environ.get("A_ALLOCATOR_CACHE_FILE", "cache/a_allocator_latest.json")
        alloc_date = None
        if os.path.exists(alloc_cache_path):
            try:
                with open(alloc_cache_path, "r", encoding="utf-8") as af:
                    alloc_date = json.load(af).get("date")
            except Exception:
                alloc_date = None

        pf_x7_status = {}
        try:
            from src.strategy.portfolio.portfolio_executor import PortfolioExecutor
            pf_x7_status = PortfolioExecutor().get_portfolio_status("PF_MB_x7")
        except Exception as _pe:
            pf_x7_status = {"error": str(_pe)}

        loaded_l1_keys = loaded_l1_keys_snapshot or (sorted(loaded_models.keys()) if isinstance(loaded_models, dict) else [])
        summary = {
            "dry_run": True,
            "db_writes_skipped": True,
            "infer_date": infer_date,
            "loaded_l1_models": loaded_l1_keys,
            "combo_models_in_l1": [k for k in loaded_l1_keys if "combo" in k.lower()],
            "disabled_m2_m4_in_l1": [k for k in loaded_l1_keys if k.lower().startswith(("m2_", "m4_"))],
            "allocator_cache_date": alloc_date,
            "allocator_is_no_trade": bool(proba_dict.get("is_no_trade", False)),
            "pf_mb_x7_effective_mode": pf_x7_status.get("effective_mode"),
            "pf_mb_x7_m2_match2": pf_x7_status.get("components", {}).get("m2_match2", {}),
        }
        print("\n=== [DRY-RUN SUMMARY] ===")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return summary

    
    # PHASE 4.6: Combo Meta-Learner (Layer 2) — F0-03: Preserve ALL handled keys including NO_TRADE
    combo_written = set()
    try:
        combo_results = run_combo_meta_inference(infer_date)
        if isinstance(combo_results, dict):
            # Include ALL keys handled by run_combo_meta_inference (including NO_TRADE) so L1 never overwrites them
            # (Giữ toàn bộ key đã xử lý kể cả NO_TRADE để Phase 5 không ghi đè bằng L1)
            combo_written = set(combo_results.keys())
        elif combo_results:
            combo_written = {
                f"{r.get('module')}_{r.get('stream')}"
                for r in combo_results
                if isinstance(r, dict) and r.get("module") and r.get("stream")
            }
    except Exception as e:
        print(f"Lỗi Combo Meta Inference: {e}")
        combo_results = {}

    # PHASE 5: Lưu vào DB (Lưu M1/M2/M3, skip các combo2 đã được Meta-Learner xử lý)
    save_all_signals_to_db(proba_dict, m3_allocation, infer_date, skip_models=combo_written, force=_force_run)

    # PHASE 4.8: M8 Top-K Consensus — F0-05: Only execute when m8_consensus is in selected_models & artifact exists
    # (Chỉ chạy M8 khi được chọn trong config/trade_champions.json và có artifact)
    from src.pipeline.model_inference import get_active_trade_models as _get_active_trade_models
    from src.config.m8_constants import M8_MODEL_PATH as _M8_MODEL_PATH
    if "m8_consensus" in _get_active_trade_models() and os.path.exists(_M8_MODEL_PATH):
        m8_results = run_m8_phase(df_infer, day_data_numbers, infer_date)
    else:
        m8_results = []
        print("ℹ️ [M8-GATE] Bỏ qua run_m8_phase (m8_consensus không nằm trong selected_models hoặc thiếu model).")

    # PHASE 5.05: Lưu Daily Component Snapshot cho Portfolio Allocator (SIP-007 / G-02)
    try:
        from src.strategy.portfolio.component_snapshot import save_daily_component_snapshot
        snap_path = save_daily_component_snapshot(
            infer_date=infer_date,
            proba_dict=proba_dict,
            db_path="dinhso.db"
        )
        print(f"📸 Đã lưu Daily Component Snapshot: {snap_path}")
    except Exception as snap_err:
        print(f"⚠️ Lỗi lưu Component Snapshot (sẽ dùng SQL fallback): {snap_err}")

    # PHASE 5.1: Portfolio Allocator Champions (PF_MB_x7, PF_MB_x2, PF_MB_pa3)
    try:
        from src.strategy.portfolio.portfolio_executor import run_all_portfolios_inference
        pa_signals = run_all_portfolios_inference(infer_date, force=_force_run)
        print(f"✅ Đã chạy và lưu tín hiệu Portfolio Champions: {list(pa_signals.keys())}")
    except Exception as pa_err:
        print(f"⚠️ Lỗi chạy Portfolio inference: {pa_err}")

    # PHASE 6: Gửi Telegram (Gửi sau khi đã chạy xong toàn bộ M8/Combo/Portfolio để hiển thị đủ)
    if send_telegram:
        send_formatted_telegram_report(proba_dict, m3_allocation, infer_date, kelly_allocations, drawdown_warnings, force=_force_run)
        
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
    _parser.add_argument(
        "--dry-run", action="store_true",
        help="Chạy suy luận kiểm định không ghi DB, không ghi cache production và không gửi Telegram."
    )
    _args = _parser.parse_args()
    main(send_telegram=not _args.no_telegram, force=_args.force, dry_run=_args.dry_run)
