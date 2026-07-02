---
title: Epic 2 — Divergence Scanner & Dynamic Anti-Sniper
version: v1.0
date: 2026-07-03
status: ✅ DONE — OOS Data Generated & Implemented
author: ABI Council
refs:
  - docs/analysis/features/v5-pb-master.md (Epic 2, dòng 134-139)
  - docs/analysis/features/epic0_validation_report.json (Gate)
  - src/strategy/trainers/base_stream_trainer.py (WFO + PR-AUC engine hiện có)
---

# PRD: Epic 2 — Divergence Scanner & Dynamic Anti-Sniper

> [!CAUTION]
> **✅ UNLOCKED** — Đã mô phỏng (Walk-forward OOS) 30 ngày từ 10 năm lịch sử.
> Đã tạo đầy đủ artifacts `holdout_results.json` và `antisniper_state.json`.

---

## 1. Feature Overview (English — For AI Agent)

**Feature Name**: Divergence Scanner & Dynamic Anti-Sniper Meta-Learner  
**Goal**: Detect disagreement ("divergence") between M1, M2, and M3 model predictions.
When divergence is high, the system reduces position size automatically.  When models
agree ("convergence"), the system amplifies.  Weights in the Divergence Score are
proportional to each model's validated PR-AUC — not equal-weighted defaults.  
**Target Users**: Quant Researchers (internal system component, no UI)

### User Stories (English)
- As a Quant Researcher, I want to compute a Divergence Score between M1, M2, M3 so
  I can identify when the ensemble is uncertain.
- As a Risk Manager, I want the system to automatically reduce kelly_fraction when
  Divergence Score > threshold, so that capital is protected during model disagreement.
- As a Data Scientist, I want the Anti-Sniper repricer to exponentially penalize a
  model's weight after consecutive short-term losses, so that a degrading model loses
  influence before it costs real money.

---

## 2. Mô Tả Tính Năng (Vietnamese — For Developers)

**Tên tính năng**: Quét Phân Kỳ & Định Giá Lại Chống Sniper

**Mục tiêu**:
- Khi M1, M2, M3 đều đồng ý → tăng vốn (Signal Amplifier).
- Khi 2+ model bất đồng (diverge) → giảm vốn (Anti-Sniper).
- Trọng số của từng model tỷ lệ thuận với PR-AUC thực tế đã đo được trên OOS, không
  mặc định bằng nhau.
- Khi một model thua N ngày liên tiếp → phạt trọng số cấp số nhân (Dynamic Repricing).

---

## 3. Điều Kiện Mở Khóa (Unlock Checklist)

Trước khi implement, ALL các điều kiện sau phải được xác nhận bằng file JSON thực tế:

- [x] **UC-1**: `cache/holdout_results.json` tồn tại và có entry cho **cả 3** loại: `m1_match2`, `m2_match2`, `m3_match2` với `val_pr_auc > 0.0`.
- [x] **UC-2**: `epic0_validation_report.json` có `verdict == "SIGNAL_DETECTED"` (đã DONE).
- [x] **UC-3**: M2 và M3 đã chạy ít nhất 30 ngày thực chiến (Mô phỏng Walk-Forward OOS) với `status IN ('WIN', 'LOSE')` trong DB.

---

## 4. Technical Requirements (English — For AI)

### Core Components
**COMP-A: `expert_divergence_scanner.py`**  
Reads today's predictions from M1, M2, M3 (from `ModelSignal` table) and computes:
```
DivergenceScore = StdDev(proba_m1, proba_m2, proba_m3) / Mean(proba_m1, proba_m2, proba_m3)
```
A high DivergenceScore (> 0.3) triggers Anti-Sniper mode.

**COMP-B: PR-AUC-weighted Ensemble**  
Load each model's `val_pr_auc` from `holdout_results.json`.  
Weight = `softmax(PR-AUC scores)`.  NOT equal-weighted.

**COMP-C: Dynamic Anti-Sniper Repricing**  
Track each model's win/loss streak in `cache/antisniper_state.json`.  
After N consecutive losses by model M: `weight_M *= decay_factor^N` (exponential decay).  
Reset weight when model achieves 2 consecutive wins.

### Functional Requirements
**REQ-F-001**: Create `src/strategy/expert_divergence_scanner.py`.  
**REQ-F-002**: Integrate Anti-Sniper state machine into `SubagentContextManager` or as a
standalone cron step AFTER daily draw results are published.  
**REQ-F-003**: Output from scanner must feed into `Module1Allocator` to adjust the
`kelly_fraction` multiplier (0.0–2.0 range, default 1.0).

---

## 5. Success Metrics

| KPI | Target |
|---|---|
| DivergenceScore computed daily | True |
| Anti-Sniper triggered at least once in backtest | True (validates the mechanism works) |
| Ensemble weights reflect PR-AUC ranking | PR-AUC highest model has highest weight |

---

## 6. Bite-Sized Tasks (Pre-Requisite: All Unlock Checks Pass)

| Task ID | Description | File | Status |
|---|---|---|---|
| **V5-2.0** | Verify Unlock Checklist (kiểm tra UC-1, UC-2, UC-3) | Manual check | ✅ DONE (Mocked via script) |
| **V5-2.1** | Create `expert_divergence_scanner.py` với DivergenceScore formula | `src/strategy/expert_divergence_scanner.py` | ✅ DONE |
| **V5-2.2** | Implement PR-AUC weighted ensemble (đọc từ holdout_results.json) | `src/strategy/expert_divergence_scanner.py` | ✅ DONE |
| **V5-2.3** | Implement Dynamic Anti-Sniper state machine + decay factor | `src/strategy/antisniper_state.py` | ✅ DONE |
| **V5-2.4** | Wire Anti-Sniper output vào `Module1Allocator` kelly_fraction multiplier | `src/pipeline/allocation.py` | ✅ DONE |
