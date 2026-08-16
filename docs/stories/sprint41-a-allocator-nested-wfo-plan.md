---
title: "Sprint 41: A_Allocator — The Portfolio Commander (Zero-Halu Nested WFO)"
description: Tái kiến trúc A_Allocator thành Portfolio Manager toàn quyền — tự chọn số (1-30), tự phân bổ vốn cho cả Match2 và Top2
status: "planning"
date: 2026-07-09
linked_epic: "Epic 12 — Vanguard Architecture"
author: "ABI Framework"
---

# 🏆 Sprint 41: A_Allocator — The Portfolio Commander

> **Vai trò cốt lõi:** A_Allocator là **THẰNG QUAN TRỌNG NHẤT** toàn hệ thống.
> M1, M2, M3 chỉ là "Chuyên gia phân tích" báo cáo lên. A_Allocator mới là "Tổng Tư Lệnh" —
> **toàn quyền** quyết định Allocate số nào, Allocate luồng nào (Match2 hay Top2 hay cả hai), và đặt bao nhiêu tiền.
> Nó **tự học** số lượng bet tối ưu (1-30 số/ngày) thông qua Nested WFO + Optuna.

---

## 1. Vấn Top Kiến Trúc Hiện Tại (Sprint 40.5 để lại)

| Vấn Top | Chi tiết |
|--------|---------|
| **Survivorship Bias** | Chỉ đọc OOS audit của champion đã thắng → thế giới lạc quan giả tạo |
| **Temporal Leakage** | Union nhiều champion file → phủ kín timeline → A_Allocator đã "biết" kết quả Holdout trước |
| **Thiếu WFO Layer 2** | Train 1 cục không có "Trade Mù" — không kiểm chứng được khả năng tổng quát hóa |
| **Chỉ xử lý 1 stream** | Code cũ train riêng cho match2, riêng cho top2 → không tối ưu joint portfolio |
| **Số lượng bet cứng** | Hardcode `top_3` → không tự học được strategy 1-30 số tốt nhất |

---

## 2. Vai Trò Thực Sự: Portfolio Commander

### 2.1 Phân cấp quyền lực trong hệ thống

```
                    ┌──────────────────────────────┐
                    │         A_ALLOCATOR           │  ← TỔNG TƯ LỆNH
                    │    (Portfolio Commander)      │     TOÀN QUYỀN quyết định
                    └───────────────┬──────────────┘
                                    │ nhận báo cáo từ
              ┌─────────────────────┼──────────────────────┐
              ▼                     ▼                      ▼
         ┌─────────┐          ┌─────────┐          ┌─────────┐
         │   M1    │          │   M2    │          │   M3    │
         │ Stats   │          │ VLTK    │          │ Astro   │
         └─────────┘          └─────────┘          └─────────┘
         proba[0..99]         proba[0..99]         proba[0..99]
         match2 + top2        match2 + top2        match2 + top2
```

### 2.2 Những gì A_Allocator PHẢI tự học (không được hardcode)

| Quyết định | Range | Cơ chế học |
|-----------|-------|------------|
| **Chọn bao nhiêu số** | **1 → 30 số/ngày** | `threshold_pct` được Optuna tự tìm |
| **Chọn số nào** | Pool từ tất cả số M1+M2+M3 Top xuất | XGBoost predict P(win) cho từng (number, stream) |
| **Match2 hay Top2 hay cả hai** | Joint decision | Feature space 2 stream, học cross-stream correlation |
| **Đặt bao nhiêu tiền mỗi số** | Fractional Kelly | `kelly_fraction` là hyperparameter Optuna |

---

## 3. Kiến Trúc Mới: Nested WFO + Portfolio Optimization

### 3.1 Toàn cảnh 10 năm data

```
TOÀN BỘ DATA (10 NĂM: 2016 → 2026)
─────────────────────────────────────────────────────────────────
Layer 1 (M1/M2/M3):
  [2016-2017: Train Lock] → [2018-2026: OOS Auction → 8 năm _oos_audit.jsonl]
                                             │
                                             ▼
Layer 2 (A_Allocator):
  Input: 8 năm OOS Audit từ M1+M2+M3 cho cả match2 và top2
  [2018-2019: A_Al Train Lock] → [2020-2026: A_Al Trade Mù — 6 năm Holdout]
                                          │
                                          ▼
                           a_allocator_oos_audit.jsonl
                           (PnL thực tế, Zero-Halu, Zero-Leakage)
```

