# M8 Top-K Consensus — Execution Plan Code-Ready
*Dành cho AI Agent thực thi — không tự sáng tác ngoài phạm vi task*
*Version: 1.0 | Module: M8 | Status: Approved for Implementation*

---

## NGUYÊN TẮC THỰC THI

1. **Không tự sáng tác hằng số.** Mọi K, threshold, budget đều định nghĩa trong file này.
2. **Thứ tự file tạo là cứng:** `m8_consensus_engineer.py` → `trainer_m8_consensus.py` → patch `ml_inference_runner.py`.
3. **Không sửa file hiện có** trước khi backup.
4. **Mỗi task có DoD.** Chỉ Allocate `[x]` khi DoD pass hoàn toàn.
5. **Gặp lỗi không rõ → dừng, ghi log, báo cáo.**

---

## HẰNG SỐ HỆ THỐNG (AI Agent dùng chính xác các giá trị này)

```python
# src/config/m8_constants.py  ← TẠO FILE NÀY TRƯỚC KHI LÀM BẤT CỨ TASK NÀO

# Champion selection
M8_TOP_K_M2: int = 5          # Lấy top 5 champions từ luồng M2
M8_TOP_K_T2: int = 5          # Lấy top 5 champions từ luồng T2
M8_MIN_CHAMPIONS: int = 3     # Tối thiểu 3 champions mới được train M8

# Block split
M8_BLOCK_SIZE_DAYS: int = 90  # Mỗi block = 90 ngày
M8_TRAIN_RATIO: float = 0.50  # 50% blocks cho train, 50% cho val
M8_RANDOM_SEED: int = 42

# Combo generation
M8_COMBO_MIN_LEN: int = 2     # Combo ngắn nhất
M8_COMBO_MAX_LEN: int = 4     # Combo dài nhất — KHÔNG tăng nếu không có approval
M8_COMBO_MAX_PER_DAY: int = 10  # Tối đa 10 combo mỗi ngày — chống budget explosion
M8_PROBA_THRESHOLD: float = 0.55  # Chỉ combo số có proba > 0.55

# Quality gate
M8_MIN_AUC: float = 0.52      # AUC tối thiểu để promote
M8_MIN_BETS: int = 50         # Số lệnh tối thiểu để backtest hợp lệ
M8_MAX_DRAWDOWN: float = 0.50 # Drawdown tối đa chấp nhận được

# Paths
M8_MODEL_PATH: str = "cache/models/m8_consensus_latest.pkl"
M8_LEADERBOARD_PATH: str = "cache/holdout_results.json"
M8_DB_TABLE: str = "table_model_signals"
M8_SIGNAL_TAG: str = "[M8 - TOP-K CONSENSUS]"
```

**DoD constants file:**
- [ ] File `src/config/m8_constants.py` tồn tại và import được
- [ ] Test: `python -c "from src.config.m8_constants import M8_TOP_K_M2; print(M8_TOP_K_M2)"` in ra `5`

---

## PRE-FLIGHT CHECKLIST

```python
# scripts/m8_preflight.py
from pathlib import Path
import json

REQUIRED_FILES = [
    "src/trainers/base_stream_trainer.py",
    "src/scripts/ml_inference_runner.py",
    "cache/holdout_results.json",
]

def run_preflight():
    errors = []

    # 1. File tồn tại
    for f in REQUIRED_FILES:
        if not Path(f).exists():
            errors.append(f"FILE NOT FOUND: {f}")

    # 2. holdout_results.json có đúng schema
    holdout_path = Path("cache/holdout_results.json")
    if holdout_path.exists():
        data = json.loads(holdout_path.read_text())
        for stream in ["m2", "t2"]:
            if stream not in data:
                errors.append(f"holdout_results.json thiếu key '{stream}'")
            elif not isinstance(data[stream], list) or len(data[stream]) == 0:
                errors.append(f"holdout_results.json['{stream}'] rỗng hoặc sai format")

    # 3. M8 chưa tồn tại (tránh overwrite)
    if Path("cache/models/m8_consensus_latest.pkl").exists():
        errors.append(
            "m8_consensus_latest.pkl đã tồn tại. "
            "Backup trước: mv cache/models/m8_consensus_latest.pkl "
            "cache/models/m8_consensus_backup.pkl"
        )

    if errors:
        print("[PRE-FLIGHT FAIL]")
        for e in errors:
            print(f"  ✗ {e}")
        raise SystemExit(1)

    print("[PRE-FLIGHT PASS] Sẵn sàng triển khai M8.")

if __name__ == "__main__":
    run_preflight()
```

