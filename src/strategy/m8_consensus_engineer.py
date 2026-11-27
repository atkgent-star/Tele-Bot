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
from typing import List, Tuple, Dict, Any, Optional
from src.config.m8_constants import (
    M8_TOP_K_M2, M8_TOP_K_T2, M8_MIN_CHAMPIONS, M8_WARN_CHAMPIONS,
    M8_BLOCK_SIZE_DAYS, M8_TRAIN_RATIO, M8_RANDOM_SEED,
    M8_LEADERBOARD_PATH,
)


# ─────────────────────────────────────────────
# 1. Champion & Swarm Agent Selection
# ─────────────────────────────────────────────

DEFAULT_REGISTRY_PATH = "cache/swarm_subchampions_registry.json"

FIXED_M8_FEATURE_COLUMNS: List[str] = [
    "m2_vote_count",
    "m2_avg_proba",
    "m2_max_proba",
    "m2_std_proba",
    "t2_vote_count",
    "t2_avg_proba",
    "t2_max_proba",
    "t2_std_proba",
    "cross_consensus_flag",
    "swarm_mean_proba",
    "swarm_max_proba",
    "swarm_min_proba",
    "swarm_std_proba",
    "swarm_entropy",
    "swarm_tiered_vote_count",
    "match2_vote_count",
    "top2_vote_count",
]


def _load_quarantined_model_ids(config_path: str = "config/trade_champions.json") -> set[str]:
    """Đọc danh sách model bị cách ly / shadow để loại khỏi M8 Champion pool."""
    disabled: set[str] = set()
    cfg_file = Path(config_path)
    if not cfg_file.exists():
        return disabled
    try:
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        for key in ("quarantined_models", "quarantined", "disabled_models", "shadow_models"):
            vals = cfg.get(key, [])
            if isinstance(vals, (list, tuple, set)):
                for item in vals:
                    s = str(item).strip()
                    if s:
                        disabled.add(s)
                        disabled.add(Path(s).stem)
    except Exception:
        pass
    return disabled

