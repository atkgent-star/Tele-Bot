# AC-07 — Kế hoạch xử lý tổng thể Atomic Publication

**Ngày:** 2026-10-03. **Trạng thái:** DESIGN / CODE-READY cho triển khai cô lập; chưa implement, chưa nghiệm thu production.
**Workspace:** `H:/Other computers/My PC/Dinh so`. Paths trong bảng tương đối với workspace này.
**Mục tiêu user:** AutoTrain Manager / ML Audit Hub chạy tự động, chính xác đủ 8 chặng. Auto hay Review do user chọn ở frontend; không tắt Auto để né lỗi.
**Đơn vị bàn giao:** một workstream closure hoàn chỉnh, không bàn giao AC-07 DONE sau mỗi bản vá.

## 1. Nguyên nhân sửa lặp và kết quả cần đạt

The system SHALL publish a verified candidate and its signals through one authoritative protocol. A retry SHALL return the original durable result, not reapply historical signals. Unpublished files SHALL never become Live merely because they exist on disk.

Hiện có nhiều nguồn sự thật: receipt, marker, activation sidecar, operation JSON, ModelSignal và model RAM cache. Auto/manual chạy thứ tự khác nhau; writer và Telegram sender không chia sẻ transaction. Thêm guard/retry vào từng nhánh không loại bỏ trạng thái trung gian sai.

Plan này chốt kiến trúc, caller ownership, transaction boundary, failure/recovery và test matrix trước khi code. Không dùng số test xanh làm bằng chứng thay thế cho hợp đồng runtime.

### Findings và gap phải đóng cùng nhau

| ID | Vấn đề / bằng chứng đã có | Root cause / vị trí | Giải pháp bắt buộc |
|---|---|---|---|
| R1 | `execute_inference=False, skip_hook=False` trả COMPLETE, 0 verify/commit | `promotion_service.py:343,448`; optional receipt gate | Finalize yêu cầu receipt; flag không được bypass |
| R2 | Activation lỗi sau commit: model bị thu hồi, candidate signals vẫn còn | `promotion_service.py:451,475–495`; DB/file/RAM commit riêng | Signals + active reference + commit event cùng DB transaction |
| R3 | Auto commit trước governance hook, khác manual | `autonomous_pipeline.py:871–919`; Stage 8 tự sở hữu side effects | Service duy nhất: hook → verify → prepare cache → publish |
| R4 | Khóa Telegram sau Guard 2 vẫn SIGNALS_COMMITTED | `ml_inference_runner.py:917–983`; session read đóng trước write | Freeze ngày trong transaction trước gửi; writer guard trong write transaction |
| R5 | Marker lỗi: A commit → B commit → retry A làm signals A→B→A | `ml_inference_runner.py:994–1025`; upsert không phải durable event | UNIQUE event cùng transaction signals; retry không ghi lại |
| R6 | Test còn patch sai reference, gọi hook thật | Test suite khoảng dòng 1849; guarded run 32 passed/1 failed, 46.20s | Hard guard parent/child + sửa mọi namespace |
| R7 | Test Stage 8 chỉ chạy đoạn if trong test; function tên trùng | Test suite khoảng 2253–2351 | Test production entrypoint thật; duplicate collection fail |
| R8 | RAM/sidecar/DB không cùng revision | `inference_server.py:/reload,/infer`, registry/activation | Cache by hash; DB publication reference làm authority |
| R9 | Threshold override ở child không bảo đảm parent dựng cùng signals | Runner stage raw proba, parent commit dựng lại rows | Artifact canonical rows + threshold/preprocessing/policy hashes |

Giữ các fix đúng đã có: safe candidate resolver, strict audit/quarantine, bỏ newest-artifact fallback, validation receipt/run/hash, null UI policy khi chưa load, bundle hash không tính activation sidecar. Không retrain/đổi payout hoặc mở quarantine Combo2 trong sprint này.

## 2. Scope và quyết định kiến trúc

### In scope

