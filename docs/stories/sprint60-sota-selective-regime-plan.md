---
title: "Sprint 60 (Code-Ready v3) — SOTA Multi-Family Models, Zero-Hardcode L1 Selective/Regime Gate, M2 5-Element Router & WFO/Audit Integrity"
description: "Kế hoạch Code-Ready & QA-Checkpoint cho Sprint 60 (OFFLINE 115k/400k, Zero-Hardcode ML): (1) Vá triệt để lỗi nền tảng (PrizeResult.prize_list_2d multi-hit, Hierarchical ES leak, PCA post-drop parity, Vault 0-trade ở cả Outer Gate & Pre-Vault, n_trials_search calendar span, Cemetery v60); (2) Mở không gian tìm kiếm Zero-Hardcode theo hướng thực nghiệm (schema_profile v2.7_m3_pure / v2.7_m2_pure / v2.7_m1_core_plus + 7 cột Markov/Multi-hit/Reverse, MultiFamilyModelAdapter CatBoost/LGBM Poisson & ExtraTrees lưu .joblib); (3) Xây dựng M2ElementRouter 5 Ngũ Hành với cửa sổ quan sát nhân quả động; (4) Đưa Cổng 2 chiều L1 (raw_gap12 + Low-Entropy/Low-Shift) vào Optuna Search Space & đồng bộ xuyên suốt Inference/Audit/LeakageScan/PortfolioExecutor; (5) 4 Cổng QA Checkpoints tường minh."
sprint_id: "sprint-60-sota-selective-regime"
created_at: "2026-11-25T19:46:00+07:00"
updated_at: "2026-11-26T00:45:00+07:00"
status: "CODE_READY_APPROVED_V3"
council_review_round: 3
tags: [plan, prd, code-ready, sprint60, sota, lightgbm, catboost, poisson, extratrees, element-router, raw-gap12, regime-gate, wfo, qa-checkpoints]
related_docs:
  - docs/analysis/features/sprint60-m1-m2-m3-deep-analysis-and-experiments.md
  - docs/planning/prd.md
  - docs/planning/requirement-contract.json
  - docs/planning/requirement-contract-sprint60-sota-selective.json
  - docs/plans/task.md
  - docs/stories/sprint59-ml-root-cause-remediation-plan.md
---

# Sprint 60 (Code-Ready v3): Nâng Cấp Mô Hình Đơn Lẻ SOTA, `M2ElementRouter` 5 Ngũ Hành, Cổng Chọn Lọc 2 Chiều L1 & Hoàn Thiện ML/WFO/Audit

> [!IMPORTANT]
> **Mục tiêu cốt lõi & Triết lý Zero-Hardcode:**
> 1. Biến toàn bộ phát hiện thực nghiệm đã kiểm chứng tại [sprint60-m1-m2-m3-deep-analysis-and-experiments.md](../analysis/features/sprint60-m1-m2-m3-deep-analysis-and-experiments.md) (đóng băng `design_cutoff <= 2026-09-25`, bảo toàn Vault Holdout, `OFFLINE 115/400`) thành **Không Gian Tìm Kiếm Mở (Zero-Hardcode Search Space)** để Agent ML (Optuna WFO) tiếp tục tự quan sát, cạnh tranh và tối ưu hóa phương án sinh lời tốt nhất theo từng chu kỳ thị trường — **KHÔNG hardcode cứng mô hình, schema hay quy tắc chọn hành**.
> 2. Đảm bảo **100% Parity** xuyên suốt `FeatureEngineer` → `BaseStreamTrainer` (Inner CV / Stitched OOS / Pre-Vault / Final Retrain) → `.joblib` + `_element_router.joblib` → `CandidateHarvester` → `PromotionGate` → `post_train_audit.py` & `leakage_scan.py` → `ModelInference` → `RealityGapEvaluator` → `A_Allocator` & `PortfolioExecutor` (`PF_MB_pa3`), giữ tương thích ngược tuyệt đối với 3 Champion legacy grandfathered.

---

## 1. Executive Summary & Empirical Foundation (Bilingual)

### 1.1 Overview (English — For AI Agent)
- **Feature Name:** Single-Model SOTA Multi-Family Pipeline, Adaptive 5-Element M2 Router, 2D L1 Conviction/Regime Selective Gating & End-to-End WFO/Audit Integrity.
- **Core Architectural Mandate (Zero-Hardcode ML):** Experimental winners (`M3_PURE` 33 cols + `CatBoost_Poisson` + `Low-Entropy T30` → `+14.83%` Turnover ROI, `+263.9%` True Capital ROE, `ROI_LCB95=+3.53%`, `p=0.0020`; `M2_pure_Global` + `5-Element Router` → `+11.18%` Turnover ROI, `+67.8%` True ROE; `M1` + Markov/Multi-hit/Reverse + 2D `raw_gap12 + Low-Shift` → `6/8` positive years, `2024-26 +32.4%`) define **Optuna search dimensions**, NOT static rules. Agents continuously explore `schema_profile`, `model_family`, `gate_mode` (`raw_gap12` + `max_regime_entropy_pct` + `max_regime_shift_pct`), and for M2 an adaptive **`M2ElementRouter`** with selectable observation window (`element_obs_window_days`) to learn which of the 5 elements (`Kim/Moc/Thuy/Hoa/Tho`) performs best under each day's astro/market context.
- **Scope Boundary:** Single-model upgrades ONLY (cross-module ensembles `M1 ∩ M2 ∩ M3` remain out of scope until single models pass independently). L1 uses clean **Flat 1x** (no hardcoded 2x/3x `raw_gap12` multiplier). Blind Vault after `2026-09-25` stays untouched during coding/tuning.

