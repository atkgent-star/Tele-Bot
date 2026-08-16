# Sprint 20 Master Plan: VLTK Meta-Evolution & Multi-Agent Swarm (Full 900+ lines)

> Tài liệu Quy hoạch Tổng thể (Master Plan) được chuyển hóa 1:1 từ Bản Đánh giá của Hội đồng Chuyên gia (Claude Review 900+ lines) nhằm đảm bảo không thất thoát bất kỳ chi tiết kiến trúc nào.
> *Tiếp nối Sprint 19 — VLTK Meta-Evolution & Multi-Agent Swarm*

---

## Mục lục

1. [Đánh giá tổng thể](#1-Allocate-giá-tổng-thể)
2. [Điểm mạnh của Plan](#2-điểm-mạnh)
3. [5 Vấn Top kỹ thuật cần giải quyết](#3-5-vấn-Top 2-kỹ-thuật)
4. [Kiến trúc tổng thể v2.0](#4-kiến-trúc-tổng-thể-v20)
5. [Data Layer & Partition Guard](#5-data-layer--partition-guard)
6. [Feature Engineering](#6-feature-engineering)
7. [Agent Layer — M1, M2, M3](#7-agent-layer--m1-m2-m3)
8. [M4 — Stacked Meta-Learner](#8-m4--stacked-meta-learner)
9. [PRUDEX-Compass & Elo System](#9-prudex-compass--elo-system)
10. [Graveyard Registry & Anti-Zombie](#10-graveyard-registry--anti-zombie)
11. [Real Execution & Drawdown Protection](#11-real-execution--drawdown-protection)
12. [Top xuất chiến lược bổ sung — Genetic Crossover](#12-genetic-crossover)
13. [Thứ tự thực thi Sprint 20](#13-thứ-tự-thực-thi)
14. [Code Snippets tham khảo](#14-code-snippets)

---

## 1. Đánh giá tổng thể

Sprint 20 là bước tiến kiến trúc lớn nhất từ trước đến nay — chuyển từ "một model dự đoán" sang "một quỹ đầu tư thuật toán thu nhỏ với Darwinian evolution". Hệ thống đánh giá: **tầm nhìn đúng, nhưng có 5 vấn đề kỹ thuật cần giải quyết trước khi implement**.

| # | Vấn Top | Mức độ | Trạng thái |
|---|---|---|---|
| 1 | OOF Stacking cho M4 — Level-1 Leakage | **Blocking** | Bắt buộc giải quyết ở Phase 2 |
| 2 | Elo Cold-Start Problem — Agent mới Elo = ? | **Blocking** | Đã xử lý (Probation 14 ngày) |
| 3 | Graveyard Hash Collision — Zombie tái sinh | Quan trọng | Đã xử lý (Fuzzy Matching 0.85) |
| 4 | Bleed-over Timing & Timezone | Quan trọng | Đã xử lý (safe_bleed_over_inject) |
| 5 | PRUDEX Normalization — PnL dominate | Quan trọng | Đã xử lý (5 trục quy chuẩn) |

---

## 2. Điểm mạnh

**Kiến trúc Graveyard + Anti-Zombie** là thiết kế xuất sắc nhất của Sprint này. Không chỉ tránh retrain agents thất bại, mà còn tích lũy "trí nhớ tập thể" theo thời gian — `graveyard.json` về bản chất là một **Negative Knowledge Base**, điều mà các hệ thống ML truyền thống hoàn toàn bỏ qua.

**PRUDEX-Compass 5 trục** đúng hướng — đặc biệt trục `Diversity` và `Recovery Factor` là hai thứ không có trong hầu hết hệ thống trading cá nhân, nhưng lại cực kỳ quan trọng trong môi trường kết quả lottery draw có Concept Drift mạnh.

**Cross-platform Bleed-over** (MN → MT → MB) là insight domain knowledge rất tốt — đây là dạng transfer signal mà hầu hết Data Scientist thuần túy sẽ bỏ qua vì không hiểu domain.

**Walk-forward Khảo nghiệm** trước khi agent được đưa vào live trading là tiêu chuẩn quant fund chuyên nghiệp — đúng hướng hoàn toàn.

---

## 3. 5 Vấn Top kỹ thuật

### ① OOF Stacking cho M4 — Blocking

Đây là vấn đề nghiêm trọng nhất. Plan Top xuất M4 nhận "phiếu bầu từ M1, M2, M3" — nhưng không nêu rõ M4 được train như thế nào. Nếu M4 được train trên chính các predictions của M1/M2/M3 trên tập train → **Level-1 Leakage** — M4 sẽ overfit nặng vì M1/M2/M3 đã "nhìn thấy" những ngày đó.

**Bắt buộc dùng `TimeSeriesSplit` Out-of-Fold:**

```python
from sklearn.model_selection import TimeSeriesSplit

def build_meta_features_oof(modules, X_train, y_train, n_splits=5):
    # TimeSeriesSplit thay vì KFold thường — PHẢI dùng cho time series
    kf = TimeSeriesSplit(n_splits=n_splits)
    meta_X = np.zeros((len(X_train), len(modules) * 6))

    for fold, (tr_idx, val_idx) in enumerate(kf.split(X_train)):
        for m_idx, module in enumerate(modules):
            module.fit(X_train[tr_idx], y_train[tr_idx])
            # Predict trên fold val — không bao giờ thấy trong train
            meta_X[val_idx, m_idx*6:(m_idx+1)*6] = \
                module.predict_proba_all_streams(X_train[val_idx])

    # Dùng meta_X này (OOF) để train M4 — không phải in-sample predictions
    return meta_X
```

**Meta-features bổ sung cho M4** (ngoài 18 probas từ 3 module):

| Feature | Mô tả | Ý nghĩa |
|---|---|---|
| `m1_win_streak_7d` | Số ngày Hit liên tiếp gần nhất M1 | Module đang "nóng" |
| `m2_drawdown_14d` | Drawdown tích lũy 14 ngày M2 | Module đang "lạnh" |
| `module_agreement` | Số module cùng chỉ một hướng | Tín hiệu đồng thuận |
| `best_module_30d` | Module có ROI cao nhất 30 ngày | Bối cảnh thị trường |

---

### ② Elo Cold-Start Problem — Blocking

Plan mô tả cơ chế Elo rất hay, nhưng thiếu định nghĩa: **agent mới được sinh ra bởi Optuna ban đầu có Elo bao nhiêu?** Nếu = 1000 (mặc định), agent mới sẽ có cùng trọng số với agent cựu trào đã chứng minh hiệu quả qua nhiều ngày — gây nhiễu signal cho M4 ngay trong những ngày đầu.

**Top xuất: Provisional Rating Period**

```python
@dataclass
class AgentProfile:
    agent_id: str
    module: str                         # "m1" | "m2" | "m3"
    stream: str                         # "match2" | "top2" | ...
    hyperparams: dict
    elo: float = 1000.0
    status: str = "probation"           # probation → active → legend → dead
    days_alive: int = 0
    bankroll: float = 1000.0            # Vốn ảo (VND quy đổi)
    prudex_score: float = 0.0

    def vote_weight(self) -> float:
        """
        Agent mới (probation) chỉ được vote với trọng số thấp,
        tăng dần theo ngày sống để tránh gây nhiễu M4.
        """
        if self.status == "probation":
            # Ramp up từ 0.1 đến 0.3 trong 14 ngày đầu
            return min(0.1 + self.days_alive * 0.014, 0.3)
        elif self.status == "active":
            return self.elo / 1000.0
        elif self.status == "legend":
            return min(self.elo / 1000.0 * 1.2, 2.0)  # Bonus 20% cho legend
        return 0.0  # dead

    def promote_if_ready(self, min_prudex: float = 0.45):
        """Sau 14 ngày probation, promote nếu PRUDEX đủ ngưỡng."""
        if self.status == "probation" and self.days_alive >= 14:
            if self.prudex_score >= min_prudex:
                self.status = "active"
            else:
                self.status = "dead"  # Không đủ ngưỡng → khai tử luôn
```

---

### ③ Graveyard Hash Collision — Quan trọng

`graveyard.json` hash bộ Hyperparameters để nhận dạng agent đã phá sản. Nhưng hash MD5/SHA256 là exact match — nếu Optuna sinh ra agent với `max_depth=5, n_estimators=301` trong khi graveyard chứa `max_depth=5, n_estimators=300`, hai agent này thực chất giống nhau về behavior nhưng hash khác nhau → **Zombie tái sinh**.

**Cần fuzzy matching thay vì exact hash:**

```python
def is_zombie(candidate_params: dict, graveyard: list,
              similarity_threshold: float = 0.85) -> bool:
    """
    Thay vì exact hash, so sánh hyperparameter distance.
    Nếu candidate quá giống một agent đã chết → từ chối sinh.
    """
    for dead_agent in graveyard:
        similarity = compute_param_similarity(
            candidate_params, dead_agent['params']
        )
        if similarity >= similarity_threshold:
            return True
    return False

def compute_param_similarity(p1: dict, p2: dict) -> float:
    """
    Normalize từng param về [0,1], tính trung bình weighted similarity.
    Categorical params: 1.0 nếu giống hệt, 0.0 nếu khác.
    Numerical params: 1 - abs(p1-p2) / param_range.
    """
    PARAM_RANGES = {
        'n_estimators': (50, 1000),
        'max_depth': (2, 10),
        'learning_rate': (0.01, 0.3),
        'subsample': (0.5, 1.0),
    }
    similarities = []
    for key in set(p1) | set(p2):
        v1, v2 = p1.get(key), p2.get(key)
        if v1 is None or v2 is None:
            similarities.append(0.5)
        elif isinstance(v1, str):
            similarities.append(1.0 if v1 == v2 else 0.0)
        else:
            lo, hi = PARAM_RANGES.get(key, (0, max(abs(v1), abs(v2), 1)))
            similarities.append(1 - abs(v1 - v2) / (hi - lo + 1e-9))
    return float(np.mean(similarities))
```

---

### ④ Bleed-over Timing & Timezone — Quan trọng

MN xổ lúc 16:15, MT xổ lúc 17:15, MB xổ lúc 18:15. Khi inject bleed-over từ MN/MT vào MB, phải đảm bảo:

- Không inject `NaN` nếu scraper bị lỗi hoặc đài delay
- Signal phải đến trước 18:15 của MB để kịp inference
- Dùng **neutral signal (zero vector)** thay vì `NaN` khi không đủ data

```python
def safe_bleed_over_inject(mn_result: Optional[dict],
                           mt_result: Optional[dict],
                           cutoff_minutes: int = 30) -> dict:
    """
    Chỉ inject nếu result đến trước 18:15 - 30 phút = 17:45.
    Nếu không đủ dữ liệu, dùng neutral signal thay vì NaN.
    NaN trong feature matrix sẽ làm XGBoost dự đoán sai hoàn toàn.
    """
    neutral = {k: 0.0 for k in BLEED_OVER_FEATURES}

    mn_signal = neutral.copy()
    if mn_result is not None and mn_result.get('delay_minutes', 999) <= cutoff_minutes:
        mn_signal = extract_bleed_features(mn_result)
        mn_signal['mn_data_available'] = 1.0
    else:
        mn_signal['mn_data_available'] = 0.0  # Flag cho M4 biết MN thiếu data

    mt_signal = neutral.copy()
    if mt_result is not None and mt_result.get('delay_minutes', 999) <= cutoff_minutes:
        mt_signal = extract_bleed_features(mt_result)
        mt_signal['mt_data_available'] = 1.0
    else:
        mt_signal['mt_data_available'] = 0.0

    return {**mn_signal, **mt_signal}
```

---

### ⑤ PRUDEX-Compass Normalization — Quan trọng

5 trục của PRUDEX có đơn vị hoàn toàn khác nhau:

- `Profitability`: PnL tính bằng VND (hàng triệu)
- `Win Rate`: từ 0.0 đến 1.0
- `Max Drawdown`: từ 0% đến 100%
- `Recovery Factor`: không có ceiling
- `Diversity`: cần tính toán so với tập agent hiện tại

Nếu M4 nhận thẳng 5 giá trị này → **trục PnL sẽ dominate hoàn toàn** do magnitude lớn nhất.

```python
# Cấu hình normalize range — cập nhật theo thực tế hệ thống
PRUDEX_CONFIG = {
    'profitability':  {'range': (-500_000, 500_000), 'weight': 0.30},
    'risk_control':   {'range': (0, 1),              'weight': 0.25},  # 1 - drawdown
    'consistency':    {'range': (0, 1),              'weight': 0.20},  # win rate
    'recovery':       {'range': (0, 5),              'weight': 0.15},  # recovery factor
    'diversity':      {'range': (0, 1),              'weight': 0.10},  # vs đám đông
}

def compute_prudex_score(agent: AgentProfile,
                         all_agents: list,
                         window_days: int = 30) -> float:
    history = agent.get_history(days=window_days)
    if len(history) < 7:
        return 0.0  # Chưa đủ data để đánh giá

    raw_scores = {
        'profitability': history['pnl'].sum(),
        'risk_control':  1 - history['drawdown'].max(),
        'consistency':   history['win'].mean(),
        'recovery':      compute_recovery_factor(history),
        'diversity':     compute_diversity(agent, all_agents, history),
    }

    total = 0.0
    for axis, cfg in PRUDEX_CONFIG.items():
        lo, hi = cfg['range']
        normalized = np.clip((raw_scores[axis] - lo) / (hi - lo + 1e-9), 0, 1)
        total += normalized * cfg['weight']

    return total
```

---

## 4. Kiến trúc tổng thể v2.0

```
DATA LAYER
──────────────────────────────────────────────────────────────
  partition_manifest.json
  ├── train_pool/     [5 năm — ML được phép]
  │     └── PartitionGuardedLoader (raise PartitionViolationError)
  └── holdout_live/   [5 năm — HARD LOCKED]

  FeatureCacheManager
  └── cache/features/features_{hash}.parquet

FEATURE ENGINEERING (shift(1) anti-leakage trên toàn bộ rolling)
──────────────────────────────────────────────────────────────
  ├── Trending Matrix: 27 giải MB + 18 giải MN/MT → trending_score
  ├── Cross-platform Bleed-over: safe_bleed_over_inject()
  ├── Statistical Features: dormancy, rhythm, frequency (shift(1))
  └── Huyền học Features: sin/cos cyclical encoding cho Tiết khí

AGENT LAYER — LEVEL 0 (3 Trường phái × 6 Streams × N Agents)
──────────────────────────────────────────────────────────────
  M1 · Thuần Thống kê          M2 · Huyền học            M3 · Trending
  ├── Macro Agent               ├── General Vanly          ├── Bleed-over Agent
  ├── Momentum Agent            ├── Kim / Mộc Agent        ├── Trend Follower
  └── Cycle Agent               ├── Thủy / Hỏa Agent       └── Momentum Burst
                                └── Thổ Agent

  AgentProfile: elo · status(probation/active/legend/dead) · bankroll · prudex_score
  Vote weight: probation=ramp(0.1→0.3) · active=elo/1000 · legend=elo/1000×1.2

M4 · STACKED META-LEARNER — LEVEL 1
──────────────────────────────────────────────────────────────
  Input: 18 OOF-probas (M1×6 + M2×6 + M3×6) + meta-features
  Train method: TimeSeriesSplit Out-of-Fold — KHÔNG dùng in-sample
  Retrain: rolling window 90 ngày, mỗi tuần
  Output: final_signal × confidence + stream_allocations

PRUDEX-COMPASS LEADERBOARD
──────────────────────────────────────────────────────────────
  5 trục (normalized [0,1]): Profitability · Risk · Consistency · Recovery · Diversity
  Weights: 0.30 · 0.25 · 0.20 · 0.15 · 0.10
  Bankroll depletion → khai tử → Graveyard

GRAVEYARD REGISTRY (graveyard.json)
──────────────────────────────────────────────────────────────
  Lưu DNA (hyperparams) của agent đã phá sản
  Anti-Zombie: fuzzy matching (threshold=0.85) — không phải exact hash
  Genetic Crossover: agent sắp chết → lai với agent PRUDEX cao nhất → thế hệ con

REAL EXECUTION
──────────────────────────────────────────────────────────────
  Top 10 numbers × 1/4 Kelly stake
  Drawdown Protection: thua 4 ngày liên tiếp → giảm vol về 30%
  Telegram Notification: file lệnh + alert + daily report
```

---

## 5. Data Layer & Partition Guard

### Hard-Block Partition

```python
class PartitionGuardedLoader:
    """
    Bất kỳ code nào cố load data từ holdout_live trong ML context
    sẽ bị raise PartitionViolationError — không chỉ warning.
    """
    def __init__(self, manifest_path: str):
        with open(manifest_path) as f:
            self.manifest = json.load(f)
        self._ml_mode = True

    def load(self, start_date: str, end_date: str) -> pd.DataFrame:
        if self._ml_mode and self._overlaps_holdout(start_date, end_date):
            raise PartitionViolationError(
                f"BLOCKED: Attempted to load holdout data "
                f"({start_date} → {end_date}) in ML mode. "
                f"Call loader.unlock_for_live_evaluation() first."
            )
        return self._load_raw(start_date, end_date)

    def unlock_for_live_evaluation(self, reason: str):
        """Chỉ gọi khi đánh giá thực tế có giám sát."""
        self._ml_mode = False
        self._log_audit(f"PARTITION UNLOCKED: {reason}")
```

### Random Block Subsampling (trên train_pool)

```python
def random_block_split(df: pd.DataFrame,
                       train_ratio: float = 0.7,
                       block_size_days: int = 30,
                       random_seed: int = 42) -> tuple:
    np.random.seed(random_seed)
    dates = pd.to_datetime(df['date'].unique())
    blocks = [dates[i:i+block_size_days]
              for i in range(0, len(dates), block_size_days)]
    np.random.shuffle(blocks)
    n_train = int(len(blocks) * train_ratio)

    train_dates = set(np.concatenate(blocks[:n_train]))
    holdout_dates = set(np.concatenate(blocks[n_train:]))

    assert len(train_dates & holdout_dates) == 0, "Block overlap detected!"
    return df[df['date'].isin(train_dates)], df[df['date'].isin(holdout_dates)]
```

---

## 6. Feature Engineering

### Anti-Leakage — shift(1) bắt buộc

```python
# SAI — Potential temporal leakage
df['win_rate_30d'] = df['win'].rolling(30).mean()

# ĐÚNG — shift(1) đảm bảo ngày t chỉ thấy data đến t-1
df['win_rate_30d']   = df['win'].shift(1).rolling(30).mean()
df['dormancy_30d']   = df['appeared'].shift(1).rolling(30, min_periods=1).sum()
df['rhythm_7d']      = df['gap'].shift(1).rolling(7).mean()
```

**Unit test bắt buộc:**

```python
def test_no_temporal_leakage(df_features: pd.DataFrame):
    df_original = df_features.copy()
    df_with_fake = df_features.copy()
    df_with_fake.loc[df_with_fake.index[-1], 'win'] = 9999

    df_recomputed = compute_features(df_with_fake)

    assert (df_original.iloc[:-1] == df_recomputed.iloc[:-1]).all().all(), \
        "TEMPORAL LEAKAGE DETECTED!"
```

### Cyclical Encoding — Tiết khí (thay one-hot)

```python
# 24 tiết khí/năm — sin/cos thay vì 24 cột one-hot
df['tiet_khi_sin'] = np.sin(2 * np.pi * df['tiet_khi_idx'] / 24)
df['tiet_khi_cos'] = np.cos(2 * np.pi * df['tiet_khi_idx'] / 24)
# Kết quả: 2 cột liên tục thay vì 24, chống overfit
```

### Trending Matrix — 27 giải MB

```python
def build_trending_matrix(all_prizes: pd.DataFrame,
                          window: int = 3) -> pd.DataFrame:
    """
    Tách từng giải thành chuỗi số đơn (0-9).
    Gán trending_score = tần suất xuất hiện trong window ngày gần nhất.
    """
    trending = {}
    for digit in range(10):
        # Đầu số
        col = f'dau_{digit}'
        trending[col] = (
            all_prizes['dau_digits']
            .apply(lambda x: digit in x)
            .shift(1)
            .rolling(window)
            .mean()
        )
        # Đuôi số
        col = f'duoi_{digit}'
        trending[col] = (
            all_prizes['duoi_digits']
            .apply(lambda x: digit in x)
            .shift(1)
            .rolling(window)
            .mean()
        )
    return pd.DataFrame(trending)
```

---

## 7. Agent Layer — M1, M2, M3

### Template trainer chung (dùng cho cả 18 trainers)

```python
STREAM_CONFIGS = {
    'match2': {'approx_pos_rate': 0.45, 'payout': 2.1},
    'match3': {'approx_pos_rate': 0.15, 'payout': 5.8},
    'top2':   {'approx_pos_rate': 0.25, 'payout': 3.8},
    'top3':   {'approx_pos_rate': 0.08, 'payout': 11.2},
    'combo2': {'approx_pos_rate': 0.12, 'payout': 6.5},
    'combo3': {'approx_pos_rate': 0.03, 'payout': 25.0},
}

def train_stream_model(stream: str, X_train, y_train, X_val, y_val,
                       module_features: list):
    pos = y_train.sum()
    neg = len(y_train) - pos
    spw = neg / pos  # scale_pos_weight — khác nhau cho từng stream

    model = XGBClassifier(
        n_estimators=500,
        scale_pos_weight=spw,
        eval_metric='auc',
        early_stopping_rounds=40,
        learning_rate=0.05,
        max_depth=4,            # Shallow — chống overfit
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42
    )
    model.fit(
        X_train[module_features], y_train,
        eval_set=[(X_val[module_features], y_val)],
        verbose=False
    )
    return model
```

### Optuna Agent Generation với Graveyard Check

```python
def optuna_objective(trial, stream: str, X_train, y_train,
                     graveyard: list):
    params = {
        'n_estimators':    trial.suggest_int('n_estimators', 100, 600),
        'max_depth':       trial.suggest_int('max_depth', 2, 8),
        'learning_rate':   trial.suggest_float('learning_rate', 0.01, 0.3, log=True),
        'subsample':       trial.suggest_float('subsample', 0.6, 1.0),
        'colsample_bytree': trial.suggest_float('colsample_bytree', 0.6, 1.0),
    }

    # Kiểm tra trước khi train — tránh tốn tài nguyên
    if is_zombie(params, graveyard, similarity_threshold=0.85):
        raise optuna.TrialPruned("DNA đã có trong Graveyard")

    # Train và đánh giá
    model = XGBClassifier(**params)
    score = cross_val_score(model, X_train, y_train,
                            cv=TimeSeriesSplit(n_splits=5),
                            scoring='roc_auc').mean()
    return score
```

---

## 8. M4 — Stacked Meta-Learner

### Out-of-Fold Stacking (bắt buộc)

```python
def build_meta_features_oof(modules: list, X_train, y_train,
                             n_splits: int = 5):
    """
    Tạo Out-of-Fold predictions để train M4 không bị Level-1 leakage.
    Dùng TimeSeriesSplit thay vì KFold vì data là time series.
    """
    kf = TimeSeriesSplit(n_splits=n_splits)
    n_streams = 6
    meta_X = np.zeros((len(X_train), len(modules) * n_streams))

    for fold, (train_idx, val_idx) in enumerate(kf.split(X_train)):
        for m_idx, module in enumerate(modules):
            module.fit(X_train[train_idx], y_train[train_idx])
            preds = module.predict_proba_all_streams(X_train[val_idx])
            meta_X[val_idx, m_idx*n_streams:(m_idx+1)*n_streams] = preds

    return meta_X
    # Dùng meta_X (OOF) + extra meta-features để train M4


def train_m4(modules, X_train, y_train, X_val, y_val):
    meta_X_train = build_meta_features_oof(modules, X_train, y_train)
    meta_X_val   = np.hstack([
        m.predict_proba_all_streams(X_val) for m in modules
    ])

    # Thêm meta-features về performance của từng module
    meta_X_train = add_module_meta_features(meta_X_train, modules, X_train)
    meta_X_val   = add_module_meta_features(meta_X_val,   modules, X_val)

    m4 = XGBClassifier(
        n_estimators=300,
        max_depth=3,        # Rất shallow — chỉ học cách kết hợp
        learning_rate=0.05,
    )
    m4.fit(meta_X_train, y_train,
           eval_set=[(meta_X_val, y_val)],
           verbose=False)
    return m4
```

---

## 9. PRUDEX-Compass & Elo System

### Cập nhật Elo sau mỗi ngày

```python
ELO_K_FACTOR = 32  # Tốc độ học Elo — giữ vừa phải

def update_elo(agent: AgentProfile, won: bool,
               expected_win_rate: float) -> float:
    """
    Cập nhật Elo dựa trên kết quả thực tế vs kỳ vọng.
    expected_win_rate = predict_proba của agent cho ngày hôm đó.
    """
    actual = 1.0 if won else 0.0
    delta = ELO_K_FACTOR * (actual - expected_win_rate)
    agent.elo = max(100, agent.elo + delta)  # Floor = 100, không về 0
    return agent.elo


def promote_to_legend(agent: AgentProfile,
                      legend_threshold: float = 0.75,
                      min_days: int = 60):
    """Agent đạt PRUDEX > 0.75 sau 60 ngày active → thăng Legend."""
    if (agent.status == "active"
            and agent.days_alive >= min_days
            and agent.prudex_score >= legend_threshold):
        agent.status = "legend"
```

---

## 10. Graveyard Registry & Anti-Zombie

### Cấu trúc graveyard.json

```json
{
  "version": "2.0",
  "total_dead": 47,
  "agents": [
    {
      "agent_id": "m1_match2_20240315_001",
      "module": "m1",
      "stream": "match2",
      "params": {
        "n_estimators": 300,
        "max_depth": 5,
        "learning_rate": 0.08,
        "subsample": 0.75
      },
      "cause_of_death": "bankroll_depletion",
      "days_alive": 12,
      "final_prudex": 0.23,
      "final_pnl": -45000,
      "died_at": "2024-03-15"
    }
  ]
}
```

### Genetic Crossover — trước khi khai tử

```python
def attempt_crossover(dying_agent: AgentProfile,
                      top_agents: list,
                      graveyard: list) -> Optional[AgentProfile]:
    """
    Khi agent sắp chết (bankroll < 20%), thử lai ghép với agent tốt nhất.
    Nếu con cũng là Zombie hoặc thất bại → khai tử cả hai.
    """
    if not top_agents:
        return None

    # Chọn partner là agent có PRUDEX cao nhất hiện tại
    partner = max(top_agents, key=lambda a: a.prudex_score)

    # Lai ghép: 50/50 từ mỗi parent, thêm mutation nhỏ
    child_params = {}
    for key in dying_agent.hyperparams:
        if random.random() < 0.5:
            child_params[key] = dying_agent.hyperparams[key]
        else:
            child_params[key] = partner.hyperparams[key]

    # Mutation nhỏ (±10%)
    for key in ['n_estimators', 'max_depth']:
        if key in child_params:
            child_params[key] = int(child_params[key] * random.uniform(0.9, 1.1))

    # Kiểm tra Anti-Zombie trước khi sinh
    if is_zombie(child_params, graveyard):
        return None  # Con cũng là Zombie → hủy

    return AgentProfile(
        agent_id=f"crossover_{dying_agent.agent_id}_{partner.agent_id}",
        module=dying_agent.module,
        stream=dying_agent.stream,
        hyperparams=child_params,
        status="probation"  # Bắt đầu từ probation như mọi agent mới
    )
```

---

## 11. Real Execution & Drawdown Protection

### Fractional Kelly với Hard Cap

```python
def fractional_kelly(proba: float, payout: float,
                     fraction: float = 0.25,
                     max_stake_pct: float = 0.08) -> float:
    """
    fraction=0.25 = 1/4 Kelly — khuyến nghị cho model chưa live-tested
    max_stake_pct=0.08 = hard cap 8% vốn bất kể Kelly gợi ý bao nhiêu
    """
    if proba <= 0 or payout <= 1:
        return 0.0
    b = payout - 1
    kelly_full = (b * proba - (1 - proba)) / b
    stake = max(0.0, kelly_full * fraction)
    return min(stake, max_stake_pct)


class DrawdownProtector:
    def __init__(self,
                 trigger_consecutive_losses: int = 4,
                 vol_reduction_factor: float = 0.3):
        self.trigger = trigger_consecutive_losses
        self.reduction = vol_reduction_factor
        self._consecutive_losses = 0

    def apply(self, base_stake: float, last_result: bool) -> float:
        if not last_result:
            self._consecutive_losses += 1
        else:
            self._consecutive_losses = 0

        if self._consecutive_losses >= self.trigger:
            return base_stake * self.reduction

        return base_stake
```

### BacktestReport — Chuẩn hóa kết quả

```python
@dataclass
class BacktestReport:
    sprint_id: str
    run_timestamp: str
    mode: str               # "baseline" | "m1" | "m2" | "m3" | "m4_stacked"
    random_seed: int
    train_blocks: list
    holdout_blocks: list

    # Performance tổng hợp
    total_pnl: float
    win_rate: float
    roi_pct: float
    max_drawdown: float
    sharpe_ratio: float
    avg_daily_pnl: float

    # Breakdown theo stream
    stream_pnl: dict        # {'match2': 12500, 'top2': -3000, ...}
    stream_win_rate: dict
    stream_bet_count: dict

    # Model quality
    model_auc: dict
    feature_importances: dict

    # So sánh vs Baseline
    pnl_vs_baseline: float
    ml_alpha: float

    def to_markdown_summary(self) -> str:
        lines = [
            f"## Sprint {self.sprint_id} — {self.mode} ({self.run_timestamp})",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Total PnL | {self.total_pnl:,.0f} VND |",
            f"| Win Rate | {self.win_rate:.1%} |",
            f"| Max Drawdown | {self.max_drawdown:.1%} |",
            f"| Sharpe Ratio | {self.sharpe_ratio:.2f} |",
            f"| ML Alpha vs Baseline | {self.ml_alpha:+,.0f} VND |",
        ]
        return "\n".join(lines)
```

---

## 12. Genetic Crossover

Thêm cơ chế **lai ghép (Crossover)** trước khi đào thải hoàn toàn: khi một agent sắp phá sản (bankroll < 20%), thay vì khai tử ngay, hệ thống thử lai ghép hyperparameters của agent đó với agent đang có PRUDEX-score cao nhất để sinh ra một "thế hệ con". Nếu con cũng thất bại → cả hai vào Graveyard.

Đây là cơ chế **Genetic Algorithm nhẹ** phù hợp với tài nguyên SER8 và tư duy "tiến hóa Darwin" đã có trong plan.

**Workflow lai ghép:**

```
Agent sắp chết (bankroll < 20%)
        ↓
Tìm partner = agent có PRUDEX cao nhất
        ↓
Crossover 50/50 + mutation ±10%
        ↓
is_zombie check (fuzzy match)
        ↓
Không phải Zombie → sinh agent con (probation)
Là Zombie → hủy, khai tử agent cha
```

---

## 13. Thứ tự thực thi Sprint 20

### Tuần 1 — Foundation (không thể bỏ qua)

- [x] Vá toàn bộ `shift(1)` trong Feature Engineering
- [x] Viết unit test `test_no_temporal_leakage()`
- [ ] `PartitionGuardedLoader` với hard-block và audit log
- [ ] `FeatureCacheManager` — tránh tính lại features
- [x] `safe_bleed_over_inject()` với freshness check

### Tuần 2 — Agent Infrastructure

- [x] `AgentProfile` dataclass với Provisional Rating (probation 14 ngày)
- [x] `build_trending_matrix()` từ 27 giải MB + 18 giải MN/MT
- [x] `graveyard.json` với fuzzy matching (`compute_param_similarity`)
- [x] `PRUDEX_score` normalized — 5 trục về [0,1]
- [x] Optuna integration với Graveyard check trước train

### Tuần 3 — M1, M2, M3 độc lập

- [ ] Template trainer chung (`base_stream_trainer.py`)
- [ ] 6 trainers M1 với `scale_pos_weight` riêng từng stream
- [ ] 6 trainers M2 (thêm huyền học features)
- [ ] 6 trainers M3 (thêm trending + bleed-over features)
- [ ] Validate AUC từng stream trên holdout 3 tháng

### Tuần 4 — M4 + Execution + MLOps

- [x] Chiến lược triển khai phân đoạn Phase A & Phase B (Xem: [sprint-20-phased-deployment-plan.md](sprint-20-phased-deployment-plan.md))
- [ ] M4 với OOF Stacking (`TimeSeriesSplit`)
- [ ] `DrawdownProtector` + Fractional Kelly
- [ ] Telegram notification + file lệnh
- [x] `nightly_maintenance.py`: Grading → Elo update → Incremental train
- [ ] `BacktestReport` chuẩn hóa + Markdown summary
- [x] Genetic Crossover cho agent sắp chết
- [ ] Thiết lập Background Services (PM2) (Xem: [sprint-20-background-services-plan.md](sprint-20-background-services-plan.md))
- [ ] Refactor Kiến trúc WFO & Khắc phục Target Leakage (Xem: [sprint-wfo-refactor-plan.md](sprint-wfo-refactor-plan.md))

---

## 14. Code Snippets tổng hợp

### Kiểm tra toàn bộ pipeline một lần

```python
# Pipeline health check — chạy trước mỗi training session
def pipeline_health_check():
    checks = {}

    # 1. Partition integrity
    loader = PartitionGuardedLoader('partition_manifest.json')
    checks['partition_guard'] = loader.is_valid()

    # 2. Feature cache freshness
    cache_mgr = FeatureCacheManager()
    checks['feature_cache'] = cache_mgr.is_fresh(max_age_hours=25)

    # 3. Graveyard file exists
    checks['graveyard'] = Path('graveyard.json').exists()

    # 4. Models exist for all 18 streams
    for module in ['m1', 'm2', 'm3']:
        for stream in STREAM_CONFIGS:
            model_path = f"models/{module}_{stream}_latest.pkl"
            checks[f'{module}_{stream}'] = Path(model_path).exists()

    # Report
    failed = [k for k, v in checks.items() if not v]
    if failed:
        raise RuntimeError(f"Pipeline health check failed: {failed}")
    print("[OK] All pipeline checks passed")
```

### Nightly Evolution Loop

```python
def run_nightly_evolution(date: str):
    """
    Chạy sau 18:35 khi MB có kết quả.
    1. Grade tất cả agents
    2. Cập nhật Elo và Bankroll
    3. Khai tử agents thất bại (với crossover attempt)
    4. Optuna sinh agents mới (với Graveyard check)
    5. Incremental train models
    6. Generate BacktestReport
    """
    # Step 1-2: Grade + Elo update
    results = load_grading_results(date)
    for agent in active_agents:
        won = check_agent_won(agent, results)
        update_elo(agent, won, agent.last_predicted_proba)
        update_bankroll(agent, won)
        agent.prudex_score = compute_prudex_score(agent, active_agents)
        agent.days_alive += 1
        agent.promote_if_ready()

    # Step 3: Khai tử + Crossover
    dying = [a for a in active_agents if a.bankroll < a.initial_bankroll * 0.2]
    for agent in dying:
        child = attempt_crossover(agent, active_agents, graveyard)
        if child:
            active_agents.append(child)
        add_to_graveyard(agent)
        active_agents.remove(agent)

    # Step 4: Optuna sinh agents mới bù vào quân số thiếu
    target_count = 50  # Số agents target mỗi stream
    for stream in STREAM_CONFIGS:
        current_count = len([a for a in active_agents if a.stream == stream])
        n_to_generate = max(0, target_count - current_count)
        generate_new_agents(stream, n_to_generate, graveyard)

    # Step 5-6: Incremental train + Report
    incremental_retrain_all(active_agents, date)
    report = generate_daily_report(date, active_agents, results)
    send_telegram(report.to_markdown_summary())
```
