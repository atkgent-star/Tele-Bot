import os
import sys
import json
import glob
import pickle
import logging
import xgboost as xgb
import pandas as pd
import numpy as np

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = PROJECT_ROOT

# Model tiêu thụ output của model khác — loại trừ để tránh self-loop (INF-4 / H3)
META_MODELS = {"a_allocator", "m8_consensus"}

# Serving modes cho inference (AC-S56-037)
PRODUCTION_ELIGIBLE_MODES = {
    "REAL_XGBOOST",            # Default — XGBoost JSON Booster
    "REAL_XGBOOST_ONNX_INT8",  # Quantized ONNX INT8 serving mode
}


from src.mlops.model_registry import ModelRegistry, is_model_audit_safe
from src.strategy.m8_consensus_engineer import build_consensus_matrix, get_champions
from src.config.m8_constants import M8_MODEL_PATH, M8_TOP_K_M2, M8_TOP_K_T2
from src.strategy.m8_combo_generator import generate_dynamic_combos
from src.data.database import SessionLocal, ModelSignal

def load_champion_by_filename(filename: str):
    """
    Load model XGBoost hoặc HierarchicalWrapper từ tên file đầy đủ trong thư mục models_champion/.
    Hỗ trợ cả ONNX INT8 khi SERVING_MODE=REAL_XGBOOST_ONNX_INT8 (AC-S56-037).
    """
    path = os.path.join("models_champion", filename)
    if os.path.exists(path):
        try:
            if filename.endswith(".pkl"):
                from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper
                model = HierarchicalWrapper.load_bundle(path, mmap_mode='r')
                logger.info(f"[LOAD] Champion loaded (PKL bundle with mmap): {filename}")
            else:
                # Kiểm tra chế độ ONNX INT8 nếu được chỉ định và file .onnx tồn tại (AC-S56-037)
                onnx_path = os.path.splitext(path)[0] + ".onnx"
                serving_mode = os.environ.get("SERVING_MODE", "REAL_XGBOOST")
                if serving_mode == "REAL_XGBOOST_ONNX_INT8" and os.path.exists(onnx_path):
                    try:
                        import onnxruntime as ort
                        opts = ort.SessionOptions()
                        opts.intra_op_num_threads = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))
                        model = ort.InferenceSession(onnx_path, opts, providers=["CPUExecutionProvider"])
                        logger.info(f"[LOAD] Champion loaded (ONNX INT8): {onnx_path} (mode=REAL_XGBOOST_ONNX_INT8)")
                        return model
                    except Exception as onnx_err:
                        logger.warning(f"[LOAD] ONNX load failed ({onnx_err}), falling back to XGBoost Booster")

                # H1 fix: đọc INFERENCE_BOOSTER_NTHREAD (biến riêng, không phải INFERENCE_MAX_THREADS)
                _nthread = int(os.environ.get("INFERENCE_BOOSTER_NTHREAD", "2"))
                model = xgb.Booster({"nthread": _nthread})
                model.load_model(path)
                logger.info(f"[LOAD] Champion loaded (JSON): {filename} (nthread={_nthread})")
            return model
        except Exception as e:
            logger.error(f"[ERROR] Cannot load {filename}: {e}")
    return None


def get_active_trade_models() -> set:
    """
    Xác định danh sách các model/stream được tick chọn cho Live Trading.
    Tự động chuẩn hóa cả tên đầy đủ (MB_m3_combo2_win_...) lẫn stream key (m3_combo2, a_allocator, m8_consensus).
    """
    config_path = "config/trade_champions.json"
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            selected = cfg.get("selected_models")
            if isinstance(selected, list) and selected:
                active_set = set(selected)
                # Chuẩn hóa thêm stream key ngắn gọn cho từng model được tick
                for s in selected:
                    s_lower = str(s).lower()
                    for mod in ["m1", "m2", "m3", "m4"]:
                        for st in ["match2", "top2", "top3", "match3", "combo2"]:
                            if f"{mod}_{st}" in s_lower:
                                active_set.add(f"{mod}_{st}")
                    if "allocator" in s_lower:
                        active_set.add("a_allocator")
                    if "consensus" in s_lower or "m8" in s_lower:
                        active_set.add("m8_consensus")
                return active_set
        except Exception as e:
            logger.warning(f"Lỗi đọc config/trade_champions.json: {e}")

    # Fallback mặc định: Tự động chọn các model có PnL > 0 từ holdout_results
    active_set = set()
    holdout_path = "cache/holdout_results.json"
    if os.path.exists(holdout_path):
        try:
            with open(holdout_path, "r", encoding="utf-8") as f:
                h_data = json.load(f)
            for champ in h_data.get("champions", []):
                pnl = float(champ.get("pnl", champ.get("oos_pnl", champ.get("net_pnl", 0))))
                name = champ.get("name", "")
                if pnl > 0:
                    active_set.add(name)
                    for mod in ["m1", "m2", "m3", "m4"]:
                        for st in ["match2", "top2", "top3", "match3", "combo2"]:
                            if f"{mod}_{st}" in name.lower():
                                active_set.add(f"{mod}_{st}")
        except Exception:
            pass

    if not active_set:
        active_set = {"m1_match2", "m2_match2", "m1_combo2", "m2_combo2", "a_allocator", "m8_consensus"}

    return active_set


