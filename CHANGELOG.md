# Changelog - Định Số (DestinyQuant)

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.19.1] - 2026-11-30

### Fixed (Cloud Optuna Hotfix)
- **WFO Inner-CV `rolling_2gate` Estimator Handoff ([`base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)):** Sửa lỗi `AttributeError: 'NoneType' object has no attribute 'predict'` trên Kaggle Optuna khi trial đầu tiên lấy mẫu `gate_mode="rolling_2gate"` (`_inner_cv()` gọi `_create_rolling_gate_session()` lúc `self.model` vẫn là `None`). Lưu estimator nội bộ `_last_inner_model` ở cả 3 nhánh `_fit_and_predict_inner_fold()`, tách helper `_align_X_for_estimator()` / `_predict_raw_for_estimator()`, truyền `model_override` vào `_create_rolling_gate_session()`, đồng thời giữ nguyên cấu hình `_active_schema_profile` & `_use_regime_cross_interact` khi chấm warmup + bổ sung test hồi quy `test_inner_cv_rolling_2gate_with_none_self_model`.

## [2.19.0] - 2026-11-30

### Added — Sprint 63: M2 (`m2_match2`) Revival, `CausalRollingConfidenceGate` & Next-Gen Optuna Search Space
- **SSoT Causal Rolling Gate ([`rolling_confidence_gate.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/rolling_confidence_gate.py)):** Cổng trượt nhân quả `W=60d` (`shift(1)` strict `date < infer_date`, mid-rank percentile `p1 >= P40` và `raw_gap12 >= P50`), hỗ trợ `sniper_2gate` (`0/0/1`) & `smart_tier_rg` (`0/1B:1/T2:2`), telemetry buffer `.jsonl` (`cache/rolling_gate_history/`, tự động chặn khỏi Cloud ZIP), và cầu chì `PilotCircuitBreaker`.
- **Legacy M2 Compat Shim & Multi-Hit Parity ([`model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py), [`reality_gap_evaluator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py), [`db_persistence.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py)):** Tái tạo 90 cột `m2_<hash>_{BZ,MH,QM}-Time_*` từ `m2_global_*`, tính `float32` + tie-breaker Top-1, settlement đa nháy (`hit_count * payout`), đạt 0 mismatch trên đối soát 90 ngày LIVE↔Sandbox.
- **Un-quarantine `MB_m2_match2_win_15_0129_m2_match2` & Pilot 30d:** Khôi phục mô hình vào `models_champion/` (`SHADOW` mode, Audit 90d `PASS`, `+1,980,000 VND`, `+61.49% ROI`, `13 nháy / 28 trades`), bảo toàn nguyên trạng M1 (`572`/`588`) & M3 (`207`/`215`).
- **R-63-03 Schema & Next-Gen M2 Search Space ([`feature_cache.py`](file:///e:/GrowMindset/Dinh%20so/src/data/feature_cache.py), [`evolution_engine.yaml`](file:///e:/GrowMindset/Dinh%20so/config/evolution_engine.yaml), [`base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py)):** Khôi phục 10 cột `ASTRO_CORE` vào `v2.7_m2_pure` (43 cột), thêm `v2.7_m2_signal_full` vào `VALID_SCHEMAS`, bump `CURRENT_RULE_VERSION = "s63_v29_m2_rolling_gate"`, khóa Optuna `sprint63.m2_match2` (`thr_pct=[99]`, `rolling_2gate`, `predict_raw_safe()`), loại `rolling_gate_history` trong [`hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py).
- **CIO Confidence Advisor ([`cio_confidence_advisor.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/cio_confidence_advisor.py)):** Thêm `oos_multi_hit_ev_scan` tích hợp định giá đa nháy vào đánh giá OOS.

