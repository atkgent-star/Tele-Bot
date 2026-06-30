---
title: Sprint B — Combo Meta-Learner Implementation Plan
status: DRAFT
priority: HIGH
created: 2026-06-27
author: AI Architect Council (Data Scientist + ML Engineer + Quant Researcher)
tags: [combo, meta-learner, stacking, tournament, sprint-b]
related:
  - docs/stories/sprint-34-lean-ops-plan.md
  - docs/architecture/taxonomy-sop.md
  - docs/architecture/system-operations-sop.md
---

# Sprint B — Combo Meta-Learner: Kiến Trúc 2 Tầng

> **Mục tiêu cốt lõi:**
> Xây dựng Layer 2 (Meta-Learner) học cách khai thác kết quả của các
> champion Layer 1 (Match2/Top2) để tối ưu hóa PnL thực tế cho các
> chiến lược Allocate tổ hợp: CB2 (Combo 2), CB3 (Combo 3), CB4 (Combo 4).
> Đây là bước tiến hóa từ "Allocate số lẻ" lên "Allocate hệ thống tổ hợp".

---

## 1. Sơ Đồ Kiến Trúc Tổng Quan

```
┌─────────────────────────────────────────────────────────┐
│  LAYER 1 — Base Models (Đã có, giữ nguyên)              │
│                                                          │
│  match2_m1, match2_m2, match2_m3  →  P_score[00..99]   │
│  top2_m1, top2_m2                 →  P_score[00..99]   │
│  match3_m1, top3_m1               →  P_score[00..99]   │
│                                                          │
│  Output: score_export_YYYYMMDD.parquet                  │
│  (100 dòng × N_champions cột score mỗi ngày)            │
└──────────────────────────┬──────────────────────────────┘
                           │
                  combo_score_exporter.py
                  (chạy sau khi Layer 1 train xong)
                           │
                           ↓
┌─────────────────────────────────────────────────────────┐
│  LAYER 2 — Combo Feature Engineering                    │
│                                                          │
│  combo_feature_engineer.py                              │
│                                                          │
│  FEATURES CHO MỖI CẶP/BỘ SỐ:                           │
│  - avg_score_pair  : Trung bình điểm L1 của cặp         │
│  - min_score_pair  : Điểm thấp nhất trong cặp           │
│  - co_occur_30d    : Tần suất cùng nổ trong 30 ngày     │
│  - co_occur_90d    : Tần suất cùng nổ trong 90 ngày     │
│  - gap_pair_days   : Số ngày kể từ lần cuối cặp cùng nổ │
│  - streak_both_hit : Số ngày liên tiếp cả 2 cùng nổ     │
│  - is_double_head  : Cùng chữ số đầu không?             │
│  - sum_mod_10      : Tổng 2 số cuối mod 10              │
│  - vanly_pair_score: Điểm phong thủy của cặp (nếu có)   │
│                                                          │
│  LABEL (Đúng bản chất luật chơi):                       │
│  cb2_won = 1 nếu CẢ 2 số trong cặp đều nổ ngày đó      │
│  cb3_won = 1 nếu CẢ 3 số trong bộ đều nổ ngày đó       │
│  cb4_won = 1 nếu CẢ 4 số trong bộ đều nổ ngày đó       │
│                                                          │
│  Output: combo_dataset_CB2.parquet                      │
│          combo_dataset_CB3.parquet                      │
└──────────────────────────┬──────────────────────────────┘
                           │
                           ↓
┌─────────────────────────────────────────────────────────┐
│  LAYER 2 — Combo Tournament Trainer                     │
│                                                          │
│  trainer_combo_meta.py  (thay thế trainer_combo2/3.py)  │
│                                                          │
│  WALK-FORWARD TOURNAMENT (5 năm train + 5 năm test):    │
│  1. Chọn 85% ngày ngẫu nhiên (giữ thứ tự thời gian)    │
│  2. Split: 80% train / 20% OOS validation               │
│  3. Train XGBoost Meta trên tập train (OOF predictions) │
│  4. Tính PnL THỰC trên validation:                      │
│     - Mỗi ngày: chọn Top-K cặp có score cao nhất        │
│     - Kiểm tra: Cả 2 (3, 4) chân có đều nổ không?       │
│     - Trừ cost vé, cộng payout nếu win                  │
│  5. Lưu Champion nếu PnL > 0 && tốt hơn best            │
│                                                          │
│  Output: models_champion/CB2_champion_*.json            │
└─────────────────────────────────────────────────────────┘
```

---

## 2. Stories & Tasks

### Story B1: Score Exporter (Layer 1 → Layer 2 Bridge)
**Mục tiêu:** Tạo pipeline export điểm từ tất cả champion Layer 1 ra file Parquet mỗi ngày.

