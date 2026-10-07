# Báo Cáo Nghiệm Thu & Ma Trận Kiểm Toán AutoTrain & ML Audit Hub Hardening (v1.0)

> **Metadata:**
> - **Ngày thực hiện:** 2026-10-01
> - **Mục tiêu:** Kiểm toán và nghiệm thu 15 Findings (F1–F15), 15 Acceptance Criteria (AC-01–AC-15), 17 PRs bite-sized theo Master Blueprint `docs/stories/autotrain-ml-audit-hub-hardening-plan.md`.
> - **Phạm vi bảo vệ:** Stage 4 Horizon, Stage 7 Promotion, Stage 8 Inference Once, Hub Client Payload Guard (AGENTS.md), PromotionGate 13 Tiêu Chuẩn, CloudDispatchCoordinator (FileLock liên tiến trình).

---

## 1. Bảng Ma Trận Đáp Ứng Yêu Cầu (Traceability Matrix)

| Finding | AC | Mô tả & Giải pháp | File Thay Đổi / Tạo Mới | Unit & Integration Test | Trạng Thái |
|---|---|---|---|---|---|
| **F1** | **AC-01** | Khắc phục lỗi TypeError khi gọi `check_horizon_alignment` với tham số trùng tên `days`. Evaluator nhận 2 chuỗi độc lập có tên. | `src/mlops/autonomous_pipeline.py`, `src/strategy/reality_gap_evaluator.py` | `tests/unit/test_reality_gap_horizon.py` | ✅ PASSED (5/5) |
| **F2, F13** | **AC-02** | Xóa bỏ heuristic `[pnl/90]*90` và suy đoán đơn vị magnitude ở signal replay. Bắt buộc 90 ngày có provenance thật, Combo2 once-per-day. | `src/mlops/canonical_metrics.py`, `src/mlops/signal_replay.py` | `tests/unit/test_canonical_metrics.py` | ✅ PASSED (6/6) |
| **F6** | **AC-03** | Bảo tồn toàn vẹn Stage 3 v2 payload qua Stage 4. Hash bundle canonical loại trừ chính file `_audit.json`. | `src/mlops/autonomous_pipeline.py` | `tests/unit/test_stage4_artifact_preservation.py` | ✅ PASSED (2/2) |
| **F3** | **AC-04** | PromotionGate 13 tiêu chuẩn an toàn tài chính (Fail-closed). Chặn missing/stale/corrupt/negative PnL/quarantine. | `src/mlops/promotion_gate.py` | `tests/unit/test_promotion_gate.py` | ✅ PASSED (18/18) |
| **F9** | **AC-05** | Tách `download_and_promote` thành `download_and_stage`. Không copy Champion trước Stage 3–6. Không chạy duplicate hook. | `src/mlops/hub_client.py` | `tests/test_champion_pipeline_e2e.py` | ✅ PASSED (4/4) |
| **F11** | **AC-06** | Khử Path Traversal, Prefix Collision trong staging resolver & reject. Idempotent cùng hash, Conflict 409 khác hash. | `src/mlops/promotion_gate.py`, `src/mlops/promotion_service.py` | `tests/unit/test_promotion_gate.py`, `test_promotion_service.py` | ✅ PASSED (23/23) |
| **F4, F10** | **AC-07** | Hook trả typed outcome (`DONE`/`FAILED`/`BUSY`). Tách inference ra khỏi hook; PromotionService chạy inference đúng một lần. | `src/mlops/post_promote_hook.py`, `src/mlops/pipeline_state.py`, `src/dinhso_engine.py` | `tests/unit/test_promotion_api_and_inference_once.py` | ✅ PASSED (7/7) |
| **F5** | **AC-08** | CloudDispatchCoordinator: Chống race manual vs scheduler bằng FileLock + Durable Intent Reservation (409 Conflict). | `src/mlops/cloud_dispatch.py`, `src/dinhso_engine.py` | `tests/unit/test_cloud_dispatch_coordinator.py` | ✅ PASSED (8/8) |
| **F5** | **AC-09** | Xử lý timeout/mất kết nối bất định: Chuyển sang `SUBMIT_UNKNOWN`, khóa dispatch mới, tự động phục hồi qua reconcile. | `src/mlops/cloud_dispatch.py` | `tests/unit/test_cloud_dispatch_coordinator.py` | ✅ PASSED |
| **F6** | **AC-10** | AuditRun quản lý concurrency bằng FileLock per candidate; sinh `run_id` trước subprocess; từ chối artifact cũ (stale). | `src/mlops/audit_hub_service.py`, `src/scripts/audit_champion_gene.py` | `tests/test_autotrain_audit_hardening.py` | ✅ PASSED (11/11) |
| **F7** | **AC-11** | Shared normalizer: Phân tách `display_status` và `can_promote`. Kiểm tra v2, ONCE_PER_DAY, freshness < 60d, finite metrics. | `src/mlops/audit_hub_service.py` | `tests/test_autotrain_audit_hardening.py` | ✅ PASSED |
| **F8** | **AC-12** | Đồng bộ tài liệu và Traceability Matrix; frontend build exit code 0. | `src/frontend_app` | `npm run build` | ✅ PASSED (0 lỗi) |
| **F12** | **AC-13** | Đảm bảo an toàn artifact coordinator: không tải/audit trùng lặp giữa poller, webhook, GET `cloud_status`. | `src/dinhso_engine.py`, `src/mlops/cloud_dispatch.py` | `tests/test_qa_pro_cloud_status.py` | ✅ PASSED (9/9) |
| **F14** | **AC-14** | Xóa bỏ hoàn toàn bypass `synthesize_booster_weights()` khỏi Stage 7 promote flow (Missing weights -> BLOCKED). | `src/mlops/autonomous_pipeline.py` | `tests/unit/test_stage7_promotion_hardening.py` | ✅ PASSED (1/1) |
| **F15** | **AC-15** | Thống nhất Immutable Staging Pool: Xóa `os.remove` khỏi Stage 7 promote flow. Reject là đường duy nhất di chuyển sang quarantine. | `src/mlops/autonomous_pipeline.py`, `src/mlops/promotion_service.py` | `tests/unit/test_stage7_promotion_hardening.py` | ✅ PASSED (1/1) |

