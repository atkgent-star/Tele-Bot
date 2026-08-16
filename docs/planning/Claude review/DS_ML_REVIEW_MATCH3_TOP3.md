# 🎓 HỘI ĐỒNG DATA SCIENCE / ML ENGINEER
## Phản Biện & Top Xuất Cải Tiến: Train/Trade Match3 & Top3

> **Ngày:** 2026-06-28
> **Tài liệu gốc:** Architecture Plan v3.0
> **Phương pháp:** Phân tích từ góc độ Toán học Xác suất, ML Theory, và Trading Strategy

---

## 🔬 PHẦN 1: KẾT LUẬN NHANH

| Khía cạnh | Đánh giá | Mức |
|---|---|:---:|
| Phát hiện Risks kỹ thuật (RISK 1-6) | Xuất sắc, vị trí dòng code chính xác | ✅ |
| Walk-Forward + PurgedSplit design | Đúng hướng | ✅ |
| XGBoost binary:logistic cho Top3 | Sai objective, sai metric | 🔴 |
| Poisson cho Match3 | Đúng hướng nhưng chưa đủ | 🟡 |
| Kelly Criterion khi prob uncalibrated | Nguy hiểm nếu dùng ngay | 🔴 |
| Threshold scanner P90–P99.9 | Đúng direction, thiếu 3-way split | 🟡 |
| Baseline comparison | Hoàn toàn vắng mặt | 🔴 |

---

## 📐 PHẦN 2: TOÁN HỌC CƠ BẢN — NHỮNG GÌ PLAN CHƯA ĐỀ CẬP

### 2.1 — The Fundamental Problem: Predictability

Trước khi đầu tư bất kỳ giờ engineering nào, **câu hỏi gốc rễ phải được trả lời:**

> *Match Miền Bắc có tồn tại statistical bias có thể khai thác không?*

```
3 Trường hợp:

CASE A: TRUE RANDOM (IID)
  P(Top3 = "423" | features) = P(Top3 = "423") = 0.001
  → Mọi feature đều là noise
  → XGBoost sẽ học nhưng không bao giờ generalize
  → Walk-Forward sẽ tự phát hiện: val_AUC ≈ 0.50 mãi mãi

CASE B: STATISTICAL BIAS (Khai thác được)
  → Frequency bias: một số số xuất hiện nhiều hơn kỳ vọng
  → Mean reversion: "Số gan" quay về sau N ngày vắng
  → Recency bias: số vừa ra ít lặp lại hôm sau
  → Institutional patterns: bias từ quy trình vận hành

CASE C: REGIME CHANGES (Nguy hiểm nhất)
  → Nhà cái thay đổi thiết bị/quy trình định kỳ
  → Pattern học từ regime 2015 không apply cho 2026
  → Model "đúng về lịch sử, sai về tương lai"
```

**Test đơn giản nhất phải chạy TRƯỚC khi build model:**
```python
from scipy.stats import chi2_contingency, chisquare
import numpy as np

# Kiểm tra xem distribution có uniform không
# Nếu χ² p-value < 0.05 → có statistical bias → đáng train ML
# Nếu p-value > 0.05 → không thể phân biệt với random → dừng lại

def test_uniformity(draws_3digit, n_bins=1000):
    """
    Chi-squared goodness-of-fit test.
    H0: Distribution of 3-digit draws is Uniform(0, 999)
    """
    from collections import Counter
    counts = Counter(draws_3digit)
    observed = [counts.get(i, 0) for i in range(1000)]
    n_total = sum(observed)
    expected = [n_total / 1000] * 1000
    chi2, p_value = chisquare(observed, expected)
    print(f"Chi² = {chi2:.2f}, p-value = {p_value:.4f}")
    print(f"Kết luận: {'CÓ bias đáng kể' if p_value < 0.05 else 'KHÔNG thể phân biệt với random'}")
    return p_value

# Tương tự test autocorrelation (số hôm nay vs hôm qua)
def test_autocorrelation(draws_sequence, lags=[1, 2, 3, 7]):
    """Ljung-Box test: H0 = no autocorrelation"""
    from statsmodels.stats.diagnostic import acorr_ljungbox
    result = acorr_ljungbox(draws_sequence, lags=lags, return_df=True)
    return result
```

