# Brief: Matrix Cross-Reference & Multi-Target Expert Discovery

**Metadata:**
- **Mục tiêu cốt lõi:** Quét đối chiếu rổ số từ Matrix (10 Engines × 10 năm) với draw_result thực tế → Phát hiện pattern Hit theo từng Target (Top2, Match2, Top3, Combo2, Combo3, Combo4) → Xây dựng Expert chuyên biệt → Backtest & ML trên dữ liệu mù
- **Ngày tạo:** 2026-06-11
- **Liên kết:** [Sprint 24 Phase 2](../stories/sprint-24-phase2-feature-engineering-plan.md) | [Feature Expansion](feature-expansion-avatar-engines.md)

---

## 1. Hiện Trạng: Matrix Dữ Liệu Đã Có Sẵn

### 📐 Lớp M3 — Engine Thời Gian (5 Engines × 10 năm = ~18,000 records)

| Engine | Variant | Input | Rổ Số / Ngày | Tính Chất |
|--------|---------|-------|--------------|-----------|
| **NUM** (Thần Số) | 5digit | Giải ĐB D-1 (5 số) | ~11 số | Tổng rút gọn bằng Core Number |
| **WX** (Ngũ Hành) | BongDuong | Giải ĐB D-1 | ~6 số | shadow Dương, shadow Dominant |
| **LS** (Lạc Thư) | DoiXung | Giải ĐB D-1 | ~6 số | Đối xứng Lạc Thư |
| **MH** (Mai Hoa) | TienThien | Giải ĐB D-1 | ~8-12 số | Quái Thượng/Hạ, Ghép Quẻ, Hào Động |
| **IC** (Kinh Dịch) | 6Hao | Giải ĐB D-1 | ~8 số | 6 Hào biến |

**Signal format (Dict):** `{"03": {"s": "Core_Num"}, "12": {"s": "Core_Num"}, ...}`

### 📐 Lớp M2 — Engine Cá Nhân (5 Engines × 5 Users × 3 Miền = ~293,000 records)

| Engine | Variant | Input | Rổ Số / Ngày | Tính Chất |
|--------|---------|-------|--------------|-----------|
| **BZ-Time** | DayHour | Can Chi Ngày + Giờ | ~16 số | Số theo Bát Tự thời gian |
| **QM-Time** | DoorStar | Cửa + Sao Kỳ Môn | ~4 số | Số theo Kỳ Môn |
| **MH-Time** | - | Mai Hoa theo giờ | ~8 số | Quẻ theo thời gian |
| **BZ-Personal** | - | Bản Mệnh User | ~16-24 số | Sinh/Khắc với Can Ngày |
| **QM-Personal** | - | Bản Mệnh + Kỳ Môn | ~6 số | Cá nhân hóa Kỳ Môn |

**Signal format (List/Dict):** `["01", "04", "06", ...]` hoặc `{"01": {"source": "Bản mệnh Thủy", "type": "Sinh Trợ"}, ...}`

### 📊 Lớp KQ — Kết Quả lottery draw (3,650 ngày × 27 giải MB)

| Dữ liệu | Chi tiết |
|----------|----------|
| **daily_draws** | MB: 27 giải/ngày → 27 cặp 2 số cuối |
| **daily_draws_mt** | MT: 18 giải/đài × 2-3 đài/ngày |
| **daily_draws_mn** | MN: 18 giải/đài × 2-4 đài/ngày |

---

## 2. Problem Statement

### ❌ Vấn Top: Chưa Đối Chiếu Đa Mục Tiêu (Multi-Target)

Hiện tại hệ thống chỉ đối chiếu đơn giản:
- `hit_count` = Đếm số lượng con số trùng khớp với **tất cả 27 Match** (Match2 only)
- **CHƯA CÓ** đối chiếu riêng cho từng Target cụ thể:

| Target | Ý nghĩa | Cách Allocate | Xác suất baseline |
|--------|---------|-----------|-------------------|
| **Top2** | 2 số cuối Giải ĐB | Top 2 | 1/100 |
| **Match2** | 2 số cuối tất cả giải | Bao Match | 27/100 (MB) |
| **Top3** | 3 số cuối Giải ĐB | 3 Center Digit | 1/1000 |
| **Match3** | 3 số cuối tất cả giải | Bao 3 Center Digit | 27/1000 |
| **Combo2** | 2 con Match cùng nổ | Combo 2 | ~4.8% (MB) |
| **Combo3** | 3 con Match cùng nổ | Combo 3 | ~1.2% |
| **Combo4** | 4 con Match cùng nổ | Combo 4 | ~0.3% |

### ❓ Câu Hỏi Cốt Lõi Cần Trả Lời

> **Với mỗi ngày T0, đối chiếu Matrix (rổ số từ 10 engines) với draw_result thực tế → Phát hiện:**
> 1. Engine nào có tỷ lệ Hit **Top2** cao nhất? Khi nào?
> 2. Engine nào chuyên **Match2** (Match) tốt nhất? Mùa nào?
> 3. Khi 2+ Engine **đồng thuận** (cùng chốt 1 số) → tỷ lệ Hit tăng bao nhiêu?
> 4. Số **nằm trong rổ** Hit Top2 thì nó có tính chất gì? (Sinh/Khắc? shadow? Core Num?)
> 5. Tìm ra **tổ hợp Combo** (2-3-4 con) từ Matrix có tỷ lệ nổ cao nhất
> 6. Quy luật thay đổi ra sao theo thời gian? (Regime Shift)

---

## 3. Giải Pháp: Tool "Matrix Cross-Reference Scanner"

### 🔬 3.1. Multi-Target Grading Engine

**Với mỗi ngày T0, mỗi engine, mỗi rổ số → Đối chiếu với draw_result và gán nhãn:**

