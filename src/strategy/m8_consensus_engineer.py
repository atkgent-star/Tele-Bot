# src/strategy/m8_consensus_engineer.py
"""
M8 Data Engineering Pipeline.
Bóc tách features từ Top-K Champions của M2 và T2.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from pathlib import Path
from typing import List, Tuple
from src.config.m8_constants import (
    M8_TOP_K_M2, M8_TOP_K_T2, M8_MIN_CHAMPIONS,
    M8_BLOCK_SIZE_DAYS, M8_TRAIN_RATIO, M8_RANDOM_SEED,
    M8_LEADERBOARD_PATH,
)


# ─────────────────────────────────────────────
# 1. Champion Selection
# ─────────────────────────────────────────────

def get_champions(K: int, stream_type: str,
                  leaderboard_path: str = M8_LEADERBOARD_PATH) -> List[str]:
    """
    Đọc holdout_results.json, trả về Top-K model_id.
    """
    valid_streams = {"m2", "t2"}
    if stream_type not in valid_streams:
        raise ValueError(f"stream_type phải là một trong {valid_streams}, nhận: {stream_type}")

    path = Path(leaderboard_path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy leaderboard: {leaderboard_path}")

    data = json.loads(path.read_text(encoding="utf-8"))

    # Support both old fake 'champions' format and new real 'champions_by_stream' format
    entries = []
    if "champions" in data:
        entries = data["champions"]
    elif "champions_by_stream" in data:
        for stream_group, models in data["champions_by_stream"].items():
            for m in models:
                # Add group mapping manually since JSON groups by model_type
                m["stream_type"] = m.get("stream_type", stream_group.split(" - ")[0].lower())
                entries.append(m)
    else:
        raise KeyError(f"Key 'champions' hoặc 'champions_by_stream' không tồn tại trong {leaderboard_path}")

    # Map M8 stream name to Dinh So stream name
    target_stream = "match2" if stream_type == "m2" else "top2"
    filtered_entries = [entry for entry in entries if entry.get("stream_type") == target_stream]

    if not filtered_entries:
        raise ValueError(f"Leaderboard không có champion nào cho stream '{target_stream}'")

    # Lọc: Chỉ nhận Champion đã qua OOS với net_pnl > 0 (loại zombie)
    filtered_entries = [e for e in filtered_entries if e.get("net_pnl", -1) > 0]

    if not filtered_entries:
        raise ValueError(
            f"Không có Champion nào có net_pnl > 0 cho stream '{target_stream}'. "
            "Cần chạy lại WFO với V5 Swarm để sinh Champion hợp lệ."
        )

    # Sort: PRUDEX là tiêu chí chính, Net PnL là tie-breaker phụ
    sorted_entries = sorted(
        filtered_entries,
        key=lambda x: (x.get("prudex_score", 0.0), x.get("net_pnl", 0)),
        reverse=True
    )
    top_k = sorted_entries[:K]

    if len(top_k) < M8_MIN_CHAMPIONS:
        raise ValueError(
            f"Không đủ champions để train M8. "
            f"Cần tối thiểu {M8_MIN_CHAMPIONS}, hiện có {len(top_k)} cho stream '{stream_type}'."
        )

    champion_ids = [entry["name"] for entry in top_k]
    print(f"[M8 ENGINEER] Champions {stream_type.upper()}: {champion_ids}")
    return champion_ids


# ─────────────────────────────────────────────
# 2. Consensus Matrix Builder
# ─────────────────────────────────────────────

def build_consensus_matrix(
    df_historical: pd.DataFrame,
    champion_ids_m2: List[str],
    champion_ids_t2: List[str],
    model_loader_fn,
    is_inference: bool = False
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Tạo Consensus Matrix từ predict_proba của các Champions.

    ANTI-LEAKAGE: Hàm này chỉ gọi predict() — KHÔNG train model.
    Các Champions đã được train trên data riêng, không chồng lên df_historical.
    """
    if df_historical.empty:
        return pd.DataFrame(), pd.DataFrame()
        
    if "date" not in df_historical.columns:
        raise ValueError("df_historical phải có cột 'date'")

    required_targets = ["match_2_hits", "is_top_2"]
    if not is_inference:
        for col in required_targets:
            if col not in df_historical.columns:
                raise ValueError(
                    f"df_historical thiếu cột target '{col}'. "
                    f"Cần có: {required_targets}"
                )

    all_m2_probas, all_t2_probas = [], []

    # Collect M2 probas
    for model_id in champion_ids_m2:
        model = model_loader_fn(model_id)
        if model is None: continue
        features = _get_model_features(df_historical, model_id, model=model)
        
        # BUG GAP FIX: Inject context cho HierarchicalWrapper trong M8 Pipeline
        if hasattr(model, 'set_predict_context') and 'number' in df_historical.columns:
            model.set_predict_context(df_historical['number'].values.astype(int))
            
        proba = model.predict_proba(features)[:, 1]
        all_m2_probas.append(proba)

    # Collect T2 probas
    for model_id in champion_ids_t2:
        model = model_loader_fn(model_id)
        if model is None: continue
        features = _get_model_features(df_historical, model_id, model=model)
        
        # BUG GAP FIX: Inject context cho HierarchicalWrapper trong M8 Pipeline
        if hasattr(model, 'set_predict_context') and 'number' in df_historical.columns:
            model.set_predict_context(df_historical['number'].values.astype(int))
            
        proba = model.predict_proba(features)[:, 1]
        all_t2_probas.append(proba)

    if not all_m2_probas or not all_t2_probas:
        import sys
        print("[SKIP] M8 requires successfully loaded models. Exiting gracefully.")
        sys.exit(0)

    # Build consensus features
    m2_matrix = np.column_stack(all_m2_probas)  # shape: (n_days, K_m2)
    t2_matrix = np.column_stack(all_t2_probas)  # shape: (n_days, K_t2)

    M2_THRESHOLD = 0.50
    T2_THRESHOLD = 0.50

    X = pd.DataFrame({
        "m2_vote_count":        (m2_matrix > M2_THRESHOLD).sum(axis=1),
        "m2_avg_proba":         m2_matrix.mean(axis=1),
        "m2_max_proba":         m2_matrix.max(axis=1),
        "m2_std_proba":         m2_matrix.std(axis=1),
        "t2_vote_count":        (t2_matrix > T2_THRESHOLD).sum(axis=1),
        "t2_avg_proba":         t2_matrix.mean(axis=1),
        "t2_max_proba":         t2_matrix.max(axis=1),
        "t2_std_proba":         t2_matrix.std(axis=1),
        # Cross-consensus: cả M2 và T2 cùng agree
        "cross_consensus_flag": (
            ((m2_matrix > M2_THRESHOLD).sum(axis=1) >= 3) &
            ((t2_matrix > T2_THRESHOLD).sum(axis=1) >= 3)
        ).astype(int),
    }, index=df_historical.index)

    if is_inference:
        return X, pd.DataFrame()

    y = df_historical[required_targets].copy()

    print(f"[M8 ENGINEER] Consensus matrix: {X.shape}, targets: {y.shape}")
    print(f"[M8 ENGINEER] Positive rate match_2_hits: {y['match_2_hits'].mean():.3f}")
    print(f"[M8 ENGINEER] Positive rate is_top_2:     {y['is_top_2'].mean():.3f}")

    return X, y


