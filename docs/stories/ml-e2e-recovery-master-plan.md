---
title: "ML End-to-End Recovery Master Plan — 31-Bug Forensic Fix & Alpha Closure"
document_type: "Master Execution Plan (Bilingual — Technical EN / Business VI)"
sprint_id: "ml-e2e-recovery-v1"
status: "COMPLETED — VERIFIED BY COUNCIL & QA-PRO"
priority: "P0 (CRITICAL)"
target_version: "v2.17.0"
created_at: "2026-11-19"
completed_at: "2026-11-20"
contract_ref: "docs/planning/requirement-contract-ml-e2e-recovery.json"
task_tracker_ref: "docs/plans/ml-e2e-recovery-tasks.md"
related_docs:
  - "docs/stories/ml-recovery-wave1-audit-engine.md"
  - "docs/stories/ml-recovery-wave2-train-wfo.md"
  - "docs/stories/ml-recovery-wave3-cloud-promote.md"
  - "docs/stories/ml-recovery-wave4-inference-allocator.md"
  - "docs/stories/ml-recovery-wave5-retrain-alpha-gate.md"
  - "docs/stories/ml-preprocessing-integrity-fix-plan.md"
  - "docs/reports/champion_audit_2026-11-18.md"
---

# ML End-to-End Recovery Master Plan (Kế Hoạch Tổng Thể Phục Hồi Hệ Thống ML E2E)

> [!CAUTION]
> **SUPERPOWERS HARD-GATE**: Tài liệu này là bản kế hoạch chi tiết sẵn sàng code (Code-Ready). Không chỉnh sửa mã nguồn trong `src/` cho đến khi User duyệt kế hoạch. Để tránh vượt giới hạn ngữ cảnh (out of context), kế hoạch được tách thành **5 Wave độc lập** — mỗi Wave nằm trong 1 file riêng tự đủ (self-contained), triển khai tuần tự từng Wave một.

---

## 1. Executive Summary (Tóm Tắt Nghiệp Vụ — VI)

Qua 3 đợt kiểm toán chuyên sâu (`/analyze`, `/ml-analyze`, `/ml-audit`) trên toàn bộ chuỗi giá trị từ **Feature Engineering → Training/WFO → Cloud GPU Hub → Champion Promotion → Sandbox Audit → Live Inference & Allocation**, hệ thống xác nhận **31 lỗi & lỗ hổng cấu trúc (Bugs/Gaps)** khiến hiệu suất tạo số Live không sinh lợi nhuận:

- **Bằng chứng thực nghiệm trên dữ liệu OOS mới (2026-09-07 → 2026-11-18, 73 ngày sau mốc train 05–06/09/2026):**
  - **0/6 Champion đang chạy** có lợi nhuận thực: `m1_match2` (25.3% HR, -0.40M ₫), `m2_match2` (27.0% HR, -0.48M ₫), `m3_match2` (23.9% HR, -0.27M ₫) đều dưới điểm hòa vốn 28.75%. Với `p_abs` gốc của model (`0.558–0.579`), cả 3 phát ra **0/73 lệnh** vì thiếu PCA encoder.
  - `m1/m2/m3_combo2` 90 ngày gần nhất đạt 3.37%–6.67% WR, tổng lỗ **-22.95M ₫**.
  - `A_Allocator` 10 ngày live (11-09 → 11-18) chỉ thắng 2/10 ngày (20% WR), phân bổ ~800k ₫/ngày dựa trên ROI ảo `+3,557%` do bơm xác suất thô của `Match2` (`~0.52`) vào `Top2` (1:70) và `Top3` (1:400).
  - **Audit Engine tự tạo ảo giác lãi hàng trăm triệu** (`+626M ₫` cho `ComboMeta`, `+267.9M ₫` do fallback `top2`, `+178.97M ₫` do `is_pair_bet_mode=True` sai chuẩn trên model số đơn lẻ).
  - **Rủi ro cận kề:** 3 Match2 Champion hiện tại có `as_of = 2026-09-23` → **hết hạn 60 ngày vào ngày 2026-11-22**.

---

## 2. Technical Architecture & Root Cause Flow (EN)