```python
# Pseudo-code
for date in all_dates:
    draw_result = get_kqxs(date)         # draw_result thực tế
    de_2d = draw_result['DB'][-2:]       # 2 số cuối Giải ĐB
    de_3d = draw_result['DB'][-3:]       # 3 số cuối Giải ĐB
    all_lo = extract_all_2d(draw_result) # 27 cặp Match (MB)
    all_3d = extract_all_3d(draw_result) # 27 bộ 3 số
    
    for engine in all_engines:
        basket = get_signals(engine, date)  # Rổ số Matrix
        
        # === GRADING ĐA MỤC TIÊU ===
        hit_top2   = 1 if de_2d in basket else 0
        hit_match2 = count(basket ∩ all_lo)            # Số match_hit Match
        hit_top3   = 1 if de_3d in basket_3d else 0    # (Mở rộng basket sang 3 số)
        
        # Combo: Chọn tất cả cặp 2,3,4 từ basket ∩ all_lo
        lo_hits = basket ∩ all_lo
        combo2_count = C(len(lo_hits), 2)  # Số tổ hợp Combo 2 thành công
        combo3_count = C(len(lo_hits), 3)
        combo4_count = C(len(lo_hits), 4)
```

**Output cho mỗi (date, engine):**

```
┌────────────┬────────┬───────┬────────┬───────┬────────┬────────┬────────┐
│ Date       │ Engine │ Top2  │ Match2 │ Top3  │ Combo2 │ Combo3 │ Combo4 │
├────────────┼────────┼───────┼────────┼───────┼────────┼────────┼────────┤
│ 2026-06-01 │ MH     │ 0     │ 3      │ 0     │ 3      │ 1      │ 0      │
│ 2026-06-01 │ NUM    │ 1 ✅  │ 4      │ 0     │ 6      │ 4      │ 1      │
│ 2026-06-01 │ WX     │ 0     │ 1      │ 0     │ 0      │ 0      │ 0      │
│ 2026-06-01 │ BZ-Per │ 0     │ 5      │ 0     │ 10     │ 10     │ 5      │
│ ...        │ ...    │ ...   │ ...    │ ...   │ ...    │ ...    │ ...    │
└────────────┴────────┴───────┴────────┴───────┴────────┴────────┴────────┘
```

### 🔬 3.2. Cross-Engine Consensus Analysis (Phân Tích Đồng Thuận)

Khi **2+ Engine cùng chốt 1 con số** → tỷ lệ Hit có tăng?

```
Ví dụ ngày 2026-06-01:
- NUM báo: [03, 12, 21, 30, 39, 48, 57, 66, 75, 84, 93]
- MH báo:  [01, 10, 16, 61, 28, 82, 03]      ← 03 trùng!
- BZ báo:  [01, 04, 06, 09, 10, 03, 16, ...]  ← 03 trùng!

→ Số 03 được 3 Engine đồng thuận (consensus = 3)
→ draw_result: Giải ĐB = x...03 → Hit Top 2!

Thống kê:
┌──────────────────┬────────┬────────┬─────────┐
│ Mức Đồng Thuận   │ Cases  │ Top2%  │ Match2% │
├──────────────────┼────────┼────────┼─────────┤
│ 1 Engine         │ 12,000 │ 0.8%   │ 22%     │
│ 2 Engine         │ 5,000  │ 1.5%   │ 35%     │  ← Lift 1.6x
│ 3 Engine         │ 1,800  │ 2.1%   │ 42%     │  ← Lift 1.9x
│ 4+ Engine        │ 400    │ 3.2%   │ 55%     │  ← Lift 2.5x
└──────────────────┴────────┴────────┴─────────┘
```

### 🔬 3.3. Signal Property Analysis (Phân Tích Tính Chất Hit)

Khi 1 số **Hit giải**, phân tích ngược: nó nằm trong engine nào? Với metadata gì?

```
Ví dụ: Ngày T0, Top 2 nổ số 48
→ Truy vấn ngược Matrix:
  - NUM: ✅ Có ("48" → s: "Core_Num", core_number=3)
  - MH: ❌ Không
  - BZ-Personal (User Thủy): ✅ Có ("48" → type: "KhacXuat")
  - QM-Time: ❌ Không

→ Insight: Số 48 Hit Top 2 có đặc tính "Core_Num + KhacXuat"
→ Câu hỏi: Tỷ lệ số có đồng thời Core_Num VÀ KhacXuat nổ Top 2 là bao nhiêu?
```

### 🔬 3.4. Temporal Pattern Analysis (Quy Luật Biến Đổi Theo Thời Gian)

Chia 10 năm thành window, phân tích:

```
Engine MH (Mai Hoa) — Hit Rate cho Top2 (Top 2):
┌──────────────┬───────────┬──────────┬──────────┐
│ Window       │ Total Signals │ Top2 Hits │ Hit Rate │
├──────────────┼───────────┼──────────┼──────────┤
│ 2016H2-2017  │ 2,400     │ 28       │ 1.17%    │
│ 2018-2019    │ 2,800     │ 22       │ 0.79%    │  ← Suy yếu
│ 2020-2021    │ 2,800     │ 35       │ 1.25%    │  ← Hồi phục
│ 2022-2023    │ 2,800     │ 31       │ 1.11%    │
│ 2024-2026H1  │ 1,800     │ 25       │ 1.39%    │  ← Mạnh nhất
└──────────────┴───────────┴──────────┴──────────┘

→ Insight: MH đang trong giai đoạn "Active" cho Top2
```

---

## 4. Xây Dựng Expert Từ Pattern

### 4.1. Expert = 1 Chiến Lược Cụ Thể Cho 1 Target

Sau khi quét đối chiếu 10 năm, tự động sinh Expert:

| Expert ID | Tên | Chiến Lược | Target |
|-----------|-----|------------|--------|
| EXP_MH_TOP2 | "Mai Hoa Top 2" | Chỉ lấy số từ MH, Allocate Top 2 | Top2 |
| EXP_NUM_MATCH2 | "Thần Số Match" | Chỉ lấy số từ NUM, Allocate Match | Match2 |
| EXP_CONSENSUS3_MATCH2 | "Đồng Thuận 3+" | Chỉ Allocate số có ≥3 Engine đồng thuận | Match2 |
| EXP_BZ_SINH_TOP2 | "Bát Tự Sinh Top 2" | Chỉ Allocate số có tag "SinhXuat" từ BZ-Personal | Top2 |
| EXP_MH_NUM_COMBO2 | "Mai Hoa + Thần Số Combo" | Lấy giao 2 rổ MH∩NUM, Allocate Combo2 | Combo2 |
| EXP_KHAC_REVERSAL | "Khắc Đảo Chiều" | Số KhacXuat nhưng Gan > 70% | Top2 |
| EXP_4ENGINE_COMBO3 | "4 Engine Combo 3" | Consensus ≥ 4, chọn top 3 Allocate Combo | Combo3 |