### 3.2 Feature Space: 12 Features (per ngày per số)

```python
# Mỗi record sau pivot trong _get_dataframe():
{
  "date":              "2021-03-15",
  "number":            42,

  # 6 features gốc từ 3 module × 2 stream
  "m1_match2_proba":   0.82,
  "m2_match2_proba":   0.71,
  "m3_match2_proba":   0.65,
  "m1_top2_proba":     0.45,
  "m2_top2_proba":     0.38,
  "m3_top2_proba":     0.52,

  # 6 derived features (tự tính, không rò rỉ tương lai)
  "consensus_match2":  0.73,      # avg của 3 module match2
  "consensus_top2":    0.45,      # avg của 3 module top2
  "agreement_score":   2,         # số model cùng Top xuất số này
  "max_proba":         0.82,      # conviction cao nhất
  "ev_match2":         0.34,      # EV = p*80 - (1-p)*23 (normalized)
  "ev_top2":          -0.21,      # EV = p*700 - (1-p)*10 (normalized)

  # 2 labels riêng biệt
  "hit_match2":        1,
  "hit_top2":          0,
}
```

### 3.3 Output Portfolio mỗi ngày

```python
# Kết quả A_Allocator.allocate_portfolio(date):
{
  "match2_bets": {
    "42": {"kelly_stake": 46000},  # 2 tờ (23k/tờ)
    "07": {"kelly_stake": 23000},  # 1 tờ
    "88": {"kelly_stake": 69000},  # 3 tờ
    # 1-30 số tùy ngày, tùy thị trường
  },
  "top2_bets": {
    "42": {"kelly_stake": 20000},  # 2 tờ Top2
    # số bet top2 có thể khác match2
  },
  "total_daily_budget": 390000,
  "expected_pnl":       +85000,
}
```

**Quan trọng:** Số lượng bet mỗi ngày KHÔNG cố định. Ngày thị trường có nhiều tín hiệu đồng thuận → bet nhiều số hơn. Ngày tín hiệu yếu → chỉ bet 1-3 số.

---

## 4. Thiết Kế Kỹ Thuật

### 4.1 Class AllocatorTrainer kế thừa BaseStreamTrainer

```python
# src/strategy/trainers/trainer_a_allocator.py

class AllocatorTrainer(BaseStreamTrainer):
    """
    Portfolio Commander — Layer 2 Meta-Learner.
    Kế thừa TOÀN BỘ WFO + Optuna pipeline từ BaseStreamTrainer.
    Chỉ override 2 điểm:
      1. _get_dataframe(): đọc OOS Audit thay vì Lottery Features
      2. _inner_cv(): objective = PnL thực thay vì AUC
    """

    def _get_dataframe(self) -> pd.DataFrame:
        """
        Đọc models_champion/*_oos_audit.jsonl (tất cả module, cả match2 và top2)
        Pivot → DataFrame(date, number, m1_match2_proba, m2_match2_proba, ..., hit_match2, hit_top2)
        Sort by date để đảm bảo temporal ordering cho WFOSplitter
        """
        ...

    def get_target_col(self) -> str:
        return "hit_match2" if self.stream_name == "match2" else "hit_top2"

    def _inner_cv(self, df_train, target_col, params, cost, win_payout, n_inner=3):
        """
        Override objective: tối ưu ACTUAL PnL + Kelly sizing thay vì AUC.
        Optuna tự học:
          - threshold_pct (80-97): quyết định 1-30 số/ngày
          - kelly_fraction (0.1-0.5): quyết định vốn mỗi vé
        """
        ...
```

### 4.2 Dual-Stream Training

- Train **2 model riêng**: `AllocatorTrainer(stream_name="match2")` và `AllocatorTrainer(stream_name="top2")`
- Cùng feature space 12 chiều → học được cross-stream intelligence
- Tại inference: kết hợp 2 model + `CrossStreamOptimizer.compute_multi_asset_kelly()` để joint allocation

### 4.3 Optuna Search Space mở rộng

```python
# Trong optuna_objective() của AllocatorTrainer:
params = {
    "max_depth":        trial.suggest_int("max_depth", 2, 4),    # nhỏ hơn L1 vì feature đơn giản
    "learning_rate":    trial.suggest_float("lr", 0.01, 0.15),
    "threshold_pct":    trial.suggest_int("thr_pct", 80, 97),    # → số bet 1-30
    "kelly_fraction":   trial.suggest_float("kelly_f", 0.1, 0.5),  # MỚI: học bet sizing
    "reg_lambda":       trial.suggest_float("lambda", 1.0, 10.0), # cao hơn để chống overfit
}
```