- Promotion từ Auto, manual approval, Cloud callback và queue retry dùng cùng protocol.
- Durable idempotency, atomic signal publication, frozen day, candidate cache prepare và recovery.
- Tất cả writer có quyền sửa predictions, không chỉ helper commit; các reader/loader có thể thấy dữ liệu chưa publish.
- API/UI status đúng thực tế, giữ nguyên quyền Auto/Review; test safety, migration và evidence.

### Out of scope

- Đổi thuật toán ML, dataset, gene statistics, retrain production, sửa payout.
- Đổi SQLite sang PostgreSQL/Redis, thêm distributed orchestration, rewrite frontend.
- Gửi Cloud job/Telegram thật, sửa/repair/VACUUM/REINDEX hoặc dedup DB production.
- Đổi cloud whitelist/cap 50MB, tự xóa model/staging, tắt Auto hoặc overwrite master docs.

### Thiết kế duy nhất được chọn

**DB-authoritative publication + immutable bundles + candidate-scoped cache prepare**, trên single-host SQLite hiện tại.

1. Queue, Cloud intent và lịch audit vẫn ở control store riêng như hiện hữu.
2. Live publication reference, signal commit event, day freeze và delivery outbox nằm cùng SQLite DB chứa ModelSignal để có chung transaction.
3. Receipt/marker/activation/operation JSON là evidence hoặc projection. File ghi thành công không tự cấp quyền Live; file ghi lỗi không được replay DB event đã commit.
4. Model cache chuẩn bị candidate riêng trước publish, không swap active. Serving chọn hash theo committed reference, không dùng latest file hoặc newest mtime.

**Architectural delta cần owner phê duyệt khi triển khai:** metadata giao dịch Live trong DB là ngoại lệ có chủ đích đối với câu cũ “control state ngoài DB”; không chuyển queue/Cloud state vào DB. Plan không sửa master để che delta. Code/migration chỉ chạy test cô lập; apply schema production cần approval riêng.

Không chọn “thêm check thứ ba”, retry marker hoặc xóa files để giả lập atomic rollback. Cũng không hứa một distributed transaction bao trùm SQLite, filesystem, RAM và Telegram.

## 3. Invariants — hợp đồng nghiệm thu cố định

| ID | Điều kiện SHALL | Assertion |
|---|---|---|
| I01 | User giữ quyền Auto/Review, technical error không đổi toggle | Policy/effective_mode trước–sau đúng resolver |
| I02 | Chỉ PromotionService sở hữu finalize | Auto/manual/cloud/worker cùng trace |
| I03 | Không verification hợp lệ thì không Live | Missing/null receipt: 0 signals/pointer changes |
| I04 | Candidate/hash/run/date/stream/region/token đều bắt buộc | Negative matrix từng field, không fallback |
| I05 | Signals + live reference + event publish cùng transaction | Reader thấy bộ cũ hoặc bộ mới, không mixed |
| I06 | Lỗi trước publish giữ nguyên old Live/signals | DB/active snapshot trước–sau bằng nhau |
| I07 | DB event là authority idempotency | Marker missing/corrupt/unwritable không gây publish lần hai |
| I08 | Retry lịch sử không ghi đè publication mới | A→B→retry A giữ B, superseded result |
| I09 | Frozen day không bị bất kỳ writer nào sửa prediction/confidence | M1/M2/M3/Combo/M8/allocator/force đều 0 overwrite |
| I10 | Freeze snapshot trước transport Telegram | Không có gửi trước, mark khóa sau |
| I11 | Cache/weights/preprocessing/threshold đúng publication | Hash và revision đồng nhất |
| I12 | COMPLETE phải có commit event thật | JSON status không tự tạo COMPLETE |
| I13 | Files/sidecar tồn tại không làm pending candidate thành Live | Live loader reject khi không committed reference |
| I14 | Restart không replay verify/publish có evidence hoàn thành | Checkpoint/event lookup, không blind retry |
| I15 | RAM/DB/cache transient giữ operation retryable | Queue không DONE giả hoặc drain vô hạn |
| I16 | Test không chạm production DB/artifacts/transport | Hard guard mọi process + protected hashes |
| I17 | Staging/hash/quarantine không bị bypass | Immutable before/after bundle evidence |
| I18 | Scope không lan sang sibling/job khác | Target rows-only; no rollback completed sibling |