**DoD pre-flight:**
- [ ] Output: `[PRE-FLIGHT PASS]`
- [ ] Nếu fail → dừng toàn bộ, báo cáo item fail

---

## TASK 1 — Tạo `src/strategy/m8_consensus_engineer.py`

**Tạo file mới. Không sửa file nào khác.**

```python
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
    Đọc holdout_results.json, trả về Top-K model_id theo metric 'auc'.

    Args:
        K: Số lượng champions cần lấy.
        stream_type: "m2" hoặc "t2".
        leaderboard_path: Đường dẫn tới holdout_results.json.

    Returns:
        List[str]: Danh sách model_id, sắp xếp theo AUC giảm dần.

    Raises:
        ValueError: Nếu stream_type không hợp lệ hoặc không đủ K champions.
        FileNotFoundError: Nếu leaderboard_path không tồn tại.
    """
    valid_streams = {"m2", "t2"}
    if stream_type not in valid_streams:
        raise ValueError(f"stream_type phải là một trong {valid_streams}, nhận: {stream_type}")

    path = Path(leaderboard_path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy leaderboard: {leaderboard_path}")

    data = json.loads(path.read_text(encoding="utf-8"))

    if "champions" not in data:
        raise KeyError(f"Key 'champions' không tồn tại trong {leaderboard_path}")

    # Map M8 stream name to Dinh So stream name
    target_stream = "match2" if stream_type == "m2" else "top2"
    entries = [entry for entry in data["champions"] if entry.get("stream_type") == target_stream]

    if not entries:
        raise ValueError(f"Leaderboard không có champion nào cho stream '{target_stream}'")

    # Sort theo net_pnl (hoặc auc tuỳ metrics Leaderboard)
    sorted_entries = sorted(entries, key=lambda x: x.get("net_pnl", 0), reverse=True)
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
    model_loader_fn,          # callable(model_id) -> fitted model với predict_proba
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Tạo Consensus Matrix từ predict_proba của các Champions.

    ANTI-LEAKAGE: Hàm này chỉ gọi predict() — KHÔNG train model.
    Các Champions đã được train trên data riêng, không chồng lên df_historical.

    Args:
        df_historical: DataFrame lịch sử, phải có cột 'date'.
        champion_ids_m2: List model_id của M2 champions.
        champion_ids_t2: List model_id của T2 champions.
        model_loader_fn: Hàm load model từ model_id.

    Returns:
        Tuple[X: pd.DataFrame, y: pd.DataFrame]
        X: Feature matrix (consensus features)
        y: Label matrix (targets)
    """
    if "date" not in df_historical.columns:
        raise ValueError("df_historical phải có cột 'date'")

    required_targets = ["match_2_hits", "is_top_2"]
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
        features = _get_model_features(df_historical, model_id)
        proba = model.predict_proba(features)[:, 1]
        all_m2_probas.append(proba)

    # Collect T2 probas
    for model_id in champion_ids_t2:
        model = model_loader_fn(model_id)
        features = _get_model_features(df_historical, model_id)
        proba = model.predict_proba(features)[:, 1]
        all_t2_probas.append(proba)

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

    y = df_historical[required_targets].copy()

    print(f"[M8 ENGINEER] Consensus matrix: {X.shape}, targets: {y.shape}")
    print(f"[M8 ENGINEER] Positive rate match_2_hits: {y['match_2_hits'].mean():.3f}")
    print(f"[M8 ENGINEER] Positive rate is_top_2:     {y['is_top_2'].mean():.3f}")

    return X, y


def _get_model_features(df: pd.DataFrame, model_id: str) -> pd.DataFrame:
    """
    Helper: Lấy đúng feature columns cho một model cụ thể.
    Đọc từ models/{model_id}/feature_columns.json nếu có.
    Fallback: dùng tất cả cột số.
    """
    feature_meta_path = Path("models") / model_id / "feature_columns.json"
    if feature_meta_path.exists():
        feature_cols = json.loads(feature_meta_path.read_text())
        available = [c for c in feature_cols if c in df.columns]
        return df[available].fillna(0)
    # Fallback: numeric columns
    return df.select_dtypes(include=[np.number]).fillna(0)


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

    Bắt buộc phải có block_id trước khi split để tránh data leakage
    (tránh train và val cùng chứa rows từ một block thời gian liên tục).

    Args:
        df: DataFrame phải có cột 'date'.
        block_size_days: Số ngày mỗi block.

    Returns:
        pd.Series: block_id cho mỗi row.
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
```

