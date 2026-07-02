---
title: Epic 7 — Feature Intelligence & Anomaly Sentinel
date: 2026-07-02
status: UNLOCKED (phần Interaction Features + Anomaly Sentinel)
references:
  - ../analysis/features/v5-pb-master.md
---

# PRD: Epic 7 — Feature Intelligence & Sentinel

## 1. Feature Overview (English)
**Goal**: Enrich the feature matrix with new interaction features, and protect the entire system from silent data corruption (regime breaks) caused by lottery rule changes.

**Note**: Adaptive Lookback Window (phụ thuộc CMA-ES) được làm sau khi Epic 4 UNLOCKED.

---

## 2. User Stories

### EP7-001: Interaction Features (MI-Filtered)

**Story:** As a Data Scientist, I want to generate interaction feature pairs (e.g., `gan × freq_7`, `bazi_energy × tail_group`), so that the model has access to conditional patterns that single features miss.

**Acceptance Criteria:**
- [ ] AC1: Script `src/features/interaction_features.py` generate tổ hợp 2 feature từ danh sách candidate.
- [ ] AC2: Chỉ giữ lại tổ hợp có Mutual Information > 0.05 (dùng kết quả từ Epic 0 MI Screening).
- [ ] AC3: Các feature mới được append vào feature matrix trước khi truyền vào `FetchDataNode`.
- [ ] AC4: Số lượng feature không tăng quá 2× so với baseline (chống bùng nổ chiều dữ liệu).
- [ ] AC5: Unit test xác nhận output shape và không có NaN.

**File liên quan:** `src/features/interaction_features.py` (mới)
**Estimation:** M (3 ngày)
**Dependency:** Kết quả MI từ EP0-001 (có thể chạy song song nếu dùng MI threshold tạm thời 0.05)

---

### EP7-002: Anomaly Detection Sentinel

**Story:** As a System Operator, I want an automated sentinel that detects when the lottery data format or distribution changes abnormally, so that the system stops learning from corrupted/shifted data before it propagates to champion models.

**Acceptance Criteria:**
- [ ] AC1: `AnomalySentinel` chạy sau mỗi lần `FetchDataNode` hoàn tất — kiểm tra feature matrix distribution.
- [ ] AC2: Phát hiện ít nhất 3 loại bất thường: (a) số lượng cột feature thay đổi đột ngột, (b) tỷ lệ NaN > 20%, (c) phân phối giá trị lệch > 3σ so với rolling baseline.
- [ ] AC3: Nếu phát hiện bất thường → ghi cờ `anomaly_detected=True` vào `InferenceState` và gửi Telegram alert.
- [ ] AC4: Khi có `anomaly_detected=True`, pipeline KHÔNG chạy InferenceNode — bẻ sang AlertNode để bảo vệ champion model.
- [ ] AC5: Integration test dùng dữ liệu giả gây bất thường → xác nhận Sentinel bắt được.

**File liên quan:** `src/pipeline/anomaly_sentinel.py` (mới), `src/pipeline/v5_nodes.py` (thêm check)
**Estimation:** M (3-4 ngày)

---

## 3. Task Tracker

| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| EP7-001 | Interaction Features với MI filter | `src/features/interaction_features.py` | `pytest tests/test_interaction_features.py` | ✅ DONE |
| EP7-002 | Anomaly Detection Sentinel | `src/pipeline/anomaly_sentinel.py` | `pytest tests/test_anomaly_sentinel.py` | ✅ DONE |
| EP7-003 | Tích hợp Sentinel vào V5 Graph (sau ValidateDataNode) | `src/pipeline/v5_nodes.py` | `pytest tests/test_v5_nodes.py` | ✅ DONE |

---

## 4. Deferred (Chờ Epic 4)
- **Adaptive Lookback Window:** Đưa `lookback_window_30`/`lookback_window_7` vào Gene của CMA-ES Gym — làm sau khi Epic 4 UNLOCKED.
