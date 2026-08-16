---
title: "Product Requirements Document: Cloud AutoTrain Manager (v3.0 — Expert Council Round 6)"
status: "Ready for Frontend implementation sau khi chốt G44"
created_at: "2026-07-13"
epic: "E2E Cloud ML Hub"
supersedes: "PRD v2 (đã có REQ-F-007→010, NFR-P02) — kế thừa toàn bộ G1-G42"
---

# 🎯 Tóm Tắt Round 6

PRD v2 đã tiếp thu đầy đủ 4 REQ + 1 NFR từ round trước — tốt. Hội đồng tìm thêm **8 gap (G43-G50)**, trong đó **G44 là gap cần chốt trước khi code** vì nó phụ thuộc vào 1 quyết định kiến trúc còn treo (Auto-Sharding — G23) chưa được finalize ở các round trước. Các gap còn lại là hoàn thiện spec, không blocking nhưng nên làm cùng lúc để tránh phải sửa lại UI sau này.

---

## 0. Bảng Gap (G43-G50, tiếp nối G1-G42)

| # | Gap | Mức độ |
|:--|:---|:---|
| **G44** | REQ-F-009 giả định giữ Auto-Sharding và bắt **DS-Backend tự aggregate status** — nhưng quyết định Hướng A/B (G23, round trước) **chưa chốt**. Nếu giữ sharding, aggregate nên nằm ở **Hub**, dùng chung cho mọi client, không nên bắt mỗi project tự cài lại logic này | 🔴 Cần chốt trước khi code |
| **G43** | REQ-F-005 chỉ liệt kê chặn khi `PENDING`/`RUNNING`, thiếu trạng thái trung gian `FETCHED` (từ code Round 5) — nên định nghĩa theo "trạng thái đã kết thúc" (allow) thay vì liệt kê "đang chạy" (block), tránh sót trạng thái mới sau này | 🟡 Trung bình |
| **G45** | Thiếu persistence cho "job đang active" ở DS-Backend — nếu chỉ lưu in-memory, restart backend sẽ mất trạng thái, làm REQ-F-005/006 sai ngay sau khi service khởi động lại | 🟡 Trung bình |
| **G46** | Thiếu hẳn spec cho **Webhook Receiver** (`/api/dinhso/training-callback`) dù đã xuất hiện trong code thật và Guide v1.2.0 — PRD chưa liệt kê endpoint này | 🟡 Trung bình |
| **G47** | Output schema `GET /api/pipeline/cloud_status` thiếu field `error` — cần cho REQ-F-007 hiển thị lý do khi `FAILED`/`DEAD_LETTER` | 🟢 Thấp |
| **G48** | Không có validation `selected_models` khớp với danh sách model mà CGH template thực sự hỗ trợ train trên Cloud | 🟢 Thấp |
| **G49** | Thiếu validate input cơ bản: `n_trials > 0`, số giờ > 0 nếu có nhập | 🟢 Thấp |
| **G50** | `POST /api/pipeline/train_cloud` nên trả `job_id` trong response để dễ trace/debug, dù backend tự quản lý state nội bộ | 🟢 Thấp |

---

## 1. G44 — Cần Chốt Trước Khi Code (Blocking)

