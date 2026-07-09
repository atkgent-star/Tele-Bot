# Product Requirements Document: EPIC 12 - Sprint 41 (B3 Circuit Breaker)

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: B3 Circuit Breaker (Productionize)
**Goal**: Implement a robust circuit breaker that halts the trading pipeline when market conditions exhibit extreme structural anomalies (Black Swans), featuring auto-reset, shadow mode, and manual audit capabilities.
**Target Users**: System, Quant Risk Manager, Admin.

### User Stories (English)
- As a Quant Risk Manager, I want the system to detect extreme anomalies using KL Divergence and Isolation Forest, so that trading is halted during Black Swan events.
- As a Quant Risk Manager, I want the system to run in Shadow Mode for 7 days, so that I can evaluate the breaker's accuracy without actually stopping the pipeline.
- As an Admin, I want the breaker to auto-reset after 3 consecutive normal days, so that manual intervention is minimized.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: B3 Circuit Breaker (Cầu dao tự động)
**Mục tiêu**: Xây dựng cầu dao ngắt tự động chặn đứng pipeline khi thị trường có dấu hiệu bất thường cấu trúc trầm trọng (Thiên Nga Đen), đi kèm khả năng tự phục hồi và chế độ chạy ngầm (Shadow Mode).
**Đối tượng sử dụng**: System, Quant Risk Manager, Quản trị viên (Admin).

### User Stories (Vietnamese)
- Là Quản lý Rủi ro Định lượng, tôi muốn hệ thống phát hiện dị thường bằng KL Divergence và Isolation Forest, để ngăn chặn rò rỉ vốn trong các sự kiện Thiên Nga Đen.
- Là Quản lý Rủi ro, tôi muốn chạy chế độ Shadow Mode trong 7 ngày đầu, để kiểm chứng độ chính xác mà không làm gián đoạn luồng trading thực tế.
- Là Quản trị viên, tôi muốn cầu dao tự động mở lại sau 3 ngày thị trường bình thường, để giảm thiểu thao tác thủ công.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL implement `B3_CircuitBreaker` in `src/strategy/b3_circuit_breaker.py`.
**REQ-F-002**: System SHALL keep `M7_CircuitBreaker` in `market_defenders.py` strictly for backward compatibility.
**REQ-F-003**: System SHALL evaluate anomalies combining KL Divergence AND Isolation Forest (both must be called — not interchangeable). Unit test required to confirm.
**REQ-F-004**: System SHALL track consecutive normal days and auto-reset the breaker state after 3 days.
**REQ-F-005**: System SHALL enforce a 7-day Shadow Mode. The 7-day clock starts from the FIRST DAY `B3_CircuitBreaker` reports a trip event (`is_tripped=True`), NOT from the deployment date.
**REQ-F-006**: System SHALL provide a `manual_reset(reason, auditor)` function that logs the audit trail.
**REQ-F-007**: System SHALL send Telegram alerts for trip events and escalate if the trip exceeds 14 days.
**REQ-F-008 [BLOCKING — Council GAP-1]**: System SHALL replace the mock B3 anomaly logic currently inside `dinhso_engine.py::get_system_defenses()` (L1317-L1330) with a real call to `B3_CircuitBreaker.check_and_update_breaker_state()`. The existing mock formula `anomaly_score = lose_streak * 0.03` is NOT KL Divergence and MUST be removed.

### Data Validation Rules
- **State File**: Stored in `cache/system_state.json`.
- **Threshold**: KL Divergence > 0.15 OR Isolation Forest anomaly score > defined threshold.

### API Endpoints
**POST /api/defenses/b3/reset** (Optional for Dashboard)
- Input: `{ "reason": "Market stabilized", "auditor": "Admin" }`
- Output: `{ "status": "reset_successful", "audit_log_id": 1234 }`

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Quy Tắc Validate
- **Trạng thái Cầu dao**: Lưu chung vào file `cache/system_state.json` (cùng với state của B1).
- **Shadow Mode**: Biến cờ `is_shadow_mode=True` trong 7 ngày đầu, trạng thái `tripped` được ghi nhận nhưng trả về `False` cho hệ thống ngoài.

### Luồng Nghiệp Vụ
1. Khởi tạo `B3_CircuitBreaker(kl_threshold=0.15, shadow_mode_days=7)`.
2. Chạy hàm `check_and_update_breaker_state(short_term_data, long_term_data)`.
3. Hệ thống lưu logic đếm ngược (countdown) cho chuỗi ngày bình thường (Consecutive Normal Days). Đạt 3 ngày -> Tự động Reset.
4. Nếu số ngày trip > 14 -> Bắn alert Telegram Escalation (Cảnh báo khẩn cấp).

### Lưu Ý Đặc Biệt
- Tuyệt đối không xóa class `M7_CircuitBreaker` hiện tại trong `market_defenders.py`. Chúng ta chỉ định tuyến logic mới sang `B3_CircuitBreaker`.

---

## 5. Goals & Success Metrics
Ref: `docs/stories/epic-12-vanguard-architecture-plan.md`
- **Metric 1**: 0% Crash or Pipeline halting incorrectly during the 7-day Shadow Mode.
- **Metric 2**: Auto-reset logic successfully triggers after 3 simulated normal days.

## 6. User Personas
- **Quant Risk Manager**: Needs precision. Wants to evaluate Isolation Forest against KL Divergence.
- **System**: Needs fast O(1) state read from cache.

## 7. Feature Breakdown

### 7.1 Epic: B3 Circuit Breaker
**Priority**: P0 (Must-Have)
**Goal**: Bảo vệ vốn khỏi thị trường nhiễu loạn cấu trúc.

