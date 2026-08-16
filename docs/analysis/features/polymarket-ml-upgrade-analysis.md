# Phân Tích Nâng Cấp ML: Bài Học Từ Polymarket & NautilusTrader

**Metadata:**
- **Mục tiêu:** Rút ra kiến thức áp dụng vào Phase 2-4 của Matrix Expert Discovery Pipeline
- **Nguồn:** `polymarket-data-deep-dive.md` + `prediction-market-backtesting-deep-dive.md`
- **Ngày:** 2026-06-13

---

## Verdict Tổng Thể

Sau khi đọc kỹ 2 tài liệu Polymarket và NautilusTrader, **phần lớn kiến thức áp dụng trực tiếp cho AI Trading (VN30F1M) hơn là dự án Lottery Expert**. Tuy nhiên vẫn có **6 kỹ thuật cụ thể** có thể nâng cấp ML pipeline của hệ thống Lottery Expert, đặc biệt là ở Phase 2 (Backtest), Phase 4 (ML Training), và Phase 5 (Live).

---

## Nhóm 1: NÂNG CẤP CÓ THỂ ÁP DỤNG NGAY (Cao ưu tiên)

### 1.1. Checkpoint / Resume cho Walk-Forward Backtester (Phase 2)

**Lấy từ:** Polymarket `polymarket/cli/main.py` — `cmd_process_historical` — pattern `state.json`

**Vấn Top hiện tại:** Walk-Forward Backtest chạy 50-100 Experts × 6 windows có thể mất vài giờ. Nếu crash giữa chừng (RAM, timeout), phải chạy lại từ đầu.

**Giải pháp:**
```python
# Thêm vào expert_backtester.py:
import json, os

STATE_FILE = "docs/data/backtest_state.json"

def load_checkpoint():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)  # {"last_expert_id": "EXP_MH_TOP2", "last_window": 3}
    return {}

def save_checkpoint(expert_id, window_idx):
    with open(STATE_FILE, 'w') as f:
        json.dump({"last_expert_id": expert_id, "last_window": window_idx}, f)

# Trong vòng lặp backtest:
state = load_checkpoint()
for expert in all_experts:
    # Skip các expert đã xử lý
    if state.get("last_expert_id") and expert.id <= state["last_expert_id"]:
        continue
    for w_idx, window in enumerate(windows):
        if state.get("last_window") and w_idx <= state["last_window"]:
            continue
        run_backtest(expert, window)
        save_checkpoint(expert.id, w_idx)  # Lưu sau mỗi window
```

**Lợi ích:** Bắt buộc phải có khi backtest hàng trăm Experts × 6 windows ~8-12 giờ.

---

### 1.2. Brier Advantage — Thước Đo "Độ Khôn" Của Expert/Model (Phase 2 + Phase 4)

**Lấy từ:** NautilusTrader `plotting.py` — `Cumulative Brier Advantage`

**Brier Advantage là gì?**
> Thay vì chỉ hỏi "Expert đúng bao nhiêu %?", Brier Advantage hỏi: **"Expert của ta khôn HƠN TỈ LỆ NGẪU NHIÊN bao nhiêu?"**
> Đây chính là thước đo đúng nhất để check xem Expert/XGBoost có Edge thực sự hay chỉ là may mắn.

**Áp dụng vào hệ thống Lottery:**
- **Tỉ lệ ngẫu nhiên (Baseline):** Top2 = 1%, Match2 = 27%, Combo2 = 4.8%
- **Brier Score Expert:** Xác suất Expert đưa ra vs kết quả thực tế
- **Brier Advantage:** `Brier_Random - Brier_Expert` (dương = Expert thông minh hơn random)

```python
# Thêm vào expert_backtester.py scoring metrics:
def brier_advantage(predictions, actuals, baseline_prob):
    """
    predictions: mảng xác suất Expert đưa ra mỗi ngày [0..1]
    actuals: kết quả thực (0/1)
    baseline_prob: xác suất baseline (0.01 cho Top2, 0.27 cho Match2)
    """
    brier_expert = np.mean((predictions - actuals) ** 2)
    brier_random = np.mean((baseline_prob - actuals) ** 2)
    return brier_random - brier_expert  # Dương = Expert có Edge

# Tích hợp vào Expert Score Card:
expert.score_card["brier_advantage_top2"] = brier_advantage(
    expert.daily_probs["top2"], actuals["top2"], baseline=0.01
)
```

