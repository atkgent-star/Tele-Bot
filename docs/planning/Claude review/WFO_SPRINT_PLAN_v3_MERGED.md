# Sprint: Walk-Forward Optimization (WFO) — MLOps Refactor
## Version: v3.0 — Merged (WFO_V2 + Data Layer Addendum) (2026-06-30)

> **Mục tiêu:** Loại bỏ Target Leakage, áp dụng WFO tiến hóa toàn diện, đồng thời đảm bảo an toàn bộ nhớ (Float32/Partitioning) và toàn vẹn dữ liệu (Integrity Check/Lineage).
> **Tài liệu gốc:** `WFO_SPRINT_PLAN_v2.md` + `WFO_DATA_LAYER_ADDENDUM.md`. (Đã hợp nhất 100% không cắt xén).

---

## 🔍 ĐIỂM KHÁC BIỆT v3.0 SO VỚI v2.0 & v1.0

| # | Vấn Top | Xử lý trong v3.0 (Merged) |
|---|---|---|
| BUG-1 | `val_end` vượt cutoff ở fold 5 | `val_end = min(computed, cutoff)` |
| BUG-2 | `X_val_dummy` undefined → early stopping vô nghĩa | Inner val = 10% cuối Train block |
| BUG-3 | `target_col` undefined trong scope `run_infinite_loop()` | Thêm default `get_target_col()` |
| BUG-4 | Fold 1 bị skip | `min_train_days=730` (2 năm) + 4 folds thực tế |
| DL-1 | Parquet Cache bị Schema Drift | Thêm `_schema_version.json` registry |
| DL-2 | `_oos_audit.jsonl` bị truncate im lặng | Ghi thêm `AUDIT_HEADER` checksum ở dòng đầu |
| DL-3 | OOM khi load 3.65M dòng Float64 | Ép kiểu Float32 + Pyarrow Partitioning |
| DL-4 | Optuna DB (SQLite) bị BUSY | Chia DB per stream: `optuna_wfo_{stream}.db` |
| DL-5 | `.pkl` mất tương thích version | Lưu kèm `_pkl_meta.json` |
| DL-6 | Không export được tín hiệu cho Quant | Thêm script `export_quant_pack.py` |
| DL-7 | Mất track data của Champion | Lưu `lineage` meta vào `_threshold.json` |

---

## I. THỰC TRẠNG & PAIN POINTS

### Kiến trúc hiện tại (Lỗi)
```
[5 năm data] → random 85% → PurgedTimeSeriesSplit → 1 fold → Train/Val
                                      ↓
[report_mlops_v2_top10.py] → Inference trên TOÀN BỘ 5 năm → ❌ PnL ẢO
```

### Pain Points

| # | Pain Point | File | Dòng | Mức độ |
|---|---|---|---|---|
| P1 | **Target Leakage:** Report chạy inference trên data đã train | `report_mlops_v2_top10.py` | L55-130 | 🔴 CRITICAL |
| P2 | **Random 85%:** bốc ngày rải rác xuyên thời gian | `base_stream_trainer.py` | L294-300 | 🔴 CRITICAL |
| P3 | **Gene cố định:** Hyperparams không tiến hóa theo thời kỳ | `base_stream_trainer.py` | L55-68 | 🟡 HIGH |
| P4 | **Logic split phân tán:** Mỗi trainer tự viết split riêng | `trainer_combo_meta.py`... | — | 🟡 HIGH |
| P5 | **Không có Audit Trail:** Không lưu lịch sử lệnh | `report_mlops_v2_top10.py` | L248+ | 🟠 MEDIUM |
| P6 | **Out-Of-Memory (OOM):** `pd.read_parquet` ngốn RAM do float64 | `feature_engineer.py` | — | 🔴 CRITICAL |

### Ảo giác PnL đã xác nhận
- `MB_m1_top2_win_19674.json` → **+364.440.000 ₫ | WR 21.9% → KHÔNG ĐÁNG TIN**
- `MB_m3_top2_win_19616.json` → **+319.450.000 ₫ | WR 22.0% → KHÔNG ĐÁNG TIN**

---

## II. KIẾN TRÚC MỚI — Expanding Window WFO + Data Layer V2