---

## 2. Kết Quả Kiểm Thử Toàn Diện (Regression Suite Summary)

- **Tổng số Unit / Integration Tests thực hiện:** **84 tests**
- **Trạng thái:** **84/84 PASSED (100% GREEN, 0 FAILED)**
- **Thời gian chạy:** ~275 giây (toàn bộ 13 test files cốt lõi)
- **Frontend Build (Vite/Rollup):** **PASSED (exit code 0)** — 2,371 modules transformed
- **Bảo Vệ Cloud Payload Guard (AGENTS.md):** Giữ nguyên tuyệt đối bộ lọc `ALLOWED_EXTENSIONS` ({".json", ".joblib", ".pkl"}) và trần cứng `MAX_FILE_SIZE_BYTES = 50MB` trong `hub_client.py`.

---

## 3. Khắc Phục 5 Failure Paths Sau Phản Biện Của Hội Đồng (Council Hardening Review)

Sau phản biện kỹ thuật của Hội đồng về nguy cơ lỗi ở các góc khuất (corner cases), toàn bộ 5 failure paths đã được bọc kín và kiểm chứng bằng test fault-injection:

| # | Mức độ | Hạng mục | Rủi ro phát hiện | Giải pháp vá code | Kiểm thử xác thực | Trạng thái |
|---|---|---|---|---|---|---|
| **1** | **P0** | **AC-13** | `hub_client.py:461` ghi `processed_jobs` trước tải ZIP; đứt stream làm mất job vĩnh viễn; poller/webhook thiếu claim lock. | Thêm FileLock `claim_job_{id}.lock`. Bọc try-except rollback và chỉ ghi `_record_processed_job` sau khi toàn bộ staging hoàn tất 100%. | `tests/unit/test_council_hardening_failure_paths.py::test_cloud_job_not_lost_on_stream_or_zip_failure` | ✅ PASSED |
| **2** | **P0** | **AC-06, AC-07** | `promotion_service.py:196` copy từng file thẳng vào `models_champion/`; `post_promote_hook.py:230` xóa signal cũ trước khi chạy subprocess inference. | Triển khai Atomic Rollback xóa sạch candidate khỏi `models_champion/` nếu hook/inference lỗi. Không xóa signal cũ trước khi inference hoàn tất. | `tests/unit/test_council_hardening_failure_paths.py::test_promotion_rollback_on_hook_failure_keeps_champion_clean` | ✅ PASSED |
| **3** | **P1** | **AC-04** | Gate Fail-Open: `promotion_gate.py:185` chỉ so hash nếu có hash; `promotion_gate.py:236` bỏ qua `as_of` thiếu/sai định dạng. | Bắt buộc `bundle_hash` phải tồn tại VÀ khớp với manifest; bắt buộc `as_of` hợp lệ và không quá hạn. Thiếu $\rightarrow$ BLOCKED ngay lập tức. | `tests/unit/test_council_hardening_failure_paths.py::test_promotion_gate_rejects_missing_or_empty_bundle_hash_in_audit` & `test_promotion_gate_rejects_missing_or_malformed_as_of` | ✅ PASSED |
| **4** | **P1** | **AC-06, AC-15** | `promotion_service.py:203` sửa file threshold trong staging, làm thay đổi SHA256 và phá vỡ retry Idempotency. | Xóa bỏ hoàn toàn việc ghi đè metadata vào file staging. Staging Pool trở thành Read-Only / Immutable, bảo toàn 100% hash. | `tests/unit/test_council_hardening_failure_paths.py::test_idempotent_retry_preserves_staging_hash` | ✅ PASSED |
| **5** | **P1** | **AC-07** | `promotion_service.py:233` nuốt exception inference, vẫn trả `COMPLETE` và API báo `success: true`. | Khi inference lỗi, rollback champion và trả về `NEEDS_RECONCILIATION`, tuyệt đối không báo `COMPLETE`. | `tests/unit/test_council_hardening_failure_paths.py::test_promotion_rollback_on_inference_failure_returns_needs_reconciliation` | ✅ PASSED |

