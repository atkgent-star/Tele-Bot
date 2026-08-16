---
title: Prediction Algorithm Design — Nguyên lý cho ra số
description: Tài liệu mô tả chi tiết nguyên lý hoạt động cốt lõi của hệ thống Định Số
created: 2026-05-29
references:
  - docs/planning/prd.md
  - docs/stories/implementation-plan.md
  - src/astro/meihua_oracle.py
tags: [architecture, algorithm, core-logic]
---

# Prediction Algorithm Design — Nguyên Lý Cho Ra Số

> **Câu hỏi cốt lõi**: Từ đầu vào là một ngày cụ thể (VD: 30/05/2026),
> hệ thống sẽ cho ra danh sách các con số dự đoán bằng cách nào?

---

## 1. Tổng Quan Kiến Trúc Thuật Toán

Hệ thống gồm **3 tầng lọc** (Filter Layers), xếp chồng lên nhau.
Mỗi tầng thu hẹp không gian 100 con số (00-99) xuống còn ít hơn:

```
┌──────────────────────────────────────────────────┐
│           100 con số (00 → 99)                   │
└──────────────────┬───────────────────────────────┘
                   ▼
┌──────────────────────────────────────────────────┐
│  TẦNG 1: BỘ LỌC THỐNG KÊ (Statistical Filter)  │
│  Input: Lịch sử N ngày từ Database              │
│  Output: Top 15 số có xác suất cao              │
│  Phương pháp: Tần suất + Số Gan + Hot/Cold      │
└──────────────────┬───────────────────────────────┘
                   ▼
┌──────────────────────────────────────────────────┐
│  TẦNG 2: BỘ LỌC HUYỀN HỌC (Metaphysical Filter)│
│  Input: Ngày/giờ hiện tại → Vanly API + MeiHua  │
│  Output: Boost Score cho số hợp Ngũ Hành         │
│  Phương pháp: Mai Hoa + Kỳ Môn + Can Chi         │
└──────────────────┬───────────────────────────────┘
                   ▼
┌──────────────────────────────────────────────────┐
│  TẦNG 3: HỘI ĐỒNG CHẤM ĐIỂM (Ensemble Scorer)  │
│  Input: Điểm Thống kê + Điểm Huyền học           │
│  Output: Top 3-5 số cuối cùng (Kết quả dự đoán) │
│  Phương pháp: Weighted Sum → Sort → Cut-off       │
└──────────────────────────────────────────────────┘
```

---

## 2. TẦNG 1: Bộ Lọc Thống Kê (Statistical Filter)

### 2.1 Input
- Dữ liệu lịch sử từ bảng `daily_draws` (tối thiểu 90 ngày, tối ưu 365 ngày).
- Mỗi ngày có 27 con số (từ DB đến G7), mỗi con số → lấy 2 chữ số cuối → tạo thành "bảng Match" của ngày đó.

### 2.2 Các phương pháp phân tích

#### A. Tần suất xuất hiện (Frequency)
```
Với mỗi số X (00-99):
  freq[X] = Số lần X xuất hiện trong N ngày gần nhất
  
Ví dụ: Số "45" xuất hiện 12 lần trong 30 ngày → freq["45"] = 12
```
- **Ý nghĩa**: Số xuất hiện nhiều = đang trong "chu kỳ nóng".
- **Cách dùng**: Xếp hạng 00-99 theo freq giảm dần → Top 20.

#### B. Số Gan (Overdue / Days Since Last Appearance)
```
Với mỗi số X (00-99):
  gan[X] = Số ngày liên tục mà X CHƯA xuất hiện
  
Ví dụ: Số "78" đã 35 ngày chưa về → gan["78"] = 35
```
- **Ý nghĩa**: Theo Luật Số Lớn, số gan Center Digit cao, xác suất "nổ" Center Digit tăng.
- **Cách dùng**: Lọc các số có gan > ngưỡng (VD: 25 ngày) → Nhóm "Sắp nổ".

