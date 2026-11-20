---
title: "Wave 2 Code-Ready Spec — ML Training Core, Hierarchical Scoring & Causal WFO"
document_type: "Code-Ready Implementation Spec (Wave 2 of 5)"
sprint_id: "ml-e2e-recovery-v1"
wave: 2
bugs_covered: ["BUG-3", "BUG-4", "BUG-5", "BUG-6", "BUG-W1", "BUG-W2", "BUG-W3", "BUG-W4"]
contract_acs: ["REC-08", "REC-09", "REC-10", "REC-11", "REC-12", "REC-13", "REC-14", "REC-15"]
depends_on: "docs/stories/ml-recovery-wave1-audit-engine.md"
master_plan: "docs/stories/ml-e2e-recovery-master-plan.md"
task_tracker: "docs/plans/ml-e2e-recovery-tasks.md"
---

# Wave 2 — ML Training Core, Hierarchical Fix & Causal WFO (Sửa Lõi Train & Chống Rò Rỉ WFO)

## 1. Business Objective (Mục Tiêu Nghiệp Vụ — VI)
Khắc phục **8 lỗi cấu trúc trong lõi huấn luyện ML & WFO** để model thực sự học được tín hiệu có giá trị dự báo (nếu tồn tại) thay vì tự đảo ngược xếp hạng Top-K, rò rỉ tương lai về quá khứ, hoặc xóa 92% tập kiểm định:
- Sửa lỗi chí mạng `HierarchicalWrapper`: khi mô hình Macro tự tin (`>= 0.55`), phép nhân `p_macro * p_micro` đang dìm điểm số đẹp nhất xuống gần một nửa, đá số đẹp ra khỏi Top-K.
- Chuyển mặc định WFO sang `fold_strategy="forward"` (Causal Chronological WFO), nâng `CPCV_VAULT_DAYS` lên 120 ngày, và sửa bộ lọc Embargo để không xóa 92% tập validation và đếm đúng theo **số ngày** (không đếm số dòng).
- Chặn đường tắt `loops == 0` (Extract-Only) và `ComboMetaTrainer` ghi trực tiếp model chưa kiểm định / thiếu v2 manifest vào `models_champion/`.
- Loại bỏ cột rò rỉ thời gian `year`, chuẩn hóa đồng nhất thanh toán `ONCE_PER_DAY` ở cả 4 vị trí combo trong `base_stream_trainer.py`, sửa lỗi `NameError` của `vault_cutoff`, tháo ngòi nổ `DSR >= 0.98 + 0.02`, loại bỏ 18,000+ cảnh báo `feature_weights`, và dọn 3 file Optuna DB tràn số thực (`1.8e+186`).

---

## 2. Code-Ready Specifications (EN — Exact File Changes)

