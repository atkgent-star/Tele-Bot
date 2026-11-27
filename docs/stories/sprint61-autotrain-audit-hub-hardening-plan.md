---
title: "Sprint 61 (Code-Ready) — AutoTrain Manager & ML Audit Hub Hardening (90d Sandbox, 8-Metric SSoT, Cloud Dispatch & UI Parity)"
description: "Kế hoạch Code-Ready & QA-Checkpoint cho Sprint 61: (1) Diệt tận gốc 2 bẫy tử thần Stage 3 (STRICT_OOS_ZERO_DAYS) & Stage 4 (HORIZON_NOT_EVALUABLE) và khôi phục dữ liệu Astro thật cho M2ElementRouter; (2) Thống nhất công thức 8-Metric Audit SSoT (WinRate binary + multi_hit_rate_pct, Daily MaxDD, center_match3/center_top3 payout, downside-only drift, Gate 13 PromotionEvidence, lọc rác PF_* & dọn models_staging/); (3) Vá toàn diện Backend AutoTrain Manager (RLock chống deadlock, abort_reserved_intent, đồng bộ selected_models, Quick-Train an toàn shell=False, Webhook & Stale Recovery, Local Dispatcher & Harvester Lock); (4) Vá trọn bộ bug MlAuditHub.jsx & AutoTrainManager.jsx (Reset Cloud Lock, stale closure, positive_cells falsy, SYNTHETIC_FALLBACK); (5) Bộ TDD 20/20 ACs, đồng bộ SOP/Docs và 3 cổng QA Checkpoints (CP-0..CP-2)."
sprint_id: "sprint-61-autotrain-audit-hub-hardening"
created_at: "2026-11-26T18:56:00+07:00"
updated_at: "2026-11-26T18:56:00+07:00"
council_review_round: 1
status: "GRILL_ME_ALIGNED_READY_FOR_IMPLEMENT"
tags: [plan, prd, code-ready, sprint61, autotrain-manager, ml-audit-hub, 90d-sandbox, 8-metric-audit, cloud-dispatch, frontend, qa-checkpoints]
related_docs:
  - docs/analysis/features/autotrain-audit-hub-bug-analysis.md
  - docs/planning/prd.md
  - docs/planning/prd-autotrain-closed-loop-v3.md
  - docs/planning/requirement-contract.json
  - docs/planning/requirement-contract-sprint61-autotrain-audit-hub.json
  - docs/plans/task.md
  - docs/stories/sprint60-sota-selective-regime-plan.md
---

# Sprint 61 (Code-Ready): Khắc Phục Toàn Diện AutoTrain Manager & ML Audit Hub (90d Sandbox, 8-Metric Audit SSoT, Cloud Dispatch & Frontend Parity)

> [!IMPORTANT]
> **Mục tiêu cốt lõi:**
> 1. **Mở thông mạch kiểm định khép kín Stage 1 → Stage 8:** Triệt tiêu hoàn toàn 2 bẫy tử thần P0 khiến 100% ứng viên Cloud Train mới bị xếp `FAIL` oan (`STRICT_OOS_ZERO_DAYS` ở Stage 3 và `HORIZON_NOT_EVALUABLE` ở Stage 4), đồng thời bảo toàn nguyên vẹn nguyên tắc **Fail-Closed** khi dữ liệu thực sự thiếu (`tests/unit/test_reality_gap_horizon.py`).
> 2. **Thống nhất Chuẩn Đo Lường (SSoT) & Khôi phục Parity:** Nạp dữ liệu Astro thật (`regional_astro_cache.parquet`) cho `M2ElementRouter` xuyên suốt Train ↔ Sandbox ↔ Live; đồng bộ công thức 8-Metric Audit, bật cưỡng chế `PromotionGate` Gate 13 theo config và dọn sạch dữ liệu nhiễu (`PF_*_audit.json`, staging mồ côi, `kaggle.json`).
> 3. **Cứng hóa Hạ tầng AutoTrain & Giao diện Vận hành:** Diệt deadlock `RLock`, vá `coord._mark_failed`, đóng split-brain `selected_models`, chuẩn hóa Quick-Train/Webhook/Stale-Recovery, vá sạch bug `MlAuditHub.jsx` & `AutoTrainManager.jsx` và đồng bộ tài liệu SOP.

---

## 1. Executive Summary & Dataflow Architecture (Bilingual)

### 1.1 Overview (English — For AI Agent)
- **Feature Name:** AutoTrain Manager & ML Audit Hub End-to-End Hardening (Sprint 61).
- **Evidence Baseline:** All 15 defect clusters (`BUG-61-01..BUG-61-15`) are verified against live code, runtime logs, API responses (`:8888`, `:8090`), and test suites in [autotrain-audit-hub-bug-analysis.md](../analysis/features/autotrain-audit-hub-bug-analysis.md).
- **Architectural Strategy:** Fix every defect at its canonical Single Source of Truth (SSoT) without breaking backward compatibility for the 3 grandfathered legacy Champions or weakening any Sprint 59/60/60.1 statistical gate (`roi_lcb > 0`, `DSR >= 0.80`, `p_perm < 0.05`, `n_vault_trades > 0`, Cloud Payload `< 50MB/file` & `< 500MB` ZIP).

### 1.2 Tóm Tắt Nghiệp Vụ (Vietnamese — Cho Hội Đồng & QA)
Sprint 61 chia làm **5 Epics** thực thi tuần tự qua **3 Cổng Kiểm Định QA (`CP-0`, `CP-1`, `CP-2`)**:
1. **`E-61A` (Diệt 2 Bẫy Tử Thần ML Audit Hub & Nối Astro M2):** Lưu `vault_cutoff_date` / `train_end` / `oos_daily_pnls` từ Trainer; ưu tiên khóa cắt dữ liệu thật trong Stage 3; truyền đủ `holdout_daily_pnls` + `sandbox_daily_pnls` vào Stage 4 `check_horizon_alignment()`; nạp `regional_astro_cache.parquet` cho `M2ElementRouter` ở Train/Sandbox/Live.
2. **`E-61B` (Chuẩn Hóa 8-Metric SSoT, PromotionGate & Dọn Staging):** Thống nhất `win_rate` nhị phân (+ thêm `multi_hit_rate_pct`), MaxDD gom theo ngày, sửa payout `center_match3`/`center_top3`, chỉ phạt drift chiều giảm (`downside-only`), bật Gate 13 theo config, lọc `PF_*_audit.json` & orphan staging khỏi API, sửa nút Manual Audit (`--full`), dọn 53 file rác (`kaggle.json`, ...) trong `models_staging/`.
3. **`E-61C` (Cứng Hóa Backend AutoTrain & Cloud Dispatch):** Đổi `RLock`, thêm `abort_reserved_intent()`, đóng split-brain `selected_models`, sửa Quick-Train `shell=False` + `--module`/`--stream`, hoàn thiện Webhook + `try_recover_stale_state()`, sửa Local Dispatcher / `is_trainer_running` / Atomic Config / `pipeline_state.py` namespace / Harvester lock.
4. **`E-61D` (Vá Frontend `MlAuditHub.jsx` & `AutoTrainManager.jsx`):** Sửa stale closure chọn Portfolio, sửa `positive_cells || 27` thành `?? 0`, nhận diện `SYNTHETIC_FALLBACK`, bổ sung nút **Reset Cloud Lock**, dọn 5 model Tier 3 đã xóa, hiển thị `configError` & `cloudStatus.error`, sửa trùng DOM `id`.
5. **`E-61E` (TDD 20/20 ACs, Đồng Bộ SOP & QA Gate):** Viết bộ test tự động toàn diện (Backend + Frontend), cập nhật 4 tài liệu SOP/Architecture/PRD bị lệch, nghiệm thu `CP-2` (pytest, vitest, Vite build, taxonomy guard, leakage scan, Cloud ZIP check).

### 1.3 Fixed Closed-Loop Architecture Diagram

