# Sprint: Walk-Forward Optimization (WFO) — MLOps Refactor
## Version: v2.5 — Hội Đồng Kỹ Thuật Review & Hợp Nhất Data Layer (2026-06-30)

> **Mục tiêu:** Loại bỏ Target Leakage, áp dụng WFO tiến hóa toàn diện, chống OOM RAM, và đảm bảo Data Integrity tuyệt đối.
> **Tài liệu gốc:** Sprint WFO v2.0 + WFO DATA LAYER ADDENDUM (Đã được hợp nhất hoàn toàn, không cắt bớt chi tiết).

---

## 🔍 ĐIỂM KHÁC BIỆT v2.5 SO VỚI v1.0 & v2.0

| # | Vấn Top trong phiên bản cũ | Xử lý trong v2.5 (Hợp nhất) |
|---|---|---|
| BUG-1 | `val_end` vượt cutoff ở fold 5 — 16 ngày bị cấm bị rò rỉ vào val | `val_end = min(computed, cutoff)` |
| BUG-2 | `X_val_dummy` undefined → early stopping vô nghĩa | Inner val = 10% cuối Train block |
| BUG-3 | `target_col` undefined trong scope `run_infinite_loop()` | `target_col = self.get_target_col()` trước loop |
| BUG-4 | Fold 1 bị skip → chỉ có 4/5 fold, miss 3 năm 2016-2018 | `min_train_days=730` (2 năm) + 4 folds thực tế |
| DL-1 | 🔴 Cache Schema Drift không detect được gây crash lúc predict | Hash Registry `_schema_version.json` |
| DL-2 | 🔴 `_oos_audit.jsonl` bị truncate im lặng làm sai PnL | Ghi `AUDIT_HEADER` checksum để validate |
| DL-3 | 🔴 OOM Memory khi nạp toàn bộ lịch sử dạng float64 | Cast float32 + Pyarrow Partitioning theo `year` |
| DL-4 | 🟠 DB Optuna `optuna_wfo.db` dùng chung bị khóa SQLite_BUSY | Tách riêng: `optuna_wfo_{stream}.db` |
| DL-5 | 🟠 .pkl báo lỗi khi version XGBoost/Sklearn thay đổi | Metadata chống drift: `_pkl_meta.json` |
| DL-6 | 🟡 Khó export tín hiệu cho Quant Research phân tích | Script `export_quant_pack.py` |
| DL-7 | 🟡 Mất nguồn gốc file data train của champion | Lineage block trong `_threshold.json` |

---

## I. THỰC TRẠNG & PAIN POINTS (Xác Nhận)

### Kiến trúc hiện tại (Lỗi rò rỉ Data)
```
[5 năm data] → random 85% → PurgedTimeSeriesSplit → 1 fold → Train/Val
                                      ↓
[report_mlops_v2_top10.py] → Inference trên TOÀN BỘ 5 năm → ❌ PnL ẢO
```

### Pain Points

| # | Pain Point | File | Dòng | Mức độ |
|---|---|---|---|---|
| P1 | **Target Leakage:** Report chạy inference trên data đã train | `report_mlops_v2_top10.py` | L55-L130 | 🔴 CRITICAL |
| P2 | **Random 85%:** bốc ngày rải rác xuyên thời gian | `base_stream_trainer.py` | L294-L300 | 🔴 CRITICAL |
| P3 | **Gene cố định:** Hyperparams không tiến hóa theo thời kỳ | `base_stream_trainer.py` | L55-L68 | 🟡 HIGH |
| P4 | **Logic split phân tán:** Mỗi trainer tự viết split riêng | `trainer_combo_meta.py`... | — | 🟡 HIGH |
| P5 | **Không có Audit Trail:** Không lưu lịch sử lệnh | `report_mlops_v2_top10.py` | L248+ | 🟠 MEDIUM |

### Ảo giác PnL đã xác nhận
- `MB_m1_top2_win_19674.json` → **+364.440.000 ₫ | WR 21.9% → KHÔNG ĐÁNG TIN**
- `MB_m3_top2_win_19616.json` → **+319.450.000 ₫ | WR 22.0% → KHÔNG ĐÁNG TIN**

---

## II. KIẾN TRÚC MỚI — Expanding Window WFO + Data Layer V2

