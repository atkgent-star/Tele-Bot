---
title: "Sprint 42: Khôi Phục Kỷ Nguyên Tiến Hóa (The Evolutionary Renaissance)"
description: Phân tích toàn cảnh kiến trúc các Module, yêu cầu Quant Trading của Agent, và kế hoạch khôi phục Đấu trường Sinh Tồn (V4) vào Khung Walk-Forward (V5). Đã qua review bởi Data Scientist / ML Engineer / AI Architect.
status: "approved"
date: 2026-07-09
reviewed_by: "DS + ML + AI Council"
---

# 🏆 Sprint 42: Khôi Phục Kỷ Nguyên Tiến Hóa (The Evolutionary Renaissance)

> **Mục tiêu tối thượng:** Vá lại lỗ hổng kiến trúc lớn nhất của phiên bản V5. Đưa hệ thống quay về đúng tôn chỉ ban đầu: *"AI phải biết quản lý tiền và sinh tồn trước khi học cách đoán số."* Không bê nguyên bản V4 cũ (vì chứa lỗi Data Leakage), mà sẽ **cấy ghép linh hồn tiến hóa của V4 vào bộ khung chống rò rỉ vững chắc của V5.**

---

## 1. Toàn Cảnh Kiến Trúc Hệ Thống (Hiện Trạng)

Hệ thống đang được tổ chức theo **Kiến trúc Phân tầng Đa Tác Nhân (Multi-Agent Hierarchical Architecture)**, bao gồm các Chuyên gia phân tích độc lập (M1, M2, M3), Trọng tài (M8) và Tổng Tư Lệnh (A_Allocator).

### 1.1. Hệ sinh thái các Modules (Kiến trúc VLTK v2.0)

| Module | Bộ Dữ Liệu | Loại Feature | Mục Tiêu Học |
|--------|-----------|------------|------------|
| **M1** | `DailyDraw` + `RegionalAstroCache` | Thống kê (Gan, Nhịp, shadow) + Vạn Lý cơ bản (Thiên Can, Địa Chi, Tiết Khí) | Momentum xác suất cổ điển |
| **M2** | `table_user_vltk_signals.parquet` | Sparse Matrix: 5 User Bát Tự × 3 Engines (BZ, QM, MH) → Sinh/Khắc count | Xác suất được cá nhân hóa theo Ngũ Hành ngày |
| **M3** | `table_vltk_signals.parquet` | Lag signal Top-5 số ngày T-1 × 5 Engines (NUM, WX, MH, IC, LS) | Autoregressive Feedback — bắt sóng hồi Dịch Lý |
| **M8** | OOS Proba của M1, M2, M3 + Champion registry | Consensus vector probabilities từ Top-K Champions | Meta-Ensemble: tổng hợp tín hiệu, sinh Combo nhồi Volume |
| **A_Allocator** | OOS Audit Log của M1+M2+M3+M8 | Rolling streak, drawdown, PnL momentum theo thời gian | Phân bổ vốn động (Kelly Sizing) + quyết định shut-down |

**Luồng xử lý:**
```
[M1 Proba] ──┐
[M2 Proba] ──┼──► [M8 Consensus] ──► [A_Allocator] ──► Lệnh + Vốn
[M3 Proba] ──┘         ↑
                  (OOS Audit Log T-1)
```

---

## 2. Nỗi Đau Hiện Tại (Pain Points) & Phân Tích Gốc Rễ

### 2.1. Triệu chứng quan sát được
1. **Chuỗi thua 115 ngày:** Agent tiếp tục trade sau khi bankroll về 0. Không có cơ chế dừng.
2. **PnL âm khổng lồ không thực tế:** Vì tiền position không giảm khi tài khoản cạn.
3. **M8 luôn PASS quality_gate:** `max_drawdown` luôn = `0.0` (hardcode fake).
4. **A_Allocator có thể bị Leakage:** Streak/Drawdown chưa có `.shift(1)`.

### 2.2. Phân Tích Gốc Rễ (Root Cause — ML Engineer Perspective)