**Kết hợp với survival filter:**
- Expert phải có `brier_advantage > 0` (khôn hơn random) mới vượt Layer 2
- Thay thế/bổ sung cho Permutation Test đang dùng

---

### 1.3. Wisdom of the Crowd — Calibrated Ensemble Scoring (Phase 4)

**Lấy từ:** Polymarket Mục 3 — "Tiền của đám đông dự báo chính xác hơn chuyên gia"

**Concept cốt lõi:**
> Polymarket chứng minh: Xác suất tổng hợp từ nhiều nguồn (đám đông) > xác suất từ 1 chuyên gia duy nhất. Tương tự, **Consensus Signal từ 4+ Engines > Signal từ 1 Engine duy nhất**.

**Nâng cấp Phase 4 — Calibration Layer (sau XGBoost):**
```python
# Thêm bước Probability Calibration sau XGBoost predict:
from sklearn.calibration import CalibratedClassifierCV

# XGBoost raw predict_proba thường bị overconfident (xác suất thiên lệch)
# Calibration điều chỉnh về đúng thực tế:
xgb_calibrated = CalibratedClassifierCV(xgb_model, method='isotonic', cv=3)
xgb_calibrated.fit(X_val, y_val)

# Calibrated prediction sát với tỉ lệ thực tế hơn:
proba_calibrated = xgb_calibrated.predict_proba(X_test)[:, 1]
```

**Kết hợp với Expert Ensemble:**
```python
# Thay vì dùng raw XGBoost score, dùng weighted average của:
# - XGBoost probability (calibrated)
# - Consensus count (normalized)
# - Historical Kelly weight của Expert
final_score = (0.5 * xgb_prob) + (0.3 * consensus_normalized) + (0.2 * expert_kelly_weight)
```

---

## Nhóm 2: NÂNG CẤP TRUNG HẠN (1-2 Sprint sau khi ổn định Phase 1-3)

### 2.1. Optuna TPE thay Grid Search cho XGBoost (Phase 4)

**Lấy từ:** NautilusTrader Mục 6.2 — Bayesian Optimization

**Vấn Top hiện tại:** Plan Top 2 cập Optuna nhưng chưa có chi tiết walk-forward integration.

**Thuật toán TPE (Tree-structured Parzen Estimator):**
- Không quét cạn kiệt như GridSearch (rùa bò)
- Tự học từ 100 trials trước để khoanh vùng hyperparams tốt nhất
- Target: Tối đa hóa `Sharpe Ratio + Profit Factor` thay vì chỉ tối đa PnL

```python
import optuna
from sklearn.model_selection import TimeSeriesSplit

def objective_match2(trial):
    params = {
        'n_estimators': trial.suggest_int('n_estimators', 100, 1000),
        'max_depth': trial.suggest_int('max_depth', 3, 8),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3, log=True),
        'subsample': trial.suggest_float('subsample', 0.6, 1.0),
        'scale_pos_weight': trial.suggest_float('scale_pos_weight', 1.0, 5.0)
    }
    model = XGBClassifier(**params)
    
    # Walk-Forward CV (KHÔNG dùng random CV)
    tscv = TimeSeriesSplit(n_splits=3)
    scores = []
    for tr_idx, val_idx in tscv.split(X_train):
        model.fit(X_train.iloc[tr_idx], y_train.iloc[tr_idx])
        proba = model.predict_proba(X_train.iloc[val_idx])[:, 1]
        
        # Tính Brier Advantage thay vì AUC
        brier_adv = brier_advantage(proba, y_train.iloc[val_idx], baseline=0.27)
        scores.append(brier_adv)
    return np.mean(scores)

study = optuna.create_study(direction="maximize")
study.optimize(objective_match2, n_trials=100)
```

---

### 2.2. Chunked Streaming cho Cross-Reference 10 năm (Phase 1)

