# Product Requirements Document (PRD): Closed-Loop Autonomous MLOps & Cloud AutoTrain v3.0

> **Document ID**: PRD-MLOPS-AUTOTRAIN-V3  
> **Status**: APPROVED & READY FOR IMPLEMENTATION  
> **Target Version**: DinhSo Engine v3.0  
> **Methodology**: Contract-Driven QA & 10-Layer Institutional Quality Gate  

---

## 1. Feature Overview (English - For AI Agent)

**Feature Name**: Autonomous Closed-Loop MLOps & Cloud AutoTrain System v3.0  
**Goal**: Transform DinhSo's training pipeline from fragmented, manual-triggered scripts into a fully automated, continuous self-improving 8-stage closed loop spanning both Local CPU and Cloud GPU Hub (Kaggle), reinforced with 90-day Live Reality Gap simulation, staging isolation, multi-shard live tracking, and Human-in-the-Loop approval.

### User Stories (English)
- **US-001 (Cloud AutoTrain Scheduler)**: As a quantitative researcher, I want to configure scheduled automated training windows on Cloud GPU Hub (Kaggle), so that models train overnight without manual dispatch.
- **US-002 (Multi-Shard Live Monitor)**: As an ML engineer, I want to view the real-time execution progress of all 5 parallel Kaggle shards on the web UI, so that I have complete visibility over long-running distributed jobs.
- **US-003 (Candidate Staging Isolation)**: As a risk manager, I want newly trained champion candidates to be quarantined in `models_staging/` instead of immediately overwriting production models, so that unverified models cannot corrupt live trading.
- **US-004 (Reality Gap Sandbox Evaluator)**: As a portfolio manager, I want candidate genes to be backtested against the last 90 live trading days in a sandbox simulation, so that we can measure the exact divergence ($\Delta \text{WinRate}$, $\Delta \text{PnL}$) between laboratory ML and real-world execution.
- **US-005 (1-Click Autonomous Closed-Loop)**: As an operator, I want a single unified orchestrator to execute and visualize all 8 stages from training to signal emission with 1 click.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)

**Tên tính năng**: Hệ thống MLOps Khép Kín Tự Động & Lập Lịch Huấn Luyện Cloud v3.0  
**Mục tiêu**: Khép kín hoàn toàn 8 chặng của chu trình MLOps: Lập lịch huấn luyện Cloud $\rightarrow$ Thu thập kết quả vào Staging $\rightarrow$ Mô phỏng Thực chiến Sandbox 90 ngày $\rightarrow$ Kiểm toán 8 chỉ số tài chính $\rightarrow$ Xuất báo cáo hợp nhất $\rightarrow$ Bắn tin Telegram $\rightarrow$ Phê duyệt Human-in-the-Loop $\rightarrow$ Tự động sinh tín hiệu Live Trading.

### Luồng Nghiệp Vụ 8 Chặng Chuẩn (8-Stage Flow):
```
[1. Push/Schedule Cloud/Local] 
       ↓
[2. Ingestion & Staging Isolation (models_staging/)]
       ↓
[3. Reality Gap Sandbox (90-Day Live Simulation)]
       ↓
[4. Financial Audit 8 Metrics (PASS / WARN / FAIL)]
       ↓
[5. Unified Markdown/HTML Reports]
       ↓
[6. Actionable Telegram Alert]
       ↓
[7. Candidate Approval: Human [Promote]/[Reject] OR Auto-Promote Green]
       ↓
[8. Live Inference & Signal DB Regeneration]
```

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
- **REQ-F-001**: `autotrain_config.json` MUST support the `cloud_train` schema block including `enabled`, `schedule_time`, `n_trials`, `max_hours`, `auto_promote_green`, and `selected_models`.
- **REQ-F-002**: `src/dinhso_engine.py` MUST contain `_check_cloud_train_schedule()` to dispatch Kaggle Cloud training autonomously upon reaching `schedule_time`.
- **REQ-F-003**: `GET /api/pipeline/cloud-shards` MUST return structured progress data for all 5 concurrent Kaggle shards.
- **REQ-F-004**: `models_staging/` MUST be used as the staging landing directory for downloaded candidate bundles (`.json`, `.joblib`, `.pkl`). Production `models_champion/` SHALL NOT be mutated directly upon download.
- **REQ-F-005**: `src/strategy/reality_gap_evaluator.py` MUST provide `RealityGapEvaluator.evaluate_candidate()` to compute $\Delta \text{WinRate}$, $\Delta \text{PnL}$, $\text{MaxDD}$, and `participation_drift` over the last 90 live trading days.
- **REQ-F-006**: `src/mlops/autonomous_pipeline.py` MUST provide `AutonomousPipelineOrchestrator` to coordinate all 8 stages with atomic state persistence.
- **REQ-F-007**: Frontend `AutoTrainManager.jsx` MUST provide interactive controls for Cloud Scheduler, Multi-Shard Monitor, Candidate Staging Table with `[Approve]` / `[Reject]` actions, and 1-Click Autonomous Loop Runner.

---

## 4. Epic & User Stories Breakdown