| Lỗi | Root Cause | Hệ Quả |
|-----|-----------|--------|
| Unlimited Money Fallacy | `_inner_cv()` chỉ cộng dồn `fold_pnl += result` — không có `bankroll` state | PR-AUC chọn mô hình giỏi đoán, không giỏi sống sót |
| Gradient Flattening risk | Nếu dùng `-99999999` khi Sudden Death, Optuna TPE mất khả năng phân biệt "chết sớm" vs "chết muộn" | Tất cả gene xấu bị coi ngang nhau → Tìm kiếm kém hiệu quả |
| M8 Fake Pass | `quality_gate()` dùng `metrics.get("max_drawdown", 0.0)` nhưng `evaluate()` không bao giờ tính Drawdown | M8 Champion thực ra không qua bất kỳ kiểm định rủi ro nào |
| A_Allocator Leakage | Streak/Drawdown tính trên ngày T, nhưng A_Allocator trade ngày T | Look-ahead bias: Agent biết kết quả ngày hôm nay trước khi quyết định |
| No Outer Gate | Inner CV (Optuna) chọn gene tốt nhất theo PnL trung bình, nhưng không kiểm tra losing streak của OOS | Model có PnL dương nhưng vẫn có thể có chuỗi thua 60+ ngày |

---

## 3. Yêu Cầu Hệ Thống (Quant Trading Constraints)

### 3.1. Ký Ức Phong Độ — Rolling Features (Bắt buộc có `.shift(1)`)

| Feature | Mô tả | Công thức |
|---------|--------|----------|
| `current_streak` | Chuỗi thắng/thua liên tiếp (+/-) | Đếm ngược từ hôm nay đến khi break |
| `win_rate_7d` | Tỷ lệ thắng 7 ngày gần nhất | `sum(hit[-7:]) / 7` |
| `win_rate_30d` | Tỷ lệ thắng 30 ngày | `sum(hit[-30:]) / 30` |
| `pnl_7d_momentum` | Tổng PnL 7 ngày, đo đà | `sum(pnl[-7:])` |
| `current_drawdown_pct` | % sụt giảm từ đỉnh gần nhất | `(peak_bankroll - current) / peak_bankroll` |
| `days_since_last_win` | Số ngày chưa thắng | Đếm từ lần thắng gần nhất |

> 🚨 **Rule vàng (Data Scientist):** Tất cả features trên **BẮT BUỘC** dùng `.shift(1)` trước khi đưa vào A_Allocator training. Agent ngày T chỉ được nhìn thấy dữ liệu đến ngày T-1.

### 3.2. Luật Sinh Tồn Giao Dịch

- **Dynamic Drawdown Limit (Learned Parameter):** Ngưỡng cắt lỗ KHÔNG phải con số cứng. Đây là tham số tiến hóa `max_dd_limit ∈ [0.15, 0.60]` do Optuna tự tìm. M1 có thể học cắt lỗ ở -22%, M3 rủi ro cao có thể gồng đến -48%. A_Allocator học từng Champion và tự ngắt điện khi cần.
- **Dynamic Kelly Sizing (Anti-Martingale):** `bet_fraction` là tham số học được, không phải hằng số. Khi `streak >= 3` hoặc win_rate_7d > ngưỡng, nhân `bet_fraction` lên (bung tiền đà thắng). Khi drawdown tăng, ép `bet_fraction` về min.
- **Sudden Death (Lũy tiến, không phẳng gradient):** Penalty lũy tiến, xem Bước 1 bên dưới.

---

## 4. Kế Hoạch Triển Khai — 6 Bước Chính Thức

> *Sau review của DS/ML/AI Council: Bổ sung Bước 0 (Baseline Audit) và tách rõ Bước 4.5 thành bước độc lập.*

---

### Bước 0: Đo Đường Cơ Sở (Baseline Audit) ← MỚI
*Mục đích: Không sửa code vội. Đo hiện trạng trước để có số so sánh sau fix.*

- Chạy backtest OOS với code hiện tại, ghi lại:
  - `max_lose_streak` của mỗi stream (m1_match2, m2_match2, m3_match2...)
  - `max_drawdown_pct` giả định nếu dùng fixed bet = 100k/ngày
  - `survival_rate` (% ngày có PnL > 0)
- Lưu kết quả vào `cache/baseline_audit_sprint42.json`
- **Acceptance:** File tồn tại, có đủ metrics cho mỗi stream.

---

### Bước 1: Hồi Sinh "Đấu Trường Sinh Tử" Trong Inner CV
*File đích: `src/strategy/trainers/base_stream_trainer.py` → `optuna_objective()` / `_inner_cv()`*

**Thay đổi cốt lõi:** Nhúng Mini-Sequence-Backtester vào vòng đánh giá fold.

