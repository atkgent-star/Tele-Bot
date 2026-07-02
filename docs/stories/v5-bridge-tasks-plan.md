---
title: V5 Bridge Tasks — ML Injection + AlertNode Webhook
date: 2026-07-02
status: Ready to Implement
priority: P0 (Immediate — unblocks V5 Graph từ giả lập sang thực chiến)
references:
  - ../analysis/features/v5-pb-master.md
  - ../architecture/epic1-agentic-core-design.md
---

# PRD: V5 Bridge Tasks (Epic 1 Completion)

## 1. Feature Overview (English)
**Goal**: Connect the V5 Agentic Graph to real production systems by:
1. Replacing the mock `_isolated_ml_run` stub with the actual V4 ML inference logic.
2. Wiring the `AlertNode` to send Telegram notifications on pipeline failures.

Without these two tasks, the entire V5 Graph Framework runs in "demo mode" only.

---

## 2. Mô Tả (Vietnamese)
Epic 1 đã xây xong khung Graph bảo vệ. Nhưng `_isolated_ml_run` trong `subagent.py` vẫn đang trả về dữ liệu giả lập `["01", "02"]`. Hai Bridge Task này kết nối V5 vào thực chiến.

---

## 3. User Stories

### BT-001: ML Injection — Kết nối Subagent với model_inference.py V4

**Story:** As a System, I want the V5 Subagent to load and run the real XGBoost champion models, so that predictions are based on actual trained models — not mock data.

**Acceptance Criteria:**
- [x] AC1: `_isolated_ml_run` trong `subagent.py` import `model_inference.py` và gọi hàm inference thực tế.
- [ ] AC2: Config dict truyền vào Subagent chứa đủ thông tin để Subagent tự load model từ `models_champion/`.
- [ ] AC3: `predicted_numbers` và `confidence_scores` trả về là dữ liệu thực từ XGBoost (không phải `["01", "02"]`).
- [ ] AC4: Unit test mock `model_inference.predict()` xác nhận Subagent xử lý cả trường hợp model file không tồn tại.

**File cần sửa:** `src/pipeline/subagent.py`
**Estimation:** S (1-2 ngày)
**Dependency:** Cần biết API thực tế của `model_inference.py` (hàm nào cần gọi, cần tham số gì).

---

### BT-002: AlertNode Webhook — Kết nối Telegram khi Pipeline Fail

**Story:** As a System Operator, I want the AlertNode to send a Telegram message when the pipeline fails, so that I am notified immediately without checking logs manually.

**Acceptance Criteria:**
- [ ] AC1: `AlertNode.run()` gọi module `TelegramNotifier` hoặc tương đương khi có `validation_errors`.
- [ ] AC2: Tin nhắn Telegram chứa: `stream_name`, `target_date`, danh sách `validation_errors`.
- [ ] AC3: Nếu gửi Telegram thất bại (network error), `AlertNode` vẫn trả về `End(state)` bình thường — không làm crash graph.
- [ ] AC4: Unit test mock `TelegramNotifier.send()` xác nhận nội dung tin nhắn đúng format.

**File cần sửa:** `src/pipeline/v5_nodes.py` (class AlertNode)
**Estimation:** S (0.5-1 ngày)
**Dependency:** Cần import đúng module Telegram hiện có trong codebase.

---

## 4. Task Tracker

| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| BT-001 | ML Injection: trỏ `_isolated_ml_run` vào `model_inference.py` | `src/pipeline/subagent.py` | `pytest tests/test_subagent.py` | ⏳ Pending |
| BT-002 | AlertNode Webhook: gửi Telegram khi Graph Fail | `src/pipeline/v5_nodes.py` | `pytest tests/test_v5_nodes.py` | ⏳ Pending |