### 1.2 Tóm Tắt Nghiệp Vụ (Vietnamese — Cho Hội Đồng & QA)
1. **Đóng dứt điểm các lỗ hổng nền tảng (`E-60A`):** Vá tận gốc lỗi `frozenset` làm mất đa nháy tại `PrizeResult` (`prize_list_2d`) + `RealityGapEvaluator`; sửa leak Early Stopping ở `HierarchicalStreamTrainer`; đưa lọc `_date_constant_cols` lên trước PCA khớp manifest; chặn Vault `0` lệnh ở **cả Outer Gate lẫn Pre-Vault Retrain**; sửa `n_trials_search` theo lịch ngày Stitched; bump `CemeteryAwareSampler` sang `s60_v27_sota_selective`; bổ sung 7 cột nhân quả Markov/Multi-hit/Reverse cho M1 và 7 schema profiles sạch trong `VALID_SCHEMAS` (giữ nguyên `FeatureCacheManager.SCHEMA_VERSION = "v2.7_domain_clean"`).
2. **Động cơ SOTA & Bộ định tuyến 5 Ngũ Hành M2 (`E-60B`):** Tích hợp `MultiFamilyModelAdapter` (`CatBoost_Poisson`, `LGBM_Poisson`, `ExtraTrees_Shallow`, `XGB_Poisson`, `XGB_Ranker`, `XGB_Binary`) lưu `.joblib` chuẩn hóa; xây dựng **`M2ElementRouter`** học trên cửa sổ quan sát động (`element_obs_window_days`: `60/180/365/expanding`) từ 9 cung Kỳ Môn (`jiXiongScore`, Không Vong, Mã Tinh) + Bát Tự 4 trụ + Tử Vi + Regime + rolling 5 Hành để Agent M2 tự tìm chiến lược chọn Hành tối ưu.
3. **Cổng Chọn Lọc 2 Chiều L1 & Đồng Bộ Toàn Chuỗi (`E-60C`):** Đưa cả `raw_gap12` (`select_top_day_pct`) và **Regime L1 (`max_regime_entropy_pct`, `max_regime_shift_pct`)** + `M2ElementRouter` vào Optuna Search Space, thực thi đồng nhất từ Inner CV → Stitched OOS → Pre-Vault → RealityGap → Live Inference → `A_Allocator` & `PortfolioExecutor` (`PF_MB_pa3`); mở rộng `.joblib`/`cs_z_*` cho `ModelInference`, `post_train_audit.py`, `leakage_scan.py`, `holdout_validator.py`, `onnx_exporter.py`, `candidate_harvester.py`, `preprocessing_bundle.py`.
4. **Kỷ Luật QA & Nghiệm Thu 4 Chặng (`E-60D`):** TDD song hành trên từng task (`15/15` ACs), 4 cổng QA Checkpoints (`CP-0..CP-3`) với lệnh chạy và tiêu chí PASS/FAIL rõ ràng trước khi reset bộ nhớ ML (`reset_ml_memory.py`) và đẩy Cloud Train vòng mới.

---

## 2. Code-Ready Architecture, Interfaces & Contracts (Technical — EN)

### 2.1 Module & Exact Signature Specification

| File | Symbol / Class / Method | Exact Code-Ready Contract |
|---|---|---|
| `src/data/prize_contract.py` | `PrizeResult.prize_list_2d` | Add field `prize_list_2d: Tuple[str, ...] = ()` populated in `parse_draw()` & `parse_flat_tokens()` as `tuple(p[-2:] for p in valid_tokens if len(p) >= 2)`. Keep `prize_set_2d: frozenset` intact for `ONCE_PER_DAY` combo settlement. |
| `src/strategy/feature_builders/lottery_tech_builder.py` | `LotteryTechBuilder.build_causal_markov_and_multihit_features(draws_ordered)` | Strictly causal (query BEFORE update with Day `T` draw): returns per-date dict of 7 `100`-len float32 arrays: `mk_p_given_db`, `mk_p_given_g1` (Bayesian alpha=`20.0`, prior=`0.27`), `is_rev_t1_db`, `is_rev_t1_any`, `multihit_rate_30d`, `multihit_rate_90d`, `t1_hit_count`. Wired identically in `FeatureEngineer.build_dataset()` for both `mode="train"` and `mode="inference"`. |
| `src/data/feature_cache.py` | `VALID_SCHEMAS`, `SCHEMA_VERSION` | Keep `SCHEMA_VERSION = "v2.7_domain_clean"` (NEVER invalidate cache). Define `VALID_SCHEMAS = frozenset({"v2.7_domain_clean", "v2.7_m1_core", "v2.7_m1_core_plus", "v2.7_m2_pure", "v2.7_m2_global_core", "v2.7_m3_pure", "v2.7_m3_hybrid"})`. |
| `src/strategy/trainers/sota_model_adapter.py` *(NEW)* | `MultiFamilyModelAdapter`, `get_available_families()`, `is_count_objective(mode)` | Wraps `lgbm_poisson`, `catboost_poisson`, `extra_trees`, `xgb_poisson`, `xgb_binary`, `xgb_rankpair`, `xgb_rankndcg`. Exposes: `fit(X, y, eval_set=None, sample_weight=None, dates=None, eval_dates=None)`, `predict_raw(X) -> np.ndarray`, `predict_proba(X) -> np.ndarray` shape `(N, 2)` in `(0, 1)` (Poisson uses exact $p = 1 - e^{-\text{clip}(\hat{\lambda}, 0, 20)}$), `predict(X)`, `feature_names` (property returning `list[str]`), `feature_names_in_` (`np.ndarray`). `get_available_families()` probes imports safely without crashing offline Kaggle kernels. |
| `src/strategy/trainers/m2_element_router.py` *(NEW)* | `M2ElementRouter`, `HADO_DIGIT_TO_ELEMENT`, `extract_daily_element_context(astro_rows, draws_vec, regime_df)` | 5-Element Contextual Router (`Kim`, `Moc`, `Thuy`, `Hoa`, `Tho`) covering 100/100 numbers via Ha Do last-digit mapping (`1,6=Thuy`, `2,7=Hoa`, `3,8=Moc`, `4,9=Kim`, `0,5=Tho`). Consumes 9 Qimen palaces (`jiXiongScore`, `da_ji`, `da_xiong`, `isKongWang`, `hasMaStar`, `zhiFu`/`zhiShi`), 4-pillar Bazi (`bz_cnt`, `rel_day_s/b`, `rel_mon_b`), Ziwei major stars, `regime_dim_0..5`, and strictly lagged rolling 7d/14d/30d multi-hit rates of the 5 elements. Configurable hyperparams (sampled by Optuna): `router_mode` (`"off" \| "agreement_gate" \| "soft_boost" \| "hard_filter"`), `router_family` (`"lgbm" \| "catboost" \| "ridge"`), `obs_window_days` (`60 \| 180 \| 365 \| None`), `top_k` (`1 \| 2`), `min_gap_pct` (`0..80`), `boost_alpha` (`0.05..0.35`). Methods: `fit(daily_ctx_df, cutoff_date)`, `predict_day(day_ctx_row) -> Dict[str, Any]` returning `{scores_by_el, top_elements, element_gap12, gap_pass}`, `apply_to_number_scores(numbers, raw_scores, day_pred) -> Tuple[np.ndarray, bool, str]`. Persisted via `joblib.dump(..., f"{base}_element_router.joblib", compress=3)`. |
| `src/strategy/trainers/base_stream_trainer.py` | `compute_raw_gap12(raw_scores)`, `evaluate_l1_selective_regime_gate(...)`, `resolve_schema_profile_columns(module_name, df_columns, schema_profile)` | Unified helpers shared with `RealityGapEvaluator` & `ModelInference` (single source of truth, zero logic duplication). `evaluate_l1_selective_regime_gate()` checks: (1) `raw_gap12 >= gap_threshold` (`LOW_GAP_CONVICTION`); (2) `regime_dim_0 <= entropy_threshold` (`REGIME_ENTROPY_GATE`); (3) `regime_dim_1 <= shift_threshold` (`REGIME_SHIFT_GATE`); (4) optional `M2ElementRouter` (`ELEMENT_ROUTER_MISMATCH`). |