def load_best_model(prefix, min_pnl: float = None):
    """Lấy model JSON có PnL cao nhất theo danh sách được tick chọn. Hỗ trợ cả 2 format: 'champions' và 'champions_by_stream'."""
    holdout_path = "cache/holdout_results.json"
    if os.path.exists(holdout_path):
        try:
            with open(holdout_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Format 1: flat list 'champions'
            candidates = data.get("champions", [])
            
            # Format 2: dict 'champions_by_stream' — flatten tất cả group lại
            if not candidates and "champions_by_stream" in data:
                for group_models in data["champions_by_stream"].values():
                    candidates.extend(group_models)
            
            for champ in candidates:
                champ_name = champ.get("name", "")
                # BUG 2 FIX: Dùng chuỗi or để tránh bẫy 'pnl: None' trong holdout_results
                raw_pnl = champ.get("pnl") or champ.get("oos_pnl") or champ.get("net_pnl") or champ.get("wfo_holdout_pnl") or 0.0
                champ_pnl = float(raw_pnl)
                if prefix in champ_name:
                    if min_pnl is not None and champ_pnl <= min_pnl:
                        logger.info(f"[SELECTION-FILTER] Champion {champ_name} bi bo qua do PnL ({champ_pnl}) <= {min_pnl}")
                        return None
                    top_champ_path = os.path.join("models_champion", champ_name)
                    # BUG 2 FIX: Nếu holdout_results không có extension, thử các extension hợp lệ
                    if not os.path.exists(top_champ_path):
                        for ext in [".json", ".joblib", ".pkl"]:
                            if os.path.exists(f"{top_champ_path}{ext}"):
                                top_champ_path = f"{top_champ_path}{ext}"
                                break
                    if os.path.exists(top_champ_path):
                        if not is_model_audit_safe(top_champ_path, stream=prefix):
                            logger.warning("[LIVE GATE] Holdout candidate %s không đủ audit/activation", champ_name)
                            continue
                        # SAFETY GATE: Kiểm tra xem candidate có đang trong pipeline chưa hoàn thành không
                        try:
                            from src.mlops.pipeline_state import is_champion_trade_ready, extract_champion_hash, _state_path
                            c_hash = extract_champion_hash(top_champ_path)
                            if os.path.exists(_state_path(c_hash)) and not is_champion_trade_ready(c_hash):
                                logger.warning(f"[SAFETY GATE] Champion {champ_name} (hash={c_hash}) chưa hoàn tất post-promote pipeline -> bỏ qua, tìm candidate khác.")
                                continue
                        except Exception as gate_err:
                            logger.warning(f"[SAFETY GATE] Lỗi kiểm tra trade ready (bỏ qua): {gate_err}")

                        model = xgb.Booster()
                        model.load_model(top_champ_path)
                        logger.info(f"[LOAD] Holdout champion loaded: {champ_name}")
                        return model
        except Exception as e:
            logger.warning(f"[WARN] Cannot read holdout_results.json: {e}")

    # Fallback: glob search by prefix pattern
    files = glob.glob(f"models_champion/*{prefix}*.json")
    # Exclude non-model json files
    exclude_patterns = [
        "_threshold", "_encode_maps", "_golden", "_strategy", "_pnl_report",
        "_audit", "_activation", "_xai_importance", "_calibration", "_equity_curve", "_pca_encoder", "_oos_audit"
    ]
    files = [f for f in files if not any(pat in f for pat in exclude_patterns)]
    if not files:
        files = glob.glob(f"models/*{prefix}*.json")
        files = [f for f in files if not any(pat in f for pat in exclude_patterns)]
        if not files:
            return None

    # BUG 3 FIX: Lọc bỏ model bị Quarantine khỏi glob fallback
    # Trước đây glob không đọc trade_champions.json → model bị cách ly vẫn có thể được load
    try:
        _quar_path = "config/trade_champions.json"
        if os.path.exists(_quar_path):
            with open(_quar_path, "r", encoding="utf-8") as _qf:
                _qcfg = json.load(_qf)
            _quarantined_names = {
                q.get("model", "") for q in _qcfg.get("quarantined", [])
            }
            if _quarantined_names:
                _before = len(files)
                files = [
                    f for f in files
                    if os.path.basename(f) not in _quarantined_names
                    and os.path.splitext(os.path.basename(f))[0] not in _quarantined_names
                ]
                _removed = _before - len(files)
                if _removed > 0:
                    logger.info(f"[QUARANTINE FILTER] Đã loại {_removed} model(s) bị cách ly khỏi fallback search")
                if not files:
                    logger.warning(f"[QUARANTINE FILTER] Tất cả glob results cho '{prefix}' đều bị quarantine.")
                    return None
    except Exception as _qe:
        logger.warning(f"[QUARANTINE FILTER] Không đọc được quarantine list: {_qe} — bỏ qua filter")
    
    def get_pnl(f):
        # Ưu tiên đọc từ file json nếu có key oos_pnl
        try:
            with open(f, "r", encoding="utf-8") as jf:
                jdata = json.load(jf)
                if jdata.get("oos_pnl") is not None:
                    return float(jdata["oos_pnl"])
                if jdata.get("pnl") is not None:
                    return float(jdata["pnl"])
        except Exception:
            pass
        # Fallback đọc từ tên file
        try:
            return float(f.split("_win_")[-1].split(".json")[0].split("_")[0])
        except Exception:
            return -999999999.0
            
    # Lọc bỏ các file chưa trade-ready nếu có pipeline state
    ready_files = []
    for f in sorted(files, key=get_pnl, reverse=True):
        if not is_model_audit_safe(f, stream=prefix):
            continue
        try:
            from src.mlops.pipeline_state import is_champion_trade_ready, extract_champion_hash, _state_path
            f_hash = extract_champion_hash(f)
            if os.path.exists(_state_path(f_hash)) and not is_champion_trade_ready(f_hash):
                logger.warning(f"[SAFETY GATE] Fallback file {os.path.basename(f)} chưa trade ready -> bỏ qua.")
                continue
        except Exception:
            pass
        ready_files.append(f)

    if not ready_files:
        return None  # Không fallback sang file audit/activation chưa đủ điều kiện Live

    for best_file in sorted(ready_files, key=get_pnl, reverse=True):
        best_pnl = get_pnl(best_file)
        if min_pnl is not None and best_pnl <= min_pnl:
            logger.info(f"[SELECTION-FILTER] Model prefix {prefix} (file: {os.path.basename(best_file)}) bi bo qua do PnL ({best_pnl}) <= {min_pnl}")
            continue
        try:
            model = xgb.Booster()
            model.load_model(best_file)
            logger.info(f"[LOAD] Fallback by filename: {os.path.basename(best_file)} (PnL: {best_pnl})")
            return model
        except Exception as e:
            logger.warning(f"[LOAD] Cannot load candidate {best_file}: {e}")
    return None

def adapt_dmatrix_for_model(X: pd.DataFrame, model) -> xgb.DMatrix:
    """Adapter Pattern: Ánh xạ cấu trúc dữ liệu mới về chuẩn cũ"""
    if not model:
        return None
        
    expected_features = None
    if hasattr(model, 'feature_names'):
        expected_features = model.feature_names
    elif hasattr(model, 'feature_names_in_'):
        expected_features = model.feature_names_in_
        
    if not expected_features:
        return xgb.DMatrix(X)
        
    X_adapted = X.copy()
    
    rename_map = {
        'is_lo_roi': 'is_drop',
        'lo_roi_count': 'drop_count',
        'lo_hits': 'match_2_hits',
        'lo_hits_next_3_days': 'match_2_hits_next_3_days',
        'is_de': 'is_top_2'
    }
    
    for old_col, new_col in rename_map.items():
        if new_col in X_adapted.columns:
            X_adapted[old_col] = X_adapted[new_col]
            
    final_cols = []
    for col in expected_features:
        if col in X_adapted.columns:
            final_cols.append(X_adapted[col])
        else:
            final_cols.append(pd.Series(0, index=X_adapted.index, name=col))
            
    X_final = pd.concat(final_cols, axis=1)
    return xgb.DMatrix(X_final)

def resolve_p_abs(model_key: str, best_champion_file: str = None) -> tuple[float, str]:
    """
    Xác định P_abs theo thứ tự ưu tiên 4 tầng (Sprint 47 v2.0):
    1. CIO Override qua env var (can thiệp tay, ưu tiên tuyệt đối): CIO_P_ABS_{MODEL_KEY}
    2. CIO Advisor cache (cache/cio_confidence_thresholds.json) — nguồn CHÍNH
    3. _threshold.json p10 (fallback nếu CIO Advisor chưa chạy hoặc file thiếu stream này)
    4. 0.0 — fallback cuối cùng nếu không có bất kỳ nguồn nào

    Trả về (p_abs, source) để log rõ ràng nguồn nào đang được dùng.
    """
    import os, json, glob

    # 1. Env override (vd: CIO_P_ABS_M1_MATCH2=0.40)
    clean_key = model_key.upper().replace('-', '_')
    env_key = f"CIO_P_ABS_{clean_key}"
    env_override = os.environ.get(env_key)
    if env_override:
        try:
            return float(env_override), "env_override"
        except ValueError:
            pass

    # 2. CIO Advisor cache (cache/cio_confidence_thresholds.json)
    cio_cache_path = "cache/cio_confidence_thresholds.json"
    if os.path.exists(cio_cache_path):
        try:
            with open(cio_cache_path, "r", encoding="utf-8") as f:
                cio_data = json.load(f)
            if model_key in cio_data and "p_abs" in cio_data[model_key]:
                return float(cio_data[model_key]["p_abs"]), "cio_advisor"
        except Exception as e:
            logger.warning(f"[CONFIDENCE-GATE] Lỗi đọc cio_confidence_thresholds.json: {e}")

    # 3. _threshold.json fallback
    if best_champion_file and os.path.exists(best_champion_file.replace(".json", "_threshold.json").replace(".pkl", "_threshold.json")):
        th_path = best_champion_file.replace(".json", "_threshold.json").replace(".pkl", "_threshold.json")
        try:
            with open(th_path, "r", encoding="utf-8") as f:
                th_data = json.load(f)
            if "p_abs_oos_p10" in th_data:
                p_raw = float(th_data["p_abs_oos_p10"])
                # BUG-M1 Guard: neu p_abs duoc luu dang percentile (0-100) thay vi probability (0-1)
                if p_raw > 1.0:
                    logger.warning(f"[CONFIDENCE-GATE] BUG-M1 Detected: p_abs={p_raw} >1.0 (likely percentile). Normalizing /100.")
                    p_raw = p_raw / 100.0
                return p_raw, "threshold_json_p10_fallback"
            if "p_abs" in th_data:
                p_raw = float(th_data["p_abs"])
                if p_raw > 1.0:
                    p_raw = p_raw / 100.0
                if p_raw > 0.0:
                    return p_raw, "threshold_json_p_abs_fallback"
        except Exception as e:
            logger.warning(f"[CONFIDENCE-GATE] Loi doc {th_path}: {e}")
    else:
        module_name = "m3" if "m3_" in model_key else ("m2" if "m2_" in model_key else "m1")
        stream_name = model_key.replace(f"{module_name}_", "")
        patterns = [
            f"models_champion/*_{module_name}_{stream_name}_win_*_threshold.json",
            f"models_champion/*{module_name}*{stream_name}*win*_threshold.json",
            f"models_champion/*{model_key}*_threshold.json"
        ]
        th_files = []
        for pat in patterns:
            th_files.extend(glob.glob(pat))
        if th_files:
            def _pnl(f):
                try: return int(f.split("_win_")[-1].split("_threshold")[0].split("_")[0])
                except: return -999999
            best_th = max(th_files, key=_pnl)
            try:
                with open(best_th, "r", encoding="utf-8") as f:
                    th_data = json.load(f)
                if "p_abs_oos_p10" in th_data:
                    p_raw = float(th_data["p_abs_oos_p10"])
                    # BUG-M1 Guard: normalize if stored as percentile
                    if p_raw > 1.0:
                        logger.warning(f"[CONFIDENCE-GATE] BUG-M1 Detected: p_abs={p_raw} >1.0 (likely percentile) in {best_th}. Normalizing /100.")
                        p_raw = p_raw / 100.0
                    return p_raw, "threshold_json_p10_fallback"
                # Also check "p_abs" field directly (older format)
                if "p_abs" in th_data:
                    p_raw = float(th_data["p_abs"])
                    if p_raw > 1.0:
                        logger.warning(f"[CONFIDENCE-GATE] BUG-M1 Detected: p_abs field={p_raw} >1.0 in {best_th}. Normalizing /100.")
                        p_raw = p_raw / 100.0
                    if p_raw > 0.0:
                        return p_raw, "threshold_json_p_abs_fallback"
            except Exception as e:
                logger.warning(f"[CONFIDENCE-GATE] Loi doc {best_th}: {e}")

    return 0.0, "no_source_found"


def _save_today_gate_status(model_key: str, status_record: dict):
    """Lưu vết trạng thái gate hôm nay phục vụ Dashboard SSE (Task S47-5)"""
    import os, json
    cache_file = "cache/today_confidence_status.json"
    os.makedirs("cache", exist_ok=True)
    all_status = {}
    today_prefix = str(pd.Timestamp.now().date())
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                # Dọn dẹp các bản ghi cũ của ngày hôm trước để tránh stale leak
                for k, v in raw_data.items():
                    if isinstance(v, dict) and str(v.get("updated_at", "")).startswith(today_prefix):
                        all_status[k] = v
        except Exception:
            all_status = {}
    all_status[model_key] = status_record
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(all_status, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"[CONFIDENCE-GATE] Không thể ghi today_confidence_status.json: {e}")

def load_m1_m2_models():
    """Load các mô hình M1, M2 theo danh sách tick chọn trong cấu hình (Mặc định bỏ tick các model lỗ)"""
    registry = ModelRegistry()
    STREAMS = ["match2", "top2", "top3", "match3", "combo2"]
    MODULES = ["m1", "m2", "m3", "m4"]
    active_selected = get_active_trade_models()
    
    loaded_models = {}
    print(f"📥 Nạp các model từ ModelRegistry (Active Selection: {len(active_selected)} models)...")
    for module in MODULES:
        for stream in STREAMS:
            model_key = f"{module}_{stream}"
            if active_selected and model_key not in active_selected:
                logger.info(f"[SELECTION-FILTER] Model {model_key} đang ở trạng thái BỎ TICK (Unticked) -> Bỏ qua.")
                continue
            model = registry.load_latest_model(module, stream)
            if model:
                loaded_models[model_key] = model
                print(f"✅ Đã nạp: {model_key}")
                
    if ("m1_match2" in active_selected or not active_selected) and "m1_match2" not in loaded_models: 
        model_vip = load_best_model("xgb_vip_ensemble")
        if model_vip:
            loaded_models["m1_match2"] = model_vip
            print("✅ Đã nạp Champion VIP Ensemble làm fallback cho m1_match2")
        
    return loaded_models

def run_m3_on_the_fly():
    """Chạy M3 On-The-Fly Inference"""
    print("\n⚡ Đang chạy M3 On-The-Fly Inference...")
    m3_allocation = []
    try:
        from src.strategy.inference_m3_top import run_top3_inference, M3TopInference
        # 1. Thử Unified 3-Digit Ranker
        m3_allocation = run_top3_inference()
        # 2. Fallback to on-the-fly M3 top inference
        if not m3_allocation:
            bot = M3TopInference(region="MB")
            m3_allocation = bot.generate_tomorrow_signals()
    except Exception as e:
        import traceback
        print(f"⚠️ M3 Error (bỏ qua): {e}")
        traceback.print_exc()
    return m3_allocation

def run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d=None, day_data_numbers_3d=None):
    """Suy luận M1, M2 kết hợp Confidence Gate (P_abs) — Tối ưu RAM float32, copy-on-demand & chu kỳ GC (Sprint 56 Phase 1)"""
    import gc
    proba_dict = {}
    print("\n⚡ Đang chạy Suy luận M1+M2...")

    # Pre-cast các cột số sang float32 MỘT LẦN (giảm 50% RAM so với float64, bảo toàn cột string cho encoding)
    def _downcast_numeric_to_float32(df):
        if df is None:
            return None
        float_cols = df.select_dtypes(include=['float64']).columns
        if len(float_cols) > 0:
            df = df.copy()
            df[float_cols] = df[float_cols].astype('float32')
        return df

    _X_2d_f32 = _downcast_numeric_to_float32(day_data_X)
    _X_3d_f32 = _downcast_numeric_to_float32(day_data_X_3d)

    _model_count = 0
    for model_key, model in list(loaded_models.items()):
        try:
            is_3d = ("top3" in model_key or "match3" in model_key or "m4_top2" in model_key) and _X_3d_f32 is not None and day_data_numbers_3d is not None
            current_X = _X_3d_f32 if is_3d else _X_2d_f32
            current_numbers = day_data_numbers_3d if is_3d else day_data_numbers
            _is_copied = False
            
            # --- Áp dụng Label Encoding cho model mới ---
            import glob, json
            encode_maps = None
            module_name = "m4" if "m4_" in model_key else ("m3" if "m3_" in model_key else ("m2" if "m2_" in model_key else "m1"))
            stream_name = model_key.replace(f"{module_name}_", "")
            
            # Ưu tiên 1: Exact match từ model.encode_maps_path hoặc model.champion_path
            best_map_file = None
            if hasattr(model, 'encode_maps_path') and model.encode_maps_path and os.path.exists(model.encode_maps_path):
                best_map_file = model.encode_maps_path
            elif hasattr(model, 'champion_path') and model.champion_path:
                direct_map = model.champion_path.replace(".json", "_encode_maps.json").replace(".pkl", "_encode_maps.json")
                if os.path.exists(direct_map):
                    best_map_file = direct_map

            if not best_map_file and not getattr(model, "is_verification_model", False):
                patterns = [
                    f"models_champion/*_{module_name}_{stream_name}_win_*_encode_maps.json",
                    f"models_champion/*{module_name}*{stream_name}*win*_encode_maps.json",
                ]
                map_files = []
                for pattern in patterns:
                    map_files.extend(glob.glob(pattern))
                    
                if map_files:
                    def _pnl(f):
                        try: return int(f.split("_win_")[-1].split("_encode_maps")[0].split("_")[0])
                        except: return -999999
                    best_map_file = max(map_files, key=_pnl)

            if best_map_file:
                try:
                    with open(best_map_file, "r", encoding="utf-8") as f:
                        encode_maps = json.load(f)
                except Exception as e:
                    print(f"Lỗi đọc {best_map_file}: {e}")
                    
            if encode_maps:
                if not _is_copied and current_X is not None:
                    current_X = current_X.copy()
                    _is_copied = True
                for col, mapping in encode_maps.items():
                    if current_X is not None and col in current_X.columns:
                        current_X[col] = current_X[col].astype(str).map(mapping).fillna(-1).astype(int)
            
            # Universal fallback: encode mọi cột object/string còn lại (bazi, qimen, v.v.)
            # bằng Label Encoding on-the-fly để XGBoost không nhận string, kèm Warning
            unmapped_cols = current_X.select_dtypes(include=['object', 'category']).columns.tolist() if current_X is not None else []
            if unmapped_cols:
                logger.warning(f"[ENCODE_MAPS WARNING] Model {model_key} thiếu encode_maps cho các cột: {unmapped_cols}. Đang dùng fallback encoding.")
                if not _is_copied and current_X is not None:
                    current_X = current_X.copy()
                    _is_copied = True
                for col in unmapped_cols:
                    unique_vals = sorted(current_X[col].astype(str).unique())
                    val_map = {v: i for i, v in enumerate(unique_vals)}
                    current_X[col] = current_X[col].astype(str).map(val_map).fillna(-1)
            
            if current_X is not None:
                try:
                    current_X = current_X.astype("float32")
                except Exception:
                    current_X = pd.get_dummies(current_X).astype("float32")

            # S53-5: Tự động nạp PCA Encoder đi kèm Champion Model (nếu có)
            best_pca_file = None
            if hasattr(model, 'champion_path') and model.champion_path:
                direct_pca = model.champion_path.replace(".json", "_pca_encoder.pkl").replace(".pkl", "_pca_encoder.pkl")
                if os.path.exists(direct_pca):
                    best_pca_file = direct_pca

            if not best_pca_file and not getattr(model, "is_verification_model", False):
                pca_patterns = [
                    f"models_champion/*_{module_name}_{stream_name}_win_*_pca_encoder.pkl",
                    f"models_champion/*{module_name}*{stream_name}*win*_pca_encoder.pkl",
                ]
                pca_files = []
                for pattern in pca_patterns:
                    pca_files.extend(glob.glob(pattern))
                if pca_files:
                    def _pca_pnl(f):
                        try: return int(f.split("_win_")[-1].split("_pca_encoder")[0].split("_")[0])
                        except: return -999999
                    best_pca_file = max(pca_files, key=_pca_pnl)

            if best_pca_file:
                try:
                    import joblib
                    pca_enc = joblib.load(best_pca_file)
                    if not _is_copied and current_X is not None:
                        current_X = current_X.copy()
                        _is_copied = True
                    features_base = [c for c in current_X.columns if not c.startswith("pca_dim_")]
                    pca_transformed = pca_enc.transform(current_X[features_base].fillna(0.0).values)
                    for i in range(5):
                        current_X[f"pca_dim_{i}"] = pca_transformed[:, i]
                except Exception as _pca_err:
                    logger.warning(f"[PCA LOAD] Không thể áp dụng PCA Encoder cho {model_key}: {_pca_err}")

            preds = None
            if hasattr(model, 'predict_proba'):
                feats = getattr(model, "feature_names_in_", None)
                if feats is not None:
                    missing = [f for f in feats if f not in current_X.columns]
                    if missing:
                        X_input = current_X.copy()
                        for m in missing:
                            X_input[m] = 0
                        X_input = X_input[list(feats)]
                    else:
                        X_input = current_X[list(feats)]
                else:
                    X_input = current_X
                
                # BUG GAP FIX: Inject context cho HierarchicalWrapper
                if hasattr(model, 'set_predict_context'):
                    model.set_predict_context(np.array(current_numbers, dtype=int))
                    
                preds = model.predict_proba(X_input)[:, 1]

            elif hasattr(model, 'predict') and not str(type(model)).find("Booster") != -1 and not hasattr(model, 'feature_names'):
                feats = getattr(model, "feature_names_in_", None)
                if feats is not None:
                    missing = [f for f in feats if f not in current_X.columns]
                    if missing:
                        X_input = current_X.copy()
                        for m in missing:
                            X_input[m] = 0
                        X_input = X_input[list(feats)]
                    else:
                        X_input = current_X[list(feats)]
                else:
                    X_input = current_X
                preds = model.predict(X_input)
            else:
                dmatrix = adapt_dmatrix_for_model(current_X, model)
                if dmatrix:
                    preds = model.predict(dmatrix)

            if preds is not None:
                # --- [SPRINT 58] Áp dụng Top2 Marginalization cho m4_top2 (1000 số -> 100 số) ---
                if model_key == "m4_top2" and len(preds) == 1000:
                    from src.strategy.top2_marginalizer import Top2Marginalizer
                    _marginalizer = Top2Marginalizer()
                    _temp_df = pd.DataFrame({
                        "last2": [f"{int(n)%100:02d}" for n in current_numbers],
                        "proba": preds
                    })
                    _preds_100 = _marginalizer.marginalize(_temp_df, proba_col="proba", last2_col="last2", method="noisy_or")
                    current_numbers = [item[0] for item in _preds_100]
                    preds = np.array([item[1] for item in _preds_100])

                # --- [SPRINT 47 TASK 3] Áp dụng Confidence Gate (P_abs) ---
                p_abs, p_abs_source = resolve_p_abs(model_key, best_champion_file=getattr(model, 'champion_path', None))
                if p_abs_source == "no_source_found":
                    logger.warning(
                        f"[CONFIDENCE-GATE] {model_key}: Không tìm thấy nguồn P_abs nào "
                        f"(env/CIO/threshold.json). Đang chạy KHÔNG LỌC."
                    )
                else:
                    logger.info(f"[CONFIDENCE-GATE] {model_key}: P_abs={p_abs:.4f} (nguồn: {p_abs_source})")

                max_p = float(np.max(preds)) if len(preds) > 0 else 0.0
                num_above_pabs = sum(1 for p in preds if float(p) >= p_abs)

                # Ghi vết trạng thái gate hôm nay (Task S47-5)
                gate_status_record = {
                    "model_key": model_key,
                    "p_max": round(max_p, 4),
                    "p_abs": round(p_abs, 4),
                    "source": p_abs_source,
                    "status": "PASS" if (p_abs > 0 and num_above_pabs == 0) else "ACTIVE",
                    "num_qualified": num_above_pabs,
                    "updated_at": str(pd.Timestamp.now())
                }
                _save_today_gate_status(model_key, gate_status_record)

                is_combo_stream = "combo" in model_key.lower() or "cb" in model_key.lower()
                if p_abs > 0 and num_above_pabs == 0:
                    if is_combo_stream and max_p >= (p_abs * 0.85):
                        # Dung sai 15% cho combo stream (xác suất đôi phân phối hẹp)
                        combo_tol_pabs = p_abs * 0.85
                        qualified_preds = {
                            num: float(p) for num, p in zip(current_numbers, preds) if float(p) >= combo_tol_pabs
                        }
                        proba_dict[model_key] = qualified_preds
                        logger.warning(
                            f"[COMBO-GATE] {model_key}: P_max={max_p:.4f} nằm trong dung sai 15% của P_abs={p_abs:.4f} "
                            f"(ngưỡng={combo_tol_pabs:.4f}). Cho phép trade {len(qualified_preds)} số."
                        )
                        gate_status_record["status"] = "ACTIVE"
                        gate_status_record["num_qualified"] = len(qualified_preds)
                        _save_today_gate_status(model_key, gate_status_record)
                    else:
                        logger.warning(f"[CONFIDENCE-GATE] {model_key}: P_max={max_p:.4f} < P_abs={p_abs:.4f}. Agent PASS (không đủ tự tin, đứng ngoài).")
                        proba_dict[model_key] = {}
                elif p_abs > 0:
                    proba_dict[model_key] = {
                        num: float(p) for num, p in zip(current_numbers, preds) if float(p) >= p_abs
                    }
                else:
                    proba_dict[model_key] = {
                        num: float(p) for num, p in zip(current_numbers, preds)
                    }
        except Exception as e:
            print(f"⚠️ Lỗi suy luận {model_key}: {e}")
        finally:
            # Giải phóng model và GC chu kỳ để giữ RAM an toàn
            if model_key in loaded_models:
                del loaded_models[model_key]
            _model_count += 1
            if _model_count % 4 == 0:
                gc.collect()

    gc.collect()
    return proba_dict

