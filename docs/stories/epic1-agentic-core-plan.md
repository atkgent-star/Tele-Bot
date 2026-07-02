---
title: Epic 1 - Agentic Core (Pydantic Graph Migration) Plan
date: 2026-07-02
status: Planned
author: AI Product Manager
references:
  - ../analysis/features/v5-agentic-upgrade-brief-v5.2.md
  - ../architecture/epic1-agentic-core-design.md
---

# Product Requirements Document: Epic 1 - Agentic Core

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: Pydantic Graph Inference Pipeline (Agentic Core)
**Goal**: Migrate the legacy, linear `ml_inference_runner.py` into a durable, state-machine based pipeline using `pydantic-graph`. Introduce a Subagent Context Manager to completely isolate memory-heavy XGBoost/Optuna processes and prevent main thread OOM crashes.
**Target Users**: System Operators, Quant Engineers

### User Stories (English)
- As a System Operator, I want the pipeline to validate data schemas before running ML models, so that dirty data doesn't cause late-stage crashes.
- As a Quant Engineer, I want Optuna training to run in an isolated OS process, so that memory leaks are automatically cleaned up by the OS when the process dies.
- As a System Operator, I want the pipeline execution to be a Graph (State Machine), so that if a DB connection fails at the final step, the system doesn't crash completely and can be retried.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Lõi Hệ Thống Agentic (Pydantic Graph Migration)
**Mục tiêu**: Rã cấu trúc file `ml_inference_runner.py` cũ kỹ thành một hệ thống Node & State bền bỉ. Xây dựng Subagent Context Manager để chạy thuật toán nặng trong một tiến trình cách ly hoàn toàn, chấm dứt triệt để tình trạng sập RAM (OOM).
**Đối tượng sử dụng**: System Admin, AI Developer

### User Stories (Vietnamese)
- Là Quản trị viên, tôi muốn dữ liệu được ép kiểu và kiểm tra trước khi chạy Model, để dữ liệu rác không làm sập tiến trình.
- Là AI Developer, tôi muốn các phiên train của Optuna chạy trên một Process độc lập, để khi train xong RAM được giải phóng 100% về cho Hệ điều hành.
- Là Quản trị viên, tôi muốn quy trình dự báo chạy như một State Machine, để dễ dàng theo dõi hệ thống đang ở bước nào (Fetch Data -> Validate -> Inference -> Store).

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL use `pydantic-graph` to define the execution flow.
**REQ-F-002**: System SHALL define `InferenceState` using Pydantic `BaseModel` for data contracts.
**REQ-F-003**: System SHALL implement a `SubagentContextManager` using Python `multiprocessing.Process` and `Queue` for ML execution.
**REQ-F-004**: System SHALL terminate the subagent process aggressively if it exceeds the configurable timeout.
**REQ-F-005**: **[Council Fix]** System SHALL use `multiprocessing.get_context("spawn")` and `p.join(timeout=10)` to prevent Zombie Processes on Windows.

### Data Validation Rules
- **State.is_valid**: Must be True before entering InferenceNode.
- **State.validation_errors**: List of strings containing exact failure reasons.
- **Subagent IPC Payload**: Must only contain pure Python primitives (dicts, lists) to avoid IPC serialization bottlenecks.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ (Graph Nodes)
1. **FetchDataNode**: Query dữ liệu lịch sử và features từ SQLite.
2. **ValidateDataNode**: Parse dữ liệu vào schema. Nếu thiếu cột, sai kiểu -> Ghi lỗi vào `validation_errors` và chuyển qua `AlertNode`.
3. **InferenceNode**: Kích hoạt `SubagentContextManager`. Đẩy config qua Queue. Đợi Subagent trả về `predicted_numbers` và `confidence_scores`.
4. **StoreResultNode**: Ghi kết quả PnL dự kiến hoặc Status vào DB.

### Lưu Ý Đặc Biệt
- **Trường hợp đặc biệt 1**: Subagent bị Hang (treo vô hạn) do thuật toán lặp vô tận. `SubagentContextManager` bắt buộc phải có cơ chế `timeout`, `p.terminate()`, và `p.kill()` để bắn bỏ process.
- **Trường hợp đặc biệt 2**: Không truyền DataFrame nặng qua `multiprocessing.Queue`, Subagent phải tự load data từ DB bên trong process của nó để tối ưu tốc độ IPC.

---

## 5. Goals & Success Metrics
Ref: [Product Brief V5.2](../analysis/features/v5-agentic-upgrade-brief-v5.2.md)
- **OOM Incidents**: 0 incidents/week (Hiện tại đang > 0).
- **Schema Validation Rate**: 100% các request Inference phải qua validator.
- **[Council Fix] P99 Inference Latency**: Dưới giới hạn timeout của Subagent.

---

## 6. Feature Breakdown (User Stories)

### Epic: E-001 (Agentic Core Migration)
**Priority**: P0 (Must-Have - Blocking V5.1)

#### US-001: Pydantic Graph State Contract
- **Story**: As a Developer, I want to define the State schema using Pydantic, so that I have strict typing.
- **Acceptance Criteria**:
  - [x] AC1: `InferenceState` inherits `BaseModel`.
  - [x] AC2: Contains all fields for Fetch, Validate, Inference phases.
  - [x] AC3: **[Council Fix]** Implement `FetchResult` schema to capture all 6 output variables from `feature_building.py`.

#### US-002: Fetch & Validate Nodes
- **Story**: As a System, I want to fetch and validate data before inference, so that bad data is rejected early.
- **Acceptance Criteria**:
  - [x] AC1: `FetchDataNode` successfully connects to SQLite and reads features.
  - [x] AC2: `ValidateDataNode` updates `is_valid=False` if data is incomplete.

#### US-003: Subagent Context Manager
- **Story**: As an Admin, I want heavy ML tasks to run isolated, so that memory leaks don't crash the main app.
- **Acceptance Criteria**:
  - [x] AC1: Uses `multiprocessing.Process` via `spawn` context.
  - [x] AC2: Supports hard timeout with `.terminate()` and `.kill()`.
  - [x] AC3: Returns correct dict payload via `multiprocessing.Queue` and checks `exitcode` for Zombie prevention.

#### US-004: Inference & Store Nodes
- **Story**: As a System, I want to execute the isolated ML process and store results, so that the workflow completes successfully.
- **Acceptance Criteria**:
  - [x] AC1: `InferenceNode` spawns the Context Manager.
  - [x] AC2: `StoreResultNode` writes output to `table_model_signals`.

---

## 7. Next Steps
- [x] Mở file `.abi_cache/tasks/epic1-tasks.md` để theo dõi tiến độ chi tiết.
- [x] Chạy `/implement` để code `US-001` và `US-003` (Core Infrastructure).