```mermaid
flowchart TD
    A["Layer 5: Data & Features<br/>BUG-1, BUG-2 (Stale VLTK/Regime, Missing PCA, Year Leak)"] --> B["Layer 2: Training & WFO<br/>BUG-3 (Hierarchical Rank Inversion)<br/>BUG-W1/W2 (CPCV Embargo 92% Wipeout & Future Leak)<br/>BUG-4/5/6/W3/W4 (Extract-Only Bypass, ComboMeta Gap, DSR Trap)"]
    B --> C["Layer 3: Cloud Dispatch & Notebooks<br/>BUG-D1 (DEAD_LETTER Deadlock)<br/>BUG-D2/D3/D4 (m4_top2 Crash, Marker Deleted, Cell Order)"]
    C --> D["Layer 4: Packaging & Promotion<br/>BUG-P1 (hub_client Strips v2 Bundle)<br/>BUG-P2 (Daemon Hook & Missing Activation)<br/>BUG-P3/P4 (LOSE vs LOSS, Glob Path)"]
    D --> E["Layer 1: Audit Engine (FIX FIRST)<br/>BUG-A1..A7 (Fake +626M/+267M/+179M PnL,<br/>Unit Heuristic, Dry-Run Missing, Stale as_of)"]
    E --> F["Layer 5: Live Inference & Allocation<br/>BUG-8..12 (Split-Brain Thresholds, Cross-Model PCA Glob,<br/>Uncalibrated Match2->Top2 +3557% ROI, Combo Dual-Path)"]
    F --> G["Wave 5: Clean WFO Retrain & Alpha Gate<br/>AP > BaseRate, LogLoss < Baseline, OOS PnL > 0, DSR >= 0.95<br/>Fail-Closed NO_TRADE if 0 True Alpha"]
```

### Why Wave 1 MUST Run First (Nguyên Tắc Bắt Buộc)
Never fix training or inference while the **measurement instrument (Audit Engine)** is broken. Wave 1 establishes an honest, deterministic financial & reality-gap auditor first so Waves 2–5 are verified against ground truth.

---

## 3. Modular Execution Waves (Tách File Chống Out-of-Context)

Mỗi Wave là một phiên làm việc độc lập với phạm vi file hẹp, bộ unit test riêng và cổng nghiệm thu riêng:

| Wave | Satellite Spec File (Code-Ready) | Bugs Closed | Scope & Files | Effort | Gate Before Next Wave |
| :--- | :--- | :---: | :--- | :---: | :--- |
| **Wave 1** | [ml-recovery-wave1-audit-engine.md](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave1-audit-engine.md) | 7 (`BUG-A1..A7`) | `audit_champion_gene.py`, `reality_gap_evaluator.py`, `daily_champion_auditor.py`, Quarantine cleanup | S (0.5d) | `pytest tests/test_ml_recovery_wave1_audit.py` 100% PASS + 0 fake positive audits |
| **Wave 2** | [ml-recovery-wave2-train-wfo.md](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave2-train-wfo.md) | 8 (`BUG-3..6`, `BUG-W1..W4`) | `hierarchical_trainer.py`, `base_stream_trainer.py`, `trainer_combo_meta.py`, `evolution_engine.yaml`, Optuna DB cleanup | M (1d) | `pytest tests/test_ml_recovery_wave2_train_wfo.py` 100% PASS + smoke forward WFO |
| **Wave 3** | [ml-recovery-wave3-cloud-promote.md](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave3-cloud-promote.md) | 8 (`BUG-D1..D4`, `BUG-P1..P4`) | `cloud_dispatch.py`, `cloud_train_pipeline.ipynb`, CGH template, `hub_client.py`, `post_promote_hook.py`, `pipeline_state.py`, `autonomous_pipeline.py` | M (1d) | `pytest tests/test_ml_recovery_wave3_cloud_promote.py` 100% PASS + Payload Guard `<500MB` |
| **Wave 4** | [ml-recovery-wave4-inference-allocator.md](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave4-inference-allocator.md) | 8 (`BUG-1..2`, `BUG-8..12`) | `model_inference.py`, `db_persistence.py`, `ml_inference_runner.py`, `b2_calibrator.py`, `swarm_consensus_matrix.py`, `combinatorial_portfolio_engine.py`, `portfolio_executor.py`, `orchestrator.py`, `dinhso_engine.py` | M (1d) | `pytest tests/test_ml_recovery_wave4_inference_allocator.py` 100% PASS + dry-run inference |
| **Wave 5** | [ml-recovery-wave5-retrain-alpha-gate.md](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave5-retrain-alpha-gate.md) | E2E Verification | Clean WFO retrain (`m1/m2/m3`, `m4_top2`, `a_allocator_v2`), Reality Gap Audit, Alpha Certification, `/qa-pro` 10-layer gate | M (1d) | Strict Alpha Gate OR verified Fail-Closed `NO_TRADE` + `/qa-pro` PASS |