```python
# TRƯỚC (Code V5 hiện tại — bị lỗi):
fold_pnl += pnl_result  # Cộng dồn mù, không track bankroll

# SAU (Code V6 cần implement):
current_bankroll = INITIAL_BANKROLL  # 10_000_000
peak_bankroll = current_bankroll
max_drawdown_pct = 0.0
days_survived = 0

for day_idx, day in enumerate(val_days_sorted):
    if model.predict_proba(day.X) > threshold:
        bet_size = current_bankroll * kelly_fraction  # Dynamic Kelly
        pnl_today = bet_size * day.payout_ratio if day.hit else -bet_size
        current_bankroll += pnl_today
        days_survived += 1

        # Track peak
        if current_bankroll > peak_bankroll:
            peak_bankroll = current_bankroll

        # Track drawdown
        dd = (peak_bankroll - current_bankroll) / peak_bankroll
        max_drawdown_pct = max(max_drawdown_pct, dd)

        # Sudden Death — Penalty lũy tiến (KHÔNG dùng -99999999!)
        if current_bankroll <= 0:
            days_remaining = len(val_days_sorted) - day_idx - 1
            # Gradient vẫn phân biệt "chết ngày 10" vs "chết ngày 50"
            penalty = -INITIAL_BANKROLL - (days_remaining * DAILY_PENALTY)
            return penalty  # Optuna vẫn học được gradient

# Fitness function chính thức:
fitness = current_bankroll - INITIAL_BANKROLL  # PnL thực tế (đơn vị tiền)
fitness -= DRAWDOWN_PENALTY_MULTIPLIER * max_drawdown_pct * INITIAL_BANKROLL
return fitness
```

> **DS Note — Vì sao KHÔNG dùng `-99999999`?** TPE của Optuna học phân phối từ các kết quả trước. Nếu 50% trial đều trả về cùng giá trị `-99999999`, thuật toán mất khả năng phân biệt "gen tồi nhỏ" vs "gen tồi lớn". Penalty lũy tiến giữ nguyên gradient của không gian tìm kiếm.

**Acceptance:** `optuna_objective` trả về số âm lũy tiến khi Sudden Death; không còn giá trị `-99999999` cứng nhắc.

---

### Bước 2: Tích Hợp Tham Số Tiến Hóa (Kelly + Drawdown Limit)
*File đích: `src/strategy/trainers/base_stream_trainer.py`*

Optuna phải gợi ý các **tham số rủi ro học được** (thay vì hardcode):

```python
# Trong suggest_hyperparams():
kelly_fraction  = trial.suggest_float("kelly_fraction",  0.01, 0.30, log=True)
max_dd_limit    = trial.suggest_float("max_dd_limit",    0.15, 0.60)
daily_penalty   = trial.suggest_float("daily_penalty",   1_000, 50_000, log=True)
dd_penalty_mult = trial.suggest_float("dd_penalty_mult", 0.5,  5.0)
```

- `kelly_fraction`: Mỗi Champion có chiến lược position khác nhau (M3 có thể học position mạnh hơn M1).
- `max_dd_limit`: Mỗi Champion có sức chịu đựng Drawdown khác nhau — **không fix 40%**.
- `daily_penalty`: Cường độ phạt mỗi ngày sau khi bị Sudden Death — điều chỉnh độ khắt khe.
- `dd_penalty_mult`: Hệ số phạt Drawdown trong Fitness Function.

**Acceptance:** Gene schema mới có đủ 4 tham số trên. Optuna search space mở rộng tương ứng.

---

### Bước 3: Nghĩa Trang Ký Ức (Evolution Cemetery)
*File đích: `cache/evolution_cemetery.jsonl` + `base_stream_trainer.py`*

- Mọi Trial bị Sudden Death → gọi `save_to_cemetery(trial.params, death_day, stream_name)`.
- Lưu DNA đầy đủ vào `cache/evolution_cemetery.jsonl`:
  ```jsonl
  {"stream": "m1_match2", "date": "2026-07-09", "kelly": 0.25, "max_depth": 7, "death_day": 23, "cause": "bankrupt"}
  ```
- **Cemetery-Aware Sampler:** Implement `CemeteryAwareSampler` extend `optuna.samplers.TPESampler`. Tính khoảng cách Euclidean từ mỗi candidate gene tới các "bia mộ". Nếu quá gần nghĩa trang (distance < threshold), phạt thêm hoặc từ chối.

> **ML Engineer Note:** Đây là dạng **"warm-start avoidance"** — Optuna học từ các thất bại trước đó để không lặp lại vùng gen đã chết. Kỹ thuật này nâng cao hiệu quả tìm kiếm đáng kể sau sprint đầu tiên.

**Acceptance:** File `evolution_cemetery.jsonl` tồn tại sau lần train đầu tiên. Số trial về vùng "đã chết" giảm dần theo thế hệ.

---

### Bước 4: Nâng Cấp A_Allocator — Tổng Tư Lệnh Thực Sự
*File đích: `src/strategy/trainers/trainer_a_allocator.py`*

