import os
import json
import glob
import pickle
import xgboost as xgb
import pandas as pd
import numpy as np

from src.mlops.model_registry import ModelRegistry
from src.strategy.m8_consensus_engineer import build_consensus_matrix, get_champions
from src.config.m8_constants import M8_MODEL_PATH, M8_TOP_K_M2, M8_TOP_K_T2
from src.strategy.m8_combo_generator import generate_dynamic_combos
from src.data.database import SessionLocal, ModelSignal

def load_champion_by_filename(filename: str):
    """
    Load model XGBoost từ tên file đầy đủ trong thư mục models_champion/.
    Đây là API chuẩn dùng cho M8 consensus loader — tránh mọi string manipulation
    sai dẫn đến không tìm thấy file.
    
    Args:
        filename: Tên file đầy đủ, ví dụ 'MB_m2_match2_win_362050.json'
    Returns:
        xgb.Booster nếu tìm thấy, None nếu không tìm thấy.
    """
    path = os.path.join("models_champion", filename)
    if os.path.exists(path):
        try:
            model = xgb.Booster()
            model.load_model(path)
            print(f"[LOAD] Champion loaded: {filename}")
            return model
        except Exception as e:
            print(f"[ERROR] Cannot load {filename}: {e}")
    else:
        print(f"[WARN] File not found in models_champion/: {filename}")
    return None


def load_best_model(prefix):
    """Lấy model JSON có PnL cao nhất. Hỗ trợ cả 2 format: 'champions' và 'champions_by_stream'."""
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
                if prefix in champ_name:
                    top_champ_path = os.path.join("models_champion", champ_name)
                    if os.path.exists(top_champ_path):
                        model = xgb.Booster()
                        model.load_model(top_champ_path)
                        print(f"[LOAD] Holdout champion loaded: {champ_name}")
                        return model
        except Exception as e:
            print(f"[WARN] Cannot read holdout_results.json: {e}")

    # Fallback: glob search by prefix pattern
    files = glob.glob(f"models_champion/*{prefix}*.json")
    # Exclude non-model json files (_threshold, _encode_maps, _golden, _strategy, _pnl_report)
    exclude_patterns = ["_threshold", "_encode_maps", "_golden", "_strategy", "_pnl_report"]
    files = [f for f in files if not any(pat in f for pat in exclude_patterns)]
    if not files:
        files = glob.glob(f"models/*{prefix}*.json")
        files = [f for f in files if not any(pat in f for pat in exclude_patterns)]
        if not files:
            return None
    
    def get_pnl(f):
        try:
            return int(f.split("_win_")[-1].split(".json")[0].split("_")[0])
        except:
            return -999999999
            
    best_file = max(files, key=get_pnl)
    
    model = xgb.Booster()
    model.load_model(best_file)
    print(f"[LOAD] Fallback by filename: {os.path.basename(best_file)}")
    return model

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

def load_m1_m2_models():
    """Load các mô hình M1, M2 từ Registry"""
    registry = ModelRegistry()
    STREAMS = ["match2", "match3", "top2", "top3"] # combo2/3 handled separately
    MODULES = ["m1", "m2", "m3"]
    
    loaded_models = {}
    print("📥 Nạp các model từ ModelRegistry...")
    for module in MODULES:
        for stream in STREAMS:
            model = registry.load_latest_model(module, stream)
            if model:
                loaded_models[f"{module}_{stream}"] = model
                print(f"✅ Đã nạp: {module}_{stream}")
                
    model_vip = load_best_model("xgb_vip_ensemble")
    if model_vip and "m1_match2" not in loaded_models: 
        loaded_models["m1_match2"] = model_vip
        print("✅ Đã nạp Champion VIP Ensemble làm fallback cho m1_match2")
        
    return loaded_models

def run_m3_on_the_fly():
    """Chạy M3 On-The-Fly Inference"""
    print("\n⚡ Đang chạy M3 On-The-Fly Inference...")
    m3_allocation = []
    try:
        from src.strategy.inference_m3_top import run_top3_inference
        # Inference engine mới (Unified 3-Digit Ranker)
        m3_allocation = run_top3_inference()
    except Exception as e:
        import traceback
        print(f"⚠️ M3 Error (bỏ qua): {e}")
        traceback.print_exc()
    return m3_allocation

def run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d=None, day_data_numbers_3d=None):
    """Suy luận M1, M2"""
    proba_dict = {}
    print("\n⚡ Đang chạy Suy luận M1+M2...")
    for model_key, model in loaded_models.items():
        try:
            is_3d = ("top3" in model_key or "match3" in model_key) and day_data_X_3d is not None and day_data_numbers_3d is not None
            current_X = day_data_X_3d if is_3d else day_data_X
            current_numbers = day_data_numbers_3d if is_3d else day_data_numbers
            
            if hasattr(model, 'predict_proba'):
                feats = getattr(model, "feature_names_in_", None)
                X_input = current_X.copy()
                if feats is not None:
                    missing = [f for f in feats if f not in X_input.columns]
                    for m in missing:
                        X_input[m] = 0
                    X_input = X_input[list(feats)]
                preds = model.predict_proba(X_input)[:, 1]
                proba_dict[model_key] = {num: float(p) for num, p in zip(current_numbers, preds)}
            elif hasattr(model, 'predict') and not str(type(model)).find("Booster") != -1 and not hasattr(model, 'feature_names'):
                feats = getattr(model, "feature_names_in_", None)
                X_input = current_X.copy()
                if feats is not None:
                    missing = [f for f in feats if f not in X_input.columns]
                    for m in missing:
                        X_input[m] = 0
                    X_input = X_input[list(feats)]
                preds = model.predict(X_input)
                proba_dict[model_key] = {num: float(p) for num, p in zip(current_numbers, preds)}
            else:
                dmatrix = adapt_dmatrix_for_model(current_X, model)
                if dmatrix:
                    preds = model.predict(dmatrix)
                    proba_dict[model_key] = {num: float(p) for num, p in zip(current_numbers, preds)}
        except Exception as e:
            print(f"⚠️ Lỗi suy luận {model_key}: {e}")
    return proba_dict

