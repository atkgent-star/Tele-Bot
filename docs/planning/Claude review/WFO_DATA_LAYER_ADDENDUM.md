# 📦 PHỤ LỤC DATA LAYER — WFO Sprint v2.0
## Xuất, Lưu Trữ & Export Parquet phục vụ ML/Quant

> **Tài liệu này là addendum cho WFO Sprint v2.0**
> Trả lời câu hỏi: "Plan có thay đổi gì liên quan đến lưu trữ, xuất data train/trade/parquet?"

---

## 📊 PHẦN 1: SO SÁNH TRƯỚC / SAU WFO SPRINT

### File System Map

```
TRƯỚC WFO:
project/
├── cache/
│   ├── match2_features.parquet     ❌ float64, no versioning, 1 file/stream
│   └── top2_features.parquet       ❌ float64, shape mismatch không detect được
├── models/
│   └── MB_xgb_match2_win_XXXX.json ❌ PnL ảo (train leakage)
└── models_champion/
    ├── MB_m1_match2_win_19674.json ❌ Không có audit trail
    └── MB_m1_match2_win_19674_threshold.json

SAU WFO (v2.0):
project/
├── cache/
│   ├── _schema_version.json             ← MỚI #1: Schema hash registry
│   ├── match2/                          ← MỚI #2: Partitioned by year
│   │   ├── year=2022/part-0.parquet     (float32, ~12MB/năm)
│   │   ├── year=2023/part-0.parquet
│   │   └── year=2024/part-0.parquet
│   ├── 3digit/                          ← MỚI #3: 3-digit feature cache
│   │   ├── year=2022/part-0.parquet     (float32, ~50MB/năm)
│   │   └── year=2023/part-0.parquet
│   └── models/
│       ├── m1_match2_latest.pkl         ← MỚI #4: Warm Start checkpoint
│       └── m1_match2_pkl_meta.json      ← MỚI #5: Version compatibility
├── models_champion/
│   ├── MB_m1_match2_win_4521.json       (PnL = OOS thật, không phải ảo)
│   ├── MB_m1_match2_win_4521_threshold.json  (gene + lineage metadata)
│   └── MB_m1_match2_win_4521_oos_audit.jsonl ← MỚI #6: Full trade log
├── models/
│   └── optuna_wfo_match2.db             ← MỚI #7: Persistent Optuna per stream
└── exports/                             ← MỚI #8: Quant research export
    └── signals_unified/
        ├── stream=match2/year=2026/signals.parquet
        ├── stream=top3/year=2026/signals.parquet
        └── _catalog.json
```

---

## 🔍 PHẦN 2: 8 VẤN ĐỀ DATA LAYER CHƯA ĐỀ CẬP TRONG WFO PLAN

### DL-1 🔴 Feature Parquet — Thiếu Schema Versioning

**Vấn Top:** Nếu `feature_engineer.py` thêm/xóa 1 column, cache Parquet cũ vẫn được load → `shape mismatch` lúc predict. Không có cơ chế phát hiện.

**Fix — Schema Hash Registry:**