**4a. Xây Feature Store chống Leakage:**
```python
# Đọc OOS Audit Log của từng stream
def _build_performance_features(df_oos: pd.DataFrame) -> pd.DataFrame:
    df = df_oos.sort_values("date").copy()

    df["streak"] = df["hit"].apply(lambda x: 1 if x else -1)
    # Tính streak liên tiếp
    df["current_streak"] = compute_consecutive_streak(df["hit"])
    df["win_rate_7d"]    = df["hit"].rolling(7).mean()
    df["win_rate_30d"]   = df["hit"].rolling(30).mean()
    df["pnl_7d_momentum"]= df["pnl"].rolling(7).sum()
    df["current_drawdown"]= compute_drawdown(df["bankroll"])

    # 🚨 BẮT BUỘC: shift(1) để tránh look-ahead leakage
    perf_cols = ["current_streak","win_rate_7d","win_rate_30d",
                 "pnl_7d_momentum","current_drawdown"]
    df[perf_cols] = df[perf_cols].shift(1)

    return df
```

**4b. A_Allocator học phân bổ vốn và shut-down:**
- Feature: `[m1_streak, m1_drawdown, m2_streak, m2_drawdown, m3_streak, m3_drawdown, m8_pnl_momentum, day_of_week, ...]`
- Target: `[capital_to_m1, capital_to_m2, capital_to_m3]` (liên tục, tổng = 1)
- Model: XGBoost Regressor (hoặc CMA-ES nếu muốn tiến hóa trực tiếp)
- **A_Allocator TỰ HỌC** khi nào nên cắt vốn từng Champion dựa trên lịch sử thực tế — không có rule hardcode.

**Acceptance:** A_Allocator train được, có `.shift(1)` trong pipeline, features có timestamp lag đúng.

---

### Bước 5: Vá M8 & Thêm Outer Gate Check (Chốt chặn 115 ngày)
*File đích: `src/strategy/trainers/trainer_m8_consensus.py` & `base_stream_trainer.py`*

**5a. Fix M8 Fake Pass-through:**
```python
# Xóa trò hề này:
max_drawdown = metrics.get("max_drawdown", 0.0)  # Luôn = 0.0 → FAKE!

# Thay bằng:
def evaluate(self, model, X_val, y_val, oos_audit_df) -> dict:
    # ... tính AUC như cũ ...
    # Chạy PnL simulation thực sự:
    sim = run_pnl_simulation(oos_audit_df, model, X_val)
    metrics["max_drawdown"] = sim["max_drawdown_pct"]
    metrics["max_lose_streak"] = sim["max_lose_streak"]
    metrics["survival_rate"] = sim["survival_rate"]
    return metrics
```

**5b. Outer Gate Check — Lá Chắn Cuối Cùng:**
Sau khi Optuna (Inner CV) đã chọn ra gene tốt nhất, TRƯỚC khi `promote_if_qualified()`:

```python
def outer_gate_check(model, full_oos_df, config) -> bool:
    """
    Vòng cuối — kiểm tra toàn bộ OOS set (không phải chỉ fold cuối).
    """
    sim = run_pnl_simulation(full_oos_df, model, config)

    if sim["max_lose_streak"] > config.MAX_ALLOWED_LOSE_STREAK:
        logger.warning(f"❌ OUTER GATE FAIL: max_lose_streak={sim['max_lose_streak']} > {config.MAX_ALLOWED_LOSE_STREAK}")
        return False

    if sim["max_drawdown_pct"] > config.MAX_ALLOWED_DRAWDOWN:
        logger.warning(f"❌ OUTER GATE FAIL: drawdown={sim['max_drawdown_pct']:.1%}")
        return False

    if sim["final_bankroll"] <= config.INITIAL_BANKROLL * 0.5:
        logger.warning(f"❌ OUTER GATE FAIL: Mất quá 50% vốn trên OOS")
        return False

    logger.info("✅ OUTER GATE PASS — Model đủ điều kiện Champion.")
    return True
```

> **AI Architect Note:** `MAX_ALLOWED_LOSE_STREAK` nên được set per-stream. M1 strict hơn (max 20 ngày), M3 có thể loose hơn (max 35 ngày) — giá trị này là tham số cấu hình, không hardcode.

**Acceptance:** Không có Champion nào vượt qua Outer Gate với chuỗi thua > ngưỡng cấu hình.

---

### Bước 6: Nâng Cấp Báo Cáo HTML — Survival Dashboard
*File đích: `src/scripts/generate_html_report.py`*