def get_consensus_agents(
    registry_path: str = DEFAULT_REGISTRY_PATH,
    fallback_leaderboard: str = M8_LEADERBOARD_PATH
) -> List[Dict[str, Any]]:
    """
    Đọc danh sách Sub-Champions từ registry JSON (Sprint 50).
    Nếu không tìm thấy, fallback sang đọc holdout_results.json.
    """
    reg_file = Path(registry_path)
    if reg_file.exists():
        try:
            with open(reg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            agents = data.get("agents", [])
            if agents:
                print(f"[M8 ENGINEER] Loaded {len(agents)} Swarm Sub-Champions from {registry_path}")
                return agents
        except Exception as e:
            print(f"[M8 ENGINEER] Warning reading registry {registry_path}: {e}")

    # Fallback to old leaderboard
    print(f"[M8 ENGINEER] Falling back to leaderboard: {fallback_leaderboard}")
    agents = []
    try:
        m2_ids = get_champions(M8_TOP_K_M2, "m2", fallback_leaderboard)
        for mid in m2_ids:
            agents.append({"agent_id": mid, "stream_name": "match2", "weight": 2.0})
    except Exception as e:
        print(f"[M8 ENGINEER] Warning loading M2 fallback champions: {e}")

    try:
        t2_ids = get_champions(M8_TOP_K_T2, "t2", fallback_leaderboard)
        for mid in t2_ids:
            agents.append({"agent_id": mid, "stream_name": "top2", "weight": 2.0})
    except Exception as e:
        print(f"[M8 ENGINEER] Warning loading T2 fallback champions: {e}")

    return agents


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
                m["stream_type"] = m.get("stream_type", stream_group.split(" - ")[0].lower())
                entries.append(m)
    else:
        raise KeyError(f"Key 'champions' hoặc 'champions_by_stream' không tồn tại trong {leaderboard_path}")

    # Map M8 stream name to Dinh So stream name
    target_stream = "match2" if stream_type == "m2" else "top2"
    filtered_entries = [entry for entry in entries if entry.get("stream_type") == target_stream]

    if not filtered_entries:
        raise ValueError(f"Leaderboard không có champion nào cho stream '{target_stream}'")

    # Lọc: Loại model bị cách ly / shadow trong config/trade_champions.json
    # và chỉ nhận Champion đã qua OOS với net_pnl > 0 (loại zombie)
    disabled_ids = _load_quarantined_model_ids()
    filtered_entries = [
        e for e in filtered_entries
        if not e.get("quarantined")
        and str(e.get("name", "")) not in disabled_ids
        and Path(str(e.get("name", ""))).stem not in disabled_ids
        and e.get("net_pnl", -1) > 0
    ]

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

    if len(top_k) < M8_WARN_CHAMPIONS:
        print(
            f"[M8 ENGINEER] ⚠️ Cảnh báo: Chỉ có {len(top_k)} champions cho stream '{stream_type}' "
            f"(khuyến nghị >= {M8_WARN_CHAMPIONS}). M8 sẽ hoạt động với tập champion thu gọn."
        )

    champion_ids = [entry["name"] for entry in top_k]
    print(f"[M8 ENGINEER] Champions {stream_type.upper()}: {champion_ids}")
    return champion_ids


# ─────────────────────────────────────────────
# 2. Swarm Consensus Matrix Builder (Polars Backend)
# ─────────────────────────────────────────────

def build_swarm_consensus_features(
    probas_dict: Dict[str, np.ndarray],
    weights_dict: Optional[Dict[str, float]] = None,
    stream_map: Optional[Dict[str, str]] = None,
    threshold: float = 0.50
) -> pd.DataFrame:
    """
    Xây dựng bảng đặc trưng thống kê bầy đàn (Swarm Statistics Matrix).
    
    Args:
        probas_dict: {agent_id: np.ndarray shape (N,)}
        weights_dict: {agent_id: float weight (ví dụ: 2^(folds-1))}
        stream_map: {agent_id: stream_name (ví dụ: 'match2', 'top2', 'combo2')}
        threshold: Ngưỡng tính vote count
        
    Returns:
        pd.DataFrame chứa các đặc trưng thống kê bầy đàn.
    """
    if not probas_dict:
        return pd.DataFrame()

    agent_names = list(probas_dict.keys())
    matrix = np.column_stack([probas_dict[k] for k in agent_names])  # (N, K)
    n_samples, n_agents = matrix.shape

    if weights_dict is None:
        weights = np.ones(n_agents, dtype=np.float64)
    else:
        weights = np.array([weights_dict.get(k, 1.0) for k in agent_names], dtype=np.float64)
    
    weight_sum = np.sum(weights)
    if weight_sum == 0:
        weight_sum = 1.0
    normalized_weights = weights / weight_sum

    # 1. Thống kê cơ bản
    mean_proba = np.average(matrix, axis=1, weights=normalized_weights)
    max_proba = np.max(matrix, axis=1)
    min_proba = np.min(matrix, axis=1)
    std_proba = np.std(matrix, axis=1)

    # 2. Shannon Entropy trên phân phối nhị phân của mean_proba
    p_clamped = np.clip(mean_proba, 1e-6, 1.0 - 1e-6)
    entropy = -(p_clamped * np.log2(p_clamped) + (1.0 - p_clamped) * np.log2(1.0 - p_clamped))

    # 3. Tiered Weighted Vote Count
    votes_binary = (matrix > threshold).astype(np.float64)  # (N, K)
    tiered_vote_count = np.dot(votes_binary, weights)  # (N,)

    data = {
        "swarm_mean_proba": mean_proba,
        "swarm_max_proba": max_proba,
        "swarm_min_proba": min_proba,
        "swarm_std_proba": std_proba,
        "swarm_entropy": entropy,
        "swarm_tiered_vote_count": tiered_vote_count,
    }

    # 4. Stream-specific vote counts
    if stream_map:
        unique_streams = sorted(list(set(stream_map.values())))
        stream_agree_flags = []
        for st in unique_streams:
            st_indices = [i for i, name in enumerate(agent_names) if stream_map.get(name) == st]
            if st_indices:
                st_votes = (matrix[:, st_indices] > threshold).sum(axis=1)
                data[f"{st}_vote_count"] = st_votes
                stream_agree_flags.append(st_votes >= 1)

        # Cross-consensus flag: Đồng thuận đa luồng
        if len(stream_agree_flags) >= 2:
            cross_flag = stream_agree_flags[0]
            for flag in stream_agree_flags[1:]:
                cross_flag = cross_flag & flag
            data["cross_consensus_flag"] = cross_flag.astype(int)
        else:
            data["cross_consensus_flag"] = np.zeros(n_samples, dtype=int)
    else:
        data["cross_consensus_flag"] = (tiered_vote_count >= 2.0).astype(int)

    return pd.DataFrame(data)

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

    if not all_m2_probas and not all_t2_probas:
        # BREAK 6 FIX: Không dùng sys.exit(0) vì sẽ crash toàn bộ shard training process
        # Thay bằng return None để caller xử lý gracefully
        print("[SKIP] M8: Không có model M2 hoặc T2 nào được nạp. Bỏ qua M8 Consensus (không crash).")
        return None

    if not all_t2_probas:
        # BREAK 6 FIX: Fallback sang Single-Module Consensus (M2 only) khi không có T2 Champion dương vốn
        # Đây là trường hợp bình thường khi Outer Gate giữ nguyên sau Cloud Train
        print("[WARN] M8: Thiếu T2 Champions. Chạy ở chế độ Single-Module Consensus (M2 only).")
        # Sẽ tiếp tục nhưng t2_matrix sẽ được tạo từ M2 probas để tránh lỗi
        all_t2_probas = [np.zeros(len(all_m2_probas[0]))]  # Placeholder zeros — t2 features sẽ = 0

    if not all_m2_probas:
        # Nếu thiếu M2 nhưng có T2, cũng fallback tương tự
        print("[WARN] M8: Thiếu M2 Champions. Chạy ở chế độ Single-Module Consensus (T2 only).")
        all_m2_probas = [np.zeros(len(all_t2_probas[0]))]  # Placeholder zeros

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

    # SPRINT 50: Tích hợp Tiered Weighted Swarm Features (Entropy, Tiered Vote, Multi-Stream Agreement)
    probas_dict = {}
    stream_map = {}
    weights_dict = {}

    for i, model_id in enumerate(champion_ids_m2):
        if i < len(all_m2_probas):
            agent_key = f"m2_{model_id}"
            probas_dict[agent_key] = all_m2_probas[i]
            stream_map[agent_key] = "match2"
            weights_dict[agent_key] = 2.0

    for i, model_id in enumerate(champion_ids_t2):
        if i < len(all_t2_probas):
            agent_key = f"t2_{model_id}"
            probas_dict[agent_key] = all_t2_probas[i]
            stream_map[agent_key] = "top2"
            weights_dict[agent_key] = 2.0

    swarm_features = build_swarm_consensus_features(
        probas_dict=probas_dict,
        weights_dict=weights_dict,
        stream_map=stream_map,
        threshold=0.50
    )

    if not swarm_features.empty:
        swarm_features.index = df_historical.index
        for col in swarm_features.columns:
            if col not in X.columns:
                X[col] = swarm_features[col]

    # Normalize to fixed consensus schema so M2/T2 presence never alters feature dimensionality
    # (Chuẩn hóa theo schema cột cố định để tránh lệch chiều đặc trưng giữa train và inference)
    X = X.reindex(columns=FIXED_M8_FEATURE_COLUMNS, fill_value=0.0).fillna(0.0)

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