#### User Stories
- **US-001**: Build Core B3 Architecture
  - **Story**: As a System, I want `B3_CircuitBreaker` using KL Divergence + Isolation Forest, so that anomalies are detected accurately.
  - **Acceptance Criteria**:
    - [x] AC1: `src/strategy/b3_circuit_breaker.py` exists and is functional. ✅
    - [x] AC2: Incorporates both KL and Isolation Forest logic (frequency distribution vector). ✅
  - **Dependencies**: None
  - **Estimation**: M

- **US-002**: Auto-Reset & Shadow Mode
  - **Story**: As an Admin, I want auto-reset and shadow mode capabilities, so that the breaker is autonomous and safe to deploy.
  - **Acceptance Criteria**:
    - [x] AC1: Counts `consecutive_normal_days`; resets on 3. `shadow_mode_start_date` cleared on reset. ✅
    - [x] AC2: Shadow Mode ignores hard stops but logs them for 7 days. ✅
  - **Dependencies**: US-001
  - **Estimation**: M

- **US-003**: Auditing & Escalation
  - **Story**: As a Quant Risk Manager, I want manual reset audit logs and 14-day escalation alerts.
  - **Acceptance Criteria**:
    - [x] AC1: `manual_reset(reason, auditor)` logs audit trail vào `state["audit_logs"]`. ✅
    - [x] AC2: Telegram alert thực tế: trip lần đầu + escalation >14 ngày qua `_notify()`. ✅

## 8. Use Cases

### Use Case: UC-001 - Tự động phục hồi Cầu dao (Auto-Reset)
**Preconditions**: 
- Cầu dao đang ở trạng thái TRIPPED (Ngắt).
- Thị trường diễn biến bình thường.

**Main Flow**:
1. Pipeline chạy đến bước kiểm tra phòng thủ B3.
2. B3 nhận diện dữ liệu hôm nay KHÔNG có dị thường.
3. B3 tăng biến đếm `consecutive_normal_days` lên +1.
4. Nếu `consecutive_normal_days` == 3:
   - B3 chuyển trạng thái thành ACTIVE (Bình thường).
   - B3 reset biến đếm về 0.
   - Ghi log: "Thị trường ổn định 3 ngày liên tiếp. Tự động phục hồi Cầu dao."
5. B3 cập nhật state vào `cache/system_state.json`.

**Alternative Flows**:
- **AF-1**: Nếu có dị thường xuất hiện trước khi đạt 3 ngày -> reset `consecutive_normal_days` về 0, giữ trạng thái TRIPPED.

## 9. Non-Functional Requirements

### 9.1 Performance
- **NFR-P01**: B3 execution time SHALL be < 2 seconds.

### 9.2 Reliability
- **NFR-R01**: State SHALL be persisted across server reboots via `system_state.json`.

## 10. Data Requirements
**Entity: Breaker State (JSON)** — lưu trong `cache/system_state.json["b3"]`
- Attributes:
  - `status` (string): `"ACTIVE"` | `"TRIPPED"`
  - `tripped_days` (int): số ngày liên tiếp ở trạng thái trip
  - `consecutive_normal_days` (int): số ngày liên tiếp bình thường (≥3 → Auto-Reset)
  - `shadow_mode_start_date` (date ISO string | null): ngày bắt đầu đồng hồ Shadow Mode
  - `is_shadow_mode` (bool): cờ Shadow Mode đang hoạt động
  - `audit_logs` (list): danh sách các lần manual reset

## 11. Integration Requirements
- **INT-001**: Integrate with `orchestrator.py` to halt pipeline if trip occurs. **B3 MUST be called BEFORE the Inference step (Phase 5).** If `is_tripped=True` AND NOT in shadow mode, the orchestrator SHALL `return` immediately without running Inference.
- **INT-002**: Wire B3 into `dinhso_engine.py::get_system_defenses()` (BLOCKING — replaces mock at L1317-1330).

## 11.1 Risk Register (Council Amendment)
| # | Rủi Ro | Xử Lý |
|---|---------|--------|
| R1 | `sklearn.ensemble.IsolationForest` chưa cài trong venv | `try/except ImportError` fallback về KL-only mode, log cảnh báo rõ |
| R2 | B1 và B3 ghi `system_state.json` cùng lúc (race condition) | Dùng merge key riêng biệt, không overwrite toàn file. B1 viết vào `state["regime"]`, B3 viết vào `state["b3"]` |
| R3 | Isolation Forest chạy song song KL nhưng chưa có unit test xác nhận | Bắt buộc có `test_b3_both_detectors_called()` trong `tests/test_b3_circuit_breaker.py` |

## 12. Implementation Status (Cập nhật 2026-07-09)
- [x] Implement `src/strategy/b3_circuit_breaker.py` (KL Divergence + Isolation Forest). ✅
- [x] Implement Shadow Mode 7 ngày & Auto-Reset 3 ngày. ✅
- [x] Implement `manual_reset(reason, auditor)` với audit log. ✅
- [x] Thay mock B3 trong `dinhso_engine.py::get_system_defenses()`. ✅
- [x] Inject B3 vào `orchestrator.py` Step 4.9 (exit code 3). ✅
- [x] Tạo `src/scripts/run_b3_circuit_breaker.py` để pipeline chạy độc lập. ✅
- [x] Implement `POST /api/defenses/b3/reset` endpoint. ✅
- [x] Telegram alert thực sự khi trip + escalation >14 ngày. ✅
- [x] Viết 7 Unit Tests (5 functional + 2 regression GAP-1/GAP-2). ✅
- [x] Doc Ops: Checklist, System Design Mermaid, PRD Glossary, Rollback Procedures. ✅

> **EPIC 12 - Sprint 41: CLOSED** 🎉
