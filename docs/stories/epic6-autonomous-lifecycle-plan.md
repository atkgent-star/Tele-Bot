---
title: Epic 6 — Autonomous Lifecycle & Data Contracts
date: 2026-07-02
status: UNLOCKED — Ready to Implement
references:
  - ../analysis/features/v5-pb-master.md
---

# PRD: Epic 6 — Autonomous Lifecycle

## 1. Feature Overview (English)
**Goal**: Make the Dinh So pipeline self-sustaining by:
1. Auto-triggering model retraining when a champion underperforms.
2. Enforcing Pydantic data contracts at the DB write boundary.
3. Implementing Fail-Fast Polling in SubagentContextManager.

---

## 2. User Stories

### EP6-001: Auto-Retrain Trigger

**Story:** As a System, I want to automatically trigger retraining of an underperforming model, so that champion rotation happens without manual intervention.

**Acceptance Criteria:**
- [ ] AC1: Khi một stream bị Anti-Sniper cắt vốn > 7 ngày liên tiếp → ghi cờ `retrain_needed=True` vào trạng thái stream.
- [ ] AC2: Scheduler phát hiện cờ này và kích hoạt job train background (tương thích với "Silent Train All Day" — không tạo 2 trainer song song).
- [ ] AC3: Model mới train xong vào Shadow Mode 3 ngày trước khi thế chỗ Champion.
- [ ] AC4: Toàn bộ sự kiện Auto-Retrain được log vào `_oos_audit.jsonl`.

**File liên quan:** `src/pipeline/lifecycle_manager.py` (mới)
**Estimation:** L (5-7 ngày)

---

### EP6-002: Pydantic Data Contracts tại DB Write

**Story:** As a Data Engineer, I want all data written to the database to pass a Pydantic schema validation gate, so that corrupt or malformed data never enters the system.

**Acceptance Criteria:**
- [ ] AC1: Mọi write vào DB phải qua `DataContractValidator` — một wrapper Pydantic kiểm tra schema trước khi commit.
- [ ] AC2: Nếu data không hợp lệ (thiếu giải, sai định dạng) → Drop record + gửi cảnh báo Telegram (không crash).
- [ ] AC3: Validate `epic0_mi_screening.py` và `epic0_permutation_test.py` output trước khi ghi `epic0_validation_report.json`.
- [ ] AC4: Unit test kiểm tra cả path hợp lệ và path lỗi.

**File liên quan:** `src/data/contracts.py` (mới)
**Estimation:** M (3-4 ngày)

---

### EP6-003: Fail-Fast Polling trong SubagentContextManager

**Story:** As a System Operator, I want the SubagentContextManager to detect a crashed subprocess immediately, so that the pipeline doesn't wait 300 seconds when the child process segfaults.

**Acceptance Criteria:**
- [ ] AC1: Thay `q.get(timeout=300)` bằng polling loop: `while p.is_alive(): q.get(timeout=1)`.
- [ ] AC2: Nếu `p.is_alive()` trả về `False` mà Queue rỗng → raise `RuntimeError("Subagent crashed")`.
- [ ] AC3: Thời gian phát hiện crash ≤ 2 giây (thay vì 300 giây).
- [ ] AC4: Test giả lập crash bằng cách kill child process từ trong hàm → xác nhận parent bắt được lỗi trong < 2s.

**File liên quan:** `src/pipeline/subagent.py`
**Estimation:** S (1 ngày)

---

## 3. Task Tracker

| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| EP6-001 | Auto-Retrain Trigger khi model yếu > 7 ngày | `src/pipeline/lifecycle_manager.py` | `pytest tests/test_lifecycle.py` | ✅ DONE |
| EP6-002 | Pydantic Data Contracts tại DB Write | `src/data/contracts.py` | `pytest tests/test_contracts.py` | ✅ DONE |
| EP6-003 | Fail-Fast Polling trong SubagentContextManager | `src/pipeline/subagent.py` | `pytest tests/test_subagent.py` | ✅ DONE |