**DoD Task 1:**
- [ ] File tạo xong, không có lỗi cú pháp: `python -m py_compile src/strategy/m8_consensus_engineer.py`
- [ ] `get_champions("m2", 5)` trả về list 5 string (test với mock holdout_results.json)
- [ ] `assign_block_ids(df)` trả về Series đúng số block = `ceil(n_days / 90)`
- [ ] `build_consensus_matrix()` trả về X với đúng 9 cột, y với 2 cột
- [ ] Git commit: `feat(m8): create m8_consensus_engineer.py`

---

## TASK 2 — Tạo `src/strategy/trainers/trainer_m8_consensus.py`

```python
# src/strategy/trainers/trainer_m8_consensus.py
"""
M8 Trainer — Multi-Output XGBoost với Block Random Split 50/50.
Kế thừa BaseStreamTrainer để đảm bảo chuẩn MLOps V2.
"""
from __future__ import annotations
import pickle
import json
import numpy as np
import pandas as pd
from pathlib import Path
from sklearn.multioutput import MultiOutputClassifier
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import roc_auc_score
from xgboost import XGBClassifier

from src.trainers.base_stream_trainer import BaseStreamTrainer
from src.strategy.m8_consensus_engineer import (
    get_champions, build_consensus_matrix, assign_block_ids,
)
from src.config.m8_constants import (
    M8_TOP_K_M2, M8_TOP_K_T2,
    M8_BLOCK_SIZE_DAYS, M8_TRAIN_RATIO, M8_RANDOM_SEED,
    M8_MIN_AUC, M8_MIN_BETS, M8_MAX_DRAWDOWN,
    M8_MODEL_PATH,
)


class TrainerM8Consensus(BaseStreamTrainer):

    MODEL_NAME = "m8_consensus"

    def __init__(self):
        super().__init__(model_name=self.MODEL_NAME)

    # ─────────────────────────────────────────
    # STEP 1: Load data & build features
    # ─────────────────────────────────────────

    def prepare_m8_features(
        self,
        df_historical: pd.DataFrame,
        model_loader_fn,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
        """
        Trả về (X, y, block_ids) sẵn sàng cho train.
        block_ids bắt buộc để GroupShuffleSplit không chia nhỏ block.
        """
        champion_ids_m2 = get_champions(K=M8_TOP_K_M2, stream_type="m2")
        champion_ids_t2 = get_champions(K=M8_TOP_K_T2, stream_type="t2")

        X, y = build_consensus_matrix(
            df_historical=df_historical,
            champion_ids_m2=champion_ids_m2,
            champion_ids_t2=champion_ids_t2,
            model_loader_fn=model_loader_fn,
        )

        block_ids = assign_block_ids(df_historical, block_size_days=M8_BLOCK_SIZE_DAYS)
        return X, y, block_ids

    # ─────────────────────────────────────────
    # STEP 2: Block Random Split 50/50
    # ─────────────────────────────────────────

    def split_data(
        self,
        X: pd.DataFrame,
        y: pd.DataFrame,
        block_ids: pd.Series,
    ) -> tuple:
        """
        Dùng GroupShuffleSplit để đảm bảo cả block nằm trọn trong train hoặc val.
        KHÔNG dùng TimeSeriesSplit ở đây — đây là Random Block split.
        """
        gss = GroupShuffleSplit(
            n_splits=1,
            train_size=M8_TRAIN_RATIO,
            random_state=M8_RANDOM_SEED,
        )

        train_idx, val_idx = next(gss.split(X, y, groups=block_ids))

        X_train = X.iloc[train_idx]
        X_val   = X.iloc[val_idx]
        y_train = y.iloc[train_idx]
        y_val   = y.iloc[val_idx]

        # Kiểm tra không overlap
        train_blocks = set(block_ids.iloc[train_idx])
        val_blocks   = set(block_ids.iloc[val_idx])
        overlap = train_blocks & val_blocks
        assert len(overlap) == 0, (
            f"Block overlap detected: {overlap}. "
            "GroupShuffleSplit không hoạt động đúng."
        )

        print(f"[M8 TRAINER] Split: train={len(X_train)} rows ({len(train_blocks)} blocks), "
              f"val={len(X_val)} rows ({len(val_blocks)} blocks)")
        print(f"[M8 TRAINER] Train pos rates: "
              f"match_2={y_train['match_2_hits'].mean():.3f}, "
              f"top_2={y_train['is_top_2'].mean():.3f}")

        return X_train, X_val, y_train, y_val

    # ─────────────────────────────────────────
    # STEP 3: Train Multi-Output XGBoost
    # ─────────────────────────────────────────

    def train(
        self,
        X_train: pd.DataFrame,
        y_train: pd.DataFrame,
        X_val: pd.DataFrame,
        y_val: pd.DataFrame,
    ) -> MultiOutputClassifier:
        """
        Train MultiOutputClassifier với XGBoost base.
        Tính scale_pos_weight riêng cho từng target.
        """
        # scale_pos_weight riêng cho mỗi target
        spw_match2 = (y_train["match_2_hits"] == 0).sum() / max(
            (y_train["match_2_hits"] == 1).sum(), 1
        )
        spw_top2 = (y_train["is_top_2"] == 0).sum() / max(
            (y_train["is_top_2"] == 1).sum(), 1
        )

        # Dùng spw trung bình vì MultiOutputClassifier dùng một base model
        # Nếu cần spw riêng biệt → chạy 2 XGBClassifier độc lập (xem NOTE bên dưới)
        avg_spw = (spw_match2 + spw_top2) / 2
        print(f"[M8 TRAINER] scale_pos_weight: match2={spw_match2:.1f}, "
              f"top2={spw_top2:.1f}, avg={avg_spw:.1f}")

        # NOTE: Nếu spw_match2 và spw_top2 chênh lệch > 5x, nên dùng 2 model riêng.
        # Kiểm tra:
        if abs(spw_match2 - spw_top2) > 5 * min(spw_match2, spw_top2):
            print("[M8 TRAINER] WARNING: scale_pos_weight chênh lệch lớn. "
                  "Cân nhắc tách thành 2 XGBClassifier độc lập.")

        base_xgb = XGBClassifier(
            objective="binary:logistic",
            eval_metric="auc",
            scale_pos_weight=avg_spw,
            n_estimators=300,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            early_stopping_rounds=30,
            random_state=M8_RANDOM_SEED,
            verbosity=0,
        )

        model = MultiOutputClassifier(base_xgb, n_jobs=1)

        # MultiOutputClassifier không hỗ trợ eval_set trực tiếp
        # → Fit không có early stopping (giới hạn n_estimators thay thế)
        model.fit(X_train, y_train)

        return model

    # ─────────────────────────────────────────
    # STEP 4: Evaluate & Quality Gate
    # ─────────────────────────────────────────

    def evaluate(
        self,
        model: MultiOutputClassifier,
        X_val: pd.DataFrame,
        y_val: pd.DataFrame,
    ) -> dict:
        """
        Tính AUC cho từng target trên tập validation.
        """
        all_probas = model.predict_proba(X_val)
        # MultiOutputClassifier.predict_proba trả về list of arrays

        target_names = ["match_2_hits", "is_top_2"]
        metrics = {}

        for i, target in enumerate(target_names):
            proba = all_probas[i][:, 1]
            auc = roc_auc_score(y_val[target], proba)
            metrics[target] = round(auc, 4)
            print(f"[M8 EVAL] AUC {target}: {auc:.4f}")

        metrics["avg_auc"] = round(np.mean(list(metrics.values())), 4)
        return metrics

    def quality_gate(self, metrics: dict) -> bool:
        """
        Trả về True nếu M8 đủ điều kiện promote.
        Dùng avg_auc để đánh giá tổng thể.
        """
        passed = metrics["avg_auc"] >= M8_MIN_AUC
        status = "PASS" if passed else "FAIL"
        print(f"[M8 QUALITY GATE] avg_auc={metrics['avg_auc']:.4f} "
              f">= {M8_MIN_AUC} → {status}")
        return passed

    # ─────────────────────────────────────────
    # STEP 5: Promote model
    # ─────────────────────────────────────────

    def promote_if_qualified(
        self,
        model: MultiOutputClassifier,
        metrics: dict,
    ) -> bool:
        """
        Lưu model vào M8_MODEL_PATH chỉ khi quality gate pass.
        Backup model cũ nếu tồn tại.
        """
        if not self.quality_gate(metrics):
            print("[M8 TRAINER] Model KHÔNG đủ điều kiện. Không promote.")
            return False

        model_path = Path(M8_MODEL_PATH)
        model_path.parent.mkdir(parents=True, exist_ok=True)

        # Backup model cũ
        if model_path.exists():
            backup = model_path.with_suffix(".backup.pkl")
            model_path.rename(backup)
            print(f"[M8 TRAINER] Backed up old model → {backup}")

        # Lưu model mới
        with open(model_path, "wb") as f:
            pickle.dump({"model": model, "metrics": metrics}, f)

        # Lưu metadata
        meta_path = model_path.with_suffix(".meta.json")
        with open(meta_path, "w") as f:
            json.dump(metrics, f, indent=2)

        print(f"[M8 TRAINER] Model promoted → {model_path}")
        print(f"[M8 TRAINER] Metrics: {metrics}")
        return True

    # ─────────────────────────────────────────
    # MAIN: Full pipeline
    # ─────────────────────────────────────────

    # ─────────────────────────────────────────
    # MAIN: Thay thế vòng lặp tự động (Auto-Train)
    # ─────────────────────────────────────────

    def run_infinite_loop(self, loops: int = 1, model_loader_fn=None):
        """
        Override hàm run_infinite_loop của BaseStreamTrainer để chạy Random Block 50/50.
        Có hỗ trợ Checkpointing tương tự Class Cha để không gãy kiến trúc.
        """
        import os, pickle
        from src.strategy.feature_engineer import FeatureEngineer
        
        if model_loader_fn is None:
            raise ValueError("M8 Trainer cần model_loader_fn để load các Top-K Champions")

        checkpoint_path = M8_MODEL_PATH

        if os.path.exists(checkpoint_path):
            print(f"♻️ Đã tìm thấy model cũ tại {checkpoint_path}. Có thể dùng để Inference.")

        if loops <= 0:
            return True

        fe = FeatureEngineer()
        df_full = fe.build_dataset(region_code="MB", use_cache=True)

        for i in range(loops):
            print(f"\n🔄 ===== M8 VÒNG LẶP #{i+1}/{loops} ====")
            X, y, block_ids = self.prepare_m8_features(df_full, model_loader_fn)
            X_train, X_val, y_train, y_val = self.split_data(X, y, block_ids)
            
            # Gán model train được vào self.model
            model = self.train(X_train, y_train, X_val, y_val)
            metrics = self.evaluate(model, X_val, y_val)
            
            promoted = self.promote_if_qualified(model, metrics)
            if promoted:
                print(f"🎉 Vòng lặp {i+1} thành công. M8 Model đã được cập nhật!")
            else:
                print(f"⚠️ Vòng lặp {i+1} không đủ tiêu chuẩn Promote.")
        
        return True
```