### 4.2. Expert Config (Blueprint)

```json
{
  "expert_id": "EXP_CONSENSUS3_MATCH2",
  "name": "Đồng Thuận 3+ Match",
  "target": "match2",
  "signal_source": {
    "type": "consensus",
    "min_engines": 3,
    "engine_pool": ["NUM", "WX", "LS", "MH", "IC", "BZ-Time", "QM-Time"]
  },
  "filter": {
    "max_numbers_per_day": 5,
    "min_gan": 0
  },
  "payout": {
    "cost": 23000,
    "reward": 80000
  }
}
```

### 4.3. Backtest Protocol

```
Mỗi Expert được đánh giá trên 3 tập:
[Train 60%] → Phát hiện Pattern, Tune Params
[Validation 20%] → Chọn Expert sống sót
[Holdout 20%] → Allocate mù, tính PnL thật

Walk-Forward: 6 windows, Expert phải PnL > 0 ở ≥ 4/6 windows
```

### 4.4. ML Enhancement

Sau khi có Expert sống sót, dùng tín hiệu Expert làm **Feature mới** cho XGBoost:

```python
# Feature mới trong build_dataset()
row["expert_mh_top2_signal"]       = 1 if num in expert_mh.signals else 0
row["expert_consensus_count"]      = count_engines_with(num)
row["expert_combo2_eligible"]      = 1 if num in consensus_3_plus else 0
row["expert_weighted_score"]       = sum(expert.pnl_weight * expert.has(num))
```

---

## 5. Kiến Trúc Module Top Xuất

```
src/mining/
├── __init__.py
├── matrix_cross_reference.py    # [CORE] Quét đối chiếu Matrix ↔ draw_result, tính multi-target hits
├── consensus_analyzer.py        # Phân tích đồng thuận giữa các Engine
├── signal_property_tracker.py   # Truy vết tính chất của số Hit (SinhXuat? CoreNum? ...)
└── temporal_pattern_analyzer.py  # Phân tích biến đổi hit rate theo thời gian

src/experts/
├── __init__.py  
├── expert_blueprint.py          # Class Expert Config / Blueprint
├── expert_factory.py            # Tự động sinh Expert từ cross-reference results
├── expert_backtester.py         # Walk-Forward Backtest cho Expert
└── expert_signal_generator.py   # Expert ra tín hiệu hàng ngày cho Inference
```

### Tích hợp với hệ thống hiện tại:

| Module cũ | Thay đổi |
|-----------|----------|
| `grading_engine.py` | Mở rộng: thêm multi-target grading (Top3, Combo2, Combo3, Combo4) |
| `feature_engineer.py` | Thêm Expert signals làm features |
| `evolutionary_gym.py` | Nâng cấp: Expert-based thay vì DecisionTree rules |
| `report_top10_experts.py` | Mở rộng: Report theo Target Type |

---

## 6. Luồng Vận Hành

### 6.1. Offline — Quét Toàn Bộ 10 Năm (1 lần)

```mermaid
graph TD
    A["Matrix 10 năm<br/>(table_vltk_signals +<br/>table_user_vltk_signals)"] --> B["matrix_cross_reference.py"]
    C["draw_result 10 năm<br/>(daily_draws)"] --> B
    B --> D["Cross-Reference DB<br/>(date, engine, target,<br/>hit_count, metadata)"]
    D --> E["consensus_analyzer.py"]
    D --> F["signal_property_tracker.py"]
    D --> G["temporal_pattern_analyzer.py"]
    E --> H["Expert Factory"]
    F --> H
    G --> H
    H --> I["50-200 Expert Configs"]
    I --> J["Walk-Forward Backtest"]
    J --> K{"PnL > 0 ở ≥4/6?"}
    K -->|Yes| L["Expert ACTIVE"]
    K -->|No| M["Expert REJECTED"]
```

### 6.2. Online — Hàng Ngày

```mermaid
graph LR
    A["draw_result hôm nay"] --> B["Grade D-1 Experts"]
    B --> C["Update Expert Elo"]
    D["Matrix ngày mai"] --> E["Expert Signal Generator"]
    E --> F["Top Signals → XGBoost → Telegram"]
```

---

## 7. Pipeline Toàn Trình: 5 Giai Đoạn

```mermaid
graph LR
    A["🔬 Phase 1<br/>Xác Định Quy Luật"] --> B["🏟️ Phase 2<br/>Backtest Walk-Forward"]
    B --> C["💰 Phase 3<br/>Phân Bổ Vốn Tối Ưu"]
    C --> D["🤖 Phase 4<br/>ML Training"]
    D --> E["⚔️ Phase 5<br/>Thi Đấu Dữ Liệu Mù"]
```

### Phase 1: Xác Định Quy Luật (Discovery)

| Bước | Công việc | Output |
|------|----------|--------|
| 1.1 | `matrix_cross_reference.py` — Quét 10 năm, tính multi-target hits (Top2, Match2, Top3, Combo2/3/4) cho mỗi (date, engine, user) | `cross_ref_results.parquet` |
| 1.2 | `consensus_analyzer.py` — Đồng thuận giữa engines: Lift khi 2+, 3+, 4+ engine chốt cùng 1 số | Báo cáo Consensus vs Hit Rate |
| 1.3 | `signal_property_tracker.py` — Truy vết ngược: số Hit đến từ engine nào, metadata gì (SinhXuat? CoreNum? BongDuong?) | Báo cáo Property Analysis |
| 1.4 | `temporal_pattern_analyzer.py` — Rolling window hit rate, Regime Shift detection | Báo cáo Regime/Seasonality |
| 1.5 | `expert_factory.py` — Sinh Expert Configs từ pattern đã phát hiện | Expert Blueprint JSONs |

### Phase 2: Backtest Walk-Forward (Đánh Giá Hiệu Quả Expert)

| Bước | Công việc | Output |
|------|----------|--------|
| 2.1 | **Chia dữ liệu Walk-Forward** (6 windows, mỗi window ~1.5 năm test) | Partition Manifest |
| 2.2 | **Chạy Expert trên từng window** — Mỗi Expert xuất tín hiệu hàng ngày, đối chiếu draw_result, tính PnL thật theo `PAYOUT_CONFIG` | PnL per Expert per Window |
| 2.3 | **Survival Filter** — Expert phải PnL > 0 ở ≥ 4/6 windows mới sống sót | Expert Survival Report |
| 2.4 | **Composite Backtest** — Chạy lại trên toàn bộ 10 năm để đo Drawdown, Sharpe, Win Rate | Expert Score Card |