> **Khuyến nghị:** Chạy 2 test này trên 10 năm data TRƯỚC khi code bất kỳ trainer nào. Nếu p > 0.05 → rethink toàn bộ kiến trúc.

---

### 2.2 — Information Theory: Shannon Entropy của Target

```
H(Top3) = -0.001×log₂(0.001) - 0.999×log₂(0.999) = 0.0114 bits
H_max   = 1.0 bits (perfectly balanced binary)

→ Target chỉ có 1.14% entropy so với maximum
→ AUC-ROC không có ý nghĩa với entropy thấp như vậy
→ Dùng PR-AUC (Precision-Recall AUC) hoặc Brier Score
```

**Metric nên dùng thay AUC:**
```python
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.calibration import calibration_curve

# PR-AUC: Phù hợp với imbalanced data
pr_auc = average_precision_score(y_true, y_prob)
# Baseline PR-AUC = base rate = 0.001 (random classifier)
# Model tốt: PR-AUC > 0.003 (3x lift)

# Brier Score: Đo calibration + accuracy cùng lúc
brier = brier_score_loss(y_true, y_prob)
# Baseline Brier = 0.001 × (1-0.001)² + 0.999 × (0-0.001)² ≈ 0.001
# Model tốt: Brier < 0.0008 (thấp hơn baseline)

# Calibration Curve
fraction_pos, mean_pred_value = calibration_curve(y_true, y_prob, n_bins=10)
```

---

### 2.3 — Vấn Top Critical: Top3 là Ranking Problem, không phải Classification

**Plan hiện tại dùng `binary:logistic` — đây là framing SAI:**

```
Binary Classification hỏi: "Số 423 có ra không?" (yes/no)
→ Model tối ưu: P(correct label) = Accuracy/AUC
→ Nhưng với 1:999 imbalance, mọi model đều predict "no" và đạt 99.9% accuracy

Ranking hỏi: "Trong 1000 số, xếp thứ tự nào khả năng nhất?"
→ Chỉ cần TOP K của ranking đúng, không cần prob tuyệt đối
→ Model tối ưu: NDCG@K hoặc MAP@K
```

**Objective đúng hơn:**
```python
# Thay vì:
model = xgb.XGBClassifier(objective='binary:logistic')

# Dùng:
model = xgb.XGBRanker(
    objective='rank:ndcg',    # Tối ưu ranking trực tiếp
    eval_metric='ndcg@6',     # Đánh giá Top 6 positions
    lambdarank_pair_method='topk',
    lambdarank_num_pair_per_sample=6,
)

# Hoặc LightGBM LambdaRank:
import lightgbm as lgb
model = lgb.LGBMRanker(
    objective='lambdarank',
    metric='ndcg',
    ndcg_eval_at=[3, 6, 10],
    importance_type='gain',
)
# Cần thêm group parameter: group = [1000] * n_days (mỗi ngày là 1 query)
```

---

## 🧪 PHẦN 3: PHÂN TÍCH TỪNG MODEL — LỖ HỔNG VÀ FIX

### 3.1 — XGBoost cho Top3: Vấn Top Calibration

`scale_pos_weight=999` giải quyết imbalance TRONG TRAINING nhưng làm hỏng probability calibration:

```python
# Sau scale_pos_weight=999, model trả về prob KHÔNG calibrated
# prob=0.18 không có nghĩa là "18% khả năng đây là winner"
# Thực tế có thể chỉ là 0.3-0.5%

# FIX: Platt Scaling sau khi train
from sklearn.calibration import CalibratedClassifierCV
from sklearn.base import BaseEstimator

class CalibratedXGB(BaseEstimator):
    def fit(self, X_train, y_train, X_cal, y_cal):
        # Train XGB trên train set
        self.base_model = xgb.XGBClassifier(
            objective='binary:logistic',
            scale_pos_weight=999,
            max_depth=2
        )
        self.base_model.fit(X_train, y_train)

        # Calibrate trên validation set (KHÔNG dùng train set để calibrate)
        raw_probs = self.base_model.predict_proba(X_cal)[:, 1]
        self.calibrator = IsotonicRegression(out_of_bounds='clip')
        self.calibrator.fit(raw_probs, y_cal)

    def predict_proba_calibrated(self, X):
        raw = self.base_model.predict_proba(X)[:, 1]
        return self.calibrator.transform(raw)  # Calibrated probabilities

# Sau calibration:
# - prob=0.001 → số này có xác suất gần base rate
# - prob=0.003 → số này có xác suất 3x base rate (lift đáng kể)
# - Kelly Criterion có thể dùng được với calibrated probs
```