```mermaid
flowchart LR
    UI["AutoTrainManager.jsx & MlAuditHub.jsx"] -->|"Reset Lock / Synced Models / Active Audit"| API["dinhso_engine.py (:8888)"]
    API -->|"RLock + abort_reserved_intent"| CD["CloudDispatchCoordinator"]
    CD -->|"ZIP < 500MB (docs/data/ parquet)"| CGH["Cloud GPU Hub (:8090) / Kaggle"]
    CGH -->|"Webhook COMPLETED / FAILED"| API
    CGH -->|"Harvest + Staging Lock"| HARV["CandidateHarvester (models_staging/)"]
    HARV -->|"vault_cutoff_date + oos_daily_pnls + Astro parquet"| S3["Stage 3: 90d Sandbox (RealityGapEvaluator)"]
    S3 -->|"sandbox_daily_pnls + daily_pnls + Canonical 8-Metric"| S4["Stage 4: 8-Metric Audit & Horizon Alignment"]
    S4 -->|"PromotionGate (Gate 1..13 + Config Evidence)"| S5["Stage 5..8: Promote / Shadow / Rollback"]
    S5 -->|"Filtered Champions (No PF_* / No Orphans)"| UI
```

---

## 2. Code-Ready Architecture, Interfaces & Contracts (Technical — EN)

### 2.1 Exact Module & Symbol Contracts

| File | Symbol / Anchor | Exact Code-Ready Contract |
|---|---|---|
| `src/strategy/trainers/base_stream_trainer.py` | `_save_swarm_champion_with_audit()` (`~L3050-3131`), Final Retrain (`~L5054-5090`, `L5245`) | Persist `"vault_cutoff_date": _vault_cutoff_str`, `"train_end": str(max(_df_retrain_src["date"]))` (ISO `YYYY-MM-DD`), and compact `"oos_daily_pnls": [round(float(v), 2), ...]` (daily flat-bet OOS PnLs in VND aggregated chronologically from `oos_log`) inside `{base}_threshold.json`; set `lineage.train_date_range` from `_df_retrain_src` (actual active pool) instead of `df_full`. Keep `"trained_at"` for audit metadata. |
| `src/strategy/reality_gap_evaluator.py` | `_resolve_strict_oos_cutoff_with_ref()` (`~L642-670`) | Two-tier cutoff resolution: **Tier 1 (Data-split SSoT)** = `max` of present valid dates among `("vault_cutoff_date", "train_end", "train_end_date", "cutoff_date")` → if absent, Tier-1 backward-compat fallback to `promotion_evidence.design_cutoff_date` (rescues already-running Sprint 60.1 Cloud job `master_20261126_091951`). **Tier 2 (Legacy fallback ONLY when Tier 1 is completely absent)** = `max` among `("trained_at", "harvested_at", "model_mtime")`. Return `(cutoff_date, source_key)` clearly reflecting Tier 1 when present. |
| `src/strategy/reality_gap_evaluator.py` | `calculate_candidate_audit()` (`~L1247-1262`, `L1105-1147`), `_load_payout_config()` (`~L272-277`), `_build_feature_matrix_90d()` (`~L493`), `evaluate_drift()` (`~L2086-2183`) | (1) Output `"sandbox_daily_pnls"` (list of daily VND sums from `day_pnl_log`/`ledger.tickets` grouped by `date`) and `"daily_pnls"` (resolved priority: `gene_data["oos_daily_pnls"]` → `{base}_equity_curve.json` consecutive diffs → `{base}_oos_audit.jsonl` daily sums; stays `[]` if genuinely absent so fail-closed tests pass).<br>(2) Unify `sandbox_simulated["win_rate"]` as **binary ticket win rate (%)** AND emit `"multi_hit_rate_pct"` (`total_hits / total_trades * 100`).<br>(3) Match `"center_match3"` before `"match3"` and `"center_top3"` before `"top3"` in payout resolver.<br>(4) Compute `delta_win_rate_pct = max(0.0, lab_win_rate - live_sim_win_rate)` (downside-only FAIL; log upside `> 35%` as non-blocking `INFO`/`WARN` note).<br>(5) Normalize `participation_drift_pct` by trades-per-day when `lab_days > 0`.<br>(6) Add `120d` lookback warmup when `_build_feature_matrix_90d()` cache-misses. |
| `src/mlops/autonomous_pipeline.py` | Stage 4 Horizon Alignment (`~L460-478`) | Extract `holdout_pnls = audit_res.get("daily_pnls") or []` and `sandbox_pnls = audit_res.get("sandbox_daily_pnls")` (if missing, derive daily sums from `audit_res.get("ledger", {}).get("tickets", [])` grouped by `date`). Pass **both** `holdout_daily_pnls=holdout_pnls, sandbox_daily_pnls=sandbox_pnls` to `ev.check_horizon_alignment(...)`. Preserve fail-closed `HORIZON_NOT_EVALUABLE` block whenever either series is genuinely empty! |
| `src/strategy/trainers/m2_element_router.py` | `load_daily_astro_records(dates, region="MB", parquet_path="docs/data/regional_astro_cache.parquet")` *(NEW)* | Module-level LRU/path-mtime cached loader returning `Dict[str, Dict[str, Any]]` keyed by `YYYY-MM-DD` with `bazi_features`, `qimen_features`, `ziwei_features` parsed safely (JSON string or dict). Graceful fallback to `{}` stub ONLY when parquet file does not exist (unit tests). Wired into `BaseStreamTrainer` (`~L1869, L5159`), `RealityGapEvaluator` (`~L829`), and `ModelInference` (`~L1900`). |
| `src/mlops/canonical_metrics.py` | `compute_canonical_metrics()` (`~L149-175`) | Keep binary `win_rate_pct` (`bool(t.get("hit"))`); add additive `multi_hit_rate_pct` (`sum(hits)/n*100`). When tickets contain non-empty `"date"`, compute `max_drawdown_vnd` on chronological daily aggregated PnLs (eliminates fake intraday ticket-order DD while keeping 100% compatibility with 1-ticket-per-day unit tests). |
| `src/mlops/promotion_gate.py` & `config/evolution_engine.yaml` & `src/scripts/audit_champion_gene.py` | Gate 13 (`~L326`), `promotion_gate.require_promotion_evidence`, `audit_one_champion()` (`~L608`) | Load default `require_promotion_evidence` from `config/evolution_engine.yaml#promotion_gate.require_promotion_evidence` (`true` in production; skipped for `legacy_grandfathered` bundles; explicit `policy` dict override honored so existing unit tests stay green). Pass explicit `staging_dir` in `audit_one_champion()`. |
| `src/mlops/cloud_dispatch.py` | `_THREADING_LOCK_FALLBACK` (`~L73`), `abort_reserved_intent()`, `try_recover_stale_state()` (`~L226-252`) | (1) Change `_THREADING_LOCK_FALLBACK` to `threading.RLock()`.<br>(2) Implement `abort_reserved_intent(intent_id: str, error_msg: str)` transitioning `RESERVED` → `RETRYABLE_FAILED` + clearing `active_intent`.<br>(3) In `try_recover_stale_state()`: mark `FAILED` (not `PARTIAL_COMPLETED`) when 0 shards completed & all failed; read timeout from `active_intent["payload"]["timeout_seconds"]` (fallback `max_hours` → `14400`); clear stale `recovered_reason` on fresh dispatch; sync `active_intent["shards"]` and top-level `state["updated_at"]`; cap `processed_jobs`, `hub_status`, `artifact_status` to latest 100 entries. |
| `src/mlops/hub_client.py` | `_resolve_target_models()` / `dispatch_cloud_train()` (`~L457`) | Replace unsafe 18-model `STAGE1_BASE_MODELS` empty-list fallback with `DEFAULT_CLOUD_MODELS = ["m1_match2", "m2_match2", "m3_match2"]`. Preserve Cloud Train Payload Guard (`ALLOWED_EXTENSIONS`, `FORBIDDEN_EXTENSIONS`, `50MB` hard cap) 100% untouched. |
| `src/mlops/audit_hub_service.py` | `trigger_manual_audit()` (`~L32`) | Support `mode: str = "active"` passing `--full` (or non-25h full audit flag on `daily_champion_auditor.py`) so clicking "Chạy Kiểm Toán" actually refreshes all active Champions instead of returning a silent 25h no-op. |
| `src/mlops/pipeline_state.py` & `src/mlops/candidate_harvester.py` | `PipelineStateManager` (`~L19`), `autonomous_harvester_job()` (`~L742`) | Namespace state files (`autonomous_{job_id}.json` vs `post_promote_{job_id}.json`) so 6-stage and 8-stage schemas never collide. In `candidate_harvester.py`, read CGH artifact root from env `CGH_ARTIFACTS_DIR` / config (fallback relative path) and wrap `models_staging/` writes inside `cloud_candidate_staging.lock`. |
| `src/dinhso_engine.py` | `L27-148`, `L517`, `L576-660`, `L2468`, `L2772-3060`, `L3322-3581` | (1) Replace `coord._mark_failed(...)` → `coord.abort_reserved_intent(...)`.<br>(2) Fix `POST /api/pipeline/train`: HTTP 400 if `model_id not in TRAINER_SCRIPT_MAP`, `shell=False` list args, append `--module`/`--stream`, conditional `--loops`, remove `train_all_streams`.<br>(3) Fix `training_callback`: close `dispatch_status`/`active_intent` on terminal `FAILED`/`DEAD_LETTER` and immediately invoke `_process_cloud_artifact(job_id)` on `COMPLETED`.<br>(4) Fix `GET /api/pipeline/mlops-pipeline-status`: exclude `PF_*_audit.json` (`"portfolio_id" in data`) & orphan staging `*_audit.json` (no matching `_threshold.json`).<br>(5) Fix `GET /api/pipeline/staging-candidates`: exclude `_preprocessing.json`, `_activation.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_element_router.joblib/.pkl` from `has_weights`.<br>(6) Fix Overnight Inference trigger guard, `a_allocator` budget/timeout parity, `is_trainer_running` `--module` filter, atomic `save_autotrain_config`, `append_jsonl_bounded` in reject/delete endpoints, deduplicate `logging.basicConfig` & imports. |
| `src/frontend_app/src/components/MlAuditHub.jsx` | `L60-100`, `L196`, `L392`, `L489`, `L588`, `L719`, `L1139` | Use `selectedPortfolioRef = useRef(selectedPortfolio)` inside 8s polling; change `positive_cells || 27` → `positive_cells ?? 0` (render real sensitivity matrix when present); match `['SYNTHETIC_FALLBACK', 'SYNTHESIZED_PLACEHOLDER'].includes(inference_mode)`; render dynamic date window + payout label from API response; fix typo `"Chính sách policy"`. |
| `src/frontend_app/src/components/AutoTrainManager.jsx` & `src/frontend_app/src/services/api.js` | `ALL_MODELS`, `handleSave`, `resetCloudTrainLock`, Shard Cards (`L519`), Telemetry | Add `resetCloudTrainLock()` in `api.js` + Emergency Reset Lock button (with confirm); remove 5 deleted Tier-3 models (`vip_ensemble`, `de`, `xien`, `l3_cang`, `3_cang`); allow every active Tier 1 & Tier 2 model to be independently selected by the user for **Local** (`config.models`) and/or **Cloud** (`cloud_train.selected_models`), saving both explicitly via `handleSave()` with both Manual Push & Cloud Scheduler reading `cloud_train.selected_models`; expose `drift_cooldown_days`; render `configError` banner, `cloudStatus.error` (`REQ-F-007`), `timePerModel` preview, and v5.3/60.1 telemetry pill; remove dead `cloudConfig` state; fix duplicate DOM `id={`shard-progress-card-${idx + 1}`}` + `data-testid="shard-progress-card"`; update stale CPCV badge & dynamic model count text. |