def run_allocator(proba_dict):
    """Chạy suy luận A_Allocator (Vanguard WFO MultiOutputRegressor hoặc Legacy)"""
    print("\n🔮 Đang chạy A_Allocator Inference...")
    a_proba = None
    wfo_joblib = "cache/models/a_allocator_wfo.joblib"
    champ_joblib = "models_champion/MB_allocator_match2_champion.joblib"
    legacy_pkl = "cache/models/a_allocator.pkl"
    
    # 1. Ưu tiên WFO Champion MultiOutputRegressor (Pipeline B Mới)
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
                from datetime import datetime
                dow = datetime.now().weekday()
                
                rows = []
                for num in all_numbers:
                    m1_m = p_m1.get(num, 0.0)
                    m2_m = p_m2.get(num, 0.0)
                    m3_m = p_m3.get(num, 0.0)
                    m1_t = p_t1.get(num, 0.0)
                    m2_t = p_t2.get(num, 0.0)
                    m3_t = p_t3.get(num, 0.0)
                    
                    cons_m = (m1_m + m2_m + m3_m) / 3.0
                    cons_t = (m1_t + m2_t + m3_t) / 3.0
                    agree = int(m1_m > 0.5) + int(m2_m > 0.5) + int(m3_m > 0.5) + int(m1_t > 0.5) + int(m2_t > 0.5) + int(m3_t > 0.5)
                    max_p = max(m1_m, m2_m, m3_m, m1_t, m2_t, m3_t)
                    ev_m = (cons_m * 80 - (1 - cons_m) * 23) / 100.0
                    ev_t = (cons_t * 700 - (1 - cons_t) * 10) / 700.0
                    
                    rows.append({
                        "m1_match2_proba": m1_m, "m2_match2_proba": m2_m, "m3_match2_proba": m3_m,
                        "m1_top2_proba": m1_t,   "m2_top2_proba": m2_t,   "m3_top2_proba": m3_t,
                        "consensus_match2": cons_m, "consensus_top2": cons_t, "agreement_score": agree,
                        "max_proba": max_p, "ev_match2": ev_m, "ev_top2": ev_t, "day_of_week": dow
                    })
                
                df_infer = pd.DataFrame(rows)
                preds = allocator_model.predict(df_infer)
                
                scores = {}
                for idx, num in enumerate(all_numbers):
                    pos_pnls = np.maximum(0, preds[idx])
                    total_exp = float(np.sum(pos_pnls))
                    scores[num] = total_exp
                    
                sorted_scores = dict(sorted(scores.items(), key=lambda x: x[1], reverse=True))
                a_proba = sorted_scores
                print(f"✅ WFO Champion Allocator loaded ({os.path.basename(active_joblib)}): Top pick = {list(a_proba.keys())[:3]}")
        except Exception as e:
            print(f"⚠️ WFO Champion Allocator infer thất bại ({e}), fallback sang Legacy...")
            
    # 2. Fallback sang Legacy A_Allocator pkl
    if not a_proba and os.path.exists(legacy_pkl):
        try:
            from src.strategy.a_allocator import A_Allocator
            import joblib
            allocator = joblib.load(legacy_pkl)
            p_m1 = proba_dict.get("m1_match2", {})
            p_m2 = proba_dict.get("m2_match2", {})
            p_m3 = proba_dict.get("m3_match2", {})
            a_proba = allocator.allocate_capital("match2", p_m1, p_m2, p_m3)
            print(f"✅ Legacy Allocator loaded: Top pick = {list(a_proba.keys())[:3] if a_proba else 'N/A'}")
        except Exception as e:
            print(f"Legacy Allocator load thất bại: {e}")
            
    if not a_proba:
        print("⚠️ Allocator chưa được train hoặc không có score — fallback m1_match2")
        a_proba = proba_dict.get("m1_match2", {})

    if a_proba:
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
                # Dùng load_champion_by_filename() để load trực tiếp, không cắt xén tên.
                booster = load_champion_by_filename(name)
                if booster is None:
                    return None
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
        scores_df = exporter.export_historical_scores()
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
                
            top_k = strategy.get("top_k", 2)
            features = strategy.get("features", [])
            
            X_infer = day_cb2[features]
            preds = meta_model.predict(xgb.DMatrix(X_infer))
            day_cb2["meta_score"] = preds
            
            top_k_df = day_cb2.sort_values(by="meta_score", ascending=False).head(top_k)
            
            db_cb = SessionLocal()
            try:
                # Xóa kết quả cũ trong ngày để tránh trùng lặp
                model_db_name = f"{module}_combo2"
                db_cb.query(ModelSignal).filter_by(
                    date=infer_date, region="MB", model_name=model_db_name
                ).delete()
                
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