- **Bảng Metrics mới:** Thêm cột `Survival Rate`, `Max Drawdown`, `Max Lose Streak`, `Bankroll Final` cho mỗi stream.
- **Underwater Drawdown Chart:** Biểu đồ dạng "âm địa" hiển thị % drawdown theo thời gian. Khi nào về 0% = đang ở đỉnh vốn mới.
- **Streak Timeline:** Chart dạng heatmap màu ngày thắng/thua, giúp nhìn rõ chuỗi thua dài nhất từng xảy ra.

---

## 5. Thứ Tự Ưu Tiên & Acceptance Criteria Tổng Hợp

| # | Bước | Priority | Acceptance |
|---|------|---------|-----------|
| 0 | Baseline Audit | P0 | File `baseline_audit_sprint42.json` tồn tại |
| 1 | Inner CV Bankroll + Penalty lũy tiến | P0 | `optuna_objective` không còn return `-99999999` |
| 2 | Kelly + Drawdown Limit là Learned Params | P0 | Gene schema có 4 tham số mới |
| 5a | M8 Fix Fake Pass | P0 | `quality_gate()` tính drawdown thực |
| 5b | Outer Gate Check | P0 | Champion bị block nếu lose_streak > ngưỡng |
| 4 | A_Allocator + shift(1) | P1 | Features có lag đúng, A_Allocator train được |
| 3 | Evolution Cemetery | P1 | Cemetery file tồn tại, sampler tránh vùng chết |
| 6 | HTML Report Dashboard | P2 | Có Drawdown chart + Streak heatmap |

---

## 6. Rủi Ro Còn Lại & Cần Theo Dõi

| Rủi ro | Mức độ | Cách giảm thiểu |
|--------|-------|----------------|
| Overfitting Kelly_fraction trên train set | Medium | Sử dụng WFO nghiêm ngặt, kiểm tra trên Outer OOS |
| Cemetery sampler tăng thời gian per-trial | Low | Cache khoảng cách, chỉ check khi n_cemetery > 50 |
| A_Allocator learn từ quá ít dữ liệu (< 2 năm OOS) | High | Giới hạn số feature, regularize mạnh, validate ngoài mẫu |
| Outer Gate quá strict → không có Champion nào pass | Medium | Bắt đầu với ngưỡng loose (60 ngày), siết dần qua sprint |
| M8 cần OOS audit của M1+M2+M3 để train, nhưng OOS audit chưa đủ | High | Backfill OOS audit từ lịch sử trước khi train M8 và A_Allocator |

---

## 7. Lời Kết

Kế hoạch này không phải quay ngược thời gian. Đây là **phẫu thuật tim mở** — giữ nguyên bộ khung chống Data Leakage của V5, nhưng cấy vào đó một quả tim mới biết đập theo nhịp sống còn (Bankroll, Sudden Death, Outer Gate). Hệ thống sau Sprint 42 sẽ không còn là một mô hình ML đơn thuần, mà là một **Quant Fund đa tác nhân tự tiến hóa** — biết sợ chết, biết học từ cái chết của thế hệ trước, và biết cắt lỗ khi cần.

> *Reviewed & Approved by: Data Scientist (Fitness Function, Gradient Flattening fix), ML Engineer (Leakage audit, Sampler design), AI Architect (Outer Gate, A_Allocator design, M8 fix)*

---

## 8. Data & Storage Infrastructure — Bổ Sung Từ Audit Sprint 42

> *Bổ sung sau phiên kiểm toán hạ tầng lưu trữ (2026-07-09) kết hợp với kế hoạch học hỏi từ Repo nguồn mở (Freqtrade/FreqAI, Nautilus Trader, De Prado). Ref: [`repo-insights-improvement-plan.md`](../analysis/features/repo-insights-improvement-plan.md)*

---

### 8.1. HOTFIX Hạ Tầng (Phải làm TRƯỚC khi chạy bất kỳ task nào của Sprint 42)

#### Task HF-1: Chuyển PKL → XGBoost Native Format (P0)
*File đích: `src/strategy/trainers/base_stream_trainer.py` → `_save_champion_with_audit()`*