### 2.2 Canonical JSON Additive Contracts (Backward Compatible)

```json
// {base}_threshold.json (Sprint 61 additive keys — 100% compatible with legacy bundles)
{
  "vault_cutoff_date": "2026-09-25",
  "train_end": "2026-09-24",
  "trained_at": "2026-11-26 19:00:00",
  "oos_daily_pnls": [155000.0, -23000.0, 57000.0]
}
```

```json
// {base}_audit.json (Stage 3 + Stage 4 unified SSoT additive keys)
{
  "strict_oos_cutoff": "2026-09-25",
  "strict_oos_cutoff_source": "vault_cutoff_date",
  "sandbox_daily_pnls": [-23000.0, 57000.0, 137000.0],
  "daily_pnls": [155000.0, -23000.0, 57000.0],
  "sandbox_simulated": {
    "win_rate": 24.5,
    "multi_hit_rate_pct": 28.9
  },
  "canonical_metrics": {
    "win_rate_pct": 24.5,
    "multi_hit_rate_pct": 28.9,
    "max_drawdown_vnd": 184000.0
  }
}
```

### 2.3 End-to-End Parity Matrix

| Dimension | Train (`BaseStreamTrainer`) | Stage 3 Sandbox (`RealityGapEvaluator`) | Stage 4 Audit (`canonical_metrics` & `autonomous_pipeline`) | Live & Frontend (`ModelInference`, `MlAuditHub`, `AutoTrainManager`) |
|---|---|---|---|---|
| **Strict OOS Cutoff** | Persists `vault_cutoff_date` & `train_end` | Tier 1 (`vault_cutoff_date`/`train_end`) > Tier 2 (`trained_at`) | Consumes Stage 3 real OOS window (never `0` days for valid Vault candidate) | Displays exact dynamic cutoff & window dates |
| **Horizon PnLs** | Persists `oos_daily_pnls` | Emits `sandbox_daily_pnls` + resolved `daily_pnls` | Passes BOTH to `check_horizon_alignment()`; fail-closed if genuinely `[]` | Shows real `PASS`/`FAIL` + CI bounds (no false `HORIZON_NOT_EVALUABLE`) |
| **M2 Astro Context** | `load_daily_astro_records()` (`regional_astro_cache.parquet`) | Same shared loader | Replays identically in audit | Same shared loader in `ModelInference` |
| **WinRate & MaxDD** | Binary ticket WR + `multi_hit_rate_pct`; daily DD | Binary ticket WR + `multi_hit_rate_pct`; daily DD | Binary `win_rate_pct` + `multi_hit_rate_pct`; daily `max_drawdown_vnd` | Displays clean Champion 8-Metric rows (no `PF_*` or orphan noise) |

---

## 3. Epics, User Stories & Acceptance Criteria (5 Epics, 7 User Stories, 20 ACs)

| Epic ID | Epic Name | Priority | Stories | Tasks | Est. Effort |
|---|---|---|---|---|---|
| **E-61A** | Stage 3/4 Death Traps & M2 Real Astro Parity | **P0** | `US-611`, `US-612` | `T-61-01..03` | 1.5d |
| **E-61B** | 8-Metric Audit SSoT, PromotionGate, API & Staging Hygiene | **P0** | `US-613`, `US-614` | `T-61-04..06` | 1.5d |
| **E-61C** | AutoTrain Backend Hardening (Dispatch, Webhook, Quick-Train, Scheduler) | **P0** | `US-615` | `T-61-07..09` | 2.0d |
| **E-61D** | Frontend Hardening (`MlAuditHub.jsx`, `AutoTrainManager.jsx`, `api.js`) | **P1** | `US-616` | `T-61-10..11` | 1.0d |
| **E-61E** | Automated TDD Suite, Docs/SOP Sync & 3-Checkpoint QA Gate | **P0** | `US-617` | `T-61-12..14` | 1.0d |

### Chi tiết 7 User Stories & 20 Acceptance Criteria (Khớp 1-1 với Contract JSON)

#### US-611: Eliminate Stage 3 `STRICT_OOS_ZERO_DAYS` & Stage 4 `HORIZON_NOT_EVALUABLE` Death Traps (`E-61A`)
- [ ] `AC-S61-01`: `BaseStreamTrainer._save_swarm_champion_with_audit()` SHALL persist `"vault_cutoff_date"` and `"train_end"` (actual max date of `_df_retrain_src`) in `{base}_threshold.json`; `RealityGapEvaluator._resolve_strict_oos_cutoff_with_ref()` SHALL prioritize Tier-1 data-split keys (`vault_cutoff_date`, `train_end`, `train_end_date`, `cutoff_date`) strictly over Tier-2 metadata timestamps (`trained_at`, `harvested_at`, `model_mtime`) so newly trained Vault-clean candidates evaluate real 60d OOS draws instead of failing with `STRICT_OOS_ZERO_DAYS`.
- [ ] `AC-S61-02`: `BaseStreamTrainer._save_swarm_champion_with_audit()` SHALL persist compact `"oos_daily_pnls"` in `{base}_threshold.json`, and `RealityGapEvaluator.calculate_candidate_audit()` SHALL output `"sandbox_daily_pnls"` and resolved `"daily_pnls"` (`oos_daily_pnls` → `_equity_curve.json` diffs → `_oos_audit.jsonl` daily sums; staying `[]` if genuinely missing).
- [ ] `AC-S61-03`: `autonomous_pipeline.py` Stage 4 SHALL pass BOTH `holdout_daily_pnls` and `sandbox_daily_pnls` into `ev.check_horizon_alignment(...)` so real candidates with non-empty holdout & sandbox daily PnLs are genuinely evaluated (no false `HORIZON_NOT_EVALUABLE`), while preserving 100% fail-closed `NOT_EVALUABLE` blocking when either array is genuinely empty (`test_reality_gap_horizon.py` stays green).

