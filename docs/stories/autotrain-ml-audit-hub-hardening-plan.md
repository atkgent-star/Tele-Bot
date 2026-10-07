# AutoTrain Manager & ML Audit Hub — Implementation Plan

**Trạng thái:** Implementation-ready cho phát triển/test cô lập; **chưa được phép bật auto-promote Live** trước release gates ở mục 12. **Ngày khởi tạo:** 2026-09-30. **Cập nhật lần 3 (Hội đồng ABI thẩm định):** 2026-10-01 — xác nhận 15 findings; khóa cứng Cloud Payload Guard (AGENTS.md) và FileLock `cache/promotion.lock` chống race condition.
**Mục tiêu:** AutoTrain Manager tự dispatch, theo dõi và tiếp nhận Cloud job chính xác; ML Audit Hub thẩm định thực chất 8 chặng; mọi đường promote/serving dùng cùng chứng cứ và fail-closed. Đây là kế hoạch, không phải bằng chứng các bug đã sửa. Agent chỉ sửa code/test trong môi trường cô lập; không gửi Cloud job thật, promote Champion thật hay ghi/repair dinhso.db production khi thực hiện plan.

## 1. Findings đã xác minh

| ID | Ưu tiên | Finding / tác động | Vùng code |
|---|---|---|---|
| F1 | P0 | Stage 4 gọi check_horizon_alignment(cand_base, holdout_pnls, days=90), trong khi chữ ký là (model_name, days, holdout_daily_pnls). days bị truyền hai lần gây TypeError; pipeline catch lỗi rồi tiếp tục nên horizon gate bị skip. | src/mlops/autonomous_pipeline.py:188-193; src/strategy/reality_gap_evaluator.py:786 |
| F2 | P0 | Thiếu daily series thì tạo [pnl/90] * 90. Tổng PnL lặp lại không phải daily observations, không hợp lệ cho bootstrap CI/PASS. | src/mlops/autonomous_pipeline.py:187; src/strategy/reality_gap_evaluator.py:795-804 |
| F3 | P1 | Autonomous/API/cloud/UI promotion chưa có một gate chung được bảo đảm; audit missing/corrupt/stale, sai candidate/version/settlement/quarantine phải bị chặn server-side. Modal không được bypass bảng. | src/mlops/autonomous_pipeline.py; promote API trong src/dinhso_engine.py; src/mlops/hub_client.py; src/mlops/model_registry.py; MlAuditHub.jsx |
| F4 | P1 | Stage 7 chỉ warning khi run_post_promote_hook_locked lỗi nhưng có thể vẫn báo promote thành công. | src/mlops/autonomous_pipeline.py:526-531; src/mlops/post_promote_hook.py |
| F5 | P1 | Cloud manual/scheduler race, thiếu validate job/shard IDs, persist failure có thể không thành API failure, timeout/retry có nguy cơ job trùng/mất tracking. | src/dinhso_engine.py; src/mlops/hub_client.py; AutoTrainManager.jsx |
| F6 | P2 | Manual/daily/post-promote audit cần state concurrency-safe; exit code 0 không đủ nếu output cũ/sai candidate/hash. | src/pipeline/daily_champion_auditor.py; src/mlops/audit_hub_service.py |
| F7 | P2 | UI/report phải khớp production_safe, freshness và backend state; phân biệt done/skipped/blocked/failed. | audit_hub_service.py; MlAuditHub.jsx; AutoTrainManager.jsx |
| F8 | P2 | Checklist/master plan chưa đồng bộ evidence; Cloud AutoTrain PRDs mâu thuẫn sharding/dispatch. | docs/stories/sprint55-ml-audit-hub-master-plan.md; docs/planning/cloud-autotrain-manager-prd.md; docs/planning/prd-autotrain-closed-loop-v3.md |
| F9 | P0 | Cloud download_and_promote copy vào models_champion và chạy hook trước khi autonomous Stage 3–8 audit; có thể promote/hook hai lần. | src/mlops/hub_client.py:599-659 |
| F10 | P1 | Hook nuốt lỗi bằng break/return None, wrapper reload bất kể kết quả; hook đã có inference nhưng autonomous Stage 8 lại spawn inference. | src/mlops/post_promote_hook.py:291-352; src/mlops/autonomous_pipeline.py:580-647 |
| F11 | P1 | Promote/reject API nhận candidate_id thô, dùng prefix glob; promote copy/move file trước gate/commit và có thể retire Champion cũ trước khi candidate mới sẵn sàng. | src/dinhso_engine.py:2344-2357,2415-2424,2538-2552,2613-2635 |
| F12 | P0 | Poller, GET cloud_status, webhook và run_post_training đều có thể kích hoạt cùng artifact; processed_jobs được ghi **trước** khi tải/giải nén, chỉ rollback khi HTTP request lỗi. ZIP/staging lỗi có thể mất job vĩnh viễn; Hub terminal bị hiển thị như Champion ready. | src/mlops/hub_client.py:426-494; src/dinhso_engine.py:773-824,1894-1922,2792-2828; src/scripts/run_post_training.py:88-96 |
| F13 | P0 | signal_replay biến actual_pnl=NULL thành 0 và suy đơn vị kVND/VND bằng magnitude; daily series/audit có thể sai PnL mà trông hợp lệ. | src/mlops/signal_replay.py:95-115 |
| F14 | P1 | Stage 7 autonomous_pipeline.py tự động chạy synthesize_booster_weights() khi candidate thiếu weights, rồi promote model chưa qua sandbox 90 ngày. Đây là bypass ngầm cho gate "Unknown weights → BLOCKED". | src/mlops/autonomous_pipeline.py:490-501 |
| F15 | P2 | autonomous_pipeline.py Stage 7 xóa file staging sau promote (os.remove) nhưng hub_client.py giữ nguyên staging với comment "Staging = hồ sơ kiểm định lịch sử". Hai luồng có policy staging ngược nhau, vi phạm Immutable Staging Pool. | src/mlops/autonomous_pipeline.py:518-522 vs src/mlops/hub_client.py:610-613 |