### 2.2 Zero-Hardcode Optuna Search Space (Per-Module Agent Exploration)

| Gene Key | Search Domain | Applied Modules | Causal Calibration Rule |
|---|---|---|---|
| `schema_profile` | M1: `["v2.7_m1_core_plus", "v2.7_m1_core", "v2.7_domain_clean"]`<br>M2: `["v2.7_m2_pure", "v2.7_m2_global_core", "v2.7_domain_clean"]`<br>M3: `["v2.7_m3_pure", "v2.7_m3_hybrid", "v2.7_domain_clean"]` | M1, M2, M3 | Pure subsets filter columns in `prepare_data()`; cache superset stays `v2.7_domain_clean`. |
| `model_family` | Filtered by `get_available_families()`: `["catboost_poisson", "lgbm_poisson", "extra_trees", "xgb_poisson", "xgb_rankpair", "xgb_rankndcg", "xgb_binary"]` | M1, M2, M3 | Propagated identically to Inner CV, `train()`, `_evaluate_gene_stitched_forward_oos()`, Pre-Vault Retrain, and Final Retrain. |
| `gate_mode` | `["raw_gap12", "none"]` | M1, M2, M3 | Legacy champions without `gate_mode` default to `"daily_z"` (`min_daily_z_margin` + `p_abs`). |
| `select_top_day_pct` | Categorical `[20, 30, 40, 50, 70, 100]` (when `gate_mode == "raw_gap12"`) | M1, M2, M3 | `gap_threshold = np.percentile(es_gaps, 100 - select_top_day_pct)` strictly on Train/ES. |
| `max_regime_entropy_pct` | Categorical `[25, 30, 40, 50, 70, 100]` (`100` = disabled) | M1, M2, M3 | `entropy_threshold = np.percentile(train_day_reg0, max_regime_entropy_pct)` strictly on Train days. |
| `max_regime_shift_pct` | Categorical `[50, 70, 85, 100]` (`100` = disabled) | M1, M2, M3 | `shift_threshold = np.percentile(train_day_reg1, max_regime_shift_pct)` strictly on Train days. |
| `element_router_mode` | `["off", "agreement_gate", "soft_boost", "hard_filter"]` | M2 only | Enables Agent M2 to discover whether & how 5-Element routing improves OOS ROI. |
| `element_router_family` | `["lgbm", "catboost", "ridge"]` | M2 (when mode != `"off"`) | Router estimator trained on `obs_window_days`. |
| `element_obs_window_days` | `[60, 180, 365, None]` (`None` = expanding all `< cutoff`) | M2 (when mode != `"off"`) | Agent observes trailing window to adapt which element wins under current regime. |
| `element_top_k` / `element_min_gap_pct` | `top_k in [1, 2]`, `min_gap_pct in [0, 30, 50, 70]` | M2 (when mode != `"off"`) | `element_gap_threshold` fitted strictly on Router ES slice. |

### 2.3 Canonical Artifact JSON Contracts (Train ↔ Audit ↔ Live SSoT)

```json
// {base}_threshold.json (Sprint 60 additive keys — backward compatible with legacy)
{
  "model_family": "catboost_poisson",
  "feature_schema_version": "v2.7_m3_pure",
  "gate_mode": "raw_gap12",
  "select_top_day_pct": 100,
  "gap_threshold": 0.0,
  "max_regime_entropy_pct": 30,
  "regime_entropy_threshold": 6.4125,
  "max_regime_shift_pct": 100,
  "regime_shift_threshold": null,
  "element_router": {
    "mode": "off",
    "family": null,
    "obs_window_days": null,
    "top_k": 1,
    "min_gap_pct": 0,
    "gap_threshold": 0.0,
    "boost_alpha": 0.15
  },
  "l1_sizing_mode": "flat_1x",
  "min_daily_z_margin": 0.0,
  "p_abs_oos_p10": 0.295,
  "promotion_evidence": { "roi_lcb": 0.0353, "dsr": 0.96, "p_perm": 0.002, "vault_power": 0.65, "n_active_days": 833, "n_vault_trades": 18, "recent_regime_roi": 0.239 }
}
```

```json
// {base}_preprocessing.json (version=2, sha256 bound to .joblib & optional _element_router.joblib)
{
  "version": 2,
  "candidate_id": "MB_m3_match2_win_...",
  "feature_schema_version": "v2.7_m3_pure",
  "model_family": "catboost_poisson",
  "feature_columns": ["... exact post-drop columns matching pca_encoder.n_features_in_ ..."],
  "selected_features": ["..."],
  "date_constant_cols": ["..."],
  "sha256": {
    "model": "<sha256 of .joblib>",
    "encode_maps": "<sha256 of _encode_maps.json>",
    "pca_encoder": "<sha256 of _pca_encoder.pkl>",
    "element_router": "<optional sha256 of _element_router.joblib when M2 router enabled>"
  }
}
```

### 2.4 Train ↔ Sandbox ↔ Live Inference Parity Matrix