### Fixed (QA Pro v4.0)
- **Zero-Leakage Champion Compatibility ([`leakage_scan.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/leakage_scan.py)):** Áp dụng `apply_m2_legacy_time_compat_shim` trong `prepare_champion_dmatrix_frame()` để tương thích legacy M2 (đạt `PASS 6/6` cho cả 6 model M1/M2/M3) + test hồi quy `test_leakage_scan_legacy_m2_compat_shim`.

## [2.18.0] - 2026-11-29

### Added
- **Sprint 62 Phase 2 — Regime v2.8 & Shift-Aware Gate Architecture**:
  - `src/strategy/regime_codebook.py`: Created strictly causal `MarketRegimeCodebook` (`K=6` KMeans + `StandardScaler`, fitted strictly on `date < cutoff_date`), enforced as Gate-Only sensor via `is_forbidden_codebook_tree_col()`, wired across `hub_client.py`, `candidate_harvester.py`, `preprocessing_bundle.py`, and `post_train_audit.py` (`_regime_codebook.joblib`).
  - `src/strategy/trainers/base_stream_trainer.py`: Added `_append_regime_cross_interactions()` (`Arm C`: `rx_<anchor>_x_d<k>`) prior to `_date_constant_cols` pruning, `_resolve_sprint62_search_choices()`, Optuna `use_regime_cross_interact` toggle, optional L1 gate axes (`low_spectral_flatness_d9`, `low_kurtosis_d3`, `codebook_ood`, `d9_and_codebook_ood`), `exclude_champion_ids` in Diversity Gate, and bumped `CemeteryAwareSampler.CURRENT_RULE_VERSION = "s62_v28_regime_cross_interact"`.
  - Phase 0 POC-v2 & Allocator Policy POC reports (`docs/analysis/features/sprint62-champion-refresh-poc-v2-report.md`); `E-62A` (`T-62-07`, `T-62-09`, `T-62-10`) kept `DEFERRED (POC-v2 NO-GO)` preserving 5 active Match2 Champions (`KEEP_PARENT`).
- **Sprint 60/61 Consolidated Enhancements (`3bff2ad`)**:
  - Multi-family adapters (`lgbm_poisson`, `catboost_poisson`, rankers), `M2ElementRouter`, `AuditHubService`, strict OOS cutoff provenance (`vault_cutoff_date`/`train_end`), horizon alignment (`oos_daily_pnls`), and AutoTrain Hub Cloud Dispatch/Webhook resilience.

### Fixed
- **Causal 4D PCA & Cache Refresh (`T-62-01`)**: Restored `fit_pca_causal()` + `pca_latest.pkl` sync in `MarketRegimeVectorBuilder`, `build_regime_stats_cache.py`, and `MonthlyVaultRotator`; fixed `FeatureEngineer` to always overwrite stale `regime_dim_*` columns from `cache/regime_stats_12d_{region}.parquet`; expanded `leakage_scan.py` Check 5 to `range(4, 16)` (`nunique >= 15`) and optimized `_check_feature_target_corr()` to column-wise calculation (`< 5 MB` vs `457 MiB` dense block).
- **4-Way Parity & Safety Hygiene (`T-62-03`, `T-62-08`, `T-62-11`)**: Synced `rx_*` and shift-aware L1 gates across `BaseStreamTrainer`, `RealityGapEvaluator`, `model_inference.py`, `leakage_scan.py`, and `post_train_audit.py`; deprecated `daily_top_k_updater.py`; set `allow_writing_files=False` in CatBoost constructors (`sota_model_adapter.py`, `m2_element_router.py`); isolated `DINHSO_DRIFT_REPORT_PATH` and test DB sessions across unit tests.

### Verified
- **QA Pro Institutional Gate v4.0 (`docs/qa/qa-pro-report-20261128-sprint62-regime-v28.md`)**: **10/10 Layers PASSED** (`509 passed, 1 skipped, 0 failed` unit tests; `21/21` frontend vitests; `vite build` 2,375 modules exit `0`; `leakage_scan` 6/6 PASS; `taxonomy_guard --no-heal` PASS; Cloud Payload ZIP `46.49 MB < 500 MB`, `bad_champ=0`; `catboost_info/` absent; median latency `8.669 ms`).

## [2.17.0] - 2026-11-20

### Added
- **ML End-to-End Recovery (Waves 1–5) & Alpha Certification**:
  - `src/pipeline/freshness_guard.py`: Pre-inference freshness guard verifying and auto-refreshing `table_vltk_signals`, `table_user_vltk_signals` (`hit_count` settled via `INNER JOIN daily_draws`), and `cache/regime_stats_12d_MB.parquet`.
  - `src/mlops/model_registry.py`: Added SSoT `ModelRegistry.get_best_model_path()` supporting both `(module, stream)` and single `stream_key` calls, plus `.joblib`/`.ubj` model loading and resolution.
  - `src/mlops/preprocessing_bundle.py`, `src/strategy/causal_wfo.py`, `src/scripts/train_m1_isolated.py`, `src/scripts/audit_m1_wfo_isolated.py`, `src/scripts/quarantine_failed_champions.py`, `src/scripts/cleanup_overflow_optuna_dbs.py`.
  - `src/utils/security_masking.py` & Telegram Zero-Trust hardening + M3 Revival & Forensic Hardening (Sprints 60–65).
  - Certification & QA reports: `docs/reports/ml-e2e-recovery-certification.md` (Outcome B — Fail-Closed `NO_TRADE`) and `docs/qa/qa-pro-report-20261120-ml-e2e-recovery.md`.

### Fixed
- **Wave 1 (Audit Engine — `BUG-A1..A8`)**: Fixed pair-bet vs single-number detection (`_detect_pair_bet_mode`), monetary normalization (`_normalize_recorded_vnd`), module-less name parsing & fail-closed `get_payout()`, `cb2/cb3` schema drift guards, model-specific sibling PCA loading, `dry_run=True`, v2 `bundle_hash` provenance, and periodic stale active re-audit (`_is_audit_stale`).
- **Wave 2 (Training & Causal WFO — `BUG-3..6`, `BUG-W1..W4`, `BUG-13`)**: Replaced `p_macro >= 0.55` rank-inversion cliff with monotonic `pooled_logit` pooling; defaulted `fold_strategy="forward"`, `CPCV_VAULT_DAYS=120`, day-based `EMBARGO_DAYS=30`; hardened Extract-Only (`loops==0`) with real OOS PnL & DSR Gate; upgraded `ComboMetaTrainer` to v2 staging bundles; excluded `year`/`draw_year` leak; unified `ONCE_PER_DAY` combo math; capped DSR saturation at `0.98`; fixed `ComboScoreExporter` variance collapse (`std >= 0.005`).
- **Wave 3 (Cloud Dispatch & Promotion — `BUG-D1..D4`, `BUG-P1..P5`)**: Added `DEAD_LETTER`/`PARTIAL_COMPLETED`/`EXPIRED` terminal recovery in `cloud_dispatch.py`; synced `cloud_train_pipeline.ipynb` with CGH `xgboost_optuna_wfo_v1.ipynb` (`m4_top2` → `trainer_top2_sniper`, `subprocess.run`, `latest_champion_marker.json`); preserved v2 bundle sidecars & 50MB Payload Guard in `hub_client.py` and `candidate_harvester.py`; added `_stage_activation_verify`, Windows NTFS `_atomic_write` retry in `pipeline_state.py`, and `"LOSE"` status counting in `autonomous_pipeline.py`.
- **Wave 4 (Live Inference & `A_Allocator` — `BUG-1..2`, `BUG-8..12`)**: Eliminated cross-model PCA glob fallback (`PCA-GUARD`), unified `resolve_p_abs()` & `_get_active_champion_threshold()` via `ModelRegistry` SSoT, applied Bayesian prior unweighting in `B2_Calibrator`, isolated `stream_probas` in `SwarmConsensusMatrix`, enforced `PROBABILITY_CEILING` & exact `EV = p*payout - cost > 0` in `CombinatorialPortfolioEngine`, and blocked uncalibrated `+3,557%/+4,572%` ROI allocations via Fail-Closed `MISSING_ALLOCATOR_V2_POLICY`.

### Verified
- **QA Pro Institutional Gate v4.0**: 10/10 Layers PASSED (`414 passed, 1 skipped, 0 failed` backend pytests; `13/13` frontend Vitests; `35/35` Contract ACs; `vite build` 2,375 modules exit 0; `0` secrets & `0` Taxonomy violations).

## [2.13.5] - 2026-10-07

### Added
- **Portfolio Champions Architecture (Sprint 59)**:
  - Khởi tạo 3 Portfolio Champions có định danh và hash cố định: `PF_MB_x7` (Multi-Vote >= 2), `PF_MB_x2` (Triple Brain Union), `PF_MB_pa3` (Baseline).
  - Thuần hàm `src/strategy/portfolio/portfolio_spec.py` đạt chuẩn 100% Parity với mô phỏng baseline 738 ngày OOS (2024-08-24 -> 2026-09-08).
  - Động cơ Daily Snapshot `src/strategy/portfolio/component_snapshot.py` lưu trữ phân bổ xác suất đã rank từng ngày.
  - Trung tâm kiểm toán 8 chặng `src/strategy/portfolio/portfolio_auditor.py`: Harvest, Staging, Reality Gap Dual-Window (OOS 90d + Forward), Eight Metrics, Sensitivity Grid 3x3x3 (27 ô), Telegram Digest, Promotion Gate (DSR deflated n_trials=8, Benchmark Gate vs PA3), và Artifact Promotion.
  - Động cơ thực thi Live `src/strategy/portfolio/portfolio_executor.py` kèm Atomic Kill-Switch rollback về `NO_TRADE`.
  - 8 REST Endpoints `/api/portfolio/*` trong `src/dinhso_engine.py` và 6 API methods trong `api.js`.
  - Giao diện Multi-Asset Portfolio cards trên `Leaderboard.jsx` và Sensitivity Grid Heatmap trên `MlAuditHub.jsx`.

### Fixed
- **Council Review Hotfixes**:
  - `portfolio_auditor.py`: Sửa lỗi hardcode file OOS audit bằng dynamic glob `_find_latest_oos_audit(stream_suffix)` lấy file mới nhất theo `st_mtime`.
  - `portfolio_auditor.py`: Sửa lỗi Python late-binding closure trong Sensitivity Grid 3x3x3 bằng default arguments binding.
  - `portfolio_executor.py`: Sửa lỗi timestamp kill-switch sang ISO UTC format hiện thời.
  - `portfolio_auditor.py`: Cho phép component ở `mode=SHADOW` (stake=0) mang mã `COMPONENT_SHADOW_ONLY` mà không block thăng hạng Portfolio.

### Verified
- **QA Pro Institutional Gate v4.0**: Vượt qua trọn vẹn 10/10 layers với 10/10 ACs 3-tier compliance (Backend + API + Frontend) và 32/32 tests hồi quy toàn hệ thống PASSED (0 regression).

## [2.13.2] - 2026-09-14

### Fixed
- **A_Allocator 2.0 Facade Inference**:
  - `_NumpyEncoder` catch-all xử lý an toàn mọi numpy scalars và arrays (`np.bool_`, `np.int64`, `np.float32/64`, `np.ndarray`), loại bỏ triệt để lỗi `TypeError`.
  - `db_persistence.py` khắc phục fallthrough: khối `a_allocator` luôn kết thúc bằng `continue`, ghi trạng thái `WAITING` khi thiếu cache thay vì fallthrough vào logic mặc định.
  - `signal_replay.py`: SQL filter loại trừ cả `NO_TRADE` và `WAITING` khỏi chuỗi PnL kiểm toán.
  - `META_MODELS` guard: Module-level constant loại trừ `a_allocator` và `m8_consensus` khỏi `proba_dict` để chống vòng lặp tự tham chiếu.
  - `dinhso_engine.py`: Thêm `is_allocator` check bảo toàn chuỗi combo orders trên Leaderboard không bị `zfill(2)` làm méo mó.
- **ML Training & Two-Tier Soft-Gate**:
  - `trainer_a_allocator.py`: Xóa bỏ hoàn toàn các cột `m8_*` NaN features khỏi `get_features()`.
  - Sao lưu an toàn Champion cũ vào `models_champion_archive/` chống rủi ro Train-Serve Skew.
  - `_DEFAULT_ALLOCATOR_POLICY` làm Single Source of Truth cho các tham số phân bổ, phát cảnh báo log warning khi thiếu gene.
  - Huấn luyện thành công Quán quân `MB_a_allocator_v2_threshold.json` đạt chuẩn Two-Tier Soft-Gate (`Kelly=0.02076`, `Threshold=96%`, `two_tier_passed=True`).
- **MLOps Dashboard & UI**:
  - `report_mlops_v2_top10.py`: Sửa BUG-3 xóa bỏ multiplier `* 1000`, đưa `actual_capital_required` về đúng quy mô vốn thực tế.
  - `dinhso_engine.py`: Sửa BUG-5 stale date check với `today_str`, hiển thị nhãn chờ tín hiệu hôm nay cho dữ liệu ngày cũ.
  - `MlAuditHub.jsx`: 8-stage stepper fallback mặc định sang `pending`, thêm cột `audit_source` với badge `WFO`/`Holdout`/`Sandbox`, và toast rebuild cache khi promote.

### Verified
- **QA Pro Institutional Gate v4.0**: Vượt qua trọn vẹn 10/10 layers với 17/17 ACs 3-tier compliance (Backend + API + Frontend) và 10 pytest regression tests passed 100%.

## [2.13.1] - 2026-09-13

### Fixed
- **Reality Gap Evaluator & Sandbox 90d Parity**:
  - Prioritized `PATH B` (Real XGBoost Inference on 90 draws) over slicing legacy trade logs (`lines[-90:]`), eliminating false alarm 155% PnL divergence on Combo 2 champions.
  - Normalized financial units (k_VND vs VND) across all portfolio simulation outputs.
  - One-sided divergence calculation: only penalize when models decay/underperform real trading benchmarks, not when Sandbox outperforms lab estimates.
  - Ensured atomic saving of `_audit.json` to both `models_staging/` and `models_champion/`.
- **Champion Audit Dual Lookup**:
  - Added dual lookup fallback in `src/scripts/audit_champion_gene.py` checking both `models_champion/` and `models_staging/` before throwing `FILE_NOT_FOUND`.
  - Normalized currency scales between audited PnL and recorded PnL.
- **Model Registry PnL Map & Schema Alignment**:
  - Refactored `ModelRegistry._load_holdout_pnl_map()` to explicitly verify `is not None` across `net_pnl`, `wfo_holdout_pnl`, `oos_pnl`, preserving zero and negative returns.
  - Aligned `ModelRegistry._sandbox_pnl_score()` to support both `audited.pnl` and `sandbox_simulated.pnl` schemas.
- **Autonomous Pipeline Reporting**:
  - Added `Audit Source` column to markdown report table to satisfy integration contract.
  - Added mock patches for `send_telegram_document` and `send_telegram_alert` in test harness.

### Verified
- **Champion Models Restored**: 7/7 inspected champions (`m1_combo2`, `m2_combo2`, `m3_combo2`, `m1_match2`, `m2_match2`) restored with `production_safe: true`.
- **QA Pro Institutional Gate v4.0**: 38/38 core regression tests passed (100%).

## [2.13.0] - 2026-09-09

### Added
- **Combo Stream thr_pct Inversion & Dual-Layer Architecture**:
  - Refactored `thr_pct` in `BaseStreamTrainer` for Combo streams from percentile $[0, 99]$ to linear target ticket count $[1, 15]$ (CB2) and $[1, 10]$ (CB3).
  - Implemented combinatorial inversion mathematics `_inverse_comb(target_combos, k)` and percentile projection `_n_combos_to_thr_pct(n_combos, k)`.
  - Added universal decoder `resolve_effective_thr_pct(val, stream)` for seamless backwards and forwards compatibility across all consumers.
  - Implemented Dual-Layer Metadata representation: saving both `threshold_pct` (effective percentile) and `thr_pct` / `n_combos_target` (target ticket count).
  - Added `tools/migrate_combo_champions.py` migration utility with automatic `.bak` safety backups.
  - Added unit test suite `tests/test_combo_thr_pct_refactor.py` (10/10 tests passing).
  - Added technical architecture document `docs/architecture/combo-stream-dual-layer-architecture.md`.
  - Added standard operating procedure `docs/sop/sop-combo-stream-governance.md` (`SOP-QUANT-06`).

### Changed & Synchronized
- **Dynamic Sizing Controller**:
  - Updated `DynamicSizingController` in `src/strategy/dynamic_sizing_controller.py` to recognize `n_combos_target` and `thr_pct` for Combo streams, eliminating forced fallback to `k_base = 3`.
- **Database Persistence**:
  - Replaced hardcoded `max_k = 4` slice in `src/pipeline/db_persistence.py` with dynamic number allocation $N = \max(k, 100 - \text{threshold\_pct})$.
- **Reality Gap Evaluator**:
  - Protected `np.percentile` against integer values $\le 20$ by wrapping raw threshold values with `resolve_effective_thr_pct`.
- **Candidate Harvester**:
  - Synchronized `CandidateHarvester` in `src/mlops/candidate_harvester.py` to persist dual representation for freshly harvested Optuna trials.
- **Alerting & Reporting**:
  - Removed hardcoded `[:5]` pair limit in `src/pipeline/notifications.py` to display all generated combo pairs on Telegram.
  - Synchronized `recalculate_all_champions_holdout.py`, `report_top10_experts.py`, and `report_champion_performance.py`.

### Verified
- **Holdout OOS 738-Day Backtest**: 29/29 Champions certified with 100% positive PnL (+40.65M VND for Combo streams).
- **Quality Gate**: Passed 10-layer QA Pro v4.0 Institutional Gate.

## [2.12.1] - 2026-09-06

### Fixed
- **Windows Python 3.13 CRT Access Violation**: Fixed fatal crash `0xC0000005` in pytest fixture `tmp_path` when C-extensions (XGBoost/OpenMP) are loaded via monkeypatch in `tests/conftest.py` with `mode=0o777` and `str(path)`.
- **State Utils Concurrency Test Crash**: Converted `multiprocessing.Process` to `threading.Thread` in `tests/test_state_utils.py` to prevent `popen_spawn_win32.py:76` crash on Windows.
- **Gene Sniper Compliance Quantiles**: Updated dynamic threshold range to support $[95, 99]$ in `tests/unit/test_gene_sniper_compliance.py`.
- **A_Allocator 2.0 Real ML Hardening**: Removed mock `np.sin()` signals, added `_build_real_preds_cache`, loaded all 27 prizes from `all_prizes`, and integrated dynamic `PolicyGene` runtime.
- **Cloud Train Payload Guard**: Enforced strict < 50MB whitelist (`.json`, `.joblib`, `.pkl`) and forbidden `.jsonl`/`.db` filters in `src/mlops/hub_client.py`.

### Added
- **Institutional Quality Gate v4.0 (`/qa-pro`)**: 10-Layer Contract-Driven verification with 36/36 ACs 3-tier verified, Live Inference latency SLA at 0.149ms, and 320/320 unit tests passed.

## [2.12.0] - 2026-09-04

### Added
- **Closed-Loop MLOps v3.1 & Gene Deduplication**:
  - `tools/champion_dedup.py`: Automated scanning and retirement of duplicate/overfitting Champion genes.
  - Safe quarantine archive `models_champion/retired/` for negative PnL models.
  - Added `m3_combo2` to `cache/cio_confidence_thresholds.json` with calibrated $P_{\text{abs}} = 0.2000$.
- **Cloud Train 46MB Staging Package**:
  - Cleaned and vacuumed `dinhso_core.zip` (46.59 MB) strictly adhering to the 500MB Payload Guardrail.

### Fixed
- **BUG-C1 (Critical)**: Fixed missing `return manifest` in `PartitionGuardedLoader.generate_manifest()` that broke Monthly Vault Rotation and CPCV window generation.
- **BUG-M1**: Normalized percentile values ($> 1.0$) to probability ($/100$) in `resolve_p_abs()` fallback chain to prevent false-positive `NO_TRADE` lockouts.
- **BUG-M3**: Standardized M3 stream name mapping (`top_2` → `top2`, `match_2` → `match2`) at the database persistence boundary in `save_all_signals_to_db()`.
- **BUG-H1 & H2**: Updated gene sniper test assertions to support dynamic quantile ranges $[97, 98, 99]$ and added deterministic environment variable overrides.
- **BUG-H3**: Adjusted combinatorial portfolio test to validate selective 1–2 Center_Digit Sniper allocation instead of full 10-digit spread.
- **BUG-H4**: Synchronized unit test payout matrix assertions with active K VND configuration in `payout_config.json`.

## [2.11.0] - 2026-08-30

### Added
- **Sprint 2.0 Foundation Layer**:
  - `src/mlops/state_utils.py`: Safe atomic JSON writes (`atomic_write`) and cross-platform multi-process file locking (`file_lock`).
  - `src/mlops/vault_guard.py`: Zero Data Leakage runtime assertion `assert_active_pool_only()` enforcing cutoff date `2026-04-18`.
  - `src/mlops/artifact_naming.py`: Deterministic 8-char hex `compute_feature_mask_hash` and standardized artifact paths.
  - `src/strategy/trainers/base_stream_trainer.py`: Precomputed Active Pool predictions cache (`_precompute_existing_champion_predictions`).
- **Phase 6 MAP-Elites 3D Grid Archive (125 Niches)**:
  - `src/mlops/map_elites_archive.py`: 3D Behavioral Grid Archive ($5 \times 5 \times 5 = 125$ niches) covering Daily Bets, Max Drawdown, and Temporal Correlation.
  - Age-Aware Regime Discount with 14-day elite grace period for dynamic archive maintenance.
  - `src/mlops/map_elites_gc.py`: Automated garbage collector archiving orphaned models.
- **Phase 7 Genetic AutoFE & Symbolic Interaction Miner**:
  - `src/strategy/feature_builders/auto_feature_evolver.py`: Genetic feature interaction miner (Ratio, Product, Diff, Log-Ratio) with Vault & Lookahead Guards.
  - `src/strategy/feature_builders/symbolic_feature_miner.py`: Mathematical formula miner for Active Pool signals.
  - Non-blocking background worker via `subprocess.Popen` and timestamp lock.
- **Phase 8 Marginal IC Closed-Form Rayleigh Quotient Reward**:
  - Exact Rayleigh Quotient optimization $w^* = (\Sigma + \lambda I)^{-1} r$ for champion portfolio contribution.
  - Outer filtered re-ranking with Top-5 Cap (`top_k_after_rerank: 5`).
- **Phase 9 DoubleEnsemble & RegimeRouter**:
  - `src/mlops/double_ensemble_reweighter.py`: Qlib $H$-value sample reweighting over 6 sub-models with standard H5 serialization.
  - `src/strategy/regime_router.py`: Macro-regime router with 3 semantic clusters (`TrendingUp`, `HighVolatility`, `Sideways`) and softmax temperature blending.
- **Phase 10 Caruana Greedy Ensemble Stacking**:
  - `src/mlops/caruana_ensemble_selector.py`: Brier score greedy selection and `select_bagged()` Bootstrap ensemble optimization (H4 FIX).
  - Integration with `TrainerM8Consensus` and `AllocatorTrainer`.

### Fixed
- Fixed H4: Corrected class name typo to `CaruanaGreedySelector` while keeping backward compatible alias `CasuanaGreedySelector`.
- Fixed H5: Resolved DoubleEnsemble prediction signature and feature mask serialization.
- Fixed M4: Semantic labeling of K-Means market clusters and explicit `REGIME_FEATURE_COLUMNS`.
- Fixed C4: Added strict `assert_active_pool_only()` guards inside `RegimeRouter.fit()` and `BaseStreamTrainer._build_xgb_with_double_ensemble()`.

## [2.10.0] - 2026-08-18

### Added
- **Polars Core Engine**: Polars v1.43+ vectorized expressions and lazy evaluation for Feature Engineering (`src/strategy/feature_builders/lottery_tech_builder.py`).
- **Multi-Tier Swarm Sub-Champion Extractor**: Polars SQLite Scanner & Euclidean Parameter Diversity Clustering (Greedy Max-Min Selection) extracting 500 Elite Sub-Champions (`src/strategy/swarm_subchampion_extractor.py`).
- **Swarm Predictions Parquet Table**: ZSTD-compressed swarm prediction matrix with 7 standard data contract fields (`cache/swarm_predictions.parquet`).
- **M8 Swarm Consensus Evolution**: Tiered Confidence Weighted Voting ($W = 2^{\text{folds}-1}$) and Shannon Entropy statistics integrated into M8 consensus matrix generator (`src/strategy/m8_consensus_engineer.py`).
- **A_Allocator Polars Zero-Copy Pivot**: Accelerated OOF equity curve pivoting via Polars group-by & pivot ($< 15\text{ms}$, 500x speedup over Pandas).
- **Cloud Train Payload Guardrail**: Enforced exclusion of all cache matrices, parquet, and JSONL audits to prevent Kaggle HTTP 408 / REJECTED errors (`src/mlops/hub_client.py`).
- **Post-Cloud Auto-Trigger Hook**: Automatic execution of swarm extraction upon downloading Cloud artifacts.

### Fixed
- Fixed Bug #1: Missing Parquet matrix export in `SwarmSubchampionExtractor.extract_and_save()`.
- Fixed Bug #2: `target_col` argument mismatch in `test_a_allocator_swarm.py`.
- Fixed Gap #4: Integrated `build_swarm_consensus_features()` directly into `build_consensus_matrix()` for M8 XGBoost Stacking.
- Fixed Gap #3: Replaced Pandas pivot bottleneck with native Polars fast pivot in `AllocatorTrainer._get_dataframe()`.

## [2.9.0] - 2026-08-17

### Added
- **10.2-Year 125-Block CPCV Partitioning**: 121 Active Blocks + 4 Vault Blocks (120 days) in `src/data/partition_manifest.json`.
- **Monthly Vault Rotator**: 6-step invariant shift sequence and monthly PCA snapshot versioning (`src/data/vault_rotator.py`).
- **16-D Market Regime Vectors**: 4 sub-layers (Distribution, Markov, FFT 90d, PCA) with vectorized 2D Numpy indexing (`src/strategy/feature_builders/market_regime_builder.py`).
- **Two-Tier Soft-Gate Bootstrap**: 1000 resamples bootstrap confidence bound condition in `src/strategy/trainers/base_stream_trainer.py`.
- **Dynamic Multi-Stream Sizing Controller**: Regime-adaptive $K_T$ sizing with Alpha/Defensive/Pass modes (`src/strategy/dynamic_sizing_controller.py`).
- **Cloud Train Payload Guard**: Enforced strict < 50MB payload filter in `src/mlops/hub_client.py`.

### Changed
- **Frontend Leaderboard**: Redesigned to FinTech Dark Mode with Silent Background Refresh via SSE.
- **Combo PnL Calculation**: Standardized pair combination $C(n, 2)$ evaluation for Combo 2/3.
- **Frontend Version**: Bumped `frontend_app` package.json to v2.9.0.

### Fixed
- Fixed 21-million loop slowdown in `PartitionGuardedLoader` using `set(unique_dates)`.
- Fixed Kaggle 408 / REJECTED bug by eliminating bloated JSONL files from staging.
- Fixed 0% Training-Serving Skew across batch and live inference modes.

## [2.7.0] - 2026-07-14
- Cloud AutoTrain Widget Integration and Polling status.
