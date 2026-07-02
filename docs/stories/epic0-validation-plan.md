---
title: Epic 0 v2 — Predictability Validation (Conditional Dependency Testing)
date: 2026-07-02
status: Ready to Implement (BLOCKING — chạy trước Epic 3, 4)
references:
  - ../analysis/features/v5-pb-master.md
---

# PRD: Epic 0 v2 — Predictability Validation Gate

## 1. Feature Overview (English)
**Goal**: Determine statistically whether the lottery data contains learnable conditional patterns that an ML model can exploit. Upgrade from marginal Chi-squared tests (Epic 0 v1) to conditional dependency testing using Mutual Information and Permutation Tests.

**Decision Output**: A single JSON verdict (`SIGNAL_DETECTED` / `INCONCLUSIVE` / `NO_SIGNAL`) that unlocks or keeps locked Epics 3, 4, 9.

---

## 2. Mô Tả (Vietnamese)
Chạy 2 bài kiểm định thống kê mạnh hơn để trả lời câu hỏi: **"ML có thể tìm ra quy luật có điều kiện trong dữ liệu định số không?"**

---

## 3. Technical Requirements

**REQ-F-001**: Hệ thống SHALL chạy `epic0_mi_screening.py` trên feature matrix hiện có mà không cần train model.
**REQ-F-002**: Hệ thống SHALL chạy `epic0_permutation_test.py` với `n_permutations=200`, tính `p_value` chuẩn xác.
**REQ-F-003**: Kết quả phải được ghi vào `epic0_validation_report.json` với schema cố định.
**REQ-F-004**: Schema JSON phải chứa `overall_verdict`, `epics_unlocked`, `epics_paused` để Mục 7 của PB Master có thể đọc trực tiếp.

---

## 4. User Stories

### EP0-001: Mutual Information Screening

**Story:** As a Data Scientist, I want to screen features for conditional signal using Mutual Information, so that I have a fast first-pass indicator before running expensive permutation tests.

**Acceptance Criteria:**
- [ ] AC1: Script `src/scripts/epic0_mi_screening.py` tồn tại và chạy được với `python src/scripts/epic0_mi_screening.py`.
- [ ] AC2: Output là DataFrame `[feature, mi_score, noise_floor_p95, above_noise_floor]`.
- [ ] AC3: `noise_floor_p95` được tính bằng 100 lần shuffle target — không được hardcode.
- [ ] AC4: Kết quả được log ra console và lưu vào `docs/analysis/features/epic0_mi_results.csv`.

**Estimation:** S (1 ngày)

---

### EP0-002: Permutation Test (Quyết Định)

**Story:** As a Quant Engineer, I want a statistically rigorous permutation test that determines whether the ML model learns real patterns or noise, so that we have an evidence-based gate before building complex algorithms.

**Acceptance Criteria:**
- [ ] AC1: Script `src/scripts/epic0_permutation_test.py` tồn tại và chạy được.
- [ ] AC2: Sử dụng `TimeSeriesSplit` (không shuffle random) để tránh data leakage.
- [ ] AC3: `p_value` tính chính xác = `(shuffled_scores >= real_score).mean()`.
- [ ] AC4: Verdict logic: `p < 0.05 → SIGNAL_DETECTED`, `0.05-0.15 → INCONCLUSIVE`, `>= 0.15 → NO_SIGNAL`.
- [ ] AC5: Chạy cho ít nhất 2 streams: `match2` và `top2`.

**Estimation:** M (2-3 ngày — chủ yếu thời gian chạy tính toán)

---

### EP0-003: Ghi Kết Quả JSON & Cập Nhật Roadmap

**Story:** As a Product Manager, I want the test results to be written to a standardized JSON file, so that Epic statuses can be updated automatically without human re-interpretation.

**Acceptance Criteria:**
- [ ] AC1: File `epic0_validation_report.json` được tạo tại `docs/analysis/features/`.
- [ ] AC2: Schema: `{"run_at": ..., "streams_tested": [...], "results": {...}, "overall_verdict": ..., "epics_unlocked": [...], "epics_paused": [...]}`.
- [ ] AC3: Sau khi có JSON, cập nhật Bảng Roadmap trong `v5-pb-master.md` (Mục 7) — dựa trực tiếp vào JSON.

**Estimation:** S (0.5 ngày)

---

## 5. Task Tracker

| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| EP0-001 | Viết `epic0_mi_screening.py` | `src/scripts/epic0_mi_screening.py` | `python src/scripts/epic0_mi_screening.py` | ✅ Done |
| EP0-002 | Viết `epic0_permutation_test.py` | `src/scripts/epic0_permutation_test.py` | `python src/scripts/epic0_permutation_test.py` | ✅ Done |
| EP0-003 | Ghi `epic0_validation_report.json` + Cập nhật Roadmap | `docs/analysis/features/epic0_validation_report.json` | Manual verify | ✅ Done |

---

## 6. Next Steps
Sau khi Epic 0 v2 DONE: Đọc `overall_verdict` từ JSON và cập nhật bảng trạng thái Roadmap trong `v5-pb-master.md`.