| Component | Training (`BaseStreamTrainer`) | Sandbox (`RealityGapEvaluator`) | Live (`ModelInference`) | Audit (`post_train_audit` / `leakage_scan`) |
|---|---|---|---|---|
| **7 M1 Markov/Multi-hit cols** | `FeatureEngineer.build_dataset(mode="train")` | Same cached/built matrix | `FeatureEngineer.build_dataset(mode="inference")` (strictly `< infer_date`) | Verified in `df_cols` & Day-T corr `< 0.15` |
| **Post-drop PCA 5D** | Drop `_date_constant_cols` → fit PCA → save `feature_columns_before_pca` | Load `_preprocessing.json["feature_columns"]` → transform | Load `_manifest_columns` → transform (matches `n_features_in_`) | `prepare_champion_dmatrix_frame` uses manifest cols + `cs_z_*` |
| **Model Scoring** | `predict_raw()` for gap/rank; `predict_proba()` for PR-AUC/log_loss | `predict_raw()` for gate/rank; `predict_proba()` for logs | `predict_raw()` for L1 gate; `predict_proba()[:, 1]` downstream | Check 6 replays `predict_proba()[:, 1]` (`diff < 1e-9`) |
| **L1 2D Gate + M2 Router** | `evaluate_l1_selective_regime_gate()` (shared helper) | Same shared helper | Same shared helper → emits `LOW_GAP_CONVICTION` / `REGIME_ENTROPY_GATE` / `REGIME_SHIFT_GATE` / `ELEMENT_ROUTER_MISMATCH` | `_element_router.joblib` sha256 verified in `preprocessing_bundle.py` |

---

## 3. Epics, User Stories & Acceptance Criteria (4 Epics, 5 User Stories, 15 ACs)

| Epic ID | Epic Name | Priority | Stories | Tasks | Est. Effort |
|---|---|---|---|---|---|
| **E-60A** | ML/WFO/Audit Bug Closure & Clean Feature Schemas | **P0** | `US-601`, `US-602` | `T-60-01..03` | 1.5d |
| **E-60B** | SOTA `MultiFamilyModelAdapter`, `M2ElementRouter` & `.joblib` Pipeline | **P0** | `US-603`, `US-604` | `T-60-04..06` | 2.5d |
| **E-60C** | 2D L1 Selective/Regime Gate, Loader Parity & Tier-2 Causal Regime Wiring | **P0** | `US-605` | `T-60-07..09` | 2.0d |
| **E-60D** | TDD Regression, 4-Stage QA Checkpoints, Memory Reset & Cloud Launch Prep | **P0** | Cross-cutting | `T-60-10..12` | 1.0d |

### Chi tiết 5 User Stories & 15 Acceptance Criteria (Khớp 1-1 với Contract JSON)

#### US-601: Multi-Hit Preservation & Selection Parity in Audit (`E-60A`)
- [ ] `AC-S60-01`: `PrizeResult` (`src/data/prize_contract.py`) SHALL add `prize_list_2d: Tuple[str, ...] = ()` preserving exact 27-prize multiplicity (keeping `prize_set_2d: frozenset` unchanged for combo `ONCE_PER_DAY`). `RealityGapEvaluator._load_draws_for_inference()` (`L333,L342`) SHALL populate `draw["numbers"]` from `list(p_contract.prize_list_2d)` (fallback flattening `prizes_by_rank.values()`, NEVER `set()` or `sorted(set(...))`) so `settle_match2_day()` (`L1002`) counts true 2x/3x/4x hits.
- [ ] `AC-S60-02`: `RealityGapEvaluator` SHALL select daily numbers via `_select_daily_mask_by_thr_pct()`, and `report_ml_analyze.py` SHALL NOT set `is_training_active=True` solely from DB mtime when local training configs are disabled and no trainer process is alive.
- [ ] `AC-S60-03`: Re-evaluating `MB_m2_match2_win_15_0129` on frozen multi-hit fixture yields positive multi-hit adjusted PnL instead of single-hit `-4.41M` truncation.

#### US-602: Leak-Free WFO, Post-Drop PCA Parity, Vault Guard, Clean Schemas & 7 M1 Causal Features (`E-60A`)
- [ ] `AC-S60-04`: `HierarchicalStreamTrainer._fit_and_predict_inner_fold()` SHALL accept `X_es, y_es, df_inner_es, es_kept_idx` and forward `X_es/y_es` to `eval_set` when `not self.is_hierarchical` (zero val leak).
- [ ] `AC-S60-05`: `BaseStreamTrainer.prepare_data()` SHALL support `drop_date_constant_before_pca` removing `_date_constant_cols` before fitting `VectorGeneEncoder` PCA 5D with exact post-drop `feature_columns_before_pca` persisted in `_preprocessing.json` (matching `pca_encoder.n_features_in_`); BOTH Outer Gate (`L3743-L3752`) and Pre-Vault Retrain (`L3836-L3840`) SHALL set `tier2_pass = False` when `n_vault_trades == 0`; `n_trials_search` (`L3640`) SHALL check stitched calendar span (`len(_daily_for_gate_10y) >= 1000 and n_obs_10y >= min_active_days`); and `CemeteryAwareSampler.CURRENT_RULE_VERSION` SHALL bump to `"s60_v27_sota_selective"` keyed by `(stream, rule_version, model_family, objective_mode)`.
- [ ] `AC-S60-06`: `VALID_SCHEMAS` SHALL recognize `v2.7_domain_clean`, `v2.7_m1_core`, `v2.7_m1_core_plus`, `v2.7_m2_pure`, `v2.7_m2_global_core`, `v2.7_m3_pure`, `v2.7_m3_hybrid` at validation layer (replacing hardcoded `== "v2.7_domain_clean"` at `model_inference.py:L314,L401,L1266`) while keeping `FeatureCacheManager.SCHEMA_VERSION = "v2.7_domain_clean"`; `LotteryTechBuilder` + `FeatureEngineer` SHALL add the 7 strictly causal M1 features (`mk_p_given_db`, `mk_p_given_g1`, `is_rev_t1_db`, `is_rev_t1_any`, `multihit_rate_30d`, `multihit_rate_90d`, `t1_hit_count`) with Train–Inference parity and zero leakage, while Optuna explores per-module `schema_profile` without hardcoding and without breaking 3 legacy bundles.