#### US-612: Real Astro Data Parity for `M2ElementRouter` (`E-61A`)
- [ ] `AC-S61-04`: `src/strategy/trainers/m2_element_router.py` SHALL provide cached `load_daily_astro_records(dates, region="MB", parquet_path="docs/data/regional_astro_cache.parquet")` (with graceful empty-dict fallback if parquet is absent in isolated unit tests), wired identically into `BaseStreamTrainer`, `RealityGapEvaluator`, and `ModelInference` so M2 element routing uses real Bazi/Qimen/Ziwei features across Train, Sandbox, and Live Inference.

#### US-613: 8-Metric Audit SSoT & PromotionGate Consistency (`E-61B`)
- [ ] `AC-S61-05`: `RealityGapEvaluator` and `canonical_metrics.compute_canonical_metrics()` SHALL report unified binary ticket `win_rate`/`win_rate_pct` alongside additive `multi_hit_rate_pct`, compute `max_drawdown_vnd` on chronologically aggregated daily PnLs when ticket `"date"` is present, and match `"center_match3"`/`"center_top3"` before `"match3"`/`"top3"` in Sandbox payout resolution.
- [ ] `AC-S61-06`: `RealityGapEvaluator` SHALL compute downside-only `delta_win_rate_pct = max(0.0, lab_win_rate - live_sim_win_rate)` (logging upside outperformance `> 35%` as non-blocking warning only), normalize `participation_drift_pct` by trades-per-day when `lab_days > 0`, and apply `120d` lookback warmup when `_build_feature_matrix_90d()` cache-misses.
- [ ] `AC-S61-07`: `config/evolution_engine.yaml` SHALL define `promotion_gate.require_promotion_evidence: true` loaded as production default by `PromotionGate` Gate 13 (exempting `legacy_grandfathered` champions and honoring explicit `policy` test overrides), and `audit_champion_gene.audit_one_champion()` SHALL pass `staging_dir` explicitly.