### 3.2 — Poisson cho Match3: Negative Binomial Tốt Hơn

```python
import numpy as np
from scipy.stats import poisson, nbinom

# Kiểm tra: Poisson vs Negative Binomial
# Poisson: mean = variance (rigid assumption)
# Negative Binomial: variance > mean (overdispersion)

def test_overdispersion(counts):
    """Test Poisson vs NB fit"""
    mean = np.mean(counts)
    var  = np.var(counts)
    dispersion = var / mean
    print(f"Mean: {mean:.3f}, Variance: {var:.3f}")
    print(f"Dispersion ratio: {dispersion:.3f}")
    print(f"→ {'Overdispersed → Dùng Negative Binomial' if dispersion > 1.2 else 'Gần Poisson → OK'}")
    return dispersion

# Nếu overdispersed:
# XGBoost không có objective='count:negbinomial' natively
# Nhưng LightGBM có:
import lightgbm as lgb
model_nb = lgb.LGBMRegressor(
    objective='mape',         # Hoặc custom objective
    # Alternative: dùng tweedie regression
)

# Alternative tốt nhất: Tweedie Regression
model_tweedie = xgb.XGBRegressor(
    objective='reg:tweedie',
    tweedie_variance_power=1.5,   # 1.0 = Poisson, 2.0 = Gamma, 1.5 = giữa chừng
    eval_metric='tweedie-nloglik@1.5',
)
# Tweedie linh hoạt hơn Poisson, handle overdispersion tốt hơn
```

### 3.3 — Walk-Forward: Cần 3-Way Split

**Vấn Top hiện tại:**
```
Train → Validation (threshold) → Promote Champion

VẤN ĐỀ: Threshold được chọn trên validation → optimization bias
Ví dụ: Scan 30 thresholds trên validation → pick best → Leakage!
```

**Fix — 3-Way Split:**
```python
# ĐÚNG:
# Train (80%) → Validation (10%, chọn threshold) → Holdout (10%, final PnL)
# Chỉ PnL trên Holdout mới là unbiased estimate

class PurgedThreeWaySplit:
    """
    Extend PurgedTimeSeriesSplit để hỗ trợ 3-way split.
    Train: fold 0-7 (80%)
    Val:   fold 8 (10%) — chọn hyperparams và threshold
    Test:  fold 9 (10%) — chỉ đọc PnL, không dùng để quyết định gì
    """
    def split(self, X, n_folds=10, purge_days=7):
        n = len(X)
        fold_size = n // n_folds
        splits = []
        for test_fold in range(n_folds - 2, n_folds):   # fold 8 và 9
            train_end = fold_size * (test_fold - 1) - purge_days
            val_end   = fold_size * test_fold
            test_end  = fold_size * (test_fold + 1)
            splits.append({
                "train": slice(0, train_end),
                "val":   slice(train_end + purge_days, val_end),
                "test":  slice(val_end + purge_days, test_end),
            })
        return splits
```

---

## 📈 PHẦN 4: MÔ HÌNH & LÝ THUYẾT CÓ THỂ CẢI THIỆN WINRATE

### 4.1 — Bayesian Frequency Model (Baseline Mạnh Nhất)

**Lý thuyết:** Nếu draw không hoàn toàn IID, tần suất lịch sử là prior tốt nhất.