### 🎯 Epic 1: Cloud AutoTrain Scheduler & Autonomous Dispatcher (P0)
- **US-001**: Lập lịch tự động huấn luyện trên Cloud GPU Hub
  - **AC-001**: Lưu trữ và tải cấu hình `cloud_train` trong `autotrain_config.json`.
  - **AC-002**: Vòng lặp `dinhso_engine.py` tự động kích hoạt job Cloud Train khi đến giờ hẹn mà không làm nghẽn main thread.
  - **AC-003**: Giao diện `AutoTrainManager.jsx` cung cấp bảng điều khiển bật/tắt lịch, chọn giờ và cấu hình tham số Cloud.

### 🎯 Epic 2: Multi-Shard Kaggle Live Monitor (P0)
- **US-002**: Giám sát thời gian thực 5 Shards Kaggle song song
  - **AC-004**: API `GET /api/pipeline/cloud-shards` bóc tách chi tiết từng shard (status, trials, elapsed, log snippet).
  - **AC-005**: Giao diện hiển thị 5 thẻ Shard với thanh tiến trình và trạng thái trực quan.

### 🎯 Epic 3: Candidate Staging Pool & Human-in-the-Loop Hub (P0)
- **US-003**: Bể cách ly ứng viên và cơ chế phê duyệt thăng hạng
  - **AC-006**: Tải và lưu trữ ứng viên mới vào `models_staging/`.
  - **AC-007**: Cung cấp APIs: `GET /api/pipeline/staging-candidates`, `POST /api/pipeline/promote-candidate`, `POST /api/pipeline/reject-candidate`.
  - **AC-008**: Bảng Staging trên UI cho phép xem chi tiết ứng viên, bấm `[✅ Phê Duyệt & Thăng Hạng]` hoặc `[❌ Từ Chối]`.

### 🎯 Epic 4: Reality Gap Sandbox Evaluator (P0)
- **US-004**: Đánh giá khoảng cách thực chiến 90 ngày của ứng viên
  - **AC-009**: `RealityGapEvaluator` mô phỏng giao dịch thực tế trên 90 ngày gần nhất, tính toán sai lệch giữa ML và Live.
  - **AC-010**: API `POST /api/pipeline/evaluate-reality-gap` kích hoạt chạy Sandbox đánh giá.
  - **AC-011**: Thẻ Reality Gap Scorecard trên UI hiển thị $\Delta \text{WinRate}$, $\Delta \text{PnL}$, `participation_drift`.

### 🎯 Epic 5: Master Autonomous Closed-Loop Orchestrator (P0)
- **US-005**: Bộ điều phối chu trình 8 chặng khép kín
  - **AC-012**: `autonomous_pipeline.py` điều phối trọn gói từ Train $\rightarrow$ Staging $\rightarrow$ Sandbox $\rightarrow$ Audit $\rightarrow$ Report $\rightarrow$ Telegram $\rightarrow$ Promote $\rightarrow$ Inference.
  - **AC-013**: API `POST /api/pipeline/run-autonomous-cycle` hỗ trợ chạy tự động 1-click.
  - **AC-014**: Giao diện có Stepper 8 chặng hiển thị tiến trình thời gian thực.

---

## 5. API Specifications

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/autotrain/config` | Lấy cấu hình AutoTrain (Local + Cloud) |
| `POST` | `/api/autotrain/config` | Cập nhật cấu hình AutoTrain (Local + Cloud) |
| `GET` | `/api/pipeline/cloud-shards` | Lấy trạng thái chi tiết 5 Shards Kaggle |
| `GET` | `/api/pipeline/staging-candidates` | Lấy danh sách ứng viên trong `models_staging/` |
| `POST` | `/api/pipeline/promote-candidate` | Phê duyệt chuyển candidate từ Staging sang Champion |
| `POST` | `/api/pipeline/reject-candidate` | Từ chối candidate và chuyển vào Cemetery |
| `POST` | `/api/pipeline/evaluate-reality-gap` | Chạy mô phỏng Sandbox 90 ngày cho candidate |
| `POST` | `/api/pipeline/run-autonomous-cycle` | Kích hoạt chu trình 8 chặng khép kín |
| `GET` | `/api/pipeline/mlops-pipeline-status` | Lấy trạng thái State Machine & Báo cáo kiểm toán |

---

## 6. Non-Functional Requirements (NFRs)
- **NFR-001 (Payload Safety)**: Payload đóng gói upload Cloud không vượt quá 50MB, loại trừ 100% `.jsonl` và `.db`.
- **NFR-002 (Idempotency)**: Tất cả thao tác ghi trạng thái và chuyển đổi model phải được bảo vệ bởi `filelock` chống Race Condition.
- **NFR-003 (Default-Safe)**: Model chưa được kiểm toán và phê duyệt tuyệt đối không được nạp vào Live Trade Inference.

---

## 7. Audit & Forensic Reports
- 📑 [Báo Cáo Kiểm Định Chu Trình 8 Chặng (09/09/2026)](file:///e:/GrowMindset/Dinh%20so/docs/analysis/features/closed-loop-mlops-v3-audit.md)

