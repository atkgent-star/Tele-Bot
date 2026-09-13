# Sprint 56: Inference Efficiency & Memory Safety
## Product Requirements Document (PRD)

**Metadata**
- `sprint_id`: sprint56-inference-efficiency-memory-safety
- `phase`: planning → implementation
- `priority`: P0 (BSOD prevention & production stability)
- `plan_source`: docs/stories/sprint56-inference-efficiency-memory-safety-plan.md
- `generated_at`: 2026-09-11T11:30:00+07:00

---

## 1. Mục Tiêu Sprint (Sprint Goal)

**Business Goal**: Loại trừ nguy cơ BSOD khi `ml_inference_runner.py` chạy đồng thời với trainer.
Giảm Peak RAM inference từ ~17–23GB xuống ~3–4GB (sau Phase 3), CPU từ 100% xuống ~30%.

**Technical Goal**: Kiến trúc Memory Safety 3-phase:
- **Phase 1** (P0): Thread Cap + RAM Guard + float32 + GC + subprocess isolation
- **Phase 2** (P1): Polars lazy streaming + joblib mmap + Semaphore
- **Phase 3** (P2): ONNX INT8 export + InferenceServer hot-reload

---

## 2. Root Cause Analysis

| ID | Bug | Triệu chứng | Fix |
|----|-----|-------------|-----|
| C1 | RAM Guard threshold cứng 4096MB | Guard không chặn inference 17GB | Dynamic threshold theo Phase |
| C2 | ONNX export không validate calibration | ECE drift silent | validate_onnx_calibration_parity() |
| C3 | post_promote_hook không reload InferenceServer | Model cũ serve sau promote | /reload endpoint |
| H1 | INFERENCE_MAX_THREADS ghi đè XGBoost nthread | Thread explosion khi predict | INFERENCE_BOOSTER_NTHREAD tách biệt |
| H3 | .copy() thừa mỗi vòng lặp model | RAM tăng x2 không cần | Pre-cast float32 1 lần |

---

## 3. User Stories & Acceptance Criteria

### Phase 1 (P0)

**US-1 (H1)**: Resource Governor trước mọi import
- AC-S56-001: Block RESOURCE GOVERNOR xuất hiện TRƯỚC from src.pipeline.model_inference
- AC-S56-002: OMP_NUM_THREADS = cpu_count // 2
- AC-S56-003: INFERENCE_BOOSTER_NTHREAD = 2 mặc định, không bị ghi đè

**US-2 (C1)**: RAM Preflight Guard dynamic
- AC-S56-004: phase1 threshold = 14745MB (12GB x 1.23), không phải 4096MB
- AC-S56-005: free RAM < threshold → return sớm, không gọi load_m1_m2_models
- AC-S56-006: Telegram alert [RAM GUARD] + phase
- AC-S56-007: INFERENCE_RAM_MIN_MB env override hoạt động

**US-3 (H3)**: float32 + GC tối ưu
- AC-S56-008: astype("float32") 1 lần TRƯỚC vòng lặp
- AC-S56-009: del loaded_models[model_key] trong finally block
- AC-S56-010: gc.collect() mỗi 4 models + 1 lần sau loop

**US-4 (H1)**: XGBoost Booster nthread độc lập
- AC-S56-011: xgb.Booster({"nthread": _nthread}) dùng INFERENCE_BOOSTER_NTHREAD
- AC-S56-012: Khi INFERENCE_BOOSTER_NTHREAD=3, Booster init với nthread=3

**US-5**: subprocess isolation autonomous_pipeline
- AC-S56-013: from src.scripts.ml_inference_runner import run_inference KHÔNG tồn tại
- AC-S56-014: subprocess.run với src.scripts.ml_inference_runner
- AC-S56-015: log vào logs/post_promote_inference.log
- AC-S56-016: TimeoutExpired và CalledProcessError xử lý riêng
- AC-S56-017: RAM Guard check trước subprocess

### Phase 2 (P1)

**US-6 (M2)**: Polars lazy streaming
- AC-S56-018: pl.scan_parquet thay vì pl.read_parquet
- AC-S56-019: .collect() chỉ 1 lần ở cuối
- AC-S56-020: Version compatibility Polars >=0.20 vs <0.20

**US-7 (M1)**: joblib mmap conditional
- AC-S56-021: HierarchicalWrapper.load_bundle(path, mmap_mode='r')
- AC-S56-022: benchmark script tại scripts/benchmark_mmap_mode.py

**US-8**: SubagentContextManager Semaphore
- AC-S56-023: _SUBAGENT_SEMAPHORE = threading.Semaphore tại module level
- AC-S56-024: with _SUBAGENT_SEMAPHORE bao quanh multiprocessing
- AC-S56-025: SUBAGENT_MAX_CONCURRENT env (default=2)

### Phase 3 (P2)

**US-9 (C2)**: onnx_exporter.py calibration parity
- AC-S56-026: export_champion_to_onnx() gọi validate_onnx_calibration_parity()
- AC-S56-027: ECE delta > ONNX_MAX_ECE_DELTA → return False
- AC-S56-028: Export failure không raise, return False + ghi status JSON
- AC-S56-029: Status key là tên champion, có state/detail/updated_at

**US-10 (C3)**: InferenceServer hot-reload
- AC-S56-030: POST /reload endpoint FastAPI  *(đã sửa từ GET → POST: code + hook đều dùng POST)*
- AC-S56-031: _CACHE_LOCK = asyncio.Lock()
- AC-S56-032: Port INFERENCE_SERVER_PORT (default=17820)

**US-11 (C3)**: post_promote_hook gọi /reload
- AC-S56-033: run_post_promote_hook_locked() có /reload call
- AC-S56-034: Timeout 5s, failure không block promote

**US-12 (H2)**: RealityGapEvaluator audit đúng binary
- AC-S56-035: _resolve_model_for_audit(champion_hash) tồn tại
- AC-S56-036: Trả về ONNX path nếu onnx_export_status[hash].state == SUCCESS
- AC-S56-037: PRODUCTION_ELIGIBLE_MODES có REAL_XGBOOST_ONNX_INT8

---

## 4. NFRs

| NFR | Measure |
|-----|---------|
| Peak RAM Phase 1 <= 12GB | psutil tracemalloc |
| CPU <= 50% Phase 1 | psutil cpu_percent |
| Inference failure không crash pipeline | subprocess isolation |
| ONNX export failure không block promote | return False |
| ECE delta < 0.005 | validate_onnx_calibration_parity |
| /reload < 5s | asyncio.wait_for |

---

## 5. Files Thay Đổi

| File | Loại | Phase | Stories | ACs |
|------|------|-------|---------|-----|
| src/scripts/ml_inference_runner.py | MODIFY | 1 | US-1, US-2 | 001-007 |
| src/pipeline/model_inference.py | MODIFY | 1,2 | US-3,4,7 | 008-012,021 |
| src/mlops/autonomous_pipeline.py | MODIFY | 1 | US-5 | 013-017 |
| src/pipeline/feature_building.py | MODIFY | 2 | US-6 | 018-020 |
| src/pipeline/subagent.py | MODIFY | 2 | US-8 | 023-025 |
| src/mlops/onnx_exporter.py | NEW | 3 | US-9 | 026-029 |
| src/pipeline/inference_server.py | NEW | 3 | US-10 | 030-032 |
| src/mlops/post_promote_hook.py | MODIFY | 3 | US-11 | 033-034 |
| src/strategy/reality_gap_evaluator.py | MODIFY | 3 | US-12 | 035-037 |

*Ref: docs/stories/sprint56-inference-efficiency-memory-safety-plan.md*