**DoD Task 2:**
- [ ] File tạo xong, compile được: `python -m py_compile src/strategy/trainers/trainer_m8_consensus.py`
- [ ] `split_data()` assertion không raise khi chạy với mock data
- [ ] `quality_gate()` trả về `False` khi avg_auc = 0.45
- [ ] `quality_gate()` trả về `True` khi avg_auc = 0.55
- [ ] `promote_if_qualified()` tạo file `.pkl` và `.meta.json`
- [ ] Git commit: `feat(m8): create trainer_m8_consensus.py`

---

## TASK 3 — Tạo `src/strategy/m8_combo_generator.py`

> **QUAN TRỌNG:** Combo generation PHẢI có budget cap. Không giới hạn combo = explosion chi phí.

```python
# src/strategy/m8_combo_generator.py
"""
M8 Dynamic Combo Generator.
Sinh combo từ các số có proba > threshold, giới hạn budget.
"""
from __future__ import annotations
import itertools
from typing import List, Dict, Any
from src.config.m8_constants import (
    M8_COMBO_MIN_LEN, M8_COMBO_MAX_LEN,
    M8_COMBO_MAX_PER_DAY, M8_PROBA_THRESHOLD,
)


def generate_dynamic_combos(
    number_probas: Dict[int, float],
) -> List[Dict[str, Any]]:
    """
    Sinh combo từ các số có proba > M8_PROBA_THRESHOLD.
    Giới hạn tối đa M8_COMBO_MAX_PER_DAY combo mỗi ngày.

    Args:
        number_probas: {số_2_chữ_số: proba}, vd {47: 0.72, 23: 0.61, ...}

    Returns:
        List[dict]: Danh sách combo, mỗi combo gồm:
            - numbers: list số trong combo
            - combo_type: "combo_2", "combo_3", "combo_4"
            - joint_proba: tích xác suất các số (ước tính)
            - expected_pnl_rank: thứ hạng EV (1 = cao nhất)
    """
    if not number_probas:
        return []

    # Lọc số vượt threshold
    valid_numbers = {num: p for num, p in number_probas.items()
                     if p > M8_PROBA_THRESHOLD}

    if len(valid_numbers) < M8_COMBO_MIN_LEN:
        print(f"[M8 COMBO] Không đủ số vượt threshold {M8_PROBA_THRESHOLD}. "
              f"Có {len(valid_numbers)}, cần {M8_COMBO_MIN_LEN}.")
        return []

    candidates = []

    for length in range(M8_COMBO_MIN_LEN, M8_COMBO_MAX_LEN + 1):
        for combo_nums in itertools.combinations(valid_numbers.keys(), length):
            joint_proba = 1.0
            for n in combo_nums:
                joint_proba *= valid_numbers[n]

            candidates.append({
                "numbers": list(combo_nums),
                "combo_type": f"combo_{length}",
                "joint_proba": round(joint_proba, 6),
                "expected_pnl_rank": 0,  # Sẽ được rank bên dưới
            })

    from src.config.payout_config import PAYOUT_CONFIG

    for combo in candidates:
        length = len(combo["numbers"])
        win = PAYOUT_CONFIG.get(f"combo{length}", {}).get("win", 10 * length)
        cost = PAYOUT_CONFIG.get(f"combo{length}", {}).get("cost", 1)
        joint_proba = combo["joint_proba"]
        # Kỳ vọng Toán học (EV)
        combo["ev"] = (joint_proba * win) - ((1 - joint_proba) * cost)

    # Sắp xếp theo Kỳ vọng lợi nhuận (EV) giảm dần
    candidates.sort(key=lambda x: x.get("ev", 0), reverse=True)

    # Gán rank và cắt budget
    for rank, combo in enumerate(candidates, start=1):
        combo["expected_pnl_rank"] = rank

    selected = candidates[:M8_COMBO_MAX_PER_DAY]

    print(f"[M8 COMBO] Generated {len(candidates)} candidates, "
          f"selected top {len(selected)} (budget cap={M8_COMBO_MAX_PER_DAY})")
    for c in selected[:3]:  # Log top 3
        print(f"  {c['combo_type']} {c['numbers']}: joint_proba={c['joint_proba']:.4f}")

    return selected
```