**Lấy từ:** Polymarket Mục 7 — `iter_batches(batch_size=500000)` kỹ thuật

**Vấn Top tiềm ẩn:** M2 data có 293,235 records × tất cả các ngày × join với draw_result → có thể OOM nếu dùng Pandas thông thường.

```python
# Trong matrix_cross_reference.py — thay vì load cả file:
# ❌ SAI (OOM risk):
# df = pd.read_parquet('docs/data/table_user_vltk_signals.parquet')

# ✅ ĐÚNG (Chunked reading):
import pyarrow.parquet as pq
parquet_file = pq.ParquetFile('docs/data/table_user_vltk_signals.parquet')

results = []
for batch in parquet_file.iter_batches(batch_size=50000):
    df_chunk = batch.to_pandas()
    chunk_results = process_chunk(df_chunk, kqxs_lookup)
    results.append(chunk_results)
    del df_chunk  # Giải phóng RAM ngay

final_df = pd.concat(results)
final_df.to_parquet('docs/data/cross_ref_results.parquet', compression='snappy')
```

---

### 2.3. Multi-Strategy "Wisdom of Crowd" — Bộ Bộ Lọc Consensus Động (Phase 5)

**Lấy từ:** NautilusTrader Mục 7.3 — Multi-Strategy Architecture: Parallel vs Ensemble

**Concept:**
> Thay vì Expert chạy riêng lẻ, gộp thành 2 tầng:
> - **Tầng 1 (Parallel):** Mỗi Expert tự ra tín hiệu độc lập, giống như chiến lược EMA/Breakout chạy song song.
> - **Tầng 2 (Ensemble/Meta):** XGBoost Meta-Learner đóng vai AI Mẹ, chỉ ra lệnh khi đủ N Expert đồng thuận.

```python
# Trong expert_signal_generator.py:

def generate_daily_consensus(date, active_experts, min_vote=3):
    """
    Thay vì để XGBoost quyết định 100%, tạo bộ lọc consensus trước.
    Chỉ số nào được >= min_vote experts chấm mới được đưa vào XGBoost.
    """
    vote_count = {}  # {num: count}
    for expert in active_experts:
        signals = expert.get_signals(date)
        for num in signals:
            vote_count[num] = vote_count.get(num, 0) + 1

    # Pre-filter: chỉ giữ số có đủ phiếu bầu
    consensus_candidates = {n: c for n, c in vote_count.items() if c >= min_vote}
    
    # Đưa candidates này vào XGBoost để chọn lọc cuối
    return xgb_meta.predict_proba(build_features(consensus_candidates, date))
```

---

## Nhóm 3: KHÔNG ÁP DỤNG / KHÔNG PHÙ HỢP

| Kỹ thuật | Lý do không áp dụng |
|----------|---------------------|
| Slippage Simulation (NautilusTrader) | XS Việt Nam fixed payout, không có slippage |
| Maker/Taker Distinction (Polymarket) | XS không có order book |
| Graceful Shutdown Handler | Relevant hơn cho AI Trading (VN30F1M Worker) |
| Limit Order Chasing | Không áp dụng cho XS |
| Queue Position Simulation | Không áp dụng |
| Arbitrage Analysis (users.parquet) | Không có đối tác Arbitrage trong XS |

---

## Tóm Tắt: Thứ Tự Ưu Tiên Nâng Cấp

| # | Nâng cấp | Sprint | Effort | Impact |
|---|----------|--------|--------|--------|
| 1 | **Checkpoint Resume** cho Backtester | Sprint 25 (ngay) | Low | High |
| 2 | **Brier Advantage** vào Expert Score Card | Sprint 25 (ngay) | Low | High |
| 3 | **Probability Calibration** sau XGBoost | Sprint 25 Phase 4 | Medium | High |
| 4 | **Chunked Streaming** cho Cross-Reference | Sprint 25 Phase 1 | Low | Medium |
| 5 | **Optuna TPE** thay manual params | Sprint 26 | Medium | High |
| 6 | **Consensus Pre-filter** trước XGBoost | Sprint 26 | Medium | Medium |