def run_allocator(proba_dict, infer_date=None):
    """Chạy suy luận A_Allocator 2.0 (Autonomous Swarm Commander - Sprint 51 & 52)"""
    print("\n🔮 Đang chạy A_Allocator 2.0 Facade Inference...")
    a_proba = None
    is_no_trade = False
    
    try:
        from src.strategy.a_allocator import A_Allocator
        import numpy as np
        
        allocator = A_Allocator(region="MB", bankroll_vnd=10_000_000.0)
        
        # Chuyển đổi proba_dict sang format model_predictions Dict[model_name -> np.ndarray(100,)]
        model_preds = {}
        for m_name, p_map in proba_dict.items():
            if m_name in META_MODELS:
                continue
            if isinstance(p_map, dict):
                arr = np.zeros(100, dtype=float)
                for k, v in p_map.items():
                    try:
                        idx = int(k)
                        if 0 <= idx < 100:
                            arr[idx] = float(v)
                    except Exception:
                        pass
                model_preds[m_name] = arr
                
        # S53 H6 FIX: Nạp bankroll động từ cấu hình ví/hệ thống thực tế
        effective_bankroll = 10_000_000.0
        try:
            for b_path in ["config/bankroll.json", "cache/current_bankroll.json"]:
                if os.path.exists(b_path):
                    with open(b_path, "r", encoding="utf-8") as bf:
                        b_cfg = json.load(bf)
                        val = b_cfg.get("current_bankroll_vnd", b_cfg.get("bankroll_vnd", b_cfg.get("bankroll")))
                        if val and float(val) > 0:
                            effective_bankroll = float(val)
                            break
        except Exception:
            pass

        alloc_res = allocator.allocate(
            model_predictions=model_preds,
            date=infer_date,
            bankroll_vnd=effective_bankroll
        )
        
        stance = alloc_res.get("stance", {})
        stance_mode = str(stance.get("mode", "")).upper()
        leverage_multiplier = float(stance.get("leverage_multiplier", 1.0))
        budget_ceiling = float(alloc_res.get("budget_ceiling_vnd", 1.0))

        # B2 FIX: Nếu phán quyết là NO_TRADE -> Triệt tiêu 100% tín hiệu, không fallback mua số
        if stance_mode == "NO_TRADE" or leverage_multiplier == 0.0 or budget_ceiling == 0.0:
            is_no_trade = True
            a_proba = {}
            print(f"🛑 A_Allocator 2.0 Stance: NO_TRADE ({stance.get('reason', 'Đứng ngoài bảo toàn vốn')}) — Triệt tiêu 100% tín hiệu mua.")
        else:
            # Gom các số Top picks từ danh mục tối ưu 6 targets
            top_picks = {}
            targets = alloc_res.get("targets", {})
            for t_key in ["top2", "match2", "cb2", "top3"]:
                if t_key in targets:
                    t_alloc = targets[t_key]
                    orders = getattr(t_alloc, "orders", t_alloc.get("orders", []) if isinstance(t_alloc, dict) else [])
                    for o in orders:
                        sel = o.get("selection", "")
                        if isinstance(sel, list):
                            sel = "-".join(sel)
                        elif not sel:
                            sel = str(o.get("number", ""))
                        if sel:
                            top_picks[str(sel)] = float(o.get("proba", 0.80))
                            
            if top_picks:
                a_proba = top_picks
                print(f"✅ A_Allocator 2.0 Facade hoàn tất ({len(top_picks)} mục tiêu): Top picks = {list(a_proba.keys())[:5]}")
    except Exception as e:
        print(f"⚠️ A_Allocator 2.0 Facade lỗi ({e}), fallback sang Legacy...")

    # B12 FIX: Kiểm tra cache snapshot xem allocator trước đó đã quyết định NO_TRADE chưa
    if not a_proba and not is_no_trade:
        latest_cache = "cache/a_allocator_latest.json"
        if os.path.exists(latest_cache):
            try:
                with open(latest_cache, "r", encoding="utf-8") as f:
                    cache_data = json.load(f)
                    c_stance = cache_data.get("stance", {})
                    if str(c_stance.get("mode", "")).upper() == "NO_TRADE" or float(c_stance.get("leverage_multiplier", 1.0)) == 0.0:
                        is_no_trade = True
                        print("🛑 Phát hiện trạng thái NO_TRADE từ cache snapshot — chặn fallback Legacy.")
            except Exception:
                pass

    # 2. Fallback sang WFO Champion MultiOutputRegressor / Legacy nếu cần (CHỈ chạy khi KHÔNG phải NO_TRADE)
    if not a_proba and not is_no_trade:
        wfo_joblib = "cache/models/a_allocator_wfo.joblib"
        champ_joblib = "models_champion/MB_allocator_match2_champion.joblib"
        active_joblib = wfo_joblib if os.path.exists(wfo_joblib) else (champ_joblib if os.path.exists(champ_joblib) else None)
        if active_joblib:
            try:
                import joblib, numpy as np, pandas as pd
                allocator_model = joblib.load(active_joblib)
                p_m1 = proba_dict.get("m1_match2", {})
                p_m2 = proba_dict.get("m2_match2", {})
                p_m3 = proba_dict.get("m3_match2", {})
                p_t1 = proba_dict.get("m1_top2", {})
                p_t2 = proba_dict.get("m2_top2", {})
                p_t3 = proba_dict.get("m3_top2", {})
                all_numbers = sorted(list(set(p_m1.keys()) | set(p_m2.keys()) | set(p_m3.keys())))
                if all_numbers:
                    rows = []
                    for num in all_numbers:
                        m1_m = p_m1.get(num, 0.0); m2_m = p_m2.get(num, 0.0); m3_m = p_m3.get(num, 0.0)
                        m1_t = p_t1.get(num, 0.0); m2_t = p_t2.get(num, 0.0); m3_t = p_t3.get(num, 0.0)
                        cons_m = (m1_m + m2_m + m3_m) / 3.0
                        cons_t = (m1_t + m2_t + m3_t) / 3.0
                        agree = int(m1_m > 0.5) + int(m2_m > 0.5) + int(m3_m > 0.5) + int(m1_t > 0.5) + int(m2_t > 0.5) + int(m3_t > 0.5)
                        max_p = max(m1_m, m2_m, m3_m, m1_t, m2_t, m3_t)
                        ev_m = (cons_m * 80 - (1 - cons_m) * 23) / 100.0
                        ev_t = (cons_t * 700 - (1 - cons_t) * 10) / 700.0
                        rows.append({
                            "m1_match2_proba": m1_m, "m2_match2_proba": m2_m, "m3_match2_proba": m3_m,
                            "m1_top2_proba": m1_t, "m2_top2_proba": m2_t, "m3_top2_proba": m3_t,
                            "consensus_match2": cons_m, "consensus_top2": cons_t, "agreement_score": agree,
                            "max_proba": max_p, "ev_match2": ev_m, "ev_top2": ev_t, "day_of_week": 0
                        })
                    preds = allocator_model.predict(pd.DataFrame(rows))
                    scores = {num: float(np.sum(np.maximum(0, preds[idx]))) for idx, num in enumerate(all_numbers)}
                    a_proba = dict(sorted(scores.items(), key=lambda x: x[1], reverse=True))
            except Exception as e:
                print(f"⚠️ WFO Champion Allocator fallback lỗi: {e}")

    if not a_proba and not is_no_trade:
        print("⚠️ Allocator chưa được train hoặc không có score — fallback m1_match2")
        a_proba = proba_dict.get("m1_match2", {})

    if is_no_trade:
        proba_dict["a_allocator"] = {}
    elif a_proba:
        proba_dict["a_allocator"] = a_proba
    return proba_dict

