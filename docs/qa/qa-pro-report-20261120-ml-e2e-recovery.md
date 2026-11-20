---
title: "QA Pro Verification Report — ML End-to-End Recovery Gate v4.0"
document_type: "Institutional Quality Gate v4.0 Execution Report (Technical EN / Business VI)"
contract: "docs/planning/requirement-contract-ml-e2e-recovery.json"
certification_report: "docs/reports/ml-e2e-recovery-certification.md"
target_sprint: "ml-e2e-recovery-v1"
date: "2026-11-20"
version: "v2.17.0"
status: "PASSED (10/10 Layers Verified, Exit Code 0)"
auditor: "Institutional Quality Gate v4.0 (/qa-pro)"
---

# 🛡️ QA PRO REPORT v4.0 — Dinh So ML End-to-End Recovery (`v2.17.0`)

- **Thời gian kiểm định:** `2026-11-20 08:45:22 +07:00`
- **Phạm vi (Scope):** Wave 1–5 ML Recovery (`audit_champion_gene.py`, `reality_gap_evaluator.py`, `daily_champion_auditor.py`, `hierarchical_trainer.py`, `base_stream_trainer.py`, `trainer_combo_meta.py`, `combo_score_exporter.py`, `cloud_dispatch.py`, `hub_client.py`, `post_promote_hook.py`, `pipeline_state.py`, `autonomous_pipeline.py`, `candidate_harvester.py`, `model_registry.py`, `model_inference.py`, `db_persistence.py`, `freshness_guard.py`, `ml_inference_runner.py`, `b2_calibrator.py`, `swarm_consensus_matrix.py`, `combinatorial_portfolio_engine.py`, `a_allocator.py`, `portfolio_executor.py`, `orchestrator.py`, `dinhso_engine.py`).
- **Hợp đồng kiểm chứng (Contract):** [requirement-contract-ml-e2e-recovery.json](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract-ml-e2e-recovery.json) — `5` Features, `35` Acceptance Criteria (`REC-01`..`REC-35`).

---

## 📊 Bảng Tổng Hợp Scorecard Bắt Buộc (10-Layer Institutional Gate v4.0)

| Layer | Nội Dung Kiểm Tra | Status | Bằng Chứng Thực Thi Thực Tế |
|:---|:---|:---:|:---|
| **L0** | Reality Audit (Code thật + 5 Invariants) | ✅ | [.abi_cache/tmp/qa_l0_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l0_ml_recovery.py): 5/5 Invariants PASS + `freshness_guard --check-only` (`is_fresh: true`, `2026-11-19`) |
| **L1** | Contract Source Verification | ✅ | [.abi_cache/tmp/qa_l1_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l1_ml_recovery.py): `5` features, `35` ACs, schema 3 tầng hợp lệ |
| **L2** | Environment & `py_compile` | ✅ | [.abi_cache/tmp/qa_l2_syntax_configs.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l2_syntax_configs.py): `29/29` files Python compile exit 0 + 4 configs/notebook hợp lệ |
| **L3** | Security & Payload Guard | ✅ | [.abi_cache/tmp/qa_l3_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l3_ml_recovery.py): `0` secret lộ lọt, Payload Guard `50MB` nguyên vẹn + `taxonomy_guard --no-heal` (`[PASS]`, 0 vi phạm) |
| **L4** | Unit & Negative Path Testing | ✅ | Wave 1–4 `30/30` PASS (trong pytest tổng) + [.abi_cache/tmp/qa_l4_negative_paths.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l4_negative_paths.py) `7/7` Negative cases PASS |
| **L5** | Interface Contract Testing | ✅ | [.abi_cache/tmp/qa_l5_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l5_ml_recovery.py): `4/4` Schema/Signature Parity giữa SSoT Registry, B2, Tensor `100x33`, Hierarchical PCA & DB Persistence PASS |
| **L6** | End-to-End Smoke Test (Data Thật) | ✅ | [.abi_cache/tmp/qa_l6_smoke_real_data.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l6_smoke_real_data.py): Pipeline dữ liệu thật ngày `2026-11-19` (`dinhso.db` + Parquet + `model.pkl`), `0` exception, Fail-Closed `0 VND` |
| **L7** | Performance & Latency SLA | ✅ | [.abi_cache/tmp/qa_l7_latency_sla.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l7_latency_sla.py): Prep `9.4ms < 5000ms`, Inference `12.84ms`, Allocator `1.4ms`, Registry `10.0ms` (đều `< 200ms`) |
| **L8** | 3-Tier Feature Compliance | ✅ | [.abi_cache/tmp/qa_l8_3tier_compliance.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l8_3tier_compliance.py): `35/35 ACs passed` (`ALL_FEATURES_3TIER_VERIFIED`) |
| **L9** | UI DOM Compliance Audit & Build | ✅ | [.abi_cache/tmp/qa_l9_ui_audit.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l9_ui_audit.py) (`5` Core Panels + `api.js` PASS) + `vite build` (`2375 modules`, `3.22s`, exit 0) |
| **L10** | Full Regression Guard | ✅ | `pytest` toàn hệ thống trong phiên: `414 passed, 1 skipped, 0 failed` (`116.24s`) |