#### US-614: Clean ML Audit Hub APIs, Working Manual Audit & `models_staging/` Security Hygiene (`E-61B`)
- [ ] `AC-S61-08`: `GET /api/pipeline/mlops-pipeline-status` SHALL exclude portfolio audits (`PF_*_audit.json` / `"portfolio_id" in data`) from the Champion 8-Metric list and exclude orphan staging `*_audit.json` files lacking a matching `*_threshold.json`; `GET /api/pipeline/staging-candidates` SHALL exclude `_preprocessing.json`, `_activation.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, and `_element_router.joblib/.pkl` from `has_weights`; `POST /api/pipeline/run-audit` (`audit_hub_service.py`) SHALL run an active full audit (`--full`) rather than a 25h no-op `--daily`.
- [ ] `AC-S61-09`: `models_staging/` SHALL be cleaned via a safe repeatable hygiene routine removing all polluted non-candidate artifacts (including sensitive `kaggle.json`, `package-lock.json`, metadata JSONs, and orphaned `*_audit.json`/`*.ubj` files) and verified clean with `0` credential leaks.

#### US-615: AutoTrain Backend Reliability — Cloud Dispatch, Webhook, Quick-Train & Local Scheduler (`E-61C`)
- [ ] `AC-S61-10`: `src/mlops/cloud_dispatch.py` SHALL use `threading.RLock()` for `_THREADING_LOCK_FALLBACK` (eliminating re-entrant deadlock) and expose `abort_reserved_intent(intent_id, error_msg)` called by `src/dinhso_engine.py:L517` in place of the non-existent `coord._mark_failed(...)`.
- [ ] `AC-S61-11`: `training_callback` webhook SHALL close `dispatch_status`/`active_intent` when the last shard reaches terminal `FAILED`/`DEAD_LETTER` and immediately trigger `_process_cloud_artifact(job_id)` on `COMPLETED`; `try_recover_stale_state()` SHALL classify 100%-failed shards as `FAILED` (not `PARTIAL_COMPLETED`), derive timeout from `active_intent.payload.timeout_seconds`, clear stale `recovered_reason`, sync `active_intent.shards` + top-level `updated_at`, and cap `processed_jobs`/`hub_status`/`artifact_status` size.
- [ ] `AC-S61-12`: `hub_client.py` SHALL replace the 18-model legacy `STAGE1_BASE_MODELS` fallback with safe `DEFAULT_CLOUD_MODELS = ["m1_match2", "m2_match2", "m3_match2"]`, `autotrain_config.json` & `/api/settings/autotrain` SHALL keep Cloud `selected_models` explicit and synced, and `POST /api/pipeline/train` SHALL validate `model_id` (HTTP 400 if unknown), run with `shell=False` list args, append `--module`/`--stream`, pass `--loops` only to trainers supporting it, and drop deprecated `train_all_streams`.
- [ ] `AC-S61-13`: `src/dinhso_engine.py` SHALL gate Overnight Dynamic Inference Trigger behind overnight `full_train` completion, align `a_allocator` budget vs kill timeout (removing duplicate `max_ram_mb`), match `--module` in `is_trainer_running`, use atomic write in `save_autotrain_config` and `append_jsonl_bounded` in reject/delete endpoints, and deduplicate `logging.basicConfig` & duplicate imports.
- [ ] `AC-S61-14`: `src/mlops/pipeline_state.py` SHALL namespace Autonomous (8-stage) vs Post-Promote (6-stage) state files to prevent schema collision, and `src/mlops/candidate_harvester.py` SHALL configure CGH artifact root via `CGH_ARTIFACTS_DIR`/config and acquire `cloud_candidate_staging.lock` before writing into `models_staging/`.

#### US-616: Frontend Hardening — `MlAuditHub.jsx`, `AutoTrainManager.jsx` & `api.js` (`E-61D`)
- [ ] `AC-S61-15`: `MlAuditHub.jsx` SHALL detect both `'SYNTHETIC_FALLBACK'` and `'SYNTHESIZED_PLACEHOLDER'`, preserve user-selected portfolio across 8s polling via `useRef`, replace `portfolioSens.positive_cells || 27` with `?? 0` (+ real cells), render dynamic date window & payout label from API data, and fix typo `"Chính sách policy"`.
- [ ] `AC-S61-16`: `api.js` & `AutoTrainManager.jsx` SHALL add `resetCloudTrainLock()` + Emergency **Reset Cloud Lock** button (with confirmation), remove 5 deleted Legacy Tier-3 models (`vip_ensemble`, `de`, `xien`, `l3_cang`, `3_cang`), and sync/display `cloud_train.selected_models` & `drift_cooldown_days` in settings.
- [ ] `AC-S61-17`: `AutoTrainManager.jsx` SHALL render `configError` banner, `cloudStatus.error` on `FAILED`/`DEAD_LETTER` (`REQ-F-007`), `timePerModel` preview, v5.3/60.1 telemetry pill (`payout_mode`, `primary_vehicle`, `graduated_throttle`), remove dead `cloudConfig` state, use unique `id={`shard-progress-card-${idx + 1}`}` + `data-testid="shard-progress-card"`, and update stale CPCV badge & dynamic model count text.

#### US-617: Comprehensive TDD Suite, Docs/SOP Sync & 3-Checkpoint QA Gate (`E-61E`)
- [ ] `AC-S61-18`: Automated TDD suites `tests/unit/test_sprint61_autotrain_audit_hub.py`, `src/frontend_app/src/components/AutoTrainManager.test.jsx`, and `src/frontend_app/src/components/MlAuditHub.test.jsx` SHALL cover all 20 ACs with `0` regressions on existing unit suites (`test_reality_gap_horizon.py`, `test_canonical_metrics.py`, `test_autotrain_gap_closure.py`, `test_closed_loop_drain_and_scope_hardening.py`, `test_autonomous_pipeline.py`, `test_promotion_gate.py`, `test_sprint60_sota_selective_regime.py`).
- [ ] `AC-S61-19`: `docs/sop/sop-cloud-train-hub.md`, `docs/sop/system-operations-sop.md`, `docs/architecture/system-architecture.md`, and `docs/planning/cloud-autotrain-manager-prd.md` (`REQ-F-009` superseded notice) SHALL be synced accurately to Sprint 60.1/61 contracts and real API payloads.
- [ ] `AC-S61-20`: Final QA Gate (`CP-2`) SHALL pass 100%: full pytest + vitest + `npm --prefix src/frontend_app run build`, `taxonomy_guard.py --no-heal`, `leakage_scan.py`, Cloud Payload dry-run (`< 500MB`, `bad_champ=0`, `0` `.jsonl`/`.db`), and clean `models_staging/` check.

---

## 4. Critical Use Cases (3 Core Flows)

### UC-611: Newly Harvested Cloud Champion Passes Stage 3 (90d Sandbox) → Stage 4 (8-Metric Audit) → PromotionGate
- **Actor:** Autonomous Closed-Loop Pipeline (`autonomous_pipeline.py`) / MLOps Operator.
- **Preconditions:** Cloud shard finishes with a Vault-clean Sprint 60.1 Champion bundle (`{base}.joblib`, `_threshold.json`, `_preprocessing.json`, optional `_element_router.joblib`).
- **Main Flow:**
  1. `BaseStreamTrainer` wrote `vault_cutoff_date`, `train_end`, and `oos_daily_pnls` into `_threshold.json`.
  2. `CandidateHarvester` acquires `cloud_candidate_staging.lock` and moves the verified bundle into `models_staging/`.
  3. Stage 3 (`RealityGapEvaluator`) selects Tier-1 `vault_cutoff_date` (ignoring `trained_at`), loads real Astro records from `regional_astro_cache.parquet` if M2 router enabled, evaluates real OOS draws after `vault_cutoff_date`, computes unified binary `win_rate` + `multi_hit_rate_pct` + daily `max_drawdown_vnd` + downside-only `delta_win_rate_pct`, and emits both `sandbox_daily_pnls` and `daily_pnls`.
  4. Stage 4 (`autonomous_pipeline.py`) passes both arrays to `check_horizon_alignment()`, runs 8-Metric canonical audit, and hands results to `PromotionGate` (Gates 1–13 with `require_promotion_evidence=true`).
  5. Candidate passes cleanly to `SHADOW_READY` / `PROMOTE_READY` and appears accurately in `MlAuditHub.jsx`.
- **Exception Flows:**
  - *E1 (Missing `oos_daily_pnls` and no equity/jsonl fallback):* `daily_pnls == []` → `check_horizon_alignment` returns `NOT_EVALUABLE`, `within_ci=False` → Stage 4 strictly blocks with `HORIZON_NOT_EVALUABLE` (Fail-Closed preserved).
  - *E2 (No draws exist after `vault_cutoff_date`):* `_strict_zero_oos = True` → Stage 3 strictly blocks with `STRICT_OOS_ZERO_DAYS`.

### UC-612: Cloud Train Dispatch Failure, Stale Recovery & Emergency Reset Lock
- **Actor:** Operator (via `AutoTrainManager.jsx`) / Background Scheduler (`dinhso_engine.py`).
- **Main Flow:**
  1. Operator saves `cloud_train.selected_models` (`m1/m2/m3_match2`) and clicks **Push to Cloud**.
  2. `CloudDispatchCoordinator` acquires re-entrant lock (`filelock` or `threading.RLock()`), reserves intent atomically, and dispatches `dinhso_core.zip` (`< 500MB`, `bad_champ=0`).
  3. CGH sends webhook `COMPLETED` → `dinhso_engine.py` updates shard, immediately triggers `_process_cloud_artifact(job_id)`, and closes `active_intent` once all shards reach terminal status.
- **Exception Flows:**
  - *E1 (Thread spawn exception after `reserve_intent`):* `dinhso_engine.py` calls `coord.abort_reserved_intent(intent_id, err)` → state safely transitions `RESERVED` → `RETRYABLE_FAILED`, lock released.
  - *E2 (All shards `FAILED`/`DEAD_LETTER`):* Webhook / `try_recover_stale_state()` marks job `FAILED` (never `PARTIAL_COMPLETED`), surfaces `cloudStatus.error` on `AutoTrainManager.jsx`, and closes `active_intent`.
  - *E3 (Manual Emergency Unlock):* Operator clicks **Reset Cloud Lock** (`POST /api/cloud-train/reset-lock`) → confirms dialog → stale lock cleared without SSH/API curl.

### UC-613: Operator Audits Champions & Portfolios in `MlAuditHub.jsx`
- **Actor:** Quant Operator.
- **Main Flow:**
  1. Operator opens `MlAuditHub.jsx` → Champion 8-Metric table shows only real active Champions (no `PF_MB_*` rows with `0 ₫`, no orphan staging rows).
  2. Operator switches Portfolio tab to `PF_MB_pa3` → 8s background polling uses `selectedPortfolioRef` and keeps `PF_MB_pa3` selected.
  3. Sensitivity Matrix displays true `positive_cells ?? 0` count (0 passing cells shows `0/27 RED`, never `27/27 GREEN`).
  4. Operator clicks **Chạy Kiểm Toán** (`POST /api/pipeline/run-audit`) → backend runs `--full` audit and returns refreshed metrics with real date window.

---

## 5. Granular Task Breakdown (14 Code-Ready Tasks — TDD Song Hành)

| Task ID | Epic | File(s) | Exact Code-Ready Scope | Verification Command |
|---|---|---|---|---|
| **T-61-01** | E-61A | `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/reality_gap_evaluator.py` | Lưu `vault_cutoff_date` và `train_end` trong `_save_swarm_champion_with_audit()`; nâng cấp `_resolve_strict_oos_cutoff_with_ref()` ưu tiên Tier-1 (`vault_cutoff_date`, `train_end`, `train_end_date`, `cutoff_date`) trước Tier-2 (`trained_at`, `harvested_at`, `model_mtime`) để diệt bẫy `STRICT_OOS_ZERO_DAYS`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py -k strict_oos_cutoff` |
| **T-61-02** | E-61A | `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/reality_gap_evaluator.py`, `src/mlops/autonomous_pipeline.py` | Lưu `oos_daily_pnls` vào `*_threshold.json`; xuất `sandbox_daily_pnls` & `daily_pnls` (chuỗi fallback `oos_daily_pnls` → `_equity_curve.json` → `_oos_audit.jsonl`, giữ `[]` nếu thiếu thật) tại `calculate_candidate_audit()`; truyền đủ `holdout_daily_pnls` & `sandbox_daily_pnls` vào `check_horizon_alignment()` ở Stage 4 `autonomous_pipeline.py` (giữ nguyên Fail-Closed cho `test_reality_gap_horizon.py`). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_reality_gap_horizon.py -k "horizon or daily_pnls"` |
| **T-61-03** | E-61A | `src/strategy/trainers/m2_element_router.py`, `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/reality_gap_evaluator.py`, `src/pipeline/model_inference.py` | Viết `load_daily_astro_records(dates, region="MB", parquet_path="docs/data/regional_astro_cache.parquet")` có cache và fallback an toàn khi thiếu file trong unit test; thay thế 3 stub rỗng `{}` tại `BaseStreamTrainer`, `RealityGapEvaluator`, `ModelInference`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py -k m2_astro_parity` |
| **T-61-04** | E-61B | `src/strategy/reality_gap_evaluator.py`, `src/mlops/canonical_metrics.py` | Thống nhất `win_rate`/`win_rate_pct` nhị phân + thêm `multi_hit_rate_pct`; tính `max_drawdown_vnd` gom theo ngày khi vé có `date`; sửa thứ tự khớp payout `center_match3`/`center_top3` trước `match3`/`top3`; đổi `delta_win_rate_pct` thành downside-only (upside `>35%` chỉ WARN); chuẩn hóa `participation_drift_pct` theo lệnh/ngày; thêm 120d lookback warmup khi `_build_feature_matrix_90d` cache-miss. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_canonical_metrics.py -k "metric or payout or drift"` |
| **T-61-05** | E-61B | `config/evolution_engine.yaml`, `src/mlops/promotion_gate.py`, `src/scripts/audit_champion_gene.py` | Thêm `promotion_gate.require_promotion_evidence: true` trong `config/evolution_engine.yaml`, nạp làm default production tại `PromotionGate` Gate 13 (miễn cho `legacy_grandfathered`, tôn trọng `policy` truyền tường minh trong test); truyền tường minh `staging_dir` trong `audit_one_champion()`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_promotion_gate.py` |
| **T-61-06** | E-61B | `src/dinhso_engine.py`, `src/mlops/audit_hub_service.py`, `src/pipeline/daily_champion_auditor.py`, `models_staging/` | Lọc bỏ `PF_*_audit.json` (`"portfolio_id" in data`) & orphan staging `*_audit.json` ở `/api/pipeline/mlops-pipeline-status`; bổ sung danh sách loại trừ `has_weights` ở `/api/pipeline/staging-candidates`; sửa `POST /api/pipeline/run-audit` chạy `--full` thay vì 25h no-op `--daily`; chạy quy trình dọn 53 file rác (`kaggle.json`, `package-lock.json`, metadata, orphans) trong `models_staging/`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py -k "api_hygiene or staging_clean"` |
| **T-61-07** | E-61C | `src/mlops/cloud_dispatch.py`, `src/dinhso_engine.py` | Đổi `_THREADING_LOCK_FALLBACK = threading.RLock()`; thêm `abort_reserved_intent()` và thay `coord._mark_failed()` ở `dinhso_engine.py:L517`; hoàn thiện `training_callback` webhook (đóng `active_intent` khi terminal `FAILED`/`DEAD_LETTER`, kích `_process_cloud_artifact` ngay khi `COMPLETED`); vá `try_recover_stale_state()` (100% FAILED ≠ `PARTIAL_COMPLETED`, đọc `timeout_seconds`, xóa `recovered_reason` cũ, đồng bộ `active_intent.shards` & `updated_at`, giới hạn 100 entries lịch sử). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_autotrain_gap_closure.py -k "dispatch or webhook or stale"` |
| **T-61-08** | E-61C | `src/mlops/hub_client.py`, `src/dinhso_engine.py`, `autotrain_config.json` | Thay fallback 18-model `STAGE1_BASE_MODELS` bằng `DEFAULT_CLOUD_MODELS = ["m1_match2", "m2_match2", "m3_match2"]`; đồng bộ rõ ràng `cloud_train.selected_models` qua `/api/settings/autotrain`; sửa `POST /api/pipeline/train` (validate `model_id` → HTTP 400, `shell=False` list args, thêm `--module`/`--stream`, điều kiện `--loops`, bỏ `train_all_streams`). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py -k "selected_models or quick_train"` |
| **T-61-09** | E-61C | `src/dinhso_engine.py`, `src/mlops/pipeline_state.py`, `src/mlops/candidate_harvester.py` | Chặn Overnight Inference Trigger bắn sớm trước khi `full_train` xong; khớp `a_allocator` budget vs kill timeout (xóa trùng `max_ram_mb`); lọc `--module` trong `is_trainer_running`; atomic `save_autotrain_config` + `append_jsonl_bounded` ở reject/delete endpoints; xóa trùng `logging.basicConfig` & imports; tách namespace state file trong `pipeline_state.py`; cấu hình `CGH_ARTIFACTS_DIR` + bọc `cloud_candidate_staging.lock` trong `candidate_harvester.py`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_closed_loop_drain_and_scope_hardening.py` |
| **T-61-10** | E-61D | `src/frontend_app/src/components/MlAuditHub.jsx` | Nhận diện cả `'SYNTHETIC_FALLBACK'` & `'SYNTHESIZED_PLACEHOLDER'`; dùng `useRef(selectedPortfolio)` fix stale closure polling 8s; sửa `positive_cells || 27` → `?? 0` (+ map real cells); hiển thị ngày cửa sổ & nhãn payout động từ API; sửa chính tả `"Chính sách policy"`. | `npm --prefix src/frontend_app run test:gate -- src/components/MlAuditHub.test.jsx` |
| **T-61-11** | E-61D | `src/frontend_app/src/services/api.js`, `src/frontend_app/src/components/AutoTrainManager.jsx`, `src/frontend_app/src/components/AutoTrainManager.test.jsx` | Thêm `resetCloudTrainLock()` + nút Emergency **Reset Cloud Lock** (có confirm); bỏ 5 model Tier 3 đã xóa; đồng bộ UI cho `cloud_train.selected_models` & `drift_cooldown_days`; hiển thị `configError`, `cloudStatus.error`, `timePerModel` preview, telemetry pill v5.3/60.1; xóa state chết `cloudConfig`; sửa trùng `id="shard-progress-card"`; cập nhật nhãn WFO/Vault & số model động; cập nhật mock & test trong `AutoTrainManager.test.jsx`. | `npm --prefix src/frontend_app run test:gate -- src/components/AutoTrainManager.test.jsx` |
| **T-61-12** | E-61E | `tests/unit/test_sprint61_autotrain_audit_hub.py`, `src/frontend_app/src/components/MlAuditHub.test.jsx`, `src/frontend_app/src/components/AutoTrainManager.test.jsx` | Hoàn thiện toàn bộ bộ TDD Backend + Frontend phủ `20/20` ACs (`AC-S61-01..20`) và chạy hồi quy toàn bộ cụm test MLOps/Audit/Sprint 60 không suy thoái. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_reality_gap_horizon.py tests/unit/test_canonical_metrics.py tests/unit/test_autotrain_gap_closure.py tests/unit/test_autonomous_pipeline.py tests/unit/test_promotion_gate.py` |
| **T-61-13** | E-61E | `docs/sop/sop-cloud-train-hub.md`, `docs/sop/system-operations-sop.md`, `docs/architecture/system-architecture.md`, `docs/planning/cloud-autotrain-manager-prd.md` | Đồng bộ 4 tài liệu SOP/Architecture/PRD theo đúng code Sprint 60.1/61 (sửa snippet `CloudGpuHubClient`, sửa curl payload, cập nhật `DSR>=0.80`, `_package_dataset()`, đánh dấu `REQ-F-009` đã được thay thế bởi `prd-autotrain-closed-loop-v3.md`). | `.\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal` |
| **T-61-14** | E-61E | `src/mlops/hub_client.py`, `models_staging/`, `src/frontend_app/` | Thực thi Final QA Gate (`CP-2`): full pytest MLOps + Sprint 60/61, vitest + `npm --prefix src/frontend_app run build`, `taxonomy_guard.py --no-heal`, `leakage_scan.py`, kiểm tra Cloud ZIP dry-run (`< 500MB`, `bad_champ=0`, `0` `.jsonl`/`.db`), xác nhận `models_staging/` sạch hoàn toàn (`kaggle.json` không tồn tại). | `.\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal && .\.venv\Scripts\python.exe -m src.scripts.leakage_scan && npm --prefix src/frontend_app run build` |

---

## 6. Cổng Kiểm Định QA Checkpoints (3 Mandatory Go/No-Go Gates)

> [!CAUTION]
> Không chuyển sang chặng tiếp theo nếu Checkpoint hiện tại chưa đạt **100% PASS** kèm bằng chứng chạy lệnh thật (Execution Evidence).

| Checkpoint | Thời điểm | Tiêu chí PASS (Go/No-Go) | Lệnh kiểm chứng bắt buộc |
|---|---|---|---|
| **CP-0 (Audit Hub & Parity Gate)** | Sau `T-61-01..06` | • Ứng viên Vault-clean đánh giá qua Stage 3 → Stage 4 không bị `STRICT_OOS_ZERO_DAYS` hay `HORIZON_NOT_EVALUABLE`<br>• `test_reality_gap_horizon.py` giữ nguyên Fail-Closed 100% PASS<br>• `M2ElementRouter` nạp thật `regional_astro_cache.parquet` đồng nhất Train/Sandbox/Live<br>• `test_canonical_metrics.py` & `test_promotion_gate.py` 100% PASS; API sạch `PF_*`/orphan; `models_staging/` không còn `kaggle.json` hay 53 file rác | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_reality_gap_horizon.py tests/unit/test_canonical_metrics.py tests/unit/test_promotion_gate.py` |
| **CP-1 (Backend & Frontend Reliability Gate)** | Sau `T-61-07..11` | • `RLock` không deadlock khi gọi lồng `load_state`/`save_state`; `abort_reserved_intent` xử lý sạch lỗi spawn<br>• Webhook + `try_recover_stale_state` đúng state machine; Quick-Train `shell=False` & HTTP 400 cho `model_id` lạ<br>• `MlAuditHub.jsx` giữ đúng Portfolio qua polling 8s, `0` ô hiển thị `0/27 RED`, nhận diện `SYNTHETIC_FALLBACK`<br>• `AutoTrainManager.jsx` có nút Reset Cloud Lock, ẩn 5 model đã xóa, hiển thị `configError`/`cloudStatus.error`, Vitest + Vite build PASS | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_autotrain_gap_closure.py tests/unit/test_closed_loop_drain_and_scope_hardening.py tests/unit/test_autonomous_pipeline.py && npm --prefix src/frontend_app run test:gate && npm --prefix src/frontend_app run build` |
| **CP-2 (Final Release & Payload Guard Gate)** | Sau `T-61-12..14` | • `20/20` ACs (`AC-S61-01..20`) có bằng chứng xanh trong `requirement-contract-sprint61-autotrain-audit-hub.json`<br>• `0` hồi quy trên `test_sprint60_sota_selective_regime.py` & `test_sprint60_1_ml_remediation.py`<br>• `taxonomy_guard.py --no-heal` → `[PASS]` & `leakage_scan.py` → `6/6 PASS`<br>• Cloud ZIP staging `< 500MB`, `bad_champ = 0`, `0` `.jsonl`/`.db`; `models_staging/` sạch tuyệt đối | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint61_autotrain_audit_hub.py tests/unit/test_sprint60_sota_selective_regime.py tests/unit/test_sprint60_1_ml_remediation.py && .\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal && .\.venv\Scripts\python.exe -m src.scripts.leakage_scan && npm --prefix src/frontend_app run build` |