Trong closure này không hạ I09 thành “micro-race được chấp nhận”. Nếu owner chủ động chọn exception thì ghi PARTIAL/ACCEPTED_RISK và invariant không đạt, không ghi toàn bộ AC-07 DONE.

## 4. Data model và interfaces code-ready

### Additive schema, migration explicit

- `live_signal_commits`: commit_id PK; idempotency_key UNIQUE; operation_id, candidate_id, bundle_hash, run_id, region, stream, target_date, payload_hash, previous_revision, publication_revision, outcome, canonical_rows_json, manifest_json, timestamps.
- `live_stream_revisions`: PK `(region, stream)`; revision đơn điệu; current candidate/hash/bundle path/commit_id và verified artifact hashes. Đây là reference serving có authority.
- `signal_day_freezes`: PK `(region,target_date)`; freeze state, snapshot_hash, immutable signals snapshot + revision map, frozen_at. Khóa không phụ thuộc PENDING/WIN/LOSE.
- `telegram_delivery_outbox`: delivery_id PK; UNIQUE `(region,target_date,report_kind,channel,snapshot_hash)`; READY/SENDING/SENT/DELIVERY_UNKNOWN/RETRYABLE_FAILED; lease, attempts, message_id/error metadata.

Idempotency key promotion là canonical encoding `(region,stream,candidate_id,bundle_hash,target_date)`. Run ID là provenance, không đưa vào key để đổi run tạo lần publish mới. Cùng key khác payload hash → IDEMPOTENCY_PAYLOAD_CONFLICT, không upsert lại.

ModelSignal giữ vai trò projection tương thích, update đúng target rows trong cùng transaction với event/pointer. Không xóa signal toàn ngày. Canonical snapshot phục vụ đối soát revision; grading chỉ sửa outcome/PnL, không sửa prediction đã freeze.

```text
PromotionService.prepare_candidate(request) -> PreparedOperation
PromotionService.finalize_candidate(operation_id) -> PublicationResult
PromotionService.reconcile_operation(operation_id) -> PublicationResult
LivePublicationRepository.publish_verified(session, prepared, expected_revision)
LivePublicationRepository.get_committed_result(idempotency_key)
LivePublicationRepository.get_live_snapshot(region, streams, target_date)
LivePublicationRepository.freeze_day_and_enqueue(session, request)
build_signal_rows(verified_model, feature_snapshot, candidate_policy) -> canonical_rows
write_signal_rows(session, rows, publication_context)  # không own commit/session
```

Dependency injection cho repository/session_factory/loader/transport/paths. Không bind SessionLocal cứng rồi patch muộn. Chỉ repository transaction owner được commit/rollback.

Flags cũ `execute_inference=False, skip_hook=False` phải INFERENCE_REQUIRED hoặc explicit prepare-only; không COMPLETE. `activate_candidate_operation` và helper commit cũ chỉ adapter gọi finalize, không sở hữu độc lập side effects. Inventory caller trước khi deprecate.

### Verification artifact

Required: schema_version, operation_id/token, candidate_id, bundle_hash, run_id, region, stream, target_date, weights/preprocessing/threshold hashes, feature_snapshot_hash, target_predicted, canonical_rows, rows_hash, verifier_version và created_at.

- Dùng cùng signal-building kernel như serving, child không write/send/grade. Không raw proba rồi parent dùng threshold/gene khác.
- Combo2 dry-run phải dùng pair-level score, P_abs và n_combos_target thật; adapter M3/M8/allocator đúng family, không lấy thành công stream khác thay target.
- Validate finite values, count/status/date/scope. NO_TRADE chỉ hợp lệ khi đúng policy/verifier, không giả thành predict thành công.
- Receipt và artifact đều đủ required provenance; validate payload hash. Raw artifact path không tự là authorization. Staging containment, traversal/symlink guard bắt buộc.
- Không latest_receipt, glob newest, environment hash hoặc marker cũ để bù metadata thiếu.