---

## 🔬 Chi Tiết Bằng Chứng Thực Thi Từng Tầng (Layer Execution Evidence — EN / VI)

### Layer 0 — Reality Audit & 5 Invariants Định Lượng
Script kiểm chứng: [qa_l0_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l0_ml_recovery.py)
1. **Two-Tier Gate ([base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L232)):** Khẳng định điều kiện `pnl_10y > 0` (`L2585`) và ngưỡng `min_dsr = 0.95` (`DSR_PROMOTE_THRESHOLD`, `L2520`).
2. **Embargo Isolation ([base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L2026)):** `EMBARGO_DAYS` mặc định `30` tại cả `L1737` và `L2026`.
3. **Vault Cutoff SSoT ([partition_loader.py](file:///e:/GrowMindset/Dinh%20so/src/data/partition_loader.py#L237-L260)):** `get_vault_cutoff_date()` trả đúng `"2026-04-18"`, khớp block `121` trong [partition_manifest.json](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json#L755-L759).
4. **Live PCA Transform Parity ([model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L655)):** `resolve_model_pca_encoder()` phân giải theo `f"{p.stem}_pca_encoder.pkl"` với chốt `PCA-GUARD` và gọi `pca_enc.transform(...)` (`L1132–L1188`).
5. **3-Tier Circuit Breaker ([dynamic_leverage_policy.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_leverage_policy.py#L53-L65)):** Đo thực tế ở `base_kelly = 0.10`: `DD=5% -> 0.10`, `DD=12% -> 0.05` (`0.5x`), `DD=22% -> 0.025` (`0.25x`), `DD=35% -> 0.0` (`NO_TRADE`).
6. **Freshness Guard:** `.venv\Scripts\python.exe -m src.pipeline.freshness_guard --check-only` trả về `{"is_fresh": true, "latest_draw_date": "2026-11-19", "missing": []}` (exit `0`).

### Layer 1 — Contract Source Verification
Script kiểm chứng: [qa_l1_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l1_ml_recovery.py)
- Nạp thành công [requirement-contract-ml-e2e-recovery.json](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract-ml-e2e-recovery.json):
  - `WAVE-1-AUDIT`: `8` ACs
  - `WAVE-2-TRAIN-WFO`: `9` ACs
  - `WAVE-3-CLOUD-PROMOTE`: `9` ACs
  - `WAVE-4-INFERENCE-ALLOCATOR`: `8` ACs
  - `WAVE-5-ALPHA-CERT`: `1` AC
- Tổng: **`5` Features, `35` ACs**; `100%` ACs đủ cấu trúc `backend_evidence`, `api_evidence`, `frontend_evidence`.

### Layer 2 — Environment & Syntax Compilation
Script kiểm chứng: [qa_l2_syntax_configs.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l2_syntax_configs.py)
- Biên dịch `py_compile` thành công `29/29` tệp Python trong scope recovery (zero `SyntaxError`).
- Kiểm tra parse hợp lệ `cloud_train_pipeline.ipynb`, `autotrain_config.json`, `config/evolution_engine.yaml`, `config/trade_champions.json`.

### Layer 3 — Security, Cloud Payload Filter Guard & Taxonomy Guard
Script kiểm chứng: [qa_l3_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l3_ml_recovery.py)
- Quét toàn workspace: `0` tệp `.pem`, `.key`, `.env.production` lộ lọt.
- Khẳng định tại [hub_client.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py#L46-L48): `MAX_FILE_SIZE_BYTES = 50MB`, `ALLOWED_EXTENSIONS = {'.joblib', '.json', '.pkl'}`, `FORBIDDEN_EXTENSIONS` chặn `.jsonl`, `.db`, `.sqlite`, `.log`, `.txt`, `.zip`; `export_to_kaggle_staging` sạch (`< 500MB`).
- Chạy `tools/taxonomy_guard.py --no-heal`: `[PASS] Source code is clean. No sensitive words found.` (exit `0`).

### Layer 4 — Unit Tests & Negative Path Testing
Script kiểm chứng nhánh âm: [qa_l4_negative_paths.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l4_negative_paths.py)
- **NEG-1:** `get_payout("MB", "unknown_stream_xyz")` ném `ValueError` (chặn fallback `top2`).
- **NEG-2:** `SwarmConsensusMatrix` xử lý đầu vào rỗng `{}` và vector toàn `0` trả về `stream_probas` toàn `None`, không crash.
- **NEG-3:** `B2_Calibrator` kẹp biên `0.0` và `1.0` về `(0, 1)` hữu hạn.
- **NEG-4:** `CombinatorialPortfolioEngine` chặn xác suất `0.95` vượt `PROBABILITY_CEILING`, tổng chi phí `0.0 ₫`.
- **NEG-5:** `ModelRegistry.get_best_model_path("m9", "nonexistent")` trả `None`.
- **NEG-6:** `A_Allocator` thiếu policy v2 với 1 stream chặn cứng `NO_TRADE` (`MISSING_ALLOCATOR_V2_POLICY`).
- **NEG-7:** `pipeline_state._atomic_write()` với Windows NTFS retry không để sót tệp `.tmp`.
- **Unit Test Suite Scope:** Toàn bộ `30/30` tests trong `tests/test_ml_recovery_wave1..4*.py` đạt **PASSED** trong lượt chạy tổng ở Layer 10.

### Layer 5 — Interface Contract Testing
Script kiểm chứng: [qa_l5_ml_recovery.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l5_ml_recovery.py)
- `ModelRegistry.get_best_model_path("m1", "match2")` và `get_best_model_path("MB_m1_match2")` đồng nhất với `select_champion_path("m1", "match2")`.
- Chuỗi `B2_Calibrator` $\to$ `SwarmConsensusMatrix` (`tensor_matrix (100, 33)`, 7 keys `stream_probas`) $\to$ `CombinatorialPortfolioEngine` (6 targets) $\to$ `DynamicLeveragePolicy` $\to$ `A_Allocator.format_telegram_report()` khớp hoàn toàn schema.
- `HierarchicalWrapper` + sibling `pca_encoder.pkl` + `encode_maps.json` + `Match2Trainer.prepare_data_with_index()`: `((200, 93) -> (200, 2))`, tổng xác suất hàng `= 1.0`.
- `db_persistence._get_active_champion_threshold("m1_match2")` trả tuple 4 phần tử đồng bộ với `resolve_p_abs("m1_match2")`.

### Layer 6 — End-to-End Smoke Test (Dữ Liệu Thật)
Script kiểm chứng: [qa_l6_smoke_real_data.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l6_smoke_real_data.py)
- Nạp dữ liệu thật từ `dinhso.db`, `cache/regime_stats_12d_MB.parquet`, và `cache/features/851e221b6fcb48bfbf56768095a8c888` ngày mới nhất `2026-11-19` (`100` con số).
- Kết quả: `max_raw = 0.5330 -> max_cal = 0.2647` (qua `B2_Calibrator`), `top2/top3 = None` (cô lập bởi `SwarmConsensusMatrix`), Circuit Breaker DD `22% -> DEFENSIVE`, `portfolio_cost = 0.0`, `allocator_cost = 0.0 VND`, `0` exception.

### Layer 7 — Performance & Latency SLA
Script kiểm chứng: [qa_l7_latency_sla.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l7_latency_sla.py)
- **Feature Prep + PCA Transform (100 dòng thật):** Median **`9.40 ms`**, P95 **`10.66 ms`** (SLA `< 5,000 ms`).
- **Live Inference Scoring (100 số / ngày):** Median **`12.84 ms`**, P95 **`14.50 ms`** (SLA `< 200 ms`).
- **Full Allocation Pipeline (B2 + Tensor + Combinatorial + Leverage):** Median **`1.40 ms`**, P95 **`2.07 ms`** (SLA `< 200 ms`).
- **`ModelRegistry.get_best_model_path`:** Median **`10.00 ms`**, P95 **`12.97 ms`** (SLA `< 200 ms`).

### Layer 8 — 3-Tier Feature Compliance Assertion
Script kiểm chứng: [qa_l8_3tier_compliance.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l8_3tier_compliance.py)
- **Kết quả:** **`35/35 ACs` PASSED (`ALL_FEATURES_3TIER_VERIFIED`)**, `0` thiếu sót Backend, Config (`autotrain_config.json#cloud_train.max_hours`) hay FastAPI routes (`GET /api/pipeline/cloud_status`, `POST /api/pipeline/run-autonomous-cycle` tại [dinhso_engine.py](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py#L2368)).

### Layer 9 — UI DOM Compliance Audit & Frontend Production Build
Script kiểm chứng: [qa_l9_ui_audit.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/qa_l9_ui_audit.py)
- Xác nhận `5` JSX components trọng yếu (`Overview.jsx` via `getConfidenceStatus`, `Leaderboard.jsx`, `AutoTrainManager.jsx`, `MlAuditHub.jsx`, `AllocatorWidget.jsx`) và bindings `/confidence-status`, `/pipeline/cloud_status`, `/pipeline/run-autonomous-cycle` trong [api.js](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/services/api.js).
- Biên dịch sản phẩm React (`vite build`): `✓ 2375 modules transformed`, `✓ built in 3.22s`, exit code `0`.

### Layer 10 — Full Regression Guard
Lệnh thực thi:
```powershell
.venv\Scripts\python.exe -m pytest tests/unit/ tests/test_hierarchical_fallback.py tests/test_wfo_splitter.py tests/test_combo2_settlement_contract.py tests/test_combo_thr_pct_refactor.py tests/test_sprint53_anti_overfit.py tests/test_evolution_phase0_5.py tests/test_evolution_phase1.py tests/test_ml_recovery_wave1_audit.py tests/test_ml_recovery_wave2_train_wfo.py tests/test_ml_recovery_wave3_cloud_promote.py tests/test_ml_recovery_wave4_inference_allocator.py -q --tb=short
```
- **Kết quả quan sát trực tiếp:** **`414 passed, 1 skipped, 0 failed`** trong `116.24s`.

---

### 🎯 KẾT LUẬN
- **Verdict:** ✅ **QA PASSED (10/10 Layers Verified)**
- **Gap Summary:** Không còn AC hay lỗi hồi quy nào tồn đọng (`35/35` ACs PASS, `414` pytest PASS, `0` failed). Trạng thái Alpha định lượng được chứng nhận Outcome B (Fail-Closed `NO_TRADE` bảo vệ vốn 100%) tại [ml-e2e-recovery-certification.md](file:///e:/GrowMindset/Dinh%20so/docs/reports/ml-e2e-recovery-certification.md).
- **Confidence Level:** 100% (Contract-Driven Execution Evidence).