**DoD Task 3:**
- [ ] Compile được
- [ ] Test: input 20 số với proba ngẫu nhiên → output tối đa 10 combo
- [ ] Test: input 1 số → output rỗng (không đủ để combo)
- [ ] Test: tất cả combo trong output có `len(numbers)` từ 2 đến 4
- [ ] Git commit: `feat(m8): create m8_combo_generator.py`

---

## TASK 4 — Patch `src/scripts/ml_inference_runner.py`

**Backup file trước:**
```bash
cp src/scripts/ml_inference_runner.py src/scripts/ml_inference_runner.py.bak_m8
```

**Tìm vị trí chèn:** Tìm comment hoặc block có dạng `# PHASE 4.X` cuối cùng trong file.
Chèn block sau đó:

```python
# ──────────────────────────────────────────────────
# PHASE 4.8: M8 Consensus & Combo Generation
# Chạy sau khi tải xong tất cả stream cơ sở M1-M3.
# ──────────────────────────────────────────────────
import pickle
from pathlib import Path
from src.config.m8_constants import (
    M8_MODEL_PATH, M8_DB_TABLE, M8_SIGNAL_TAG,
)
from src.strategy.m8_combo_generator import generate_dynamic_combos

def run_m8_phase(
    current_consensus_features,   # pd.DataFrame: features của ngày hôm nay
    db_session,                   # SQLAlchemy Session object
    leaderboard_path: str = "cache/holdout_results.json",
) -> list:
    """
    Phase 4.8 — M8 inference và combo generation.
    Trả về list combo đã insert vào DB, hoặc [] nếu M8 không đủ điều kiện.
    """
    import json

    # ── BƯỚC 1: Kiểm tra M8 có trên leaderboard không ──
    m8_model_path = Path(M8_MODEL_PATH)
    if not m8_model_path.exists():
        print(f"[M8 PHASE 4.8] Model không tồn tại tại {M8_MODEL_PATH}. Skip.")
        return []

    # Kiểm tra rank (đơn giản: model file tồn tại và meta.json có avg_auc >= threshold)
    meta_path = m8_model_path.with_suffix(".meta.json")
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        from src.config.m8_constants import M8_MIN_AUC
        if meta.get("avg_auc", 0) < M8_MIN_AUC:
            print(f"[M8 PHASE 4.8] avg_auc={meta.get('avg_auc')} < {M8_MIN_AUC}. "
                  "Capital Allocation = 0. Skip.")
            return []

    # ── BƯỚC 2: Load model và inference ──
    with open(m8_model_path, "rb") as f:
        payload = pickle.load(f)
    m8_model = payload["model"]

    # predict_proba trả về list of arrays (MultiOutputClassifier)
    all_probas = m8_model.predict_proba(current_consensus_features)
    # all_probas[0] = match_2_hits probas, all_probas[1] = is_top_2 probas

    # ── BƯỚC 3: Build number_probas cho combo generator ──
    # Dùng average proba của 2 targets làm signal chính
    import numpy as np
    match2_probas = all_probas[0][:, 1]   # shape: (n_numbers,)
    top2_probas   = all_probas[1][:, 1]   # shape: (n_numbers,)
    avg_probas    = (match2_probas + top2_probas) / 2

    # Map về số thực tế (00-99)
    # ASSUMPTION: current_consensus_features.index = list số (00-99)
    number_probas = {
        int(num): float(prob)
        for num, prob in zip(current_consensus_features.index, avg_probas)
    }

    # ── BƯỚC 4: Dynamic Combo Generation ──
    combos = generate_dynamic_combos(number_probas)

    if not combos:
        print("[M8 PHASE 4.8] Không có combo đủ điều kiện. Skip.")
        return []

    # ── BƯỚC 5: Insert vào DB bằng SQLAlchemy ORM ──
    from datetime import date
    from src.database.models import ModelSignal
    
    today_str = date.today().isoformat()
    inserted = []

    for combo in combos:
        signal = ModelSignal(
            model_name="m8_consensus",
            stream_name=combo["combo_type"],
            number=json.dumps(combo["numbers"]), # Đã chuẩn hoá theo ORM
            proba=combo["joint_proba"],
            date=today_str,                      # Đã chuẩn hoá theo ORM
        )
        # Ghi chú: Nếu hệ thống cần cột 'tag', hãy add cột này vào ModelSignal trong models.py
        
        try:
            db_session.add(signal)
            db_session.commit()
            inserted.append(combo)
        except Exception as e:
            db_session.rollback()
            print(f"[M8 PHASE 4.8] DB insert error: {e}. Bỏ qua combo này.")

    print(f"[M8 PHASE 4.8] Inserted {len(inserted)} combos vào DB.")
    return inserted
```

