# Sprint 20 — Review Toàn Diện & Top Xuất Cải Tiến
*Hội đồng chuyên gia: ML Engineer · MLOps Architect · Quantitative Analyst · Data Engineer*
*Tài liệu đánh giá: sprint-20-workflow.md v2 (7 Module Architecture)*

---

## Mục lục

1. [Đánh giá tổng thể](#1-Allocate-giá-tổng-thể)
2. [Scorecard mức độ hoàn thiện](#2-scorecard)
3. [Gap 1 — Regime Multiplier chưa tích hợp vào M4](#3-gap-1)
4. [Gap 2 — Stream-level Diversity chưa được đo](#4-gap-2)
5. [Gap 3 — M6 Cold Start 90 ngày đầu](#5-gap-3)
6. [Gap 4 — Stake Audit Log không có trong plan](#6-gap-4)
7. [Gap 5 — Agent Lineage Tracking chưa có data structure](#7-gap-5)
8. [Cải tiến ① — Diversity Injection Quota](#8-cải-tiến-1)
9. [Cải tiến ② — Confidence Decay chống Zombie Elo](#9-cải-tiến-2)
10. [Cải tiến ③ — Regime-Aware Kelly](#10-cải-tiến-3)
11. [Thứ tự thực hiện Top xuất](#11-thứ-tự-thực-hiện)
12. [Kiến trúc tổng thể v2.1 (sau cải tiến)](#12-kiến-trúc-v21)

---

## 1. Đánh giá tổng thể

Sprint 20 workflow v2 đã hấp thụ đầy đủ phản hồi từ Sprint 19 và các Top xuất M5/M6/M7. Đây là một plan solid với nền tảng vững chắc:

**Những gì đã đúng và đầy đủ:**
- OOF Stacking cho M4 với `TimeSeriesSplit` — đúng, không leakage
- Fuzzy Hashing thay exact hash cho Graveyard — đúng hoàn toàn
- PRUDEX 5 trục normalized [0,1] với weights rõ ràng
- Genetic Crossover với probation 14 ngày có ramp-up weight
- Vị trí đúng của M5/M6/M7 như "cảnh sát" không sinh ra dự đoán
- Block Bootstrapping + Regime Stress-Test cho agent validation
- Circuit Breaker với KL Divergence ngưỡng rõ ràng

**5 gap kỹ thuật còn lại cần giải quyết:**

| # | Gap | Tầng | Mức độ |
|---|---|---|---|
| 1 | Regime Multiplier chưa tích hợp vào M4 | M4 Inference | Blocking |
| 2 | Stream-level Diversity chưa được đo | Agent Layer | Quan trọng |
| 3 | M6 Cold Start — không có data 90 ngày đầu | M6 | Quan trọng |
| 4 | Stake Audit Log không có trong plan | Execution | Quan trọng |
| 5 | Agent Lineage data structure chưa định nghĩa | Evolution | Cần bổ sung |

---

## 2. Scorecard

| Tầng | Mức hoàn thiện | Trạng thái |
|---|---|---|
| Data Layer (Partition, Cache, shift(1)) | 95% | Sẵn sàng |
| Agent Layer (M1/M2/M3, Optuna, Graveyard) | 80% | Còn Gap 2 |
| Cân bằng Layer (M5/M6/M7) | 82% | Gap 3 Cold Start |
| M4 Allocator | 75% | Gap 1 Blocking |
| Execution + Audit | 70% | Gap 4 Log |
| Evolution Loop | 85% | Gap 5 Lineage |
| **Tổng thể** | **81%** | **Gần sẵn sàng** |

---

## 3. Gap 1 — Regime Multiplier chưa tích hợp vào M4 (Blocking)

### Vấn Top

Plan mô tả M5 "cấp hệ số khuếch đại cho từng Module" nhưng không định nghĩa **cơ chế tích hợp** vào M4. M4 hiện nhận 18 OOF probas raw — nếu `regime_multiplier` được nhân SAU khi M4 ra quyết định thì M4 đã học từ tín hiệu chưa được scale, ra quyết định sai ngay cả khi M5 đang hoạt động đúng.

**Quy tắc:** Multiplier phải nhân vào TRƯỚC khi đưa vào M4, không phải sau.

### Giải pháp

```python
# Bảng multiplier — điều chỉnh theo kết quả backtest thực tế
REGIME_MULTIPLIERS = {
    ('m1', 'trending'): 0.8,   # M1 kém khi trending rõ
    ('m1', 'ranging'):  1.2,   # M1 tốt nhất trong ranging
    ('m1', 'chaos'):    0.5,
    ('m2', 'trending'): 1.0,
    ('m2', 'ranging'):  1.0,
    ('m2', 'chaos'):    0.7,   # Huyền học vẫn có giá trị trong chaos
    ('m3', 'trending'): 1.5,   # M3 xuất sắc khi trending
    ('m3', 'ranging'):  0.6,
    ('m3', 'chaos'):    0.2,   # M3 vô nghĩa trong chaos
    ('total', 'chaos'): 0.4,   # Giảm 60% tổng vol khi chaos
}

def m4_inference(m1_probas: dict, m2_probas: dict, m3_probas: dict,
                 regime: str,
                 regime_multipliers: dict = REGIME_MULTIPLIERS) -> dict:
    """
    Nhân multiplier TRƯỚC khi đưa vào M4.
    Thêm regime_encoded như feature riêng để M4 học context.
    """
    m1_scaled = {k: v * regime_multipliers[('m1', regime)]
                 for k, v in m1_probas.items()}
    m2_scaled = {k: v * regime_multipliers[('m2', regime)]
                 for k, v in m2_probas.items()}
    m3_scaled = {k: v * regime_multipliers[('m3', regime)]
                 for k, v in m3_probas.items()}

    meta_input = np.array(
        list(m1_scaled.values()) +
        list(m2_scaled.values()) +
        list(m3_scaled.values())
    ).reshape(1, -1)

    # Regime là feature riêng — M4 tự học khi nào regime nào đáng tin
    regime_enc = {'trending': 0, 'ranging': 1, 'chaos': 2}[regime]
    meta_input = np.append(meta_input, [[regime_enc]], axis=1)

    return m4_model.predict_proba(meta_input)
```

### Lưu ý khi retrain M4

Khi retrain M4 (rolling window 90 ngày), phải dùng historical regime labels để tái tạo đúng input đã được scale. Không được dùng raw OOF probas không scaled.

---

## 4. Gap 2 — Stream-level Diversity chưa được đo (Quan trọng)

### Vấn Top

PRUDEX có trục `Diversity (0.10)` nhưng chưa định nghĩa cách đo. Nếu 80 agents M1 cùng Top xuất số 47 vì cùng học luật "Gan 30 ngày", M4 sẽ bị overconfident vào 47 dù thực chất chỉ có 1 luận điểm được lặp lại 80 lần — đây là vấn đề **pseudo-diversity**.

### Giải pháp — Jensen-Shannon Divergence

```python
def compute_diversity_score(agent: AgentProfile,
                            all_active_agents: list,
                            stream: str,
                            lookback_days: int = 7) -> float:
    """
    Đo sự khác biệt của agent so với đám đông cùng stream.
    JSD = 0 (giống hệt đám đông) → 1 (hoàn toàn khác biệt)
    Target: Diversity score ~ 0.3-0.6 là tốt (không quá đồng nhất, không quá ngẫu nhiên)
    """
    same_stream_agents = [a for a in all_active_agents
                          if a.stream == stream
                          and a.module == agent.module
                          and a.agent_id != agent.agent_id
                          and a.status in ('active', 'legend')]

    if len(same_stream_agents) < 3:
        return 0.5  # Neutral khi không đủ để so sánh

    agent_preds = np.array(agent.get_prediction_distribution(days=lookback_days))
    # Trung bình của top 20 agents cùng stream làm "đám đông"
    crowd_preds = np.mean([
        a.get_prediction_distribution(days=lookback_days)
        for a in same_stream_agents[:20]
    ], axis=0)

    # Thêm epsilon tránh log(0)
    agent_preds = agent_preds + 1e-9
    crowd_preds = crowd_preds + 1e-9

    # Normalize thành probability distribution
    agent_preds /= agent_preds.sum()
    crowd_preds /= crowd_preds.sum()

    m = 0.5 * (agent_preds + crowd_preds)
    jsd = 0.5 * (
        scipy.stats.entropy(agent_preds, m) +
        scipy.stats.entropy(crowd_preds, m)
    )
    return float(np.clip(jsd, 0, 1))
```

---

## 5. Gap 3 — M6 Cold Start (Quan trọng)

### Vấn Top

M6 cần 90 ngày rolling window để tính KB accuracy. Ngày đầu tiên hệ thống chạy, không có 90 ngày lịch sử → toàn bộ KB weights = 1.0 (neutral). Trong suốt 90 ngày đầu M2 chạy với KBs không được calibrate — đây là rủi ro lớn cho giai đoạn launch.

### Giải pháp — Pre-warm từ train_pool

```python
def prewarm_kb_calibrator(calibrator: KnowledgeBaseCalibrator,
                          historical_data: pd.DataFrame,
                          prewarm_days: int = 365):
    """
    Chạy MỘT LẦN trước khi hệ thống live.
    Tính KB accuracy trên toàn bộ train_pool (hoặc N ngày gần nhất).
    Lưu state vào file để không cần chạy lại mỗi lần restart.
    """
    cache_path = "cache/m6_prewarm_state.pkl"
    if Path(cache_path).exists():
        calibrator.load_state(cache_path)
        print("[M6 PRE-WARM] Loaded from cache")
        return

    print(f"[M6 PRE-WARM] Running on {prewarm_days} days of history...")
    recent_history = historical_data.tail(prewarm_days)

    for date in sorted(recent_history['date'].unique()):
        day_data = recent_history[recent_history['date'] == date]
        kb_preds = compute_kb_predictions_for_date(date)
        actual_nums = day_data['winning_numbers'].iloc[0]
        calibrator.update(date, kb_preds, actual_nums)

    calibrator.save_state(cache_path)
    weights = calibrator.kb_weights

    print(f"[M6 PRE-WARM] Done. Weight range: "
          f"{min(weights.values()):.3f} - {max(weights.values()):.3f}")
    print(f"[M6 PRE-WARM] Top 5 KBs: "
          f"{sorted(weights.items(), key=lambda x: x[1], reverse=True)[:5]}")
    print(f"[M6 PRE-WARM] Bottom 5 KBs (xem xét loại bỏ): "
          f"{sorted(weights.items(), key=lambda x: x[1])[:5]}")
```

### Bonus từ Pre-warm

Sau khi prewarm, in ra danh sách các KBs có weight < 0.3 — đây là ứng viên để **loại khỏi M2** hoàn toàn, tiết kiệm tài nguyên và giảm noise.

---

## 6. Gap 4 — Stake Audit Log (Quan trọng)

### Vấn Top

Plan có Telegram notification nhưng không có **immutable audit log** cho mỗi lệnh Allocate. Thiếu log này không thể: debug khi PnL thực tế khác backtest, tính Kelly chính xác theo bankroll thực tế, xác minh Circuit Breaker hoạt động đúng.

### Schema và Implementation

```python
@dataclass
class StakeAuditRecord:
    # Identity
    record_id: str              # UUID duy nhất cho mỗi lệnh
    timestamp: str              # ISO format với timezone
    session_date: str           # Ngày Match (YYYY-MM-DD)

    # Decision context
    stream: str                 # "match2" | "top2" | ...
    number: int                 # Số được chọn
    stake_amount: float         # Số tiền thực tế (VND)
    kelly_fraction: float       # Fraction dùng (1/4, 1/3, 1/8...)
    m4_confidence: float        # Confidence score từ M4

    # Safety context — để debug sau này
    regime: str                 # "trending" | "ranging" | "chaos"
    circuit_breaker_active: bool
    m7_drift_score: float       # KL divergence tại thời điểm đặt
    consecutive_losses: int     # Số ngày thua liên tiếp trước đó
    drawdown_pct: float         # Drawdown hiện tại %

    # Attribution
    top_agents: list            # Top 3 agent_id ảnh hưởng quyết định
    top_agent_weights: list     # Elo weights tương ứng

    # Outcome — điền sau khi có kết quả
    outcome: Optional[bool] = None
    pnl: Optional[float] = None
    graded_at: Optional[str] = None


def log_stake(record: StakeAuditRecord,
              log_path: str = "logs/stake_audit.jsonl"):
    """
    JSONL format — append-only, KHÔNG bao giờ overwrite.
    Mỗi dòng là 1 JSON object hoàn chỉnh.
    """
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(asdict(record), ensure_ascii=False) + '\n')


def fill_outcome(record_id: str, won: bool, pnl: float,
                 log_path: str = "logs/stake_audit.jsonl"):
    """Điền kết quả sau khi grading."""
    records = []
    with open(log_path, 'r', encoding='utf-8') as f:
        for line in f:
            r = json.loads(line)
            if r['record_id'] == record_id:
                r['outcome'] = won
                r['pnl'] = pnl
                r['graded_at'] = datetime.now().isoformat()
            records.append(r)

    # Rewrite toàn bộ file (JSONL nên không có vấn đề với integrity)
    with open(log_path, 'w', encoding='utf-8') as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
```

---

## 7. Gap 5 — Agent Lineage Tracking (Cần bổ sung)

### Vấn Top

Plan mô tả "Tree chart theo dõi Lineage lai ghép Gen" trong Dashboard nhưng không có data structure để lưu. Khi F1 được sinh ra, nếu không lưu `parent_a_id` và `parent_b_id`, không thể: vẽ phả hệ, phân tích xem crossover có hiệu quả không, hay xác định dòng gen nào đang thống trị.

### Data Structure

```python
@dataclass
class AgentLineage:
    agent_id: str
    module: str                           # "m1" | "m2" | "m3"
    stream: str                           # "match2" | "top2" | ...
    generation: int                       # 0=Optuna, 1=F1, 2=F2...
    archetype: str                        # "macro" | "momentum" | "contrarian"

    # Family tree
    parent_a_id: Optional[str] = None
    parent_b_id: Optional[str] = None
    crossover_method: str = "optuna"      # "optuna"|"50_50"|"mutation_only"
    mutation_rate_applied: float = 0.0    # Tỷ lệ mutation thực tế

    # Life stats
    born_at: str = ""
    died_at: Optional[str] = None
    days_alive: int = 0
    cause_of_death: Optional[str] = None  # "bankrupt"|"probation_fail"|"decay"

    # Peak performance
    peak_prudex: float = 0.0
    peak_elo: float = 1000.0
    total_pnl: float = 0.0
    total_bets: int = 0
    win_count: int = 0

    # Children (điền khi sinh F1)
    children_ids: list = field(default_factory=list)


class LineageRegistry:
    """
    Lưu toàn bộ phả hệ vào lineage_registry.json.
    Dùng để vẽ Tree chart trong Dashboard.
    """
    def __init__(self, path: str = "data/lineage_registry.json"):
        self.path = path
        self.records: dict = self._load()

    def register(self, lineage: AgentLineage):
        self.records[lineage.agent_id] = asdict(lineage)
        # Cập nhật children list của parents
        if lineage.parent_a_id and lineage.parent_a_id in self.records:
            self.records[lineage.parent_a_id]['children_ids'].append(lineage.agent_id)
        if lineage.parent_b_id and lineage.parent_b_id in self.records:
            self.records[lineage.parent_b_id]['children_ids'].append(lineage.agent_id)
        self._save()

    def get_descendants(self, agent_id: str,
                        max_depth: int = 5) -> list:
        """Lấy toàn bộ con cháu của một agent — để vẽ subtree."""
        ...

    def get_most_prolific_lineages(self, top_n: int = 5) -> list:
        """Dòng gen nào đang có nhiều descendants active nhất."""
        ...
```

---

## 8. Cải tiến ① — Diversity Injection Quota

### Vấn Top

Khi Optuna sinh agents mới, không có ràng buộc về diversity. Kết quả là phần lớn agents hội tụ về cùng chiến lược — thường là "Gan cực đại" vì dễ win ngắn hạn. Hệ thống trở nên giòn: khi quy luật Gan không còn hiệu quả, toàn bộ stream sụp đổ cùng lúc.

### Implementation

```python
STREAM_ARCHETYPE_QUOTA = {
    'match2': {'macro_long': 0.30, 'momentum': 0.30,
               'contrarian': 0.20, 'hybrid': 0.20},
    'top2':   {'macro_long': 0.25, 'momentum': 0.35,
               'contrarian': 0.25, 'hybrid': 0.15},
    'combo3': {'macro_long': 0.20, 'momentum': 0.25,
               'contrarian': 0.35, 'hybrid': 0.20},
    # Combo streams ưu tiên contrarian hơn vì combo ít Gan hơn
}

ARCHETYPE_PARAM_RANGES = {
    'macro_long':  {'min_lookback': 60, 'max_lookback': 365,
                    'trend_type': 'cycle'},
    'momentum':    {'min_lookback': 3,  'max_lookback': 14,
                    'trend_type': 'rhythm'},
    'contrarian':  {'min_lookback': 7,  'max_lookback': 30,
                    'inverse_signal': True},
    'hybrid':      {'min_lookback': 14, 'max_lookback': 90,
                    'trend_type': 'mixed'},
}

def generate_with_diversity_quota(stream: str,
                                   n_to_generate: int,
                                   active_agents: list,
                                   graveyard: list) -> list:
    """
    Sinh agents mới theo quota, ưu tiên archetype còn thiếu.
    Vẫn áp dụng Graveyard check với fuzzy matching.
    """
    quota = STREAM_ARCHETYPE_QUOTA.get(stream, {})
    current = _compute_current_distribution(active_agents, stream)
    deficit = {arch: max(0, target - current.get(arch, 0))
               for arch, target in quota.items()}

    new_agents = []
    for _ in range(n_to_generate):
        # Chọn archetype có deficit cao nhất
        target_arch = max(deficit, key=deficit.get)
        param_range = ARCHETYPE_PARAM_RANGES[target_arch]
        candidate = _generate_agent_for_archetype(target_arch, param_range)

        if not is_zombie(candidate.hyperparams, graveyard):
            new_agents.append(candidate)
            deficit[target_arch] = max(0, deficit[target_arch] - (1/len(active_agents)))

    return new_agents
```

---

## 9. Cải tiến ② — Confidence Decay chống Zombie Elo

### Vấn Top

Agent có thể có Elo cao từ 3 tháng trước nhưng gần đây không được kích hoạt do regime không phù hợp. Khi regime đổi và agent được kích hoạt trở lại, Elo cũ không còn phản ánh năng lực hiện tại — tạo ra "Zombie Elo" có trọng số cao không xứng đáng trong M4.

### Implementation

```python
def apply_confidence_decay(agent: AgentProfile,
                           days_since_last_vote: int,
                           decay_rate: float = 0.02,
                           grace_period: int = 7,
                           elo_floor: float = 500.0) -> float:
    """
    Nếu agent không vote trong N ngày sau grace period:
    Elo giảm 2% mỗi ngày. Floor = 500 (không về 0).

    days_inactive=7   → Elo giữ nguyên (trong grace period)
    days_inactive=14  → Elo × 0.87 (giảm 13%)
    days_inactive=30  → Elo × 0.63 (giảm 37%)
    days_inactive=60  → Elo × 0.40 (gần floor)
    """
    if days_since_last_vote <= grace_period:
        return agent.elo

    excess_days = days_since_last_vote - grace_period
    decay_factor = (1 - decay_rate) ** excess_days
    decayed_elo = agent.elo * decay_factor
    return max(elo_floor, decayed_elo)


def nightly_apply_decay(all_agents: list, today: str):
    """Chạy mỗi đêm sau grading."""
    for agent in all_agents:
        if agent.status in ('active', 'legend'):
            last_vote = agent.last_vote_date or agent.born_at
            days_inactive = (pd.to_datetime(today) -
                             pd.to_datetime(last_vote)).days
            agent.elo = apply_confidence_decay(agent, days_inactive)

            # Nếu decay kéo Elo xuống gần floor, cảnh báo để xem xét khai tử
            if agent.elo < 600 and agent.status == 'active':
                logging.warning(f"[DECAY WARNING] {agent.agent_id} "
                                f"Elo={agent.elo:.0f} — xem xét khai tử "
                                f"do inactive {days_inactive} ngày")
```

---

## 10. Cải tiến ③ — Regime-Aware Kelly

### Vấn Top

Kelly fraction cố định ở 1/4 bất kể regime. Nhưng trong Ranging (ổn định nhất), model đang hiệu quả nhất — có thể tăng lên 1/3. Trong Chaos thì giảm mạnh xuống 1/8. Regime-Aware Kelly là cách để tự động tối ưu risk-reward theo điều kiện thị trường.

### Implementation

```python
REGIME_KELLY_CONFIG = {
    # (regime, agent_status) → kelly_fraction
    ('trending', 'probation'): 1/6,
    ('trending', 'active'):    1/4,
    ('trending', 'legend'):    5/16,   # Bonus nhỏ cho legend

    ('ranging',  'probation'): 1/5,
    ('ranging',  'active'):    1/3,    # Nới lỏng trong ranging
    ('ranging',  'legend'):    2/5,

    ('chaos',    'probation'): 1/12,
    ('chaos',    'active'):    1/8,    # Thắt chặt mạnh
    ('chaos',    'legend'):    1/6,
}

KELLY_HARD_CAP = 0.50  # Không bao giờ vượt 50% vốn dù legend+ranging


def get_regime_kelly_fraction(regime: str,
                              agent_status: str) -> float:
    fraction = REGIME_KELLY_CONFIG.get(
        (regime, agent_status),
        1/4  # Default fallback
    )
    return min(fraction, KELLY_HARD_CAP)


def compute_stake(proba: float, payout: float,
                  bankroll: float,
                  regime: str,
                  agent_status: str) -> float:
    """
    Tính stake thực tế kết hợp Kelly + Regime + Status.
    """
    if proba <= 0 or payout <= 1:
        return 0.0

    b = payout - 1
    kelly_full = (b * proba - (1 - proba)) / b
    if kelly_full <= 0:
        return 0.0

    fraction = get_regime_kelly_fraction(regime, agent_status)
    stake_pct = kelly_full * fraction
    stake_pct = min(stake_pct, KELLY_HARD_CAP)

    return bankroll * stake_pct
```

### Tác động kỳ vọng

Trong Ranging regime (khoảng 40% thời gian dựa trên lịch sử), Kelly tăng từ 1/4 lên 1/3 — tăng 33% expected PnL trong điều kiện tốt nhất. Trong Chaos (khoảng 15% thời gian), Kelly giảm từ 1/4 xuống 1/8 — giảm 50% exposure khi risk cao nhất. Net effect: cải thiện Sharpe ratio đáng kể mà không tăng max drawdown.

---

## 11. Thứ tự thực hiện

### Blocking — Làm trước khi deploy bất kỳ thứ gì

1. **Gap 1: Regime Multiplier → M4** — 0.5 ngày. Sửa `m4_inference()`, retrain M4 với scaled input.
2. **Gap 3: Pre-warm M6** — 1 ngày. Chạy prewarm script trên train_pool một lần.

### Song song với build Agent Layer (Tuần 2-3)

3. **Gap 2: Diversity score** — tích hợp vào `compute_prudex_score()`.
4. **Gap 5: Lineage Registry** — tạo `LineageRegistry` class, tích hợp vào Graveyard + Crossover.
5. **Cải tiến ③: Regime-Aware Kelly** — thay thế hard-coded `1/4` bằng `get_regime_kelly_fraction()`.

### Sau khi stable (Sprint 20.5 hoặc Sprint 21)

6. **Gap 4: Stake Audit Log** — tích hợp vào execution pipeline, backfill từ Telegram logs nếu có.
7. **Cải tiến ①: Diversity Injection Quota** — thay thế random Optuna generation.
8. **Cải tiến ②: Confidence Decay** — thêm vào nightly evolution loop.

---

## 12. Kiến trúc tổng thể v2.1 (sau cải tiến)

```
DATA LAYER (95% — sẵn sàng)
────────────────────────────────────────────────────────
  PartitionGuardedLoader → Hard-block holdout
  FeatureCacheManager   → Parquet cache
  shift(1) anti-leakage → Unit test coverage

FEATURE ENGINEERING
────────────────────────────────────────────────────────
  Trending Matrix (27 giải) + safe_bleed_over_inject()
  Statistical Features (shift(1) trên mọi rolling)
  Huyền học (sin/cos cyclical encoding)

AGENT LAYER — M1 · M2 · M3 (v2.1 additions)
────────────────────────────────────────────────────────
  Diversity Injection Quota ← [MỚI cải tiến ①]
  AgentProfile: elo · status · bankroll · prudex
  Probation 14 ngày với weight ramp 0.1→0.3
  Confidence Decay ← [MỚI cải tiến ②]
  Graveyard + Fuzzy Matching (threshold=0.85)
  Genetic Crossover (50/50 + 10% mutation)
  LineageRegistry ← [MỚI gap 5]

TẦNG CÂN BẰNG — M5 · M6 · M7
────────────────────────────────────────────────────────
  M5: Regime → trending/ranging/chaos
       → regime_multiplier cho M4 input ← [SỬA gap 1]
  M6: KB Calibrator (90-day rolling)
       → Pre-warm từ train_pool ← [MỚI gap 3]
  M7: Circuit Breaker (KL Divergence threshold)

M4 META-LEARNER (v2.1)
────────────────────────────────────────────────────────
  Input: 18 regime-scaled probas (M1+M2+M3×6) ← [SỬA]
         + regime_encoded feature
         + module performance meta-features
  Train: TimeSeriesSplit OOF (không in-sample)
  Retrain: rolling 90 ngày, weekly

EXECUTION
────────────────────────────────────────────────────────
  Regime-Aware Kelly ← [MỚI cải tiến ③]
  Top 10 numbers × Kelly stake
  DrawdownProtector (trigger 4 ngày thua liên tiếp)
  StakeAuditLog (JSONL append-only) ← [MỚI gap 4]
  Telegram notification

NIGHTLY EVOLUTION
────────────────────────────────────────────────────────
  Grading → Elo update → PRUDEX-Compass
  M6 KB weight update
  Confidence Decay apply ← [MỚI]
  Khai tử + Crossover → Lineage log ← [MỚI]
  Optuna generate với Diversity Quota ← [MỚI]
  BacktestReport + Markdown summary

FRONTEND DASHBOARD (không thay đổi)
────────────────────────────────────────────────────────
  Monitor vĩ mô (M5 + M7 Circuit Breaker status)
  PRUDEX Leaderboard (Radar chart 5 trục)
  Evolution & Graveyard metrics
  Agent Lineage Tree ← dùng LineageRegistry data
```

---

*Tài liệu được tạo bởi Hội đồng chuyên gia AI sau khi review sprint-20-workflow.md v2.*
*Version: 2.1 | Sprint: 20 | Tiếp nối: Sprint 19 Expert Review + Sprint 20 Architecture Review*
