# Kế Hoạch Kỹ Thuật: Closed-Loop AutoTrain & ML Audit Hub Production Hardening (v3.1)

> **Mục tiêu cốt lõi:**
> Đưa tính năng Auto-Promote trở thành tính năng vận hành hoàn chỉnh, chính xác, tự động và nhất quán từ đầu đến cuối theo đúng PRD Closed-Loop v3.0 (line 27).
> Khắc phục triệt để 7 Gaps kiến trúc do Hội đồng nghiệm thu chỉ ra, bảo đảm 8 chặng khép kín vận hành ổn định trên mọi Shard và Candidate.

---

## 1. Danh Mục 7 Gaps Kiến Trúc Cần Khắc Phục

| # | Mức độ | Hạng mục Gap | Nguyên nhân gốc & Vị trí code | Giải pháp kỹ thuật chuẩn mực |
|---|---|---|---|---|
| **Gap 1** | **P0** | **5 Shards mất lượt thẩm định tự động do lock timeout 2s** | `hub_client.py:641` spawn daemon thread; `autonomous_pipeline.py:72` timeout 2s trả `SKIPPED_CONCURRENT_RUN` rồi bỏ qua luôn; không có queue/retry. | Xây dựng **Persistent Autonomous Queue** (`cache/autonomous_queue.json`) có FileLock bảo vệ. Khi đang có cycle chạy, các job mới được enqueue `QUEUED`. Worker sau khi chạy xong tự động drain queue cho đến khi hết; hỗ trợ resume sau restart. |
| **Gap 2** | **P1** | **Quyền Auto-Promote có 2 nguồn điều khiển & mặc định nguy hiểm** | `autotrain_config.json` có toggle nhưng thiếu/lỗi thì fallback `True` (`hub_client.py:560`). UI selector mặc định `"auto"`. API mặc định `"auto"`. | Thống nhất SSoT: Fallback hệ thống mặc định là `review` (False - Fail-Closed). Phân định rõ Precedence: `Explicit Trigger Override` (UI/API) > `Global Config Policy` (Cloud callback / Scheduled). Frontend đồng bộ mode từ backend khi mount. |
| **Gap 3** | **P1** | **Scheduler chưa dùng cùng cơ chế dispatch với nút Push** | Nút Push UI dùng `CloudDispatchCoordinator.reserve_intent -> submit_dispatched_job` (`dinhso_engine.py:1836`); Scheduler vẫn gọi `submit_ml_job` trực tiếp (`dinhso_engine.py:286`). | Tái cấu trúc `_scheduled_cloud_train_job()` sử dụng `CloudDispatchCoordinator` đồng nhất, bảo đảm chống race-condition 409 Conflict giữa manual và auto. |
| **Gap 4** | **P1** | **“Full 8 chặng” không cùng một tập candidate của job (Scope Isolation)** | Chặng 1 harvest DB chung; Chặng 2 & 3 quét toàn bộ `models_staging/` (`reality_gap_evaluator.py:1583`), trộn lẫn candidate của các job khác. | Bổ sung `job_id` / `candidate_ids` scope vào `run_autonomous_cycle()`. Khi có `job_id`, Chặng 1, 2, 3, 4 chỉ xử lý đúng tập candidate thuộc job đó. |
| **Gap 5** | **P1** | **Bằng chứng Stage 3 → Stage 4 chưa ràng buộc theo cùng run/hash** | Stage 4 đọc `_audit.json` cũ từ đĩa rồi gắn lại `run_id`, `bundle_hash`; nút Kiểm toán trên UI gọi Champion live thay vì staging candidate (`dinhso_engine.py:2110`). | Stage 4 bắt buộc audit evidence phải thuộc chính `run_id` hiện tại và `bundle_hash` khớp 100%. Nếu không có $\rightarrow$ bắt buộc chạy Sandbox mới. Nút Kiểm toán UI hỗ trợ candidate staging. |
| **Gap 6** | **P1** | **Chặng 7–8 báo hoàn tất sai khi chưa hoàn tất (Honest Stepper)** | Stage 7: `promoted_count=0` vẫn ghi `done` và `AUTO_PROMOTED`; mode `review` cũng ghi `done`. Stage 8: thiếu RAM/lỗi subprocess vẫn báo `COMPLETED`. | Stage 7: Mode `review` ghi `waiting_approval`; mode `auto` nếu 0 promoted ghi `blocked` hoặc `no_eligible`. Stage 8: Chỉ ghi `done` khi inference subprocess exit 0 và sinh signal thật; thiếu RAM ghi `skipped_low_ram`. |
| **Gap 7** | **P1** | **Promotion/serving chưa có activation nguyên tử & duplicate inference** | Copy từng file vào thư mục live trước khi verify signal; Stage 8 của pipeline chạy subprocess inference riêng, trùng lặp với service. | Thống nhất Contract: Candidate READY $\rightarrow$ Verify inference một lần duy nhất qua `PromotionService` $\rightarrow$ Xác nhận signal $\rightarrow$ Atomic Activation COMPLETE. Xóa bỏ duplicate inference ở Stage 8. |
| **Policy** | **P1** | **Tự ý chuyển candidate FAIL sang quarantine trong Stage 4** | `autonomous_pipeline.py:477` di chuyển file khi audit FAIL, vi phạm AC-15. | Sửa lại: Candidate FAIL audit vẫn lưu trong `models_staging/` với audit status `FAIL`. Chỉ khi người dùng bấm nút `[Reject]` tường minh trên UI mới di chuyển sang quarantine. |
| **Alert** | **P2** | **Lỗi Telegram Stage 6 bị nuốt vẫn đánh dấu done** | `autonomous_pipeline.py:527` try-except lỗi Telegram rồi vẫn set stage done. | Nếu Telegram bắn tin thất bại $\rightarrow$ ghi stage status `warning` (hoặc `alert_failed`), không báo done giả mạo. |