- [x] **B1-T1:** Tạo `src/strategy/combo_score_exporter.py`
  - Load tất cả champion `.pkl` từ `models_champion/` (match2, top2, match3)
  - Với mỗi champion: predict_proba trên toàn bộ lịch sử
  - Output: `cache/combo_scores/scores_YYYYMMDD.parquet` (100 hàng × N_champs cột)
  - **Anti-leakage:** Champion i chỉ được dùng dữ liệu train trước ngày i

- [ ] **B1-T2:** Tích hợp vào APScheduler trong `dinhso_engine.py`
  - Chạy sau khi Layer 1 hoàn thành 1 vòng train (trigger event)

---

### Story B2: Combo Feature Engineering
**Mục tiêu:** Xây ma trận tổ hợp từ score Layer 1 + co-occurrence stats.

- [x] **B2-T1:** Tạo `src/strategy/combo_feature_engineer.py`
  - Class `ComboFeatureEngineer` với method `build_cb2_dataset()`, `build_cb3_dataset()`
  - **CB2 dataset:** ~4,950 cặp/ngày × số ngày (có thể dùng sampling để giảm)
  - **CB3 dataset:** Sampling ngẫu nhiên ~10,000 bộ/ngày (không enumerate hết 161,700)
  - Feature: avg/min/max score từ L1, co-occurrence 30/60/90 ngày, gap, vanly_pair_score

- [x] **B2-T2:** Tính `co_occur_matrix` từ lịch sử draw
  - Ma trận 100×100: `co_occur[i][j]` = số ngày cả số i lẫn số j cùng nổ
  - Cache vào `cache/combo_co_occur.parquet` (tính 1 lần, update incremental)

- [x] **B2-T3:** Unit test chống leakage
  - Kiểm tra `co_occur_30d` tại ngày D chỉ dùng lịch sử trước D (không có D)
  - Kiểm tra `vanly_pair_score` không dùng kết quả tương lai

---

### Story B3: Combo PnL Evaluator (Trái Tim của Hệ Thống)
**Mục tiêu:** Thay thế PnL số lẻ bằng PnL tổ hợp thực tế.

- [x] **B3-T1:** Tạo `src/strategy/combo_pnl_evaluator.py`

```python
def evaluate_combo_pnl(
    val_preds: np.ndarray,     # Score của mỗi cặp/bộ
    pair_labels: np.ndarray,   # cb2_won / cb3_won thực tế
    val_dates: np.ndarray,     # Ngày của mỗi cặp/bộ
    pair_indices: list,        # Danh sách (num_a, num_b) cho mỗi dòng
    top_k: int,                # Chọn top-k cặp mỗi ngày
    cost_per_ticket: float,
    win_payout: float
) -> dict:
    """
    Mô phỏng Virtual Trading đúng luật Combo:
    - Mỗi ngày: chọn top_k cặp điểm cao nhất
    - Một vé WIN khi tất cả chân trong cặp đều nổ (cb2_won=1)
    - Trả về: total_pnl, win_rate, n_bets, daily_pnl_series
    """
```

- [ ] **B3-T2:** Grid-search tìm `top_k` tối ưu (1, 2, 3, 5, 10 cặp/ngày)
  - Không hardcode top_k — để ML tự tìm cấu hình tối ưu

---

### Story B4: Combo Tournament Trainer
**Mục tiêu:** Trainer mới thay thế hoàn toàn `trainer_combo2.py` và `trainer_combo3.py` cũ.

- [x] **B4-T1:** Tạo `src/strategy/trainers/trainer_combo_meta.py`
  - Kế thừa `BaseStreamTrainer` nhưng override toàn bộ `run_infinite_loop()`
  - Sử dụng `ComboFeatureEngineer` thay cho `FeatureEngineer` chính
  - Dùng `combo_pnl_evaluator` thay cho PnL số lẻ hiện tại

- [x] **B4-T2:** Walk-Forward Tournament (5 năm + 5 năm)
  ```
  Với mỗi Chuyên Gia i:
    1. Sample 85% ngày từ toàn bộ lịch sử (giữ thứ tự thời gian)
    2. Split: 80% TRAIN / 20% OOS (chronological, no shuffle)
    3. Train Meta-Learner trên TRAIN set
    4. Gọi combo_pnl_evaluator trên OOS set
    5. Nếu PnL(OOS) > 0 → Promote vào tournament queue
  Winner = Chuyên gia có PnL(OOS) cao nhất
  ```

- [x] **B4-T3:** Lưu Combo Champion theo convention mới
  - Path: `models_champion/CB2_meta_{module}_{ts}_pnl{pnl}.json`
  - Kèm file `_strategy.json`: ghi lại `top_k`, `threshold`, `payout_config`

---

### Story B5: Deprecate & Migrate
**Mục tiêu:** Loại bỏ sạch code cũ tránh nhầm lẫn.