**Chi tiết Walk-Forward Windows:**

```
Window 1: Train [2016-2019] → Test [2019-2020]
Window 2: Train [2016-2020] → Test [2020-2021]
Window 3: Train [2016-2021] → Test [2021-2022]
Window 4: Train [2016-2022] → Test [2022-2023]
Window 5: Train [2016-2023] → Test [2023-2024]
Window 6: Train [2016-2024] → Test [2024-2026H1]
```

**PnL Calculation (cho mỗi Expert, mỗi ngày, mỗi Target):**

```python
# Top2 (Top 2): Chi 1đ, ăn 70đ (offline) / 99đ (online)
pnl_top2 = (hit_top2 * top2_payout) - (bet_count * top2_cost)

# Match2 (Match): Chi 23đ/số, ăn 80đ/nháy (offline)
pnl_match2 = (total_hits * match2_payout) - (bet_count * match2_cost)

# Combo2 (Combo 2): Chi 1đ/cặp, ăn 10đ (offline)
# Chỉ WIN khi TẤT CẢ 2 con đều nổ
pnl_combo2 = (combo2_wins * xien2_payout) - (combo2_bets * xien2_cost)

# Combo3 (Combo 3): Chi 1đ/bộ 3, ăn 40đ
pnl_combo3 = (combo3_wins * xien3_payout) - (combo3_bets * xien3_cost)
```

**Metrics chấm Expert:**

| Metric | Ý nghĩa | Ngưỡng đạt |
|--------|---------|------------|
| **Cumulative PnL** | Tổng lãi/lỗ | > 0 |
| **Win Rate** | Tỷ lệ ngày có lãi | > 35% (Match), > 1.5% (Top 2) |
| **Max Drawdown** | Mức lỗ tối đa liên tục | < 50% vốn ban đầu |
| **Sharpe Ratio** | Lãi điều chỉnh rủi ro | > 0.3 |
| **Profit Factor** | Tổng lãi / Tổng lỗ | > 1.2 |
| **Survival Windows** | Số window sống sót | ≥ 4/6 |

### Phase 3: Phân Bổ Vốn Tối Ưu (Capital Allocation)

| Bước | Công việc | Output |
|------|----------|--------|
| 3.1 | **Fractional Kelly per Expert** — Tính Kelly Criterion cho từng Expert dựa trên Win Rate và Odds từ Backtest | Kelly Fraction per Expert |
| 3.2 | **Portfolio Optimization** — Tối ưu tổ hợp Expert (Multi-Expert đồng thời) bằng Mean-Variance / Risk Parity | Allocation Weights |
| 3.3 | **Tiered Betting Rules** — Sinh bảng phân bổ vốn tự động (Cấp S/A/B/Thăm dò) cho từng Expert | `allocation_rules.json` |
| 3.4 | **Bankroll Management** — Thiết lập Max Daily Exposure, Stop-Loss ngày, Circuit Breaker | Risk Config |

**Chi tiết Kelly Criterion:**

```python
# f* = (p * b - q) / b
# p = xác suất thắng (từ Backtest)
# b = odds (payout / cost - 1)
# q = 1 - p

# VD Expert "Đồng Thuận 3+ Match":
# Win Rate (p) = 42% (từ Backtest 10 năm)
# Odds (b) = 80/23 - 1 = 2.48
# f* = (0.42 * 2.48 - 0.58) / 2.48 = 0.186 → Đặt 18.6% bankroll

# Áp dụng Half-Kelly để an toàn → 9.3%
# Fractional Kelly = f* × 0.5
```

**Tiered Betting System (Ví dụ):**

```
Expert EXP_CONSENSUS3_MATCH2:
┌──────────────┬──────────────┬──────────┐
│ Cấp          │ Điều kiện    │ Vốn/Lệnh│
├──────────────┼──────────────┼──────────┤
│ 💎 Cấp S    │ Consensus ≥4 │ 15 điểm  │
│ ⭐ Cấp A    │ Consensus = 3│ 6 điểm   │
│ 🔵 Cấp B    │ Consensus = 2│ 2 điểm   │
│ ⚪ Thăm dò  │ Expert mới   │ 1 điểm   │
└──────────────┴──────────────┴──────────┘

Max Daily Exposure: 50 điểm (tất cả Expert cộng lại)
Daily Stop-Loss: -30 điểm → Ngừng Allocate hôm nay
```

### Phase 4: ML Training (XGBoost trên Expert Signals)

| Bước | Công việc | Output |
|------|----------|--------|
| 4.1 | **Feature Engineering** — Đưa Expert signals vào Feature Matrix | Cột mới trong `build_dataset()` |
| 4.2 | **Multi-Target Training** — Train XGBoost riêng cho từng Target (Top2, Match2, Combo2...) | `models_champion/expert_*.json` |
| 4.3 | **Stacking Ensemble** — XGBoost tầng 2 gộp tín hiệu Expert + Features cũ | Meta-Learner Model |
| 4.4 | **Optuna Hyperparameter Tuning** — Walk-Forward Optuna cho mỗi Target | Best Hyperparams |
| 4.5 | **Holdout Validation** — Allocate mù trên 20% data cuối cùng | Final PnL Report |

**Features mới từ Expert signals:**

```python
# Trong feature_engineer.py build_dataset():

# --- Expert Presence Features ---
row["exp_mh_top2_signal"]        = 1 if num in expert_mh_top2.signals else 0
row["exp_num_match2_signal"]     = 1 if num in expert_num_match2.signals else 0
row["exp_consensus_count"]       = count_engines_containing(num, date)
row["exp_consensus_max"]         = max_consensus_for_date(date)

# --- Expert Confidence Features ---
row["exp_weighted_score"]        = Σ(expert.kelly_weight * expert.has(num))
row["exp_avg_pnl_7d"]           = rolling_7d_pnl(expert, date)
row["exp_survival_score"]        = expert.windows_survived / 6

# --- Expert Property Features ---
row["exp_sinh_count"]            = count_sinh_signals_for(num, date)
row["exp_khac_count"]            = count_khac_signals_for(num, date)
row["exp_property_diversity"]    = count_unique_sources_for(num, date)

# --- Expert Combo Features ---
row["exp_combo2_eligible_count"] = count_combo2_pairs(num, date)
row["exp_combo3_eligible_count"] = count_combo3_sets(num, date)
```