## 5. Protocol chuẩn cho Auto/manual/cloud/queue

### Prepare — không đổi Live

1. Resolve policy/scope. Review thẩm định đủ chặng trước promotion rồi WAITING_APPROVAL; manual approval vẫn qua cùng gate. Auto đi tiếp tự động, không ép human approval.
2. Gate revalidate audit/quarantine/bundle, reserve durable operation và expected current stream revision.
3. Verify/copy immutable bundle vào `models_champion/bundles/<bundle_hash>/`; giữ staging nguyên vẹn. Có file ở đây chưa đồng nghĩa active.
4. Required governance hooks candidate-scoped, không quarantine/refresh global Champion cũ bằng candidate pending. Global projections tách quyền quyết định eligibility; required/optional stages khai báo rõ.
5. Verification một lần cho operation bằng đúng candidate; validate canonical artifact. Retry reuse evidence cùng input hashes, input đổi phải revalidation explicit.
6. Prepare cache qua internal operation token, giữ model cũ. ACK bắt buộc operation/hash/policy/preprocessing/readiness; HTTP 200/n_models không đủ.
7. Deployment không warm server phải explicit `local_loader` capability và test cùng loader. Warm server lỗi không âm thầm fallback; operation pending serving/resource retry, chưa publish.

### Atomic publish — một điểm chuyển trạng thái

8. Mở một SQLite writer transaction (`BEGIN IMMEDIATE`) trên session repository. Không giữ transaction trong inference/hook/HTTP.
9. Trong transaction đọc durable event; CAS expected revision; kiểm day freeze; revalidate token/hash/cache readiness. Mọi writer/sender cũng dùng repository transaction, không read-session rồi write-session khác.
10. Chưa freeze: target signal update + event insert + stream reference switch trong cùng transaction. Đã freeze: signals/snapshot ngày đó giữ nguyên; ghi VERIFIED_LOCKED_DAY với db_committed=false cho replacement signals; verified model reference được publish cho dùng về sau. Public inference ngày khóa dùng frozen snapshot, không tạo replacement ngày đã chốt.
11. DB commit là điểm publish. Exception trước commit rollback toàn bộ, old reference/signals giữ nguyên. Không commit signals trước required hook/readiness rồi chỉ rollback files khi thất bại.
12. Serving request pin references trong một DB snapshot, chọn đúng hash đã prepared. Sau restart thiếu cache thì load immutable committed bundle; không serve hash khác. In-flight request cũ được pin, nhưng write phải CAS revision để không overwrite mới.
13. Project operation/activation/marker/report. Projection lỗi → warning + repair từ DB, không replay signals hoặc đảo published event. Rollback nghiệp vụ sau publish là operation mới/CAS/audit evidence, không xóa file để đảo lịch sử.

### Recovery

- Crash trước DB commit: old reference/signals nguyên vẹn; resume prepare; sidecar active không đủ quyền Live.
- Crash sau DB commit trước JSON: lookup event trả committed result, chỉ repair projections.
- A committed rồi B published: retry A historical + superseded, không chuyển pointer/signals về A.
- Same candidate khác hash: conflict gate; không marker thiếu hash để coi là idempotent.
- DB result uncertain/unavailable: lookup khi phục hồi, pending/backoff; không blind replay, không đổi Review.
- Atomic unit là candidate/target stream publication, không hứa all-or-nothing toàn bộ 5 shards. Candidate lỗi không rollback sibling COMPLETE; report partial per-candidate, retry đúng pending scope.

## 6. Telegram — freeze trước gửi

