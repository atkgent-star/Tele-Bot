---
title: Epic 10 — CIO Strategic Brain (Master Risk Manager)
version: v1.0
date: 2026-07-03
status: UNLOCKED
author: ABI Council
---

# Product Requirements Document: Epic 10 — CIO Strategic Brain

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: CIO Strategic Brain (Master Risk Manager)
**Goal**: Implement an apex-level intelligent agent that continuously digests operational data (Model Drift, Feature Death, Regime Shifts) and autonomously issues strategic directives (RETRAIN, BENCH, TUNE, AMPLIFY) to govern the entire V5 trading ecosystem.
**Target Users**: System Operators, Quant Researchers

### User Stories (English)
- As a System Operator, I want an AI agent to automatically monitor model drift, so that I don't have to manually check validation reports daily.
- As a Quant Researcher, I want the system to automatically benchmark models and tune thresholds, so that degradation is caught before it impacts real capital.
- As a Risk Manager, I want any request to significantly amplify capital exposure to require human approval, so that the system cannot autonomously wipe out the account.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Trí Tuệ Chiến Lược CIO (Tổng Giám Đốc Đầu Tư)
**Mục tiêu**: Xây dựng một Agent cấp cao nhất (Apex Agent) theo dõi toàn bộ "sức khỏe" của hệ thống V5. Nó tiêu hóa các logs vận hành (từ Epic 1, 6, 11) và tự động đưa ra các "Chỉ thị chiến lược" nhằm tái cân bằng danh mục, cắt vốn mô hình lỗi, hoặc Top xuất tăng vốn.
**Đối tượng sử dụng**: Người vận hành hệ thống, Nhà nghiên cứu định lượng.

### User Stories (Vietnamese)
- Là người vận hành, tôi muốn Agent tự động phân tích Model Drift (sự suy thoái của mô hình), để tôi không phải dò từng bảng report thủ công.
- Là người quản lý rủi ro, tôi muốn các quyết định tăng vốn (AMPLIFY) bắt buộc phải có sự phê duyệt của con người, để đảm bảo an toàn tuyệt đối cho tài khoản.
- Là hệ thống, tôi muốn Agent có khả năng tự động cắt vốn (BENCH) hoặc yêu cầu Train lại (RETRAIN) khi mô hình dự đoán sai liên tục.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL ingest `_oos_audit.jsonl` daily to evaluate Model Drift, Feature Death, and Regime Shift.
**REQ-F-002**: System SHALL implement a Rule Engine (Strategy Dispatcher) to issue 4 types of directives: `TUNE`, `RETRAIN`, `BENCH`, `AMPLIFY`.
**REQ-F-003**: System SHALL enforce "Human-in-the-Loop" (HITL) for any `AMPLIFY` directive or global exposure increase.
**REQ-F-004**: System SHALL implement a Feedback Loop that tracks the PnL impact of previous directives after 7 days.

### Input Schema: `_oos_audit.jsonl`
> [!IMPORTANT]
> **Bắt buộc** — Thiếu field nào dưới đây sẽ gây `KeyError` khi parse. Hệ thống upstream (Epic 1 / Epic 11) phải sinh đúng format này.

Mỗi dòng là 1 JSON record:
```json
{
  "date": "YYYY-MM-DD",
  "model_id": "m1_match2",
  "val_pr_auc": 0.12,
  "baseline_pr_auc": 0.15,
  "win_streak": 3,
  "loss_streak": 0,
  "feature_mi_scores": { "gan_a": 0.08, "freq_7": 0.02 }
}
```
- **`baseline_pr_auc`**: Lấy từ trung bình PR-AUC 30 ngày đầu tiên của model (WFO epoch 1). **Không hardcode.**
- **`win_streak` / `loss_streak`**: Do `DynamicAntiSniper` (Epic 2) cập nhật vào `antisniper_state.json`, đọc lại từ đó.

### Data Validation Rules
- **Directive Type**: Must be one of `['TUNE', 'RETRAIN', 'BENCH', 'AMPLIFY']`.
- **Approval Status**: `AMPLIFY` must default to `PENDING_HUMAN`. Others can be `AUTO_APPROVED`.
- **Missing Field Policy**: Nếu thiếu bất kỳ field nào trong Input Schema → **bỏ qua record đó**, ghi log `WARN: Malformed OOS record skipped`, không crash pipeline.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ
1. Cuối mỗi ngày, hệ thống tạo bản snapshot dữ liệu `_oos_audit.jsonl`.
2. **CIO Agent** thức dậy, đọc dữ liệu, phân tích các chỉ số:
   - PR-AUC có bị rớt không? (Model Drift — so sánh `val_pr_auc` vs `baseline_pr_auc`)
   - Có Feature nào mất đi ý nghĩa thống kê không? (Feature Death — `feature_mi_scores[x] < 0.01`)