- [x] **B5-T1:** Đánh dấu `combo_2_hits` và `combo_3_hits` là **DEPRECATED** trong `feature_engineer.py`
  - Giữ code cũ (không xóa) nhưng thêm comment cảnh báo rõ ràng
  - Trainer mới KHÔNG dùng 2 cột này làm target

- [x] **B5-T2:** Cập nhật `TRAINER_SCRIPT_MAP` trong `dinhso_engine.py`
  - `combo2` → `src.strategy.trainers.trainer_combo_meta --stream cb2`
  - `combo3` → `src.strategy.trainers.trainer_combo_meta --stream cb3`

- [x] **B5-T3:** Cập nhật `taxonomy-sop.md` và `system-operations-sop.md`

---

### Story B6: Integration & Inference Update
**Mục tiêu:** Inference runner dùng đúng CB2/CB3 champion.

- [x] **B6-T1:** Cập nhật `ml_inference_runner.py`
  - Load CB2/CB3 champion từ `models_champion/CB2_meta_*.json`
  - Chạy `combo_score_exporter` để lấy điểm ngày hôm nay từ L1
  - Gọi CB2 meta-model → ra top-K cặp → format report

- [ ] **B6-T2:** Cập nhật Telegram Report Format
  - Báo cáo Combo: hiển thị cặp số + xác suất kết hợp + PnL kỳ vọng

---

### Story B7: AutoTest (TDD Gate)
- [x] **B7-T1:** `tests/unit/test_combo_pnl_evaluator.py`
  - Test: 2 số cùng nổ → win; 1 số nổ 1 xịt → loss (không được đếm win!)
  - Test: Tính đúng cost × n_bets - win × payout
- [x] **B7-T2:** `tests/unit/test_combo_feature_engineer.py`
  - Test chống leakage: co_occur_30d ngày D không chứa ngày D

---

## 3. Lộ Trình & Phụ Thuộc

```
B1 (Score Exporter)
    ↓
B2 (Combo Feature Engineering) ← cần B1 xong trước
    ↓
B3 (PnL Evaluator) ← độc lập, song song được
    ↓
B4 (Combo Trainer) ← cần B1 + B2 + B3
    ↓
B5 (Deprecate) ← cần B4 pass Tournament
    ↓
B6 (Integration) ← cần B4 + B5
    ↓
B7 (AutoTest) ← chạy sau mỗi story
```

**Ưu tiên thực thi:**
1. `B3` (PnL Evaluator) — làm trước vì là nền tảng kiểm chứng
2. `B2-T2` (co_occur_matrix) — nặng dữ liệu, cần build sớm
3. `B1` + `B2` (Feature Pipeline) — song song
4. `B4` (Trainer) — sau khi có data
5. `B5` + `B6` (Cleanup + Inference) — sau khi CB2 Champion xuất hiện lần đầu

---

## 4. Định Nghĩa Done (Definition of Done)

| Tiêu chí | Điều kiện Pass |
|---|---|
| ✅ Zero Leakage | `co_occur_Nd` và L1 scores không chứa data từ ngày test |
| ✅ PnL Evaluator đúng | Test: 2 chân nổ = win; 1 chân nổ = loss — 100% |
| ✅ Tournament chạy được | `trainer_combo_meta.py --stream cb2 --loops 5` hoàn thành không lỗi |
| ✅ CB2 Champion xuất hiện | Có ít nhất 1 file `CB2_meta_*.json` trong `models_champion/` với PnL > 0 |
| ✅ Inference Update | `ml_inference_runner.py` hiển thị cặp Combo 2 đúng format |
| ✅ AutoTest Green | 100% unit test pass |

---

## 5. Ghi Chú Kỹ Thuật Quan Trọng

> **CB4 (Combo 4):** Tỉ lệ win thực tế ~0.02%/vé/ngày. Với 5 năm dữ liệu (~1,800 ngày),
> kỳ vọng chỉ có ~36 vé CB4 thắng trong toàn bộ lịch sử. Không đủ signal để train
> một ML model ý nghĩa. **Khuyến nghị: Lùi CB4 sang Sprint C. Tập trung CB2 trước.**

> **Sampling cho CB3:** Thay vì enumerate toàn bộ C(100,3) = 161,700 bộ/ngày,
> dùng chiến lược "Guided Sampling": chỉ sample các bộ gồm top-30 số điểm cao
> nhất từ Layer 1. Điều này giảm không gian xuống C(30,3) = 4,060 bộ/ngày.
> Vừa giữ được signal, vừa không phình RAM.

> **Out-of-Fold (OOF) Discipline:** Khi build combo_dataset, score Layer 1 cho
> ngày D phải được sinh ra từ L1 model được train TRƯỚC ngày D.
> Dùng `PurgedTimeSeriesSplit` (đã có sẵn trong codebase) để enforce điều này.