```python
import numpy as np
from scipy.stats import beta

class BayesianFrequencyRanker:
    """
    Bayesian Beta-Binomial model cho tần suất xuất hiện của mỗi số.

    Prior: Beta(α, β) với α=β=1 (Jeffreys prior, non-informative)
    Posterior sau n_trials: Beta(α + hits, β + misses)
    Posterior mean = (hits + 0.5) / (total + 1)  → Laplace smoothing
    """
    def __init__(self, prior_alpha=0.5, prior_beta=0.5):  # Jeffreys prior
        self.alpha = prior_alpha
        self.beta_param = prior_beta

    def fit(self, draws_history):
        """
        draws_history: list of (date, winning_3digit)
        """
        from collections import Counter
        total_draws = len(draws_history)
        counts = Counter([d[1] for d in draws_history])

        self.posterior = {}
        for num in range(1000):
            num_str = str(num).zfill(3)
            hits   = counts.get(num_str, 0)
            misses = total_draws - hits
            # Posterior: Beta(α + hits, β + misses)
            post_alpha = self.alpha + hits
            post_beta  = self.beta_param + misses
            # Posterior mean (expected probability)
            self.posterior[num_str] = post_alpha / (post_alpha + post_beta)

    def rank(self, top_k=6):
        """Trả về Top K số theo posterior probability."""
        return sorted(self.posterior.items(), key=lambda x: x[1], reverse=True)[:top_k]

    def credible_interval(self, num_str, confidence=0.95):
        """95% Credible Interval cho probability của một số."""
        hits = self.counts.get(num_str, 0)
        total = self.total_draws
        dist = beta(self.alpha + hits, self.beta_param + total - hits)
        lo = (1 - confidence) / 2
        return dist.ppf(lo), dist.ppf(1 - lo)
```

> **Tại sao mạnh:** Bayesian model không overfit vì prior regularize về base rate khi ít data. Nếu "423" xuất hiện 5 lần trong 3650 ngày thay vì 3.65 lần kỳ vọng → posterior mean = 5.5/3651 ≈ 0.0015, chỉ 50% lift so với base rate. Thực tế hơn rất nhiều so với XGBoost.

---

### 4.2 — Hidden Markov Model (HMM) cho Regime Detection

**Lý thuyết:** Nếu draw có regime changes (CASE C), HMM phát hiện regime hiện tại và cho phép chọn model phù hợp.

```python
from hmmlearn import hmm
import numpy as np

class LotteryRegimeDetector:
    """
    2-state HMM: State 0 = "Cold regime" (số thấp hay ra)
                 State 1 = "Hot regime" (số cao hay ra)
    Thực tế có thể có 3-4 states
    """
    def __init__(self, n_components=3):
        self.model = hmm.GaussianHMM(
            n_components=n_components,
            covariance_type='full',
            n_iter=100,
            random_state=42
        )

    def fit(self, draws_sequence):
        """
        draws_sequence: array of 3-digit numbers (0-999) theo thứ tự thời gian
        """
        X = draws_sequence.reshape(-1, 1).astype(float)
        X = (X - X.mean()) / X.std()  # Normalize
        self.model.fit(X)

    def predict_current_regime(self, recent_draws):
        """
        Dự báo regime hiện tại từ 30 ngày gần nhất.
        Returns: regime_id, regime_probability
        """
        X = np.array(recent_draws).reshape(-1, 1).astype(float)
        regime = self.model.predict(X)
        proba = self.model.predict_proba(X)
        return regime[-1], proba[-1]

    def regime_conditional_distribution(self, regime_id):
        """
        Trả về probability distribution của từng số trong regime hiện tại.
        Dùng để re-weight prediction của XGBoost.
        """
        return self.model.means_[regime_id], self.model.covars_[regime_id]
```

**Ứng dụng thực tế:**
```python
# Ensemble: XGBoost × HMM regime weight
def predict_with_regime(xgb_probs, regime_weights, regime_prior_dist):
    """
    Blend XGBoost predictions với prior distribution của regime hiện tại.
    - Khi regime confidence cao: trust regime more
    - Khi uncertain: trust XGBoost more
    """
    blend_alpha = 0.3   # 30% weight cho regime prior
    blended = (1 - blend_alpha) * xgb_probs + blend_alpha * regime_prior_dist
    return blended / blended.sum()   # Renormalize
```

---

### 4.3 — LambdaRank / NDCG Optimization (Thay Binary Classification)