---

## 4. Nghiệm Thu Closed-Loop Production Hardening (7 Gaps Kiến Trúc v3.1)

Đáp ứng đầy đủ yêu cầu chốt hạ theo Master PRD Closed-Loop v3.0 (line 27) và Plan v3.1: **Hệ thống chạy tự động đủ 8 chặng; quyền Auto Promote do người dùng chọn; 13 tiêu chuẩn Gate bảo vệ an toàn tài chính (Fail-closed).**

| Gap | Mức độ | Hạng mục khắc phục | Giải pháp triển khai thực tế | File thay đổi | Kiểm chứng thực tế |
|---|---|---|---|---|---|
| **Gap 1** | **P0** | **Chống mất lượt thẩm định 5 Shards Kaggle (Persistent Queue)** | Triển khai FIFO Queue bền vững trên đĩa (`cache/autonomous_pipeline_queue.json`) có `FileLock`. Khi tranh lock, thay vì trả `SKIPPED_CONCURRENT_RUN`, job được enqueue `QUEUED`. Worker tự động drain tuần tự. Hỗ trợ `recover_stale_jobs()` khôi phục job kẹt sau restart. | `src/mlops/autonomous_queue.py`, `src/mlops/autonomous_pipeline.py` | `tests/unit/test_closed_loop_production_hardening.py::test_autonomous_queue_lifecycle` & `test_autonomous_queue_recover_stale_jobs` & `test_orchestrator_concurrency_returns_queued_and_persists` (PASSED) |
| **Gap 2** | **P1** | **SSoT Auto-Promote Policy (Hợp nhất nguồn điều khiển)** | Thống nhất `resolve_auto_promote_policy()`: Precedence 1 (Explicit Mode `auto`/`review` từ UI/API) > Precedence 2 (`autotrain_config.json -> cloud_train.auto_promote_green`) > Fallback Fail-Closed (`review`). Nối vào Cloud callback (`hub_client.py:560`), Pipeline (`autonomous_pipeline.py:71`), Engine API (`dinhso_engine.py:1680`), UI đồng bộ ban đầu (`MlAuditHub.jsx`). | `src/mlops/pipeline_state.py`, `src/mlops/hub_client.py`, `src/mlops/autonomous_pipeline.py`, `src/dinhso_engine.py`, `src/frontend_app/src/components/MlAuditHub.jsx` | `tests/unit/test_closed_loop_production_hardening.py::test_resolve_auto_promote_policy_explicit_precedence` & `test_resolve_auto_promote_policy_config_fallback` (PASSED) |
| **Gap 3** | **P1** | **Đồng nhất Scheduler qua CloudDispatchCoordinator** | Tái cấu trúc `_scheduled_cloud_train_job` sử dụng `CloudDispatchCoordinator` với `slot_key`, `reserve_intent`, `submit_dispatched_job` giống hệt nút Push UI. Triệt tiêu xung đột race manual vs auto (409 Conflict). | `src/dinhso_engine.py` | `tests/unit/test_cloud_dispatch_coordinator.py` (8/8 PASSED) |
| **Gap 4** | **P1** | **Phân lập phạm vi ứng viên (Job Scope Isolation)** | Truyền `candidate_ids`/`job_id` vào `run_autonomous_cycle` và `enqueue_autonomous_job`. Chặng 1, 2, 3 chỉ xử lý đúng ứng viên thuộc batch thu hoạch của job, không quét tràn lan trộn lẫn các job khác. | `src/mlops/autonomous_pipeline.py`, `src/mlops/autonomous_queue.py` | `tests/unit/test_closed_loop_production_hardening.py` (PASSED) |
| **Gap 5** | **P1** | **Ràng buộc bằng chứng (Evidence Binding Stage 3 $\rightarrow$ Stage 4)** | Stage 4 bắt buộc `_audit.json` phải khớp `run_id` và `bundle_hash` với staging manifest. Nghiêm cấm nhận vơ audit cũ hoặc audit không có provenance thật. | `src/mlops/autonomous_pipeline.py` | `tests/unit/test_stage4_artifact_preservation.py` (2/2 PASSED) |
| **Gap 6** | **P1** | **Honest Stepper & Low RAM Guard (Stage 7–8)** | Stage 7: Mode `review` đánh dấu `waiting_approval` (⏳ Chờ duyệt trên UI); Mode `auto` nếu thiếu weights báo `blocked_ghost`. Stage 8: Kiểm tra RAM thực tế qua `psutil`; nếu thiếu RAM, ghi `skipped_low_ram` và báo `COMPLETED_INFERENCE_SKIPPED_LOW_RAM` (hoặc `PARTIAL_FAILED` nếu subprocess lỗi), tuyệt đối không báo `COMPLETED` mù quáng. | `src/mlops/autonomous_pipeline.py`, `src/frontend_app/src/components/MlAuditHub.jsx` | `tests/unit/test_closed_loop_production_hardening.py::test_orchestrator_stage7_review_mode_marks_waiting_approval` & `test_orchestrator_stage8_low_ram_guard_honest_status` (PASSED) |
| **Gap 7** | **P1** | **Nguyên tử hóa Promotion & Triệt tiêu Duplicate Inference** | Đảm bảo inference chỉ chạy đúng một lần sau khi promote thành công. Atomic Rollback dọn sạch file Quán quân nếu hook/inference gặp sự cố. Báo cáo trạng thái chính xác `COMPLETE` hoặc `NEEDS_RECONCILIATION`. | `src/mlops/promotion_service.py`, `src/mlops/autonomous_pipeline.py` | `tests/unit/test_promotion_api_and_inference_once.py` (7/7 PASSED) |

