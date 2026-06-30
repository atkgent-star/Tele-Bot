# Sprint 34: MLOps Refactor — Walk-Forward Optimization (WFO) v2.5

> **Tài liệu Hợp nhất (Merged Master Plan)** từ `WFO_SPRINT_PLAN_v2.md` và `WFO_DATA_LAYER_ADDENDUM.md`.
> **Mục tiêu cốt lõi:** Loại bỏ Target Leakage, áp dụng kiến trúc tiến hóa WFO (Nested CV), tối ưu RAM (Float32 + Partition), và đảm bảo Data Integrity tuyệt đối (Audit Checksum, Schema Registry).
> **Tài liệu này đủ chi tiết 100% để AI Developer implement trực tiếp mà không bị nhầm lẫn.**

---

## I. THỰC TRẠNG & KIẾN TRÚC MỚI

### 1. Pain Points Kiến trúc cũ
- 🔴 **Target Leakage:** MLOps report chạy inference trên data đã học → PnL ảo giác hàng trăm triệu VNĐ.
- 🔴 **Random 85% Split:** Bốc mẫu ngẫu nhiên xuyên thời gian → AI "thấy trước tương lai".
- 🔴 **Schema Drift:** File Parquet cache bị đổi cấu trúc column nhưng vẫn được load, gây crash runtime.
- 🟠 **Out of Memory (OOM):** `pd.read_parquet` nạp toàn bộ lịch sử dạng `float64` (~440MB/file).
- 🟠 **DB Contention:** Optuna dùng chung 1 database cho mọi stream, dễ bị khóa (SQLite BUSY).

### 2. File System Map Mới (Data Layer V2)
```text
project/
├── cache/
│   ├── _schema_version.json             ← (MỚI) Hash registry chống Schema Drift
│   ├── match2/year=2024/part-0.parquet  ← (MỚI) Partitioned Parquet (float32, lazy load)
│   └── models/
│       ├── m1_match2_latest.pkl         ← Warm Start checkpoint
│       └── m1_match2_pkl_meta.json      ← (MỚI) Metadata chống version mismatch
├── models_champion/
│   ├── MB_m1_match2_win_4521.json       ← Champion model
│   ├── MB_m1_match2_win_4521_threshold.json ← (MỚI) Gene + Lineage metadata
│   └── MB_m1_match2_win_4521_oos_audit.jsonl ← (MỚI) Trade log 100% mù có Checksum
├── models/
│   └── optuna_wfo_match2.db             ← (MỚI) Per-stream persistent DB
└── exports/
    └── signals_unified/                 ← (MỚI) Parquet data phục vụ Quant Research
```

---

## II. TASKS IMPLEMENTATION CHI TIẾT

### TASK 1 — Centralized Data Splitter: `src/strategy/wfo_splitter.py` ⭐ P0

Tạo file mới là nguồn duy nhất quản lý chia tách data (Cấm các trainer tự chia 85%).