1. Formatter/sender transaction snapshot report scope, freeze day và enqueue payload bất biến trước transport. Nội dung gửi lấy từ snapshot, không query mutable ModelSignal sau freeze.
2. Mọi writer generic/Combo/M8/allocator kiểm freeze trong transaction ghi. Không `--force` bypass. Frozen → LOCKED_DAY và 0 thay đổi prediction/confidence.
3. Sender claim lease, persist SENDING trước transport; gửi ngoài transaction; success ghi SENT/message_id và mirror telegram_sent_at. Không mở khóa ngày.
4. Timeout sau gửi có thể delivered: DELIVERY_UNKNOWN + frozen snapshot; không blind resend payload mới. Không hứa exactly-once network delivery khi transport không có idempotency/lookup. Delivery reconciliation không tự ép promotion manual.
5. Main report/allocator report_kind khác nhau nhưng chung day freeze/snapshot, không làm lệch dữ liệu đã chốt.
6. Legacy ngày có bất kỳ telegram_sent_at non-null ở bất kỳ status phải import freeze trước writer mới; lỗi DB không được hiểu là OPEN.

## 7. Serving, API/UI và caller inventory

- `inference_server.py`: cache by hash; internal `/prepare-candidate` xác thực operation token/loopback; `/infer` pin published reference; `/reload` rebuild committed models, không scan pending. Cache preload không đổi default active.
- `model_registry.py`, `model_inference.py`: một live resolver publication+audit+quarantine+hash. latest.pkl/flat files chỉ legacy baseline verified, không newest-file fallback.
- `dinhso_engine.py`: approval/Auto dùng service; giữ accepted 202+operation_id, status/reason thật; JSON stale không COMPLETE giả. Status reconcile event DB với control history.
- `MlAuditHub.jsx`, `AutoTrainManager.jsx`, `services/api.js`: giữ policy resolver/toggles; Stage 7 prepare/waiting approval, Stage 8 ready/publishing/pending/COMPLETE trung thực. Copy/preload không làm staging UI biến mất.
- Inventory bằng `rg "ModelSignal\(|query\(ModelSignal\)|telegram_sent_at|predicted_numbers\s*=" src`; map từng caller: migrated writer / coherent reader / grading-only / read-only analytics. Không bỏ Combo Meta/M8 vì verification runner skip chúng.
- Đặc biệt kiểm `db_persistence.py`, `model_inference.py` (Combo/M8), `notifications.py`, `ml_inference_runner.py`, `grading_engine.py`, ModelSignal API reads trong engine. Caller ngoài bảng thật sự viết predictions phải bổ sung map, không refactor thuật toán ngoài scope.

## 8. Implementation workstream — hoàn thành trọn W0–W5

| Gói | Files thêm/sửa | Deliverable | Verification |
|---|---|---|---|
| W0 Isolation FIRST | `tests/conftest.py`, suite hardening; thêm `tests/support/ac07_isolated_runner.py`, `tests/ac07/conftest.py` | Guard trước import, DB/path/network/hook và child process; namespace toàn suite; duplicate collection fail | S01–S04 rồi collection cũ |
| W1 Contracts/repository | `pipeline_contracts.py`, `database.py`; thêm `src/mlops/live_publication.py`, `src/scripts/migrate_ac07_publication.py` | Additive schema/version, UNIQUE event/CAS/freeze/outbox, explicit session | T01–T08 + migration dry-run/restart |
| W2 Canonical signal building | `db_persistence.py`, `model_inference.py`, runner | Pure builders, injected session/context; target-only canonical artifact và gene/policy hashes | T09–T13, Combo/settlement/prize regression |
| W3 One promotion protocol | `promotion_service.py`, `post_promote_hook.py`, `autonomous_pipeline.py`, `autonomous_queue.py` | Hook→verify→prepare-cache→publish; strict adapters; event recovery; no sibling rollback | T14–T20, production entrypoints thật |
| W4 Serving + Telegram | `inference_server.py`, registry, notifications, engine readers | Committed ref authority, cache ACK, freeze-before-send/outbox, all writers migrated | T21–T27, two-process concurrency |
| W5 Integration/evidence | engine/API/UI; `tests/ac07/`; child contract/report | Auto/Review/manual/queue E2E 8 chặng, UI state, crash matrix, migration runbook | T28–T32, full exit gates |