```python
import lightgbm as lgb
import numpy as np

class LotteryRankerLGBM:
    """
    LightGBM LambdaRank: Trực tiếp tối ưu ranking quality (NDCG@6)
    thay vì tối ưu binary cross-entropy.

    Lý do tốt hơn XGBoost binary:
    - Không bị ảnh hưởng bởi imbalance (không cần scale_pos_weight)
    - Probability không cần calibration cho ranking purpose
    - NDCG@K trực tiếp đo "trong K số được chọn, bao nhiêu là winner"
    """
    def __init__(self, ndcg_at=6):
        self.ndcg_at = ndcg_at
        self.model = lgb.LGBMRanker(
            objective='lambdarank',
            metric='ndcg',
            ndcg_eval_at=[ndcg_at],
            learning_rate=0.05,
            n_estimators=500,
            max_depth=4,
            num_leaves=15,
            min_child_samples=50,
            importance_type='gain',
            verbose=-1,
        )

    def prepare_ranking_data(self, df, target_col='is_top3'):
        """
        LGBMRanker cần group parameter: group = số mẫu trong mỗi query.
        1 query = 1 ngày = 1000 số.
        """
        features = [c for c in df.columns if c not in
                    {'date', 'number_3d', 'center', 'last2', 'is_top3', 'match3_hits'}]
        X = df[features].astype(float)
        y = df[target_col].astype(int)   # 1 = relevant, 0 = not relevant

        # Group: mỗi ngày = 1 group, kích thước = 1000
        n_days = df['date'].nunique()
        groups = [1000] * n_days   # Giả định đủ 1000 dòng mỗi ngày

        return X, y, groups

    def fit(self, df_train, df_val):
        X_tr, y_tr, g_tr = self.prepare_ranking_data(df_train)
        X_val, y_val, g_val = self.prepare_ranking_data(df_val)

        self.model.fit(
            X_tr, y_tr, group=g_tr,
            eval_set=[(X_val, y_val)],
            eval_group=[g_val],
            eval_at=[self.ndcg_at],
            callbacks=[lgb.early_stopping(50), lgb.log_evaluation(100)],
        )

    def predict_ranking(self, df, top_k=6):
        """Trả về Top K số theo relevance score."""
        features = [c for c in df.columns if c not in
                    {'date', 'number_3d', 'center', 'last2', 'is_top3', 'match3_hits'}]
        scores = self.model.predict(df[features].astype(float))
        df = df.copy()
        df['ranking_score'] = scores
        df['number_str'] = df['number_3d'].apply(lambda n: str(n).zfill(3))
        return df.nlargest(top_k, 'ranking_score')[['number_str', 'ranking_score']]
```

---

### 4.4 — Stacking: ML Prediction + Statistical Prior

**Lý thuyết:** Ensemble của ML model và statistical baseline thường mạnh hơn từng model đơn lẻ.

```python
class LotteryStackingEnsemble:
    """
    Level 0: Các model độc lập
      - LGBMRanker (học pattern từ features)
      - BayesianFrequencyRanker (học từ lịch sử tần suất)
      - GanBasedRanker (học từ mean reversion)

    Level 1: Meta-learner kết hợp
      - Logistic Regression đơn giản
      - Hoặc Weighted Average (không cần train)
    """
    def __init__(self):
        self.lgbm_ranker  = LotteryRankerLGBM(ndcg_at=6)
        self.bayes_ranker = BayesianFrequencyRanker()
        self.weights      = {'lgbm': 0.5, 'bayes': 0.3, 'gan': 0.2}

    def predict(self, X_today, draws_history, top_k=6):
        # Score từ mỗi model
        lgbm_scores  = self.lgbm_ranker.predict_ranking(X_today, top_k=1000)
        bayes_scores = self.bayes_ranker.rank(top_k=1000)

        # Normalize về [0, 1]
        lgbm_norm  = normalize_ranks(lgbm_scores)
        bayes_norm = normalize_ranks(bayes_scores)

        # Weighted blend
        combined = {}
        for num in range(1000):
            num_str = str(num).zfill(3)
            combined[num_str] = (
                self.weights['lgbm']  * lgbm_norm.get(num_str, 0) +
                self.weights['bayes'] * bayes_norm.get(num_str, 0)
            )

        # Top K
        return sorted(combined.items(), key=lambda x: x[1], reverse=True)[:top_k]
```

---

### 4.5 — Proper Kelly với Calibration

**Nguyên tắc:** Kelly Criterion CHỈ hoạt động khi probability là TRUE probability (calibrated).