---

## 7. Non-Functional Requirements, Guardrails & Risks

- **Cloud Train Payload Guard (Cố định):** Tuyệt đối giữ nguyên bộ lọc `ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}`, `FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}` và trần `50MB/file` / `< 500MB` ZIP trong `src/mlops/hub_client.py`.
- **Fail-Closed & Zero-Leakage Integrity:** Không bao giờ nới lỏng Blind Vault 60d, không bỏ kiểm tra `HORIZON_NOT_EVALUABLE` khi dữ liệu thực sự rỗng, và giữ nguyên 100% tương thích ngược cho 3 Champion legacy grandfathered.
- **Runtime Non-Disruption:** Toàn bộ quá trình `/plan` và dọn `models_staging/` phải tôn trọng Cloud Train job đang chạy (`master_20261126_091951_xgboost_optuna_wfo_v1`) — chỉ dọn các file rác tĩnh không thuộc job hiện hành và thực hiện dưới `cloud_candidate_staging.lock`.
- **Out of Scope:** Không thay đổi thuật toán ML lõi (Optuna search space, `MultiFamilyModelAdapter`, `M2ElementRouter` model math đã nghiệm thu ở Sprint 60/60.1); không thay đổi cấu trúc bảng DB chính `dinhso.db`.
- **Next Steps:** Sau khi User duyệt kế hoạch này (hoặc rà soát qua `/grill-me`), thực thi `/implement` tuần tự theo 3 chặng `CP-0` (`T-61-01..06`) → `CP-1` (`T-61-07..11`) → `CP-2` (`T-61-12..14`).