Dependency order: W0 → W1 → W2/W3 → W4 → W5. W2/W3 có thể code song song sau interface freeze, nhưng không merge finalize trước transaction repository. Chia commit để review được; không báo DONE sau từng commit.

## 9. Test matrix hữu hạn

Tests gọi production entrypoint/service/repository thật, không thay toàn bộ core bằng mock. Chỉ fake Hub/Telegram/features nặng. Concurrency dùng SQLite file tmp_path, session độc lập, Barrier/Event và process riêng; không sleep hoặc in-memory connection chung để chứng minh inter-process safety.

| ID | Scenario | Assertion |
|---|---|---|
| S01 | Patch sai namespace | Guard fail trước hook/subprocess thật |
| S02 | Parent/child mở DB production hoặc mutate protected path | Denied trước connect/open; path/process evidence |
| S03 | Test names trùng / Stage 8 logic clone | Collection reject trùng; test phải gọi orchestrator/service |
| S04 | Fixture exception/teardown | Dispose engine, release locks, protected hashes không đổi |
| T01 | Hai process cùng idempotency key | Một event/signal swap, cùng result |
| T02 | A→B→retry A, marker mất/corrupt/unwritable | B vẫn Live/signals B; A superseded |
| T03 | Lỗi giữa event/signal/pointer updates | Transaction rollback, old snapshot nguyên |
| T04 | Crash sau DB commit trước JSON | Restart không extra write |
| T05 | Same key khác payload/hash/date/stream | Conflict, không overwrite |
| T06 | Expected revision stale | CAS conflict/revalidation |
| T07 | Legacy duplicate rows/missing baseline | Migration diagnostic, không auto-delete |
| T08 | Connection/transaction/persist failure | Pending/failed thật, không default unlocked |
| T09 | Missing/sai mọi field provenance/nonfinite/corrupt JSON | 0 pointer/signals changes, đúng reason |
| T10 | Missing hash/wrong payload hash/path escape | Fail-closed, không newest/latest fallback |
| T11 | Target fail, other stream succeed | Target reject, không dùng count tổng |
| T12 | Parent/child threshold/P_abs/PCA/maps khác | Canonical candidate rows đúng, tamper blocked |
| T13 | Combo2/M3/M8/allocator dry-run | Builder đúng family, 0 write/send/grade |
| T14 | inf_receipt None / flags không verify | INFERENCE_REQUIRED, không COMPLETE |
| T15 | Hook FAILED/BUSY/exception/None | Old reference/signals nguyên |
| T16 | RAM thấp/timeout/exit0-no-receipt | Queue pending/retry, không infinite drain |
| T17 | Copy/disk prepare/cache ACK fail | Old Live/signals nguyên; staging immutable |
| T18 | Candidate files/sidecar nhưng không commit record | Registry/fallback không load Live |
| T19 | Một candidate/shard fail | Không rollback completed sibling |
| T20 | Auto/manual/cloud/queue cùng candidate | Cùng ordering, once verification/publication khi reusable |
| T21 | Freeze đúng giữa đọc/ghi, hai process | Một transaction thắng, locked-day không overwrite |
| T22 | Freeze commit rồi sender crash | Writer blocked, immutable outbox recovered |
| T23 | Telegram gửi rồi timeout / SENT persist fail | Unknown, không unfreeze/blind resend |
| T24 | Generic/Combo/M8/allocator/force ghi ngày khóa | 0 prediction/confidence mutation |
| T25 | Frozen-day promotion hợp lệ | No replacement signals, verified model dùng ngày sau |
| T26 | Server stale RAM/restart/hash mismatch | Không serve wrong revision |
| T27 | In-flight request cũ sau new publish | Pinned reads, stale write CAS blocked |
| T28 | Real service/repository E2E 8-stage Auto | One verify/publish, Stage8 done có event thật |
| T29 | Review + manual approval | Review 0 publish; approval cùng protocol |
| T30 | UI policy chưa load / precedence | Không default Auto, setting user không đổi |
| T31 | Grading/historical read sau freeze | PnL/status đúng quyền, predictions snapshot bất biến |
| T32 | Controlled fault bỏ gate/event/transaction/fallback guard | Test tương ứng phải đỏ, không test mock tự viết |