```python
# src/strategy/feature_engineer.py — Thêm vào cuối hàm build_*_dataset()

import hashlib, json, os

SCHEMA_VERSION_FILE = "cache/_schema_version.json"

def _get_schema_hash(df: pd.DataFrame) -> str:
    """Hash của schema = tên cột + dtype + thứ tự."""
    schema_str = "|".join(f"{c}:{df[c].dtype}" for c in sorted(df.columns))
    return hashlib.md5(schema_str.encode()).hexdigest()[:8]

def _validate_cache_schema(cache_path: str, current_df: pd.DataFrame) -> bool:
    """
    So sánh schema của cache file với schema hiện tại.
    Nếu khác → trả về False → caller phải rebuild.
    """
    current_hash = _get_schema_hash(current_df)
    registry_path = SCHEMA_VERSION_FILE

    if not os.path.exists(registry_path):
        return False   # Chưa có registry → rebuild

    with open(registry_path) as f:
        registry = json.load(f)

    cache_key = os.path.basename(cache_path)
    cached_hash = registry.get(cache_key, "")
    return cached_hash == current_hash

def _register_cache_schema(cache_path: str, df: pd.DataFrame):
    """Ghi hash của schema vào registry sau khi save cache."""
    registry_path = SCHEMA_VERSION_FILE
    registry = {}
    if os.path.exists(registry_path):
        with open(registry_path) as f:
            registry = json.load(f)

    cache_key = os.path.basename(cache_path)
    registry[cache_key] = {
        "hash":       _get_schema_hash(df),
        "n_cols":     len(df.columns),
        "columns":    df.columns.tolist(),
        "updated_at": str(pd.Timestamp.now()),
    }
    with open(registry_path, "w") as f:
        json.dump(registry, f, indent=2)

# Pattern sử dụng trong build_dataset():
def build_dataset(cls, use_cache=True, ...):
    cache_path = "cache/match2_features.parquet"

    if use_cache and os.path.exists(cache_path):
        cached_df = pd.read_parquet(cache_path)
        if cls._validate_cache_schema(cache_path, cached_df):
            return cached_df   # Schema OK, dùng cache
        else:
            import logging
            logging.warning(f"Schema drift detected for {cache_path}. Rebuilding cache...")
            os.remove(cache_path)   # Xóa cache cũ

    df = cls._build_fresh(...)   # Rebuild
    cls._register_cache_schema(cache_path, df)
    df.to_parquet(cache_path, index=False)
    return df
```

---

### DL-2 🔴 OOS Audit JSONL — Thiếu Integrity Check

**Vấn Top:** Nếu quá trình ghi bị ngắt (server crash giữa chừng), file `.jsonl` bị truncate → `read_oos_audit()` parse im lặng, PnL sai mà không có warning.

**Fix — Header Record + Checksum:**

```python
# Trong _save_champion_with_audit() — ghi header record đầu tiên:

def _save_champion_with_audit(self, oos_pnl, oos_log, gene):
    # ... code hiện tại ...

    audit_path = f"{base}_oos_audit.jsonl"
    allocated_trades = [t for t in oos_log if t.get("allocated")]
    total_pnl_check  = sum(t.get("pnl", 0) for t in oos_log)

    with open(audit_path, "w", encoding="utf-8") as f:
        # Dòng 1: Header/metadata để validate khi đọc
        header = {
            "_type":              "AUDIT_HEADER",
            "schema_version":     "v2.0",
            "n_rows_expected":    len(oos_log),
            "n_bets_expected":    len(allocated_trades),
            "total_pnl_expected": total_pnl_check,
            "stream":             self.stream_name,
            "created_at":         str(pd.Timestamp.now()),
        }
        f.write(json.dumps(header, ensure_ascii=False) + "\n")
        # Dòng 2+: Trade records
        for trade in oos_log:
            f.write(json.dumps(trade, ensure_ascii=False) + "\n")

# Trong read_oos_audit() — validate khi đọc:

def read_oos_audit(champion_json_path: str) -> dict:
    audit_path = champion_json_path.replace(".json", "_oos_audit.jsonl")
    if not os.path.exists(audit_path):
        return {"error": "Legacy champion — chưa có OOS audit.", "wfo_certified": False}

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

    # Validate integrity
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

    # ... phần tính toán stats giữ nguyên từ WFO v2.0 ...
```

---

### DL-3 🟠 Parquet Partitioning — Cần Viết Đúng Format

**Vấn Top:** `pd.read_parquet(filters=[date_range])` chỉ hoạt động khi file được viết với `partition_cols`. Nếu viết sai → lazy loading load toàn bộ 3.65M dòng → OOM.

**Fix — Partitioned Write/Read Pattern:**