**Sau khi chèn, tìm dòng gọi các Phase khác và thêm:**
```python
# Thêm vào cuối phần gọi các phase (sau phase cuối cùng hiện có):
m8_results = run_m8_phase(
    current_consensus_features=consensus_features_today,
    db_session=db_session,
)
```

**DoD Task 4:**
- [ ] File backup tồn tại: `ml_inference_runner.py.bak_m8`
- [ ] Block `PHASE 4.8` xuất hiện trong file
- [ ] `run_m8_phase()` không crash khi model không tồn tại (trả về `[]`)
- [ ] SQLAlchemy ORM lưu đúng record ModelSignal
- [ ] Git commit: `feat(m8): add Phase 4.8 M8 inference to ml_inference_runner`

---

## TASK 5 — DB Schema Cập Nhật (Qua SQLAlchemy)

**Kiểm tra `src/database/models.py`:**
Nếu thiếu cột `tag`, **không được** dùng Raw SQL migration. Bắt buộc:
1. Thêm trường `tag = Column(String)` vào class `ModelSignal`.
2. Hệ thống sẽ tự động cập nhật qua `.metadata.create_all()` hoặc Alembic.

**DoD Task 5:**
- [ ] `PRAGMA table_info(table_model_signals)` hiển thị cột `tag` và `numbers`
- [ ] Migration script chạy không có lỗi
- [ ] Test insert: `_insert_signal()` với data mock không throw exception
- [ ] Git commit: `feat(m8): db migration add tag and numbers columns`