```python
from sklearn.isotonic import IsotonicRegression
import numpy as np

class CalibratedKellyAllocator:
    """
    Bước 1: Calibrate probability (Platt Scaling hoặc Isotonic Regression)
    Bước 2: Verify calibration (ECE — Expected Calibration Error)
    Bước 3: Áp dụng Fractional Kelly CHỈ KHI calibrated
    """
    def calibrate(self, raw_probs, y_true, method='isotonic'):
        if method == 'isotonic':
            self.calibrator = IsotonicRegression(out_of_bounds='clip')
        elif method == 'platt':
            from sklearn.linear_model import LogisticRegression
            self.calibrator = LogisticRegression()

        self.calibrator.fit(raw_probs.reshape(-1, 1), y_true)

    def expected_calibration_error(self, probs, y_true, n_bins=10):
        """
        ECE: Đo mức độ calibrated của probability.
        ECE = 0: Perfect calibration (prob=0.3 → 30% lần đúng)
        ECE > 0.05: Cần calibration trước khi dùng Kelly
        """
        bins = np.linspace(0, 1, n_bins + 1)
        ece = 0.0
        for i in range(n_bins):
            mask = (probs >= bins[i]) & (probs < bins[i + 1])
            if mask.sum() == 0:
                continue
            bin_confidence = probs[mask].mean()
            bin_accuracy   = y_true[mask].mean()
            ece += mask.sum() * abs(bin_confidence - bin_accuracy)
        return ece / len(probs)

    def kelly_allocation(self, calibrated_prob, win_payout, fraction=0.25):
        """
        Chỉ gọi sau khi ECE < 0.02 (calibrated tốt).
        fraction=0.25 = Quarter Kelly (conservative).
        """
        b = win_payout - 1
        q = 1 - calibrated_prob
        full_kelly = (b * calibrated_prob - q) / b
        return max(0.0, full_kelly * fraction)

    def safe_kelly(self, raw_prob, y_true_history, win_payout,
                   min_ece=0.02, fraction=0.25):
        """
        End-to-end: Check ECE → Calibrate → Kelly.
        Nếu ECE quá cao → fallback về fixed fraction (0.5% flat).
        """
        # Check calibration quality
        ece = self.expected_calibration_error(raw_prob, y_true_history)
        if ece > min_ece:
            print(f"⚠️  ECE={ece:.4f} > threshold={min_ece}. Falling back to flat 0.5%.")
            return 0.005  # Flat 0.5% thay vì Kelly sai

        calibrated = self.calibrator.transform(raw_prob.reshape(-1, 1)).flatten()
        return self.kelly_allocation(calibrated, win_payout, fraction)
```

**Kelly thực tế với payout thực:**
```
Top3 (3-Center_Digit thực: 400đ/23đ đặt = 17.4x payout):
  Breakeven prob = 1/17.4 = 5.75%
  Nếu model predict calibrated_prob = 0.08 (8%) → EV positive
  → Quarter Kelly ≈ 1.2% bankroll

  Nhưng: Model cần đạt calibrated_prob > 5.75% cho ít nhất 1 số/ngày
  → Rất khó nếu draw gần random
  → Kiểm tra: bao nhiêu ngày trong 3650 ngày có ít nhất 1 số với prob > 5.75%?
```

---

## 🎯 PHẦN 5: CHIẾN LƯỢC THỰC TẾ — PHÂN TẦNG RỦI RO

### 5.1 — Thứ Tự Ưu Tiên Implement (từ đơn giản đến phức tạp)

```
TẦNG 0 (Baseline — Nên làm TRƯỚC bất kỳ ML nào):
  ├── Chạy Chi-squared uniformity test
  ├── Chạy Ljung-Box autocorrelation test
  ├── Chạy Bayesian Frequency Ranker (không cần train ML)
  └── Nếu baseline không beat random → DỪNG LẠI

TẦNG 1 (Nếu baseline cho thấy có signal):
  ├── LightGBM LambdaRank (thay XGBoost binary)
  ├── 3-Way Walk-Forward Split
  └── Calibration + ECE check trước Kelly

TẦNG 2 (Production optimization):
  ├── HMM Regime Detection
  ├── Stacking Ensemble (LGBMRanker + Bayesian + GAN-based)
  └── Tweedie cho Match3 (thay Poisson)
```

### 5.2 — Framework Đánh Giá Thực Tế (Không Bị Lừa Bởi Backtest)