#### US-603: SOTA `MultiFamilyModelAdapter`, Poisson Count Labels & `.joblib` Persistence (`E-60B`)
- [ ] `AC-S60-07`: `requirements.txt` SHALL pin `lightgbm==4.7.0` and `catboost==1.2.10`; `cloud_train_pipeline.ipynb` Cell 1 SHALL log ML package versions with non-fatal offline-safe `try/except` fallback; and `src/strategy/trainers/sota_model_adapter.py` (`MultiFamilyModelAdapter`) SHALL expose `get_available_families()`, `fit()`, `predict_raw()`, `predict_proba()` (exact Poisson $p = 1 - e^{-\text{clip}(\hat{\lambda}, 0, 20)}$ in `(0,1)`), `predict()`, `feature_names`, and `feature_names_in_`.
- [ ] `AC-S60-08`: `BaseStreamTrainer` Optuna search space SHALL explore `model_family` & `schema_profile`, pass integer `match_2_hits` (`>= 0`) via `_resolve_relevance_labels()` for Poisson/ranking modes (keeping binary `y` for `PR-AUC`/`log_loss`), keep clean `Flat 1x` L1 sizing, and propagate `model_family` + `schema_profile` identically across Inner CV, `train()`, `_evaluate_gene_stitched_forward_oos()`, Pre-Vault Retrain, and Final Retrain.
- [ ] `AC-S60-09`: `BaseStreamTrainer._save_champion()` SHALL persist `MultiFamilyModelAdapter` cleanly to `{base}.joblib` (with sha256-bound `_preprocessing.json`, `_pca_encoder.pkl`, `_encode_maps.json`, `_threshold.json`, and optional `{base}_element_router.joblib`) without calling XGBoost-only `.get_booster()`.

#### US-604: Adaptive M2 5-Element Contextual Router (`E-60B`)
- [ ] `AC-S60-10`: `src/strategy/trainers/m2_element_router.py` (`M2ElementRouter`) SHALL extract strictly causal 5-element daily context (9 Qimen palaces `jiXiongScore`/KongWang/MaStar + 4-pillar Bazi + Ziwei + `regime_dim_0..5` + lagged rolling 7d/14d/30d multi-hit rates for 100/100 Ha Do numbers) and train strictly on trailing `obs_window_days` (`60 | 180 | 365 | None`) `< cutoff`.
- [ ] `AC-S60-11`: For `m2_match2`, Optuna SHALL explore `element_router_mode` (`off | agreement_gate | soft_boost | hard_filter`), `element_router_family` (`lgbm | catboost | ridge`), `element_obs_window_days`, `element_top_k`, and `element_min_gap_pct`; winning M2 router SHALL serialize to `{base}_element_router.joblib` (sha256-bound in `_preprocessing.json`, copied by `CandidateHarvester`, verified by `preprocessing_bundle.py`, and replayed identically in Sandbox & Live Inference).

#### US-605: 2D L1 Selective/Regime Gate, Full Loader Parity & Tier-2 Causal Regime Wiring (`E-60C`)
- [ ] `AC-S60-12`: Shared helper `evaluate_l1_selective_regime_gate()` SHALL enforce train/ES-calibrated `raw_gap12` (`select_top_day_pct`), L1 Regime Entropy (`max_regime_entropy_pct` on `regime_dim_0`), L1 Regime Shift (`max_regime_shift_pct` on `regime_dim_1`), and optional `M2ElementRouter` identically across Inner CV, Stitched OOS, Pre-Vault, `RealityGapEvaluator`, and `ModelInference` — emitting `LOW_GAP_CONVICTION` / `REGIME_ENTROPY_GATE` / `REGIME_SHIFT_GATE` / `ELEMENT_ROUTER_MISMATCH` without double-blocking by `p_abs`/`min_daily_z_margin` when `gate_mode == "raw_gap12"` (keeping legacy fallback).
- [ ] `AC-S60-13`: `ModelInference` (`.joblib` loader + `os.path.splitext` encode_maps fix at `L1472,L2773,L2874` + `_element_router.joblib` replay), `RealityGapEvaluator`, `post_train_audit.py` (target resolver, loader, Check 1 with `feature_names_in_` & `cs_z_*`, Check 6 via `predict_proba`), `leakage_scan.py` (`prepare_champion_dmatrix_frame` & `_check_champion_compatibility` with `.joblib`/`cs_z_*`), `holdout_validator.py` (secondary compat `.joblib`/`.pkl`), `candidate_harvester.py` + `preprocessing_bundle.py` (sibling `_element_router.joblib`), and `onnx_exporter.py` (`SKIPPED_NON_XGBOOST` caller-side guard) SHALL work cleanly alongside 3 legacy bundles.
- [ ] `AC-S60-14`: Live caller at `src/pipeline/model_inference.py:L2068` SHALL pass causal `regime_vector` (`regime_dim_0`, `regime_dim_1`) into `A_Allocator.allocate()`, which SHALL derive causal `regime_score` for `DynamicLeveragePolicy.evaluate_trading_stance()` instead of static default `0.75`; primary live vehicle `PortfolioExecutor` (`PF_MB_pa3`) SHALL respect all L1 `NO_TRADE` gate reasons and `src/strategy/a_allocator.py#_regime_gate`.
- [ ] `AC-S60-15`: Automated TDD suite `tests/unit/test_sprint60_sota_selective_regime.py` covers `15/15` ACs (`0` regressions on `test_sprint59_root_cause_remediation.py`), passing all 4 QA Checkpoints (`CP-0..CP-3`) including `/qa-pro` 10-layer verification, Cloud ZIP `< 500MB` (`bad_champ=0`), `reset_ml_memory.py`, and 10-trial local smoke WFO across `m1/m2/m3_match2`.

---

## 4. Granular Task Breakdown (12 Code-Ready Tasks — TDD Song Hành)