#### C. Cặp Nóng/Lạnh (Hot/Cold Classification)
```
hot_window  = 7 ngày gần nhất
cold_window = 30 ngày gần nhất

hot_numbers  = Top 10 số có freq cao nhất trong hot_window
cold_numbers = Top 10 số có freq thấp nhất trong cold_window (mà gan > 20)
```
- **Chiến thuật**: Kết hợp 1-2 số "nóng" (theo đà) + 1-2 số "lạnh sắp nổ" (ngược xu hướng).

#### D. Markov Chain (Nâng cao — Phase 2)
```
Xây ma trận chuyển đổi P[i][j]:
  P[i][j] = Xác suất số J xuất hiện ngày N+1, biết rằng số I đã xuất hiện ngày N
  
Ví dụ: P["12"]["45"] = 0.15 → Nếu hôm nay có 12, hôm sau 45 có 15% cơ hội.
```

### 2.3 Output của Tầng 1
```python
{
    "top_candidates": [
        {"number": "45", "stat_score": 82, "reason": "freq=12/30d, hot"},
        {"number": "78", "stat_score": 75, "reason": "gan=35d, sắp nổ"},
        {"number": "12", "stat_score": 71, "reason": "freq=9/30d, stable"},
        # ... tổng cộng 15 số
    ]
}
```

---

## 3. TẦNG 2: Bộ Lọc Huyền Học (Metaphysical Filter)

### 3.1 Nguồn dữ liệu
- **MeihuaOracle** (đã có trong repo): Gieo quẻ Mai Hoa theo thời gian → ra Quẻ Chủ, Quẻ Biến, Ngũ Hành Thể/Dụng.
- **Vanly API** (localhost:5173): Kỳ Môn Độn Giáp, Phong Thủy → Năng lượng ngày.
- **Can Chi ngày**: Thiên Can + Địa Chi → Ngũ Hành chủ đạo.

### 3.2 Luồng xử lý

#### Bước 1: Gieo quẻ Mai Hoa cho ngày hôm nay
```python
# Gọi MeihuaOracle.cast_by_time(datetime.now())
# Output:
{
    "upper_trigram": "Càn (Kim)",    # Quái Trên
    "lower_trigram": "Khảm (Thủy)", # Quái Dưới
    "ti_element": "Kim",             # Ngũ Hành Thể
    "yong_element": "Thủy",          # Ngũ Hành Dụng
    "relationship": "Thể sinh Dụng", # Quan hệ Sinh Khắc
    "score": 40                      # Điểm cát hung (15-90)
}
```

#### Bước 2: Xác định Ngũ Hành Vượng của ngày
```
Từ quẻ Mai Hoa + Kỳ Môn (Vanly) + Can Chi:
→ Xác định hành nào đang VƯỢNG nhất hôm nay.

Ví dụ: Quẻ Càn (Kim) + Ngày Canh Thân (Kim) + Kỳ Môn báo Kim vượng
→ Kết luận: NGŨ HÀNH KIM ĐANG VƯỢNG
```

#### Bước 3: Quy đổi Ngũ Hành → Con Số
Bảng quy đổi cố định (theo Hà Đồ Lạc Thư):

| Ngũ Hành | Số Hà Đồ (Gốc) | Số cuối tương ứng (00-99) |
|----------|-----------------|---------------------------|
| **Thủy** | 1, 6 | Kết thúc bằng 1 hoặc 6 (01, 06, 11, 16, 21, 26, ...) |
| **Hỏa** | 2, 7 | Kết thúc bằng 2 hoặc 7 (02, 07, 12, 17, 22, 27, ...) |
| **Mộc** | 3, 8 | Kết thúc bằng 3 hoặc 8 (03, 08, 13, 18, 23, 28, ...) |
| **Kim** | 4, 9 | Kết thúc bằng 4 hoặc 9 (04, 09, 14, 19, 24, 29, ...) |
| **Thổ** | 0, 5 | Kết thúc bằng 0 hoặc 5 (00, 05, 10, 15, 20, 25, ...) |