def _get_model_features(df: pd.DataFrame, model_id: str, model=None) -> pd.DataFrame:
    """
    Helper: Lấy đúng feature columns cho một model cụ thể và apply encode_maps của model đó.
    """
    import os
    import json
    
    # 1. Trích xuất danh sách cột features mong muốn từ model
    feature_cols = None
    if model is not None:
        try:
            if hasattr(model, '_b'):
                feature_cols = model._b.feature_names
            elif hasattr(model, 'get_booster'):
                feature_cols = model.get_booster().feature_names
        except Exception as e:
            print(f"[M8 ENGINEER] Could not extract features from model {model_id}: {e}")

    # Fallback nếu không trích xuất được features
    if not feature_cols:
        exclude_cols = ["date", "result", "match_2_hits", "is_top_2", "is_combo_2", "is_combo_3", "is_combo_4", "day_of_week"]
        feature_cols = [c for c in df.columns if c not in exclude_cols]
        sub_df = df[feature_cols].select_dtypes(include=[np.number]).copy()
        return sub_df.fillna(0)

    # 2. Tạo bản sao df chỉ chứa feature_cols và điền 0 cho cột thiếu
    X = df.copy()
    for c in feature_cols:
        if c not in X.columns:
            X[c] = 0
    X = X[feature_cols].copy()

    # 3. Load và apply encode_maps tương ứng của model
    maps_file = os.path.join("models_champion", model_id.replace(".json", "_encode_maps.json"))
    if os.path.exists(maps_file):
        try:
            with open(maps_file, "r", encoding="utf-8") as f:
                encode_maps = json.load(f)
            for col, mapping in encode_maps.items():
                if col in X.columns:
                    X[col] = X[col].astype(str).map(mapping).fillna(-1).astype(float)
        except Exception as e:
            print(f"[M8 ENGINEER] Error applying encode_maps for {model_id}: {e}")

    # 4. Đảm bảo mọi cột đều là numeric để XGBoost DMatrix không lỗi
    for col in X.columns:
        if not pd.api.types.is_numeric_dtype(X[col]):
            X[col] = pd.to_numeric(X[col], errors='coerce').fillna(0)

    return X.fillna(0).astype(float)


# ─────────────────────────────────────────────
# 3. Block ID Assignment (bắt buộc cho GroupShuffleSplit)
# ─────────────────────────────────────────────

def assign_block_ids(
    df: pd.DataFrame,
    block_size_days: int = M8_BLOCK_SIZE_DAYS,
) -> pd.Series:
    """
    Gán block_id cho mỗi row dựa trên date.
    Rows cùng block → cùng block_id → GroupShuffleSplit giữ nguyên block.
    """
    if "date" not in df.columns:
        raise ValueError("DataFrame phải có cột 'date'")

    dates = pd.to_datetime(df["date"])
    min_date = dates.min()
    day_offset = (dates - min_date).dt.days
    block_ids = (day_offset // block_size_days).astype(int)

    n_blocks = block_ids.nunique()
    print(f"[M8 ENGINEER] Assigned {n_blocks} blocks "
          f"({block_size_days} days each) to {len(df)} rows")
    return block_ids