Crash checkpoints: reserve, copy, hook, verification artifact, cache prepare, begin txn, before signal/event/pointer updates, before/after DB commit, JSON projection, freeze/claim/send/ack. Có subprocess restart thật trên temp runtime; không mock commit thành success để chứng minh atomicity.

### Verification commands sau khi harness đã được agent implement

```powershell
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase safety
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase collect
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase contracts
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase concurrency
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase recovery
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase e2e
.\.venv\Scripts\python.exe -B tests/support/ac07_isolated_runner.py --phase regression
npm --prefix src/frontend_app run test:gate
npm --prefix src/frontend_app run lint
npm --prefix src/frontend_app run build
git diff --check
git diff --staged --check
```

Regression manifest explicit: closed_loop_drain_and_scope_hardening, closed_loop_production_hardening, promotion_service, promotion_gate, promotion_api_and_inference_once, pipeline_contracts, stage7_promotion_hardening, council_hardening_failure_paths, council_sprint55_fixes, autotrain_audit_hardening; thêm Combo2/prize/CIO suites bị W2 ảnh hưởng. Audit fixture trước chạy; không run unsafe suite rồi chỉ dùng mtime để tuyên bố DB sạch. Không tự stage để làm diff check xanh.

## 10. Migration, compatibility và release

1. Migration versioned, `--db-path` bắt buộc, dry-run, explicit apply confirmation, checksums/manifest. Không implicit dinhso.db hoặc migration từ import.
2. Add tables/indexes trước, không sửa/xóa rows legacy. Legacy baseline chỉ từ audit v2/hash/quarantine verified và snapshots signals/frozen days, không sidecar/mtime certification.
3. Ambiguous baseline/duplicate rows/freeze inconsistency → read-only diagnostic và owner action, không auto dedup/reset locks.
4. Test migration DB temp và snapshot được owner cấp phép. Không tự backup/read/hash toàn production DB khi coding. Approval apply production riêng.
5. Topology hỗ trợ single-host/local durable SQLite. Xác minh DB/runtime path thật; không mặc định H:/sync có semantics an toàn. Nếu cần local runtime, đề xuất cấu hình và approval; không move/delete original hoặc globally tắt Auto.
6. Rollout isolated runtime → approved canary → production migration signoff. Giữ policy user. Thiếu capability thì operation pending với reason, không sửa toggle.
7. Rollback code release phải giữ repository guard, không khôi phục legacy bypass writer. Giữ events/bundles forensic; không restore DB snapshot đè dữ liệu mới.

## 11. Evidence contract và Definition of Done

Lượt lập plan chỉ tạo file con này; không sửa `.brain`, `.cm/CONTINUITY.md`, PRD/master, global tracker/contract. Sau khi implementation được duyệt, tạo child `docs/planning/requirement-contract-ac07-publication.json` map I01–I18 đến backend symbol/API/component/test thực tế. Giữ master contract nguyên vẹn; backend-only có api_evidence/frontend_evidence keys và lý do N/A. Symbol/endpoint đề xuất chưa có ghi planned, không giả evidence đã tồn tại.

Evidence map: policy → resolver/config API + cycleMode/auto_promote_green; publication → service/repository + promote/status API + Hub operation state; freeze → repository/all writers + status reason; serving → live resolver + internal prepare/infer/reload; queue/scope → reconcile/worker + honest stepper; isolation → harness/fixture/process guards.