```python
# === WRITE — Khi build_3digit_dataset() save cache ===
def _save_partitioned_parquet(df: pd.DataFrame, base_dir: str):
    """
    Ghi Parquet partitioned theo year.
    Yêu cầu: df có cột 'date' dạng string 'YYYY-MM-DD'.
    """
    df = df.copy()
    df["year"] = pd.to_datetime(df["date"]).dt.year.astype("int16")
    df.to_parquet(
        base_dir,
        partition_cols=["year"],
        engine="pyarrow",
        index=False,
        # Tối ưu compression cho float32
        compression="snappy",
        # Cho phép overwrite partition cụ thể
        existing_data_behavior="overwrite_or_ignore",
    )
    # Ví dụ output:
    # cache/3digit/year=2022/part-0.parquet   (~48MB)
    # cache/3digit/year=2023/part-0.parquet   (~50MB)


# === READ — Khi WFO fold cần load 1 block ===
def _load_training_block(base_dir: str, start_date: str, end_date: str) -> pd.DataFrame:
    """
    Lazy load chỉ đúng date range cần thiết.
    Với pyarrow partitioned parquet: chỉ đọc partition files liên quan.
    """
    start_year = int(start_date[:4])
    end_year   = int(end_date[:4])

    return pd.read_parquet(
        base_dir,
        engine="pyarrow",
        filters=[
            ("year",  ">=", start_year),
            ("year",  "<=", end_year),
            ("date",  ">=", start_date),
            ("date",  "<=", end_date),
        ],
    )
    # Với fold train 2016-2023: đọc ~7 partitions × 50MB = 350MB float32
    # Thay vì load toàn bộ 3.65M dòng = ~440MB


# === Float32 Cast — BẮT BUỘC khi build ===
FLOAT_COLS = [c for c in df.columns
              if c not in {"date", "number_3d", "center", "last2",
                           "is_top3", "match3_hits", "year"}]
df[FLOAT_COLS] = df[FLOAT_COLS].astype("float32")
# Tiết kiệm: float64 (8 bytes) → float32 (4 bytes) = -50% RAM
```

---

### DL-4 🟠 Optuna DB — 1 DB Per Stream (Thay Vì Shared)

**Vấn Top:** Shared `optuna_wfo.db` + parallel training → `SQLITE_BUSY` error.

**Fix:**

```python
# Trong run_infinite_loop() — sửa storage path:

# TRƯỚC (shared, unsafe):
study = optuna.create_study(
    storage="sqlite:///models/optuna_wfo.db",
    ...
)

# SAU (per-stream, safe):
db_path = f"models/optuna_wfo_{self.stream_name}.db"
study = optuna.create_study(
    storage=f"sqlite:///{db_path}",
    study_name=f"wfo_{self.stream_name}_fold{fold.fold_id}",
    load_if_exists=True,
)

# Ưu điểm:
# - Mỗi stream (match2, top2, combo2...) có DB riêng
# - Parallel training OK: n_jobs=1 trong study.optimize()
#   nhưng nhiều stream có thể chạy đồng thời
# - Dễ debug: optuna-dashboard --storage sqlite:///models/optuna_wfo_match2.db
# - Dễ cleanup: xóa optuna_wfo_top3.db để reset chỉ Top3
```

---

### DL-5 🟠 Warm Start .pkl — Version Compatibility Metadata

**Vấn Top:** `pickle.load()` crash nếu XGBoost version thay đổi.

**Fix — PKL Metadata + Fallback:**

```python
# Lưu kèm metadata khi save .pkl:
import xgboost as xgb, sklearn, pickle, json

def _save_warm_start_checkpoint(self, pkl_path: str):
    """Lưu .pkl kèm metadata để detect version mismatch."""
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
            "n_features":     self.model.n_features_in_ if hasattr(self.model, 'n_features_in_') else None,
        }, f, indent=2)


# Load với fallback trong daily_top_k_updater.py:
def _load_warm_start(stream: str, module: str):
    pkl_path  = f"cache/models/{module}_{stream}_latest.pkl"
    meta_path = pkl_path.replace(".pkl", "_pkl_meta.json")

    if not os.path.exists(pkl_path):
        return None   # No checkpoint, train from scratch

    # Check version compatibility
    if os.path.exists(meta_path):
        with open(meta_path) as f:
            meta = json.load(f)
        if meta.get("xgb_version") != xgb.__version__:
            logger.warning(
                f"⚠️  PKL version mismatch: saved={meta['xgb_version']}, "
                f"current={xgb.__version__}. Falling back to champion .json"
            )
            # Fallback: Load từ champion .json (không có warm start state)
            champion_files = sorted(glob.glob(
                f"models_champion/MB_{module}_{stream}_win_*.json"
            ), key=..., reverse=True)
            if champion_files:
                model = xgb.XGBClassifier()
                model.load_model(champion_files[0])
                return model
            return None

    try:
        with open(pkl_path, "rb") as f:
            return pickle.load(f)
    except Exception as e:
        logger.error(f"PKL load failed: {e}. Starting fresh.")
        return None
```