Khung 8 chặng đã hiện diện (train/harvest, staging, Reality Gap 90d, financial audit, report, Telegram, promotion, live inference), nhưng stage UI không chứng minh gate đã thực thi đúng.

## 2. Quyết định triển khai, nguồn sự thật và guardrails

- **SSoT nghiệp vụ:** docs/planning/prd-autotrain-closed-loop-v3.md là contract cho closed loop 8 chặng, scheduler và 5-shard monitor; docs/planning/cloud-autotrain-manager-prd.md chỉ làm nguồn cho form input/validation, không được lấn quyền Hub shard tracking. Đối chiếu requirement ID của cả hai tại T5.1; nếu owner không chấp nhận phân quyền này, dừng merge phần UI/cloud, không tự sửa PRD.
- **Gate Live hiện hữu:** audit_version chính xác v2, as_of hợp lệ và không quá 60 ngày theo model_registry.py; Combo2 bắt buộc settlement_version ONCE_PER_DAY; production_safe đúng Boolean true; status PASS; PnL VND kiểm toán > 0; quarantine luôn chặn. WARN chỉ được xem xét trong review/shadow, không auto-promote. Không dùng số PnL trong tên file/gene làm chứng nhận. Nếu policy theo model family khác chưa được định nghĩa, trả POLICY_UNSET/BLOCKED; không tự bịa ngưỡng sample/CI.
- **90 ngày và provenance:** daily observations phải là các ngày draw có thật, theo thứ tự, gắn source/window/hash và settlement; ngày có draw nhưng không giao dịch là PnL 0, ngày thiếu draw không được giả 0. Lab/OOS points, kVND và Sandbox VND phải tách trường. Phải có hai chuỗi độc lập hợp lệ để so horizon; không dùng cùng một ledger ở hai vế.
- **Promotion SSoT:** một PromotionService backend sở hữu eligibility, commit, hook và activation. Cả autonomous, manual API, Cloud callback/download đều gọi service; UI không tự quyết. Cloud artifact chỉ được đưa vào staging trước audit, tuyệt đối không copy vào Champion trước Stage 3–4. auto_promote_green=true hiện là yêu cầu *xin promote sau audit*, không phải quyền bỏ audit.
- **Lifecycle:** STAGED → AUDITING → BLOCKED hoặc ELIGIBLE → PROMOTING → POSTHOOK_PENDING → READY_FOR_INFERENCE → COMPLETE. Copy/hook/inference lỗi → NEEDS_RECONCILIATION; Champion cũ còn phục vụ đến COMPLETE. Cùng candidate_id + bundle_hash gọi lại là idempotent; cùng ID nhưng khác hash là CONFLICT, không ghi đè.
- **Inference ownership:** tách inference ra khỏi post-promote hook. Hook chỉ chạy governance/refresh/export/CIO/quarantine; PromotionService chạy inference đúng một lần sau hook COMPLETE. Runner nội bộ được nạp **chỉ bundle candidate có manifest/hash đã xác thực ở READY_FOR_INFERENCE**, không đi qua fallback Live chung; tín hiệu mới được tạo vào vùng tạm rồi xác nhận trước commit. Autonomous Stage 8 theo dõi/chạy bước này qua service, không spawn subprocess thứ hai. API/Cloud đi qua cùng workflow nền; serving/reload chung chỉ sau activation COMPLETE.
- **Control state:** dùng state store bền vững riêng cho Cloud/promotion/audit (không dùng dinhso.db), ghi atomic và khóa liên tiến trình. Triển khai và test cho single-host/shared filesystem trước; nếu deployment multi-host hoặc filesystem không bảo đảm lock/atomic replace, auto-dispatch/auto-promote fail-closed đến khi có central store. Không coi biến RAM CLOUD_DISPATCH_IN_PROGRESS là khóa.
- **Khóa Promotion:** PromotionService bắt buộc dùng FileLock liên tiến trình (`cache/promotion.lock`) độc lập với dispatch lock để tuần tự hóa toàn bộ chuỗi: audit re-validation → staging verify → retire champion cũ → commit champion mới → activation; loại bỏ hoàn toàn race giữa UI Promote, Autonomous Pipeline và Cloud Promote.
- **Bảo vệ Payload Cloud Train (Critical Rule AGENTS.md):** Tuyệt đối không xóa bỏ hay nới lỏng bộ lọc `ALLOWED_EXTENSIONS` ({".json", ".joblib", ".pkl"}), `FORBIDDEN_EXTENSIONS` ({".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}), và hard cap `MAX_FILE_SIZE_BYTES = 50MB` trong `_export_staging_package()` (`hub_client.py`). Tuyệt đối không bao giờ đóng gói `models_staging/`, `cache/features/` hay `*.jsonl` vào ZIP tải lên Kaggle (chống tái phát lỗi Kaggle REJECTED / HTTP 408).
- **Hub uncertainty:** ưu tiên Hub idempotency key + lookup theo key/job ID; nếu Hub không hỗ trợ, timeout/response mơ hồ chuyển SUBMIT_UNKNOWN và chặn retry tự động, yêu cầu reconcile từ Hub/operator. Không đánh dấu FAILED theo tuổi file rồi bắn lại. Không tự khẳng định exactly-once từ local lock.
- **Không trong scope:** đổi payout, huấn luyện lại model, bỏ quarantine Combo2, thay ngưỡng tài chính, sửa DB production hoặc xóa artifact cũ. Mọi test dùng tmp_path/in-memory DB, mock Hub/Telegram/inference; mọi hoạt động live chỉ trong release gate riêng.

## 3. Phase 0 — Khóa contract trước khi code hành vi (P0)

1. **T0.1:** Lập caller map với endpoint POST /api/pipeline/train_cloud, scheduler _check_cloud_train_schedule, cloud webhook/poller, download_and_promote, autonomous Stage 7–8, POST /api/pipeline/promote-candidate, reject-candidate, registry/load-model, manual/daily/post-hook audit. Mỗi hàng: input → gate → side effect → output/state. Test inventory bằng grep/call graph; không bỏ đường nền.
2. **T0.2:** Chụp baseline: config auto_promote_green hiện true, CLOUD_STATE_FILE hiện cloud_job_state.json, hook stage inference hiện có, test endpoint FAIL hiện chỉ kiểm tra candidate 404. Ghi rõ file/line, giữ nguyên thay đổi user đang có trong src/dinhso_engine.py.
3. **T0.3:** Tạo contract typed/schema cho AuditEvidence, CandidateBundleManifest, PromotionVerdict, PromotionOperation, CloudDispatchIntent và AuditRun; định nghĩa reason_code ổn định, state transitions hợp lệ, trường audit bắt buộc. Test serialization/invalid payload trước sửa endpoint.
4. **T0.4:** Owner/deployment xác nhận bằng biên bản: single-host hay multi-host; Hub hỗ trợ idempotency/lookup không; min sample theo từng family; freshness khác 60 ngày nếu có; WARN manual exception có được phép không. Mặc định triển khai an toàn: không có quyết định → Live BLOCKED, nhưng vẫn cho phép code/test/shadow. Không coi đây là permission để gọi Hub thật.
5. **T0.5:** Chốt thao tác copy bundle/reconcile có thể phục hồi: giữ staging bất biến, không retire Champion cũ trước COMPLETE, không delete trong lỗi; nếu cần thay đổi format state/store thì có migration và rollback read-only cho file cũ.

**Exit gate P0:** caller map đủ; schema/reason/state được test; owner/deployment decisions được ghi hoặc fail-closed rõ; chưa có side effect production.

## 4. Phase 1 — Sửa Stage 4 và audit evidence (P0)

**Files:** src/mlops/autonomous_pipeline.py, src/strategy/reality_gap_evaluator.py, src/scripts/audit_champion_gene.py, src/mlops/signal_replay.py; test trong tests/test_autonomous_pipeline.py và test audit v2 hiện hữu.

1. **T1.1 — red test + signature:** Spy xác nhận Stage 4 gọi check_horizon_alignment bằng tham số có tên, không truyền days hai lần. Sửa signature/call cùng lúc; exception phải thành HORIZON_ERROR/BLOCKED, không chỉ logger.debug.
2. **T1.2 — nguồn hai chuỗi:** Tạo adapter trả danh sách {date, pnl_vnd, source, snapshot_hash} cho (a) Sandbox 90 ngày từ model predictions + draw/prize contract và (b) holdout OOS có provenance riêng. Pre-promote candidate mới không được đòi live table_model_signals vốn chưa có; db_replay chỉ cho Champion đã có tín hiệu và đúng model. OOS JSONL chỉ dùng khi header/settlement/date/hash hợp lệ; tổng PnL gene/log không phải chuỗi ngày. Kiểm ranh giới train_end < mỗi ngày holdout/sandbox để chặn leakage.
3. **T1.3 — daily aggregation:** Tính PnL từ ledger ticket theo date, ONCE_PER_DAY cho Combo2, khớp sum(ticket.pnl_vnd)=ledger.total_pnl (sai số làm tròn theo contract, không tự nới). Điền PnL 0 chỉ cho draw date đã xác thực nhưng không có lệnh; signal actual_pnl=NULL là UNKNOWN, không phải 0. Bỏ hoàn toàn heuristic nhân 1000 theo độ lớn ở signal_replay; unit phải đến từ schema/metadata hoặc BLOCKED. Duplicate date, thiếu draw, sai timezone, NaN/Inf, points/kVND trộn VND → NOT_EVALUABLE. Cấm [total_pnl/90]*90.
4. **T1.4 — horizon contract:** Evaluator nhận **hai chuỗi tường minh**, không tự đọc signal_replay của model mới và không trả within_ci=True khi một vế rỗng. **Xác nhận code 2026-10-01:** reality_gap_evaluator.py:803 hiện đang `return {"within_ci": True}` khi cả hai vế rỗng — phải sửa thành trả NOT_EVALUABLE. Kết quả có status PASS/FAIL/NOT_EVALUABLE, CI, n_days mỗi vế, source/hash/window; bootstrap có seed inject được cho test. Không đủ sample theo policy được duyệt hoặc hai vế không độc lập → NOT_EVALUABLE; không bootstrap, không allowlist.
5. **T1.5 — 8 metrics:** Dùng một canonical calculator cho Net PnL VND, Win Rate, n_trades, Max DD VND, required capital VND, turnover VND, turnover ROI %, capital ROE %. So Lab/OOS với Sandbox qua mapping đơn vị rõ; không default cost=1000, capital hay PnL=0 khi field bắt buộc thiếu. Test ledger nhỏ tính tay, ngày hòa/lỗ, zero trade, Combo2 once-per-day, allocator; assert từng field và delta.
6. **T1.6 — artifact v2:** Stage 4 phải enrich/preserve full Stage 3 v2 payload, không ghi đè bằng dict hẹp từ DB/OOS wrapper. Ghi candidate_id, bundle_hash/model_hash/gene_hash, run_id, audit_source/simulation_source, audit_version, settlement_version, units, as_of/window_start/window_end, sample_days/active_days/n_trades, data_snapshot_hash, payout_config_hash, ledger.tickets, 8 metrics, deltas, horizon_alignment, status, production_safe, reason_codes. Hash bundle **không bao gồm chính audit file**. Validate finite/required fields, quarantine và final verdict **trước** atomic write. Report/UI đọc đúng artifact cuối; ghi thất bại → audit FAILED.
7. **T1.7 — no-data/failure matrix:** DB replay thiếu → thử OOS/backtest hợp lệ; cả hai không có → NOT_EVALUABLE. Sai header/hash, replay crash, horizon crash, missing draw, bad settlement, empty metric → BLOCKED với reason riêng; không được PASS hoặc vào allowlist. Test Stage 4 status và JSON artifact cùng verdict.

**Exit gate P1:** candidate có evidence thật đi được toàn Stage 4; candidate thiếu evidence fail-closed; không có PnL/CI tổng hợp giả, không có TypeError bị nuốt.

## 5. Phase 2 — Shared promotion gate và hậu promote (P1)

**Files:** thêm src/mlops/promotion_gate.py và src/mlops/promotion_service.py; sửa src/mlops/model_registry.py, src/mlops/autonomous_pipeline.py, src/mlops/hub_client.py, src/mlops/post_promote_hook.py, src/mlops/pipeline_state.py, src/dinhso_engine.py và UI.

1. **T2.1 — bundle identity:** Validate candidate_id từ catalog staging, cấm separator/.., glob metachar/control và path thoát staging. Liệt kê file theo manifest suffix chính xác, không prefix glob có thể lẫn candidate1/candidate10; hash canonical tên+bytes của weights/gene/threshold (không audit). Unknown/missing weights → BLOCKED, không synthesize hoặc copy trước eligibility. **F14 scope:** Bỏ hoàn toàn synthesize_booster_weights() khỏi Stage 7 promote flow (autonomous_pipeline.py:490-501); nếu muốn giữ synthesize thì phải re-audit từ Stage 3 sau khi synthesize, không promote ngay.
2. **T2.2 — shared validator:** promotion_gate.validate(manifest, audit, policy, quarantine, now) trả {eligible, status, reason_codes, audit_hash, bundle_hash}; status chỉ PASS + production_safe=true mới đủ Live. Audit missing/malformed/stale/v1/v3/wrong candidate/hash/settlement/units/non-finite/zero-or-negative-PnL/quarantine/POLICY_UNSET đều reject. Registry Live dùng cùng chính sách; shadow chỉ đọc, không có quyền promote.
3. **T2.3 — đổi thứ tự Cloud:** download_and_promote được tách thành download_and_stage + request audited promotion. Quality Gate ban đầu chỉ cho phép staging; sau staging mới chạy Stage 3–6 một lần theo job_id+bundle_hash. auto_promote_green chỉ gửi request tới PromotionService sau audit PASS; false vẫn audit/report và chờ người duyệt. Bỏ đường copy Champion/hook trực tiếp ở hub_client; các caller run_post_training/webhook/poller cũng phải đi qua cùng coordinator, không chạy autonomous cycle lặp nếu đã có cùng run.
4. **T2.4 — no mutation before gate:** Manual API, autonomous và Cloud đều revalidate dưới FileLock liên tiến trình (`cache/promotion.lock`) ngay trước side effect. Không copy weights Champion→staging, không move Champion cũ, không set already_promoted trước gate. Reject/chặn phải giữ nguyên hash/file count staging, Champion, quarantine config, DB signals và hook count.
5. **T2.5 — recoverable commit:** Copy bundle vào vùng chuẩn bị, verify hash từng file, rồi publish manifest/operation state; model loader không thấy bundle chưa COMPLETE. Collision cùng ID/khác hash → 409, cùng hash → trả operation cũ. Nếu copy dở/hook lỗi, giữ Champion cũ active, new bundle NEEDS_RECONCILIATION; không tự xóa hoặc retire Champion. Retire/switch pointer chỉ sau hook và inference sẵn sàng, có kiểm thử crash/restart từng checkpoint.
6. **T2.6 — hook result:** run_post_promote_hook(_locked) trả typed status DONE/FAILED/BUSY + failed_stage/reason; không swallow lỗi quan trọng. Tách stage inference khỏi hook; required stage failure không COMPLETE. Optional stage chỉ được WARN nếu policy chỉ rõ; mặc định required. Reload InferenceServer chỉ sau COMPLETE và không gọi nếu audit/quarantine/hook fail.
7. **T2.7 — inference once:** Service dùng idempotency key candidate bundle_hash + target draw date. Chạy sau governance hook, không chạy lại ở autonomous Stage 8. Runner nhận explicit candidate manifest/hash + operation token, chỉ cho phép READY_FOR_INFERENCE; đây **không phải** bypass cho API/serving. Tạo/validate replacement signals trước, commit swap trong một transaction rồi mới activation COMPLETE. Nếu RAM thấp, timeout, subprocess nonzero hoặc signal write fail → Stage 8 PENDING/FAILED (không done), Champion cũ vẫn active và signals cũ còn nguyên. Test DB tmp_path/in-memory.
8. **T2.8 — API/serving:** POST promote trả 202 {success:true, operation_id, status:POSTHOOK_PENDING} nếu accepted async; GET status trả canonical state/reason; input 400, missing 404, không eligible/conflict/đang xử lý 409, lỗi nội bộ 5xx. Không trả 200 “promoted” khi hook pending. **Tất cả đường load/fallback Live** trong model_inference.py và ModelRegistry phải kiểm audit + operation COMPLETE, không khôi phục unready file khi danh sách an toàn rỗng; ngoại lệ duy nhất là runner candidate-scoped ở T2.7. Champion cũ chưa có operation state chỉ được tương thích theo legacy-verified v2 audit/quarantine/freshness gate; không có bằng chứng thì NO_SAFE_MODEL.
9. **T2.9 — reject path:** Cùng candidate ID/bundle resolver cho POST reject-candidate; không dùng prefix glob, không xóa ngoài staging, không reject đang PROMOTING/COMPLETE. Test path traversal, wildcard, tên cùng tiền tố và symlink/reparse point.
10. **T2.10 — staging policy unification (F15):** Chốt Immutable Staging Pool làm policy duy nhất cho mọi luồng: autonomous Stage 7 (autonomous_pipeline.py:518-522) phải bỏ `os.remove(src)` sau promote; hub_client policy là chuẩn. Staging files không được xóa sau promote từ bất kỳ đường nào; chỉ xóa khi explicit reject. Test: sau promote, tất cả staging files vẫn còn với hash nguyên vẹn.

**Exit gate P2:** một đường promote duy nhất; Cloud không promote trước audit; reject không side effect; một inference/activation; hook fail không success; Champion cũ không bị retire sớm.

## 6. Phase 3 — Cloud dispatch reliability (P1)

**Files:** thêm src/mlops/cloud_dispatch.py; sửa src/dinhso_engine.py, src/mlops/hub_client.py, src/frontend_app/src/components/AutoTrainManager.jsx; tests/test_autotrain_scheduler_retry.py.

1. **T3.1 — one coordinator:** Manual POST train_cloud và scheduler gọi cùng reserve→submit→track; state version 2 lưu ở cloud_job_state.json (migrate state cũ, giữ processed_jobs, last_dispatched_date, shard map và lịch sử qua mọi update). FileLock liên tiến trình + atomic replace; nếu shared FS không bảo đảm lock thì tắt auto trên deployment đó. Không dùng RAM flag như nguồn sự thật.
2. **T3.2 — durable intent:** Trong lock, kiểm tra mọi state active/unknown, tạo intent_key và persist RESERVED/SUBMITTING trước khi gọi Hub. Scheduler key theo ngày và slot Asia/Ho_Chi_Minh, không phát lần 2 cùng slot dù config đổi sau dispatch. Manual request có Idempotency-Key/request_id do UI sinh; lặp cùng key trả cùng intent/status, key khác khi đang active trả 409. Không persist được reservation → không gọi Hub.
3. **T3.3 — response contract:** Hub result phải là object; master_job_id/job_id và shard IDs là string nonblank, unique, danh sách shard không rỗng, không có ID mâu thuẫn. Với response hỏng sau submit, ghi SUBMIT_UNKNOWN, không coi là FAILED chắc chắn; API không trả success giả. _save_cloud_state phải raise/trả lỗi quan sát được, không log rồi im lặng.
4. **T3.4 — recovery:** Khi timeout, process crash sau submit, hoặc persist kết quả fail, giữ intent ở SUBMIT_UNKNOWN/SUBMITTING và reconcile theo Hub key/job ID. Nếu Hub có idempotency+lookup, dùng cùng key để query/retry có chứng cứ; nếu không, khóa dispatch mới và yêu cầu operator xác nhận job có tồn tại trước khi release. Tuyệt đối không auto-mark FAILED chỉ vì mtime > 6h, không blind retry mỗi phút.
5. **T3.5 — retry/clock:** Backoff có jitter/cap/cooldown chỉ cho lỗi đã biết là Hub không nhận request; trạng thái nhận không chắc chắn chỉ lookup. Timezone một nguồn Asia/Ho_Chi_Minh; test DST không áp dụng nhưng test crossing midnight, restart trước/sau lịch, misfire theo policy cấu hình.
6. **T3.6 — status/API/UI:** Tách hub_status (terminal train), artifact_status (WAITING/DOWNLOADING/STAGED/RETRYABLE_FAILED), audit_status và promotion_status; overall READY chỉ khi audited promotion COMPLETE. GET cloud_status/cloud-shards chỉ đọc snapshot/reconcile đã hoàn tất, **không trigger download**; trả canonical intent_id, reason_code, last_reconciled_at, shard IDs/status và đủ thông tin 5 thẻ. UI Push disabled cho RESERVED/SUBMITTING/SUBMIT_UNKNOWN/PENDING/RUNNING/NEEDS_RECONCILIATION. Không suy đoán COMPLETED_NEW_CHAMP từ Hub DONE/promoted flag.
7. **T3.7 — artifact coordinator:** Poller, webhook và run_post_training cùng enqueue shard completion vào một worker/claim liên tiến trình; sửa run_post_training để đọc shard map v2 đúng dạng dict. Claim theo job_id trước download, nhưng processed_jobs chỉ đánh dấu sau ZIP verify + safe extraction + staging commit thành công; lỗi HTTP/stream/ZIP/extract/harvest/copy để RETRYABLE_FAILED có reason và retry/reconcile sau restart. Tuyệt đối giữ nguyên bộ lọc Cloud Payload Guard (ALLOWED_EXTENSIONS + 50MB cap) trong hub_client.py không để staging artifacts rò rỉ vào payload upload. Không overwrite Optuna DB/cemetery/cache từ ZIP trước khi kiểm định artifact; mọi đường dẫn giải nén phải nằm trong sandbox artifact dir. Duplicate callback không tải/audit/hook hai lần.

**Exit gate P3:** race manual/scheduler và multi-process tối đa một submit/intent; crash/timeout không tự tạo job thứ hai; persistence failure không báo success; trạng thái UI phản ánh backend.

## 7. Phase 4 — Audit concurrency/freshness (P2)

**Files:** src/pipeline/daily_champion_auditor.py, src/mlops/audit_hub_service.py, src/mlops/post_promote_hook.py, src/dinhso_engine.py; tests/test_autotrain_audit_hardening.py.

1. **T4.1:** Manual, daily scheduler và post-promote gọi chung AuditRun service, lock theo candidate_id+bundle_hash; cùng run_id chạy lặp trả trạng thái cũ, run khác đang active thì queue/BUSY, không ghi đè artifact.
2. **T4.2:** State audit versioned + atomic write + FileLock; crash trong RUNNING thành INTERRUPTED/RETRYABLE qua reconcile, không tự coi PASS. Không dùng mtime của threshold hoặc file audit làm bằng chứng duy nhất.
3. **T4.3:** Auditor sinh run_id trước subprocess; audit output gắn run_id, candidate_id, bundle_hash, source, evaluated_at, audit_version, settlement_version. Exit code 0 chỉ thành SUCCESS nếu artifact mới đúng run/candidate/hash/schema và validate được; output cũ, partial, sai model, missing hoặc future timestamp → FAILED/RETRYABLE, không green.
4. **T4.4:** Shared normalizer trả display_status và eligibility riêng. PASS badge chỉ khi status=PASS, production_safe=true, v2, as_of còn hạn, family settlement đúng và hash khớp. STALE/UNCHECKED/WARN/NOT_EVALUABLE/QUARANTINED luôn không xanh; report, staging API và promotion gate dùng cùng ruleset.
5. **T4.5:** Bảo toàn re-audit Champion đang Live: kết quả FAIL mới lập tức chặn serving/quarantine qua policy hiện hữu, nhưng không dùng output lỗi/thiếu để xóa hoặc ghi đè audit v2 cũ; alert + trạng thái NEEDS_REVIEW có evidence. Test concurrent manual/daily/post-hook với tmp_path.

**Exit gate P4:** audit concurrent không lost update; exit 0/output stale không thành chứng nhận; UI/API/live dùng cùng eligibility.

## 8. Phase 5 — UI, docs, requirement evidence và rollout (P2)

1. **T5.1:** Áp dụng SSoT ở mục 2; viết bảng REQ-F/AC của hai PRD → code/API/test. Chỉ append link plan con vào master sau khi đọc toàn bộ master; ghi rõ superseded/exception mà không blind overwrite .brain, PRD hoặc master.
2. **T5.2:** Staging API trả eligibility {can_promote, status, reason_codes, audit_as_of, bundle_hash, operation_id}; table và modal cùng đọc verdict. Không dùng audit_status != FAIL hay WARN để tự bật Promote. Sau POST 202, UI polling operation, không xóa hàng staging trước COMPLETE.
3. **T5.3:** AutoTrainManager hiển thị reservation/unknown/reconcile, trạng thái từng shard và lý do chặn Push; không mặc định hiển thị toggle auto_promote_green là true khi backend không có policy. Stepper 8 chặng dùng pending/running/done/skipped/blocked/failed chính xác; Stage 7 POSTHOOK_PENDING không “done”, Stage 8 không “done” khi RAM skip/inference lỗi.
4. **T5.4:** Vitest/React Testing Library cho table-modal parity, 202 pending, 409 blocked, stale audit, cloud unknown và 8-step mapping. Build/lint; không chấp nhận test chỉ nhìn text/badge mà không kiểm hành động bị disable.
5. **T5.5:** Rollout feature flag: triển khai read-only audit + staging trước, chạy review/shadow với mock Hub rồi canary trên dữ liệu được owner duyệt. Chỉ bật auto-promote Live khi Phase 0–4, AC-01…AC-13 và owner signoff đạt; Combo2 vẫn quarantine theo plan riêng. Rollback tắt dispatch/auto-promote, giữ staging/Champion và state để reconcile; không xóa artifact hoặc sửa DB production.

## 9. Acceptance criteria và evidence contract

| AC / Finding | Pass condition có thể assert | Bằng chứng tối thiểu |
|---|---|---|
| AC-01 / F1 | Spy nhận hai chuỗi + keyword đúng; exception hoặc missing side không còn within_ci=True/PASS; Stage 4 blocked | unit evaluator + autonomous negative test |
| AC-02 / F2,F13 | 90 draw dates có provenance, PnL theo ledger; ngày không trade 0 nhưng signal PnL NULL/unknown và unit thiếu phải BLOCKED; không suy đơn vị theo magnitude, không [total/90]*90; nguồn OOS và Sandbox độc lập | fixture ledger tính tay, NULL/small-VND/large-kVND tests, hash/window/source asserts |
| AC-03 / F2,F6 | Tám metric và Lab-vs-Sandbox delta tái tính đúng VND, không dùng default cost/capital; final artifact v2 còn full hashes/version/units sau Stage 4 + quarantine | audit v2 fixture + artifact snapshot test |
| AC-04 / F3 | Cùng ma trận negative ở autonomous/manual/cloud/registry: missing, corrupt, stale, v1/v3, wrong ID/hash, wrong settlement, unsafe, WARN, quarantine, PnL≤0, nonfinite, POLICY_UNSET → reject; zero copy/move/hook/signal write | parametrized backend matrix + before/after file hashes |
| AC-05 / F9 | Cloud job chỉ stage; audit chạy trước promote; cùng job/bundle chạy lại không duplicate audit/promote/hook; auto_promote_green=false vẫn audit nhưng chờ duyệt | mock Hub E2E with call-order assertions |
| AC-06 / F11 | candidate_id traversal/glob/prefix collision/symlink bị chặn; copy failure giữ Champion cũ; same hash idempotent, changed hash conflict; reject không xóa ngoài staging | API tmp_path bundle tests |
| AC-07 / F4,F10 | Hook trả FAILED/BUSY/DONE thật; fail/pending không reload/serve; runner candidate-scoped được load READY_FOR_INFERENCE đúng hash, Live loader vẫn load Champion cũ; Stage 8 chỉ một inference; low RAM/error không COMPLETE và không mất signals cũ | hook fault-injection + serving DB tmp_path |
| AC-08 / F5 | Manual/scheduler concurrent + hai process cùng slot tối đa một submit; Hub IDs rỗng/trùng/sai kiểu và state-write fail không success; active state 409 | coordinator race/validation tests |
| AC-09 / F5 | Crash/timeout sau Hub accept → SUBMIT_UNKNOWN, restart vẫn chặn submit mới, reconcile cùng intent; Hub không lookup thì manual review, không blind retry | fake Hub accepted-then-timeout test |
| AC-10 / F6 | Manual/daily/post-hook đồng thời không mất state; exit 0 nhưng artifact cũ/wrong run/wrong hash/missing → FAILED/RETRYABLE; audit PASS thật phải đúng run/schema | audit runner tmp_path tests |
| AC-11 / F7 | Table/modal dùng cùng can_promote, không bật cho UNCHECKED/WARN/STALE; Cloud unknown disable Push; Stepper 8 chặng phân biệt done/skipped/blocked/failed và pending hook | Vitest RTL + API contract tests |
| AC-12 / F8 | Hai PRD được map requirement→file/test; master chỉ cập nhật evidence thật; shadow canary và owner signoff trước Live auto-promote; Combo2 giữ quarantine | docs diff + release checklist |
| AC-13 / F12 | Poller/webhook/GET/run_post_training cùng shard không duplicate; GET không mutation; HTTP/stream/ZIP/staging failure sau claim vẫn retryable sau restart; Hub DONE chưa phải Champion ready | fake Hub + fault injection từng checkpoint, state assertions |
| AC-14 / F14 | Stage 7 không chạy synthesize_booster_weights và promote ngay; candidate thiếu weights phải BLOCKED với reason MISSING_WEIGHTS_NOT_SYNTHESIZABLE; chỉ được synthesize nếu re-enter Stage 3 audit sau đó | autonomous_pipeline test: assert 0 promote khi thiếu weights + synthesize bị block |
| AC-15 / F15 | Staging files còn nguyên hash/count sau promote từ cả autonomous và hub_client; os.remove không được gọi trong promote path; reject là đường duy nhất được xóa staging | parametrized test: promote → assert staging files intact; reject → assert staging files removed |

**Negative matrix bắt buộc:** tạo candidate thật có threshold/weights/audit trong tmp_path; không dùng candidate không tồn tại để chứng minh audit FAIL. Với mọi reject, assert response reason_code, Champion/staging/quarantine-state hash không đổi, 0 hook, 0 inference, 0 signal DB writes. Positive case phải assert ordering và complete state chứ không chỉ HTTP success.

## 10. Verification plan

**Cô lập:** tmp_path cho staging/champion/control state/audit artifacts, SQLite in-memory hoặc tmp_path cho ModelSignal/DailyDraw; monkeypatch DB/session trước import có side effect. Hub/Telegram/subprocess inference/poller đều fake. Không chạm dinhso.db gốc; không chạy backup/REINDEX/VACUUM trên DB gốc. Test phải chứng minh path DB dùng thật là path test. Kiểm tra mã băm/mtime DB production trước–sau chỉ khi có cách đọc an toàn đã duyệt; không tuyên bố “mọi test in-memory” nếu có test tmp_path hoặc read-only.

**Backend tests (thêm/sửa):**

- tests/test_autonomous_pipeline.py: test_horizon_keyword_and_two_sources; test_missing_daily_evidence_blocks; test_replay_exception_blocks; test_stage4_keeps_v2_artifact_and_quarantine; test_stage8_never_double_infers.
- tests/test_ml_audit_hub_integration.py: thay test_promote_endpoint_rejects_failed_audit hiện dùng non-existent candidate bằng fixture candidate thật; parametrized AC-04/AC-06, assert no side effects, HTTP/status/reason_code.
- tests/test_promotion_service.py (mới): cloud staging→audit→gate→commit ordering, same-hash idempotency, changed-hash conflict, copy fault, hook fault, restart/reconcile, old Champion stays active.
- tests/test_cloud_artifact_coordinator.py (mới): concurrent poller/webhook/run_post_training, GET read-only, failed stream/ZIP/extract/harvest/staging retryable, processed_jobs chỉ sau STAGED, ZIP path containment, migrate shard map v1→v2.
- tests/test_autotrain_scheduler_retry.py + tests/test_cloud_dispatch_coordinator.py (mới): scheduler/manual race, duplicate ID, accepted-then-timeout, state persistence fail trước/sau submit, restart, no lookup, crossing midnight/misfire.
- tests/test_autotrain_audit_hardening.py: concurrent audit, exit0/no artifact, wrong run/hash, corrupted state, atomic write/retry; test normalization PASS + production_safe=false.
- tests/test_council_sprint55_fixes.py và Combo2 audit/registry tests hiện hữu: hook typed result, once-per-day settlement, quarantine, serving eligibility.
- src/frontend_app/test/: thêm MlAuditHub và AutoTrainManager RTL tests; chạy npm run test:gate, npm run lint, npm run build trong src/frontend_app.

**Thứ tự chạy:** red tests per task → green focused tests → các suite regression liên quan → frontend tests/build → E2E giả lập đủ 8 chặng: PASS, WARN/shadow, no-data, stale, quarantined, hook fail, low RAM, cloud timeout/restart, no-new-Champion. Chỉ chạy rộng hơn khi fixture DB đã audit cô lập. Ghi test count chính xác, skipped/deselected, môi trường/mock và diff check; không gộp mọi suite thành “100% in-memory” nếu không đúng.

Lệnh mẫu sau khi tạo test mới (PowerShell từ project root):

    .\.venv\Scripts\python.exe -B -m pytest tests/test_autonomous_pipeline.py tests/test_ml_audit_hub_integration.py tests/test_promotion_service.py -q
    .\.venv\Scripts\python.exe -B -m pytest tests/test_autotrain_scheduler_retry.py tests/test_cloud_dispatch_coordinator.py tests/test_autotrain_audit_hardening.py tests/test_council_sprint55_fixes.py -q
    .\.venv\Scripts\python.exe -B -m pytest tests/test_cloud_artifact_coordinator.py tests/test_qa_pro_cloud_status.py tests/test_champion_pipeline_e2e.py -q
    npm --prefix src/frontend_app run test:gate
    npm --prefix src/frontend_app run lint
    npm --prefix src/frontend_app run build
    git diff --check

## 11. Backlog bite-sized và dependencies

| PR / task nhỏ theo thứ tự | Phụ thuộc | DoD riêng (mỗi bước có red/green test) |
|---|---|---|
| PR0a caller map + baseline config/test isolation | — | T0.1–T0.2, không thay hành vi |
| PR0b typed schemas/reason codes + policy injection | PR0a | T0.3–T0.5, invalid schema fail-closed |
| PR1a horizon signature/empty contract | PR0b | AC-01 |
| PR1b Sandbox/OOS daily-series adapter | PR1a | AC-02, provenance/zero-day/leakage |
| PR1c canonical 8 metrics + artifact atomic | PR1b | AC-03, Stage 3 v2 không bị Stage 4 hạ cấp |
| PR2a candidate resolver + shared validator | PR1c | AC-04/AC-06 negative matrix |
| PR2b Cloud stage-only, autonomous single-run | PR2a | AC-05, không có early promote |
| PR2c recoverable commit + hook typed outcome | PR2b | AC-06/AC-07, old Champion active |
| PR2d inference once + serving gate + API states | PR2c | AC-07, 202 pending/409 blocked |
| PR3a Cloud reservation/shared coordinator | PR0b | AC-08 race + invalid IDs |
| PR3b timeout/reconcile/restart + UI status | PR3a | AC-09, no blind retry |
| PR3c artifact claim/stage/retry across all triggers | PR3b,PR2b | AC-13, no lost shard |
| PR4a AuditRun lock/run ID/atomic state | PR1c | AC-10 concurrency/stale artifact |
| PR4b shared normalizer + UI parity | PR2d,PR4a | AC-11 |
| PR5 docs mapping + full E2E + shadow canary | PR2d,PR3c,PR4b | AC-12 + release checklist |
| PR6a Remove synthesize-then-promote bypass (F14) | PR2a | AC-14; autonomous Stage 7 thiếu weights → BLOCKED, không synthesize |
| PR6b Staging delete unification (F15) | PR2c | AC-15; xóa os.remove khỏi autonomous Stage 7 promote path |

Mỗi PR chia commit TDD 15–30 phút theo T* tương ứng; không gộp PR2/PR3 thành một thay đổi khó review. PR3 có thể làm song song PR1/PR2 sau PR0b. Không dùng thời lượng ước lượng làm bằng chứng hoàn thành.

## 12. Definition of Done / release gates

1. AC-01…AC-15 có test/evidence lưu trong báo cáo implementation, không còn P0/P1 mở; mỗi finding F1–F15 được map tới AC/commit. *(Cập nhật 2026-10-01: F14 thêm PR6a, F15 thêm PR6b; F1–F13 xác nhận chưa sửa qua rà soát code thực tế.)*
2. Promotion, serving và UI dùng cùng policy; missing evidence fail-closed nhưng audit hợp lệ cho candidate mới vẫn có đường tự động; manual/scheduler/cloud không bypass Stage 3–4.
3. Không copy/retire/signal-write trên reject; hook/reload/inference chỉ sau state hợp lệ; failure có reason và phương án reconcile không xóa artifact.
4. Cloud race/restart/timeout/persist failure được chứng minh bằng fake Hub; deployment topology và Hub capability thực tế xác nhận trước bật lịch Live. Nếu không đáp ứng, auto-dispatch vẫn off/fail-closed.
5. Agent báo lệnh test, passed/failed/skipped thực tế, checksum/path DB cô lập và git diff --check; không nhận chứng nhận từ test 404 giả audit FAIL hoặc chỉ đếm stage_completed=8.
6. Rollout thứ tự read-only audit → shadow/review → canary → owner signoff → bật Live auto-promote; Combo2 giữ quarantine tới live gate riêng. Không coi việc code merge là quyền bật Live.
7. Đây là child plan; không overwrite .brain/PRD/master. Chỉ Smart Diff/append link sau khi đọc đầy đủ file master; không sửa .cm/CONTINUITY.md hoặc requirement contract khi chỉ tạo plan. Lưu decision log ngoài master nếu cần, không tạo file tạm ở root.
