# Sprint 20 Master Plan — Đánh Giá Toàn Diện & Top Xuất Cải Tiến
*Hội đồng chuyên gia: ML Engineer · MLOps Architect · Quantitative Analyst*
*Tài liệu đánh giá: sprint-20-master-plan.md (Phased Deployment A → B)*

---

## Mục lục

1. [Đánh giá tổng thể Plan A → B](#1-Allocate-giá-tổng-thể)
2. [Vấn Top lõi: Probation 14 ngày cứng](#2-vấn-Top-probation-14-ngày)
3. [Giải pháp: Dynamic Agent Lifecycle](#3-dynamic-lifecycle)
4. [M6 Walk-Forward Optuna — Đánh giá chi tiết](#4-m6-walk-forward-optuna)
5. [M5 HMM/GMM — Đánh giá và cảnh báo](#5-m5-hmm-gmm)
6. [M7 Isolation Forest — Đánh giá và hướng dẫn](#6-m7-isolation-forest)
7. [Phase A → B Transition — Rủi ro chưa được Top cập](#7-phase-transition-risks)
8. [Nightly Maintenance — Bổ sung chi tiết](#8-nightly-maintenance)
9. [Thứ tự thực hiện Top xuất](#9-thứ-tự-thực-hiện)
10. [Code snippets tham khảo](#10-code-snippets)

---

## 1. Đánh giá tổng thể

Plan Sprint 20 (Phased Deployment) là một bước tiến rất lớn về tư duy triển khai. Việc tách Phase A (xây Swarm Foundation trước) và Phase B (kích hoạt Meta-Learner sau khi có đủ OOF data) là **quyết định đúng nhất trong toàn bộ plan** — đây chính xác là cách các hedge fund thực sự triển khai hệ thống multi-model: không bao giờ kích hoạt meta-layer khi base layer chưa ổn định.

Các nâng cấp M5 (HMM), M6 (Walk-Forward Optuna), M7 (Isolation Forest) đều đúng hướng — nâng từ threshold cứng sang học máy thực sự.

**Tuy nhiên có 4 vấn đề kỹ thuật cần giải quyết:**

| # | Vấn Top | Tầng | Mức độ |
|---|---|---|---|
| 1 | Probation 14 ngày cứng — bỏ lỡ slow-burn agents | Agent Lifecycle | Blocking |
| 2 | M6 Walk-Forward — thiếu cơ chế warm-up 1 lần đầu | M6 | Quan trọng |
| 3 | Phase A→B trigger chưa định nghĩa rõ | Architecture | Quan trọng |
| 4 | Nightly Maintenance thứ tự bước chưa cụ thể | MLOps | Cần bổ sung |

---

## 2. Vấn Top Probation 14 ngày cứng

### Câu hỏi thực tế

> *"Nếu 1 agent thua 14 ngày nhưng đến ngày 15 nó thắng rất đậm — thậm chí ngày 60 mới thắng thì vẫn đem lại lợi nhuận. Liệu 14 ngày có ổn không?"*

**Không.** 14 ngày cứng là sai về triết lý vì nó giả định tất cả agents đều biểu hiện năng lực trong 14 ngày đầu. Thực tế có 4 kiểu agent hoàn toàn khác hành vi:

| Kiểu | Hành vi | 14 ngày đầu | Thực chất |
|---|---|---|---|
| Fast-win | Thắng sớm, ổn định | PnL dương sớm | Đúng — giữ lại |
| Slow-burn | Thua đầu rồi nổ mạnh | PnL âm hoặc bằng 0 | **Bị giết oan** |
| Noise | Random walk không có xu hướng | Ngẫu nhiên | Cần đào thải |
| Regime-specific | Ngủ đông, chỉ nổ đúng regime | Flat hoàn toàn | Bị giết oan |

Vấn Top cốt lõi: **hệ thống không thể phân biệt Slow-burn với Noise chỉ trong 14 ngày**. Cả hai đều có PnL xấu. Nhưng Slow-burn có xu hướng (trend dương dù chậm), còn Noise không có xu hướng. 14 ngày quá ngắn để nhìn ra xu hướng này.

### Ví dụ cụ thể bằng số

Giả sử agent chuyên Allocate Top 2 với chu kỳ ~30 ngày (thường thấy trong Match):
- Ngày 1-14: Chưa đến đỉnh chu kỳ → thua 8/14 ngày, bankroll giảm 40%
- Ngày 15-28: Chu kỳ nổ → thắng 10/14 ngày, bankroll tăng 180%
- Net PnL 28 ngày: +108% — agent xuất sắc

Với probation 14 ngày cứng: agent bị khai tử ở ngày 14, DNA bị đưa vào Graveyard, Optuna không được phép sinh lại → **mất vĩnh viễn một chiến lược tốt**.

---

## 3. Dynamic Agent Lifecycle

Thay thế hard 14 ngày bằng cơ chế lifecycle động với 3 cơ chế bổ sung nhau:

### 3.1 — Extended Probation (cơ chế chính)

```python
@dataclass
class AgentLifecycleConfig:
    # Probation cơ bản
    base_probation_days: int = 14
    max_probation_days: int = 45      # Ceiling — không kéo dài mãi
    
    # Điều kiện gia hạn probation
    extend_if_pnl_trend_positive: bool = True  # PnL đang hồi phục dù âm
    extend_if_pnl_breakeven: bool = True       # PnL ≈ 0, chưa kết luận được
    
    # Điều kiện khai tử sớm (trước 14 ngày)
    early_kill_bankroll_threshold: float = 0.10  # Mất 90% vốn = kill ngay
    early_kill_consecutive_losses: int = 10      # Thua 10 ngày liên tiếp = kill ngay


def should_kill_agent(agent: AgentProfile,
                      today_regime: str,
                      cfg: AgentLifecycleConfig) -> tuple[bool, str]:
    """
    Trả về (should_kill: bool, reason: str).
    Logic phân cấp: kiểm tra fast-kill trước, rồi mới xét gia hạn.
    """
    # ── Fast-kill: mất vốn quá nặng, không thể hồi phục ──
    if agent.bankroll_pct < cfg.early_kill_bankroll_threshold:
        return True, "bankrupt_early"
    
    if agent.consecutive_losses >= cfg.early_kill_consecutive_losses:
        return True, "consecutive_loss_streak"
    
    # ── Chưa hết probation — chưa đủ dữ liệu để quyết định ──
    if agent.days_alive < cfg.base_probation_days:
        return False, "still_in_base_probation"
    
    # ── Bankroll OK — không cần xét thêm ──
    if agent.bankroll_pct >= 0.80:
        return False, "healthy"
    
    # ── Bankroll thấp (20-80%) — xét xu hướng ──
    if agent.bankroll_pct < 0.20:
        pnl_trend = compute_pnl_slope(agent, lookback=7)  # Xu hướng 7 ngày gần nhất
        
        # Đang hồi phục → gia hạn nếu chưa vượt max
        if pnl_trend > 0 and agent.days_alive < cfg.max_probation_days:
            return False, "extended_recovering"
        
        # Regime Trending → không khai tử agent M3 (Trending agents)
        if today_regime == 'trending' and agent.module == 'm3':
            return False, "hibernated_regime_mismatch"
        
        # Không có dấu hiệu hồi phục và vượt max → khai tử
        return True, "bankrupt_no_recovery"
    
    return False, "monitoring"


def compute_pnl_slope(agent: AgentProfile, lookback: int = 7) -> float:
    """
    Hệ số góc của đường thẳng hồi quy tuyến tính qua PnL N ngày gần nhất.
    > 0: đang hồi phục (dù PnL vẫn âm)
    < 0: đang xấu đi
    """
    recent_pnl = agent.get_daily_pnl(days=lookback)
    if len(recent_pnl) < 3:
        return 0.0
    x = np.arange(len(recent_pnl))
    slope, _ = np.polyfit(x, recent_pnl, 1)
    return float(slope)
```

### 3.2 — Hibernation Mode (cho Regime-specific agents)

Thay vì khai tử agent chuyên Trending khi thị trường đang Ranging, hệ thống **đưa vào trạng thái ngủ đông** — không tốn tài nguyên tính toán, không mất DNA quý giá.

```python
class HibernationManager:
    """
    Agent Regime-specific (M3 Trending agents) không bị khai tử khi
    regime không phù hợp. Chúng được đưa vào hibernation và Allocate thức
    khi regime phù hợp trở lại.
    """
    
    REGIME_MODULE_AFFINITY = {
        'm1': ['ranging', 'chaos'],     # M1 Thống kê tốt nhất khi ranging
        'm2': ['trending', 'ranging'],  # M2 Huyền học ổn trong mọi regime
        'm3': ['trending'],             # M3 Trending CHỈ tốt khi trending
    }
    
    def should_hibernate(self, agent: AgentProfile,
                         current_regime: str) -> bool:
        affinity = self.REGIME_MODULE_AFFINITY.get(agent.module, [])
        return current_regime not in affinity
    
    def hibernate(self, agent: AgentProfile, reason: str):
        agent.status = 'hibernating'
        agent.hibernation_start = datetime.now().isoformat()
        agent.hibernation_reason = reason
        # Không tốn Elo decay khi ngủ đông
        agent.decay_paused = True
    
    def try_wake(self, agent: AgentProfile,
                 current_regime: str) -> bool:
        """Đánh thức khi regime phù hợp trở lại."""
        affinity = self.REGIME_MODULE_AFFINITY.get(agent.module, [])
        if current_regime in affinity:
            agent.status = 'active'
            agent.decay_paused = False
            # Reset bankroll một phần khi tái kích hoạt
            agent.bankroll = max(agent.bankroll, agent.initial_bankroll * 0.5)
            return True
        return False
    
    def cleanup_long_hibernators(self, agents: list,
                                 max_hibernate_days: int = 90):
        """
        Agent ngủ đông > 90 ngày mà không có cơ hội nào → khai tử.
        Tránh tích lũy "zombie sleeping agents".
        """
        for agent in agents:
            if agent.status == 'hibernating':
                days = compute_days_since(agent.hibernation_start)
                if days > max_hibernate_days:
                    agent.status = 'dead'
                    agent.cause_of_death = 'hibernation_timeout'
```

### 3.3 — Opportunity Cost Score (đánh giá chi phí cơ hội)

Trước khi khai tử, tính toán **chi phí cơ hội** nếu agent sống thêm N ngày với bankroll tối thiểu:

```python
def compute_opportunity_cost(agent: AgentProfile,
                              extend_days: int = 14,
                              min_bankroll_fraction: float = 0.10) -> dict:
    """
    Ước tính: nếu cho agent sống thêm 14 ngày với 10% bankroll ban đầu,
    worst-case mất thêm bao nhiêu? Expected value là bao nhiêu?
    """
    min_bankroll = agent.initial_bankroll * min_bankroll_fraction
    
    # Worst case: thua hết 10% bankroll còn lại
    worst_case_loss = min_bankroll
    
    # Best case: dựa vào historical win-rate của stream này
    stream_avg_roi = get_stream_historical_roi(agent.stream, lookback_days=180)
    expected_gain = min_bankroll * stream_avg_roi * extend_days
    
    # Expected value = E[gain] - E[loss]
    win_rate = agent.win_count / max(agent.total_bets, 1)
    ev = win_rate * expected_gain - (1 - win_rate) * worst_case_loss
    
    return {
        'worst_case_loss': worst_case_loss,
        'expected_gain': expected_gain,
        'ev': ev,
        'recommendation': 'extend' if ev > 0 else 'kill'
    }
```

### 3.4 — Tóm tắt: Cây quyết định kill/keep

```
Agent bankroll < 20%?
├── KHÔNG → Tiếp tục theo dõi bình thường
└── CÓ →
    ├── Mất > 90% hoặc thua 10 ngày liên tiếp?
    │   └── CÓ → Kill ngay (fast-kill, không crossover)
    ├── PnL trend 7 ngày đang dương (hồi phục)?
    │   └── CÓ + days_alive < 45 → Gia hạn 14 ngày
    ├── Regime không phù hợp với module?
    │   └── CÓ (vd M3 trong Ranging) → Hibernate, không kill
    ├── Opportunity Cost EV > 0?
    │   └── CÓ → Gia hạn thêm với bankroll tối thiểu
    └── Tất cả trên đều Không → Kill + Crossover attempt
```

---

## 4. M6 Walk-Forward Optuna — Đánh giá chi tiết

### Điểm rất tốt

Việc nhúng Optuna vào Walk-Forward để tìm optimal window size là nâng cấp đúng hướng. Đặc biệt, ý tưởng **Historical Window Matrix** `[Tháng/Năm] → [Optimal Lookback Window]` là thiết kế xuất sắc — thay vì một giá trị cứng, hệ thống học được rằng "tháng 8 năm nào cũng cần lookback dài hơn vì chu kỳ thiên văn".

### Vấn Top còn lại: Cold Start ngày đầu tiên

Plan Top cập Walk-Forward nhưng không giải quyết: **ngày đầu tiên hệ thống live, chưa có Historical Window Matrix** → M6 chạy với default hoặc crash.

```python
def build_historical_window_matrix(
        historical_data: pd.DataFrame,
        optuna_n_trials: int = 50,
        min_train_months: int = 6) -> dict:
    """
    Chạy MỘT LẦN trước khi live để build matrix.
    Lưu vào m6_prewarm_state.pkl.
    
    Walk-Forward: với mỗi tháng T, Optuna chỉ được dùng data trước T.
    """
    matrix = {}
    all_months = pd.period_range(
        historical_data['date'].min(),
        historical_data['date'].max(),
        freq='M'
    )
    
    for i, month in enumerate(all_months):
        if i < min_train_months:
            matrix[str(month)] = 90  # Default khi chưa đủ data
            continue
        
        # Chỉ dùng data TRƯỚC tháng T (zero-leakage)
        train_cutoff = month.to_timestamp()
        train_data = historical_data[
            historical_data['date'] < train_cutoff
        ]
        
        def objective(trial):
            window = trial.suggest_int('window', 30, 500)
            score = evaluate_kb_accuracy(train_data, window)
            return score
        
        study = optuna.create_study(direction='maximize')
        study.optimize(objective, n_trials=optuna_n_trials, show_progress_bar=False)
        
        optimal_window = study.best_params['window']
        matrix[str(month)] = optimal_window
    
    # Lưu matrix
    with open('cache/m6_prewarm_state.pkl', 'wb') as f:
        pickle.dump(matrix, f)
    
    print(f"[M6 PREWARM] Matrix built for {len(matrix)} months")
    print(f"[M6 PREWARM] Window range: {min(matrix.values())} - {max(matrix.values())} days")
    return matrix


def get_current_optimal_window(date: str,
                                matrix: dict,
                                fallback: int = 90) -> int:
    """Tra cứu window tối ưu cho một ngày cụ thể."""
    month_key = str(pd.Period(date, freq='M'))
    return matrix.get(month_key, fallback)
```

### Tối ưu thêm: Multi-objective Optuna

Thay vì optimize chỉ Win Rate, dùng Pareto-optimal solution cho cả Win Rate và Sharpe:

```python
def objective_multi(trial, train_data):
    window = trial.suggest_int('window', 30, 500)
    results = evaluate_kb_accuracy_full(train_data, window)
    # Trả về tuple cho multi-objective
    return results['win_rate'], results['sharpe_ratio']

study = optuna.create_study(
    directions=['maximize', 'maximize'],  # Maximize cả hai
    sampler=optuna.samplers.NSGAIISampler()  # NSGA-II cho multi-objective
)
```

---

## 5. M5 HMM/GMM — Đánh giá và cảnh báo

### Đúng hướng

Nâng từ Shannon Entropy tĩnh lên HMM/GMM là bước tiến đúng. HMM đặc biệt phù hợp vì có **hidden states** (thị trường không tự công bố đang ở trạng thái nào) và **temporal dependencies** (trạng thái hôm nay phụ thuộc hôm qua).

### Cảnh báo: Số lượng trạng thái

Plan Top xuất 3 states (Trending/Ranging/Chaos). Tuy nhiên HMM không biết trước mình cần bao nhiêu states — nếu cố định 3, model có thể:
- Bị overfit vào 3 chế độ không thực sự tồn tại trong data
- Bỏ lỡ chế độ thứ 4 (ví dụ: "Low-volatility Trending" khác với "High-volatility Trending")

**Giải pháp: dùng BIC để chọn số states tối ưu:**

```python
from hmmlearn import hmm

def find_optimal_hmm_states(features: np.ndarray,
                             max_states: int = 6) -> tuple[hmm.GaussianHMM, int]:
    """
    Thử từ 2 đến max_states, chọn model có BIC thấp nhất.
    BIC penalize model phức tạp → tránh overfit.
    """
    best_bic = np.inf
    best_model = None
    best_n = 3  # Default
    
    for n_states in range(2, max_states + 1):
        model = hmm.GaussianHMM(
            n_components=n_states,
            covariance_type='full',
            n_iter=100,
            random_state=42
        )
        try:
            model.fit(features)
            bic = -2 * model.score(features) + \
                  n_states * np.log(len(features))
            if bic < best_bic:
                best_bic = bic
                best_model = model
                best_n = n_states
        except Exception:
            continue
    
    print(f"[M5 HMM] Optimal states: {best_n} (BIC={best_bic:.2f})")
    return best_model, best_n


def map_hidden_states_to_regime(model: hmm.GaussianHMM,
                                 state_id: int,
                                 features_df: pd.DataFrame) -> str:
    """
    HMM không gán nhãn states — ta phải tự map.
    Dùng đặc trưng của từng state để gán nhãn.
    """
    state_means = model.means_[state_id]
    entropy_mean = state_means[0]   # Feature index 0: entropy
    gap_mean = state_means[1]       # Feature index 1: average gan
    
    if entropy_mean > 0.9:
        return 'chaos'
    elif gap_mean < 5:
        return 'trending'
    else:
        return 'ranging'
```

### Retrain hàng tuần — cần version lock

HMM retrain hàng tuần → state mapping có thể thay đổi (state 0 tuần này là Trending, tuần sau là Ranging). Cần lưu mapping vào file và verify consistency:

```python
def save_hmm_with_mapping(model, state_mapping: dict, week: str):
    """Lưu model + mapping vào file có versioning."""
    payload = {
        'model': model,
        'state_mapping': state_mapping,  # {0: 'trending', 1: 'ranging', 2: 'chaos'}
        'trained_at': week,
        'n_states': model.n_components
    }
    path = f"models/m5_hmm_{week}.pkl"
    joblib.dump(payload, path)
    # Cập nhật symlink latest
    shutil.copy(path, "models/m5_hmm_latest.pkl")
```

---

## 6. M7 Isolation Forest — Đánh giá và hướng dẫn

### Đúng hướng

Isolation Forest là lựa chọn tốt hơn KL Divergence vì:
- Không cần định nghĩa threshold cứng (0.15) — threshold được học từ data
- Hoạt động tốt với high-dimensional anomalies
- Tự động cập nhật "normal" khi thêm data mới

### Implementation chi tiết

```python
from sklearn.ensemble import IsolationForest

class MLCircuitBreaker:
    def __init__(self, 
                 contamination: float = 0.02,  # Giả sử 2% ngày là bất thường
                 retrain_days: int = 7):
        self.contamination = contamination
        self.retrain_days = retrain_days
        self.model = None
        self.last_trained = None
        self.circuit_open = False
    
    def build_features(self, results_df: pd.DataFrame) -> np.ndarray:
        """
        Features mô tả phân phối kết quả ngày hôm đó.
        Cần đủ chiều để Isolation Forest nhận diện pattern.
        """
        return np.column_stack([
            results_df['digit_entropy'],          # Shannon entropy
            results_df['head_digit_gini'],        # Gini coefficient đầu số
            results_df['tail_digit_gini'],        # Gini coefficient đuôi số
            results_df['top_prize_modulo_10'],    # Số cuối giải ĐB
            results_df['consecutive_repeat_rate'],# Tỷ lệ số lặp lại
            results_df['prize_sum_zscore'],       # Z-score tổng giải
        ])
    
    def train(self, historical_data: pd.DataFrame):
        X = self.build_features(historical_data)
        self.model = IsolationForest(
            contamination=self.contamination,
            n_estimators=200,
            random_state=42,
            n_jobs=-1
        )
        self.model.fit(X)
        self.last_trained = datetime.now()
    
    def check(self, today_result: pd.Series) -> dict:
        """
        Trả về anomaly score và quyết định circuit breaker.
        score < 0: anomaly, score > 0: normal
        """
        if self.model is None:
            return {'anomaly': False, 'score': 0, 'action': 'NORMAL'}
        
        X = self.build_features(today_result.to_frame().T)
        score = self.model.score_samples(X)[0]
        is_anomaly = self.model.predict(X)[0] == -1
        
        # Mức độ anomaly
        percentile = self._get_percentile(score)
        
        if percentile > 99:  # Extreme anomaly
            self.circuit_open = True
            action = 'CIRCUIT_BREAKER_OPEN'
        elif percentile > 95:  # Moderate anomaly
            action = 'REDUCE_STAKE_50PCT'
        else:
            self.circuit_open = False
            action = 'NORMAL'
        
        return {
            'anomaly': is_anomaly,
            'score': float(score),
            'percentile': percentile,
            'action': action,
            'circuit_open': self.circuit_open
        }
    
    def maybe_retrain(self, historical_data: pd.DataFrame):
        """Retrain nếu đã qua retrain_days kể từ lần cuối."""
        if self.last_trained is None:
            self.train(historical_data)
            return
        days_since = (datetime.now() - self.last_trained).days
        if days_since >= self.retrain_days:
            self.train(historical_data)
```

### Cảnh báo: Contamination parameter

`contamination=0.02` (2%) là giả định — cần validate trên lịch sử. Nếu trong 5 năm train_pool thực sự có bao nhiêu ngày "bất thường" (thay đổi lồng cầu, lỗi kỹ thuật), dùng tỷ lệ đó thay vì ước đoán.

---

## 7. Phase A → B Transition — Rủi ro chưa Top cập

Plan nêu "sau 30-90 ngày OOF data" thì kích hoạt Phase B, nhưng không định nghĩa rõ **điều kiện kích hoạt**. Nếu không cụ thể, sẽ có hai rủi ro:

1. Kích hoạt Phase B quá sớm → M4 train trên data không đủ → Garbage In, Garbage Out
2. Không bao giờ kích hoạt vì không có metric rõ ràng để đánh giá "sẵn sàng"

**Điều kiện kích hoạt Phase B được định nghĩa rõ:**

```python
PHASE_B_READINESS_CRITERIA = {
    # Điều kiện dữ liệu
    'min_oof_days': 60,                    # Tối thiểu 60 ngày OOF predictions
    'min_active_agents_per_stream': 10,    # Mỗi stream phải có ≥ 10 agent active
    'min_streams_with_positive_pnl': 4,   # ≥ 4/6 streams đang có PnL dương
    
    # Điều kiện chất lượng agent
    'min_avg_elo_spread': 150,             # Elo phân hóa rõ (max-min ≥ 150)
    'min_top_agent_prudex': 0.50,         # Agent tốt nhất PRUDEX ≥ 0.50
    
    # Điều kiện ổn định
    'min_stable_days': 14,                 # 14 ngày liên tiếp không có mass die-off
    'max_daily_death_rate': 0.10,          # Không quá 10% agents chết mỗi ngày
}

def check_phase_b_readiness(swarm_state: dict) -> tuple[bool, list]:
    """
    Trả về (is_ready, failed_criteria).
    Tất cả criteria phải pass để kích hoạt Phase B.
    """
    failed = []
    
    for criterion, threshold in PHASE_B_READINESS_CRITERIA.items():
        actual = swarm_state.get(criterion, 0)
        if actual < threshold:
            failed.append(f"{criterion}: {actual:.2f} < {threshold}")
    
    is_ready = len(failed) == 0
    return is_ready, failed
```

---

## 8. Nightly Maintenance — Thứ tự bước cụ thể

Plan Top cập nightly_maintenance.py là "trái tim hệ thống" nhưng chưa định nghĩa thứ tự bước. Thứ tự quan trọng vì có dependencies:

```python
def run_nightly_maintenance(date: str):
    """
    Chạy lúc 18:35 sau khi MB có kết quả.
    Thứ tự bước có dependencies — không được đảo.
    """
    log.info(f"[NIGHTLY] Starting maintenance for {date}")
    
    # ── BƯỚC 1: Load kết quả thực tế ──
    # Phải làm trước tất cả — mọi thứ phụ thuộc vào kết quả này
    results = load_grading_results(date)
    
    # ── BƯỚC 2: M7 Anomaly check ──
    # Kiểm tra trước khi cập nhật Elo — nếu kết quả bất thường, không update
    anomaly = circuit_breaker.check(results)
    if anomaly['action'] == 'CIRCUIT_BREAKER_OPEN':
        log.warning("[NIGHTLY] Circuit breaker open — skipping Elo updates")
        send_telegram(f"⚠️ M7 Circuit Breaker kích hoạt ngày {date}: {anomaly}")
        return  # Dừng toàn bộ — không cập nhật gì khi data bất thường
    
    # ── BƯỚC 3: Grade tất cả agents ──
    for agent in get_active_agents():
        result = grade_agent(agent, results)
        agent.last_result = result
        agent.consecutive_losses = (agent.consecutive_losses + 1) if not result.won else 0
    
    # ── BƯỚC 4: Cập nhật Elo + PRUDEX ──
    # Phải sau grading (bước 3)
    for agent in get_active_agents():
        agent.elo = update_elo(agent, agent.last_result.won)
        agent.elo = apply_confidence_decay(agent)
        agent.prudex_score = compute_prudex_score(agent, get_active_agents())
    
    # ── BƯỚC 5: M6 Feedback update ──
    # Phải sau grading (bước 3) — cập nhật KB accuracy
    kb_calibrator.update(date, 
                          kb_predictions=get_m2_predictions(date),
                          actual_numbers=results.winning_numbers)
    
    # ── BƯỚC 6: Agent lifecycle decisions ──
    # Phải sau PRUDEX update (bước 4)
    today_regime = regime_detector.get_current_regime()
    for agent in get_active_agents():
        should_kill, reason = should_kill_agent(agent, today_regime, lifecycle_cfg)
        if should_kill:
            child = attempt_crossover(agent, get_top_agents(), graveyard)
            if child:
                register_agent(child)
            kill_agent(agent, reason)
    
    # ── BƯỚC 7: Sinh agents mới bù quân số ──
    # Phải sau lifecycle (bước 6) — biết cần bổ sung bao nhiêu
    for stream in ALL_STREAMS:
        deficit = compute_agent_deficit(stream, get_active_agents())
        if deficit > 0:
            new_agents = generate_with_diversity_quota(stream, deficit, graveyard)
            for a in new_agents:
                register_agent(a)
    
    # ── BƯỚC 8: Incremental retrain models ──
    # Phải sau agents mới (bước 7)
    if should_retrain_today(date):
        for stream in ALL_STREAMS:
            incremental_retrain(stream, new_data=get_last_n_days(30))
    
    # ── BƯỚC 9: M5 Regime retrain (weekly) ──
    if is_weekly_retrain_day(date):
        regime_detector.retrain(get_last_n_days(365))
        circuit_breaker.maybe_retrain(get_last_n_days(365))
    
    # ── BƯỚC 10: Phase B readiness check ──
    is_ready, failed = check_phase_b_readiness(get_swarm_state())
    if is_ready and not PHASE_B_ACTIVE:
        activate_phase_b()
        send_telegram(f"🚀 Phase B activated on {date}!")
    
    # ── BƯỚC 11: Báo cáo Telegram ──
    report = generate_daily_report(date)
    send_telegram(report.to_markdown())
    
    log.info(f"[NIGHTLY] Maintenance complete for {date}")
```

---

## 9. Thứ tự thực hiện Top xuất

### Phase A — Sprint 20 tuần 1-2

- [ ] Implement `should_kill_agent()` với Dynamic Lifecycle thay thế hard 14 ngày
- [ ] Implement `HibernationManager` cho regime-specific agents
- [ ] Implement `compute_opportunity_cost()` trước mọi quyết định kill
- [ ] Pre-warm M6: chạy `build_historical_window_matrix()` một lần trên train_pool
- [ ] Implement `MLCircuitBreaker` với Isolation Forest, thay KL Divergence cứng

### Phase A — Sprint 20 tuần 3-4

- [ ] M5 HMM với `find_optimal_hmm_states()` + BIC selection
- [ ] `check_phase_b_readiness()` với criteria rõ ràng
- [ ] `run_nightly_maintenance()` với thứ tự bước đầy đủ
- [ ] Walk-Forward Optuna cho M6 với multi-objective (Win Rate + Sharpe)

### Phase B — Kích hoạt khi criteria đủ

- [ ] Kích hoạt M4 với OOF predictions từ Phase A
- [ ] Tích hợp Regime-Aware Kelly
- [ ] Full PRUDEX leaderboard + Dashboard

---

## 10. Code Snippets tóm tắt

### Kiểm tra trước mỗi kill decision

```python
# Thứ tự kiểm tra — không được bỏ bước nào
def full_kill_check(agent, regime, all_agents, graveyard, cfg):
    # 1. Fast-kill (không cần OC check)
    if agent.bankroll_pct < 0.10 or agent.consecutive_losses >= 10:
        return 'kill_fast'
    
    # 2. Còn trong probation hoặc bankroll ổn
    if agent.days_alive < 14 or agent.bankroll_pct >= 0.80:
        return 'keep'
    
    # 3. Bankroll thấp — xét xu hướng
    slope = compute_pnl_slope(agent, lookback=7)
    if slope > 0 and agent.days_alive < 45:
        return 'extend'
    
    # 4. Regime không phù hợp → hibernate thay vì kill
    affinity = REGIME_MODULE_AFFINITY.get(agent.module, [])
    if regime not in affinity:
        return 'hibernate'
    
    # 5. Opportunity cost check
    oc = compute_opportunity_cost(agent, extend_days=14)
    if oc['ev'] > 0:
        return 'extend_minimal_bankroll'
    
    # 6. Tất cả check đều fail → kill
    return 'kill_with_crossover'
```

### Dynamic weight ramp cho probation

```python
def get_vote_weight(agent: AgentProfile) -> float:
    """Weight tăng dần theo days_alive, không hard-cut ở ngày 14."""
    if agent.status == 'hibernating':
        return 0.0
    if agent.status == 'dead':
        return 0.0
    if agent.status == 'probation':
        # Smooth ramp: 0.05 → 0.30 trong 45 ngày
        return min(0.05 + agent.days_alive * (0.25/45), 0.30)
    if agent.status == 'active':
        return agent.elo / 1000.0
    if agent.status == 'legend':
        return min(agent.elo / 1000.0 * 1.2, 2.0)
    return 0.0
```

---

*Tài liệu được tạo bởi Hội đồng chuyên gia AI sau khi review sprint-20-master-plan.md*
*Version: 1.0 | Câu hỏi: Dynamic Agent Lifecycle vs Hard 14-day Probation*
*Tiếp nối: sprint-19-expert-review.md · sprint-20-full-review-v2.1.md*