---

### DL-6 🟡 Unified Signal Export (Backtest + Live) cho ML/Quant

**Vấn Top:** Backtest signals (OOS audit) và Live production signals (ModelSignal SQLite) không có cách join để phân tích PnL attribution.

**Fix — `export_quant_pack.py` (File mới):**

```python
# src/scripts/export_quant_pack.py
"""
Weekly job: Export tất cả signals (backtest + live) ra Parquet chuẩn hóa.
Chạy mỗi Chủ Nhật hoặc sau mỗi champion mới.
"""

import pandas as pd
import glob, json, os
import sqlite3

EXPORT_BASE = "exports/signals_unified"
CATALOG_PATH = "exports/signals_unified/_catalog.json"


def load_oos_signals(stream: str) -> pd.DataFrame:
    """Load toàn bộ OOS backtest signals từ tất cả champion audit logs."""
    records = []
    for audit_path in glob.glob(f"models_champion/MB_*_{stream}_win_*_oos_audit.jsonl"):
        champion_name = os.path.basename(audit_path).replace("_oos_audit.jsonl", "")
        # Đọc threshold file để lấy train_end_date
        threshold_path = audit_path.replace("_oos_audit.jsonl", "_threshold.json")
        threshold_meta = {}
        if os.path.exists(threshold_path):
            with open(threshold_path) as f:
                threshold_meta = json.load(f)

        with open(audit_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                t = json.loads(line)
                if t.get("_type") == "AUDIT_HEADER":
                    continue
                records.append({
                    "signal_id":      f"{stream}_{t['date']}_{t.get('number','')}",
                    "date":           t["date"],
                    "stream":         stream,
                    "module":         champion_name.split("_")[1],   # m1, m2...
                    "number":         str(t.get("number", "")),
                    "signal_source":  "oos_backtest",
                    "fold_id":        t.get("fold_id", 0),
                    "proba":          t.get("proba", 0.0),
                    "threshold":      t.get("threshold", 0.0),
                    "allocated":      t.get("allocated", False),
                    "allocation_pct": 0.0,   # Backtest không có Kelly allocation
                    "hit":            t.get("hit", False),
                    "hit_type":       stream if t.get("hit") else "miss",
                    "pnl_units":      int(t.get("pnl", 0)),
                    "pnl_pct":        0.0,   # Cần bankroll để tính
                    "proba_rank":     0.0,   # TODO: tính percentile trong ngày
                    "champion_name":  champion_name,
                    "train_end_date": threshold_meta.get("best_gene", {}).get("train_end", ""),
                    "feature_version":"unknown",   # TODO: từ lineage
                    "created_at":     str(pd.Timestamp.now()),
                })

    return pd.DataFrame(records) if records else pd.DataFrame()


def load_live_signals(stream: str, db_path: str = "db/dinhso.sqlite") -> pd.DataFrame:
    """Load production signals từ ModelSignal SQLite table."""
    if not os.path.exists(db_path):
        return pd.DataFrame()

    conn = sqlite3.connect(db_path)
    query = f"""
        SELECT
            date, stream, module, number,
            'live_production' as signal_source,
            0 as fold_id,
            proba, threshold, allocated, allocation_pct,
            hit, hit_type, pnl_units, pnl_pct,
            champion_name, created_at
        FROM model_signals
        WHERE stream = '{stream}'
        ORDER BY date
    """
    try:
        df = pd.read_sql_query(query, conn)
    except Exception as e:
        df = pd.DataFrame()
    conn.close()
    return df


def export_unified_signals(streams: list = None):
    """
    Main export function.
    Merge backtest + live signals cho mỗi stream → Parquet partitioned.
    """
    if streams is None:
        streams = ["match2", "top2", "combo2", "top3", "match3"]

    catalog = {"streams": {}, "exported_at": str(pd.Timestamp.now())}

    for stream in streams:
        print(f"Exporting {stream}...")
        df_oos  = load_oos_signals(stream)
        df_live = load_live_signals(stream)

        if df_oos.empty and df_live.empty:
            print(f"  No data for {stream}, skipping.")
            continue

        df_all = pd.concat([df_oos, df_live], ignore_index=True)
        df_all["year"] = pd.to_datetime(df_all["date"]).dt.year.astype("int16")

        # Cast dtypes
        float_cols = ["proba", "threshold", "allocation_pct", "pnl_pct", "proba_rank"]
        for c in float_cols:
            if c in df_all.columns:
                df_all[c] = df_all[c].astype("float32")

        cat_cols = ["stream", "module", "signal_source", "hit_type"]
        for c in cat_cols:
            if c in df_all.columns:
                df_all[c] = df_all[c].astype("category")

        # Export partitioned by stream + year
        out_path = f"{EXPORT_BASE}/stream={stream}"
        os.makedirs(out_path, exist_ok=True)
        df_all.to_parquet(
            out_path,
            partition_cols=["year"],
            engine="pyarrow",
            index=False,
            compression="snappy",
            existing_data_behavior="overwrite_or_ignore",
        )

        catalog["streams"][stream] = {
            "n_rows":     len(df_all),
            "n_oos":      len(df_oos),
            "n_live":     len(df_live),
            "date_range": f"{df_all['date'].min()} → {df_all['date'].max()}",
            "total_pnl":  int(df_all["pnl_units"].sum()),
        }
        print(f"  ✅ {stream}: {len(df_all)} rows exported")

    # Update catalog
    os.makedirs(os.path.dirname(CATALOG_PATH), exist_ok=True)
    with open(CATALOG_PATH, "w") as f:
        json.dump(catalog, f, indent=2)
    print(f"\n✅ Catalog updated: {CATALOG_PATH}")


# Quick-load helper cho Quant/ML research:
def load_signals_for_research(
    stream: str = "match2",
    start_year: int = 2022,
    signal_source: str = None,    # None = all, "oos_backtest", "live_production"
) -> pd.DataFrame:
    """
    Helper đơn giản cho Quant analysis.
    Usage:
        df = load_signals_for_research("match2", start_year=2023)
        df.groupby("allocated")["hit"].mean()   # Win rate by allocation decision
    """
    filters = [("year", ">=", start_year)]
    if signal_source:
        filters.append(("signal_source", "==", signal_source))

    return pd.read_parquet(
        f"{EXPORT_BASE}/stream={stream}",
        filters=filters,
        engine="pyarrow",
    )


if __name__ == "__main__":
    export_unified_signals()
```