**Multi-Target Training Strategy:**

| Target | Label (y) | Loss Function | Đặc thù |
|--------|-----------|---------------|---------|
| Top2 | `is_top_2` (0/1) | binary:logistic | Cực hiếm (1/100), dùng scale_pos_weight |
| Match2 | `match_2_hits > 0` (0/1) | binary:logistic | 27% baseline, cân bằng hơn |
| Top3 | `is_top_3` (0/1) | binary:logistic | Cực hiếm (1/1000), sinh từ Top2 |
| Combo2 | `combo2_win` (0/1) | binary:logistic | Allocate trên tập giao basket∩lo |

### Phase 5: Thi Đấu Dữ Liệu Mù (Live Tournament)

| Bước | Công việc | Output |
|------|----------|--------|
| 5.1 | **Expert xuất tín hiệu** hàng ngày (trước 18:00) | Daily Expert Signals |
| 5.2 | **XGBoost Meta-Learner** tổng hợp + phân bổ vốn | Final Betting Decisions |
| 5.3 | **Grading Engine** chấm điểm sau draw_result | Daily PnL Report |
| 5.4 | **Elo Rating Update** — Experts sống / chết theo PnL thực tế | Expert Leaderboard |
| 5.5 | **Auto-Retrain** — Mỗi tuần/tháng retrain XGBoost với data mới | Model Registry Update |

---

## 8. Confirmed Assumptions

> [!NOTE]
> ✅ **Combo**: Combo2/3/4 tính trên "tập giao" (basket ∩ all_lo) — **ĐÃ XÁC NHẬN**
> ✅ **Top3**: Khi có Top2, sinh thêm Top3 bằng cách ghép chữ số thứ 3 — **ĐÃ XÁC NHẬN**
> ✅ **M2 User**: Tách riêng Expert cho từng Avatar (dữ liệu đã tách sẵn) — **ĐÃ XÁC NHẬN**

---

## 9. Kiến Trúc Module Cập Nhật

```
src/mining/
├── __init__.py
├── matrix_cross_reference.py      # Phase 1.1: Quét đối chiếu multi-target
├── consensus_analyzer.py          # Phase 1.2: Phân tích đồng thuận
├── signal_property_tracker.py     # Phase 1.3: Truy vết tính chất Hit
└── temporal_pattern_analyzer.py   # Phase 1.4: Biến đổi theo thời gian

src/experts/
├── __init__.py
├── expert_blueprint.py            # Phase 1.5: Class Expert Config
├── expert_factory.py              # Phase 1.5: Auto-generate Expert
├── expert_backtester.py           # Phase 2: Walk-Forward Backtest
├── expert_capital_allocator.py    # Phase 3: Kelly, Portfolio Optimization
├── expert_signal_generator.py     # Phase 5: Expert ra tín hiệu hàng ngày
└── expert_elo_system.py           # Phase 5: Elo Rating cho Expert

src/strategy/trainers/
├── trainer_expert_top2.py         # Phase 4: XGBoost chuyên đề2 từ Expert signals
├── trainer_expert_match2.py       # Phase 4: XGBoost chuyên Match2
├── trainer_expert_combo2.py       # Phase 4: XGBoost chuyên Combo2
└── trainer_expert_meta.py         # Phase 4: Stacking Meta-Learner
```

---

## 10. Trình Tự Thực Thi Chi Tiết

| Phase | Bước | Công việc | Output | Est. Time |
|-------|------|----------|--------|-----------|
| **1** | 1.1 | Xây `matrix_cross_reference.py` — Quét 10 năm multi-target | `cross_ref_results.parquet` | 1 session |
| **1** | 1.2 | Xây `consensus_analyzer.py` — Consensus Lift analysis | Report | 0.5 session |
| **1** | 1.3-1.4 | Property Tracker + Temporal Analyzer | Reports | 1 session |
| **1** | 1.5 | Xây `expert_factory.py` — Sinh Expert Configs | Expert JSONs | 1 session |
| **2** | 2.1-2.4 | Xây `expert_backtester.py` — Walk-Forward 6 windows + Survival Filter | Expert Score Cards | 2 sessions |
| **3** | 3.1-3.4 | Xây `expert_capital_allocator.py` — Kelly, Tiered Betting, Risk Limits | `allocation_rules.json` | 1 session |
| **4** | 4.1-4.2 | Tích hợp Expert Features vào `feature_engineer.py` + Train XGBoost | Champion Models | 2 sessions |
| **4** | 4.3-4.5 | Stacking + Optuna + Holdout Validation | Final PnL Report | 1 session |
| **5** | 5.1-5.5 | Tích hợp vào `nightly_maintenance.py` + `run_live_trading.py` | Production Pipeline | 1 session |

**Tổng ước tính: ~10 sessions**

---

## 11. Next Steps

1. ✅ **Assumptions đã xác nhận** — Sẵn sàng triển khai
2. **Bắt đầu Phase 1.1:** Xây `matrix_cross_reference.py` — Chạy quét 10 năm, xuất bảng đối chiếu đa mục tiêu
3. **Sau Phase 1:** Xem kết quả Cross-Reference → Quyết định Expert Blueprints
4. **Sau Phase 2-3:** Backtest + Phân bổ vốn → Chọn Expert sống sót
5. **Sau Phase 4:** ML Training → Compare với hệ thống hiện tại

---

## 12. Implementation Code Specifications (Code Spec chi tiết cho Dev)

Phần này bổ sung chi tiết kỹ thuật bắt buộc để lập trình viên có thể code trực tiếp mà không cần suy đoán.

### A. Pre-flight: Partition Guard (`src/mining/partition_guard.py`)
```python
# BẮT BUỘC DÙNG CLASS NÀY ĐỂ LOAD DATA (Phase 1 -> 4)
class MatrixPartitionGuard:
    HOLDOUT_START = "2024-01-01"
    
    def __init__(self):
        self._unlocked = False
        
    def load_training_data(self, df):
        if not self._unlocked:
            # Drop toàn bộ dữ liệu >= HOLDOUT_START
            return df[df['date'] < self.HOLDOUT_START]
        return df
        
    def unlock_for_final(self):
        # CHỈ GỌI Ở PHASE 5
        self._unlocked = True
```