| Task ID | Epic | File(s) | Exact Code-Ready Scope | TDD Verification Command |
|---|---|---|---|---|
| **T-60-01** | E-60A | `src/data/prize_contract.py`, `src/strategy/reality_gap_evaluator.py`, `src/scripts/report_ml_analyze.py` | Thêm `prize_list_2d: Tuple[str, ...] = ()` vào `PrizeResult` (`parse_draw` + `parse_flat_tokens`, giữ `prize_set_2d: frozenset`); sửa `reality_gap_evaluator.py:L333,L342` đọc `list(p_contract.prize_list_2d)` (fallback flatten `prizes_by_rank.values()`) cho `settle_match2_day()` (`L1002`); chọn số qua `_select_daily_mask_by_thr_pct()`; sửa `is_training_active` trong `report_ml_analyze.py`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k multihit` |
| **T-60-02** | E-60A | `src/strategy/trainers/hierarchical_trainer.py`, `src/strategy/trainers/base_stream_trainer.py` | Thêm `X_es, y_es, df_inner_es, es_kept_idx` vào `HierarchicalStreamTrainer._fit_and_predict_inner_fold()`; thêm `drop_date_constant_before_pca` drop `_date_constant_cols` trước `VectorGeneEncoder` PCA 5D khớp `feature_columns_before_pca` & `pca_encoder.n_features_in_`; chặn Vault `0` lệnh (`n_vault_trades > 0`) ở **cả Outer Gate (`L3743-L3752`) & Pre-Vault (`L3836-L3840`)**; sửa `n_trials_search` (`L3640`) theo `len(_daily_for_gate_10y) >= 1000 and n_obs_10y >= min_active_days`; bump `CemeteryAwareSampler.CURRENT_RULE_VERSION = "s60_v27_sota_selective"` lọc theo `model_family`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k wfo_integrity` |
| **T-60-03** | E-60A | `src/data/feature_cache.py`, `src/strategy/feature_builders/lottery_tech_builder.py`, `src/strategy/feature_engineer.py`, `src/strategy/trainers/base_stream_trainer.py`, `src/pipeline/model_inference.py` | Định nghĩa `VALID_SCHEMAS` (7 profiles: `v2.7_domain_clean`, `v2.7_m1_core`, `v2.7_m1_core_plus`, `v2.7_m2_pure`, `v2.7_m2_global_core`, `v2.7_m3_pure`, `v2.7_m3_hybrid` — giữ `SCHEMA_VERSION = "v2.7_domain_clean"`); đổi 3 check cứng ở `model_inference.py:L314,L401,L1266` sang `in VALID_SCHEMAS`; thêm `LotteryTechBuilder.build_causal_markov_and_multihit_features()` (7 cột nhân quả additive parity Train–Inference trong `FeatureEngineer`); thêm `resolve_schema_profile_columns()` để Optuna tự chọn `schema_profile` (giải phóng M3 khỏi 98.3% ảnh hưởng M1 & M2 khỏi 90 cột 5-user). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k schema` |
| **T-60-04** | E-60B | `requirements.txt`, `cloud_train_pipeline.ipynb`, `src/strategy/trainers/sota_model_adapter.py` *(NEW)* | Pin `lightgbm==4.7.0`, `catboost==1.2.10` vào `requirements.txt`; cập nhật Cell 1 `cloud_train_pipeline.ipynb` in ML versions + `pip install` trong `try/except` non-fatal an toàn Kaggle offline; tạo `MultiFamilyModelAdapter` (`get_available_families()`, `fit()`, `predict_raw()`, `predict_proba()` với Poisson $1 - e^{-\text{clip}(\lambda, 0, 20)}$, `predict()`, `feature_names`, `feature_names_in_`). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k adapter` |
| **T-60-05** | E-60B | `src/strategy/trainers/m2_element_router.py` *(NEW)* | Tạo `M2ElementRouter` (5 Ngũ Hành Hà Đồ phủ `100/100` số, trích xuất 9 cung Kỳ Môn `jiXiongScore`/Không Vong/Mã Tinh + Bát Tự 4 trụ + Tử Vi + `regime_dim_0..5` + lagged rolling 7d/14d/30d của 5 Hành); học nhân quả trên `obs_window_days` (`60 \| 180 \| 365 \| None`); hỗ trợ 4 chế độ `off \| agreement_gate \| soft_boost \| hard_filter`, 3 họ `lgbm \| catboost \| ridge`, `top_k`, `min_gap_pct`; serialize `.joblib`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k element_router` |
| **T-60-06** | E-60B | `src/strategy/trainers/base_stream_trainer.py` | Mở Optuna Search Space Zero-Hardcode (`schema_profile`, `model_family`, M2 router params); nối `MultiFamilyModelAdapter` + `M2ElementRouter` đồng nhất xuyên suốt Inner CV, `train()`, `_evaluate_gene_stitched_forward_oos()`, Pre-Vault Retrain, Final Retrain; mở rộng `_resolve_relevance_labels()` (`L655`) trả `match_2_hits` nguyên cho Poisson/ranking (giữ `y` nhị phân cho `PR-AUC`/`log_loss`); giữ `Flat 1x` sạch ở L1; cập nhật `_save_champion()` lưu `{base}.joblib` + optional `{base}_element_router.joblib` + `_preprocessing.json` + `_threshold.json`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k poisson_trainer` |
| **T-60-07** | E-60C | `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/reality_gap_evaluator.py`, `src/pipeline/model_inference.py` | Tạo shared helpers `compute_raw_gap12()` + `evaluate_l1_selective_regime_gate()` (hỗ trợ `raw_gap12` `select_top_day_pct`, `max_regime_entropy_pct` trên `regime_dim_0`, `max_regime_shift_pct` trên `regime_dim_1`, và `M2ElementRouter`, tất cả fit quantile thuần trên Train/ES); ghi đầy đủ vào `*_threshold.json`; đồng bộ thực thi xuyên suốt Trainer, RealityGap, ModelInference (`LOW_GAP_CONVICTION` / `REGIME_ENTROPY_GATE` / `REGIME_SHIFT_GATE` / `ELEMENT_ROUTER_MISMATCH`), không chặn đúp bởi `p_abs`/`min_daily_z_margin`, giữ legacy fallback. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k selective_gate` |
| **T-60-08** | E-60B/C | `src/pipeline/model_inference.py`, `src/strategy/reality_gap_evaluator.py`, `src/scripts/post_train_audit.py`, `src/scripts/leakage_scan.py`, `src/mlops/onnx_exporter.py`, `src/mlops/candidate_harvester.py`, `src/mlops/preprocessing_bundle.py`, `src/strategy/holdout_validator.py` | Hỗ trợ `.joblib` + sửa `os.path.splitext` encode_maps (`L1472,L2773,L2874`) + nạp `_element_router.joblib` ở `model_inference.py`; fallback `predict_raw()`/`predict_proba()` ở `reality_gap_evaluator.py`; sửa `post_train_audit.py` (target resolver, loader, Check 1 `feature_names_in_` & `cs_z_*`, Check 6 `predict_proba`); sửa `leakage_scan.py` (`prepare_champion_dmatrix_frame`, `_check_champion_compatibility`); copy `_element_router.joblib` trong `candidate_harvester.py` & verify sha256 trong `preprocessing_bundle.py`; routing nhẹ `.joblib`/`.pkl` trong `holdout_validator.py`; caller-side guard `SKIPPED_NON_XGBOOST` ở `onnx_exporter.py`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k compat_loader` |
| **T-60-09** | E-60C | `src/pipeline/model_inference.py`, `src/strategy/a_allocator.py`, `src/strategy/portfolio/portfolio_executor.py`, `config/evolution_engine.yaml` | Tại live caller `model_inference.py:L2068`, truyền `regime_vector` nhân quả (`regime_dim_0`, `regime_dim_1`) vào `A_Allocator.allocate()`; tính `regime_score` nhân quả trong `a_allocator.py` cho `DynamicLeveragePolicy.evaluate_trading_stance()` thay default `0.75`; cập nhật `PortfolioExecutor` (`PF_MB_pa3`) tôn trọng mọi lý do `NO_TRADE` L1 và dùng `A_Allocator._regime_gate` (PolicyGene, default `0.40`). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k regime_wiring` |
| **T-60-10** | E-60D | `tests/unit/test_sprint60_sota_selective_regime.py` | Hoàn thiện toàn bộ bộ TDD đơn vị + tích hợp phủ 15/15 ACs (`AC-S60-01..15`), test Train↔Sandbox↔Live parity (`diff < 1e-6`), test backward-compat 3 legacy champions, và chạy hồi quy `test_sprint59_root_cause_remediation.py`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py tests/unit/test_sprint59_root_cause_remediation.py` |
| **T-60-11** | E-60D | `src/scripts/post_train_audit.py`, `src/scripts/leakage_scan.py`, `src/mlops/hub_client.py` | Thực thi `/qa-pro` 10 tầng: `leakage_scan` 6/6 PASS (gồm 7 cột Markov/Multi-hit mới), `post_train_audit` 9/9 PASS, `taxonomy_guard --no-heal`, dry-run inference, làm mới `PF_MB_pa3_audit.json`, re-audit multi-hit cho 3 legacy + `m2_match2_win_15_0129`, verify Cloud ZIP `< 500MB` (`bad_champ=0`). | `.\.venv\Scripts\python.exe -m src.scripts.leakage_scan && .\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal && .\.venv\Scripts\python.exe -m src.scripts.ml_inference_runner --dry-run --force` |
| **T-60-12** | E-60D | `src/scripts/reset_ml_memory.py`, `models/optuna_wfo_*.db` | Chạy `reset_ml_memory.py` archive/reset `optuna_wfo_*.db` + cemetery cũ sang `s60_v27_sota_selective`; chạy smoke WFO local (`10` trials/luồng cho `m1/m2/m3_match2`) xác minh Optuna khám phá đa dạng (`schema_profile`, `model_family`, 2D gate, M2 `element_router_mode`) với `0` crash; xuất báo cáo sẵn sàng Cloud Train. | `.\.venv\Scripts\python.exe src/scripts/reset_ml_memory.py --dry-run` |