```python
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
    """Expanding Window Walk-Forward Splitter."""
    def __init__(self, n_folds=5, val_window_days=365, gap_days=16, min_train_days=730):
        self.n_folds = n_folds
        self.val_window_days = val_window_days
        self.gap_days = gap_days
        self.min_train_days = min_train_days

    def split(self, df: pd.DataFrame) -> Iterator[WFOFold]:
        dates = pd.to_datetime(df['date'].values)
        min_d, max_d = dates.min(), dates.max()
        cutoff = max_d - pd.Timedelta(days=self.gap_days)  # Vùng mù 16 ngày tuyệt đối

        total_days = (cutoff - min_d).days
        step = total_days // self.n_folds
        fold_count = 0

        for i in range(self.n_folds):
            val_end_raw = min_d + pd.Timedelta(days=step * (i + 1))
            val_end     = min(val_end_raw, cutoff)  # Kẹp lại để không lấn vào 16 ngày cấm
            val_start   = val_end - pd.Timedelta(days=self.val_window_days)
            train_end   = val_start - pd.Timedelta(days=self.gap_days)

            if (train_end - min_d).days < self.min_train_days or val_start >= val_end:
                continue

            train_idx = np.where((dates >= min_d) & (dates < train_end))[0]
            val_idx   = np.where((dates >= val_start) & (dates <= val_end))[0]

            if len(train_idx) < 100 or len(val_idx) < 30:
                continue

            fold_count += 1
            yield WFOFold(fold_count, str(min_d.date()), str(train_end.date()),
                          str(val_start.date()), str(val_end.date()), train_idx, val_idx)

    def validate_no_leakage(self, folds: List[WFOFold], df: pd.DataFrame) -> bool:
        dates = pd.to_datetime(df['date'].values)
        for fold in folds:
            train_dates = set(dates[fold.train_idx].astype(str))
            val_dates   = set(dates[fold.val_idx].astype(str))
            overlap     = train_dates & val_dates
            if overlap:
                raise AssertionError(f"LEAKAGE fold {fold.fold_id}: {list(overlap)[:3]}")
        return True
```

---

### TASK 2 — Data Layer: `feature_engineer.py` ⭐ P0

Xử lý OOM và Schema Drift bằng Float32 Cast, Schema Registry và Partitioning.

```python
import hashlib, json, os
SCHEMA_VERSION_FILE = "cache/_schema_version.json"

def _get_schema_hash(df: pd.DataFrame) -> str:
    schema_str = "|".join(f"{c}:{df[c].dtype}" for c in sorted(df.columns))
    return hashlib.md5(schema_str.encode()).hexdigest()[:8]

def _validate_cache_schema(cache_path: str, current_df: pd.DataFrame) -> bool:
    if not os.path.exists(SCHEMA_VERSION_FILE): return False
    with open(SCHEMA_VERSION_FILE) as f: registry = json.load(f)
    return registry.get(os.path.basename(cache_path), {}).get("hash") == _get_schema_hash(current_df)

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

# Trong hàm lưu dataset (thay vì to_parquet thường):
def _save_partitioned_parquet(df: pd.DataFrame, base_dir: str):
    df = df.copy()
    # BẮT BUỘC CAST FLOAT32
    float_cols = [c for c in df.columns if c not in {"date", "number_3d", "center", "last2", "is_top3", "match3_hits", "year"}]
    df[float_cols] = df[float_cols].astype("float32")
    df["year"] = pd.to_datetime(df["date"]).dt.year.astype("int16")

    df.to_parquet(base_dir, partition_cols=["year"], engine="pyarrow", index=False,
                  compression="snappy", existing_data_behavior="overwrite_or_ignore")
```

---

### TASK 3 — Train Loop: `BaseStreamTrainer.run_infinite_loop()` ⭐ P0

Refactor toàn bộ BaseStreamTrainer: Dùng Optuna DB riêng cho mỗi stream, _inner_cv, Default Target.