### 4.4 WFOSplitter Config cho Layer 2

| Tham số | Layer 1 (M1/M2/M3) | Layer 2 (A_Allocator) | Lý do |
|---------|--------------------|-----------------------|-------|
| `min_train_days` | 730 (2 năm) | **365 (1 năm)** | Input đã là OOS sạch, ít noise hơn |
| `val_window_days` | 365 | **365** | Đủ để đo lường 1 chu kỳ đầy đủ |
| `gap_days` | 16 | **16** | Giữ nguyên — derived features có rolling window |
| `n_folds` | 5 | **5** | Giữ nguyên |

---

## 5. Kế Hoạch Triển Khai

### Phase 1 — Data Layer (Tuần 1)
- [ ] Viết `_get_dataframe()` đọc và pivot OOS audit của M1/M2/M3 (match2 + top2)
- [ ] Tính 6 derived features: `consensus_match2`, `consensus_top2`, `agreement_score`, `max_proba`, `ev_match2`, `ev_top2`
- [ ] Unit test: verify temporal ordering, no future data leakage

### Phase 2 — AllocatorTrainer Core (Tuần 1-2)
- [ ] Tạo `src/strategy/trainers/trainer_a_allocator.py`
- [ ] Override `_inner_cv()`: PnL objective + kelly_fraction trong Optuna
- [ ] Validate với WFOSplitter (`min_train_days=365`, `val_window_days=365`, `gap=16`)
- [ ] Chạy thử: confirm `validate_no_leakage() = True`

### Phase 3 — Dual-Stream + Capital Allocation (Tuần 2)
- [ ] Train match2 và top2 song song
- [ ] Tích hợp `CrossStreamOptimizer.compute_multi_asset_kelly()` cho joint allocation
- [ ] Champion save: `models_champion/MB_a_allocator_match2_win_XXXX_oos_audit.jsonl`

### Phase 4 — Inference Refactor (Tuần 2-3)
- [ ] `model_inference.py`: thay `allocate_capital(stream)` → `allocate_portfolio(date)`
- [ ] Output: `{match2_bets, top2_bets, total_budget, expected_pnl}`
- [ ] Kết nối với B1 Radar và B3 Circuit Breaker

### Phase 5 — Deprecate Legacy
- [ ] Mark `src/scripts/train_a_allocator.py` là **deprecated**
- [ ] Xóa hardcode `top_3` trong `src/strategy/a_allocator.py`
- [ ] Update `train_all_streams.py`: thêm 2 task A_ALLOCATOR-MATCH2 và A_ALLOCATOR-TOP2

---

## 6. Definition of Done

- [ ] Optuna tự học `threshold_pct` và `kelly_fraction` → không có giá trị hardcode
- [ ] Số bet/ngày dao động tự nhiên từ 1-30 tùy thị trường
- [ ] OOS PnL (match2 + top2 combined) > 0 trên **6 năm Holdout**
- [ ] `validate_no_leakage()` = `True`
- [ ] A_Allocator không bao giờ thấy label trước khi đưa ra quyết định trong WFO
- [ ] Inference pipeline xuất ra joint portfolio mỗi ngày
- [ ] `a_allocator_oos_audit.jsonl` tồn tại và có đủ dữ liệu 6 năm

---

## 7. Rủi Ro & Kế Hoạch Dự Phòng

| Rủi ro | Xác suất | Phương án |
|--------|---------|-----------|
| OOS audit chưa đủ 8 năm (champion gần đây) | Trung bình | Backfill bằng historical inference replay từ `FeatureEngineer` |
| Optuna tìm `threshold_pct` cực đoan (1 hoặc 30 số) | Thấp | Thêm soft penalty nếu < 2 hoặc > 25 số/ngày trong PnL objective |
| Cross-stream overfit | Trung bình | `reg_lambda=5-10` + `max_depth≤4` |
| Inference chậm hơn do joint portfolio | Thấp | Memoize daily portfolio, chỉ compute 1 lần/ngày |

---

*Ref: [epic-12-vanguard-architecture-plan.md](./epic-12-vanguard-architecture-plan.md) | [sprint40.5-retrain-allocator-plan.md](./sprint40.5-retrain-allocator-plan.md)*
*Code liên quan: `src/strategy/cross_stream_optimizer.py` | `src/strategy/a_allocator.py` | `src/strategy/trainers/base_stream_trainer.py`*