#### Bước 4: Tính Boost Score
```python
# Ví dụ: Hôm nay Kim đang Vượng
# Mỗi số trong Top 15 (từ Tầng 1) sẽ được cộng điểm:

for candidate in top_15:
    last_digit = int(candidate["number"][-1])
    
    if last_digit in [4, 9]:  # Kim
        candidate["astro_boost"] = +20  # Boost mạnh (Hành Vượng)
    elif last_digit in [0, 5]:  # Thổ sinh Kim
        candidate["astro_boost"] = +10  # Boost vừa (Hành Sinh)
    elif last_digit in [2, 7]:  # Hỏa khắc Kim
        candidate["astro_boost"] = -10  # Phạt (Hành Khắc)
    else:
        candidate["astro_boost"] = 0    # Trung tính
```

### 3.3 Output của Tầng 2
```python
{
    "dominant_element": "Kim",
    "meihua_score": 40,
    "boost_map": {4: +20, 9: +20, 0: +10, 5: +10, 2: -10, 7: -10}
}
```

---

## 4. TẦNG 3: Hội Đồng Chấm Điểm (Ensemble Scorer)

### 4.1 Công thức tổng hợp

```python
WEIGHT_STAT  = 0.6   # Trọng số Thống kê (60%)
WEIGHT_ASTRO = 0.4   # Trọng số Huyền học (40%)
# → Trọng số này sẽ được ML Optimizer (Sprint 3) tự điều chỉnh.

for candidate in top_15:
    final_score = (
        candidate["stat_score"] * WEIGHT_STAT
        + (candidate["stat_score"] + candidate["astro_boost"]) * WEIGHT_ASTRO
    )
    candidate["final_score"] = final_score
```

### 4.2 Sắp xếp & Chốt kết quả
```python
sorted_candidates = sorted(top_15, key=lambda x: x["final_score"], reverse=True)

# Chốt Top 5 cho Broad Match
broad_predictions = [c["number"] for c in sorted_candidates[:5]]

# Chốt Top 2 cho Exact Match (chỉ lấy 2 số tự tin nhất)
exact_predictions = [c["number"] for c in sorted_candidates[:2]]

# Combo 2: Ghép cặp từ Top 4
cross_2_predictions = [
    [sorted_candidates[0]["number"], sorted_candidates[1]["number"]],
    [sorted_candidates[2]["number"], sorted_candidates[3]["number"]],
]
```

### 4.3 Output cuối cùng (Gửi cho User qua Telegram)
```python
{
    "date": "2026-05-30",
    "broad_match": ["45", "78", "12", "09", "34"],
    "exact_match": ["45", "78"],
    "triple_match": ["345", "678"],  # Lấy 3 số cuối từ Alpha Signal prediction
    "cross_2": [["45", "78"], ["12", "09"]],
    "dominant_element": "Kim",
    "meihua_hexagram": "Thuần Càn → Thiên Phong Cấu",
    "confidence": 0.72,
    "reasoning": "Số 45 vừa nóng (freq=12) vừa hợp Kim (đuôi 4/9). Số 78 gan 35 ngày, sắp nổ."
}
```

---

## 5. Sơ đồ luồng dữ liệu hoàn chỉnh

```mermaid
flowchart TD
    subgraph "INPUT"
        A[Ngày cần dự đoán: 30/05/2026]
        B[(Database: 365 ngày lịch sử)]
        C[Vanly API: Kỳ Môn/Can Chi]
    end

    subgraph "TẦNG 1: THỐNG KÊ"
        D[Frequency Analysis]
        E[Overdue / Số Gan]
        F[Hot/Cold Classification]
        G[Stat Scorer: Xếp hạng 00-99]
    end

    subgraph "TẦNG 2: HUYỀN HỌC"
        H[MeihuaOracle.cast_by_time]
        I[Vanly: Kỳ Môn Độn Giáp]
        J[Xác định Ngũ Hành Vượng]
        K[Quy đổi: Ngũ Hành → Boost Score]
    end

    subgraph "TẦNG 3: ENSEMBLE"
        L[Weighted Sum: 60% Stat + 40% Astro]
        M[Sort + Cut-off]
    end

    subgraph "OUTPUT"
        N["Top 5 Broad Match"]
        O["Top 2 Exact Match"]
        P["Combo 2/3/4"]
    end

    B --> D --> G
    B --> E --> G
    B --> F --> G
    A --> H --> J
    C --> I --> J
    J --> K
    G -- "Top 15 số" --> L
    K -- "Boost Map" --> L
    L --> M
    M --> N
    M --> O
    M --> P
```

