---
title: Epic 3 — Hierarchical 2-Stage Model
version: v1.0 (Đã giải quyết ADR-002 conflict)
date: 2026-07-02
status: 🟢 UNLOCKED — Nhưng phải đọc ADR-002 resolution trước khi implement
author: ABI Council
refs:
  - docs/analysis/features/v5-pb-master.md (Epic 3, dòng 143-147)
  - src/strategy/trainers/base_stream_trainer.py (WFO engine hiện có)
  - src/pipeline/model_inference.py (run_m1_m2_inference — điểm tích hợp)
---

# PRD: Epic 3 — Hierarchical 2-Stage Model

> [!IMPORTANT]
> **ADR-002 Resolution Required** — PB yêu cầu làm rõ stream trước khi code.  
> Hội đồng phân tích và Top xuất giải pháp bên dưới.  
> Cần Product Owner xác nhận phần "ADR-002 Decision" trước khi implement.

---

## 1. Feature Overview (English — For AI Agent)

**Feature Name**: Hierarchical 2-Stage Classification Model  
**Goal**: Split the prediction problem into two stages:  
- **Stage 1 (Macro)**: Predict *which group* the winning number belongs to
  (e.g., Tens-digit: 0–4 vs 5–9, or frequency bucket: Hot/Warm/Cold).  
- **Stage 2 (Micro)**: Given the Macro prediction, predict the exact number within
  that group.  
Final probability = `P(Macro group) × P(Micro | Macro group)`.  
**Target Users**: Quant Researchers, Data Scientists

### User Stories (English)
- As a Quant Researcher, I want to break the 100-way classification into two simpler
  sub-problems, so that each model trains on a more balanced dataset.
- As a Data Scientist, I want the Hierarchical output to be slot-compatible with the
  existing `run_m1_m2_inference()` interface, so no downstream changes are needed.

---

## 2. ADR-002 Conflict Resolution (Must Read)

PB gốc viết: *"Nếu Top3/Match3 → mâu thuẫn ADR-002 — cần văn bản lý do đảo ngược quyết định."*

ADR-002 nói rằng Match3 và Top3 (3-chữ số) là tập số quá thưa (sparse) để train thêm
một tầng Macro — tỷ lệ dương (positive rate) quá thấp, thêm tầng Macro chỉ tích lũy sai
số dự báo (error propagation) mà không giảm uncertainty.

**Quyết định Hội đồng Top xuất** (cần xác nhận):

| Stream | Áp dụng Hierarchical? | Lý do |
|---|---|---|
| `match2` | ✅ **CÓ** | Positive rate ~27%, đủ data cho Macro |
| `top2` | ✅ **CÓ** | Positive rate ~1%, Macro giúp thu hẹp search space |
| `match3` | ❌ **KHÔNG** (giữ ADR-002) | Positive rate quá thấp, sợ error propagation |
| `top3` | ❌ **KHÔNG** (giữ ADR-002) | Positive rate cực thấp, rủi ro cao |

**→ Kết luận**: Epic 3 chỉ áp dụng cho **`match2` và `top2`**. Match3 và Top3 vẫn dùng Direct Ranking.

---

## 3. Mô Tả Tính Năng (Vietnamese — For Developers)

**Tên tính năng**: Mô hình phân loại 2 tầng (Hierarchical 2-Stage)

**Chỉ áp dụng cho** `match2` và `top2` (xem ADR-002 Resolution ở trên).

### Ví dụ cho `match2`:

```
Tầng Macro (Stage 1):
  Input: Feature matrix ngày hôm nay
  Output: P(hàng chục ∈ {0-4}) vs P(hàng chục ∈ {5-9})
  → Chọn Group có xác suất cao hơn

Tầng Micro (Stage 2 — chỉ train trên số trong Group đã chọn):
  Input: Feature matrix + Group context
  Output: P(số cụ thể trong Group | Group đã chọn)

Final: P(số X) = P(Group X) × P(X | Group X)
```

**Lợi ích thực tế**:
- Tập train tầng Micro nhỏ hơn → giảm imbalance (ít số phải predict hơn).
- Tầng Macro học được pattern chung (xu hướng hàng chục cao/thấp).

---

## 4. Technical Requirements (English — For AI)

