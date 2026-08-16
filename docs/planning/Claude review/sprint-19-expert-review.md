# Sprint 19 — Phân Tích Chuyên Sâu & Top Xuất Cải Tiến Toàn Diện
*Hội đồng chuyên gia: ML Engineer · MLOps Architect · Quantitative Analyst*
*Phiên bản: 1.0 — Đánh giá Sprint 19 VLTK MLOps Auto-Rolling Pipeline*

---

## Mục lục

1. [Tổng quan đánh giá](#1-tổng-quan-Allocate-giá)
2. [Điểm mạnh của Plan hiện tại](#2-điểm-mạnh)
3. [Câu hỏi 1 — Portfolio Allocator & PnL tối đa](#3-câu-hỏi-1--portfolio-allocator)
4. [Câu hỏi 2 — Meta-Evolution Module (Ensemble of Ensembles)](#4-câu-hỏi-2--meta-evolution-module)
5. [Câu hỏi 3 — Data Split 5+5 năm & Hard-Block Partition](#5-câu-hỏi-3--data-split-55-năm)
6. [Câu hỏi 4 — Trí nhớ, tránh chạy lại & Báo cáo kết quả](#6-câu-hỏi-4--trí-nhớ-và-báo-cáo)
7. [3 Lỗ hổng Blocking từ phân tích kiến trúc](#7-3-lỗ-hổng-blocking)
8. [Kiến trúc tổng thể Top xuất (v2.0)](#8-kiến-trúc-tổng-thể-v20)
9. [Thứ tự thực hiện Sprint 19](#9-thứ-tự-thực-hiện)
10. [Code snippets tham khảo](#10-code-snippets)

---

## 1. Tổng quan đánh giá

Plan Sprint 19 thể hiện tư duy hệ thống đáng kể — hiếm thấy ở một project cá nhân. Các điểm nổi bật gồm: nhận thức về Data Leakage, phân tách Module 1 / Module 2 theo triết lý tín hiệu, và việc duy trì Baseline Non-ML để làm hệ quy chiếu.

Tuy nhiên, qua 4 câu hỏi kiểm tra, hội đồng xác định **4 khoảng trống lớn** chưa được Plan hiện tại giải quyết:

| # | Khoảng trống | Mức độ | Trạng thái trong Plan |
|---|---|---|---|
| 1 | Portfolio Allocator chưa có feedback loop | Quan trọng | Top cập nhưng thiếu cơ chế cụ thể |
| 2 | Meta-Evolution Module (học từ 3 module) | Chiến lược | Chưa có |
| 3 | Hard-Block 5 năm thực hành ở code level | Blocking | Chưa có |
| 4 | Caching kết quả, tránh retrain, Báo cáo | MLOps | Chưa có |

---

## 2. Điểm mạnh

- **Random Block Subsampling:** Đúng hướng để chống Concept Drift và Lookahead Bias.
- **Kiến trúc 2 Module tách biệt:** Module 1 (thuần túy) và Module 2 (Autoregressive Seed) — tránh trộn lẫn triết lý tín hiệu.
- **6 Sub-stream Targets:** Xuất xác suất riêng cho từng nhánh thay vì 1 xác suất chung là bước tiến chất lượng.
- **EV + Fractional Kelly:** Nền tảng phân bổ vốn đúng nguyên tắc.
- **Baseline riêng biệt:** Tiêu chuẩn Data Science chuyên nghiệp — không có Baseline thì không chứng minh được ML có giá trị thêm vào.

---

## 3. Câu hỏi 1 — Portfolio Allocator

### Đánh giá

Plan Top cập `module1_allocator.py` với EV + Fractional Kelly. Tuy nhiên **còn thiếu 3 thành phần quan trọng**:

**a) Feedback Loop — Cập nhật trọng số sau mỗi ngày thực tế**

Sau khi Allocator phân bổ vốn và có kết quả thực tế (Hit/trật), trọng số của từng nhánh phải được điều chỉnh. Plan hiện tại im lặng về điều này.

Top xuất: Thêm cơ chế `rolling_weight_updater` — sau mỗi ngày, tính lại `recent_roi_7d` cho từng nhánh và điều chỉnh hệ số multiplier trong Kelly.

**b) Correlation Penalty giữa các nhánh**

Nếu Match 2 và Top 2 cùng Hit hoặc cùng trật một lúc (tương quan cao), việc đặt cả hai là tăng rủi ro chứ không phải đa dạng hóa. Allocator cần tính ma trận tương quan lịch sử và penalize các nhánh có correlation > 0.7.

**c) Hard Cap và Drawdown Protection**

Kelly thuần không có giới hạn drawdown. Cần thêm: nếu tổng thua liên tiếp >= N ngày, tự động giảm stake xuống mức tối thiểu cho đến khi có tín hiệu phục hồi.

### Cấu trúc Top xuất cho `module1_allocator.py`

```python
class PortfolioAllocator:
    """
    Inputs:
        probas: dict — {'match2': 0.62, 'top2': 0.45, ...}
        payout_config: dict — {'match2': 2.1, 'top2': 3.8, ...}
        recent_history: DataFrame — 30 ngày gần nhất, kết quả thực tế

    Outputs:
        allocations: dict — {'match2': 0.08, 'top2': 0.0, ...}  # % vốn
        rationale: dict — EV, Kelly fraction, correlation flag
    """

    def compute_ev(self, proba, payout, cost=1.0):
        return (proba * payout) - cost

    def fractional_kelly(self, proba, payout, fraction=0.25):
        # fraction=0.25 = 1/4 Kelly cho model chưa live-tested
        b = payout - 1
        kelly = (b * proba - (1 - proba)) / b
        return max(0, kelly * fraction)

    def apply_correlation_penalty(self, allocations, corr_matrix, threshold=0.7):
        # Giảm allocation của nhánh có correlation cao với nhánh đã được chọn
        ...

    def apply_drawdown_protection(self, allocations, consecutive_losses):
        if consecutive_losses >= 5:
            return {k: v * 0.3 for k, v in allocations.items()}
        return allocations

    def update_rolling_weights(self, recent_history):
        # Tính ROI 7 ngày gần nhất cho từng nhánh
        # Điều chỉnh multiplier: nhánh đang hot (+ROI) tăng nhẹ, ngược lại
        ...
```

---

## 4. Câu hỏi 2 — Meta-Evolution Module

### Đánh giá

Ý tưởng "ML tiến hóa sinh ra module mới học từ 3 module kia" là kiến trúc **Stacked Generalization (Stacking)** — một kỹ thuật Ensemble Learning tiêu chuẩn. Hoàn toàn khả thi và phù hợp với bài toán này.

### Kiến trúc Top xuất: Module 4 — Meta-Evolution Learner

```
Module 1 (thuần túy)     → 6 probas → ┐
Module 2 (Autoregressive) → 6 probas → ├──► [Module 4: Meta-Evolution XGBoost] ──► Final Signal
Module 3 (tương lai)     → 6 probas → ┘
                                        ↑
                              Học từ kết quả thực tế của 3 module
```

**Nguyên lý hoạt động:**

- **Level-0 Learners:** 3 module (mỗi module xuất 6 xác suất = 18 features tổng).
- **Level-1 Meta-Learner (Module 4):** Một XGBoost huấn luyện trên 18 xác suất đầu ra của 3 module + thêm các meta-features như "Module nào đang có win-streak 7 ngày", "Module nào gần đây vừa trải qua drawdown".
- **Cơ chế tiến hóa:** Mỗi tuần, Module 4 được retrain trên rolling window 90 ngày gần nhất. Nếu một module đang underperform, Module 4 tự động học cách giảm trọng số của nó.

### Tránh Target Leakage trong Stacking

Khi train Module 4, **không được dùng xác suất của Level-0 trên chính tập train đó**. Phải dùng **Out-of-Fold predictions**:

```python
# Cách ĐÚNG — dùng Out-of-Fold predictions
from sklearn.model_selection import KFold

kf = KFold(n_splits=5, shuffle=False)  # shuffle=False vì time series
meta_features = np.zeros((len(X_train), 18))  # 3 modules × 6 streams

for fold, (train_idx, val_idx) in enumerate(kf.split(X_train)):
    # Train từng module trên fold train
    m1.fit(X_train[train_idx])
    # Predict trên fold val — đây là Out-of-Fold
    meta_features[val_idx, 0:6] = m1.predict_proba(X_train[val_idx])
    # Tương tự với module 2, 3...

# Dùng meta_features (OOF) để train Module 4
module4.fit(meta_features, y_train)
```

### Meta-Features bổ sung cho Module 4

Ngoài 18 xác suất từ 3 module, bơm thêm:

| Feature | Mô tả | Ý nghĩa |
|---|---|---|
| `m1_win_streak_7d` | Số ngày Hit liên tiếp gần nhất của Module 1 | Module đang "nóng" |
| `m2_drawdown_14d` | Drawdown tích lũy 14 ngày của Module 2 | Module đang "lạnh" |
| `module_agreement` | Số module cùng chỉ cùng 1 hướng | Tín hiệu đồng thuận |
| `best_module_30d` | Module có ROI cao nhất 30 ngày gần nhất | Bối cảnh thị trường |

---

## 5. Câu hỏi 3 — Data Split 5+5 năm

### Đánh giá

Plan Top cập việc dùng 5 năm random để backtest và 5 năm còn lại để "chạy thực tế". Tuy nhiên **chưa có cơ chế hard-block ở code level** — chỉ là quy ước bằng lời. Điều này nguy hiểm vì:

- Khi debug, dễ vô tình in ra toàn bộ DataFrame bao gồm cả partition thực hành.
- Rolling features tính trên toàn bộ df sẽ vô tình dùng data từ 5 năm bị khóa.
- Không có log nào xác nhận model chưa từng thấy data này.

### Thiết kế Hard-Block Partition

**Cấu trúc file Top xuất:**

```
data/
├── partition_manifest.json          # Khai báo rõ ngày boundary
├── train_pool/                      # 5 năm ML được phép dùng (đã biết)
│   └── YYYY-MM-DD.parquet
├── holdout_live/                    # 5 năm KHÓA — ML không được đụng
│   └── YYYY-MM-DD.parquet          # Chỉ đọc khi "chạy thực tế" có giám sát
└── .partition_lock                  # File lock — xem bên dưới
```

**`partition_manifest.json`:**

```json
{
  "train_pool_start": "2014-01-01",
  "train_pool_end":   "2018-12-31",
  "holdout_live_start": "2019-01-01",
  "holdout_live_end":   "2023-12-31",
  "created_at": "2024-01-15T08:00:00",
  "locked": true,
  "lock_reason": "Sprint 19 — Holdout partition sealed before any ML training"
}
```

**DataLoader với Partition Guard:**

```python
class PartitionGuardedLoader:
    """
    Bất kỳ code nào cố load data từ holdout_live trong context ML
    sẽ bị raise PartitionViolationError — không chỉ warning.
    """

    def __init__(self, manifest_path: str):
        with open(manifest_path) as f:
            self.manifest = json.load(f)
        self._ml_mode = True  # Mặc định: ML mode = khóa holdout

    def load(self, start_date: str, end_date: str) -> pd.DataFrame:
        if self._ml_mode and self._overlaps_holdout(start_date, end_date):
            raise PartitionViolationError(
                f"BLOCKED: Attempted to load holdout data ({start_date} → {end_date}) "
                f"in ML mode. Call loader.unlock_for_live_evaluation() first."
            )
        return self._load_raw(start_date, end_date)

    def unlock_for_live_evaluation(self, reason: str):
        """
        Chỉ gọi khi chạy đánh giá thực tế có giám sát — phải truyền reason.
        Tự động log vào audit trail.
        """
        self._ml_mode = False
        self._log_audit(f"PARTITION UNLOCKED: {reason}")

    def _overlaps_holdout(self, start, end) -> bool:
        holdout_start = self.manifest['holdout_live_start']
        return end >= holdout_start

    def _log_audit(self, message: str):
        with open('logs/partition_audit.log', 'a') as f:
            f.write(f"{datetime.now().isoformat()} | {message}\n")
```

### Cơ chế Random Block Subsampling trên train_pool

Trên 5 năm train_pool, áp dụng Block Subsampling đúng cách:

```python
def random_block_split(df: pd.DataFrame,
                       train_ratio: float = 0.7,
                       block_size_days: int = 30,
                       random_seed: int = 42) -> tuple:
    """
    Lấy ngẫu nhiên các khối 30 ngày làm train/holdout.
    Đảm bảo không có block nào vừa nằm trong train vừa nằm trong holdout.
    """
    np.random.seed(random_seed)
    dates = pd.to_datetime(df['date'].unique())
    blocks = [dates[i:i+block_size_days]
              for i in range(0, len(dates), block_size_days)]

    np.random.shuffle(blocks)
    n_train_blocks = int(len(blocks) * train_ratio)

    train_dates = set(np.concatenate(blocks[:n_train_blocks]))
    holdout_dates = set(np.concatenate(blocks[n_train_blocks:]))

    # Đảm bảo không overlap
    assert len(train_dates & holdout_dates) == 0, "Block overlap detected!"

    return df[df['date'].isin(train_dates)], df[df['date'].isin(holdout_dates)]
```

---

## 6. Câu hỏi 4 — Trí nhớ, tránh chạy lại & Báo cáo

### Đánh giá

Plan hiện tại hoàn toàn chưa Top cập 3 mảng này. Đây là gap MLOps lớn nhất còn lại.

### 6.1 — Trí nhớ Pipeline (Caching & Incremental)

**Vấn Top:** Mỗi lần chạy `backtest_portfolio.py`, toàn bộ Feature Engineering và train đều chạy lại từ đầu — tốn hàng giờ trên SER8.

**Giải pháp: Feature Cache + Incremental Training**

```
cache/
├── features/
│   ├── features_20140101_20181231_v3.parquet    # hash của feature config
│   └── features_manifest.json                   # config → file mapping
├── models/
│   ├── m1_match2_20240115_auc0.587.pkl
│   ├── m1_match2_latest.pkl                     # symlink → best model
│   └── model_registry.json
└── backtest_results/
    ├── baseline_block42_seed123.json            # hash của (mode, seed, dates)
    └── ml_driven_block42_seed123.json
```

**Feature Cache Manager:**

```python
class FeatureCacheManager:
    def get_or_compute(self, config: dict, date_range: tuple) -> pd.DataFrame:
        cache_key = self._hash(config, date_range)
        cache_path = f"cache/features/features_{cache_key}.parquet"

        if Path(cache_path).exists():
            print(f"[CACHE HIT] Loading features from {cache_path}")
            return pd.read_parquet(cache_path)

        print(f"[CACHE MISS] Computing features for {date_range}...")
        df = self._compute_features(config, date_range)
        df.to_parquet(cache_path, index=False)
        return df

    def _hash(self, config: dict, date_range: tuple) -> str:
        import hashlib, json
        content = json.dumps({'config': config, 'range': date_range}, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()[:12]
```

**Incremental Model Training:**

Thay vì retrain toàn bộ mỗi đêm, chỉ train thêm trên data mới:

```python
def incremental_train(model_path: str, new_data: pd.DataFrame):
    """
    XGBoost hỗ trợ xgb_model parameter để tiếp tục train.
    Chỉ train thêm 50 trees thay vì 300 trees từ đầu.
    """
    existing_model = xgb.Booster(model_file=model_path)
    dtrain = xgb.DMatrix(new_data[features], label=new_data[target])

    updated_model = xgb.train(
        params={'n_estimators': 50, ...},
        dtrain=dtrain,
        xgb_model=existing_model,    # Tiếp tục từ model cũ
        num_boost_round=50
    )
    return updated_model
```

### 6.2 — Tránh chạy lại Backtest

Backtest chạy xong phải được hash và lưu cache. Lần sau nếu cùng config + cùng random seed + cùng data → load kết quả ngay.

```python
def run_backtest_cached(mode: str, seed: int, date_range: tuple) -> dict:
    cache_key = f"{mode}_seed{seed}_{date_range[0]}_{date_range[1]}"
    cache_path = f"cache/backtest_results/{cache_key}.json"

    if Path(cache_path).exists():
        with open(cache_path) as f:
            result = json.load(f)
        print(f"[CACHE HIT] Backtest result loaded — PnL: {result['total_pnl']:,.0f} VND")
        return result

    result = _run_backtest_fresh(mode, seed, date_range)
    with open(cache_path, 'w') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return result
```

### 6.3 — Báo cáo kết quả chuẩn hóa

Top xuất một Report Schema thống nhất cho mọi lần chạy — đủ để so sánh giữa các Sprint.

**`BacktestReport` schema:**

```python
@dataclass
class BacktestReport:
    # Metadata
    sprint_id: str              # "sprint_19"
    run_timestamp: str          # ISO format
    mode: str                   # "baseline" | "ml_driven" | "meta_evolution"
    module: str                 # "module1" | "module2" | "module4"
    random_seed: int
    train_blocks: list          # Danh sách các block dates dùng để train
    holdout_blocks: list        # Danh sách các block dates dùng để test

    # Performance
    total_pnl: float            # VND
    win_rate: float             # 0.0 → 1.0
    roi_pct: float              # % return trên vốn
    max_drawdown: float         # % drawdown tối đa
    sharpe_ratio: float         # Nếu có đủ data
    avg_daily_pnl: float

    # Per-stream breakdown
    stream_pnl: dict            # {'match2': 12500, 'top2': -3000, ...}
    stream_win_rate: dict       # {'match2': 0.58, 'top2': 0.41, ...}
    stream_bet_count: dict      # Số lần đặt từng nhánh

    # Model quality
    model_auc: dict             # {'match2': 0.587, 'top2': 0.512, ...}
    feature_importances: dict   # Top 10 features

    # Comparison vs Baseline
    pnl_vs_baseline: float      # Chênh lệch so với baseline cùng period
    ml_alpha: float             # % alpha mà ML tạo ra so với Non-ML

    def to_markdown_summary(self) -> str:
        """In ra bảng tóm tắt markdown để paste vào Sprint report."""
        ...

    def save(self, output_dir: str = "reports/"):
        path = f"{output_dir}{self.sprint_id}_{self.mode}_{self.run_timestamp}.json"
        ...
```

**Bảng so sánh tự động (ví dụ output):**

```markdown
## Sprint 19 — Kết quả Backtest

| Metric            | Baseline (Non-ML) | ML Module 1 | ML Module 2 | Meta-Evolution |
|---|---|---|---|---|
| Total PnL (VND)   | -86,000           | +142,500    | +198,000    | +267,000       |
| Win Rate          | 43.2%             | 51.8%       | 53.4%       | 56.1%          |
| Max Drawdown      | -380,000          | -210,000    | -195,000    | -165,000       |
| Sharpe Ratio      | -0.32             | +0.61       | +0.74       | +0.89          |
| ML Alpha          | —                 | +228,500    | +284,000    | +353,000       |
| AUC (avg)         | —                 | 0.571       | 0.584       | 0.601          |
```

---

## 7. 3 Lỗ hổng Blocking

### ① Temporal Leakage trong Feature Engineering

**Vấn Top:** `df.rolling(30).mean()` tính từ đầu đến cuối DataFrame, sau đó mới split train/holdout. Với cách này, dòng ngày t=100 trong DataFrame đã chứa thông tin từ t=101..130 nếu DataFrame được sort ngược.

**Giải pháp bắt buộc — thêm `shift(1)` vào mọi rolling feature:**

```python
# SAI — Potential leakage
df['win_rate_30d'] = df['win'].rolling(30).mean()

# ĐÚNG — Shift đảm bảo ngày t chỉ thấy data đến t-1
df['win_rate_30d'] = df['win'].shift(1).rolling(30).mean()
df['dormancy_30d'] = df['appeared'].shift(1).rolling(30, min_periods=1).sum()
```

**Kiểm tra tự động:** Viết unit test xác nhận không có leakage:

```python
def test_no_temporal_leakage(df_features: pd.DataFrame):
    """
    Thêm một ngày 'fake' vào cuối với kết quả đặc biệt.
    Kiểm tra xem các ngày trước đó có bị ảnh hưởng không.
    """
    df_original = df_features.copy()
    df_with_fake = df_features.copy()
    df_with_fake.loc[df_with_fake.index[-1], 'win'] = 9999

    # Tái tính features
    df_recomputed = compute_features(df_with_fake)

    # Các hàng TRƯỚC ngày fake phải giống hệt
    assert (df_original.iloc[:-1] == df_recomputed.iloc[:-1]).all().all(), \
        "TEMPORAL LEAKAGE DETECTED — Features bị ảnh hưởng bởi tương lai!"
```

### ② Multi-output XGBoost — Chiến lược rõ ràng

6 nhánh có tần suất Hit rất khác nhau (Match 2 ~45% vs Combo 3 ~3%). Phải train 6 XGBoost độc lập với `scale_pos_weight` riêng:

```python
STREAM_CONFIGS = {
    'match2':  {'approx_pos_rate': 0.45, 'payout': 2.1},
    'match3':  {'approx_pos_rate': 0.15, 'payout': 5.8},
    'top2':    {'approx_pos_rate': 0.25, 'payout': 3.8},
    'top3':    {'approx_pos_rate': 0.08, 'payout': 11.2},
    'combo2':  {'approx_pos_rate': 0.12, 'payout': 6.5},
    'combo3':  {'approx_pos_rate': 0.03, 'payout': 25.0},
}

def train_stream_model(stream: str, X_train, y_train, X_val, y_val):
    pos = y_train.sum()
    neg = len(y_train) - pos
    spw = neg / pos  # scale_pos_weight

    model = XGBClassifier(
        n_estimators=500,
        scale_pos_weight=spw,
        eval_metric='auc',
        early_stopping_rounds=40,
        learning_rate=0.05,
        max_depth=4,           # Shallow — chống overfit với ít data
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42
    )
    model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
    return model
```

### ③ Model Registry — Không overwrite model tốt

```python
MODEL_REGISTRY_PATH = "cache/models/model_registry.json"
MIN_AUC_TO_PROMOTE = 0.52  # Threshold tối thiểu để promote model mới

def save_and_promote_model(model, module: str, stream: str,
                           X_holdout_30d, y_holdout_30d):
    today = datetime.now().strftime('%Y%m%d_%H%M')
    auc = roc_auc_score(y_holdout_30d,
                        model.predict_proba(X_holdout_30d)[:, 1])
    filename = f"cache/models/{module}_{stream}_{today}_auc{auc:.3f}.pkl"

    joblib.dump(model, filename)

    # Chỉ promote nếu đủ ngưỡng
    if auc >= MIN_AUC_TO_PROMOTE:
        latest_path = f"cache/models/{module}_{stream}_latest.pkl"
        shutil.copy(filename, latest_path)
        _update_registry(module, stream, filename, auc)
        logging.info(f"[PROMOTED] {stream} model — AUC={auc:.4f}")
    else:
        logging.warning(f"[NOT PROMOTED] {stream} model — AUC={auc:.4f} < {MIN_AUC_TO_PROMOTE}")

    # Dọn dẹp — giữ 7 bản gần nhất
    _cleanup_old_models(module, stream, keep=7)
```

---

## 8. Kiến trúc tổng thể v2.0

```
DATA LAYER
──────────────────────────────────────────────────────────────
  partition_manifest.json
  ├── train_pool/     [5 năm — ML được phép]
  │     └── PartitionGuardedLoader (raise error nếu vi phạm)
  └── holdout_live/   [5 năm — HARD LOCKED]

FEATURE ENGINEERING (với shift(1) anti-leakage)
──────────────────────────────────────────────────────────────
  FeatureCacheManager
  ├── Thống kê: dormancy, nhịp, tần suất
  ├── Vạn Lý: thiên can, địa chi, tiết khí (cyclical encoding)
  └── Seed Properties (Module 2 only): tính chất Top Prize t-1

ML LAYER — LEVEL 0
──────────────────────────────────────────────────────────────
  Module 1 (Thuần túy)          Module 2 (Autoregressive)
  ├── trainer_match2.py          ├── trainer_match2_m2.py
  ├── trainer_match3.py          ├── trainer_match3_m2.py
  ├── trainer_top2.py            ├── trainer_top2_m2.py
  ├── trainer_top3.py            ├── trainer_top3_m2.py
  ├── trainer_combo2.py          ├── trainer_combo2_m2.py
  └── trainer_combo3.py          └── trainer_combo3_m2.py
  
  Mỗi trainer → probas riêng (6 outputs/module)

PORTFOLIO ALLOCATOR (per Module)
──────────────────────────────────────────────────────────────
  module1_allocator.py / module2_allocator.py
  ├── Compute EV = (proba × payout) - cost
  ├── Fractional Kelly (1/4 fraction cho model mới)
  ├── Correlation Penalty (reduce if corr > 0.7)
  ├── Drawdown Protection (giảm stake sau 5 lần thua liên tiếp)
  └── Rolling Weight Update (điều chỉnh theo ROI 7 ngày thực tế)

ML LAYER — LEVEL 1 (Meta-Evolution)
──────────────────────────────────────────────────────────────
  Module 4 — Meta-Evolution XGBoost
  ├── Inputs: 12 probas (M1×6 + M2×6) + meta-features
  ├── Trained với Out-of-Fold predictions (không leakage)
  ├── Retrain rolling window 90 ngày mỗi tuần
  └── Output: final_signal + confidence_score

MLOps PIPELINE
──────────────────────────────────────────────────────────────
  nightly_maintenance.py (chạy sau Grading):
  ├── [1] Incremental train 6×2 + Module 4 models
  ├── [2] Validate AUC trên 30 ngày gần nhất
  ├── [3] Promote chỉ khi AUC >= threshold
  ├── [4] FastAPI hot-reload model_latest.pkl
  └── [5] Generate BacktestReport và append vào reports/

REPORTING
──────────────────────────────────────────────────────────────
  BacktestReport (chuẩn hóa):
  ├── PnL, Win Rate, Drawdown, Sharpe per stream
  ├── ML Alpha vs Baseline
  └── Markdown summary tự động
```

---

## 9. Thứ tự thực hiện Sprint 19

### Tuần 1 — Foundation (không thể bỏ qua)

- [ ] Tạo `partition_manifest.json` và `PartitionGuardedLoader`
- [ ] Kiểm tra toàn bộ Feature Engineering — thêm `shift(1)` vào mọi rolling feature
- [ ] Viết unit test `test_no_temporal_leakage()`
- [ ] Thiết lập Model Registry với versioning + promote gate

### Tuần 2 — 6 Trainers độc lập (Module 1)

- [ ] Tạo template trainer chung `base_stream_trainer.py`
- [ ] Implement 6 trainers Module 1 với `scale_pos_weight` riêng
- [ ] Validate AUC từng stream trên holdout 3 tháng
- [ ] Implement `module1_allocator.py` với EV + Kelly + Correlation Penalty

### Tuần 3 — Backtest + Portfolio

- [ ] Implement `FeatureCacheManager` và `run_backtest_cached()`
- [ ] Chạy Baseline backtest (Non-ML) → lưu kết quả
- [ ] Chạy ML-Driven backtest Module 1 trên cùng Holdout → so sánh
- [ ] Implement `BacktestReport` và Markdown summary

### Tuần 4 — Module 2 + Meta-Evolution

- [ ] Implement 6 trainers Module 2 (thêm Seed Properties)
- [ ] Implement `module4_meta_evolution.py` với Out-of-Fold stacking
- [ ] Chạy backtest Module 4 → so sánh 3 mode
- [ ] Tích hợp vào `nightly_maintenance.py`

---

## 10. Code Snippets tham khảo

### Cyclical Encoding cho Tiết khí (thay thế one-hot)

```python
# 24 tiết khí trong năm — dùng sin/cos thay vì one-hot (chống overfit)
df['tiet_khi_sin'] = np.sin(2 * np.pi * df['tiet_khi_idx'] / 24)
df['tiet_khi_cos'] = np.cos(2 * np.pi * df['tiet_khi_idx'] / 24)
# Kết quả: chỉ 2 cột thay vì 24, liên tục và không overfit
```

### Fractional Kelly với safety cap

```python
def fractional_kelly(proba: float, payout: float,
                     fraction: float = 0.25,
                     max_stake_pct: float = 0.08) -> float:
    """
    fraction=0.25 = 1/4 Kelly (khuyến nghị cho model chưa live-tested)
    max_stake_pct=0.08 = hard cap 8% vốn bất kể Kelly gợi ý bao nhiêu
    """
    if proba <= 0 or payout <= 1:
        return 0.0
    b = payout - 1
    kelly_full = (b * proba - (1 - proba)) / b
    stake = max(0.0, kelly_full * fraction)
    return min(stake, max_stake_pct)
```

### Meta-Evolution Out-of-Fold Stacking

```python
def build_meta_features_oof(modules: list, X_train, y_train, n_splits=5):
    """
    Tạo Out-of-Fold predictions để train Module 4 mà không bị leakage.
    modules: list của [module1, module2, ...] đã được khởi tạo
    """
    kf = TimeSeriesSplit(n_splits=n_splits)  # TimeSeriesSplit cho time series
    n_streams = 6
    meta_X = np.zeros((len(X_train), len(modules) * n_streams))

    for fold, (train_idx, val_idx) in enumerate(kf.split(X_train)):
        for m_idx, module in enumerate(modules):
            # Train module trên fold train
            module.fit(X_train[train_idx], y_train[train_idx])
            # Predict trên fold val — Out-of-Fold, không leakage
            preds = module.predict_proba_all_streams(X_train[val_idx])
            meta_X[val_idx, m_idx*n_streams:(m_idx+1)*n_streams] = preds

    return meta_X
```

---

*Tài liệu này được tạo bởi Hội đồng chuyên gia AI sau khi phân tích sprint-19-mlops-pipeline-plan.md và sprint-19-module1-upgrade.md.*

*Phiên bản: 1.0 | Sprint: 19 | Ngày: 2024*