---

## 5. Cổng Kiểm Định QA Checkpoints (4 Mandatory Go/No-Go Gates)

> [!CAUTION]
> Không được chuyển sang Epic kế tiếp nếu Checkpoint của Epic trước chưa đạt **100% PASS** bằng bằng chứng thực thi lệnh thật (Execution Evidence — ADR-006).

| Checkpoint | Thời điểm | Tiêu chí PASS (Go/No-Go) | Lệnh kiểm chứng bắt buộc |
|---|---|---|---|
| **CP-0 (Bug & Schema Gate)** | Sau `T-60-01..03` | • `PrizeResult.prize_list_2d` giữ đủ 27 giải, `m2_match2_win_15_0129` fixture ra PnL dương<br>• `HierarchicalStreamTrainer` zero val leak; PCA khớp `n_features_in_`; Vault 0-trade FAIL cả Outer & Pre-Vault<br>• `leakage_scan.py` **6/6 PASS** (7 cột Markov/Multi-hit mới có `|corr| < 0.15` trên ngày T, `0` rò rỉ)<br>• 3 legacy champions load bình thường (`FeatureCacheManager.SCHEMA_VERSION` không đổi) | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k "multihit or wfo_integrity or schema" && .\.venv\Scripts\python.exe -m src.scripts.leakage_scan` |
| **CP-1 (SOTA Adapter & M2 Router Gate)** | Sau `T-60-04..06` | • `MultiFamilyModelAdapter` chạy sạch cả `catboost_poisson`, `lgbm_poisson`, `extra_trees`, `xgb_poisson`, `xgb_rankpair`, `xgb_rankndcg`, `xgb_binary`; Poisson `predict_proba` nằm trong `(0, 1)`<br>• `M2ElementRouter` học nhân quả trên `obs_window_days`, serialize `.joblib` + `sha256` hợp lệ<br>• `BaseStreamTrainer` truyền đồng nhất `model_family` + `schema_profile` qua cả 4 chặng (Inner CV / Stitched / Pre-Vault / Final), lưu `.joblib` không lỗi `.get_booster()` | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py -k "adapter or element_router or poisson_trainer"` |
| **CP-2 (Parity & Live Safety Gate)** | Sau `T-60-07..09` | • Parity `Train ↔ Sandbox ↔ Live` cho `.joblib` + `_element_router.joblib` + 2D gate (`raw_gap12` + `Low-Entropy/Low-Shift`) sai lệch `< 1e-6`<br>• `post_train_audit.py` Check 1 & Check 6 (`diff < 1e-9`) + `leakage_scan.py` PASS cho mock Champion `.joblib` có `cs_z_*`<br>• `onnx_exporter` trả `SKIPPED_NON_XGBOOST` (non-blocking)<br>• `A_Allocator` dùng `regime_score` nhân quả (không còn `0.75` cứng) & `PF_MB_pa3` tôn trọng mọi lý do `NO_TRADE` L1 | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py tests/unit/test_sprint59_root_cause_remediation.py` |
| **CP-3 (Institutional QA-Pro & Launch Gate)** | Sau `T-60-10..12` | • `15/15` ACs (`AC-S60-01..15`) có execution evidence xanh trong `requirement-contract-sprint60-sota-selective.json`<br>• `taxonomy_guard.py --no-heal` → `[PASS]`<br>• `ml_inference_runner --dry-run --force` → exit `0`<br>• Cloud ZIP `< 500MB` (target `< 80MB`), `0` `.jsonl`, `0` `.db` rác, `bad_champ=0`<br>• Smoke local `10` trials/stream (`m1/m2/m3_match2`) xác minh `0` crash + `reset_ml_memory.py` sẵn sàng cho vòng Cloud Train mới | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint60_sota_selective_regime.py && .\.venv\Scripts\python.exe -m src.scripts.leakage_scan && .\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal && .\.venv\Scripts\python.exe -m src.scripts.ml_inference_runner --dry-run --force` |

---

## 6. Out of Scope, Guardrails & Next Steps