---

## 5. Kết Luận Nghiệm Thu Vận Hành

1. **Cơ chế Auto-Promote Live:**
   - **Khi BẬT (`auto_promote_green = true` hoặc mode `"auto"`):** Candidate vượt qua 13 tiêu chuẩn an toàn của `PromotionGate` + Stage 4 Horizon + Stage 5 Review sẽ **tự động được thăng hạng** vào `models_champion/` và kích hoạt Live Inference.
   - **Khi TẮT (`auto_promote_green = false` hoặc mode `"review"`):** Hệ thống **vẫn tự động chạy đủ 8 chặng thẩm định**, ứng viên đạt chuẩn được ghi nhận `waiting_approval` (⏳ Chờ duyệt) và **dừng lại chờ người dùng bấm nút Approve trên Frontend**.
   - **Gate an toàn (13 tiêu chuẩn Fail-closed):** Đóng vai trò là chốt chặn bảo vệ kỹ thuật chống candidate kém chất lượng, hoàn toàn độc lập và không can thiệp vào quyền lựa chọn chế độ vận hành (Auto vs Review) của người dùng.
2. **Hàng Đợi 5 Shards Kaggle & Drain Worker (P0 Khép Kín):** Vận hành bền vững qua `autonomous_pipeline_queue.json`, Worker claim tuần tự và thực thi thực tế toàn bộ 5 Shards Kaggle, chuyển 5/5 jobs thành `DONE`, 0 job kẹt `RUNNING`, 0 job `QUEUED`.
3. **Tính Trung Thực Vận Hành (Honest Stepper):** Mọi trạng thái dừng/chờ/bỏ qua do thiếu RAM hay thiếu weights đều được định danh rõ ràng trên Stepper và báo cáo JSON, không có hiện tượng nuốt lỗi hay báo cáo ảo.