```
[Full Data 10 năm: 2016-2026] (Parquet Float32 Partitioned)
         ↓
[WFOSplitter — Centralized, Duy nhất trong toàn codebase]
  ├─ Fold 1: Train[2016→2019] → Nested Optuna(50 trials) → Gene₁ → Val[2019-2020] → PnL₁ (OOS)
  ├─ Fold 2: Train[2016→2021] → Nested Optuna(50 trials) → Gene₂ → Val[2021-2022] → PnL₂ (OOS)
  ├─ Fold 3: Train[2016→2022] → Nested Optuna(50 trials) → Gene₃ → Val[2022-2023] → PnL₃ (OOS)
  ├─ Fold 4: Train[2016→2024] → Nested Optuna(50 trials) → Gene₄ → Val[2024-2025] → PnL₄ (OOS)
  └─ Fold 5: Train[2016→2025] → Nested Optuna(50 trials) → Gene₅ → Val[2025-2026] → PnL₅ (OOS)
         ↓
[Ghép PnL₁+PnL₂+PnL₃+PnL₄+PnL₅] → Chuỗi PnL tuyệt đối mù → `_oos_audit.jsonl` (Kèm Checksum Header)
         ↓
[Champion = Gene₅ retrain trên 100% data] → `models_champion/*.json` + `.pkl` (Kèm Meta/Lineage)
         ↓
[report_mlops_v2_top10.py] → CHỈ ĐỌC `_oos_audit.jsonl` (Có parse Header) → Leaderboard
```

**Quy tắc cứng:**
```python
HOLDOUT_GAP_DAYS   = 16    # Cấm 16 ngày cuối khi train bất kỳ fold nào
WFO_N_FOLDS        = 5     # 5 expanding folds
VAL_WINDOW_DAYS    = 365   # Mỗi val window = 1 năm
MIN_TRAIN_DAYS     = 730   # Tối thiểu 2 năm train
OPTUNA_N_TRIALS    = 50    # Số trials mỗi fold
REPORT_MODE        = "READ_ONLY_AUDIT_LOG"   # Report KHÔNG gọi model.predict()
```

---

## III. TASKS CODE-READY ĐÃ MERGE

---

### TASK 1 — `WFOSplitter` (File mới) ⭐ P0

**`src/strategy/wfo_splitter.py`**

```python
# src/strategy/wfo_splitter.py
from dataclasses import dataclass, field
from typing import Iterator, List
import pandas as pd
import numpy as np


@dataclass
class WFOFold:
    fold_id:     int
    train_start: str
    train_end:   str
    val_start:   str
    val_end:     str
    train_idx:   np.ndarray = field(repr=False)
    val_idx:     np.ndarray = field(repr=False)

    @property
    def n_train(self) -> int: return len(self.train_idx)

    @property
    def n_val(self) -> int:   return len(self.val_idx)


class WFOSplitter:
    """
    Expanding Window Walk-Forward Splitter.
    Là nguồn DUY NHẤT của mọi logic Data Split trong hệ thống.
    """
    def __init__(
        self,
        n_folds:         int = 5,
        val_window_days: int = 365,
        gap_days:        int = 16,
        min_train_days:  int = 730,
    ):
        self.n_folds         = n_folds
        self.val_window_days = val_window_days
        self.gap_days        = gap_days
        self.min_train_days  = min_train_days

    def split(self, df: pd.DataFrame) -> Iterator[WFOFold]:
        dates = pd.to_datetime(df['date'].values)
        min_d = dates.min()
        max_d = dates.max()

        # === HOLDOUT GUARD: Cấm tuyệt đối 16 ngày cuối ===
        cutoff = max_d - pd.Timedelta(days=self.gap_days)

        total_days = (cutoff - min_d).days
        step       = total_days // self.n_folds
        fold_count = 0

        for i in range(self.n_folds):
            # ✅ FIX BUG-1: Clamp val_end về cutoff
            val_end_raw = min_d + pd.Timedelta(days=step * (i + 1))
            val_end     = min(val_end_raw, cutoff)
            val_start   = val_end - pd.Timedelta(days=self.val_window_days)
            train_end   = val_start - pd.Timedelta(days=self.gap_days)

            train_days = (train_end - min_d).days

            # ✅ FIX BUG-4: min_train_days=730
            if train_days < self.min_train_days:
                continue
            if val_start >= val_end:
                continue

            train_idx = np.where((dates >= min_d)    & (dates < train_end))[0]
            val_idx   = np.where((dates >= val_start) & (dates <= val_end))[0]

            if len(train_idx) < 100 or len(val_idx) < 30:
                continue

            fold_count += 1
            yield WFOFold(
                fold_id     = fold_count,
                train_start = str(min_d.date()),
                train_end   = str(train_end.date()),
                val_start   = str(val_start.date()),
                val_end     = str(val_end.date()),
                train_idx   = train_idx,
                val_idx     = val_idx,
            )

    def validate_no_leakage(self, folds: List[WFOFold], df: pd.DataFrame) -> bool:
        """Assertion: Không có ngày nào xuất hiện trong cả train_idx và val_idx."""
        dates = pd.to_datetime(df['date'].values)
        for fold in folds:
            train_dates = set(dates[fold.train_idx].astype(str))
            val_dates   = set(dates[fold.val_idx].astype(str))
            overlap     = train_dates & val_dates
            if overlap:
                raise AssertionError(
                    f"DATA LEAKAGE at fold {fold.fold_id}: {len(overlap)} dates overlap! "
                    f"Sample: {list(overlap)[:3]}"
                )
        return True
```

**Acceptance Criteria:**
- [ ] `list(splitter.split(df))` yield đúng các fold với `min_train_days=730`
- [ ] `val_idx[-1]` của fold cuối: date ≤ `max_date - 16 days`
- [ ] `splitter.validate_no_leakage(folds, df)` không raise

---

### TASK 2 — Data Layer: `feature_engineer.py` ⭐ P0

Bổ sung Schema Registry (DL-1), Partitioning & Float32 Cast (DL-3). 

**`src/strategy/feature_engineer.py`**
```python
import hashlib, json, os
import pandas as pd

SCHEMA_VERSION_FILE = "cache/_schema_version.json"

def _get_schema_hash(df: pd.DataFrame) -> str:
    """Hash schema để phát hiện thay đổi column/dtype."""
    schema_str = "|".join(f"{c}:{df[c].dtype}" for c in sorted(df.columns))
    return hashlib.md5(schema_str.encode()).hexdigest()[:8]

def _validate_cache_schema(cache_path: str, current_df: pd.DataFrame) -> bool:
    if not os.path.exists(SCHEMA_VERSION_FILE): return False
    with open(SCHEMA_VERSION_FILE) as f: registry = json.load(f)
    cache_key = os.path.basename(cache_path)
    return registry.get(cache_key, {}).get("hash") == _get_schema_hash(current_df)

def _register_cache_schema(cache_path: str, df: pd.DataFrame):
    registry = {}
    if os.path.exists(SCHEMA_VERSION_FILE):
        with open(SCHEMA_VERSION_FILE) as f: registry = json.load(f)
    registry[os.path.basename(cache_path)] = {
        "hash": _get_schema_hash(df),
        "n_cols": len(df.columns),
        "updated_at": str(pd.Timestamp.now())
    }
    with open(SCHEMA_VERSION_FILE, "w") as f: json.dump(registry, f, indent=2)

def _save_partitioned_parquet(df: pd.DataFrame, base_dir: str):
    """
    DL-3: Ghi Parquet partitioned theo year và cast Float32 để tối ưu RAM.
    """
    df = df.copy()
    
    # CAST FLOAT32
    float_cols = [c for c in df.columns if c not in {"date", "number_3d", "center", "last2", "is_top3", "match3_hits", "year"}]
    df[float_cols] = df[float_cols].astype("float32")
    
    # ADD PARTITION COLUMN
    df["year"] = pd.to_datetime(df["date"]).dt.year.astype("int16")
    
    df.to_parquet(
        base_dir,
        partition_cols=["year"],
        engine="pyarrow",
        index=False,
        compression="snappy",
        existing_data_behavior="overwrite_or_ignore",
    )
```

---

### TASK 3 — Train Loop: `BaseStreamTrainer.run_infinite_loop()` ⭐ P0

**`src/strategy/trainers/base_stream_trainer.py`**

**XÓA** (L294-L350): `rng.choice(n_total_days, 0.85)` và `PurgedTimeSeriesSplit`.

**THÊM CÁC METHOD HOOKS VÀO CLASS:**

```python
def get_target_col(self) -> str:
    """Fallback mặc định nếu subclass không định nghĩa."""
    return f"target_{self.stream_name}"

def get_payout_config(self) -> dict:
    """Inject payout từ config."""
    import json, os
    config_path = "payout_config.json"
    cfg = json.load(open(config_path)) if os.path.exists(config_path) else {}
    stream = self.stream_name
    return {
        "cost":    cfg.get(f"{stream}_cost",    cfg.get("default_cost",    1)),
        "payout":  cfg.get(f"{stream}_payout",  cfg.get("default_payout",  9.8)),
    }

def predict_proba_safe(self, X) -> np.ndarray:
    """Unified predict interface cho cả Classifier và Regressor."""
    import xgboost as xgb
    if isinstance(self.model, xgb.XGBClassifier):
        return self.model.predict_proba(X)[:, 1]
    raw = self.model.predict(X)
    mn, mx = raw.min(), raw.max()
    return (raw - mn) / (mx - mn) if mx > mn else raw

from typing import final
@final
def _get_wfo_splits(self, df):
    """SEALED — Không override. Nguồn duy nhất chia data."""
    from src.strategy.wfo_splitter import WFOSplitter
    return WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730).split(df)
```

**THAY THẾ `run_infinite_loop()` VÀ `_inner_cv()`:**

```python
def _inner_cv(
    self, df_train: pd.DataFrame, target_col: str, params: dict,
    cost: float, win_payout: float, n_inner: int = 3
) -> list:
    """Inner CV cho Optuna objective."""
    from sklearn.model_selection import TimeSeriesSplit
    import xgboost as xgb

    tss  = TimeSeriesSplit(n_splits=n_inner)
    X, y = self.prepare_data(df_train, target_col)
    pnls = []

    for tr_idx, val_idx in tss.split(X):
        X_tr, y_tr = X.iloc[tr_idx], y.iloc[tr_idx]
        X_v,  y_v  = X.iloc[val_idx], y.iloc[val_idx]

        # Thay vì self.get_hyperparams(), dùng logic an toàn:
        tmp_params = {"verbosity": 0, "random_state": 42}
        if hasattr(self, 'get_hyperparams'):
            tmp_params.update(self.get_hyperparams())
        tmp_params.update({
            "max_depth":        params.get("max_depth", 3),
            "learning_rate":    params.get("lr", 0.05),
            "subsample":        params.get("sub", 0.8),
            "colsample_bytree": params.get("col", 0.8),
            "reg_lambda":       params.get("lambda", 1.0),
        })

        if hasattr(self, 'model') and isinstance(self.model, xgb.XGBClassifier):
            tmp = xgb.XGBClassifier(**tmp_params)
        else:
            tmp = xgb.XGBRegressor(**tmp_params)

        tmp.fit(X_tr, y_tr, eval_set=[(X_v, y_v)], verbose=False)

        preds = tmp.predict_proba(X_v)[:, 1] if hasattr(tmp, 'predict_proba') else tmp.predict(X_v)
        thr_pct = params.get("threshold_pct", 85)
        threshold = float(np.percentile(preds, thr_pct))

        fold_pnl = 0
        for i, pred in enumerate(preds):
            if pred > threshold:
                hit = int(y_v.iloc[i]) > 0
                fold_pnl += (win_payout - cost) if hit else -cost
        pnls.append(fold_pnl)

    return pnls

def run_infinite_loop(self, loops: int = 1):
    from src.strategy.wfo_splitter import WFOSplitter
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    target_col  = self.get_target_col()
    payout_cfg  = self.get_payout_config()
    cost        = payout_cfg["cost"]
    win_payout  = payout_cfg["payout"]

    df_full  = self._get_dataframe() # Phải là df đã có Float32 cast
    splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730)
    folds    = list(splitter.split(df_full))
    splitter.validate_no_leakage(folds, df_full)

    oos_log   = []
    best_gene = None

    for fold in folds:
        logger.info(f"[WFO] Fold {fold.fold_id}/{len(folds)}: Train {fold.train_start}→{fold.train_end} | Val {fold.val_start}→{fold.val_end}")

        df_train = df_full.iloc[fold.train_idx].reset_index(drop=True)
        df_val   = df_full.iloc[fold.val_idx].reset_index(drop=True)

        n_inner_val = max(30, len(df_train) // 10)
        df_inner_train = df_train.iloc[:-n_inner_val]
        df_inner_val   = df_train.iloc[-n_inner_val:]
        X_inner_tr, y_inner_tr = self.prepare_data(df_inner_train, target_col)
        X_inner_val, y_inner_val = self.prepare_data(df_inner_val,   target_col)

        def optuna_objective(trial):
            params = {
                "max_depth":        trial.suggest_int("max_depth", 2, 6),
                "learning_rate":    trial.suggest_float("lr", 0.01, 0.15, log=True),
                "subsample":        trial.suggest_float("sub", 0.6, 1.0),
                "colsample_bytree": trial.suggest_float("col", 0.6, 1.0),
                "reg_lambda":       trial.suggest_float("lambda", 0.5, 5.0),
                "threshold_pct":    trial.suggest_int("thr_pct", 75, 97),
            }
            inner_pnls = self._inner_cv(df_inner_train, target_col, params, cost, win_payout, n_inner=3)
            return float(np.mean(inner_pnls))

        # DL-4: Tách DB cho Optuna để tránh SQLite BUSY
        db_path = f"sqlite:///models/optuna_wfo_{self.stream_name}.db"
        study = optuna.create_study(
            direction="maximize",
            study_name=f"wfo_{self.stream_name}_fold{fold.fold_id}",
            storage=db_path,
            load_if_exists=True,
        )
        study.optimize(optuna_objective, n_trials=50, n_jobs=1, show_progress_bar=False)
        best_gene = study.best_params

        # TRAIN
        X_tr, y_tr = self.prepare_data(df_train, target_col)
        if hasattr(self, '_apply_gene'): self._apply_gene(best_gene)
        self.train(X_tr, y_tr, X_inner_val, y_inner_val, loop_id=fold.fold_id)

        # VAL OOS
        X_val, y_val_raw = self.prepare_data(df_val, target_col)
        val_preds = self.predict_proba_safe(X_val)
        threshold = float(np.percentile(val_preds, best_gene["threshold_pct"]))

        for row_i, df_row in df_val.iterrows():
            pred      = float(val_preds[row_i])
            allocated = pred > threshold
            hit       = int(y_val_raw.iloc[row_i]) > 0
            pnl       = (win_payout - cost) if (allocated and hit) else (-cost if allocated else 0)
            oos_log.append({
                "date":         str(df_row.get("date", "")),
                "number":       str(df_row.get("number", df_row.get("number_3d", ""))),
                "fold_id":      fold.fold_id,
                "proba":        round(pred, 6),
                "threshold":    round(threshold, 6),
                "allocated":    allocated,
                "hit":          hit,
                "pnl":          int(pnl),
                "train_period": f"{fold.train_start}→{fold.train_end}",
            })

    # CHAMPION RETRAIN
    if best_gene and oos_log:
        total_oos_pnl = sum(t["pnl"] for t in oos_log)
        min_pnl = self.get_min_pnl_to_promote() if hasattr(self, 'get_min_pnl_to_promote') else -999999999
        if total_oos_pnl >= min_pnl:
            X_full, y_full = self.prepare_data(df_full, target_col)
            n_ev = max(30, len(X_full) // 10)
            if hasattr(self, '_apply_gene'): self._apply_gene(best_gene)
            self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev], X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
            self._save_champion_with_audit(total_oos_pnl, oos_log, best_gene, df_full, len(folds))
```

---

### TASK 4 — Model Artifacts: `_save_champion_with_audit()` ⭐ P0

Bao gồm Header Checksum (DL-2), Lineage Metadata (DL-7) và PKL Versioning (DL-5).

```python
def _save_champion_with_audit(self, oos_pnl: float, oos_log: list, gene: dict, df_full: pd.DataFrame, n_folds: int):
    import json, glob, os, pickle
    import xgboost as xgb
    import sklearn

    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache/models", exist_ok=True)

    prefix = f"MB_{self.module_name}_{self.stream_name}"
    base   = f"models_champion/{prefix}_win_{int(oos_pnl)}"

    # Bảo vệ file meta
    for f in glob.glob(f"models_champion/{prefix}_win_*.json"):
        if not f.endswith("_threshold.json") and "_oos_audit" not in f:
            os.remove(f)

    # 1. Champion weights
    self.model.get_booster().save_model(f"{base}.json")

    # 2. DL-7: Threshold + Lineage Meta
    with open(f"{base}_threshold.json", "w") as f:
        json.dump({
            "threshold_pct":   gene.get("threshold_pct", 85),
            "best_gene":       gene,
            "oos_pnl":         int(oos_pnl),
            "n_trades":        len([t for t in oos_log if t.get("allocated")]),
            "win_rate":        round(len([t for t in oos_log if t.get("hit") and t.get("allocated")]) /
                                     max(len([t for t in oos_log if t.get("allocated")]), 1) * 100, 2),
            "wfo_certified":   True,
            "lineage": {
                "n_training_rows":  len(df_full),
                "train_date_range": f"{df_full['date'].min()} → {df_full['date'].max()}",
                "n_folds":          n_folds,
                "xgb_version":      xgb.__version__,
                "trained_at":       str(pd.Timestamp.now())
            }
        }, f, indent=2)

    # 3. DL-2: OOS Audit log + Header Checksum
    allocated_trades = [t for t in oos_log if t.get("allocated")]
    with open(f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
        header = {
            "_type":              "AUDIT_HEADER",
            "schema_version":     "v2.0",
            "n_rows_expected":    len(oos_log),
            "n_bets_expected":    len(allocated_trades),
            "total_pnl_expected": int(oos_pnl),
            "stream":             self.stream_name,
            "created_at":         str(pd.Timestamp.now()),
        }
        f.write(json.dumps(header, ensure_ascii=False) + "\n")
        for trade in oos_log:
            f.write(json.dumps(trade, ensure_ascii=False) + "\n")

    # 4. DL-5: PKL Checkpoint + Version Meta
    pkl_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"
    with open(pkl_path, "wb") as f:
        pickle.dump(self.model, f)
    with open(pkl_path.replace(".pkl", "_pkl_meta.json"), "w") as f:
        json.dump({
            "xgb_version":     xgb.__version__,
            "sklearn_version": sklearn.__version__,
            "stream":          self.stream_name,
            "module":          self.module_name,
            "created_at":      str(pd.Timestamp.now()),
        }, f, indent=2)
```

---

### TASK 5 — "Dumb Reporter": `report_mlops_v2_top10.py` ⭐ P0

Refactor reporter để CHỈ ĐỌC log và validate Checksum Header (DL-2).

```python
import json, os, glob
import numpy as np

def read_oos_audit(champion_json_path: str) -> dict:
    """CHỈ ĐỌC _oos_audit.jsonl. TUYỆT ĐỐI KHÔNG gọi model.predict()."""
    audit_path = champion_json_path.replace(".json", "_oos_audit.jsonl")

    if not os.path.exists(audit_path):
        return {"error": "Legacy champion", "wfo_certified": False, "net_pnl": 0}

    header = None
    trades = []
    with open(audit_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line: continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return {"error": f"CORRUPT: Line {i+1} không parse được.", "wfo_certified": False}

            if record.get("_type") == "AUDIT_HEADER": header = record
            else: trades.append(record)

    # Validate integrity
    if header:
        n_expected  = header.get("n_rows_expected", 0)
        pnl_expected = header.get("total_pnl_expected", 0)
        n_actual    = len(trades)
        pnl_actual  = sum(t.get("pnl", 0) for t in trades)

        if n_actual != n_expected:
            return {"error": f"INTEGRITY FAIL: Expected {n_expected} rows, got {n_actual}.", "wfo_certified": False}
        if abs(pnl_actual - pnl_expected) > 1:
            return {"error": f"INTEGRITY FAIL: PnL mismatch {pnl_actual} ≠ {pnl_expected}.", "wfo_certified": False}

    allocated = [t for t in trades if t.get("allocated")]
    wins      = [t for t in allocated if t.get("hit")]

    daily = {}
    for t in trades:
        daily[t["date"]] = daily.get(t["date"], 0) + t.get("pnl", 0)
    dates_sorted = sorted(daily)
    pnl_values   = [daily[d] for d in dates_sorted]

    # Drawdown tính đúng với cum_with_zero
    cum = np.cumsum(pnl_values)
    cum_with_zero = np.concatenate([[0], cum])
    max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())

    pnl_arr = np.array(pnl_values)
    sharpe  = float(pnl_arr.mean() / pnl_arr.std() * np.sqrt(250)) if pnl_arr.std() > 0 else 0.0

    return {
        "net_pnl":            sum(t.get("pnl", 0) for t in trades),
        "n_bets":             len(allocated),
        "n_wins":             len(wins),
        "win_rate":           round(len(wins) / max(len(allocated), 1) * 100, 2),
        "max_drawdown_vnd":   max_dd,
        "sharpe_ratio":       round(sharpe, 3),
        "n_folds":            len(set(t.get("fold_id", 0) for t in trades)),
        "wfo_certified":      True,
        "daily_pnl_series":   [{"date": d, "pnl": daily[d]} for d in dates_sorted],
    }

def build_leaderboard() -> list:
    champions = []
    for path in glob.glob("models_champion/MB_*_win_*.json"):
        if "_threshold" in path or "_oos_audit" in path: continue
        stats = read_oos_audit(path)
        stats["champion_path"] = path
        stats["name"] = os.path.basename(path).replace(".json", "")
        champions.append(stats)
    return sorted(champions, key=lambda x: (x.get("wfo_certified", False), x.get("net_pnl", 0)), reverse=True)
```

---

### TASK 6 — Unit Tests cho WFOSplitter ⭐ P1

**`tests/test_wfo_splitter.py`**
Tạo file test với `pytest` để chặn mọi sai lầm tương lai về Data Split. (Tham chiếu theo Spec V2 L619-L723).

---

### TASK 7 — Cleanup Trainer Con 🟡 P1

| File | Action | Ghi chú |
|---|---|---|
| `trainer_combo_meta.py` | Xóa `rng.choice(0.85)` + `PurgedTimeSeriesSplit` | Kế thừa `BaseStreamTrainer.run_infinite_loop()` |
| `trainer_m8_consensus.py`| Xóa `GroupShuffleSplit` random | Kế thừa `BaseStreamTrainer.run_infinite_loop()` |
| `trainer_vip_ensemble_v2.py`| Port sang `WFOSplitter` | Nguồn duy nhất split data |

---

### TASK 8 — M4 Migration Plan 🟡 P1

**`src/scripts/train_m4_meta.py`**
Thêm Compatibility layer để M4 đọc tín hiệu từ file OOS audit log JSONL (đảm bảo signal sạch không bias) thay vì chạy predict() từ XGBoost Champion cũ.

---

### TASK 9 — Unified Quant Signal Export (DL-6) 🟡 P2

Tạo script `src/scripts/export_quant_pack.py` thực hiện gom toàn bộ OOS Audit JSONL của các models champion + Live Signals từ DB ModelSignal xuất ra định dạng `exports/signals_unified/stream=.../year=...` chuẩn Data Warehouse cho Quant Team.

---

### TASK 10 — Frontend Leaderboard Badge 🟠 P2

**`src/frontend_app/src/components/Leaderboard.jsx`**
Cập nhật Frontend Dashboard hiển thị `Badge` ✅ **WFO Certified** hoặc ⚠️ **Legacy**, cùng số Kiếp (n_folds) đã OOS Audit và chỉ số Sharpe.

---

## ✅ DEFINITION OF DONE (DOD) TỔNG HỢP

- [ ] `cache/_schema_version.json` tồn tại và có hash cập nhật cho feature files.
- [ ] Feature files lưu theo format partition và Float32 (tiết kiệm 50% RAM).
- [ ] Logic lấy mẫu random `rng.choice()` đã tuyệt chủng hoàn toàn khỏi Trainer.
- [ ] Tồn tại nhiều file SQLite DB Optuna (`optuna_wfo_match2.db`, v.v..).
- [ ] Champion files mới có đầy đủ 4 artifact: `.json`, `.pkl` (và meta), `_threshold.json` (Lineage Meta), và `_oos_audit.jsonl` (Header Checksum).
- [ ] `report_mlops_v2_top10.py` không load thư viện ML (`xgboost`/`sklearn`) hay XGBoost model vào RAM, loại bỏ hàm `.predict()`.
- [ ] Unit Test cho `WFOSplitter` pass 100%.
- [ ] Leaderboard hiển thị WFO Certified và không bị crash với Champion legacy.