---

## 8. Quyết Định Thiết Kế Đã Chốt Qua `/grill-me` (2026-11-26)

| Nhánh | Quyết định đã thống nhất cùng User | Ánh xạ vào Task / AC |
|---|---|---|
| **D1 — Cứu cánh ngược cho Cloud Job đang chạy (`master_20261126_091951`)** | Tier-1 cutoff ưu tiên `vault_cutoff_date`/`train_end`/`train_end_date`/`cutoff_date` và fallback trong Tier-1 sang `promotion_evidence.design_cutoff_date` (đã có `'2026-09-25'` trong job đang chạy) trước khi rớt xuống Tier-2 `trained_at`; đồng thời bảo đảm `hub_client.py` (`BUNDLE_SIDECAR_SUFFIXES`) & `CandidateHarvester` luôn harvest `_equity_curve.json` để Stage 4 giải mã được `holdout_daily_pnls` ngay cho job tối nay. Ngoài ra sửa `lineage.train_date_range` dùng `_df_retrain_src`. | `T-61-01`, `T-61-02`, `AC-S61-01`, `AC-S61-02` |
| **D2 — Toàn quyền chọn Local vs Cloud cho mọi model active** | Mọi model active (Tier 1 & Tier 2 — bỏ 5 model Tier 3 đã xóa) đều có thể train Local hoặc Cloud tùy User chọn. Trên `AutoTrainManager.jsx`, cung cấp lựa chọn độc lập `[Local]` (`config.models`) và `[Cloud]` (`cloud_train.selected_models`) cho từng model; `handleSave()` lưu cả hai mảng; cả Manual Push lẫn Cloud Scheduler 14d đều đọc `cloud_train.selected_models`. | `T-61-08`, `T-61-11`, `AC-S61-12`, `AC-S61-16` |
| **D3 — Dọn & Bảo vệ `models_staging/`** | Xóa vĩnh viễn file nhạy cảm `kaggle.json` (không backup); di chuyển 52 file rác còn lại sang `.abi_cache/tmp/staging_cleanup_archive_<timestamp>/` để có thể đối chiếu lại nếu cần; bổ sung whitelist filter chặt tại `CandidateHarvester` + `hub_client.py` chặn file rác tái nhiễm `models_staging/`. | `T-61-06`, `AC-S61-09` |
| **D4 — Hiệu chuẩn Drift Stage 3 & Gate 13** | Phạt 1 chiều (`downside-only`: FAIL khi Sandbox tụt `> 25%` so với Lab), ghi `WARN` không chặn nếu Sandbox vượt `> 35%` so với Lab; bật `promotion_gate.require_promotion_evidence: true` trong `config/evolution_engine.yaml` làm mặc định Production cho Gate 13 (miễn cho 3 Champion legacy grandfathered và tôn trọng `policy` override trong unit test). | `T-61-04`, `T-61-05`, `AC-S61-06`, `AC-S61-07` |
| **D5 — Thứ tự triển khai & Chính sách Restart Engine (`:8888`)** | Triển khai & kiểm chứng trọn bộ `CP-0` → `CP-1` → `CP-2` (`pytest`, `vitest`, Vite build, `taxonomy_guard`, `leakage_scan`, Cloud ZIP check) trước; **tuyệt đối không tự restart ngầm `dinhso_engine.py` (`:8888`)** trong lúc thực thi — báo cáo sau khi `CP-2` PASS 100% để User quyết định thời điểm restart. | `T-61-01..14`, `CP-0..CP-2` |


---

## 9. Council Review Round 1 — Addendum (đối chiếu code thật, 2026-11-26 19:16)

> [!IMPORTANT]
> Các mục dưới đây là **chỉnh sửa/bổ sung bắt buộc** khi implement; **không đổi số lượng 5 Epics / 7 Stories / 20 ACs / 14 Tasks / 3 CP** (giữ parity contract). Mỗi mục gắn vào Task & Checkpoint tương ứng. Dùng **symbol-based anchor** (grep trước khi sửa), không tin số dòng.