```python
def evaluation_checklist(model, holdout_df, n_simulations=1000):
    """
    5 câu hỏi phải trả lời được trước khi trade thật:
    """
    checks = {}

    # 1. Sharpe Ratio của PnL curve có > 0.5 không?
    pnl_series = simulate_trading(model, holdout_df)
    sharpe = pnl_series.mean() / pnl_series.std() * np.sqrt(252)
    checks['sharpe > 0.5'] = sharpe > 0.5

    # 2. Maximum Drawdown có < 30% không?
    cum_pnl = pnl_series.cumsum()
    max_dd = (cum_pnl.cummax() - cum_pnl).max()
    checks['max_drawdown < 30%'] = max_dd < 0.30

    # 3. Win Rate tối thiểu so với base rate
    wins = (pnl_series > 0).mean()
    checks['win_rate > base_rate * 3'] = wins > p_top3 * 3

    # 4. Monte Carlo: Xác suất PnL dương sau 365 ngày > 60%?
    mc_results = []
    for _ in range(n_simulations):
        sim = np.random.choice(pnl_series, size=365, replace=True)
        mc_results.append(sim.sum())
    prob_positive = (np.array(mc_results) > 0).mean()
    checks['mc_prob_positive > 60%'] = prob_positive > 0.60

    # 5. Nếu fail: Kiểm tra xem có phải luck hay skill
    # Bằng cách scramble labels và train lại
    # Nếu scrambled model đạt PnL tương tự → model gặp may, không phải skill
    checks['permutation_test_passed'] = run_permutation_test(model, holdout_df)

    return checks
```

---

## 📋 PHẦN 6: SUMMARY — CÁC THAY ĐỔI ĐỀ XUẤT CHO PLAN v3.0

| # | Thay đổi | Ưu tiên | Thời gian ước tính |
|---|---|:---:|---|
| 1 | Chạy Chi-squared + Autocorrelation test TRƯỚC | 🔴 | 2 giờ |
| 2 | Thêm BayesianFrequencyRanker làm baseline bắt buộc | 🔴 | 4 giờ |
| 3 | Đổi metric từ AUC sang PR-AUC + Brier Score | 🔴 | 2 giờ |
| 4 | Đổi XGBoost binary → LightGBM LambdaRank cho Top3 | 🟠 | 1 ngày |
| 5 | Thêm Calibration step (Isotonic Regression) trước Kelly | 🟠 | 4 giờ |
| 6 | 3-Way Split (train/val/holdout) thay 2-Way | 🟠 | 4 giờ |
| 7 | Đổi Poisson → Tweedie Regression cho Match3 | 🟡 | 4 giờ |
| 8 | HMM Regime Detection layer | 🟡 | 2 ngày |
| 9 | Stacking Ensemble (LambdaRank + Bayesian) | 🟡 | 2 ngày |
| 10 | Permutation test để phân biệt Luck vs Skill | 🟢 | 4 giờ |

---

## ⚡ PHẦN 7: LỜI KHUYÊN TRỰC TIẾP TỪ HỘI ĐỒNG

> **"The most important question is not how to improve the model. It's whether there's anything to model."**

**3 sự thật khắc nghiệt về Match:**

**1. Nếu draw thực sự uniform random** → Mọi model đều converge về 0 alpha sau đủ số lần trade. Walk-Forward sẽ chứng minh điều này trong vài tuần. Chi-squared test là cách nhanh nhất để kiểm tra.

**2. Nếu có bias nhỏ** → Bayesian Frequency Ranker (không có tham số, không overfit) sẽ capture được nó tốt hơn XGBoost với 17 engineered features. Less is more khi signal-to-noise thấp.

**3. Nếu có regime changes** → Model train trên 10 năm với Full Pool sẽ bị dominated bởi regimes cũ. Recent-biased training (exponential decay weight) quan trọng hơn nhiều so với scale_pos_weight.

**Thứ tự khuyến nghị:**
```
Tuần 1: Chi-squared test + Bayesian Baseline → Có signal không?
Tuần 2: Nếu có → LightGBM LambdaRank + 3-Way Split
Tuần 3: Calibration + ECE → Kelly có an toàn không?
Tuần 4: Paper trading (không tiền thật) 30 ngày → Sharpe > 0.5?
Tuần 5+: Chỉ khi Sharpe > 0.5 mới xem xét capital allocation thật
```

---
*Hội Đồng: Data Scientist · ML Engineer · AI Architect — 2026-06-28*