### Task W2-01 (`BUG-3` — CRITICAL): Fix Rank Inversion in `HierarchicalWrapper.predict_proba()`
- **File:** [hierarchical_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/hierarchical_trainer.py#L161-L184)
- **Root Cause:**
  ```python
  confident_macro = (p_macro >= 0.55)
  probas[:, 1] = np.where(confident_macro, p_macro * p_micro, p_micro)
  ```
  When `p_macro = 0.56` and `p_micro = 0.70`, result drops to `0.392`, whereas `p_macro = 0.54` keeps `0.70` → **non-monotonic discontinuity that kicks highest-confidence candidates OUT of Top-K!**
- **Exact Replacement (`L176-180`):**
  Use a strictly **monotonic log-odds / convex probability blend** (no threshold cliff!) so increasing either `p_macro` or `p_micro` strictly increases the combined score:
  ```python
            # Monotonic convex blend in probability/logit space (Trộn tuyến tính đơn điệu, xóa bỏ điểm gãy >= 0.55)
            # Macro weight defaults to 0.35 (overridable via self.macro_weight); both signals preserve [0, 1] scale
            w_macro = float(getattr(self, "macro_weight", 0.35))
            w_macro = min(max(w_macro, 0.0), 1.0)
            p_macro_clip = np.clip(p_macro, 1e-6, 1.0 - 1e-6)
            p_micro_clip = np.clip(p_micro, 1e-6, 1.0 - 1e-6)
            # Log-odds pooling: sigmoid(w * logit(p_macro) + (1 - w) * logit(p_micro))
            logit_macro = np.log(p_macro_clip / (1.0 - p_macro_clip))
            logit_micro = np.log(p_micro_clip / (1.0 - p_micro_clip))
            pooled_logit = w_macro * logit_macro + (1.0 - w_macro) * logit_micro
            probas[:, 1] = 1.0 / (1.0 + np.exp(-pooled_logit))
            probas[:, 0] = 1.0 - probas[:, 1]
  ```
  - **Mathematical Proof:** `∂P/∂p_macro > 0` and `∂P/∂p_micro > 0` everywhere on `(0, 1)^2`; zero discontinuity; `p_macro=0.56, p_micro=0.70` yields `0.654 > 0.646` (when `p_macro=0.54, p_micro=0.70`).

---

### Task W2-02 (`BUG-W1`, `BUG-W2`): Default `fold_strategy="forward"`, `CPCV_VAULT_DAYS=120`, & Safe Embargo Day-Count
- **File:** [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L1606-L1720) & [L1957-L1973](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L1957-L1973)
- **Exact Edits:**
  1. **Change default signature (`L1606-1608`):**
     ```python
     def run_infinite_loop(self, loops: int = 1, time_budget_seconds: float = 0, enable_post_promote: bool = True,
                           cpcv_folds: int = None, max_trials_per_fold: int = None, swarm_top_k: int = None,
                           fold_strategy: str = "forward"):
     ```
  2. **Raise default vault window (`L1701`):**
     ```python
     _vault_days = int(os.environ.get("CPCV_VAULT_DAYS", "120"))
     _purge_days = int(os.environ.get("CPCV_PURGE_DAYS", "5"))
     ```
  3. **Fix Embargo filter (`L1960-1973`)** — NEVER wipe past blocks if `fold_strategy == "cpcv"`, and check minimum **unique calendar days** (`>= 20`), NOT row count (`30 rows = 0.3 days`!):
     ```python
            # S53-3 + BUG-W1 FIX: Apply directional embargo ONLY for chronological forward folds;
            # CPCV splitter already purges boundaries symmetrically around every validation block.
            EMBARGO_DAYS = int(os.environ.get("EMBARGO_DAYS", "30"))
            MIN_VAL_DAYS = int(os.environ.get("MIN_VAL_DAYS", "20"))
            if fold_strategy == "forward" and hasattr(fold, 'train_end') and fold.train_end and 'date' in df_val.columns:
                try:
                    t_end_dt = pd.to_datetime(fold.train_end)
                    embargo_cutoff = t_end_dt + pd.Timedelta(days=EMBARGO_DAYS)
                    val_dates_dt = pd.to_datetime(df_val['date'])
                    df_val_clean = df_val[val_dates_dt >= embargo_cutoff].copy()
                    n_clean_days = int(df_val_clean['date'].nunique()) if not df_val_clean.empty else 0
                    if n_clean_days >= MIN_VAL_DAYS:
                        df_val = df_val_clean
                        logger.info(f"  [Embargo] Applied {EMBARGO_DAYS}d gap. Val remaining: {n_clean_days} days ({len(df_val)} rows).")
                    else:
                        logger.warning(f"  [Embargo] Skipping extra embargo (only {n_clean_days}d < {MIN_VAL_DAYS}d left; causal_wfo gap already applied).")
                except Exception as e_emb:
                    logger.debug(f"  [Embargo] Skipped due to: {e_emb}")
     ```
  4. **Define `vault_cutoff` explicitly (`BUG-W4` Fix, right after `folds` built at `L1719`):**
     ```python
        # BUG-W4 FIX: Define vault_cutoff consistently for Diversity Gate Active Pool (tránh NameError L1936)
        _all_unique_dates = sorted(df_full["date"].astype(str).unique())
        vault_cutoff = _all_unique_dates[-_vault_days] if len(_all_unique_dates) > _vault_days else _all_unique_dates[0]
        logger.info(f"[{fold_strategy.upper()}] Vault cutoff locked at {vault_cutoff} (last {_vault_days} days reserved)")
     ```

---

### Task W2-03 (`BUG-4`): Harden `loops == 0` Extract-Only Mode Against Losing Model Promotion
- **File:** [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L1724-L1926)
- **Root Cause:** `oos_pnl` is initialized from inner-CV `best.user_attrs["net_pnl"]` (`+3840`), NOT recomputed from `oos_log_real` (`-801`), skips Two-Tier Gate & DSR, and saves directly to `models_champion/`.
- **Exact Edits (`L1904-1926`):**
  ```python
                    # BUG-4 FIX: Recompute REAL OOS PnL, WR, Sharpe, and DSR from oos_log_real (KHÔNG dùng net_pnl inner-CV!)
                    real_oos_pnl = float(sum(float(r.get("pnl", 0.0)) for r in oos_log_real if r.get("allocated")))
                    real_trades = sum(1 for r in oos_log_real if r.get("allocated"))
                    real_hits = sum(1 for r in oos_log_real if r.get("allocated") and r.get("hit"))
                    logger.info(
                        f"[Extract-Only] Real OOS Backtest: trades={real_trades}, hits={real_hits}, "
                        f"real_oos_pnl={real_oos_pnl:,.1f} kVND (inner_cv_pnl={oos_pnl:,.1f})"
                    )
                    oos_pnl = real_oos_pnl  # Always overwrite with verified OOS PnL
                except Exception as e_oos:
                    logger.error(f"[Extract-Only] OOS backtest failed -> aborting promotion (fail-closed): {e_oos}")
                    return

                min_pnl = self.get_min_pnl_to_promote()
                if real_trades < 20 or oos_pnl <= min_pnl:
                    logger.warning(
                        f"[Extract-Only] REJECTED: real_oos_pnl={oos_pnl:.1f} <= {min_pnl} or trades={real_trades} < 20."
                    )
                    return

                # Enforce DSR Survival Gate on Extract-Only just like full WFO
                daily_pnl_series = pd.DataFrame([r for r in oos_log_real if r.get("allocated")]).groupby("date")["pnl"].sum()
                n_obs = max(len(daily_pnl_series), 1)
                std_d = float(daily_pnl_series.std(ddof=1)) if n_obs > 1 else 0.0
                sharpe_oos = float(daily_pnl_series.mean() / std_d * np.sqrt(252)) if std_d > 1e-9 else 0.0
                dsr_pass, dsr_val = _survival_gate(
                    {"sharpe": sharpe_oos, "skew": float(daily_pnl_series.skew()) if n_obs > 2 else 0.0,
                     "kurtosis": float(daily_pnl_series.kurtosis() + 3.0) if n_obs > 3 else 3.0, "n_obs": n_obs},
                    n_trials_this_session=max(len(all_trials), 15),
                    best_existing_dsr=best_existing_dsr,
                    min_dsr=float(evolution_cfg.get("survival_gate", {}).get("min_dsr", 0.95)),
                    min_improvement_dsr=float(evolution_cfg.get("survival_gate", {}).get("min_improvement_dsr", 0.02)),
                )
                if not dsr_pass:
                    logger.warning(f"[Extract-Only] REJECTED by DSR Gate: dsr={dsr_val:.4f}, sharpe={sharpe_oos:.2f}")
                    return
  ```
  - Also route saving through staging / verified post-promote flow (integrated cleanly with Wave 3 `BUG-P2`).

---

### Task W2-04 (`BUG-5`): Upgrade `ComboMetaTrainer` to v2 Staging Bundle + Two-Tier Gate
- **File:** [trainer_combo_meta.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_combo_meta.py#L165-L215)
- **Root Cause:** Saves directly to `models_champion/` without `_preprocessing.json`, `_encode_maps.json`, `p_abs_oos_p10`, `metrics_unit`, `is_pair_bet_mode`, or staging review → 100% blocked by `validate_live_preprocessing()`.
- **Exact Edits (`L165-215`):**
  1. Write candidate to **`models_staging/`** (NEVER directly to `models_champion/` — let `PromotionService` promote after Reality Gap Audit).
  2. Emit complete v2 bundle:
     - `{candidate_id}.json` (XGBoost Booster)
     - `{candidate_id}_encode_maps.json` (`{"pair_features": features, "version": 2}`)
     - `{candidate_id}_preprocessing.json` (`version: 2`, `candidate_id`, `feature_columns: features`, `sha256: {"model": ..., "encode_maps": ...}` — note: update `preprocessing_bundle.py:50` so `ComboMeta` pair-level models with `"architecture": "ComboMeta"` do not falsely require single-number `_pca_encoder.pkl`!).
     - `{candidate_id}_threshold.json` containing:
       - `"architecture": "ComboMeta"`, `"is_pair_bet_mode": True`, `"settlement_version": "ONCE_PER_DAY"`, `"metrics_unit": "vnd"`
       - `"p_abs_oos_p10": float(np.percentile(winning_or_selected_probas, 10))`
       - `"n_combos_target": int(best_top_k)`, `"oos_pnl": float(holdout_pnl * 1000.0)`, `"trades": len(best_trades)`, `"win_rate": float(best_win_rate)`
     - Enforce minimum holdout gate (`len(best_trades) >= 30 and holdout_pnl > 0 and val_auc > 0.51`).

---

### Task W2-05 (`BUG-6`, `BUG-W3`, `BUG-W4`): Unify `ONCE_PER_DAY`, Drop `year`, Fix XGBoost 3.x Warnings & DSR Ceiling Trap
1. **Drop `year` temporal leak (`BUG-6`):**
   - File: [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L412-L419)
   - Add `'year'`, `'draw_year'`, `'calendar_year'` into `meta_cols` in `get_features()`.
   - File: [feature_engineer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py#L1901-L1930)
   - Add `"year"` to `exclude_cols` so `year` never enters live or training matrices.
2. **Replace all 4 legacy multi-hit `min(sub)` combo calculations (`BUG-6`):**
   - File: `src/strategy/trainers/base_stream_trainer.py` at **`L1863`**, **`L2280`**, **`L2482`**, **`L2543`**.
   - Replace `sum(min(sub) for sub in itertools.combinations(valid_hits, n_c))` with:
     ```python
     # ONCE_PER_DAY binary settlement: max 1 win per unique combination per day (Chuẩn 1 lần/ngày)
     math.comb(len(valid_hits), n_c) if len(valid_hits) >= n_c else 0
     ```
     *(Mathematically identical to `sum(1 for sub in combinations(valid_hits, n_c))` since `valid_hits` already filters `[h for h in hits if h > 0]`, and $O(1)$ faster!)*
3. **Eliminate 18,000+ XGBoost 3.x `feature_weights` Deprecation Warnings (`BUG-W3`):**
   - File: `src/strategy/trainers/base_stream_trainer.py` at **`L721-728`** and **`L995`**.
   - Root cause: XGBoost 3.x deprecated passing `feature_weights` in `XGBClassifier.fit(...)` kwargs when `feature_weights` can be set directly on `DMatrix` or ignored cleanly when `xgb.__version__ >= "3.0"`.
   - Fix: In XGBoost `>= 3.0`, pass `feature_weights` via `xgb.QuantileDMatrix` / `xgb.DMatrix(..., feature_weights=fw)` OR configure `model.set_params(...)` / guard with version check + `warnings.filterwarnings("ignore", category=UserWarning, module="xgboost")` ONLY if using compatible API; best practice: pass `feature_weights` through `xgb.XGBClassifier` constructor (`feature_weights` isn't a constructor arg in 3.x, it lives on `DMatrix`) — so when `fw` is uniform (`np.all(fw == 1.0)`), omit it completely; when non-uniform, suppress duplicate warning or use `xgb.train(params, xgb.DMatrix(X, y, feature_weights=fw))` or set `model._Booster` safely! Specifically for `XGBClassifier.fit`, check `inspect.signature(model.fit)` and pass `feature_weights` ONLY if non-uniform AND log once per process (not 18,000 times inside Optuna trial loops!).
4. **Fix `_survival_gate` Mathematical Ceiling Trap (`BUG-W4`):**
   - File: [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L280-L310) & [evolution_engine.yaml](file:///e:/GrowMindset/Dinh%20so/config/evolution_engine.yaml#L14-L16)
   - Root Cause: `DSR ∈ [0.0, 1.0]`. Once `best_existing_dsr >= 0.98`, `dsr < best_existing_dsr + 0.02` is mathematically **IMPOSSIBLE** (`> 1.0`)!
   - Exact Replacement (`L305-309`):
     ```python
     # BUG-W4 FIX: Cap required DSR at 0.995; when saturated (>= 0.98), allow challenger with superior Sharpe
     DSR_SATURATION_CAP = 0.98
     if best_existing_dsr is not None and best_existing_dsr > 0:
         if best_existing_dsr >= DSR_SATURATION_CAP:
             # Both incumbent and challenger are statistically saturated -> require dsr >= min_dsr and better Sharpe if provided
             best_existing_sharpe = candidate_metrics.get("best_existing_sharpe")
             if best_existing_sharpe is not None and sharpe <= float(best_existing_sharpe):
                 return False, dsr
         else:
             required_dsr = min(0.995, best_existing_dsr + min_improvement_dsr)
             if dsr < required_dsr:
                 return False, dsr
     ```
5. **Purge 3 Float-Overflow Legacy Optuna DBs (`BUG-W4`):**
   - Provide safe maintenance script `src/scripts/cleanup_overflow_optuna_dbs.py` (with `--dry-run` / `--apply`) that scans `models/optuna_*.db`, detects any trial with `abs(value) > 1e12` or `inf`/`nan`, archives those corrupted DBs to `.abi_cache/tmp/archived_overflow_dbs/` so TPE samplers start clean without `1.8e+186` float distortion.

---

### Task W2-06 (`BUG-13` — ABI Council Addition): Fix `ComboScoreExporter` Variance Collapse (`scores_history.parquet`)
- **File:** [combo_score_exporter.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/combo_score_exporter.py#L20-L165)
- **Root Causes Uncovered by Council:**
  1. `L22`: Globs only `*_win_*.json` and `*_win_*.pkl`, completely missing `.joblib` and `.ubj` v2 `HierarchicalWrapper` champions!
  2. `L25-28`: `exclude_exts` is missing `"_preprocessing.json"` and `"_activation.json"` — so `.json` glob matches `{id}_preprocessing.json` and crashes `xgb.Booster.load_model()`!
  3. `L34-52`: Picks highest filename `_win_{pnl}` bypassing `ModelRegistry` quarantine and audit gate!
  4. `L124-159`: Never loads `{base_model_no_ext}_pca_encoder.pkl` or `_regime_scaler.pkl`, leaving `pca_dim_0..4 = 0.0` and causing `score_m1_match2` (`std=0.0031`) and `score_m2_match2` (`std=0.0025`) in `cache/combo_scores/scores_history.parquet` to collapse to flat ~`0.50` noise!
- **Exact Edits:**
  1. Replace `_find_base_models()` (`L20-52`) with `ModelRegistry().get_best_model_path(module, stream)` across `("m1", "m2", "m3", "m4") × ("match2", "top2")`, supporting `.joblib`, `.json`, `.ubj`, `.pkl` and explicitly excluding `_preprocessing.json` and `_activation.json`.
  2. In `export_historical_scores()` (`L124-160`): before predicting with each L1 model, load its exact sibling `{base_model_no_ext}_pca_encoder.pkl` and `{base_model_no_ext}_regime_scaler.pkl` (if present) and transform `X_model_infer` so `pca_dim_0..4` are populated identically to training & live inference.
  3. Add **Score Variance Sanity Check**: log `std = float(np.std(preds))`; if `std < 0.005`, emit `logger.warning(f"[COMBO-SCORE-COLLAPSE] {col_name} std={std:.6f} < 0.005 — check L1 PCA/features")`.

---

## 3. TDD Unit Tests & Verification Commands

Create `tests/test_ml_recovery_wave2_train_wfo.py` covering:
1. `test_hierarchical_wrapper_strictly_monotonic_across_055_boundary` (verifies `p(0.56, 0.70) > p(0.54, 0.70)` and monotonic grid across `(0.1..0.9)^2`).
2. `test_default_fold_strategy_is_forward_and_vault_120_days`.
3. `test_embargo_counts_unique_days_and_skips_cpcv_wipeout`.
4. `test_extract_only_rejects_losing_oos_even_when_inner_cv_positive`.
5. `test_get_features_excludes_year_and_combo_uses_once_per_day`.
6. `test_survival_gate_allows_challenger_when_incumbent_dsr_saturated_at_099`.
7. `test_combo_meta_writes_to_staging_with_v2_preprocessing_manifest`.

```powershell
# Run Wave 2 Unit Tests
.venv\Scripts\python.exe -m pytest tests/test_ml_recovery_wave2_train_wfo.py -v

# Check & archive float-overflow Optuna DBs (dry-run first)
.venv\Scripts\python.exe -m src.scripts.cleanup_overflow_optuna_dbs --dry-run

# Verify zero occurrences of old multi-hit min(sub) in base_stream_trainer.py
.venv\Scripts\python.exe -c "txt=open('src/strategy/trainers/base_stream_trainer.py',encoding='utf-8').read(); assert 'min(sub)' not in txt, 'Still has min(sub)!'; print('OK: ONCE_PER_DAY unified')"
```

---

## 4. Definition of Done (Wave 2 Exit Criteria)
- [ ] All 7 unit tests in `tests/test_ml_recovery_wave2_train_wfo.py` PASS.
- [ ] Zero `min(sub)` multi-hit combo leftovers in `base_stream_trainer.py`.
- [ ] Zero `year` column in `BaseStreamTrainer.get_features()`.
- [ ] Smoke forward WFO run produces zero `NameError` on `vault_cutoff` and `< 5` XGBoost warnings.
- [ ] Update Wave 2 statuses in [ml-e2e-recovery-tasks.md](file:///e:/GrowMindset/Dinh%20so/docs/plans/ml-e2e-recovery-tasks.md) before proceeding to [Wave 3](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave3-cloud-promote.md).