def run_m8_phase(df_infer, day_data_numbers, infer_date):
    """Chạy suy luận M8 Top-K Consensus"""
    print("\n🔮 Đang chạy M8 Top-K Consensus Inference...")
    m8_results = []
    if os.path.exists(M8_MODEL_PATH):
        try:
            with open(M8_MODEL_PATH, "rb") as f:
                m8_payload = pickle.load(f)
            m8_model = m8_payload["model"]
            
            champ_m2 = get_champions(K=M8_TOP_K_M2, stream_type="m2")
            champ_t2 = get_champions(K=M8_TOP_K_T2, stream_type="t2")
            
            def _m8_load_model(name):
                # name = tên file đầy đủ từ get_champions(), ví dụ: 'MB_m2_match2_win_362050.json'
                # Hoặc .pkl nếu là HierarchicalWrapper
                booster = load_champion_by_filename(name)
                if booster is None:
                    return None
                    
                # NẾU đã là HierarchicalWrapper (có predict_proba) -> trả về thẳng, không bọc!
                if hasattr(booster, 'predict_proba'):
                    return booster
                    
                class BoosterWrapper:
                    def __init__(self, b):
                        self._b = b
                    def predict_proba(self, X):
                        import xgboost as xgb, numpy as np
                        p = self._b.predict(xgb.DMatrix(X))
                        return np.column_stack([1 - p, p])
                return BoosterWrapper(booster)
                
            X_m8, _ = build_consensus_matrix(
                df_infer,
                champion_ids_m2=champ_m2,
                champion_ids_t2=champ_t2,
                model_loader_fn=_m8_load_model,
                is_inference=True
            )
            
            mask = df_infer['date'] == infer_date
            day_data_X_m8 = X_m8[mask]
            day_data_numbers_aligned = df_infer[mask]['number'].values
            
            if not day_data_X_m8.empty:
                all_probas = m8_model.predict_proba(day_data_X_m8)
                match2_probas = all_probas[0][:, 1]
                top2_probas   = all_probas[1][:, 1]
                avg_probas    = (match2_probas + top2_probas) / 2
                
                number_probas = {int(num): float(prob) for num, prob in zip(day_data_numbers_aligned, avg_probas)}
                
                combos = generate_dynamic_combos(number_probas)
                
                if combos:
                    db_m8 = SessionLocal()
                    try:
                        # Xóa kết quả cũ trong ngày để tránh trùng lặp
                        db_m8.query(ModelSignal).filter_by(
                            date=infer_date, region="MB", model_name="m8_consensus"
                        ).delete()
                        
                        for combo in combos:
                            str_nums = [f"{n:02d}" for n in combo["numbers"]]
                            signal = ModelSignal(
                                date=infer_date,
                                region="MB",
                                model_name="m8_consensus",
                                predicted_numbers=json.dumps([{"stream": combo["combo_type"], "numbers": str_nums}]),
                                confidence_score=combo["joint_proba"],
                                status="PENDING",
                                tag="[M8 - TOP-K CONSENSUS]"
                            )
                            db_m8.add(signal)
                        db_m8.commit()
                        m8_results = combos
                        print(f"✅ [M8] Đã tạo và lưu {len(combos)} combos vào DB.")
                    except Exception as e:
                        db_m8.rollback()
                        print(f"❌ [M8] Lỗi lưu DB: {e}")
                    finally:
                        db_m8.close()
                else:
                    print("⚠️ [M8] Không có combo nào đủ điều kiện.")
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"❌ [M8] Inference lỗi: {e}")
    else:
        print(f"⚠️ [M8] Model chưa được train ({M8_MODEL_PATH} không tồn tại).")
        
    return m8_results