---

### DL-7 🟡 Data Lineage trong `_threshold.json`

**Thêm lineage block để track mọi artifact về nguồn gốc:**

```python
# Trong _save_champion_with_audit() — mở rộng threshold.json:

with open(f"{base}_threshold.json", "w") as f:
    json.dump({
        # Existing fields
        "threshold_pct":  gene.get("threshold_pct", 85),
        "best_gene":      gene,
        "oos_pnl":        int(oos_pnl),
        "wfo_certified":  True,

        # === NEW: Data Lineage ===
        "lineage": {
            "data_hash":          _get_schema_hash(df_full),   # Hash của feature schema
            "n_training_rows":    len(df_full),
            "train_date_range":   f"{df_full['date'].min()} → {df_full['date'].max()}",
            "n_folds":            len(folds),
            "feature_version":    "v2.0",   # Bump khi feature_engineer thay đổi
            "xgb_version":        xgb.__version__,
            "trained_at":         str(pd.Timestamp.now()),
            "champion_path":      f"{base}.json",
        },

        # === NEW: Aggregate Stats ===
        "n_trades":       len([t for t in oos_log if t.get("allocated")]),
        "win_rate":       round(
            len([t for t in oos_log if t.get("hit") and t.get("allocated")]) /
            max(len([t for t in oos_log if t.get("allocated")]), 1) * 100, 2
        ),
    }, f, indent=2)
```

---