### B. Phase 1: Logic Combo Approach B (trong `matrix_cross_reference.py`)
```python
# CẤM ĐẾM RETROACTIVE. Dùng thuật toán sau để tính Combo:
def calculate_combo_bets_wins(basket_with_consensus_counts, all_lo_2d):
    MAX_COMBO2 = 20
    min_cons = 2
    
    # 1. Tự động tăng min_consensus nếu nổ chi phí
    while True:
        high_conf = [num for num, count in basket_with_consensus_counts.items() if count >= min_cons]
        pairs = list(combinations(high_conf, 2))
        if len(pairs) <= MAX_COMBO2 or min_cons > 10:
            break
        min_cons += 1
        
    # 2. Đếm bets và wins thực tế
    bets = len(pairs)
    lo_set = set(all_lo_2d)
    wins = sum(1 for a, b in pairs if a in lo_set and b in lo_set)
    return bets, wins
```

### C. Phase 2: Target-Specific Windows (trong `expert_backtester.py`)
```python
# Không dùng 1 khung window chung vì Top2 baseline quá thấp (1%) gây Low-N.
def get_walk_forward_windows(target_type):
    if target_type == 'match2' or target_type.startswith('combo'):
        # 6 Windows x ~1.2 năm (N_hits ~ 120/window)
        return [
            ('2016-01-01', '2018-12-31', '2019-12-31'), # train_start, train_end, test_end
            # ... 6 windows
        ]
    elif target_type == 'top2':
        # 3 Windows x ~2.5 năm (N_hits ~ 20/window)
        return [
            ('2016-01-01', '2019-12-31', '2021-12-31'),
            ('2016-01-01', '2020-12-31', '2022-12-31'),
            ('2016-01-01', '2021-12-31', '2023-12-31'),
        ]
```

### D. Phase 3: Portfolio Normalization (trong `expert_capital_allocator.py`)
```python
# Giới hạn tổng bankroll Allocate mỗi ngày <= 50%
def normalize_kelly(expert_allocations: dict, max_exposure=0.5):
    total_f = sum(expert_allocations.values())
    if total_f <= max_exposure:
        return expert_allocations
        
    scale_factor = max_exposure / total_f
    return {k: v * scale_factor for k, v in expert_allocations.items()}
```

### E. Phase 4: Temporal Split & Feature Selection (trong `feature_engineer.py` & `trainer_expert_meta.py`)
```python
# 1. Tạo Cross-Target Correlation Guard
df['hit_top3_exclusive'] = np.where((df['hit_top3'] == 1) & (df['hit_top2'] == 0), 1, 0)

# 2. Lasso Feature Selection (Tránh Feature Explosion)
from sklearn.linear_model import LassoCV
lasso = LassoCV(cv=3)
lasso.fit(X_train, y_train) # X_train chỉ lấy data [2022-07-01 đến 2023-12-31]

# Giữ top 30 features có absolute coef cao nhất
coef_df = pd.DataFrame({'feat': X_train.columns, 'coef': np.abs(lasso.coef_)})
top_30_features = coef_df.sort_values('coef', ascending=False).head(30)['feat'].tolist()
X_train_reduced = X_train[top_30_features]
```

### F. Phase 5: Rolling 30-Day Monitor (trong `nightly_maintenance.py`)
```python
# Thay vì Elo System phức tạp, dùng Monitor PnL cuốn chiếu:
class RollingMonitor:
    def evaluate_expert_status(self, expert_id, pnl_history_30d):
        total_30d = sum(pnl_history_30d)
        if total_30d < -30: # Lỗ quá 30 điểm
            return "PAUSED"
        elif total_30d > 10: # Hồi phục
            return "ACTIVE"
        return "CURRENT_STATUS"
```

---

**Ready for execution:** Bắt đầu Phase 1.1 → Xây `src/mining/matrix_cross_reference.py`

---

## 13. Nâng Cấp Từ Polymarket & NautilusTrader (Harvest 2026-06-13)

> [!NOTE]
> Phần này bổ sung kỹ thuật thu hoạch từ repo `SII-WANGZJ/Polymarket_data` và `evan-kolberg/prediction-market-backtesting`.
> Mỗi nâng cấp được gắn nhãn pha áp dụng rõ ràng.

### G. Checkpoint / Resume cho Backtester (Phase 2 — `expert_backtester.py`)

**Lý do:** Walk-Forward Backtest 100 Experts × 6 windows có thể mất 4-8 giờ. Nếu crash phải chạy lại từ đầu = thảm họa.

**Pattern lấy từ:** `polymarket/cli/main.py` — `cmd_process_historical` — `state.json`

```python
# Thêm vào expert_backtester.py:
import json, os

STATE_FILE = "docs/data/backtest_state.json"

def load_checkpoint() -> dict:
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, 'r') as f:
            return json.load(f)  # {"last_expert_id": "EXP_MH_TOP2", "last_window": 3}
    return {}

def save_checkpoint(expert_id: str, window_idx: int):
    with open(STATE_FILE, 'w') as f:
        json.dump({"last_expert_id": expert_id, "last_window": window_idx}, f)

# Trong vòng lặp chính của backtester:
state = load_checkpoint()
for expert in all_experts:
    # Bỏ qua các expert đã xử lý (resume)
    if state.get("last_expert_id") and expert.expert_id <= state["last_expert_id"]:
        continue
    for w_idx, window in enumerate(get_walk_forward_windows(expert.target)):
        if expert.expert_id == state.get("last_expert_id") and w_idx <= state.get("last_window", -1):
            continue
        run_one_window(expert, window)
        save_checkpoint(expert.expert_id, w_idx)  # Ghi sau MỖI window

# Xóa checkpoint khi chạy xong hoàn tất:
if os.path.exists(STATE_FILE):
    os.remove(STATE_FILE)
```

---

### H. Columnar Hash Set — Kiểm Tra Trùng Lặp O(1) (Phase 1 — `matrix_cross_reference.py`)