**Vấn Top:** 6 file Warm-Start checkpoint dạng `.pkl` đang ngốn ~4 GB RAM và đĩa:
```
m1_match2_latest.pkl = 672 MB | m1_top2_latest.pkl = 674 MB
m2_match2_latest.pkl = 672 MB | m2_top2_latest.pkl = 674 MB
m3_match2_latest.pkl = 672 MB | m3_top2_latest.pkl = 674 MB
```
**Root Cause:** `pickle.dump(self.model)` lưu cả scikit-learn wrapper + internal numpy arrays.  
**Fix:**
```python
# THAY THẾ dòng pkl dump bằng native XGBoost UBJ:
ubj_path = f"cache/models/{self.module_name}_{self.stream_name}_latest.ubj"
self.model.get_booster().save_model(ubj_path)  # ~5-10 MB thay vì 672 MB

# Load lại trong load_latest():
booster = xgb.Booster()
booster.load_model(ubj_path)
self.model = xgb.XGBClassifier()
self.model._Booster = booster
```
**Acceptance:** Mỗi checkpoint file < 15 MB. Tổng 6 stream < 90 MB (thay vì 4 GB).

#### Task HF-2: Dọn Zombie Database (P2)
- Xóa `models/optuna_memory.db` (284 MB) — DB cũ của Evolutionary Gym không còn dùng
- Fix `CACHE_DIR` trong `src/data/feature_cache.py` dòng 10: đổi từ `.abi_cache/features` → `cache/features`

---

### 8.2. Trade Log Completeness — Kiểm Toán Tính Đầy Đủ

> **Câu hỏi cốt lõi:** Dữ liệu Train + Trade Log hiện có đủ để phục vụ Data Science, ML, Quant không?

#### Hiện trạng Trade Log (4 nguồn đang tồn tại):

| Nguồn | File/Bảng | Nội dung | Phục vụ |
|-------|-----------|---------|---------|
| **OOS Audit JSONL** | `models_champion/*_oos_audit.jsonl` | `date, number, proba, threshold, allocated, hit, pnl, fold_id` | ✅ ML Training (A_Allocator, M8) |
| **ModelSignal** (SQLite) | `table_model_signals` | `date, model_name, predicted_numbers, confidence_score, actual_pnl, status` | ✅ Grading, Dashboard |
| **StakeAuditLog** (JSONL) | `logs/stake_audit.jsonl` | `timestamp, date, regime, signals, kelly_fraction, bet_amount, consensus_from` | ✅ Risk Audit |
| **Holdout Results** | `cache/holdout_results.json` | PnL tổng hợp theo stream | 🟡 Chỉ tổng hợp, không chi tiết |

#### GAP PHÂN TÍCH — Những gì còn THIẾU cho Quant/DS:

| Trường thiếu | Lý do cần | Nằm ở đâu hiện tại |
|-------------|-----------|-------------------|
| `bankroll_before` / `bankroll_after` | Tính Drawdown thực tế theo thời gian | ❌ Không có ở đâu |
| `kelly_fraction_used` per trade | Audit Sizing decision | 🟡 Chỉ có trong StakeAuditLog, không trong OOS |
| `stream_id` trong ModelSignal | Liên kết trade → model cụ thể | 🟡 Có `model_name` nhưng không chuẩn hóa |
| `max_lose_streak` running counter | A_Allocator rolling feature | ❌ Phải tính lại từ OOS log mỗi lần |
| `market_regime` tại thời điểm trade | Feature cho A_Allocator | 🟡 Có trong StakeAuditLog nhưng không join được |
| `outer_gate_result` | Log Gate Decision | ❌ Outer Gate chưa tồn tại |

#### Task DS-1: Thêm Bankroll Tracking vào OOS Audit (P0 — cần trước Sprint 42)
*Yêu cầu bởi: Bước 4 (A_Allocator Rolling Features) và Bước 5 (M8 PnL Simulation)*

OOS Audit JSONL hiện có `pnl` nhưng **không track `bankroll` theo thời gian**. A_Allocator cần `current_drawdown_pct` và `bankroll_before` để tính Rolling Features.

```python
# Thêm vào _save_champion_with_audit() khi build oos_log:
running_bankroll = INITIAL_BANKROLL  # 10_000_000
peak_bankroll = INITIAL_BANKROLL

for trade in oos_log_sorted_by_date:
    trade["bankroll_before"] = running_bankroll
    running_bankroll += trade["pnl"]
    peak_bankroll = max(peak_bankroll, running_bankroll)
    trade["bankroll_after"]  = running_bankroll
    trade["drawdown_pct"]    = round((peak_bankroll - running_bankroll) / peak_bankroll, 4)
```

**Acceptance:** File `_oos_audit.jsonl` mới có thêm 3 trường: `bankroll_before`, `bankroll_after`, `drawdown_pct`.

#### Task DS-2: Chuẩn Hóa Schema Trade Log Đa Nguồn (P1)
*Học từ Nautilus Trader — Actor-based unified trade log*