## 📋 PHẦN 3: SCHEMA CHUẨN HÓA CHO QUANT RESEARCH

### `signals_unified` — Unified Signal Table

| Column | Dtype | Ví dụ | Mô tả |
|---|---|---|---|
| `signal_id` | str | `match2_20260628_23` | Unique ID |
| `date` | date | `2026-06-28` | Ngày tín hiệu |
| `stream` | category | `match2\|top3\|...` | Loại stream |
| `module` | category | `m1\|m2\|m3` | Module |
| `number` | str | `23\|423` | Số dự báo |
| `signal_source` | category | `oos_backtest\|live_production` | Nguồn |
| `fold_id` | int8 | `1-5` | WFO fold (0 = live) |
| `proba` | float32 | `0.1823` | Raw model probability |
| `threshold` | float32 | `0.1200` | Threshold dùng để allocate |
| `allocated` | bool | `True` | Có đặt lệnh không |
| `allocation_pct` | float32 | `1.23` | % bankroll (Kelly) |
| `hit` | bool | `True` | Kết quả |
| `hit_type` | category | `top2\|match2\|miss` | Loại Hit |
| `pnl_units` | int32 | `57000` | PnL tuyệt đối (VND) |
| `pnl_pct` | float32 | `0.0123` | PnL % bankroll |
| `proba_rank` | float32 | `0.95` | Percentile trong ngày |
| `champion_name` | str | `MB_m1_match2_win_4521` | Champion đã dùng |
| `train_end_date` | date | `2025-05-12` | Train cutoff của champion |
| `feature_version` | str | `v2.0` | Version của feature engineering |
| `created_at` | datetime | `2026-06-28T19:56:00` | Thời điểm tạo signal |

**Partitioning:** `stream={stream}/year={year}/signals.parquet`

**Size estimate:** `~10K signals/năm × 18 streams = 180K rows/năm ≈ 8MB/năm`

---

## 🗓️ PHẦN 4: TASK BỔ SUNG VÀO WFO SPRINT

| Task | File | Ưu tiên | Khi nào |
|---|---|---|---|
| DL-1: Schema Hash Registry | `feature_engineer.py` | 🔴 HIGH | Cùng TASK 2 |
| DL-2: JSONL Integrity Header | `base_stream_trainer.py` | 🔴 HIGH | Cùng TASK 3 |
| DL-3: Partitioned Parquet Write | `feature_engineer.py` | 🟠 MEDIUM | Cùng TASK 2 |
| DL-4: 1 Optuna DB per stream | `base_stream_trainer.py` | 🟠 MEDIUM | Cùng TASK 2 |
| DL-5: PKL version metadata | `base_stream_trainer.py` | 🟠 MEDIUM | Cùng TASK 3 |
| DL-6: `export_quant_pack.py` | `src/scripts/` file mới | 🟡 LOW | Sau DOD |
| DL-7: Lineage trong threshold.json | `base_stream_trainer.py` | 🟡 LOW | Cùng TASK 3 |

---

## ✅ PHẦN 5: DEFINITION OF DONE — DATA LAYER

Bổ sung vào DOD chính của WFO Sprint v2.0:

- [ ] `cache/_schema_version.json` tồn tại và có hash cho mỗi stream cache
- [ ] Cache Parquet được ghi với `partition_cols=['year']` — verify với `pd.read_parquet(..., filters=[('year', '>=', 2024)])` không load data 2016-2023
- [ ] `_oos_audit.jsonl` dòng đầu là `{"_type": "AUDIT_HEADER", "n_rows_expected": N, ...}`
- [ ] `read_oos_audit()` raise/return error nếu row count không khớp header
- [ ] `cache/models/*_pkl_meta.json` tồn tại cạnh mỗi `.pkl`
- [ ] `models/optuna_wfo_{stream}.db` — mỗi stream có file riêng
- [ ] `python src/scripts/export_quant_pack.py` chạy thành công, tạo `exports/signals_unified/`
- [ ] `load_signals_for_research("match2")` trả về DataFrame với đủ columns trong schema

---
*Phụ lục Data Layer — Hội Đồng Kỹ Thuật — 2026-06-30*