---

## 4. Complete 31-Bug Traceability Matrix (Bảng Truy Vết Đủ 31 Lỗi)

| Bug ID | Sev | Component & Lines | Summary (EN / VI) | Wave | Contract AC |
| :--- | :---: | :--- | :--- | :---: | :---: |
| `BUG-A1` | P0 | `src/scripts/audit_champion_gene.py:352-357` | Default `settlement_version="ONCE_PER_DAY"` forces `is_pair_bet_mode=True` on legacy single-number combo models → fake +178.97M ₫ | W1 | `REC-01` |
| `BUG-A2` | P0 | `src/strategy/reality_gap_evaluator.py:506-728` | `ComboMeta` (`stream="cb2"`) gets 2D features & hits `else: Match2` with `cb2` 1:10 payout → fake +626M ₫ | W1 | `REC-02` |
| `BUG-A3` | P0 | `src/scripts/audit_champion_gene.py:63-101` | `parse_model_name("MB_match2_win_...")` yields `stream=""` → `get_payout` falls back to `top2` (1:70) → fake +267.9M ₫ | W1 | `REC-03` |
| `BUG-A4` | P0 | `src/scripts/audit_champion_gene.py:379-388` | Heuristic `< 1000` k-VND multiplier corrupts `>= 1000` k-VND recorded metrics (99.9% false diff) | W1 | `REC-04` |
| `BUG-A5` | P0 | `audit_champion_gene.py:153-170`, `reality_gap_evaluator.py:556-568` | Uncapped multi-year recorded vs capped 90d audit mismatch; `RealityGapEvaluator` never loads `_pca_encoder.pkl` | W1 | `REC-05` |
| `BUG-A6` | P1 | `audit_champion_gene.py:184-219`, `daily_champion_auditor.py:126-138` | Old multi-hit combo sum; daily auditor never re-audits active live models (`as_of` stale); corrupt 35B test file crashes audit | W1 | `REC-06` |
| `BUG-A7` | P1 | `src/strategy/reality_gap_evaluator.py` (`evaluate_candidate`) | Always writes `_audit.json` to disk with no `dry_run` flag | W1 | `REC-07` |
| `BUG-A8` | P0 | `reality_gap_evaluator.py`, `promotion_gate.py:183-202` | **[Council]** `_audit.json` must stamp `audit_version="v2"`, `settlement_version="ONCE_PER_DAY"`, `units="VND"`, and `bundle_hash` computed AFTER all sidecars finalized | W1 | `REC-32` |
| `BUG-3` | P0 | `src/strategy/trainers/hierarchical_trainer.py:176-179` | `p_macro >= 0.55` multiplies score down (`p_macro * p_micro`), inverting Top-K ranking! | W2 | `REC-08` |
| `BUG-W1` | P0 | `src/strategy/trainers/base_stream_trainer.py:1960-1970` | CPCV embargo `val >= train_end + 30d` wipes 92% of validation rows; `len >= 30` counts rows not days | W2 | `REC-09` |
| `BUG-W2` | P0 | `base_stream_trainer.py:1608,1701`, `cpcv_block_splitter.py` | Default `fold_strategy="cpcv"` leaks future-to-past & defaults `CPCV_VAULT_DAYS=30` (should be `forward` & `120`) | W2 | `REC-10` |
| `BUG-4` | P0 | `src/strategy/trainers/base_stream_trainer.py:1724-1926` | `loops==0` Extract-Only trusts inner-CV `net_pnl`, skips Two-Tier Gate/DSR, saves losing model to `models_champion/` | W2 | `REC-11` |
| `BUG-5` | P0 | `src/strategy/trainers/trainer_combo_meta.py:165-211` | Writes directly to `models_champion/` without v2 `_preprocessing.json`, `_encode_maps.json`, `p_abs_oos_p10`, or Gate | W2 | `REC-12` |
| `BUG-6` | P1 | `base_stream_trainer.py:409-435,1863,2280,2482,2543` | Old multi-hit combo PnL formula at 4 sites; `year` temporal leak column not excluded in `get_features()` | W2 | `REC-13` |
| `BUG-W3` | P0 | `src/strategy/trainers/base_stream_trainer.py` (`.fit(feature_weights=...)`) | 18,000+ XGBoost 3.x deprecation warnings per shard (4MB log bloat) | W2 | `REC-14` |
| `BUG-W4` | P1 | `base_stream_trainer.py:305-307,1936`, `config/evolution_engine.yaml` | `vault_cutoff` `NameError` kills Diversity cache; `DSR >= 0.98 + 0.02` impossible ceiling; 3 overflowed Optuna DBs (`1e+186`) | W2 | `REC-15` |
| `BUG-13` | P0 | `src/strategy/combo_score_exporter.py:20-160` | **[Council]** Misses `.joblib` models, lacks `_preprocessing.json` exclusion, ignores `ModelRegistry`, never loads `_pca_encoder.pkl` → `scores_history.parquet` variance collapses to `std=0.0025` | W2 | `REC-33` |
| `BUG-D1` | P0 | `src/mlops/cloud_dispatch.py:41-50,126-221` | `TERMINAL_DISPATCH_STATUSES` missing `DEAD_LETTER`/`PARTIAL_COMPLETED`; `try_recover_stale_state` ignores stale `RUNNING` | W3 | `REC-16` |
| `BUG-D2` | P0 | `cloud_train_pipeline.ipynb` & CGH `xgboost_optuna_wfo_v1.ipynb` | `m4_top2` runs nonexistent `trainer_m4_top2` (crash at 53s; real: `trainer_top2_sniper`); `os.system` swallows exit code | W3 | `REC-17` |
| `BUG-D3` | P0 | `cloud_train_pipeline.ipynb` vs CGH active template | Template drift: CGH runs L1 `trainer_combo2`, while local Cell 6 deleted `latest_champion_marker.json` | W3 | `REC-18` |
| `BUG-D4` | P1 | Both notebooks (Cell 4/5) & CGH shard dispatcher | Cell 5 `CEMETERY_DISTANCE_THRESHOLD` runs AFTER Cell 4 training; duplicate Kaggle account per shard; `max_hours` mismatch | W3 | `REC-19` |
| `BUG-P1` | P0 | `src/mlops/hub_client.py:665-688` | `download_and_promote` strips/splits `_preprocessing.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_activation.json` AND selects `_pca_encoder.pkl` as `main_model` | W3 | `REC-20` |
| `BUG-P2` | P0 | `base_stream_trainer.py:2692-2705`, `post_promote_hook.py:356-362`, `pipeline_state.py` | Local train writes directly without `_activation.json`, spawns `daemon=True` thread killed on exit, no activation verification stage | W3 | `REC-21` |
| `BUG-P3` | P0 | `src/mlops/autonomous_pipeline.py:105-108` | Queries `ModelSignal.status.in_(["WIN", "LOSS"])` while DB stores `"LOSE"` → 100% fake win rate (Decay Detector blind) | W3 | `REC-22` |
| `BUG-P4` | P1 | `src/mlops/autonomous_pipeline.py:199` | Globs `models/*{job_id}*.db` instead of `models/cloud_jobs/{job_id}/optuna_*.db` → Stage 1 always empty | W3 | `REC-23` |
| `BUG-P5` | P0 | `src/mlops/candidate_harvester.py:479-598` | **[Council]** `meta_suffixes` missing `_preprocessing.json`/`_pca_encoder.pkl` (can pick PCA as weights!) and copies only single weight file into `models_staging/` without v2 sidecars | W3 | `REC-34` |
| `BUG-1` | P0 | `src/pipeline/model_inference.py:1165-1198` | Missing `.joblib` replace + cross-model `*_pca_encoder.pkl` glob feeds wrong/quarantined PCA into active champion; 44–57% Dead Gain | W4 | `REC-24` |
| `BUG-2` | P0 | `src/orchestrator.py`, `src/dinhso_engine.py`, `src/scripts/ml_inference_runner.py` | Standalone/auto-heal inference skips `settle_vltk_signals`, `generate_daily_vltk`, `build_regime_stats_cache` → stale DB/Parquet | W4 | `REC-25` |
| `BUG-8` | P0 | `src/pipeline/daily_champion_auditor.py`, `src/dinhso_engine.py:1449` | Active Match2 champions frozen at `as_of=2026-09-23` (expire 2026-11-22) because periodic re-audit skips already-audited models | W4 | `REC-26` |
| `BUG-9` | P0 | `src/strategy/a_allocator.py`, `models_champion/MB_a_allocator_v2_threshold.json` | Missing `A_Allocator` v2 artifact runs hardcoded default policy without guard or EV cap | W4 | `REC-27` |
| `BUG-10` | P0 | `b2_calibrator.py`, `model_inference.py:1541`, `swarm_consensus_matrix.py`, `combinatorial_portfolio_engine.py` | `run_allocator()` feeds raw `match2` logits (~0.52) into `Top2` (1:70) & `Top3` (1:400) → fake +3,557% / +4,572% ROI; EV formula double-credits `p*cost` & fails to drop negative EV | W4 | `REC-28` |
| `BUG-11` | P0 | `src/pipeline/db_persistence.py:119-205` | Split-brain `_get_active_champion_threshold()` ignores `ModelRegistry` quarantine/audit & lets stale CIO file override champion `p_abs` | W4 | `REC-29` |
| `BUG-11b` | P0 | `src/pipeline/model_inference.py:637-815` (`resolve_p_abs`) | **[Council]** `resolve_p_abs()` Priority 2 blindly returns stale `2026-10-05` CIO `p_abs` (`0.5031`), fails `.replace()` on `.joblib` at L705, and globs unquarantined files at L745 | W4 | `REC-35` |
| `BUG-12` | P1 | `model_inference.py`, `ml_inference_runner.py:587`, `portfolio_executor.py` | Combo dual-path (`p_abs*0.85` vs strict `>=p_abs`, hardcoded `head(2)`), hardcoded `combo_written` set, Portfolio `confidence_score=0.95` | W4 | `REC-30` |
| `GAP-ALPHA` | P0 | E2E 3-Stage Retrain & Alpha Gate | **[Council]** 3-Stage causal retrain (Stage 5A Layer-1 → Stage 5B `ComboScoreExporter` `std>=0.005` + Layer-2 `ComboMeta` → Stage 5C `A_Allocator`) + Alpha Gate or Fail-Closed `NO_TRADE` | W5 | `REC-31` |