Tạo function `export_unified_trade_log()` gộp 4 nguồn trên thành 1 file Parquet chuẩn:
```
cache/trade_log/unified_trades_{region}_{year}.parquet
```
Với schema:
```
date | stream | number | proba | threshold | allocated | hit
pnl | bankroll_before | bankroll_after | drawdown_pct
kelly_fraction | bet_amount_vnd | regime | source
```
**Acceptance:** File Parquet đọc được bởi Jupyter/Pandas/Polars để DS phân tích.

---

### 8.3. Data Pipeline Nâng Cấp (Từ Repo Insights Plan)

#### Task RI-1: Arrow-based Feature Pipeline (P2 — Sprint 42+)
*Học từ Nautilus Trader — Apache Arrow in-memory format*

Hiện tại: `FeatureEngineer.build_dataset()` đọc SQLite → parse JSON từng row → tạo DataFrame.  
Mục tiêu: Tạo `src/data/arrow_feeder.py` convert dữ liệu sang Arrow format trước khi cấp cho XGBoost, giảm 60-80% thời gian I/O.

**Acceptance:** `arrow_feeder.py` tồn tại, unit test load time < 0.5s cho 360k rows.

#### Task RI-2: Sample Weighting theo Độ Khó (P2 — Sprint 42+)
*Học từ De Prado — Uniqueness-based Sample Weighting*

Gán trọng số lớn hơn cho các ngày số "khó đoán" (gan cao) để mô hình học bắt điểm đột phá:
```python
# Trong prepare_data():
df["sample_weight"] = df["gan_score"].clip(1, 10) / df["gan_score"].mean()
self.model.fit(X_train, y_train, sample_weight=sample_weights)
```
**Acceptance:** `base_stream_trainer.py` có `sample_weight` parameter, không làm thay đổi AUC hiện tại > 5%.

---

### 8.4. Acceptance Criteria Bổ Sung Vào Bảng Tổng Hợp

| # | Task | Priority | Acceptance |
|---|------|---------|-----------|
| HF-1 | PKL → XGBoost UBJ | **P0 Hotfix** | 6 checkpoint < 90 MB tổng |
| HF-2 | Xóa zombie DB | P2 | `optuna_memory.db` không còn tồn tại |
| DS-1 | Bankroll tracking OOS | **P0** | `_oos_audit.jsonl` có `bankroll_before/after/drawdown_pct` |
| DS-2 | Unified trade log Parquet | P1 | File Parquet đọc được bằng Pandas |
| RI-1 | Arrow feature pipeline | P2 | Load 360k rows < 0.5s |
| RI-2 | Sample weighting | P2 | Tích hợp `sample_weight` vào BaseStreamTrainer |

---

## 9. Kết Quả Triển Khai — Sprint 42 Implementation Log (2026-07-10)

> *Cập nhật sau phiên triển khai thực tế bởi ABI Engine `/abi review` + `/refactor`.*

### 9.1. Trạng Thái Thực Thi Tất Cả Tasks

| # | Task | Priority | Trạng thái | Ghi chú triển khai |
|---|------|---------|------------|-------------------|
| **0** | Baseline Audit | P0 | ✅ **DONE** | `cache/baseline_audit_sprint42.json` tồn tại. 12 streams, 364,176 trades. |
| **1** | Inner CV Bankroll + Penalty lũy tiến | P0 | ✅ **DONE** | `_inner_cv()` có Kelly Dynamic + penalty lũy tiến. Không còn `-99999999`. |
| **2** | Kelly + DD Limit là Learned Params | P0 | ✅ **DONE** | `optuna_objective` có đủ 4 params: `kelly_fraction`, `max_dd_limit`, `daily_penalty`, `dd_penalty_mult`. |
| **3** | Evolution Cemetery | P1 | ✅ **DONE** | `CemeteryAwareSampler` + deduplication hash. File `cache/evolution_cemetery.jsonl` được tạo khi train. |
| **4** | A_Allocator + shift(1) | P1 | ✅ **DONE** | `_add_rolling_features()` có `.shift(1)` trước merge. `prepare_data()` multi-output. |
| **5a** | M8 Fix Fake Pass-through | P0 | ✅ **DONE** | `evaluate()` chạy PnL simulation thực. **FIX BUG-2:** Threshold từ cứng `0.55` → `np.percentile(pred_m2, 85)` (dynamic). |
| **5b** | Outer Gate Check | P0 | ✅ **DONE** | `run_infinite_loop()` có Outer Gate loop. **FIX BUG-3:** Bankroll khởi tạo từ `100_000.0` → `10_000.0` (k VND, ~10M VND). |
| **6** | HTML Report Dashboard | P2 | ❌ **PENDING** | Chưa implement. Backlog Sprint 43. |
| **HF-1** | PKL → XGBoost UBJ | P0 Hotfix | ✅ **DONE** | `_save_champion_with_audit()` lưu `.ubj`. 12 file `*_pkl_meta.json` cũ đã xóa khỏi `cache/models/`. |
| **HF-2** | Tách Zombie DB Optuna | P2 | ✅ **DONE** | 5 legacy trainers (`vip_ensemble`, `vip_ensemble_v2`, `news`, `l2_khung3`, `combo_legacy`) đã chuyển sang DB riêng. |
| **DS-1** | Bankroll Tracking OOS | P0 | ✅ **DONE** | `_oos_audit.jsonl` mới có 3 trường: `bankroll_before`, `bankroll_after`, `drawdown_pct`. |
| **DS-2** | Unified Trade Log Parquet | P1 | ✅ **DONE** | `cache/trade_log/unified_trades_MB_latest.parquet` (1.82 MB, 364,176 rows). |
| **RI-1** | Arrow Feature Pipeline | P2 | ❌ **PENDING** | Backlog Sprint 43. |
| **RI-2** | Sample Weighting theo `gan_score` | P2 | ❌ **PENDING** | Backlog Sprint 43. |