---

## TASK 6 — Integration Test

```python
# scripts/m8_integration_test.py
"""
Chạy toàn bộ M8 pipeline với mock data.
Xác nhận không có crash từ đầu đến cuối.
"""
import numpy as np
import pandas as pd
from datetime import date, timedelta
from unittest.mock import MagicMock
import json
from pathlib import Path

def create_mock_holdout_results():
    """Tạo holdout_results.json mock."""
    data = {
        "m2": [
            {"model_id": "m2_match2_001", "auc": 0.61},
            {"model_id": "m2_match2_002", "auc": 0.58},
            {"model_id": "m2_top2_001",   "auc": 0.57},
            {"model_id": "m2_top2_002",   "auc": 0.56},
            {"model_id": "m2_combo2_001", "auc": 0.55},
        ],
        "t2": [
            {"model_id": "t2_match2_001", "auc": 0.62},
            {"model_id": "t2_match2_002", "auc": 0.59},
            {"model_id": "t2_top2_001",   "auc": 0.57},
            {"model_id": "t2_top2_002",   "auc": 0.56},
            {"model_id": "t2_combo2_001", "auc": 0.54},
        ],
    }
    Path("cache").mkdir(exist_ok=True)
    with open("cache/holdout_results.json", "w") as f:
        json.dump(data, f)
    return data


def create_mock_model():
    """Tạo mock model với predict_proba."""
    mock = MagicMock()
    mock.predict_proba.return_value = np.random.rand(100, 2)
    return mock


def create_mock_historical_df(n_days: int = 1000) -> pd.DataFrame:
    """Tạo DataFrame lịch sử mock."""
    base_date = date(2021, 1, 1)
    dates = [base_date + timedelta(days=i) for i in range(n_days)]
    df = pd.DataFrame({
        "date": dates,
        "match_2_hits": np.random.binomial(1, 0.27, n_days),
        "is_top_2": np.random.binomial(1, 0.01, n_days),
        "some_feature": np.random.randn(n_days),
    })
    return df


def run_integration_test():
    print("[M8 INTEGRATION TEST] Starting...")

    # Setup
    create_mock_holdout_results()
    mock_loader = lambda model_id: create_mock_model()
    df = create_mock_historical_df(n_days=1000)

    # Test Engineer
    from src.strategy.m8_consensus_engineer import (
        get_champions, build_consensus_matrix, assign_block_ids
    )
    champs_m2 = get_champions(K=5, stream_type="m2")
    champs_t2 = get_champions(K=5, stream_type="t2")
    X, y, block_ids = None, None, None

    X, y = build_consensus_matrix(df, champs_m2, champs_t2, mock_loader)
    block_ids = assign_block_ids(df)

    assert X.shape[1] == 9, f"X phải có 9 cột, có {X.shape[1]}"
    assert y.shape[1] == 2, f"y phải có 2 cột, có {y.shape[1]}"
    assert len(block_ids) == len(df), "block_ids phải cùng độ dài với df"

    # Test Trainer split
    from src.strategy.trainers.trainer_m8_consensus import TrainerM8Consensus
    trainer = TrainerM8Consensus()
    X_train, X_val, y_train, y_val = trainer.split_data(X, y, block_ids)
    assert len(X_train) + len(X_val) == len(X), "Split không bao phủ toàn bộ data"

    # Test Combo Generator
    from src.strategy.m8_combo_generator import generate_dynamic_combos
    mock_probas = {i: np.random.uniform(0.3, 0.9) for i in range(100)}
    combos = generate_dynamic_combos(mock_probas)
    assert len(combos) <= 10, f"Combo vượt budget cap: {len(combos)}"
    for c in combos:
        assert 2 <= len(c["numbers"]) <= 4, f"Combo length ngoài range: {c}"

    print("[M8 INTEGRATION TEST] ALL PASS ✓")
    return True


if __name__ == "__main__":
    run_integration_test()
```

