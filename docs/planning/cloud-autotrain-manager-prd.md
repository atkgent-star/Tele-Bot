# Product Requirements Document: Cloud AutoTrain Manager

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: Cloud AutoTrain Manager UI
**Goal**: Integrate a seamless UI tab in the AutoTrain Manager to control and monitor remote Kaggle jobs on Cloud GPU Hub v1.2.0.
**Target Users**: Admin / Quant Trader

### User Stories (English)
- As an Admin, I want to input `n_trials` and `timeout_seconds` so that I can control Kaggle computation limits.
- As an Admin, I want to select specific models via checkboxes so that only those models are trained on the Cloud.
- As an Admin, I want to see the real-time status of my submitted Cloud Job so that I know when it's PENDING, RUNNING, or COMPLETED.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Giao diện Quản lý Cloud AutoTrain
**Mục tiêu**: Tích hợp một UI điều khiển liền mạch bên trong tab AutoTrain Manager hiện tại, cho phép User cấu hình tham số, chọn model và theo dõi trạng thái Job đang chạy trên Cloud GPU Hub.
**Đối tượng sử dụng**: Admin / Quant Trader

### User Stories (Vietnamese)
- Là Quản trị viên, tôi muốn nhập số vòng Optuna (`n_trials`) HOẶC số giờ chạy tối đa (`timeout_seconds`) để chủ động quản lý quota (có thể nhập 1 trong 2 hoặc cả 2).
- Là Quản trị viên, tôi muốn lấy danh sách các mô hình đang được check trên màn hình hiện tại để gửi lệnh chỉ train những mô hình đó lên Cloud.
- Là Quản trị viên, tôi muốn theo dõi trực tiếp trạng thái Job (PENDING, RUNNING, COMPLETED) đang chạy trên Hub thông qua cơ chế Polling.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL provide inputs for `n_trials` (default 500) AND `timeout_seconds` (number of hours converted to seconds, default empty). Users can use either or both. Both fields SHALL be validated as positive integers before enabling submit; invalid input disables the Push button with an inline message (Fix G49).
**REQ-F-002**: System SHALL capture the currently selected models from the `AutoTrainManager` state. Only models present in a known "cloud-trainable" allowlist SHALL be selectable for Cloud training; unsupported models' checkboxes are disabled (Fix G48).
**REQ-F-003**: System SHALL POST to `/api/pipeline/train_cloud` with payload `{n_trials, timeout_seconds, selected_models}`.
**REQ-F-004**: System SHALL poll `/api/pipeline/cloud_status` every 10 seconds while a job is active to display the status.
**REQ-F-005**: Backend `/api/pipeline/train_cloud` SHALL block new submissions unless the last tracked job is in a **terminal state**: `{COMPLETED, FAILED, DEAD_LETTER}`. Any intermediate status (e.g. `PENDING`, `RUNNING`, `FETCHED`) is automatically treated as active (Fix G43).
**REQ-F-006**: Backend SHALL expose `/api/pipeline/cloud_status` which actively queries the Cloud GPU Hub API to prevent stuck states if webhooks are dropped.
**REQ-F-007**: UI SHALL display `FAILED` (error) or `DEAD_LETTER` (stuck) states, including the human-readable `error` message returned by the Hub (Fix G47). Push button only re-enables on COMPLETED, FAILED, or DEAD_LETTER.
**REQ-F-008**: UI SHALL disable the Push button and show a warning if `selected_models` is empty.
**REQ-F-009** *(DEPRECATED / SUPERSEDED — xem [`prd-autotrain-closed-loop-v3.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/prd-autotrain-closed-loop-v3.md) và [`sprint61-autotrain-audit-hub-hardening-plan.md`](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint61-autotrain-audit-hub-hardening-plan.md))*: Nguyên văn cũ yêu cầu `GET /api/pipeline/cloud_status` ẩn sharding đã được thay thế bằng kiến trúc Multi-Shard Dispatch chính thức (`CloudDispatchCoordinator`, `/api/pipeline/cloud_shards_detail`, `/api/cloud-train/reset-lock` và chọn model Cloud độc lập `cloud_train.selected_models`). *Nội dung cũ giữ nguyên để lưu vết:* `GET /api/pipeline/cloud_status` SHALL simply forward the single logical status that the Hub returns for a given `job_id`. Any aggregation across parallel sub-jobs (if Auto-Sharding is kept) is the Hub's responsibility, not the DS-Backend's. DS-Backend and Frontend MUST NOT need to know whether sharding exists (Fix G44).
**REQ-F-010**: `CGH_API_KEY` MUST ONLY exist in Backend ENV, and MUST NOT be exposed to the React frontend.
**REQ-F-011**: DS-Backend SHALL persist the currently-tracked `job_id` + last-known status to local storage (SQLite file or equivalent), not only in-memory (Fix G45).
**REQ-F-012**: DS-Backend SHALL expose a webhook receiver at `/api/dinhso/training-callback` that verifies `X-Hub-Signature-256` (HMAC-SHA256) before trusting the payload, and updates the local job-state store (Fix G46).

*(Note: The core API integration was done, but backend safeguards and proxy polling need to be implemented along with the Frontend).*

### API Endpoints
**POST /api/pipeline/train_cloud**
- Input: `{ n_trials: int, timeout_seconds: int | null, selected_models: list }`
- Output: `{ success: bool, message: string, job_id: string }`

**GET /api/pipeline/cloud_status**
- Output: `{ job_id: string, status: string, error: string | null }`

**POST /api/dinhso/training-callback**
- Header bắt buộc: `X-Hub-Signature-256`
- Input (từ Hub): `{ job_id, status, metrics }`
- Output: `{ status: "ok" }`

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ
1. User mở tab **AutoTrain Manager**.
2. User tick chọn các ô checkbox model mà mình muốn train lại.
3. User cuộn đến phần **Cloud AutoTrain Widget**.
4. Nhập `n_trials` (số vòng, ví dụ 1000) HOẶC nhập số giờ chạy (ví dụ 10 giờ). Giao diện sẽ quy đổi giờ ra `timeout_seconds` để gửi API.
5. Nhấn **Push to Cloud GPU**.
6. Giao diện disable nút bấm, hiện trạng thái loading và bắt đầu Polling `/api/pipeline/cloud_status`.
7. Hiển thị thông báo trạng thái: `PENDING`, `RUNNING`, hoặc `COMPLETED`.

---

## 5. Goals & Success Metrics
Ref: [../analysis/features/cloud-autotrain-manager-brief.md](../analysis/features/cloud-autotrain-manager-brief.md)

## 6. Feature Breakdown

### 6.1 Epic: Cloud AutoTrain UI
**Priority**: P0 (Must-Have)
**Goal**: Xây dựng UI gửi cấu hình Cloud và giám sát Job.

#### User Stories
- **US-001**: Cấu hình và Gửi Lệnh
  - **Story**: Là Quản trị viên, tôi muốn có form nhập `n_trials` và nút Push to Cloud.
  - **Acceptance Criteria**:
    - [ ] Có ô nhập số vòng (mặc định 500).
    - [ ] Có ô nhập số giờ chạy (tối đa).
    - [ ] Lấy được mảng `selected_models` từ state của Component cha.
    - [ ] Disable nút bấm khi đang có job chạy (Polling trả về PENDING/RUNNING).
  - **Estimation**: S

- **US-002**: Giám sát Real-time (Polling)
  - **Story**: Là Quản trị viên, tôi muốn theo dõi Job status.
  - **Acceptance Criteria**:
    - [ ] Giao diện tự gọi `/api/pipeline/cloud_status` mỗi 10 giây.
    - [ ] Hiển thị Text rõ ràng: "Đang chờ worker" (PENDING), "Đang train trên Kaggle" (RUNNING), "Đã hoàn tất" (COMPLETED).
  - **Estimation**: S

## 7. Non-Functional Requirements
- **NFR-U01**: Giao diện (CSS) phải đồng nhất với Dark Theme hiện tại của DestinyQuant.
- **NFR-P01**: Việc Polling không được gây giật lag hoặc re-render toàn bộ danh sách 20 model, chỉ re-render widget status.
- **NFR-P02**: Backend `/api/pipeline/cloud_status` NÊN cache kết quả gọi Hub trong ~5 giây để tránh spam API sang Hub khi mở nhiều tab.
- **NFR-S01**: Trạng thái job (`job_id`, `status`, `error`) phải được lưu bền (SQLite hoặc file JSON nội bộ) để sống sót qua restart của DS-Backend (Fix G45).

## 8. Integration Requirements
- **INT-001**: Tích hợp với `AutoTrainManager.jsx` (Frontend React) tại đường dẫn `src/frontend_app/src/components/AutoTrainManager.jsx`.
- **INT-002**: Đăng ký endpoint `/api/dinhso/training-callback` trong DS-Backend, dùng chung `webhook_secret` đã cấu hình khi Hub cấp `API_KEY`/`PROJECT_NAME` cho DS.