---

## 2. Kế Hoạch Triển Khai Chi Tiết (Execution Roadmap)

### Giai Đoạn 1: Core Engine & SSoT Policy (Gap 2, Gap 3, Gap 4)
1. **`autotrain_config.json` & SSoT Resolver (`src/mlops/pipeline_state.py` / `hub_client.py` / `dinhso_engine.py`)**:
   - Thêm helper `get_auto_promote_policy(explicit_mode: Optional[str] = None) -> str`.
   - Fallback mặc định an toàn là `review` (Fail-Closed).
   - Nối Scheduler `_scheduled_cloud_train_job` vào `CloudDispatchCoordinator`.
2. **Job Scope Isolation trong `autonomous_pipeline.py`**:
   - `run_autonomous_cycle(mode, champion_hash, job_id, candidate_ids=None)`:
   - Chặng 1: `harvest_from_job_dbs([f"optuna_{job_id}.db"])` nếu có `job_id`.
   - Chặng 2-4: Lọc đúng các file/candidates thuộc scope của job.

### Giai Đoạn 2: Persistent Autonomous Queue (Gap 1)
1. **Tạo `src/mlops/autonomous_queue.py`**:
   - `enqueue_cycle(job_id, mode, requested_by)`: Ghi vào `cache/autonomous_queue.json` với FileLock.
   - `drain_next_queued_cycle()`: Lấy task kế tiếp để chạy.
   - Vòng lặp trong `AutonomousPipelineOrchestrator`: Khi hoàn thành một cycle, tự động kiểm tra và chạy tiếp job trong hàng đợi cho đến khi rỗng.

### Giai Đoạn 3: Honest Stepper, Atomic Activation & Evidence Binding (Gap 5, Gap 6, Gap 7)
1. **Evidence Binding (Stage 3 $\rightarrow$ Stage 4)**:
   - Stage 4 chỉ chấp nhận audit nếu `run_id` khớp với chu trình hiện tại và `bundle_hash` hợp lệ.
2. **Honest Stepper & Outcome Reporting**:
   - Cập nhật đúng các trạng thái `waiting_approval`, `blocked`, `skipped_low_ram`, `completed`.
   - Sửa lỗi Telegram ghi nhận `warning` khi lỗi broadcast.
3. **Atomic Activation Contract & Loại bỏ Duplicate Inference**:
   - `PromotionService`: Đảm bảo chỉ khi hook & inference hoàn tất mới kích hoạt chuyển trạng thái sang `COMPLETE`.
   - Bỏ subprocess inference lặp lại tại Stage 8 của `autonomous_pipeline.py`.
4. **Bảo toàn Staging Pool (AC-15 Alignment)**:
   - Xóa bỏ việc tự động di chuyển file sang quarantine trong Stage 4; chỉ ghi nhận status FAIL.

### Giai Đoạn 4: Frontend Alignment & Integration Tests
1. **`src/frontend_app/src/components/MlAuditHub.jsx`**:
   - Fetch cấu hình `auto_promote_green` ban đầu từ `/api/autotrain/config`.
   - Hiển thị đúng trạng thái `waiting_approval` trên Stepper.
2. **Unit & Integration Tests**:
   - Viết bộ test `tests/unit/test_closed_loop_production_hardening.py` bao phủ toàn bộ 7 Gaps.
   - Chạy kiểm thử hồi quy toàn diện.