**DoD Task 6:**
- [ ] Script chạy không exception
- [ ] Output: `[M8 INTEGRATION TEST] ALL PASS ✓`
- [ ] Combo budget cap được enforce (len <= 10)
- [ ] Block split không có overlap
- [ ] Git commit: `test(m8): integration test pass`
- [ ] Git tag: `m8-ready`

---

## THỨ TỰ THỰC THI

```
Pre-flight (m8_preflight.py)
       ↓
Task 0: Tạo src/config/m8_constants.py
       ↓
Task 1: Tạo m8_consensus_engineer.py
       ↓
Task 2: Tạo trainer_m8_consensus.py
       ↓
Task 3: Tạo m8_combo_generator.py
       ↓
Task 4: Patch ml_inference_runner.py (backup trước)
       ↓
Task 5: DB migration
       ↓
Task 6: Integration test → Git tag m8-ready
```

---

## XỬ LÝ LỖI

| Tình huống | Hành động |
|---|---|
| `holdout_results.json` thiếu key `m2`/`t2` | Dừng. Báo schema thực tế. Không tự tạo. |
| Không đủ M8_MIN_CHAMPIONS (3) | Dừng. Báo số champions thực tế. Không hạ ngưỡng. |
| Block overlap assertion fail | Dừng. Báo block nào overlap. Không bỏ qua assert. |
| `predict_proba` trả về shape sai | Báo shape thực tế. Kiểm tra MultiOutputClassifier. |
| DB insert fail | Log lỗi, bỏ qua combo đó, tiếp tục combo khác. |
| Quality gate fail (avg_auc < 0.52) | Không promote. Ghi log. KHÔNG hạ M8_MIN_AUC. |
| `ml_inference_runner.py` không có `PHASE 4.X` | Báo cáo cấu trúc file thực tế. Không tự chèn vị trí ngẫu nhiên. |

---

*Execution plan được tạo bởi Hội đồng chuyên gia AI*
*Module: M8 Top-K Consensus | Version: 1.0 | 2026-06-16*