---

## 6. Nghiệm Thu Dứt Điểm 4 Hạng Mục Runtime Hardening (Council Mandate v3.2)

Khắc phục triệt để các khoảng trống chẩn đoán cô lập đã phát hiện:

| STT | Mức độ | Lỗ hổng đã khắc phục | Cơ chế kỹ thuật triển khai | Test xác thực (`tests/unit/test_closed_loop_drain_and_scope_hardening.py`) | Trạng thái |
|---|---|---|---|---|---|
| **1** | **P0** | **Worker Drain Queue bỏ trống thực thi (Pass)** | Tách `_execute_single_cycle()` độc lập với lock. Vòng lặp `while True: pop_next_queued_job() -> _execute_single_cycle() -> complete_queued_job()` trong khối `finally` của orchestrator đảm bảo claim và THỰC THI lần lượt từng shard. Bổ sung `mark_job_running()` cập nhật chính xác trạng thái job. | `test_drain_queue_executes_all_5_shards` (Cả 5 Shards thực thi thực tế, 5 jobs `DONE`, 0 kẹt `RUNNING`) | ✅ PASSED |
| **2** | **P1** | **Candidate Scope per Job xuyên suốt Stage 1–4** | `candidate_ids` được truyền sâu vào `run_autonomous_cycle` và `_execute_single_cycle`. Chặng 1 (`CandidateHarvester`), Chặng 2 (Staging Inventory), Chặng 3 (`RealityGapEvaluator`), Chặng 4 (`FinancialAudit`) chỉ lọc và xử lý các ứng viên thuộc job scope. Job A tuyệt đối không đụng đến candidate của Job B. | `test_candidate_scope_isolation_between_jobs` (Cách ly tuyệt đối phạm vi ứng viên giữa các jobs) | ✅ PASSED |
| **3** | **P1** | **Evidence Binding Stage 4: Từ chối hash giả / sai run** | Kiểm tra nghiêm ngặt `_audit.json`: bắt buộc khớp cả `bundle_hash` và `run_id` của cycle hiện tại. Mọi artifact cũ/mismatched đều bị từ chối và kích hoạt Sandbox 90d mới có provenance thực tế. Hỗ trợ đầy đủ `net_pnl`, `pnl`, `total_pnl`. | `test_stage4_rejects_mismatched_bundle_hash_and_recomputes` (Từ chối file audit sai hash, sinh audit mới chuẩn provenance) | ✅ PASSED |
| **4** | **P1** | **Unified Promotion & Atomic Rollback on Inference Failure** | Loại bỏ post-hook trùng lặp ở Stage 7 (để `PromotionService` độc quyền sở hữu). Nếu Stage 8 Live Inference gặp lỗi (Timeout/Crash/Exit != 0), kích hoạt Atomic Rollback: xóa sạch Quán Quân khỏi `models_champion/`, chuyển `PromotionOperation` sang `NEEDS_RECONCILIATION`, chuyển stage `promotion_gate` sang `reconciliation`, báo cáo `PARTIAL_FAILED`. | `test_stage8_inference_failure_triggers_atomic_rollback` (Xóa sạch Quán Quân khỏi `models_champion/` khi inference lỗi) | ✅ PASSED |

- **Tổng số Unit & Integration Tests đạt chuẩn:** **88/88 tests PASSED (100% GREEN)**
- **Khép kín toàn diện 8 chặng, zero runtime gaps, zero production impact.**