Round trước (Story #008 review) đưa ra 2 hướng cho Auto-Sharding nhưng **chưa chốt hướng nào**:
- **Hướng A:** bỏ chạy song song nhiều account, chia theo thời gian (tuần tự).
- **Hướng B:** giữ song song, nhưng Hub phải tự so sánh metric và chỉ trả về **1 kết quả cuối** (best shard) qua **1** trạng thái/job_id duy nhất.

REQ-F-009 hiện viết: *"Backend `/api/pipeline/cloud_status` MUST aggregate Auto-Sharding status"* — câu này **ngầm giả định Hướng B, và ngầm giao việc aggregate cho DS-Backend**. Hai vấn đề:
1. Nếu cuối cùng chọn Hướng A (bỏ sharding), toàn bộ REQ-F-009 trở nên thừa — code Frontend/Backend sẽ có logic aggregate không bao giờ dùng tới.
2. Nếu chọn Hướng B, việc aggregate (so metric giữa các shard, chọn kết quả tốt nhất) **nên làm 1 lần ở Hub**, không nên bắt từng project con (Dinh SO, V5 Pipeline, và các project tương lai) tự cài lại đúng logic này — đây chính là điều "plug-and-play" muốn tránh: mỗi client phải tự hiểu chi tiết vận hành nội bộ của Hub.

**Top xuất sửa REQ-F-009:**
> **REQ-F-009 (sửa lại):** `GET /api/pipeline/cloud_status` chỉ cần forward nguyên trạng thái mà Hub trả về cho `job_id` (Hub chịu trách nhiệm tự aggregate nội bộ nếu có sharding, và luôn trả về đúng 1 trạng thái logic duy nhất cho 1 `job_id` cha). DS-Backend **không cần biết** khái niệm sharding có tồn tại hay không.

→ Cần quyết định Hướng A/B ở phía Hub trước khi việc này được coi là "đã xong" cho Frontend — nhưng vì Frontend chỉ forward status thôi, **Frontend có thể code song song không cần chờ**, chỉ cần Backend/Hub tuân thủ đúng hợp đồng "1 job_id → 1 status logic".

---

## 2. PRD Đã Hoàn Thiện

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
- Là Quản trị viên, tôi muốn theo dõi trực tiếp trạng thái Job (PENDING, RUNNING, COMPLETED, FAILED, DEAD_LETTER) đang chạy trên Hub thông qua cơ chế Polling.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL provide inputs for `n_trials` (default 500) AND `timeout_seconds` (number of hours converted to seconds, default empty). Users can use either or both. 🔧 *[G49] Both fields SHALL be validated as positive integers before enabling submit; invalid input disables the Push button with an inline message.*

**REQ-F-002**: System SHALL capture the currently selected models from the `AutoTrainManager` state. 🔧 *[G48] Only models present in a known "cloud-trainable" allowlist (returned by Backend, sourced from the Hub template's supported models) SHALL be selectable for Cloud training; unsupported models' checkboxes are disabled with a tooltip explaining why.*

**REQ-F-003**: System SHALL POST to `/api/pipeline/train_cloud` with payload `{n_trials, timeout_seconds, selected_models}`.

**REQ-F-004**: System SHALL poll `/api/pipeline/cloud_status` every 10 seconds while a job is active to display the status.

**REQ-F-005**: Backend `/api/pipeline/train_cloud` SHALL block new submissions unless the last tracked job is in a **terminal state**: `{COMPLETED, FAILED, DEAD_LETTER}`. 🔧 *[G43] Defined by the terminal set, not by enumerating active states — any new intermediate status introduced later (e.g. `FETCHED`) is automatically treated as "still active" without needing a PRD update.*

**REQ-F-006**: Backend SHALL expose `/api/pipeline/cloud_status` which actively queries the Cloud GPU Hub API to prevent stuck states if webhooks are dropped.

**REQ-F-007**: UI SHALL display `FAILED` (error) or `DEAD_LETTER` (stuck) states, **including the human-readable `error` message returned by the Hub** 🔧 *[G47]*. Push button only re-enables on `COMPLETED`, `FAILED`, or `DEAD_LETTER`.

**REQ-F-008**: UI SHALL disable the Push button and show a warning if `selected_models` is empty.

**REQ-F-009** 🔧 *[FIX — G44]*: `GET /api/pipeline/cloud_status` SHALL simply forward the single logical status that the Hub returns for a given `job_id`. Any aggregation across parallel sub-jobs (if Auto-Sharding is kept) is the **Hub's responsibility**, not the DS-Backend's — DS-Backend and Frontend MUST NOT need to know whether sharding exists.

**REQ-F-010**: `CGH_API_KEY` MUST ONLY exist in Backend ENV, and MUST NOT be exposed to the React frontend.

**REQ-F-011** (mới) 🔧 *[G45]*: DS-Backend SHALL persist the currently-tracked `job_id` + last-known status to local storage (SQLite file or equivalent), not only in-memory — so REQ-F-005's "block duplicate submit" check remains correct across a backend restart.

**REQ-F-012** (mới) 🔧 *[G46]*: DS-Backend SHALL expose a webhook receiver at `/api/dinhso/training-callback` that:
  - Verifies `X-Hub-Signature-256` (HMAC-SHA256, using the shared `webhook_secret`) before trusting the payload; rejects with `403` on mismatch.
  - Updates the same local job-state store used by REQ-F-006/REQ-F-011 (single source of truth shared between webhook-push and active-poll-pull).

*(Note: The core API integration was done, but backend safeguards and proxy polling need to be implemented along with the Frontend).*

### API Endpoints (Already Implemented — schema hoàn thiện)
**POST /api/pipeline/train_cloud**
- Input: `{ n_trials: int, timeout_seconds: int | null, selected_models: list }`
- Output: `{ success: bool, message: string, job_id: string }` 🔧 *[G50] thêm `job_id` để dễ trace/debug.*

**GET /api/pipeline/cloud_status**
- Output: `{ job_id: string, status: string, error: string | null }` 🔧 *[G47] thêm `error`.*

**POST /api/dinhso/training-callback** (mới, xem REQ-F-012)
- Header bắt buộc: `X-Hub-Signature-256`
- Input (từ Hub): `{ job_id, status, metrics }`
- Output: `{ status: "ok" }`

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ
1. User mở tab **AutoTrain Manager**.
2. User tick chọn các ô checkbox model mà mình muốn train lại (chỉ model có trong allowlist cloud-trainable — G48).
3. User cuộn đến phần **Cloud AutoTrain Widget**.
4. Nhập `n_trials` (số vòng, ví dụ 1000) HOẶC nhập số giờ chạy (ví dụ 10 giờ) — cả 2 đều phải > 0 nếu nhập (G49). Giao diện quy đổi giờ ra `timeout_seconds` để gửi API.
5. Nhấn **Push to Cloud GPU**.
6. Giao diện disable nút bấm, hiện trạng thái loading và bắt đầu Polling `/api/pipeline/cloud_status`.
7. Hiển thị thông báo trạng thái: `PENDING`, `RUNNING`, `COMPLETED`, hoặc — nếu có lỗi — `FAILED`/`DEAD_LETTER` kèm nội dung `error` (G47).
8. **Ghi chú kỹ thuật (không phải UI):** việc tải model về và promote vào `models_champion/` diễn ra **tự động ở phía server** (CGH's `auto_trainer.py` gọi webhook → DS-Backend's `/api/dinhso/training-callback`), Frontend **không** cần tự trigger download — chỉ cần hiển thị đúng trạng thái cuối cùng.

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
    - [ ] Có ô nhập số vòng (mặc định 500), validate > 0.
    - [ ] Có ô nhập số giờ chạy (tối đa), validate > 0 nếu có nhập.
    - [ ] Lấy được mảng `selected_models` từ state của Component cha, chỉ cho chọn model trong allowlist cloud-trainable.
    - [ ] Disable nút bấm nếu `selected_models` rỗng.
    - [ ] Disable nút bấm khi đang có job chạy (Polling trả về trạng thái không phải terminal state).
  - **Estimation**: S

- **US-002**: Giám sát Real-time (Polling)
  - **Story**: Là Quản trị viên, tôi muốn theo dõi Job status.
  - **Acceptance Criteria**:
    - [ ] Giao diện tự gọi `/api/pipeline/cloud_status` mỗi 10 giây.
    - [ ] Hiển thị Text rõ ràng: "Đang chờ worker" (PENDING), "Đang train trên Kaggle" (RUNNING), "Đã hoàn tất" (COMPLETED), "Lỗi: {error}" (FAILED), "Cần kiểm tra thủ công: {error}" (DEAD_LETTER).
  - **Estimation**: S

- **US-003** (mới): Webhook Receiver Backend
  - **Story**: Là hệ thống, DS-Backend cần nhận kết quả training từ Hub một cách an toàn và cập nhật đúng trạng thái để Frontend hiển thị chính xác.
  - **Acceptance Criteria**:
    - [ ] `/api/dinhso/training-callback` verify HMAC signature, trả `403` nếu sai.
    - [ ] Cập nhật cùng 1 job-state store mà `/api/pipeline/cloud_status` đọc (không tạo 2 nguồn state riêng — tránh lặp lại đúng bug G31 đã gặp ở CGH).
    - [ ] State được persist ra file/DB, sống sót qua restart backend (G45).
  - **Estimation**: M

## 7. Non-Functional Requirements
- **NFR-U01**: Giao diện (CSS) phải đồng nhất với Dark Theme hiện tại của DestinyQuant.
- **NFR-P01**: Việc Polling không được gây giật lag hoặc re-render toàn bộ danh sách 20 model, chỉ re-render widget status.
- **NFR-P02**: Backend `/api/pipeline/cloud_status` NÊN cache kết quả gọi Hub trong ~5 giây để tránh spam API sang Hub khi mở nhiều tab.
- **NFR-S01** (mới): Trạng thái job (`job_id`, `status`, `error`) phải được lưu bền (không chỉ in-memory) để sống sót qua restart của DS-Backend (G45).

## 8. Integration Requirements
- **INT-001**: Tích hợp với `AutoTrainManager.jsx` (Frontend React) tại đường dẫn `src/frontend_app/src/components/AutoTrainManager.jsx`.
- **INT-002** (mới): Đăng ký endpoint `/api/dinhso/training-callback` trong DS-Backend, dùng chung `webhook_secret` đã cấu hình khi Hub cấp `API_KEY`/`PROJECT_NAME` cho `dinh_so_v5` (theo Guide v1.2.0, mục 1 — Yêu Cầu Bảo Mật).

---

## Definition of Done — Round 6

- [ ] Quyết định Hướng A/B cho Auto-Sharding (G23/G44) được chốt và ghi lại ở Hub-side doc; Frontend/Backend không cần biết chi tiết, chỉ nhận 1 status logic/job_id
- [ ] REQ-F-005 dùng tập "terminal state" thay vì liệt kê "active state" (G43)
- [ ] Job state persist qua restart, test bằng cách restart backend giữa lúc job đang RUNNING rồi submit lại — phải vẫn bị chặn đúng (G45)
- [ ] `/api/dinhso/training-callback` verify HMAC, test case gửi sai chữ ký phải trả `403` (G46)
- [ ] Output schema `cloud_status` có `error`; UI hiển thị đúng nội dung khi FAILED/DEAD_LETTER (G47)
- [ ] Checkbox model không cho chọn model ngoài allowlist cloud-trainable (G48)
- [ ] Validate n_trials/timeout_seconds > 0 trước khi enable Push (G49)
- [ ] `train_cloud` response có `job_id` (G50)

---
*Kế thừa: [story-008-code-review-round5-v1.md](story-008-code-review-round5-v1.md) (G1-G42) | Round 6 — Reviewed by Expert Council 2026-07-13*