```python
# THÊM CÁC HOOKS VÀO CLASS:
def get_target_col(self) -> str:
    """Default fallback nếu trainer con không định nghĩa"""
    return f"target_{self.stream_name}"

def get_payout_config(self) -> dict:
    import json, os
    cfg = json.load(open("payout_config.json")) if os.path.exists("payout_config.json") else {}
    return {
        "cost": cfg.get(f"{self.stream_name}_cost", 1),
        "payout": cfg.get(f"{self.stream_name}_payout", 9.8)
    }

def predict_proba_safe(self, X) -> np.ndarray:
    import xgboost as xgb
    if isinstance(self.model, xgb.XGBClassifier):
        return self.model.predict_proba(X)[:, 1]
    raw = self.model.predict(X)
    mn, mx = raw.min(), raw.max()
    return (raw - mn) / (mx - mn) if mx > mn else raw

# IMPLEMENT INNER_CV:
def _inner_cv(self, df_train: pd.DataFrame, target_col: str, params: dict, cost: float, win_payout: float, n_inner: int = 3):
    from sklearn.model_selection import TimeSeriesSplit
    import xgboost as xgb
    X, y = self.prepare_data(df_train, target_col)
    pnls = []
    for tr_idx, val_idx in TimeSeriesSplit(n_splits=n_inner).split(X):
        # Tránh iloc index lỗi nếu DataFrame đã bị filter
        X_tr, y_tr = X.iloc[tr_idx], y.iloc[tr_idx]
        X_v, y_v   = X.iloc[val_idx], y.iloc[val_idx]

        # Thay vì self.get_hyperparams(), dùng mặc định an toàn:
        base_params = {"verbosity": 0, "random_state": 42}
        tmp_params = {**base_params, **params}
        tmp = xgb.XGBClassifier(**tmp_params) if isinstance(self.model, xgb.XGBClassifier) else xgb.XGBRegressor(**tmp_params)
        tmp.fit(X_tr, y_tr, eval_set=[(X_v, y_v)], verbose=False)

        preds = tmp.predict_proba(X_v)[:, 1] if hasattr(tmp, 'predict_proba') else tmp.predict(X_v)
        threshold = float(np.percentile(preds, params.get("threshold_pct", 85)))
        fold_pnl = 0
        for i, pred in enumerate(preds):
            if pred > threshold:
                fold_pnl += (win_payout - cost) if (int(y_v.iloc[i]) > 0) else -cost
        pnls.append(fold_pnl)
    return pnls

# IMPLEMENT RUN_INFINITE_LOOP (Thay thế toàn bộ L294-350 cũ):
def run_infinite_loop(self, loops: int = 1):
    from src.strategy.wfo_splitter import WFOSplitter
    import optuna

    target_col = self.get_target_col()
    payout_cfg = self.get_payout_config()
    df_full = self._get_dataframe()  # Lưu ý: Hàm này NÊN trả về df đã cast float32
    schema_hash = "v_unknown" # Để lineage tracking

    splitter = WFOSplitter()
    folds = list(splitter.split(df_full))
    splitter.validate_no_leakage(folds, df_full)

    oos_log, best_gene = [], None
    db_path = f"sqlite:///models/optuna_wfo_{self.stream_name}.db"  # DL-4: Per stream DB

    for fold in folds:
        df_train = df_full.iloc[fold.train_idx].reset_index(drop=True)
        df_val   = df_full.iloc[fold.val_idx].reset_index(drop=True)
        n_ev = max(30, len(df_train) // 10)
        df_inner_tr, df_inner_v = df_train.iloc[:-n_ev], df_train.iloc[-n_ev:]
        X_ev, y_ev = self.prepare_data(df_inner_v, target_col)

        def optuna_objective(trial):
            params = {
                "max_depth": trial.suggest_int("max_depth", 2, 6),
                "learning_rate": trial.suggest_float("lr", 0.01, 0.15, log=True),
                "subsample": trial.suggest_float("sub", 0.6, 1.0),
                "colsample_bytree": trial.suggest_float("col", 0.6, 1.0),
                "threshold_pct": trial.suggest_int("thr_pct", 75, 97)
            }
            return float(np.mean(self._inner_cv(df_inner_tr, target_col, params, payout_cfg["cost"], payout_cfg["payout"])))

        study = optuna.create_study(direction="maximize", study_name=f"wfo_{self.stream_name}_f{fold.fold_id}", storage=db_path, load_if_exists=True)
        study.optimize(optuna_objective, n_trials=50, show_progress_bar=False)
        best_gene = study.best_params

        # Train & Eval Val
        X_tr, y_tr = self.prepare_data(df_train, target_col)
        # Apply best gene logic to self.model
        self.train(X_tr, y_tr, X_ev, y_ev, loop_id=fold.fold_id)
        X_val, y_val_raw = self.prepare_data(df_val, target_col)
        val_preds = self.predict_proba_safe(X_val)
        threshold = float(np.percentile(val_preds, best_gene["threshold_pct"]))

        for i, df_row in df_val.iterrows():
            allocated = val_preds[i] > threshold
            hit = int(y_val_raw.iloc[i]) > 0
            pnl = (payout_cfg["payout"] - payout_cfg["cost"]) if (allocated and hit) else (-payout_cfg["cost"] if allocated else 0)
            oos_log.append({
                "date": str(df_row["date"]), "number": str(df_row.get("number_3d", df_row.get("number", ""))),
                "fold_id": fold.fold_id, "proba": float(val_preds[i]), "threshold": threshold,
                "allocated": allocated, "hit": hit, "pnl": int(pnl),
                "train_period": f"{fold.train_start}→{fold.train_end}"
            })

    if best_gene and oos_log:
        tot_pnl = sum(t["pnl"] for t in oos_log)
        if tot_pnl >= self.get_min_pnl_to_promote():
            X_full, y_full = self.prepare_data(df_full, target_col)
            n_ev = max(30, len(X_full) // 10)
            self.train(X_full.iloc[:-n_ev], y_full.iloc[:-n_ev], X_full.iloc[-n_ev:], y_full.iloc[-n_ev:])
            # Mở rộng tham số hàm để nhận thêm Lineage info
            self._save_champion_with_audit(tot_pnl, oos_log, best_gene, df_full, len(folds))
```