| # | Phát hiện (đối chiếu code thật) | Chỉnh sửa bắt buộc | Gắn vào |
|---|---|---|---|
| **R1-1** 🔴 | **Cờ `all-active` (bản nháp đầu) KHÔNG tồn tại** trong `daily_champion_auditor.py` (chỉ có `--watch`, `--daily`, `--full`, `--since-hours`). Plan cũ sẽ làm `argparse` thoát lỗi → nút Manual Audit hỏng hơn trước. | Đã thay toàn bộ cờ nháp đó bằng **`--full`** (`run_full_mode()` audit mọi `*_threshold.json` trong `models_champion/`). Lưu ý `--full` chỉ audit Champion, **không** audit `models_staging/` (xem R1-7). | T-61-06, AC-S61-08 |
| **R1-2** 🔴 | **Lệch đơn vị Holdout vs Sandbox (Kelly)**: `base_stream_trainer.py` nhân `multiplier` Kelly vào `trade["pnl"]` tại vòng `for d in sorted(daily_trades)` → `_equity_curve.json` & `_oos_audit.jsonl` là PnL **đã scale Kelly**, còn Sandbox/Stage 4 dùng flat. So sánh trực tiếp `holdout_daily_pnls` vs `sandbox_daily_pnls` trong `check_horizon_alignment()` sẽ sai đơn vị. | (a) `oos_daily_pnls` tính từ `oos_allocated` **tại thời điểm dựng `meta_dict` (trước khi scale Kelly)** và lưu kèm `oos_daily_bets`. (b) Chuẩn hóa **cả 2 phía** về chuỗi *daily turnover-ROI* = `pnl_ngày / stake_ngày` (bất biến theo Kelly vì `multiplier` đồng nhất trong ngày). (c) Fallback `_equity_curve.json`: `daily_pnl = Δcumulative_pnl`, `stake = Δcumulative_cost` → cùng chuẩn. (d) Ghi `daily_pnls_source` (`oos_daily_pnls`\|`equity_curve`\|`oos_audit_jsonl`\|`none`) vào audit. `check_horizon_alignment()` giữ nguyên chữ ký → `test_reality_gap_horizon.py` không đổi. | T-61-02, AC-S61-02/03 |
| **R1-3** 🔴 | **`design_cutoff_date` không phải cutoff thật**: Vault cutoff SSoT là `get_vault_cutoff_date()` đọc `src/data/partition_manifest.json` (`vault_holdout_blocks`, có thể bị `MonthlyVaultRotator` xoay). Dùng thẳng `design_cutoff_date='2026-09-25'` có thể **rò rỉ vài ngày in-sample** vào Sandbox. | D1 sửa thành: fallback Tier-1 cho bundle cũ = `max(promotion_evidence.design_cutoff_date, get_vault_cutoff_date())` (luôn thiên về phía **bảo thủ** — ít ngày OOS hơn, không rò rỉ). Ghi `strict_oos_cutoff_source = "legacy_vault_manifest"` để UI/Audit phân biệt. Thêm test: cutoff fallback `>=` cutoff thật. | T-61-01, AC-S61-01 |
| **R1-4** 🟠 | **Gate 13 bật toàn cục sẽ chặn nhầm**: `promotion_evidence` chỉ do `BaseStreamTrainer` sinh ra (grep: `base_stream_trainer.py`, `promotion_gate.py`, `model_inference.py`). `a_allocator`, `m8_consensus`, `trainer_combo_meta`, `PF_*` **không có** → bị `BENCHMARK_UNDERPERFORM` vĩnh viễn nếu `require_promotion_evidence=true` toàn cục. | Thêm `promotion_gate.evidence_required_streams` (mặc định: stream WFO `m1_*`, `m2_*`, `m3_*`); Gate 13 chỉ cưỡng chế cho stream thuộc danh sách (+ vẫn miễn `legacy_grandfathered_models`); `policy` override tường minh trong test vẫn thắng. | T-61-05, AC-S61-07 |
| **R1-5** 🟠 | **Test commands frontend sai**: `package.json` chỉ có `build` & `test:gate` (`vitest run`), **không có** script `test`; `MlAuditHub.test.jsx` **chưa tồn tại** (chỉ có `AutoTrainManager.test.jsx`). | Đã thay lệnh: `npm --prefix src/frontend_app run test:gate -- src/components/<File>.test.jsx`. `MlAuditHub.test.jsx` đánh dấu **NEW** (tạo ở T-61-10, RED trước). | T-61-10/11/12, CP-1 |
| **R1-6** 🟠 | **Đếm file `models_staging/` đã lệch** (plan: 53; thực tế hiện **57**, `kaggle.json` vẫn còn) → script dọn dựa trên số đếm cố định sẽ sai. | Routine dọn **dựa trên whitelist/quy tắc**, không dựa số đếm: giữ prefix có `*_threshold.json` + weight chính; mọi thứ khác → archive (`kaggle.json` xóa hẳn). Chạy dưới `cloud_candidate_staging.lock`, có `--dry-run` mặc định + in danh sách; **không** đụng bundle thuộc job đang audit (đối chiếu `autonomous_queue`). **Khuyến nghị User:** `kaggle.json` 65B nhiều khả năng là token thật → **xoay (rotate) Kaggle API key** sau khi xóa. | T-61-06, AC-S61-09 |
| **R1-7** 🔴 | **Rủi ro thời gian/Engine cũ trong RAM**: shard Cloud dispatch 16:19 với `max_hours=4` → job kết thúc ≈ **~20:20**. Engine `:8888` đang giữ code cũ (D5 cấm tự restart) → candidate thu hoạch tối nay sẽ bị Stage 3/4 **cũ** xếp FAIL oan và ghi `*_audit.json` FAIL. `processed_jobs` đã đánh dấu nên không tự chạy lại; `--full` chỉ audit Champion, không audit staging. | Thêm công cụ **re-audit staging idempotent** `src/scripts/reaudit_staging_candidates.py` (gộp vào T-61-06): xóa `*_audit.json` FAIL do `HORIZON_NOT_EVALUABLE`/`STRICT_OOS_ZERO_DAYS` cũ của candidate chỉ định, `enqueue_autonomous_job` + `run_autonomous_cycle(mode='review', candidate_ids=[...])`. Chạy sau khi User restart Engine. Mặc định mode `review` (không auto-promote). Cần xác minh: FAIL cũ **không** kéo candidate vào cemetery/quarantine tự động. | T-61-06, T-61-12, CP-0 |
| **R1-8** 🟠 | **D2 (Local/Cloud độc lập) thiếu luật biên**: một model chọn cả Local & Cloud → trùng lặp/xung đột Champion; mảng rỗng → `DEFAULT_CLOUD_MODELS` âm thầm chạy 3 model ngoài ý User. | (a) Cho phép chọn cả hai nhưng UI hiển thị **cảnh báo trùng**, không chặn. (b) Backend validate **mọi** id trong `config.models` & `cloud_train.selected_models` ∈ `TRAINER_SCRIPT_MAP` (HTTP 400 nếu lạ). (c) **Fail-closed**: `selected_models` rỗng → Manual Push trả HTTP 400 "chưa chọn model Cloud"; Scheduler **bỏ qua + log WARN** (không rơi về danh sách mặc định). `DEFAULT_CLOUD_MODELS` chỉ dùng để *seed* config khi thiếu key (migration). | T-61-08, T-61-11, AC-S61-12/16 |
| **R1-9** 🟡 | **Cảnh báo triển khai Windows**: `Select-String -Recurse` không có trên PowerShell 5; nhiều file `src/` đang `M` (dirty) từ Sprint 59–60.1 chưa commit → khó rollback. | Trước `/implement`: `git stash`/commit checkpoint riêng cho trạng thái hiện tại (hoặc backup `.abi_cache/tmp/pre_s61_backup/`); dùng `Get-ChildItem -Recurse \| Select-String`. | Tiền điều kiện CP-0 |
| **R1-10** 🟡 | **Phạm vi test hồi quy**: `test_promotion_gate.py`, `test_closed_loop_*`, `test_autotrain_gap_closure.py`, `AutoTrainManager.test.jsx` (mock `api` theo export cố định) sẽ vỡ nếu đổi mặc định Gate 13 / thêm export `resetCloudTrainLock`. | TDD RED-first: cập nhật mock `AutoTrainManager.test.jsx` cùng commit với `api.js`; mọi test `PromotionGate` cũ truyền `policy` tường minh hoặc dùng stream ngoài `evidence_required_streams`. | T-61-05, T-61-11, T-61-12 |

**Kết luận Round 1:** Cần áp dụng 10 chỉnh sửa trên (**4 lỗi nghiêm trọng R1-1/2/3/7** sẽ làm hỏng fix nếu giữ nguyên plan cũ). Không cần thêm Epic/AC/Task mới. **Quyết định đã chốt (R1-7):** làm tuần tự đầy đủ `CP-0 → CP-2`, **không** chạy đua theo job tối nay; sau khi User restart Engine sẽ chạy `reaudit_staging_candidates.py` (mode `review`, không auto-promote) để chấm lại candidate của job `master_20261126_091951`.