---

## 6. Quyết định thiết kế (Đã chốt 29/05/2026)

> **Nguyên tắc chủ đạo: "Mọi tham số đều phải được Backtest kiểm chứng. Không hardcode magic number."**

| # | Câu hỏi | Quyết định | Cách triển khai |
|---|---------|-----------|-----------------|
| Q1 | Trọng số Stat vs Astro | **Backtest quyết định** | Khai báo `WEIGHT_STAT` và `WEIGHT_ASTRO` là Hyperparameter. Backtest quét grid `[0.3, 0.4, 0.5, 0.6, 0.7]` cho mỗi bên → chọn cặp có Win Rate cao nhất |
| Q2 | Cửa sổ N ngày | **Backtest quyết định** | Khai báo `STAT_WINDOW` là Hyperparameter. Quét `[30, 60, 90, 180, 365]` → chọn giá trị cho PnL cao nhất |
| Q3 | Ngưỡng Số Gan | **Backtest quyết định** | Khai báo `GAN_THRESHOLD` là Hyperparameter. Quét `[15, 20, 25, 30, 35, 40]`. Ý nghĩa: "số ngày liên tục một con số vắng mặt" — theo Luật Số Lớn, vắng Center Digit lâu thì xác suất quay lại Center Digit cao |
| Q4 | Bát Tự cá nhân hóa | **Có — Backtest với 1 người** | Nhập thông tin ngày sinh của chủ dự án (Trần Kiên). So sánh Win Rate giữa 2 chế độ: có Bát Tự vs không Bát Tự |
| Q5 | Triple/Quad Match | **Thuật toán riêng nếu hiệu quả hơn** | Thiết kế 2 nhánh: (A) Ghép từ Broad Match, (B) Phân tích tần suất 3-4 số cuối Alpha Signal lịch sử. Backtest cả 2 → chọn nhánh nào Win Rate cao hơn |
| Q6 | Event-Driven (Tin tức) | **Cùng Tầng 2 (Boost)** | Tin tức/sự kiện nổi bật → LLM trích xuất con số → cộng Boost Score vào Tầng 2. Cũng cần Backtest hiệu quả (có tin tức vs không tin tức) |

---

## 7. Ví dụ minh họa End-to-End

**Ngày cần dự đoán: 30/05/2026**

### Tầng 1 chạy:
- Frequency 30 ngày → Top 5: `45(12 lần), 89(11), 23(10), 67(10), 01(9)`
- Số Gan → Nhóm sắp nổ: `78(gan=35), 56(gan=28), 34(gan=25)`
- Hot 7 ngày: `45, 89, 12`
- Cold 30 ngày: `78, 56`
- → **Top 15 (stat_score)**: `[45:82, 78:75, 89:74, 23:70, 12:68, 67:65, 01:63, 34:62, 56:60, ...]`

### Tầng 2 chạy:
- Mai Hoa: Quẻ Càn/Khảm → Thể=Kim, Dụng=Thủy → Kim vượng
- Vanly Kỳ Môn: Kim cũng vượng (xác nhận)
- → **Boost Map**: đuôi 4,9 = +20 | đuôi 1,6 = +10 | đuôi 2,7 = -10