3. **CIO Agent** chạy Rule Engine để quyết định:
   - `TUNE` (Điều chỉnh nhẹ: drift < 10%): Tự động thực thi và ghi Log.
   - `RETRAIN` (drift 10-30%): Tự động đưa vào Pipeline, không dừng model cũ ngay.
   - `BENCH` (drift > 30% hoặc loss_streak > 5): Tự động cắt vốn ngay lập tức.
   - `AMPLIFY` (win_streak > 5, drift tốt): Bắn Telegram, **chờ Human duyệt tối đa 4 giờ**.
4. Hệ thống theo dõi kết quả chỉ thị sau 7 ngày. Rollback = **khôi phục `kelly_fraction` về giá trị trước chỉ thị** (không rollback model weight).

### Conflict Resolution — Ưu tiên giữa CIO Agent và LifecycleManager (Epic 6)
> [!WARNING]
> **Khi cả hai cùng nhắm vào một model** (ví dụ: CIO muốn `RETRAIN M1`, LifecycleManager đang `BENCH M1`):

| Tình huống | Hành động |  
|---|---|
| LifecycleManager đã `BENCH` model | CIO **DEFER** — ghi log `DEFERRED: Capital already cut by LifecycleManager`. Không thực thi chồng chéo. |
| CIO ra `AMPLIFY`, nhưng Anti-Sniper đang phạt model | CIO **HOLD** — không AMPLIFY khi model đang trong chuỗi thua. |
| Không có conflict | Thực thi bình thường. |

**Quy tắc vàng**: **LifecycleManager > CIO Agent** về quyền cắt vốn. CIO chỉ có quyền cao hơn về RETRAIN và TUNE.

### HITL Timeout Policy (AMPLIFY)
- Timeout mặc định: **4 giờ** kể từ khi Telegram alert được gửi.
- Nếu hết 4 giờ chưa có phê duyệt → tự động chuyển về trạng thái `AUTO_HOLD` (giữ nguyên kelly_fraction hiện tại, không tăng).
- Admin phê duyệt bằng lệnh Telegram: `/approve AMPLIFY-{date}-{model_id}`.
- Admin từ chối bằng: `/reject AMPLIFY-{date}-{model_id}`.

---

## 5. Feature Breakdown

### 5.1 Epic: CIO Strategic Brain
**Priority**: P2 (Should-Have)
**Goal**: Automated Governance and Risk Management

#### User Stories
- **V5-10.1: Data Digestion Engine**
  - **Story**: As an AI, I want to parse JSONL logs to compute drift metrics.
  - **Acceptance Criteria**:
    - [x] AC1: System successfully reads `_oos_audit.jsonl`.
    - [x] AC2: Accurately computes moving averages of PR-AUC.
  - **Estimation**: M (2 days) - ✅ DONE

- **V5-10.2: Strategy Dispatcher & Rule Engine**
  - **Story**: As a Risk Manager, I want a Rule Engine to enforce automated vs manual directives.
  - **Acceptance Criteria**:
    - [x] AC1: `BENCH` and `RETRAIN` directives are generated when PR-AUC drops 20% below baseline.
    - [x] AC2: `AMPLIFY` is generated if win-streak > 5, but strictly locked pending human approval.
  - **Estimation**: M (3 days) - ✅ DONE

- **V5-10.3: Feedback Loop (7-day evaluation)**
  - **Story**: As a Quant, I want to evaluate if the CIO's directives actually improved PnL.
  - **Acceptance Criteria**:
    - [x] AC1: Track PnL before and 7 days after a directive.
    - [x] AC2: Rollback capabilities if the directive caused worse performance.
  - **Estimation**: M (2 days) - ✅ DONE

## 6. Non-Functional Requirements
- **NFR-S01 (Security)**: The execution of `AMPLIFY` commands MUST require cryptographic or secure token approval via Telegram Admin Bridge.
- **NFR-R01 (Reliability)**: The Rule Engine must fallback to "Do Nothing" (Hold) if audit data is corrupted.

## 7. Approval Sign-Off
- [ ] Product Manager: ABI Council - Date: 2026-07-03
- [ ] Stakeholder: Lead Quant - Date: 2026-07-03
- [ ] Tech Lead: Architect - Date: 2026-07-03