- [ ] W0–W5 hoàn tất; I01–I18 có evidence, S01–S04/T01–T32 có coverage; không P0/P1 mở trong scope.
- [ ] Caller inventory không independent commit/activation/unsafe fallback; all writers guard freeze.
- [ ] DB transaction, two-process concurrency, real restart/crash tests pass; A→B→retry A giữ B.
- [ ] Auto đầy đủ 8 chặng qua service thật; Review chờ approval; policy không đổi.
- [ ] Missing verification không Live; canonical rows/threshold/hash đúng family.
- [ ] Commit uncertain/restart không replay; projection/cache/Telegram failures có recovery, không COMPLETE giả.
- [ ] Targeted regression + frontend gate/lint/build đạt; counts unique collected/passed/failed/skipped/deselected/mock scope thực tế.
- [ ] Hard guards và protected artifacts sạch; không real Hub/Telegram/hook leakage hoặc production DB repair.
- [ ] Migration/baseline test đạt; production apply/canary approval ghi riêng, không gộp tests pass thành production ready.
- [ ] Child QA report/contract trace cùng source revision, không viết “codebase hết bug” ngoài phạm vi.

**Handoff cho coding agent:** Implement toàn bộ W0–W5 theo design/invariants, không dừng sau vá một finding/tăng test count. Không đổi Auto thành manual, không gọi micro-race là đã fix, không mock bỏ core cần nghiệm thu. Hoàn thành code/test cô lập kể cả khi thiếu production approval; báo deployment gate riêng, không tự migrate production. Chỉ mở scope mới khi có mâu thuẫn contract thực sự; không hoãn những lỗi đã liệt kê trong plan.

## 12. Chi tiết triển khai bắt buộc trước khi merge

- **Durability:** W1 thêm cấu hình SQLite cho transaction live có synchronous=FULL và busy_timeout hữu hạn, kiểm capability lúc bootstrap. Code hiện hữu đang đặt synchronous=NORMAL; không giữ nguyên rồi hứa durable freeze qua power failure. Chỉ cấu hình trên DB test trong coding; thay production cần migration/runtime signoff. Bundle immutable phải ghi/flush xong và verify hash trước ready ACK. Không giả định synced drive bảo đảm durability.
- **Transaction ownership:** SQLite BEGIN IMMEDIATE là write transaction thực sự, không session đọc rồi tự commit mỗi helper. T01/T21 kiểm SQL trace và hai connection/process độc lập; timeout trả retryable reason. Lock dài promotion nằm ngoài DB transaction; không giữ writer lock trong HTTP/inference. FileLock nếu giữ chỉ serialize workflow, không phải authority cho frozen day/idempotency.
- **Prepare token:** nội bộ, scoped theo operation/candidate/bundle/region/stream/date, có expiry và trạng thái READY_FOR_INFERENCE; không frontend override. ACK ready phải khớp token và artifact hashes. Server restart/cache miss được xử lý bằng exact immutable loader, không lấy model cũ rồi gắn nhãn candidate mới. Không log token hoặc credentials.
- **Inventory promotion bypass:** thêm `rg "save_and_promote|promote_candidate|activate_candidate_operation|set_candidate_activation_state|commit_staged_verification_signals|save_all_signals_to_db|run_post_promote_hook" src`. Map rõ caller nào chỉ stage và caller nào publish; đường training/registry latest không được cấp Live ngoài committed reference. Không sửa thuật toán trainer để hoàn thành inventory.
- **State compatibility:** reserve/prepare/verify/cache-ready/publishing là operation progress ngoài live transaction; PUBLISHED/VERIFIED_LOCKED_DAY event + reference là live authority. API vẫn dùng COMPLETE canonical khi event đã publish; preparation JSON cũ được migrate/reconcile, không tự suy COMPLETE từ sidecar. Mỗi pending state có reason_code, retry/backoff và endpoint status; không tạo status mới mà UI/queue không hiểu.
- **Qualification report:** ghi riêng code tests passed, isolated E2E qualified và production migration/canary pending hoặc qualified. Không chạy lại production chỉ để lấy con số tests. Không cam kết zero bugs tuyệt đối; nghiệm thu closure của invariants/matrix đã thống nhất ở đây.