### Tầng 3 tổng hợp:
```
45: stat=82, boost=+10 (đuôi 5=Thổ sinh Kim)  → final = 82*0.6 + (82+10)*0.4 = 86.0
78: stat=75, boost=-10 (đuôi 8=Mộc, trung tính) → final = 75*0.6 + (75+0)*0.4 = 75.0
89: stat=74, boost=+20 (đuôi 9=Kim!)            → final = 74*0.6 + (74+20)*0.4 = 82.0
34: stat=62, boost=+20 (đuôi 4=Kim!)            → final = 62*0.6 + (62+20)*0.4 = 70.0
01: stat=63, boost=+10 (đuôi 1=Thủy, sinh Kim)  → final = 63*0.6 + (63+10)*0.4 = 67.0
```

### Kết quả chốt:
- **Broad Match**: `45, 89, 78, 34, 01`
- **Exact Match**: `45, 89`
- **Combo 2**: `[45, 89]`, `[78, 34]`
- **Confidence**: 0.72 (Cao — vì Thống kê và Huyền học cùng hướng Kim)

---

## 8. Chiến Lược Hyperparameter Tuning (Backtest-Driven)

### 8.1 Danh sách Hyperparameters

| Param | Mô tả | Grid quét | Mặc định ban đầu |
|-------|-------|----------|-------------------|
| `WEIGHT_STAT` | Trọng số Tầng Thống kê | `[0.3, 0.4, 0.5, 0.6, 0.7]` | 0.6 |
| `WEIGHT_ASTRO` | Trọng số Tầng Huyền học (= 1 - WEIGHT_STAT) | tự tính | 0.4 |
| `STAT_WINDOW` | Cửa sổ thống kê (ngày) | `[30, 60, 90, 180, 365]` | 90 |
| `GAN_THRESHOLD` | Ngưỡng Số Gan (ngày) | `[15, 20, 25, 30, 35, 40]` | 25 |
| `TOP_N_CANDIDATES` | Số lượng số qua Tầng 1 | `[10, 15, 20]` | 15 |
| `BOOST_STRONG` | Điểm boost khi trùng Hành Vượng | `[10, 15, 20, 25]` | 20 |
| `BOOST_SUPPORT` | Điểm boost khi trùng Hành Sinh | `[5, 10, 15]` | 10 |
| `PENALTY_CLASH` | Điểm phạt khi gặp Hành Khắc | `[-5, -10, -15]` | -10 |
| `USE_BATTU` | Có dùng Bát Tự cá nhân hóa | `[True, False]` | True |
| `USE_EVENTS` | Có dùng Event-Driven Boost | `[True, False]` | False (Sprint 3) |

### 8.2 Quy trình Backtest tối ưu

```mermaid
flowchart LR
    A[Cào 365 ngày lịch sử] --> B[Chia: 270 ngày Train / 90 ngày Test]
    B --> C[Grid Search trên Train Set]
    C --> D[Chọn bộ param có Win Rate cao nhất]
    D --> E[Validate trên Test Set]
    E --> F{Win Rate Test ≥ Baseline?}
    F -- Có --> G[Lưu vào bảng ml_weights]
    F -- Không --> H[Cảnh báo Overfitting → điều chỉnh Grid]
```

### 8.3 Metrics đánh giá

| Metric | Công thức | Mục tiêu |
|--------|----------|----------|
| **Broad Match Win Rate** | Số ngày có ≥1 số đúng / Tổng ngày | ≥ 40% |
| **Exact Match Win Rate** | Số ngày đúng Alpha Signal / Tổng ngày | ≥ 3% (baseline xác suất = 2%) |
| **PnL (Profit & Loss)** | Tổng tiền thắng - Tổng tiền đặt | > 0 |
| **Sharpe Ratio** | Mean(daily PnL) / Std(daily PnL) | > 0.5 |
| **Max Drawdown** | Chuỗi thua dài nhất liên tiếp | < 15 ngày |

> **Lưu ý quan trọng**: Baseline Broad Match Win Rate khi Allocate bừa 5 số ≈ 73%
> (vì 27 lần quay/ngày × 5 số = xác suất ≥1 Hit rất cao).
> Nên metric chính phải là **PnL** (có lãi thật không), không chỉ Win Rate.