---

### TASK 4 — Model Artifacts: `_save_champion_with_audit()` ⭐ P0

Bao gồm OOS Header Integrity Check, Lineage Tracking và PKL Metadata.

```python
def _save_champion_with_audit(self, oos_pnl, oos_log, gene, df_full, n_folds):
    import json, glob, os, pickle, xgboost as xgb, sklearn

    base = f"models_champion/MB_{self.module_name}_{self.stream_name}_win_{int(oos_pnl)}"

    # 1. Bảo vệ file _threshold.json và _oos_audit.jsonl cũ không bị xóa nhầm
    for f in glob.glob(f"models_champion/MB_{self.module_name}_{self.stream_name}_win_*.json"):
        if not f.endswith("_threshold.json"): os.remove(f)

    # 2. Lưu XGBoost Champion
    self.model.get_booster().save_model(f"{base}.json")

    # 3. Lưu _threshold.json (Bao gồm Lineage Metadata)
    with open(f"{base}_threshold.json", "w") as f:
        json.dump({
            "threshold_pct": gene.get("threshold_pct", 85),
            "best_gene": gene, "oos_pnl": int(oos_pnl), "wfo_certified": True,
            "lineage": {
                "n_training_rows": len(df_full),
                "train_date_range": f"{df_full['date'].min()} → {df_full['date'].max()}",
                "n_folds": n_folds, "xgb_version": xgb.__version__,
            }
        }, f, indent=2)

    # 4. Lưu _oos_audit.jsonl (Bao gồm HEADER RECORD để validate)
    allocated_trades = [t for t in oos_log if t.get("allocated")]
    with open(f"{base}_oos_audit.jsonl", "w", encoding="utf-8") as f:
        header = {
            "_type": "AUDIT_HEADER", "schema_version": "v2.0",
            "n_rows_expected": len(oos_log), "n_bets_expected": len(allocated_trades),
            "total_pnl_expected": int(oos_pnl), "stream": self.stream_name,
        }
        f.write(json.dumps(header, ensure_ascii=False) + "\n")
        for trade in oos_log:
            f.write(json.dumps(trade, ensure_ascii=False) + "\n")

    # 5. Lưu .pkl cho Warm Start (kèm Meta JSON)
    os.makedirs("cache/models", exist_ok=True)
    pkl_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.pkl"
    with open(pkl_path, "wb") as f: pickle.dump(self.model, f)
    with open(pkl_path.replace(".pkl", "_pkl_meta.json"), "w") as f:
        json.dump({"xgb_version": xgb.__version__, "sklearn_version": sklearn.__version__, "stream": self.stream_name}, f)
```