**Lý do:** Khi quét và ghi cross_ref_results.parquet qua nhiều lần (resume), cần biết ngày nào đã xử lý mà không load cả file to lên RAM.

**Pattern lấy từ:** `polymarket/cli/main.py` — `pq.read_table(..., columns=['date'])`

```python
import pyarrow.parquet as pq

OUTPUT_FILE = "docs/data/cross_ref_results.parquet"

def get_processed_dates() -> set:
    """Chỉ đọc đúng 1 cột 'date' từ file output — không load cả file."""
    if not os.path.exists(OUTPUT_FILE):
        return set()
    existing_df = pq.read_table(OUTPUT_FILE, columns=['date']).to_pandas()
    return set(existing_df['date'].astype(str).tolist())

# Dùng trong vòng quét chính:
processed_dates = get_processed_dates()
for date in all_training_dates:
    if str(date) in processed_dates:
        continue  # O(1) lookup — không bị chậm dù file to
    results = grade_date(date, engines, draw_result)
    append_to_parquet(OUTPUT_FILE, results)
```

---

### I. Chunked Streaming — Xử Lý Big Data Không Tràn RAM (Phase 1)

**Lý do:** M2 data 293,235 records × join draw_result × 10 engines. Nếu dùng `pd.read_parquet` thông thường có thể OOM.

**Pattern lấy từ:** `polymarket/tools/merge_parquet.py` — `parquet_file.iter_batches(batch_size=500000)`

```python
# Trong matrix_cross_reference.py:
import pyarrow.parquet as pq
import pyarrow as pa

def scan_with_chunked_streaming(signals_path: str, kqxs_lookup: dict, output_path: str):
    parquet_file = pq.ParquetFile(signals_path)
    schema = None
    writer = None
    
    for batch in parquet_file.iter_batches(batch_size=50_000):
        df_chunk = batch.to_pandas()
        
        # Xử lý từng chunk
        results_chunk = process_chunk(df_chunk, kqxs_lookup)
        
        # Ghi streaming (không load cả output vào RAM)
        table_chunk = pa.Table.from_pandas(results_chunk)
        if writer is None:
            schema = table_chunk.schema
            writer = pq.ParquetWriter(output_path, schema, compression='snappy')
        writer.write_table(table_chunk)
        
        del df_chunk, results_chunk  # Giải phóng RAM ngay sau mỗi chunk
    
    if writer:
        writer.close()  # BẮT BUỘC: đảm bảo file không bị corrupt nếu tắt ngang
```

---

### J. Brier Advantage — Đo "Độ Khôn" Expert Thực Sự (Phase 2 + Phase 4)

**Lý do:** Permutation Test chỉ hỏi "Expert có lãi hơn random không?". Brier Advantage hỏi chính xác hơn: **"Xác suất Expert đưa ra có khôn hơn tỉ lệ ngẫu nhiên không?"**

**Baseline tỉ lệ ngẫu nhiên của hệ thống này:**
- Top2 (Top 2): `0.01` (1/100)
- Match2 (Match): `0.27` (27 giải/100 số, MB)
- Combo2 (Combo 2): `~0.048`

```python
import numpy as np

def brier_advantage(predictions: np.ndarray, actuals: np.ndarray, baseline_prob: float) -> float:
    """
    predictions: xác suất Expert dự báo mỗi ngày [0.0 .. 1.0]
    actuals:     kết quả thực tế (0 hoặc 1)
    baseline:    xác suất ngẫu nhiên (0.01 cho Top2, 0.27 cho Match2)
    Return:      dương = Expert khôn hơn ngẫu nhiên, âm = Expert tệ hơn
    """
    brier_expert = np.mean((np.array(predictions) - np.array(actuals)) ** 2)
    brier_random = np.mean((baseline_prob - np.array(actuals)) ** 2)
    return float(brier_random - brier_expert)

# Tích hợp vào Expert Score Card (expert_backtester.py):
# Thay thế Permutation Test hoặc dùng song song:
def score_expert(expert, test_dates, draw_result):
    daily_probs = expert.get_daily_probabilities(test_dates)  # Output 0.0..1.0
    actuals = [draw_result.get_hit(d, expert.target) for d in test_dates]
    
    BASELINES = {'top2': 0.01, 'match2': 0.27, 'combo2': 0.048, 'top3': 0.001}
    expert.brier_advantage = brier_advantage(
        daily_probs, actuals, BASELINES[expert.target]
    )
    return expert.brier_advantage

# Survival filter cập nhật:
# Layer 2 (cũ): Permutation Test p < 0.05
# Layer 2 (mới): Brier Advantage > 0 AND Permutation Test p < 0.10 (nới lỏng một chút vì đã có Brier)
```

**Dùng làm Loss Function khi train XGBoost Phase 4:**
```python
# Thay default objective của XGBoost:
# Brier Score = MSE trên xác suất → XGBoost học sinh ra xác suất đúng thực tế

xgb_params = {
    "objective": "binary:logistic",  # Tối ưu Brier Score tốt nhất cho binary prediction
    "eval_metric": "logloss",        # Monitor trong training
    # Sau training, tính Brier Advantage trên validation để chọn model
}
```

---

### K. Probability Calibration — Xác Suất XGBoost Sát Thực Tế (Phase 4 — `trainer_expert_meta.py`)

**Lý do:** XGBoost raw `predict_proba` thường bị overconfident (cho xác suất 0.9 thực ra chỉ đúng 70%). Calibration điều chỉnh về đúng tỉ lệ thực tế để Brier Score chính xác hơn và Kelly Fraction tính đúng hơn.

```python
from sklearn.calibration import CalibratedClassifierCV

# Sau khi train XGBoost xong:
xgb_raw = XGBClassifier(**best_params)
xgb_raw.fit(X_train, y_train)

# Wrap bằng Calibration (dùng Isotonic Regression vì data đủ lớn):
xgb_calibrated = CalibratedClassifierCV(xgb_raw, method='isotonic', cv='prefit')
xgb_calibrated.fit(X_val, y_val)  # Fit calibrator trên validation set

# Sử dụng calibrated model cho inference:
proba_calibrated = xgb_calibrated.predict_proba(X_test)[:, 1]
# proba_calibrated[i] = 0.85 → thực sự đúng ~85% trường hợp

# Lưu calibrated model:
import joblib
joblib.dump(xgb_calibrated, 'models_champion/xgb_match2_calibrated.pkl')
```