- **Out of Scope (Sprint 60):** Chưa gộp ensemble đa module (`M1 ∩ M2 ∩ M3` hay Caruana stacking) — chỉ thực hiện sau khi từng module đơn lẻ có Champion vượt chuẩn độc lập. Không mở tập Vault sau `2026-09-25` trong toàn bộ quá trình code & smoke test. Không áp cứng `2x/3x` sizing theo `raw_gap12` ở L1.
- **Guardrails cố định:**
  - Cloud Train Payload Guard (`ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}`, `< 50MB/file`, `< 500MB` ZIP, `0` `.jsonl`/`.db`).
  - Không nới lỏng `roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`, `n_vault_trades > 0`.
  - Bảo toàn 100% tương thích ngược cho 3 Champion legacy grandfathered.
- **Next Steps:** Bắt đầu `/implement` tuần tự theo 4 chặng Checkpoint (`CP-0`: `T-60-01..03` → `CP-1`: `T-60-04..06` → `CP-2`: `T-60-07..09` → `CP-3`: `T-60-10..12`).

---

## 7. Council Review Round 4 — Addendum (Bổ sung sau rà soát code thực tế, 2026-11-26)

> [!IMPORTANT]
> Các mục dưới đây là **bổ sung/chỉnh sửa bắt buộc** khi implement; không đổi số lượng 15 ACs / 12 Tasks / 4 CP (giữ parity contract). Mỗi mục gắn vào Task & Checkpoint tương ứng.

| # | Phát hiện (đối chiếu code thật) | Chỉnh sửa bắt buộc | Gắn vào |
|---|---|---|---|
| R4-1 | `regime_gate` **không có** trong `config/evolution_engine.yaml`; nó là PolicyGene của `A_Allocator` (`a_allocator.py:55` default `0.40`, `:122` đọc `champion_gene`). Mặc định `regime_score` khác nhau: `a_allocator.py:329` = `0.75`, `dynamic_leverage_policy.py:184` = `0.70`. | Đã sửa tham chiếu AC-S60-14 / T-60-09 sang `A_Allocator._regime_gate`. Hàm `regime_score` nhân quả phải được định nghĩa tường minh: `regime_score = 1 - percentile_rank(regime_dim_0 | train_dist)` (clip `[0,1]`), kiểm thử rằng `regime_score < _regime_gate` ⇒ `NO_TRADE` và không còn dùng default tĩnh khi có `regime_vector`. | T-60-09, CP-2 |
| R4-2 | Điểm lưu/đọc model gắn XGBoost-only không chỉ ở một hàm: `base_stream_trainer.py` có `get_booster` tại ~`L858` (warm-start), `L1285-1287`, `L2053-2061` (lưu `.json`), `L2364-2381` (xuất UBJ + importance gain), `L2785`. Không tồn tại hàm tên `_save_champion` theo grep. | T-60-06 phải **liệt kê & bọc** từng điểm bằng nhánh `isinstance(model, MultiFamilyModelAdapter)` (importance qua `adapter.feature_importances_`, bỏ UBJ/ONNX, warm-start chỉ cho XGB). Thêm test "grep-guard": không còn `get_booster()` không có guard. Dùng **symbol-based anchor** (grep trước khi sửa), không tin số dòng. | T-60-06, CP-1 |
| R4-3 | **Selection bias / đa kiểm định**: các số liệu `+14.83%`, `+11.18%`, `p=0.0020` được chọn sau khi thử nhiều cấu hình; `p` chưa hiệu chỉnh; M2 `p=0.0958` **chưa đạt** ngưỡng. | Coi toàn bộ là **giả thuyết hướng đi**, không phải kết quả được chấp nhận. Cổng promotion giữ nguyên (`roi_lcb>0`, `DSR>=0.95` hiệu chỉnh theo **số trial thực tế gồm cả `model_family × schema_profile × gate`**, `p_perm<0.05`, `n_vault_trades>0`). Báo cáo CP-3 phải in `n_trials_effective` cho DSR. Không mở Vault để "xác nhận" thêm. | T-60-06/T-60-11, CP-3 |
| R4-4 | Không gian tìm kiếm mở rộng (7 family × 7 schema × gate × router) làm loãng ngân sách trial/stream (~`400` trial/shard). | Thêm cấu hình kill-switch/allowlist: `config/evolution_engine.yaml#sprint60.model_family_allowlist` & `#sprint60.schema_profile_allowlist` (mặc định: tất cả; rỗng ⇒ quay về `xgb_*` + `v2.7_domain_clean` legacy). Smoke WFO T-60-12 phải chứng minh Optuna phủ ≥ 3 family khác nhau. | T-60-06, T-60-12, CP-3 |
| R4-5 | Tính tái lập Train↔Live (`diff < 1e-6`): CatBoost/LightGBM đa luồng có thể khác biệt nhỏ. | Adapter cố định `random_state`, `thread_count=1` ở `predict`; test parity dùng cùng adapter đã `joblib.load`. | T-60-04, CP-2 |
| R4-6 | Quan sát được (ADR-006): `notifications.py:222` đã truyền `reason` tự do (nhận mã mới), nhưng API `GET /api/confidence-status` & `portfolio/status` chưa chắc phơi bày `gate_reason`/`element_router`. | T-60-09 bổ sung: expose `l1_gate_reason`, `model_family`, `schema_profile`, `element_router.mode` qua `confidence-status` (additive, không phá schema cũ) + dòng Telegram. | T-60-09, CP-2 |
| R4-7 | Payload Cloud: `hub_client.py` copy toàn bộ `src/` nên file mới tự vào ZIP; nhưng model CatBoost/ExtraTrees `.joblib` có thể > `50MB`. | Thêm guard khi lưu: nếu `.joblib` > `50MB` ⇒ trial bị loại (hoặc giảm `depth/iterations`); test `bad_champ=0` & ZIP `<500MB` trong CP-3. | T-60-06, CP-3 |
| R4-8 | `tests/unit/test_sprint60_sota_selective_regime.py` **chưa tồn tại**. | TDD: T-60-01 tạo file test (RED) trước khi sửa code; mỗi task thêm test đúng nhãn `-k`. | T-60-01..10 |
| R4-9 | Bắt buộc dependency cho Kaggle offline: `requirements.txt` chưa pin `lightgbm`/`catboost` (hiện chỉ `xgboost`, `scikit-learn`, `joblib`). | T-60-04 pin đúng phiên bản; `get_available_families()` phải lọc family thiếu lib để notebook không crash. | T-60-04, CP-1 |

**Kết luận Round 4:** Plan không cần thêm Epic/AC mới; cần áp dụng 9 chỉnh sửa trên (2 lỗi tham chiếu thực: R4-1, R4-2). Sẵn sàng `/implement` từ CP-0.