---

### TASK 5 — "Dumb Reporter": `report_mlops_v2_top10.py` ⭐ P0

Refactor reporter thành hệ thống read-only (Không import xgboost, không model.predict). Parse Header Checksum từ File JSONL.

```python
import json, os, glob, numpy as np

def read_oos_audit(champion_json_path: str) -> dict:
    audit_path = champion_json_path.replace(".json", "_oos_audit.jsonl")
    if not os.path.exists(audit_path):
        return {"error": "Legacy champion", "wfo_certified": False, "net_pnl": 0}

    header, trades = None, []
    with open(audit_path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if not line.strip(): continue
            try: record = json.loads(line)
            except: return {"error": f"CORRUPT: Line {i+1}", "wfo_certified": False}
            if record.get("_type") == "AUDIT_HEADER": header = record
            else: trades.append(record)

    # Validate Integrity Checksum
    if header:
        n_actual = len(trades)
        pnl_actual = sum(t.get("pnl", 0) for t in trades)
        if n_actual != header.get("n_rows_expected", 0) or abs(pnl_actual - header.get("total_pnl_expected", 0)) > 1:
            return {"error": "INTEGRITY FAIL: File bị truncate hoặc thay đổi trái phép", "wfo_certified": False}

    allocated = [t for t in trades if t.get("allocated")]
    wins = [t for t in allocated if t.get("hit")]

    daily = {}
    for t in trades: daily[t["date"]] = daily.get(t["date"], 0) + t.get("pnl", 0)
    dates_sorted = sorted(daily)
    pnl_values = [daily[d] for d in dates_sorted]

    # Tính Drawdown chính xác
    cum = np.cumsum(pnl_values)
    cum_with_zero = np.concatenate([[0], cum])
    max_dd = int((np.maximum.accumulate(cum_with_zero) - cum_with_zero).max())

    pnl_arr = np.array(pnl_values)
    sharpe = float(pnl_arr.mean() / pnl_arr.std() * np.sqrt(250)) if pnl_arr.std() > 0 else 0.0

    return {
        "net_pnl": sum(t.get("pnl", 0) for t in trades),
        "n_bets": len(allocated), "n_wins": len(wins),
        "win_rate": round(len(wins) / max(len(allocated), 1) * 100, 2),
        "max_drawdown_vnd": max_dd, "sharpe_ratio": round(sharpe, 3),
        "n_folds": len(set(t.get("fold_id", 0) for t in trades)),
        "wfo_certified": True,
        "daily_pnl_series": [{"date": d, "pnl": daily[d]} for d in dates_sorted]
    }
```

---

### CÁC TASK BỔ TRỢ (P1/P2)

| Task | File | Ghi chú |
|---|---|---|
| **TASK 6** | `tests/test_wfo_splitter.py` | Tạo unit test xác thực hàm split, leakage protection. (Tham khảo v2) |
| **TASK 7** | `export_quant_pack.py` | Tạo file cron script để gom OOS JSONL và SQLite Live Signals thành file Parquet chung. (DL-6) |
| **TASK 8** | Child Trainers | Dọn các file `trainer_combo_meta.py`, xóa `PurgedTimeSeriesSplit` random. |
| **TASK 9** | `train_m4_meta.py` | Sửa logic M4 để đọc proba từ file JSONL OOS audit thay vì dùng Champion inference đè lên data cũ. |
| **TASK 10**| `Leaderboard.jsx` | UI frontend hiển thị Badge `WFO Certified`, số Kiếp `n_folds`, và Sharpe Ratio. |

---
*Bản Kế Hoạch Đã Duyệt Hợp Nhất 100% (Merged) — Sẵn sàng cho Developer triển khai Code.*