---

## 5. Cross-Cutting Non-Negotiable Guardrails (Luật Sắt Khi Triển Khai)

1. **Cloud Train Payload Guard (`.agents/AGENTS.md`):**
   - In `src/mlops/hub_client.py` (`_package_dataset()`), NEVER bypass `ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}`, `FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}`, `MAX_FILE_SIZE_BYTES = 50MB`, and total staging `< 500MB`.
2. **Taxonomy Guard (`tools/taxonomy_guard.py`):**
   - All docs, logs, comments, UI labels MUST pass `python tools/taxonomy_guard.py` with **0 violations**.
3. **Fail-Closed Financial Safety:**
   - Never fall back to uncalibrated probabilities, unverified models, or negative-EV allocations. Returning `0 orders (NO_TRADE)` is always strictly preferred over losing capital.
4. **Virtualenv Requirement:**
   - Run all Python & pytest commands with `.venv\Scripts\python.exe`.

---

## 6. Session Handoff Protocol (Cách Triển Khai Từng Wave Tránh Out-of-Context)

Mỗi khi triển khai một Wave mới (có thể trong phiên chat mới sau `/compact` hoặc hội thoại mới), chỉ cần ra lệnh:

- **Wave 1:** `Triển khai Wave 1 theo docs/stories/ml-recovery-wave1-audit-engine.md`
- **Wave 2:** `Triển khai Wave 2 theo docs/stories/ml-recovery-wave2-train-wfo.md`
- **Wave 3:** `Triển khai Wave 3 theo docs/stories/ml-recovery-wave3-cloud-promote.md`
- **Wave 4:** `Triển khai Wave 4 theo docs/stories/ml-recovery-wave4-inference-allocator.md`
- **Wave 5:** `Triển khai Wave 5 theo docs/stories/ml-recovery-wave5-retrain-alpha-gate.md`

Sau mỗi Wave: cập nhật cột `Status` trong [ml-e2e-recovery-tasks.md](file:///e:/GrowMindset/Dinh%20so/docs/plans/ml-e2e-recovery-tasks.md) và kiểm tra Evidence trong [requirement-contract-ml-e2e-recovery.json](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract-ml-e2e-recovery.json).