```
[Full Data 10 năm: 2016-2026] (Parquet float32, partitioned by year)
         ↓
[WFOSplitter — Centralized, Duy nhất trong toàn codebase]
  ├─ Fold 1: Train[2016→2019] → Nested Optuna(50 trials) → Gene₁ → Val[2019-2020] → PnL₁ (OOS)
  ├─ Fold 2: Train[2016→2021] → Nested Optuna(50 trials) → Gene₂ → Val[2021-2022] → PnL₂ (OOS)
  ├─ Fold 3: Train[2016→2022] → Nested Optuna(50 trials) → Gene₃ → Val[2022-2023] → PnL₃ (OOS)
  ├─ Fold 4: Train[2016→2024] → Nested Optuna(50 trials) → Gene₄ → Val[2024-2025] → PnL₄ (OOS)
  └─ Fold 5: Train[2016→2025] → Nested Optuna(50 trials) → Gene₅ → Val[2025-2026] → PnL₅ (OOS)
         ↓
[Ghép PnL₁+PnL₂+PnL₃+PnL₄+PnL₅] → Chuỗi PnL tuyệt đối mù → `_oos_audit.jsonl` (Có Header Checksum)
         ↓
[Champion = Gene₅ retrain trên 100% data] → `models_champion/*.json` + `.pkl` (Kèm Meta/Lineage)
         ↓
[report_mlops_v2_top10.py] → CHỈ ĐỌC `_oos_audit.jsonl` → Leaderboard (KHÔNG chạy ML)
```

**Quy tắc cứng:**
```python
HOLDOUT_GAP_DAYS   = 16    # Cấm 16 ngày cuối khi train bất kỳ fold nào
WFO_N_FOLDS        = 5     # 5 expanding folds
VAL_WINDOW_DAYS    = 365   # Mỗi val window = 1 năm
MIN_TRAIN_DAYS     = 730   # Tối thiểu 2 năm train (thay vì 3 năm — fix BUG-4)
OPTUNA_N_TRIALS    = 50    # Số trials mỗi fold
REPORT_MODE        = "READ_ONLY_AUDIT_LOG"   # Report KHÔNG gọi model.predict()
```

---

## III. TASKS CODE-READY ĐÃ HỢP NHẤT (V2 + ADDENDUM)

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

    Quy tắc:
    - Train window: expanding (bắt đầu từ ngày đầu tiên)
    - Val window:   cố định 1 năm, KHÔNG overlap giữa các fold
    - Purge gap:    16 ngày giữa train_end và val_start (chống leakage)
    - Holdout gap:  16 ngày cuối dataset TUYỆT ĐỐI không được đụng vào
    """
    def __init__(
        self,
        n_folds:         int = 5,
        val_window_days: int = 365,
        gap_days:        int = 16,
        min_train_days:  int = 730,   # 2 năm tối thiểu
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
            # ✅ FIX BUG-1: Clamp val_end về cutoff để không bao giờ vượt quá
            val_end_raw = min_d + pd.Timedelta(days=step * (i + 1))
            val_end     = min(val_end_raw, cutoff)
            val_start   = val_end - pd.Timedelta(days=self.val_window_days)
            train_end   = val_start - pd.Timedelta(days=self.gap_days)

            train_days = (train_end - min_d).days

            # ✅ FIX BUG-4: min_train_days=730 thay vì 1095 để không skip fold 1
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
        """
        Assertion: Không có ngày nào xuất hiện trong cả train_idx và val_idx.
        Gọi sau khi generate folds để tự kiểm tra.
        """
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
- [ ] `list(splitter.split(df))` yield đúng 5 fold với `min_train_days=730`
- [ ] `val_idx[-1]` của fold 5: date ≤ `max_date - 16 days`
- [ ] `splitter.validate_no_leakage(folds, df)` không raise
- [ ] Fold N: `train_end` > Fold N-1: `train_end` (expanding)
- [ ] Không overlap giữa `val_end[N]` và `val_start[N+1]`

---

### TASK 1.5 — Data Layer: `feature_engineer.py` ⭐ P0 (ADDENDUM)

Thêm chống Schema Drift và OOM bằng Float32 Cast & Partitioning.

```python
import hashlib, json, os

SCHEMA_VERSION_FILE = "cache/_schema_version.json"

def _get_schema_hash(df: pd.DataFrame) -> str:
    """Hash của schema = tên cột + dtype + thứ tự."""
    schema_str = "|".join(f"{c}:{df[c].dtype}" for c in sorted(df.columns))
    return hashlib.md5(schema_str.encode()).hexdigest()[:8]

def _validate_cache_schema(cache_path: str, current_df: pd.DataFrame) -> bool:
    """So sánh schema cache với dataframe hiện tại."""
    current_hash = _get_schema_hash(current_df)
    if not os.path.exists(SCHEMA_VERSION_FILE):
        return False
    with open(SCHEMA_VERSION_FILE) as f:
        registry = json.load(f)
    cache_key = os.path.basename(cache_path)
    return registry.get(cache_key, {}).get("hash") == current_hash

def _register_cache_schema(cache_path: str, df: pd.DataFrame):
    """Ghi schema mới vào registry sau khi build."""
    registry = {}
    if os.path.exists(SCHEMA_VERSION_FILE):
        with open(SCHEMA_VERSION_FILE) as f:
            registry = json.load(f)
    registry[os.path.basename(cache_path)] = {
        "hash": _get_schema_hash(df),
        "n_cols": len(df.columns),
        "updated_at": str(pd.Timestamp.now()),
    }
    with open(SCHEMA_VERSION_FILE, "w") as f:
        json.dump(registry, f, indent=2)

def _save_partitioned_parquet(df: pd.DataFrame, base_dir: str):
    """Ghi dữ liệu dưới dạng Parquet partitions với Float32 (Tiết kiệm 50% RAM)."""
    df = df.copy()
    df["year"] = pd.to_datetime(df["date"]).dt.year.astype("int16")
    
    # Ép kiểu float32 cho toàn bộ cột không phải str/date
    float_cols = [c for c in df.columns if c not in {"date", "number_3d", "center", "last2", "is_top3", "match3_hits", "year"}]
    df[float_cols] = df[float_cols].astype("float32")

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

### TASK 2 — Refactor `BaseStreamTrainer.run_infinite_loop()` ⭐ P0

**`src/strategy/trainers/base_stream_trainer.py`**

**XÓA** (L294-L350): `rng.choice(n_total_days, 0.85)` và `PurgedTimeSeriesSplit`.

**THÊM 3 method hooks:**

```python
# === HOOK 0: Default Target ===
def get_target_col(self) -> str:
    """✅ FIX BUG-3: Target col fallback."""
    return f"target_{self.stream_name}"

# === HOOK 1: Payout config ===
def get_payout_config(self) -> dict:
    """✅ FIX MISS-2: Inject payout từ file config, không hardcode."""
    import json, os
    config_path = "payout_config.json"
    if not os.path.exists(config_path):
        return {"cost": 1, "payout": 9.8} # fallback
    with open(config_path) as f:
        cfg = json.load(f)
    stream = self.stream_name
    return {
        "cost":    cfg.get(f"{stream}_cost",    cfg.get("default_cost",    1)),
        "payout":  cfg.get(f"{stream}_payout",  cfg.get("default_payout",  9.8)),
    }

# === HOOK 2: predict_proba unified ===
def predict_proba_safe(self, X) -> np.ndarray:
    """✅ FIX MISS-3: Unified predict interface."""
    import xgboost as xgb
    if isinstance(self.model, xgb.XGBClassifier):
        return self.model.predict_proba(X)[:, 1]
    else:
        raw = self.model.predict(X)
        mn, mx = raw.min(), raw.max()
        if mx > mn:
            return (raw - mn) / (mx - mn)
        return raw

# === HOOK 3: WFO splits sealed ===
from typing import final

@final
def _get_wfo_splits(self, df):
    """SEALED — Không override. Nguồn duy nhất của mọi data split."""
    from src.strategy.wfo_splitter import WFOSplitter
    return WFOSplitter(
        n_folds=5, val_window_days=365,
        gap_days=16, min_train_days=730,
    ).split(df)
```

**THAY THẾ `run_infinite_loop()`:**

```python
def _inner_cv(
    self, df_train: pd.DataFrame, target_col: str, params: dict,
    cost: float, win_payout: float, n_inner: int = 3
) -> list:
    """✅ FIX MISS-1: Inner Cross-Validation cho Optuna objective."""
    from sklearn.model_selection import TimeSeriesSplit
    import xgboost as xgb

    tss    = TimeSeriesSplit(n_splits=n_inner)
    X, y   = self.prepare_data(df_train, target_col)
    pnls   = []

    for tr_idx, val_idx in tss.split(X):
        X_tr, y_tr   = X.iloc[tr_idx], y.iloc[tr_idx]
        X_v,  y_v    = X.iloc[val_idx], y.iloc[val_idx]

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

        preds     = tmp.predict_proba(X_v)[:, 1] if hasattr(tmp, 'predict_proba') else tmp.predict(X_v)
        thr_pct   = params.get("threshold_pct", 85)
        threshold = float(np.percentile(preds, thr_pct))

        fold_pnl = 0
        for i, pred in enumerate(preds):
            if pred > threshold:
                hit = int(y_v.iloc[i]) > 0
                fold_pnl += (win_payout - cost) if hit else -cost
        pnls.append(fold_pnl)

    return pnls

def run_infinite_loop(self, loops: int = 1):
    """
    Walk-Forward Optimization: Expanding Window + Nested Optuna.
    Kết quả: Champion model được chứng nhận bằng OOS audit log.
    """
    from src.strategy.wfo_splitter import WFOSplitter
    import optuna, json, os
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    # ✅ FIX BUG-3: Khai báo target_col TRƯỚC loop
    target_col  = self.get_target_col()
    payout_cfg  = self.get_payout_config()
    cost        = payout_cfg["cost"]
    win_payout  = payout_cfg["payout"]

    df_full  = self._get_dataframe() # Phải load df_full sau khi save partition
    schema_hash = _get_schema_hash(df_full) if 'feature_engineer' in str(type(self)) else "unknown"

    splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730)
    folds    = list(splitter.split(df_full))
    splitter.validate_no_leakage(folds, df_full)   # Tự kiểm tra

    oos_log   = []
    best_gene = None

    # DL-4: Optuna DB per stream
    db_path = f"sqlite:///models/optuna_wfo_{self.stream_name}.db"

    for fold in folds:
        logger.info(
            f"[WFO] Fold {fold.fold_id}/{len(folds)}: "
            f"Train {fold.train_start}→{fold.train_end} ({fold.n_train} rows) | "
            f"Val {fold.val_start}→{fold.val_end} ({fold.n_val} rows)"
        )

        df_train = df_full.iloc[fold.train_idx].reset_index(drop=True)
        df_val   = df_full.iloc[fold.val_idx].reset_index(drop=True)

        # ✅ FIX BUG-2: Inner val cho EarlyStopping = 10% cuối Train
        n_inner_val = max(30, len(df_train) // 10)
        df_inner_train = df_train.iloc[:-n_inner_val]
        df_inner_val   = df_train.iloc[-n_inner_val:]

        X_inner_tr, y_inner_tr = self.prepare_data(df_inner_train, target_col)
        X_inner_val, y_inner_val = self.prepare_data(df_inner_val,   target_col)

        # === NESTED OPTUNA: Tìm Gene tốt nhất CHO FOLD NÀY ===
        def optuna_objective(trial):
            params = {
                "max_depth":        trial.suggest_int("max_depth", 2, 6),
                "learning_rate":    trial.suggest_float("lr", 0.01, 0.15, log=True),
                "subsample":        trial.suggest_float("sub", 0.6, 1.0),
                "colsample_bytree": trial.suggest_float("col", 0.6, 1.0),
                "reg_lambda":       trial.suggest_float("lambda", 0.5, 5.0),
                "threshold_pct":    trial.suggest_int("thr_pct", 75, 97),
            }
            inner_pnls = self._inner_cv(
                df_inner_train, target_col, params,
                cost=cost, win_payout=win_payout, n_inner=3
            )
            return float(np.mean(inner_pnls))

        study = optuna.create_study(
            direction="maximize",
            study_name=f"wfo_{self.stream_name}_fold{fold.fold_id}",
            storage=db_path,
            load_if_exists=True,
        )
        study.optimize(optuna_objective, n_trials=50, n_jobs=1, show_progress_bar=False)
        best_gene = study.best_params
        logger.info(f"  Best gene: {best_gene} | Inner PnL: {study.best_value:.0f}")

        # === TRAIN với best_gene trên toàn Train của fold ===
        X_tr, y_tr = self.prepare_data(df_train, target_col)
        if hasattr(self, '_apply_gene'): self._apply_gene(best_gene)
        self.train(X_tr, y_tr, X_inner_val, y_inner_val, loop_id=fold.fold_id)

        # === EVALUATE OOS (Val tuyệt đối, chưa từng model thấy) ===
        X_val, y_val_raw = self.prepare_data(df_val, target_col)
        val_preds   = self.predict_proba_safe(X_val)
        threshold   = float(np.percentile(val_preds, best_gene["threshold_pct"]))

        for row_i, df_row in df_val.iterrows():
            pred     = float(val_preds[row_i])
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

    # === CHAMPION: Retrain 100% với Gene của Fold cuối ===
    if best_gene and oos_log:
        total_oos_pnl = sum(t["pnl"] for t in oos_log)
        min_pnl = self.get_min_pnl_to_promote() if hasattr(self, 'get_min_pnl_to_promote') else -999999999
        if total_oos_pnl >= min_pnl:
            X_full, y_full = self.prepare_data(df_full, target_col)
            n_ev = max(30, len(X_full) // 10)
            if hasattr(self, '_apply_gene'): self._apply_gene(best_gene)
            self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev],
                       X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
            self._save_champion_with_audit(total_oos_pnl, oos_log, best_gene, df_full, len(folds), schema_hash)
        else:
            logger.warning(
                f"OOS PnL={total_oos_pnl:,} < min={min_pnl:,}. "
                "Champion không được promote."
            )
```

**Acceptance Criteria:**
- [ ] `rng.choice(n_total_days, ...)` không còn trong file
- [ ] Mỗi champion có đủ 4 file: `.json` + `_threshold.json` + `_oos_audit.jsonl` + `.pkl` (và meta của pkl)
- [ ] `_oos_audit.jsonl` có ít nhất 4 × val_window_days records
- [ ] `splitter.validate_no_leakage()` pass mà không raise

---

### TASK 3 — `_save_champion_with_audit()` Fix ⭐ P0

Bao gồm Header Integrity Check, Lineage, và PKL metadata (Tích hợp Addendum DL-2, DL-5, DL-7).

```python
def _save_champion_with_audit(self, oos_pnl: float, oos_log: list, gene: dict, df_full: pd.DataFrame, n_folds: int, schema_hash: str):
    """
    Lưu 5 artifacts:
    1. model.json       — Champion weights (XGBoost binary)
    2. _threshold.json  — Best gene + threshold + Lineage Data (DL-7)
    3. _oos_audit.jsonl — Full trade log kèm Header Checksum (DL-2)
    4. model.pkl        — Memory checkpoint cho Warm Start (DL-5)
    5. _pkl_meta.json   — Check XGBoost/Sklearn version (DL-5)
    """
    import json, glob, os, pickle
    import xgboost as xgb
    import sklearn

    os.makedirs("models_champion", exist_ok=True)
    os.makedirs("cache/models", exist_ok=True)

    prefix = f"MB_{self.module_name}_{self.stream_name}"
    base   = f"models_champion/{prefix}_win_{int(oos_pnl)}"

    # ✅ FIX BUG-6: Chỉ xóa .json champion, không xóa _threshold và _audit của champion cũ
    for f in glob.glob(f"models_champion/{prefix}_win_*.json"):
        if not f.endswith("_threshold.json") and "_oos_audit" not in f:
            os.remove(f)
            logger.info(f"🗑️  Removed old champion: {f}")

    # 1. Model weights
    self.model.get_booster().save_model(f"{base}.json")

    # 2. Gene + threshold metadata + DL-7 Lineage
    with open(f"{base}_threshold.json", "w") as f:
        json.dump({
            "threshold_pct":   gene.get("threshold_pct", 85),
            "best_gene":       gene,
            "oos_pnl":         int(oos_pnl),
            "n_trades":        len([t for t in oos_log if t.get("allocated")]),
            "win_rate":        round(
                len([t for t in oos_log if t.get("hit") and t.get("allocated")]) /
                max(len([t for t in oos_log if t.get("allocated")]), 1) * 100, 2
            ),
            "wfo_certified":   True,
            "lineage": {
                "data_hash":          schema_hash,
                "n_training_rows":    len(df_full),
                "train_date_range":   f"{df_full['date'].min()} → {df_full['date'].max()}",
                "n_folds":            n_folds,
                "feature_version":    "v2.0",
                "xgb_version":        xgb.__version__,
                "trained_at":         str(pd.Timestamp.now()),
                "champion_path":      f"{base}.json",
            }
        }, f, indent=2)

    # 3. DL-2: OOS Audit log kèm Header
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

    # 4 & 5. DL-5: Warm Start checkpoint (.pkl) kèm Meta
    pkl_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"
    with open(pkl_path, "wb") as f:
        pickle.dump(self.model, f)
    
    meta_path = pkl_path.replace(".pkl", "_pkl_meta.json")
    with open(meta_path, "w") as f:
        json.dump({
            "xgb_version":    xgb.__version__,
            "sklearn_version":sklearn.__version__,
            "stream":         self.stream_name,
            "module":         self.module_name,
            "created_at":     str(pd.Timestamp.now()),
        }, f, indent=2)

    logger.info(f"🏆 Champion: {base}.json | OOS PnL={int(oos_pnl):,} | WFO Certified")
```

---

### TASK 4 — Refactor `report_mlops_v2_top10.py` → "Dumb Reporter" ⭐ P0

Bao gồm Integrity Checks từ Addendum DL-2.

```python
# src/scripts/report_mlops_v2_top10.py
# XÓA HOÀN TOÀN: compute_pnl_for_model(), import xgboost, model.predict_proba()

import json, os, glob
import numpy as np


def read_oos_audit(champion_json_path: str) -> dict:
    """
    CHỈ ĐỌC _oos_audit.jsonl.
    TUYỆT ĐỐI KHÔNG gọi model.predict() hoặc load ML model vào RAM.
    """
    audit_path = champion_json_path.replace(".json", "_oos_audit.jsonl")

    if not os.path.exists(audit_path):
        return {
            "error": "Legacy champion — chưa có OOS audit. Retrain theo chuẩn WFO.",
            "wfo_certified": False,
            "net_pnl": 0,
        }

    header = None
    trades = []
    with open(audit_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                return {"error": f"CORRUPT: Line {i+1} không parse được.", "wfo_certified": False}

            if record.get("_type") == "AUDIT_HEADER":
                header = record
            else:
                trades.append(record)

    # DL-2: Validate Integrity
    if header:
        n_expected  = header.get("n_rows_expected", 0)
        pnl_expected = header.get("total_pnl_expected", 0)
        n_actual    = len(trades)
        pnl_actual  = sum(t.get("pnl", 0) for t in trades)

        if n_actual != n_expected:
            return {
                "error": f"INTEGRITY FAIL: Expected {n_expected} rows, got {n_actual}. File may be truncated.",
                "wfo_certified": False,
            }
        if abs(pnl_actual - pnl_expected) > 1:   # tolerance 1 đơn vị
            return {
                "error": f"INTEGRITY FAIL: PnL mismatch {pnl_actual} ≠ {pnl_expected}.",
                "wfo_certified": False,
            }

    allocated = [t for t in trades if t.get("allocated")]
    wins      = [t for t in allocated if t.get("hit")]

    # Daily PnL series
    daily: dict = {}
    for t in trades:
        d = t["date"]
        daily[d] = daily.get(d, 0) + t.get("pnl", 0)
    dates_sorted = sorted(daily)
    pnl_values   = [daily[d] for d in dates_sorted]

    # ✅ FIX BUG-7: Drawdown tính đúng với cum_with_zero
    cum = np.cumsum(pnl_values)
    cum_with_zero = np.concatenate([[0], cum])
    max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())

    # Sharpe (annualized, giả định 250 trading days/year)
    pnl_arr = np.array(pnl_values)
    sharpe  = (
        float(pnl_arr.mean() / pnl_arr.std() * np.sqrt(250))
        if pnl_arr.std() > 0 else 0.0
    )

    return {
        "net_pnl":            sum(t.get("pnl", 0) for t in trades),
        "n_bets":             len(allocated),
        "n_wins":             len(wins),
        "win_rate":           round(len(wins) / max(len(allocated), 1) * 100, 2),
        "max_drawdown_vnd":   max_dd,
        "sharpe_ratio":       round(sharpe, 3),
        "n_folds":            len(set(t.get("fold_id", 0) for t in trades)),
        "date_range":         f"{dates_sorted[0]} → {dates_sorted[-1]}" if dates_sorted else "",
        "wfo_certified":      True,
        "daily_pnl_series":   [{"date": d, "pnl": daily[d]} for d in dates_sorted],
    }


def build_leaderboard() -> list:
    """Scan toàn bộ models_champion/ và trả về leaderboard."""
    champions = []
    for path in glob.glob("models_champion/MB_*_win_*.json"):
        # Bỏ qua _threshold.json và _oos_audit.jsonl
        if "_threshold" in path or "_oos_audit" in path:
            continue
        stats = read_oos_audit(path)
        stats["champion_path"] = path
        stats["name"] = os.path.basename(path).replace(".json", "")
        champions.append(stats)

    # Sort: WFO certified trước, sau đó theo net_pnl
    return sorted(
        champions,
        key=lambda x: (x.get("wfo_certified", False), x.get("net_pnl", 0)),
        reverse=True
    )
```

**Acceptance Criteria:**
- [ ] Không còn `import xgboost` hay `model.predict_proba()` trong file
- [ ] Champion cũ trả về `{"error": "...", "wfo_certified": False}`
- [ ] `read_oos_audit()` báo lỗi `INTEGRITY FAIL` nếu file JSONL bị chỉnh sửa trái phép
- [ ] `build_leaderboard()` sort đúng: WFO trước, PnL sau

---

### TASK 5 — Unit Tests cho WFOSplitter ⭐ P1

**`tests/test_wfo_splitter.py`**

```python
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from src.strategy.wfo_splitter import WFOSplitter, WFOFold

@pytest.fixture
def sample_df():
    """10 năm data giả, mỗi ngày 100 dòng."""
    dates = pd.date_range("2016-01-01", "2026-06-30", freq="D")
    rows  = []
    for d in dates:
        for i in range(10):   # 10 rows/day (giả lập)
            rows.append({"date": str(d.date()), "feature1": np.random.rand(), "target": 0})
    return pd.DataFrame(rows)

class TestWFOSplitterStructure:
    def test_yields_correct_n_folds(self, sample_df):
        splitter = WFOSplitter(n_folds=5, min_train_days=730)
        folds = list(splitter.split(sample_df))
        assert len(folds) == 5, f"Expected 5 folds, got {len(folds)}"

    def test_expanding_train_window(self, sample_df):
        folds = list(WFOSplitter(n_folds=5).split(sample_df))
        for i in range(1, len(folds)):
            assert folds[i].train_end > folds[i-1].train_end, \
                f"Fold {folds[i].fold_id}: train_end không expanding!"

    def test_val_windows_no_overlap(self, sample_df):
        folds = list(WFOSplitter(n_folds=5).split(sample_df))
        for i in range(1, len(folds)):
            assert folds[i].val_start > folds[i-1].val_end, \
                f"Val overlap giữa fold {folds[i-1].fold_id} và {folds[i].fold_id}!"

    def test_holdout_gap_respected(self, sample_df):
        """Val của fold cuối không được chứa 16 ngày cuối dataset."""
        gap_days = 16
        splitter = WFOSplitter(n_folds=5, gap_days=gap_days)
        folds    = list(splitter.split(sample_df))
        last_fold = folds[-1]
        dates = pd.to_datetime(sample_df['date'].values)
        max_date = dates.max()
        cutoff   = max_date - pd.Timedelta(days=gap_days)
        val_dates = dates[last_fold.val_idx]
        assert val_dates.max() <= cutoff, \
            f"LEAKAGE: val_max={val_dates.max().date()} > cutoff={cutoff.date()}"

    def test_no_train_val_overlap(self, sample_df):
        """validate_no_leakage() phải pass với mọi fold."""
        splitter = WFOSplitter(n_folds=5)
        folds    = list(splitter.split(sample_df))
        assert splitter.validate_no_leakage(folds, sample_df) is True

    def test_fold_ids_sequential(self, sample_df):
        folds = list(WFOSplitter(n_folds=5).split(sample_df))
        ids = [f.fold_id for f in folds]
        assert ids == list(range(1, len(folds) + 1))

    def test_minimum_train_size(self, sample_df):
        """Không có fold nào có train < min_train_days."""
        min_days = 730
        splitter = WFOSplitter(n_folds=5, min_train_days=min_days)
        folds = list(splitter.split(sample_df))
        for fold in folds:
            train_days = (
                pd.to_datetime(fold.train_end) - pd.to_datetime(fold.train_start)
            ).days
            assert train_days >= min_days, \
                f"Fold {fold.fold_id}: train_days={train_days} < {min_days}"

class TestMaxDrawdownFix:
    """Test BUG-7 fix: max_drawdown đúng khi PnL âm từ đầu."""
    def test_drawdown_all_negative(self):
        pnl_values = [-100, -50, -200, -30]
        cum = np.cumsum(pnl_values)
        cum_with_zero = np.concatenate([[0], cum])
        max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
        assert max_dd == 380, f"Expected 380, got {max_dd}"

    def test_drawdown_mixed(self):
        pnl_values = [100, 200, -300, 50, -100]
        cum = np.cumsum(pnl_values)
        cum_with_zero = np.concatenate([[0], cum])
        max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
        assert max_dd == 350, f"Expected 350, got {max_dd}"

    def test_drawdown_all_positive(self):
        pnl_values = [50, 100, 200, 300]
        cum = np.cumsum(pnl_values)
        cum_with_zero = np.concatenate([[0], cum])
        max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())
        assert max_dd == 0, f"Expected 0, got {max_dd}"
```

---

### TASK 6 — Dọn Trainer Con 🟡 P1

| File | Action | Dòng cần xóa/sửa |
|---|---|---|
| `trainer_combo_meta.py` | Xóa `rng.choice(0.85)` + `PurgedTimeSeriesSplit` → Kế thừa `BaseStreamTrainer.run_infinite_loop()` | L67-L99 |
| `trainer_m8_consensus.py` | Xóa `GroupShuffleSplit` random → Kế thừa Base hoặc dùng `WFOSplitter` | L79-L107 |
| `trainer_vip_ensemble_v2.py` | Port sang `WFOSplitter` | L165-L328 |
| `trainer_l2_intraday.py` | Giữ nguyên — ít ưu tiên | — |
| `trainer_l2_khung3.py` | Giữ nguyên — ít ưu tiên | — |

---

### TASK 7 — M4 Migration Plan (MISS-6) 🟡 P1

M4 Meta-Evolution train trên output của M1-M3 Champions. Khi M1-M3 chuyển sang WFO format, M4 cần được update để đọc format mới.

```python
# src/scripts/train_m4_meta.py — Thêm compatibility layer

def load_m1_m3_signals(audit_path: str = None) -> pd.DataFrame:
    """
    Load signals từ OOS audit log của M1-M3.
    Backward compatible: nếu audit không có → fallback về champion predict.
    """
    if audit_path and os.path.exists(audit_path):
        # NEW FORMAT: Đọc từ OOS audit (không bias)
        records = []
        with open(audit_path) as f:
            for line in f:
                try: t = json.loads(line.strip())
                except: continue
                if t.get("_type") == "AUDIT_HEADER": continue
                
                records.append({
                    "date":     t["date"],
                    "proba":    t["proba"],
                    "allocated":t["allocated"],
                    "hit":      t["hit"],
                    "fold_id":  t.get("fold_id", 0),
                })
        return pd.DataFrame(records)
    else:
        # LEGACY FORMAT: Predict trực tiếp từ champion (có bias, dùng tạm)
        import logging
        logging.warning("⚠️  M4 đang dùng legacy predict — kết quả có Target Leakage!")
        return _predict_from_champion_legacy()
```

---

### TASK 8 — Frontend Leaderboard Badge 🟠 P2

**`src/frontend_app/src/components/Leaderboard.jsx`**
```jsx
// Thêm vào column definitions:
{
  key: 'wfo_certified',
  header: 'Chứng nhận',
  render: (row) => row.wfo_certified
    ? <Badge color="green">🟢 WFO Certified</Badge>
    : <Badge color="orange">⚠️ Legacy</Badge>
},
{
  key: 'n_folds',
  header: 'Kiếp OOS',
  render: (row) => row.wfo_certified ? `${row.n_folds} kiếp` : '—'
},
{
  key: 'sharpe_ratio',
  header: 'Sharpe',
  render: (row) => row.wfo_certified
    ? <span className={row.sharpe_ratio > 0.5 ? 'text-green' : 'text-red'}>
        {row.sharpe_ratio}
      </span>
    : '—'
},
```

---

### TASK 9 — Unified Quant Signal Export (DL-6) 🟡 P2

Tạo script để xuất tín hiệu backtest từ OOS logs.

```python
# src/scripts/export_quant_pack.py
import pandas as pd, glob, json, os

def export_unified_signals(stream: str = "match2"):
    records = []
    for audit_path in glob.glob(f"models_champion/MB_*_{stream}_win_*_oos_audit.jsonl"):
        champ_name = os.path.basename(audit_path).replace("_oos_audit.jsonl", "")
        with open(audit_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip(): continue
                t = json.loads(line.strip())
                if t.get("_type") == "AUDIT_HEADER": continue
                
                records.append({
                    "date": t["date"], "stream": stream,
                    "signal_source": "oos_backtest",
                    "proba": t.get("proba", 0.0),
                    "hit": t.get("hit", False),
                    "pnl_units": int(t.get("pnl", 0)),
                    "champion_name": champ_name
                })
    
    if records:
        df = pd.DataFrame(records)
        df["year"] = pd.to_datetime(df["date"]).dt.year.astype("int16")
        os.makedirs(f"exports/signals_unified/stream={stream}", exist_ok=True)
        df.to_parquet(
            f"exports/signals_unified/stream={stream}",
            partition_cols=["year"], engine="pyarrow", index=False
        )
        print(f"✅ Exported {len(df)} signals for {stream}")
```

---

## IV. THỨ TỰ THỰC HIỆN

```
TASK 1 (WFOSplitter)
    ↓
TASK 1.5 (Feature Cache / DL-1 & DL-3)
    ↓
TASK 2 (BaseStreamTrainer refactor)
    ↓
TASK 3 (_save_champion_with_audit fix / DL-2, DL-5, DL-7)
    ↓
TASK 4 (Dumb Reporter)
    ↓
[End-to-End Test: Train 1 stream đến khi xuất champion]
    ↓
TASK 5 (Unit Tests)
    ↓
TASK 6 (Dọn Trainer Con)
    ↓
TASK 7 (M4 Migration)
    ↓
TASK 8 (Frontend Badge)
    ↓
TASK 9 (Quant Export)
```

---

## V. DEFINITION OF DONE

- [ ] `python -m pytest tests/test_wfo_splitter.py -v` → 100% PASS
- [ ] `cache/_schema_version.json` tồn tại và phát hiện được Schema Drift.
- [ ] Feature files lưu theo partition và float32, giúp RAM tiêu thụ < 2GB.
- [ ] Logic lấy mẫu random `rng.choice()` đã tuyệt chủng hoàn toàn khỏi Trainer.
- [ ] Tồn tại nhiều file SQLite DB Optuna riêng biệt: `optuna_wfo_match2.db`, v.v..
- [ ] Champion mới có đủ 4 file: `.json` + `_threshold.json` (kèm lineage) + `_oos_audit.jsonl` (kèm Checksum) + `.pkl` (kèm meta).
- [ ] PnL trên Leaderboard == `sum(t['pnl'] for t in open(audit_log))` — tự kiểm chứng được.
- [ ] `report_mlops_v2_top10.py` không có `import xgboost` hoặc `model.predict`.
- [ ] `read_oos_audit()` báo lỗi `INTEGRITY FAIL` nếu file JSONL bị truncate.
- [ ] Champion cũ (không có audit) hiển thị `⚠️ Legacy` trên Frontend thay vì crash.
- [ ] `WFOSplitter` là class DUY NHẤT định nghĩa logic split trong codebase.
- [ ] `splitter.validate_no_leakage()` pass cho mọi stream.

---
*Hội Đồng Kỹ Thuật — WFO Sprint v2.5 Hợp Nhất — 2026-06-30*
*Đã Merge hoàn chỉnh 100% từ WFO Sprint V2.0 (841 dòng) và Data Layer Addendum (652 dòng) thành tài liệu thực thi duy nhất.*