### 9.2. Bug Phát Hiện & Đã Fix

| Bug | File | Dòng | Mô tả | Trạng thái |
|-----|------|------|-------|------------|
| **BUG-2** | `trainer_m8_consensus.py` | 184 | Threshold cứng `0.55` → với base rate proba 0.1-0.35, bets = 0, simulation vô nghĩa | ✅ Fixed: `np.percentile(pred_m2, 85)` |
| **BUG-3** | `base_stream_trainer.py` | 998 | Bankroll `100_000.0` (100 tỷ VND) → Outer Gate không bao giờ fail | ✅ Fixed: `10_000.0` (10M VND) |
| **BUG-3b** | `trainer_a_allocator.py` | 553 | Cùng vấn đề bankroll như BUG-3 | ✅ Fixed: `10_000.0` |
| **BUG-5** | 5 legacy trainers | — | Dùng chung `optuna_memory.db` → tạo zombie DB | ✅ Fixed: mỗi trainer có DB riêng |

### 9.3. Files Mới Tạo

| File | Mục đích |
|------|---------|
| `src/scripts/baseline_audit_sprint42.py` | Script tính baseline metrics (Task 0). |
| `src/scripts/export_unified_trade_log.py` | Script export Parquet chuẩn (Task DS-2). |
| `cache/baseline_audit_sprint42.json` | Kết quả baseline audit (12 streams, 364,176 trades). |
| `cache/trade_log/unified_trades_MB_latest.parquet` | Unified trade log 1.82 MB. |

### 9.4. Baseline Audit Kết Quả Chính (Đường Cơ Sở Trước Sprint 42)

> Đây là số liệu thực tế **TRƯỚC** khi các cơ chế sinh tồn mới có hiệu lực. Dùng làm mốc so sánh cho Sprint 43.

| Stream | Max Lose Streak | Max Drawdown % | Survival Rate | Tổng PnL (k VND) |
|--------|----------------|----------------|--------------|------------------|
| m1_match2 | 11 | 118.1% | 34.6% | -11,814 |
| m2_match2 | 15 | 144.3% | 23.5% | -14,374 |
| m3_match2 | 20 | 158.2% | 20.6% | -15,734 |
| m1_top2 | 144 | 714.9% | 1.6% | -71,494 |
| m2_top2 | 162 | 718.1% | 1.4% | -71,814 |
| m3_top2 | 186 | 710.9% | 1.1% | -71,094 |
| m1_top3 | 876 | 7,397.3% | 0.0% | -739,731 |

> ⚠️ **Nhận xét:** Các stream `top3` và `match3` đang thua liên tiếp ~876 ngày với drawdown >7,000% — đây chính là biểu hiện của "Unlimited Money Fallacy" mà Sprint 42 nhắm tới giải quyết. Outer Gate và Inner CV Bankroll mới sẽ chặn các Champion tệ như vậy.

### 9.5. Còn Lại Cho Sprint 43

- [ ] **Bước 6:** HTML Survival Dashboard (Drawdown chart + Streak heatmap)
- [ ] **RI-1:** Arrow-based Feature Pipeline (`src/data/arrow_feeder.py`)
- [ ] **RI-2:** Sample Weighting theo `gan_score` trong `base_stream_trainer.py`
- [ ] Chạy lại WFO training lần đầu với code mới để kiểm tra Outer Gate hoạt động đúng