---

### L. Optuna TPE — Tối Ưu Hyperparams Tự Động (Phase 4 — `trainer_expert_meta.py`)

**Lý do:** Thay vì hardcode hoặc GridSearch chậm chạp, dùng Bayesian TPE tự học từ 100 trials để tìm best params.

**Target tối ưu:** Tối đa hóa `Brier Advantage` (khôn hơn ngẫu nhiên), KHÔNG phải tối đa hóa PnL giả.

```python
import optuna
from sklearn.model_selection import TimeSeriesSplit

BASELINE = {'top2': 0.01, 'match2': 0.27, 'combo2': 0.048}

def make_objective(target: str, X_train, y_train):
    def objective(trial: optuna.Trial) -> float:
        params = {
            'n_estimators': trial.suggest_int('n_estimators', 100, 1000),
            'max_depth': trial.suggest_int('max_depth', 3, 8),
            'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3, log=True),
            'subsample': trial.suggest_float('subsample', 0.6, 1.0),
            'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
            'scale_pos_weight': trial.suggest_float('scale_pos_weight', 1.0, 10.0),
            'objective': 'binary:logistic',
            'eval_metric': 'logloss',
        }
        model = XGBClassifier(**params)
        
        # Dùng Walk-Forward CV thay vì random CV
        tscv = TimeSeriesSplit(n_splits=3)
        scores = []
        for tr_idx, val_idx in tscv.split(X_train):
            model.fit(X_train.iloc[tr_idx], y_train.iloc[tr_idx], verbose=False)
            proba = model.predict_proba(X_train.iloc[val_idx])[:, 1]
            score = brier_advantage(proba, y_train.iloc[val_idx].values, BASELINE[target])
            scores.append(score)
        return float(np.mean(scores))
    return objective

# Chạy tối ưu hóa cho từng Target:
for target in ['match2', 'combo2', 'top2']:
    study = optuna.create_study(direction="maximize", study_name=f"xgb_{target}")
    study.optimize(make_objective(target, X_train, y_train), n_trials=100, show_progress_bar=True)
    print(f"[{target}] Best Brier Advantage: {study.best_value:.4f}")
    print(f"[{target}] Best Params: {study.best_params}")
```

---

### Tổng Hợp: File nào cần bổ sung nâng cấp gì

| Code Spec | File cần sửa/tạo | Phase | Harvest từ |
|-----------|-----------------|-------|------------|
| **G.** Checkpoint/Resume | `expert_backtester.py` | 2 | Polymarket `state.json` |
| **H.** Columnar Hash Set | `matrix_cross_reference.py` | 1 | Polymarket `pq.read_table` |
| **I.** Chunked Streaming | `matrix_cross_reference.py` | 1 | Polymarket `iter_batches` |
| **J.** Brier Advantage | `expert_backtester.py` + `trainer_expert_meta.py` | 2 + 4 | NautilusTrader `brier_advantage` |
| **K.** Probability Calibration | `trainer_expert_meta.py` | 4 | NautilusTrader Calibration |
| **L.** Optuna TPE | `trainer_expert_meta.py` | 4 | NautilusTrader Optuna |

---

## 14. Nâng Cấp Hệ Thống (Sprint 27) - Production Ready

Dựa trên quá trình triển khai thực tế (Sprint 27), hệ thống đã được nâng cấp với 3 thành phần cốt lõi để đảm bảo khả năng chịu tải và bảo toàn vốn:

### 14.1. DEB Meta-Learner (Dynamic Error Balancing) với ReLU Cutoff
**Vị trí:** `src/models/meta_learner_brier_deb.py`

Thay vì cấp vốn dựa trên Inverse Error (có rủi ro thiên vị những chuyên gia "hèn nhát" chuyên dự báo xác suất 0.0), hệ thống hiện sử dụng **Brier Advantage**:
1. Tính `Brier_Advantage = Brier(Random) - Brier(Expert)` có áp dụng Time-Decay.
2. Cấp vốn bằng thuật toán **ReLU Cutoff**: Chỉ những chuyên gia Allocate khôn hơn Allocate bừa (`Advantage > 0`) mới được chia tiền.
3. Nếu tất cả đều thua Allocate bừa, hệ thống tự động khóa vốn (`Weight = 0.0` cho tất cả).

### 14.2. DinhSo Risk Gate (Quản trị Rủi ro Tín hiệu)
**Vị trí:** `src/models/dinhso_risk_gate.py`

Một cổng kiểm duyệt (Validation Gate) được đặt ngay trước khi phát lệnh Telegram, hoạt động dựa trên Vận Lý và Chu kỳ thị trường:
- **Rule VETO (Cấm Allocate):** Kích hoạt khi tín hiệu Top xuất nằm trong vùng Dormant Match cực đại (Vd: >= 15 ngày chưa về). Không "cố đấm ăn xôi" bắt đáy.
- **Rule DOWNGRADE (Giảm tỷ trọng):** Kích hoạt khi chu kỳ thị trường (Tổng Chẵn/Lẻ) rơi vào trạng thái Quá Mua (Overbought). Lệnh vẫn được duyệt nhưng vốn (Weight) bị phạt giảm 50% (Penalty).
- **Rule APPROVE:** Tín hiệu bình thường, chu kỳ an toàn.

### 14.3. Daemon Orchestrator (Bảo Vệ RAM & Tài Nguyên)
**Vị trí:** `src/scripts/runtime_coordinator.py`

Để giải quyết triệt để vấn đề "kẹt Task Manager" và "tràn RAM" khi XGBoost/Optuna chạy song song:
- Các hàm Training và Data Mining được bọc trong `DaemonTask` chạy ngầm.
- **Vòng lặp Health Check:** Quét liên tục bằng `psutil`. Nếu tổng RAM vượt mức nguy hiểm (Vd: 4GB) hoặc task treo quá lâu (Timeout), hệ thống chủ động gọi `os._exit(1)` để "tự sát" tiến trình, ép hệ điều hành thu hồi RAM ngay lập tức.
- **Tích hợp `/diag`:** Sẵn sàng cung cấp báo cáo trạng thái các thread (RUNNING/COMPLETED/KILLED) và mức RAM sử dụng trực tiếp qua Telegram Bot.