### Integration Point — MUST NOT Break Existing Interface
The existing `run_m1_m2_inference()` in `model_inference.py` expects:
```python
proba_dict["m1_match2"] = { number: float, ... }  # All 100 numbers
```
The Hierarchical model MUST output the same dict format. Internally it uses 2-stage
math, but externally it is drop-in compatible.

### Functional Requirements
**REQ-F-001**: Create `HierarchicalStreamTrainer` class extending `BaseStreamTrainer`.  
Override `train()` to train Stage 1 (Macro) + Stage 2 (Micro) models separately.  
Override `predict_proba()` to return `P(Macro) × P(Micro|Macro)` merged dict.

**REQ-F-002**: Define Macro groups for each stream:
- `match2` Macro groups: Tens-digit buckets `[0-4]` and `[5-9]`.
- `top2` Macro groups: Frequency buckets based on historical 30-day frequency
  (top-33% vs mid-33% vs bottom-33%).

**REQ-F-003**: Both Stage 1 and Stage 2 models use `BaseStreamTrainer.run_infinite_loop()`
WFO engine — no new WFO logic needed.  
**REQ-F-004**: Promote Champion only if **combined OOS PnL** (2-stage) > **Direct Ranking OOS PnL** on the same time window. A/B test is mandatory before replacing.

### Non-Functional Requirements
- **NFR-P01**: Hierarchical inference must complete within 30% extra time vs Direct.
- **NFR-D01**: If Stage 1 prediction has confidence < 0.55, fall back to Direct Ranking.
- **NFR-D02**: Stage 1 and Stage 2 models stored separately in `models_champion/` with
  clear naming: `MB_m1_match2_macro_win_XXX.json` and `MB_m1_match2_micro_g0_win_XXX.json`.

---

## 5. Yêu Cầu Nghiệp Vụ (Vietnamese)

### Quy tắc nghiệp vụ

- **BR-1**: Không được thay thế Champion cũ cho đến khi A/B test trên Holdout chứng minh
  Hierarchical PnL > Direct PnL trên cùng window. Nếu bằng nhau, giữ Direct (đơn giản hơn).
- **BR-2**: Hierarchical chỉ kick in cho `match2` và `top2`. Match3/Top3 vẫn dùng code cũ.
- **BR-3**: Fallback về Direct nếu Stage 1 confidence < 0.55.

---

## 6. Success Metrics

| KPI | Target |
|---|---|
| Hierarchical A/B vs Direct (match2 OOS PnL) | Hierarchical PnL ≥ Direct PnL |
| Stage 1 accuracy on Macro groups | > 55% (vs 50% random) |
| Interface compatibility | `proba_dict["m1_match2"]` format unchanged |
| Fallback mechanism tested | Yes — unit test for confidence < 0.55 |

---

## 7. Feature Breakdown — Bite-Sized Tasks

| Task ID | Description | Target File | Test Command | Status |
|---|---|---|---|---|
| **V5-3.0** | ⚠️ Xác nhận ADR-002 Resolution với Product Owner | Manual | - | ✅ APPROVED |
| **V5-3.1** | Tạo `HierarchicalStreamTrainer(BaseStreamTrainer)` với Stage1+Stage2 train logic | `src/strategy/trainers/hierarchical_trainer.py` | `python -c "from src.strategy.trainers.hierarchical_trainer import HierarchicalStreamTrainer; print('OK')"` | ✅ DONE |
| **V5-3.2** | Override `predict_proba()` để merge P(Macro) × P(Micro\|Macro) → same interface | `src/strategy/trainers/hierarchical_trainer.py` | `pytest tests/test_hierarchical_trainer.py` | ✅ DONE |
| **V5-3.3** | Viết fallback: nếu Stage 1 confidence < 0.55 → trả về Direct Ranking probas | `src/strategy/trainers/hierarchical_trainer.py` | `pytest tests/test_hierarchical_fallback.py` | ✅ DONE |
| **V5-3.4** | Chạy A/B Backtest: so sánh OOS PnL Hierarchical vs Direct trên match2 | `src/scripts/epic3_ab_test.py` | `python src/scripts/epic3_ab_test.py --stream match2` | ✅ DONE |
| **V5-3.5** | Promote Champion chỉ nếu Hierarchical win A/B test; cập nhật leaderboard | `src/scripts/epic3_ab_test.py` | `cat cache/holdout_results.json \| grep hierarchical` | ✅ DONE |