def run_combo_meta_inference(infer_date: str) -> list:
    """Chạy suy luận cho Combo Meta-Learner (CB2, CB3)."""
    print(f"\n[COMBO] Running Combo Meta-Learner Inference for date {infer_date}...")
    import glob, json, joblib, xgboost as xgb
    from src.strategy.combo_score_exporter import ComboScoreExporter
    from src.strategy.combo_feature_engineer import ComboFeatureEngineer
    
    # 1. Update L1 Scores cho ngày hôm nay
    try:
        print("  - Running ComboScoreExporter for L1 Scores...")
        exporter = ComboScoreExporter()
        scores_df = exporter.export_historical_scores(infer_date=infer_date)
    except Exception as e:
        print(f"[ERROR] ComboScoreExporter error: {e}")
        return []
        
    # 2 & 3. Xây dựng feature và Inference cho từng module
    combo_results = []
    modules = ["m1", "m2", "m3"]
    for module in modules:
        try:
            print(f"  - Building ComboFeatureEngineer matrix for {module}...")
            cfe = ComboFeatureEngineer()
            cb2_df = cfe.build_cb2_dataset(module_name=module)
            day_cb2 = cb2_df[cb2_df["date"] == infer_date].copy() if not cb2_df.empty else pd.DataFrame()
        except Exception as e:
            print(f"[ERROR] build_cb2_dataset for {module}: {e}")
            continue
            
        if day_cb2.empty:
            print(f"[WARN] No CB2 data for {module} on date {infer_date}.")
            continue
            
        files = glob.glob(f"models_champion/*_{module}_combo2_win_*.json")
        # ── P1.3 QUARANTINE GATE ─────────────────────────────────────────────
        # Lọc bỏ files bị quarantine theo trade_champions.json và kiểm tra audit safety
        _tc_read_failed = False
        _quarantined_models = set()
        try:
            _tc_path = os.path.join(ROOT, "config", "trade_champions.json")
            if not os.path.exists(_tc_path):
                _tc_path = "config/trade_champions.json"
            if os.path.exists(_tc_path):
                with open(_tc_path, encoding="utf-8") as _tcf:
                    _tc = json.load(_tcf)
                for _q in _tc.get("quarantined", []):
                    if isinstance(_q, dict):
                        _quarantined_models.add(_q.get("model", ""))
                    elif isinstance(_q, str):
                        _quarantined_models.add(_q)
            else:
                logger.error(f"[CB2-QUARANTINE] Không tìm thấy file cấu hình {_tc_path} — fail-closed")
                _tc_read_failed = True
        except Exception as _qe:
            logger.error(f"[CB2-QUARANTINE] Không đọc được trade_champions.json: {_qe} — fail-closed")
            _tc_read_failed = True

        def _is_cb2_audit_safe(f: str) -> bool:
            """Check combo2 champion audit safety: dùng chung bộ kiểm tra SSoT với ModelRegistry.
            Yêu cầu nghiêm ngặt cho Live Gate:
            - Không nằm trong quarantine config (trade_champions.json)
            - audit_version == 'v2'
            - settlement_version == 'ONCE_PER_DAY'
            - as_of hợp lệ và <= 60 ngày
            - production_safe == True, overall_status/status != 'FAIL'
            - Sandbox PnL > 0
            """
            if _tc_read_failed:
                logger.error(f"[CB2-GATE] Lỗi đọc cấu hình quarantine -> chặn model {os.path.basename(f)} (fail-closed)")
                return False
            return is_model_audit_safe(
                f,
                stream="combo2",
                allow_shadow=False,
                quarantined_models=_quarantined_models
            )

        files = [f for f in files if _is_cb2_audit_safe(f)]
        # ── END QUARANTINE GATE ──────────────────────────────────────────────

        if not files:
            print(f"[WARN] No champion model for {module}_combo2")
            continue
            
        def get_pnl(f):
            try: return int(f.split("_win_")[-1].split(".json")[0])
            except: return -999999
            
        best_file = max(files, key=get_pnl)
        strategy_file = best_file.replace(".json", "_threshold.json")
        
        try:
            meta_model = xgb.Booster()
            meta_model.load_model(best_file)
            print(f"[OK] CB2 Meta Champion loaded ({module}): {os.path.basename(best_file)}")
            
            with open(strategy_file, "r", encoding="utf-8") as f:
                strategy = json.load(f)
                
            from src.pipeline.db_persistence import _extract_n_combos_target
            n_combos_target = _extract_n_combos_target(strategy, f"{module}_combo2") or 1
            top_k = n_combos_target

            # SPRINT 49: Dynamic Multi-Stream Sizing Controller
            try:
                from src.strategy.dynamic_sizing_controller import DynamicSizingController
                from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder

                regime_vec = {}
                try:
                    regime_builder = MarketRegimeVectorBuilder()
                    if "scores_df" in locals() and scores_df is not None and not scores_df.empty:
                        regime_vec = regime_builder.compute_regime_features(scores_df, current_date=infer_date)
                except Exception as reg_err:
                    logger.debug(f"Live regime vector computation fallback: {reg_err}")

                sizing_ctrl = DynamicSizingController()
                sizing_decision = sizing_ctrl.calculate_sizing(
                    stream_name=f"{module}_combo2",
                    regime_vector=regime_vec,
                    confidence=float(strategy.get("confidence", 0.5)),
                    gene=strategy
                )
                if sizing_decision.get("action") == "PASS":
                    # Kỷ luật Gene Sniper: không cho phép PASS độc đoán khi Gene quy định số combo
                    top_k = n_combos_target
                else:
                    top_k = max(n_combos_target, sizing_decision.get("k_recommended", n_combos_target))
            except Exception as e:
                logger.warning(f"Dynamic sizing controller fallback for {module}_combo2: {e}")


            features = strategy.get("features") or []
            # FEATURE FALLBACK: Nếu threshold.json không có features (null/rỗng),
            # lấy feature_names trực tiếp từ XGBoost booster (được lưu khi train).
            if not features:
                features = getattr(meta_model, "feature_names", None) or []
                if features:
                    logger.warning(
                        f"[CB2] {module}_combo2: threshold.json thiếu 'features' — "
                        f"fallback sang {len(features)} feature names từ XGBoost booster."
                    )
            if not features:
                logger.error(
                    f"[CB2] {module}_combo2: Không xác định được features (threshold.json=null, booster=none). "
                    f"Bỏ qua module để tránh inference sai."
                )
                continue

            is_legacy_l1 = any(f in features for f in ["head", "tail", "gan", "sum_2", "freq_30"]) or not set(features).issubset(set(day_cb2.columns))
            model_db_name = f"{module}_combo2"
            p_abs, p_abs_source = resolve_p_abs(model_db_name, best_champion_file=best_file)
            logger.info(f"[CB2-CONFIDENCE-GATE] {model_db_name}: P_abs={p_abs:.4f} (nguồn: {p_abs_source})")

            if is_legacy_l1:
                # Xử lý mô hình Legacy Layer 1 (chọn Top 2 số đơn lẻ -> 1 Cặp Sniper)
                logger.info(f"[CB2-LEGACY-SNIPER] {module}_combo2 sử dụng kiến trúc L1 Sniper ({len(features)} features)...")
                try:
                    from src.strategy.feature_engineer import FeatureEngineer
                    fe = FeatureEngineer()
                    df_today = fe.build_dataset(
                        region_code="MB",
                        start_date=infer_date,
                        mode="inference",
                        forced_inference_date=infer_date,
                        use_cache=True
                    )
                    df_infer_nums = df_today[df_today["date"] == infer_date].copy() if df_today is not None else pd.DataFrame()
                    if not df_infer_nums.empty:
                        X_l1 = df_infer_nums.drop(columns=["date"], errors="ignore").copy()
                        for t in ["match_2_hits", "is_top_2", "match_3_hits", "is_top_3", "combo_2_hits", "combo_3_hits"]:
                            if t in X_l1.columns:
                                X_l1 = X_l1.drop(columns=[t])

                        encode_map_path = best_file.replace(".json", "_encode_maps.json")
                        if os.path.exists(encode_map_path):
                            try:
                                with open(encode_map_path, "r", encoding="utf-8") as emf:
                                    _em = json.load(emf)
                                for _col, _map in _em.items():
                                    if _col in X_l1.columns:
                                        X_l1[_col] = X_l1[_col].astype(str).map(_map).fillna(0).astype(float)
                            except Exception as _ex:
                                logger.warning(f"Lỗi đọc encode_maps cho {module}_combo2: {_ex}")

                        for _col in X_l1.columns:
                            if X_l1[_col].dtype == object or str(X_l1[_col].dtype) == "category":
                                X_l1[_col] = pd.to_numeric(X_l1[_col], errors="coerce").fillna(0.0)

                        X_l1_input = X_l1.reindex(columns=features, fill_value=0.0)
                        df_infer_nums["num_proba"] = meta_model.predict(xgb.DMatrix(X_l1_input))

                        valid_l1 = df_infer_nums[df_infer_nums["num_proba"] >= p_abs].sort_values("num_proba", ascending=False)
                        if len(valid_l1) >= 2:
                            top2 = valid_l1.head(2)
                            num_a = int(top2.iloc[0]["number"])
                            num_b = int(top2.iloc[1]["number"])
                            joint_p = float((top2.iloc[0]["num_proba"] + top2.iloc[1]["num_proba"]) / 2.0)
                            if num_a > num_b:
                                num_a, num_b = num_b, num_a
                            top_k_df = pd.DataFrame([{
                                "num_a": num_a,
                                "num_b": num_b,
                                "meta_score": joint_p
                            }])
                            logger.info(f"✅ [CB2-LEGACY-SNIPER] Sinh thành công 1 Cặp Sniper: [{num_a:02d}-{num_b:02d}] (Conf={joint_p:.4f})")
                        else:
                            top_k_df = pd.DataFrame()
                            logger.warning(f"[CB2-LEGACY-SNIPER] Không đủ 2 số vượt P_abs ({p_abs:.4f}). Đứng ngoài.")
                    else:
                        top_k_df = pd.DataFrame()
                except Exception as _l1_err:
                    logger.error(f"[CB2-LEGACY-SNIPER] Lỗi suy luận: {_l1_err}")
                    top_k_df = pd.DataFrame()
            else:
                X_infer = day_cb2[features]
                preds = meta_model.predict(xgb.DMatrix(X_infer))
                day_cb2["meta_score"] = preds

                # FAIL-CLOSED CONFIDENCE GATE CHO COMBO2:
                if p_abs_source == "no_source_found" or p_abs <= 0.0:
                    logger.warning(
                        f"[CB2-CONFIDENCE-GATE] {model_db_name} không có ngưỡng P_abs hợp lệ (nguồn: {p_abs_source}, p_abs={p_abs}) "
                        f"-> FAIL-CLOSED: Chuyển sang NO_TRADE, không phát sinh vé Allocate liều mạng."
                    )
                    qualified_df = pd.DataFrame()
                else:
                    qualified_df = day_cb2[day_cb2["meta_score"] >= p_abs]

                top_k_df = qualified_df.sort_values(by="meta_score", ascending=False).head(top_k) if (top_k > 0 and not qualified_df.empty) else pd.DataFrame()
            
            db_cb = SessionLocal()
            try:
                # Xóa kết quả cũ trong ngày để tránh trùng lặp
                model_db_name = f"{module}_combo2"
                db_cb.query(ModelSignal).filter_by(
                    date=infer_date, region="MB", model_name=model_db_name
                ).delete()
                
                if top_k_df.empty:
                    # Ghi nhận trạng thái NO_TRADE nếu không có ticket nào
                    signal = ModelSignal(
                        date=infer_date,
                        region="MB",
                        model_name=model_db_name,
                        predicted_numbers=json.dumps([]),
                        confidence_score=0.0,
                        status="NO_TRADE",
                        tag=f"[META - COMBO 2 - {module.upper()} - NO_TRADE]"
                    )
                    db_cb.add(signal)
                else:
                    for _, row in top_k_df.iterrows():
                        str_nums = [f"{int(row['num_a']):02d}", f"{int(row['num_b']):02d}"]
                        score = float(row["meta_score"])
                        signal = ModelSignal(
                            date=infer_date,
                            region="MB",
                            model_name=model_db_name,
                            predicted_numbers=json.dumps([{"stream": "cb2", "numbers": str_nums}]),
                            confidence_score=score,
                            status="PENDING",
                            tag=f"[META - COMBO 2 - {module.upper()}]"
                        )
                        db_cb.add(signal)
                        combo_results.append({
                            "combo_type": "cb2",
                            "module": module,
                            "numbers": [int(row["num_a"]), int(row["num_b"])],
                            "joint_proba": score
                        })
                db_cb.commit()
                print(f"[OK] Saved {len(top_k_df)} Combo 2 tickets for {module.upper()}.")
            except Exception as e:
                db_cb.rollback()
                print(f"[ERROR] Failed to save CB2 DB ({module}): {e}")
            finally:
                db_cb.close()
                
        except Exception as e:
            print(f"[ERROR] CB2 Meta inference error ({module}): {e}")
            
    return combo_results
