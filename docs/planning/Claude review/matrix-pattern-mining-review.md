# Matrix Cross-Reference & Multi-Target Expert Discovery — Đánh Giá Toàn Diện
*Hội đồng chuyên gia: ML Engineer · Quantitative Analyst · Data Scientist*
*Tài liệu đánh giá: matrix-pattern-mining-methodology-20260611.md*
*Sprint 24 Phase 2*

---

## Mục lục

1. [Verdict tổng thể](#1-verdict-tổng-thể)
2. [Những điểm đúng — giữ nguyên](#2-những-điểm-đúng)
3. [Lỗ hổng 1 — Logic Combo tính sai (Blocking)](#3-lỗ-hổng-1--combo)
4. [Lỗ hổng 2 — OOF Stacking bị bỏ qua (Blocking)](#4-lỗ-hổng-2--oof-stacking)
5. [Lỗ hổng 3 — Survival Bias và Holdout chưa tách biệt](#5-lỗ-hổng-3--survival-bias)
6. [Lỗ hổng 4 — Multiple Testing Problem](#6-lỗ-hổng-4--multiple-testing)
7. [Bổ sung Top xuất: Cross-Target Correlation Guard](#7-bổ-sung-cross-target-correlation)
8. [Bổ sung Top xuất: Kelly Portfolio-level Normalization](#8-kelly-portfolio-normalization)
9. [Thứ tự thực hiện Top xuất](#9-thứ-tự-thực-hiện)
10. [Checklist trước khi chạy Phase 1](#10-checklist)

---

## 1. Verdict tổng thể

| Chiều đánh giá | Nhận xét |
|---|---|
| Kiến trúc 5-phase | Đúng thứ tự, chuẩn quant research pipeline |
| Grading logic Top2/Match2/Top3 | Đúng hoàn toàn |
| Walk-Forward expanding window | Đúng chuẩn time-series |
| Consensus Lift analysis | Có giá trị thực sự, đúng phương pháp |
| Kelly Criterion công thức | Đúng, cần thêm portfolio normalization |
| Combo grading | **Sai logic — cần sửa trước khi chạy** |
| OOF Stacking Phase 4 | **Thiếu — gây Level-1 Leakage** |
| Holdout isolation | Chưa đủ cứng |
| Multiple testing | Chưa Top cập |

**Kết luận:** Sửa 2 lỗ blocking trước khi chạy Phase 1. Sau khi sửa, plan đủ vững để triển khai.

---

## 2. Những điểm đúng — Hội đồng xác nhận giữ nguyên

### Grading logic cho từng Target

Phân biệt `de_2d = kqxs['DB'][-2:]` cho Top2 vs `all_lo = extract_all_2d(kqxs)` cho Match2 phản ánh chính xác quy tắc Match:

```python
# Đúng — Top2 chỉ là 2 số cuối Giải ĐB
hit_top2 = 1 if de_2d in basket else 0

# Đúng — Match2 là tất cả 27 giải
hit_match2 = len(set(basket) & set(all_lo))

# Đúng — Top3 từ 3 số cuối ĐB
hit_top3 = 1 if de_3d in basket_3d else 0
```

### Walk-Forward với Expanding Window

Train tích lũy từ 2016 đến ngày cắt, test trên period tiếp theo là **chuẩn xác cho financial time series**:

```
Window 1: Train [2016-2019] → Test [2019-2020]  ← Đúng
Window 2: Train [2016-2020] → Test [2020-2021]  ← Expanding, không reset
...
```

Không được dùng Rolling Window (chỉ giữ N năm gần nhất) vì sẽ bỏ mất pattern dài hạn.

### Consensus Lift Analysis

Insight từ bảng đồng thuận là có giá trị thực sự — việc 4+ engine cùng chỉ một số cho Lift 2.5x là tín hiệu đáng tin để thiết kế Expert. Phân tích này đúng về phương pháp luận.

### Temporal Pattern Analysis

Phân chia 10 năm thành windows và đo hit rate theo giai đoạn đúng hướng để phát hiện Regime Shift — là nền tảng quan trọng cho M5 Regime Detector.

### Expert Blueprint JSON

Schema `expert_blueprint.json` sạch và extensible. `signal_source.type = "consensus"` với `min_engines` là abstraction đúng.

### Kelly Criterion

Công thức `f* = (p * b - q) / b` và Half-Kelly là tiêu chuẩn quant. Tiered Betting System (Cấp S/A/B) là cách implement Kelly trong thực tế phù hợp với context.

---

## 3. Lỗ hổng 1 — Logic Combo tính sai (Blocking)

### Vấn Top

Pseudo-code hiện tại:

```python
lo_hits = basket ∩ all_lo
combo2_count = C(len(lo_hits), 2)  # SỐ TỔ HỢP CÓ THỂ THẮNG
combo3_count = C(len(lo_hits), 3)
combo4_count = C(len(lo_hits), 4)
```

Đây là **retroactive counting** — đếm số cặp có thể thắng NẾU đã biết kết quả. Không phản ánh PnL thực tế vì người chơi phải chọn **trước** cặp cụ thể.

### Ví dụ minh họa sai lệch

```
Basket = [03, 15, 27, 48, 63, 81, 99, 12, 36, 74]  (10 số)
Match hôm đó: 4 số Hit Combo = [03, 48, 12, 36]

Cách tính sai (plan hiện tại):
  combo2_count = C(4,2) = 6  ← "6 xiên 2 thắng"
  → Nhìn như thắng rất nhiều, nhưng...

Thực tế nếu đặt bao hết C(10,2) = 45 cặp:
  Chi phí  = 45 × 1đ = 45đ
  Thu về   = 6 × 10đ = 60đ
  Lãi      = 15đ (33%)  ← Thực ra khá ổn

Thực tế nếu chỉ đặt 1 cặp ngẫu nhiên:
  P(cặp đó cùng nổ) = C(4,2)/C(10,2) = 6/45 = 13.3%
  EV mỗi lệnh = 0.133 × 10đ - 1đ = +0.33đ  ← Dương nhưng ít
```

Kết quả: `combo2_count` trong bảng grading hiện tại không nói lên điều gì nếu không gắn với **chiến lược Allocate cụ thể**.

### Giải pháp — Chọn và code cứng một approach trước Phase 1

**Approach A — Bao hết (bao xiên):** Đặt tất cả `C(|basket|, 2)` cặp. Chi phí cao nhưng không cần chọn.

```python
def grade_combo_approach_a(basket: list, all_lo: list,
                            xien2_cost: int = 1, xien2_payout: int = 10) -> dict:
    from itertools import combinations
    all_pairs = list(combinations(basket, 2))
    lo_set = set(all_lo)
    winning_pairs = [(a,b) for a,b in all_pairs if a in lo_set and b in lo_set]

    combo2_bets = len(all_pairs)
    combo2_wins = len(winning_pairs)
    pnl = combo2_wins * xien2_payout - combo2_bets * xien2_cost
    return {'bets': combo2_bets, 'wins': combo2_wins, 'pnl': pnl}
```

**Approach B — Selective (consensus-based):** Chỉ đặt cặp từ số có consensus ≥ N. Chi phí thấp hơn, chất lượng cao hơn.

```python
def grade_combo_approach_b(basket_with_consensus: dict,
                            all_lo: list, min_consensus: int = 2,
                            xien2_cost: int = 1, xien2_payout: int = 10) -> dict:
    """
    basket_with_consensus = {'03': 3, '15': 1, '48': 4, ...}
    Chỉ lấy số có consensus >= min_consensus
    """
    from itertools import combinations
    high_conf = [num for num, cnt in basket_with_consensus.items()
                 if cnt >= min_consensus]
    all_pairs = list(combinations(high_conf, 2))
    lo_set = set(all_lo)
    winning_pairs = [(a,b) for a,b in all_pairs if a in lo_set and b in lo_set]

    combo2_bets = len(all_pairs)
    combo2_wins = len(winning_pairs)
    pnl = combo2_wins * xien2_payout - combo2_bets * xien2_cost
    return {'bets': combo2_bets, 'wins': combo2_wins, 'pnl': pnl,
            'high_conf_basket': high_conf}
```

**Approach C — Fixed budget:** Chọn top N cặp theo score và chỉ đặt N cặp đó mỗi ngày.

```python
def grade_combo_approach_c(basket: list, basket_scores: dict,
                            all_lo: list, max_pairs: int = 5,
                            xien2_cost: int = 1, xien2_payout: int = 10) -> dict:
    from itertools import combinations
    all_pairs = list(combinations(basket, 2))
    # Score từng cặp = tổng score của 2 số
    pair_scores = [(a, b, basket_scores.get(a,0) + basket_scores.get(b,0))
                   for a,b in all_pairs]
    top_pairs = sorted(pair_scores, key=lambda x: x[2], reverse=True)[:max_pairs]
    lo_set = set(all_lo)
    winning = sum(1 for a,b,_ in top_pairs if a in lo_set and b in lo_set)
    pnl = winning * xien2_payout - max_pairs * xien2_cost
    return {'bets': max_pairs, 'wins': winning, 'pnl': pnl}
```

**Khuyến nghị:** Dùng Approach B cho Phase 1 discovery (consensus làm bộ lọc tự nhiên), Approach C cho Phase 3 live trading (chi phí kiểm soát được).

---

## 4. Lỗ hổng 2 — OOF Stacking bị bỏ qua (Blocking)

### Vấn Top

Phase 4 dùng Expert signals làm features:

```python
row["exp_mh_top2_signal"] = 1 if num in expert_mh_top2.signals else 0
```

Các Expert này đã được chọn lọc (survived Phase 2) trên chính tập data dùng để train XGBoost → **Level-1 Leakage**. XGBoost học được "Expert này tốt" từ thông tin đã biết trước.

### Giải pháp — Out-of-Fold Expert Features

```python
from sklearn.model_selection import TimeSeriesSplit

def build_expert_features_oof(active_experts: list,
                               dates_train: list,
                               n_splits: int = 5) -> np.ndarray:
    """
    Tạo Expert features theo OOF để tránh Level-1 Leakage.
    Phải chạy TRƯỚC khi train XGBoost.

    active_experts: list các Expert đã pass Phase 2 (trên train set)
    dates_train: list ngày của tập train
    """
    kf = TimeSeriesSplit(n_splits=n_splits)
    expert_features = np.zeros((len(dates_train), len(active_experts)))

    for fold, (tr_idx, val_idx) in enumerate(kf.split(dates_train)):
        for e_idx, expert in enumerate(active_experts):
            # Expert chỉ train trên fold train
            expert_clone = expert.clone()
            expert_clone.fit([dates_train[i] for i in tr_idx])

            # Generate signals trên fold val — không bao giờ thấy trong train
            for j, date_idx in enumerate(val_idx):
                signals = expert_clone.get_signals(dates_train[date_idx])
                expert_features[date_idx, e_idx] = len(signals)

    return expert_features  # Dùng cái này làm input cho XGBoost, không phải in-sample signals


def add_expert_features_to_dataset(df_train: pd.DataFrame,
                                    active_experts: list) -> pd.DataFrame:
    """
    Thay thế đoạn code hiện tại trong build_dataset().
    """
    dates = df_train['date'].unique().tolist()
    oof_features = build_expert_features_oof(active_experts, dates)

    for e_idx, expert in enumerate(active_experts):
        col_name = f"exp_{expert.expert_id}_oof_signal"
        df_train[col_name] = oof_features[:, e_idx]

    return df_train
```

### Lưu ý quan trọng về Expert selection

Expert được chọn (Phase 2) phải dùng **chỉ tập [2016-2023]**, không được thấy OOS Holdout [2024-2026H1]. Nếu Expert được select dựa trên toàn bộ 10 năm rồi OOF được tính trên 10 năm đó — vẫn còn selection leakage.

---

## 5. Lỗ hổng 3 — Survival Bias và Holdout chưa đủ cứng

### Vấn Top

Phase 2.4 "Composite Backtest trên toàn bộ 10 năm" để đo Drawdown và Sharpe là circular evaluation — Expert đã được chọn DỰA TRÊN 10 năm đó, sau đó lại đo trên 10 năm đó.

### Giải pháp — Hard Partition từ đầu

```
Tổng 10 năm dữ liệu:
├── [2016-01 đến 2023-12]: Pool train (80%)
│   ├── Walk-Forward 6 windows → chọn Expert sống sót
│   ├── Phase 4 XGBoost training (với OOF Expert features)
│   └── Optuna hyperparameter tuning
│
└── [2024-01 đến 2026-06]: OOS Holdout cứng (20%)
    ├── KHÔNG được mở trong bất kỳ bước nào từ Phase 1-4
    ├── Chỉ mở 1 lần duy nhất khi report Phase 5 final result
    └── Mọi quyết định thiết kế (chọn feature, tune threshold) phải hoàn tất trước
```

**Code hard-block giống Sprint 20:**

```python
HOLDOUT_START = "2024-01-01"

class MatrixPartitionGuard:
    def __init__(self, holdout_start: str = HOLDOUT_START):
        self.holdout_start = pd.Timestamp(holdout_start)
        self._holdout_unlocked = False

    def load_for_training(self, start: str, end: str) -> pd.DataFrame:
        end_ts = pd.Timestamp(end)
        if not self._holdout_unlocked and end_ts >= self.holdout_start:
            raise ValueError(
                f"PARTITION VIOLATION: Requested data up to {end} "
                f"but holdout starts at {HOLDOUT_START}. "
                f"Call unlock_for_final_evaluation() first."
            )
        return self._load_raw(start, end)

    def unlock_for_final_evaluation(self, reason: str):
        """Chỉ gọi khi đã hoàn tất Phase 4 và sẵn sàng report final."""
        self._holdout_unlocked = True
        logging.warning(f"OOS HOLDOUT UNLOCKED: {reason}")
```

### Thêm Permutation Test để validate Survival Filter

Thay vì chỉ dùng `PnL > 0 ở ≥ 4/6 windows` làm filter, thêm permutation test để kiểm tra statistical significance:

```python
def permutation_test_expert(expert: Expert, dates: list,
                             n_permutations: int = 1000) -> float:
    """
    Xáo trộn ngẫu nhiên kết quả Match → đo PnL Expert trên data ngẫu nhiên.
    Nếu PnL thực > 95th percentile của phân phối random → Expert có edge thực sự.
    """
    real_pnl = expert.backtest_pnl(dates)
    random_pnls = []

    for _ in range(n_permutations):
        shuffled_dates = np.random.permutation(dates)
        random_pnl = expert.backtest_pnl(shuffled_dates)
        random_pnls.append(random_pnl)

    p_value = sum(1 for r in random_pnls if r >= real_pnl) / n_permutations
    return p_value

# Expert chỉ pass nếu p_value < 0.05 (5% significance level)
# Kết hợp với Walk-Forward 4/6 filter
```

---

## 6. Lỗ hổng 4 — Multiple Testing Problem

### Vấn Top

Plan tự động sinh 50-200 Expert Configs, mỗi Expert test trên 6 Targets:
- **50 Experts × 6 Targets = 300 tests** (tối thiểu)
- **200 Experts × 6 Targets = 1200 tests** (tối đa)

Với threshold p = 5%, kỳ vọng có **60 Experts** trông có vẻ tốt hoàn toàn do **may mắn thống kê**, không phải edge thực sự.

### Giải pháp — Benjamini-Hochberg FDR Correction

```python
from statsmodels.stats.multitest import multipletests
from scipy.stats import binomtest

def filter_experts_fdr(expert_results: list,
                        alpha: float = 0.05) -> list:
    """
    Áp dụng Benjamini-Hochberg FDR correction trên toàn bộ Expert × Target.
    Chỉ giữ Expert pass sau khi kiểm soát False Discovery Rate.
    """
    BASELINE_WIN_RATES = {
        'top2':   0.01,   # 1/100
        'match2': 0.27,   # 27/100 (MB)
        'top3':   0.001,  # 1/1000
        'combo2': 0.048,  # ~4.8%
        'combo3': 0.012,  # ~1.2%
        'combo4': 0.003,  # ~0.3%
    }

    p_values = []
    for exp in expert_results:
        baseline = BASELINE_WIN_RATES[exp.target]
        result = binomtest(
            k=exp.win_days,
            n=exp.total_days,
            p=baseline,
            alternative='greater'
        )
        p_values.append(result.pvalue)

    # BH correction — controls FDR thay vì FWER (ít strict hơn Bonferroni)
    reject, p_corrected, _, _ = multipletests(p_values, alpha=alpha,
                                               method='fdr_bh')

    passed = [exp for exp, r in zip(expert_results, reject) if r]
    print(f"[FDR] {len(passed)}/{len(expert_results)} experts passed "
          f"after BH correction (α={alpha})")
    return passed
```

**Thứ tự filter Top xuất:**

```
1. Walk-Forward Survival (4/6 PnL > 0)
      ↓
2. Permutation Test (p < 0.05 so với random)
      ↓
3. FDR Correction (BH method trên toàn bộ surviving experts)
      ↓
Chỉ expert pass cả 3 filter mới được đưa vào Phase 3-4
```

---

## 7. Bổ sung Top xuất — Cross-Target Correlation Guard

### Vấn Top chưa Top cập

Top2 và Top3 có mối quan hệ structurally nested: mọi Top3 hit đều là Top2 hit (nếu 3 số cuối ĐB Hit thì 2 số cuối cũng Hit). Nếu cùng một Expert vừa có feature `hit_top2` vừa có `hit_top3`, các features này sẽ bị highly correlated → gây multicollinearity trong XGBoost.

### Giải pháp

```python
def check_target_correlation(expert_results_df: pd.DataFrame) -> pd.DataFrame:
    """
    Kiểm tra correlation giữa các target hit columns.
    Nếu correlation > 0.8, cần xử lý trước khi đưa vào XGBoost.
    """
    target_cols = ['hit_top2', 'hit_match2', 'hit_top3',
                   'combo2_win', 'combo3_win', 'combo4_win']
    corr_matrix = expert_results_df[target_cols].corr()

    # In cảnh báo nếu có cặp nào correlation > 0.8
    for i, t1 in enumerate(target_cols):
        for j, t2 in enumerate(target_cols):
            if i < j and abs(corr_matrix.loc[t1, t2]) > 0.8:
                print(f"[WARNING] High correlation: {t1} vs {t2} = "
                      f"{corr_matrix.loc[t1, t2]:.3f}")

    return corr_matrix

# Xử lý: tạo hit_top3_exclusive = hit_top3 AND NOT hit_top2
# Tránh double-counting trong feature matrix
expert_results_df['hit_top3_exclusive'] = (
    expert_results_df['hit_top3'].astype(bool) &
    ~expert_results_df['hit_top2'].astype(bool)
).astype(int)
```

---

## 8. Kelly Portfolio-level Normalization

### Vấn Top

Plan tính Kelly cho từng Expert độc lập. Nếu có 20 Expert cùng hoạt động, mỗi Expert Kelly = 9% bankroll → tổng stake = 180% vốn. Trong thực tế không thể đặt 180% bankroll.

### Giải pháp — Portfolio Kelly

```python
def portfolio_kelly_normalize(expert_allocations: dict,
                               max_total_exposure: float = 0.5) -> dict:
    """
    Normalize Kelly fractions sao cho tổng không vượt max_total_exposure.
    Giữ nguyên tỷ lệ tương đối giữa các Expert.

    expert_allocations = {'EXP_001': 0.093, 'EXP_002': 0.071, ...}
    """
    total_raw = sum(expert_allocations.values())

    if total_raw <= max_total_exposure:
        return expert_allocations  # Không cần normalize

    # Scale down proportionally
    scale_factor = max_total_exposure / total_raw
    normalized = {k: v * scale_factor for k, v in expert_allocations.items()}

    print(f"[KELLY] Portfolio normalized: {total_raw:.1%} → {max_total_exposure:.1%} "
          f"(scale={scale_factor:.3f})")
    return normalized


def compute_portfolio_kelly(experts: list,
                             max_total: float = 0.50,
                             kelly_fraction: float = 0.50) -> dict:
    """
    Full pipeline: tính Kelly từng Expert → normalize portfolio.
    kelly_fraction=0.50 = Half-Kelly
    """
    allocations = {}
    for expert in experts:
        p = expert.historical_win_rate
        b = expert.payout_ratio - 1
        q = 1 - p
        kelly_full = max(0, (p * b - q) / b)
        allocations[expert.expert_id] = kelly_full * kelly_fraction

    return portfolio_kelly_normalize(allocations, max_total)
```

---

## 9. Thứ tự thực hiện Top xuất

### Trước khi chạy Phase 1 (blocking fixes)

1. **Sửa Combo grading** — Chọn Approach B hoặc C, code cứng vào `matrix_cross_reference.py` trước khi quét 10 năm. Không thể sửa sau khi đã quét xong vì toàn bộ `cross_ref_results.parquet` sẽ sai.

2. **Thiết lập Hard Partition** — Tạo `MatrixPartitionGuard` và lock OOS holdout `[2024-2026H1]`. Không được load dữ liệu này trong bất kỳ bước exploration nào.

### Trong Phase 2 (sau khi có Expert sống sót)

3. **Thêm Permutation Test** vào Survival Filter — sau Walk-Forward 4/6, trước khi promote Expert lên Phase 3.

4. **Áp dụng FDR Correction** trên toàn bộ Expert × Target pool — chỉ giữ Expert pass.

### Trong Phase 3 (Capital Allocation)

5. **Portfolio Kelly Normalization** — đảm bảo tổng exposure ≤ 50% bankroll.

6. **Cross-Target Correlation Guard** — kiểm tra và xử lý correlation Top2-Top3 trước khi tạo feature matrix.

### Trong Phase 4 (ML Training)

7. **OOF Expert Features** — thay toàn bộ in-sample Expert signals bằng OOF predictions theo `TimeSeriesSplit`.

---

## 10. Checklist trước khi chạy Phase 1

```
□ Combo grading approach đã được chọn (A/B/C) và code vào matrix_cross_reference.py
□ OOS holdout [2024-2026H1] đã được hard-lock bằng MatrixPartitionGuard
□ PAYOUT_CONFIG đã verify với thực tế (offline vs online)
□ shift(1) đã được áp dụng cho mọi rolling feature trong feature_engineer.py
□ cross_ref_results.parquet output schema đã định nghĩa rõ
    (date, engine, user_id, target, hit_count, basket_size, bet_count, pnl)
□ Combo output ghi rõ bets VÀ wins (không chỉ ghi count)
□ Temporal windows không chồng lên OOS holdout
```

---

*Tài liệu được tạo bởi Hội đồng chuyên gia AI sau khi review matrix-pattern-mining-methodology-20260611.md*
*Version: 1.0 | Sprint 24 Phase 2*
*Liên kết: sprint-20-master-plan-review.md · sprint-20-full-review-v2.1.md*
