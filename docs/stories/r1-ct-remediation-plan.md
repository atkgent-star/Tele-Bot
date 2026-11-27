# R1-CT Remediation Plan — Code-vs-Docs Parity, Unhardcoded Fitness & Hierarchical Inner CV

> **Metadata (DocKit Standard)**
> - **Document ID:** `r1-ct-remediation-plan`
> - **Sprint ID:** `ml-forensic-remediation-v2` (Release `R1b` — Pre-Cloud-Train-2 Gate)
> - **Target Objective (Mục tiêu cốt lõi):** Khắc phục triệt để 9 sai lệch Code-vs-Docs (`A1.1–A1.5`, `A2.1–A2.4`) và 4 khiếm khuyết tài liệu (`B1–B4`) phát hiện sau đợt Cloud Train 4h `R1-CT`, tuân thủ tuyệt đối nguyên tắc **ZERO hardcode số lượng vị thế chọn (`thr_pct`)** và triển khai **Phương án 2 (Hierarchical Parity giữa Inner CV ↔ Outer Gate ↔ Final Retrain)** có kiểm chứng bằng unit test & `/qa-pro` v4.0.
> - **Created At:** `2026-11-21`
> - **Status:** `READY_FOR_APPROVAL` (Superpowers Hard-Gate: CHƯA chỉnh sửa bất kỳ file nào trong `src/`, `config/`, hoặc runtime state cho đến khi User duyệt kế hoạch này).
> - **Related Documents (Internal Links):**
>   - Master Plan: [ml-forensic-remediation-v2-plan.md](./ml-forensic-remediation-v2-plan.md) (Section 1.4 Addendum v2.2)
>   - Master Task Tracker: [ml-forensic-remediation-v2-tasks.md](../plans/ml-forensic-remediation-v2-tasks.md)
>   - Requirement Contract: [requirement-contract-ml-forensic-remediation-v2.json](../planning/requirement-contract-ml-forensic-remediation-v2.json)
>   - Forensic Analysis: [r1-ct-cloud-train-forensic-analysis-20261121.md](../analysis/features/r1-ct-cloud-train-forensic-analysis-20261121.md)

---

## 1. Architectural Decisions & Non-Negotiable Principles (Nguyên Tắc Bất Biến)

### 1.1 Technical Decisions (English — For AI Agent)
1. **Zero Hardcode on Pick Count (`B1`):** `thr_pct` search space remains completely open (`[0, 99]` for single-number streams) so ML/Optuna freely learns the optimal daily pick count purely from risk-adjusted trading edge. Eliminate reward hacking by fixing `_evaluate_gene_on_daily_results()` (`day_net_pnl > 0` losing-streak definition + scale-invariant ROI/Sharpe/Kelly fitness).
2. **Option 2 — Full Hierarchical Parity (`B3`):** Retain `HierarchicalStreamTrainer` (Stage-1 Macro `00..49` vs `50..99` + Stage-2 Micro models + monotonic log-odds pooling) for `match2`, AND upgrade `_inner_cv()` so Optuna evaluates the **exact same `HierarchicalWrapper` architecture** inside every inner fold, returning `val_micro_pr_auc` and applying anti-overfit tree regularization (`max_depth ∈ [2, 3]`, `min_child_weight ∈ [10, 50]`). For `top2`, remove the meaningless `num % 3` bucket split (single-stage classifier) without hardcoding `thr_pct`.
3. **Strict Tier-2 Vault Hard-Gate (`B2`):** Remove the Soft-Gate `-1.5 * sigma` bypass and `× 1.5` streak relaxation in `base_stream_trainer.py`. Enforce `pnl_vault >= 0`, `max_dd_vault <= limit_dd * 0.80`, `max_l_streak_vault <= max(5, int(limit_l_streak * 0.80))`, honest DSR (`actual_n_trials`), and respect `--loops`.
4. **Single-Source Dynamic `vault_cutoff` (`B4`):** In `fold_strategy="forward"`, share the exact same `vault_cutoff = unique_dates[-_vault_days]` across WFO splitting, Diversity Gate, and Final Retrain; rotate `src/data/partition_manifest.json` to current draw date for legacy/CPCV consistency.
5. **MLOps Integrity & Cloud Payload Guard (`A2.1–A2.4`):**
   - Never run `post_promote_hook` inside Kaggle containers (`DISABLE_POST_PROMOTE_HOOK=1`).
   - Ingest ONLY newly generated candidates listed in `latest_champion_marker.json` or `job_staging_dir` (never re-stage legacy champions).
   - Keep Cloud Payload Guard untouched (`< 500 MB`, `< 50 MB/file`, 0 `.jsonl`/`.db`).
   - Route `daily_champion_auditor.py` exclusively through v2 `RealityGapEvaluator` and enforce `AMD-04` (`audit > holdout`) natively inside `report_mlops_v2_top10.py`.

### 1.2 Tóm Tắt Nghiệp Vụ & Gói Thực Thi (Vietnamese — For Developers)

| Gói | Nhóm Tasks | Mục Tiêu Chính | Tác Động | Cổng Kiểm Định |
| :---: | :--- | :--- | :--- | :--- |
| **Gói 1** | `R1-OPS-01`, `R1-OPS-02`, `R1-OPS-03` | Chấm dứt vòng lặp `ARTIFACT_RETRY` (95 MB), khôi phục 3 champion (`572_0205`, `207_0421`, `215_0120`) bị cron `18:44` phá hỏng `_audit.json` v2 & quarantine nhầm, khóa đồng bộ `audit > holdout`. | P0 — Khôi phục Live & dọn đĩa ngay | `post_train_audit --all-active` `9/9 PASS` + unit test `test_r1_ops_*` |
| **Gói 2** | `R1-ML-01`, `R1-ML-02` (`F2-02*`), `R1-ML-03`, `R1-ML-04` | Sửa toán học hàm `fitness` (0% hardcode `thr_pct`), triển khai **Phương án 2 (Hierarchical Inner CV Parity)** + regularization + 3 dead hooks, khóa Vault Hard-Gate `>= 0`, DSR `actual_n_trials`, tôn trọng `--loops`, đồng bộ `vault_cutoff`. | P0 — Mở khóa Cloud Train đợt 2 sạch & trung thực | Unit test `test_r1_ml_*` + local 1-loop smoke train + `/qa-pro` |

---

## 2. Mathematical Specification: Unhardcoded `_evaluate_gene_on_daily_results()` (`R1-ML-01`)

### 2.1 Root Cause Eliminated
Previously in `src/strategy/trainers/base_stream_trainer.py:1179,1186-1222`:
- `current_streak = 0 if day_hits > 0 else current_streak + 1` rewarded buying 97/100 numbers (`day_hits > 0` every day despite losing `-755k/day`) with eternal `streak = 0`.
- `fold_pnl = (bankroll - INITIAL_BANKROLL) - (last_dd * dd_penalty_mult * INITIAL_BANKROLL)` scaled linearly with `kelly_fraction`, allowing negative-edge genes to hack fitness by setting `kelly_fraction = 0.001` (`-90.22`), beating positive-edge trials (`+20.98`) that triggered a `-10,000 * (1 - survival_ratio)` streak cliff on 1 of 3 inner folds (`-221.00`).

### 2.2 New Scale-Invariant Formula (Zero Pick-Count Hardcoding)
For each active trading day `d` (`day_bets > 0`):
1. **True Daily Net PnL & Financial Losing Streak:**
   - Single-number streams (`match2`, `top2`, `top3`, `match3`):
     - `day_stake = bankroll * kelly_fraction` (with `bet_per_num = day_stake / day_bets`)
     - `day_net_pnl = bet_per_num * day_hits * (win_payout / cost) - day_stake`
   - Combo streams (`combo2`, `combo3`, `ONCE_PER_DAY` binary settlement):
     - `day_stake = bankroll * kelly_fraction` (when `day_bets >= n_combo`, else `0.0`)
     - `day_net_pnl = bet_per_combo * winning_combos * (win_payout / cost) - day_stake`
   - **Losing-day streak update (both modes):**
     ```python
     bankroll += day_net_pnl
     current_streak = 0 if day_net_pnl > 0 else current_streak + 1
     if day_stake > 0:
         daily_rois.append(day_net_pnl / day_stake)
     ```
2. **Scale-Invariant Edge Metrics (100% independent of `kelly_fraction` and pick count `N`):**
   - `total_roi = raw_pnl / total_flat_cost` (for active bets)
   - `t_stat_roi = (mean(daily_rois) / (std(daily_rois, ddof=1) + 1e-6)) * sqrt(len(daily_rois))` (capped to `[-25.0, +25.0]` for numerical stability; `0.0` if `< 2` active days).
3. **Unified `fitness` Score (Continuous, Same-Scale, Anti-Reward-Hacking):**
   - **No trades (`total_bets == 0`):** `fitness = -200.0` (blocks zero-bet evasion).
   - **Breached risk limit (`last_dd > max_dd_limit or current_streak > max_l_streak_limit`):**
     ```python
     fitness = -100.0 * (1.0 - survival_ratio) + min(0.0, 10.0 * t_stat_roi) - 5.0
     ```
     - Always `<= -5.0` (strictly negative), monotonically rewards longer survival AND higher edge, and stays on the exact same `[-200, +200]` scale as surviving trials (no `-10,000` cliff distorting 3-fold means).
   - **Survived entire fold & `kelly_pnl > 0`:**
     ```python
     kelly_return_pct = (bankroll - INITIAL_BANKROLL) / INITIAL_BANKROLL
     fitness = 100.0 * (kelly_return_pct - dd_penalty_mult * max_dd_seen) + 10.0 * max(0.0, t_stat_roi)
     ```
     - Penalizes full `max_dd_seen` (not only final-day `last_dd`), rewards true Kelly compounded growth + statistically consistent positive ROI across ANY pick count (`1..99`).
   - **Survived entire fold & `kelly_pnl <= 0`:**
     ```python
     fitness = min(-1e-6, 10.0 * t_stat_roi + 100.0 * min(total_roi, 0.0) - 50.0 * max_dd_seen)
     ```
     - Strictly negative, invariant to `kelly_fraction -> 0.001`: a 97-number loser (`WR=27.04%`, `total_roi=-5.95%`, `t_stat=-6.7`) scores `~ -73.4` (and also breaks streak!), whereas a near-breakeven selective gene (`WR=28.5%`, `total_roi=-0.87%`, `t_stat=-0.15`) scores `~ -3.4`, smoothly guiding Optuna TPE toward true positive edge without ever hardcoding `thr_pct`.

---

## 3. Code-Ready Task Specifications (7 Atomic Tasks)

### GÓI 1 — MLOps Recovery & Pipeline Parity (P0)

#### Task `R1-OPS-01` (`AC-FOR-033`): Eliminate Kaggle `post_promote_hook` Mutation & `hub_client` Staging Collision
- **Linked Findings:** `A2.1`, `A2.4`
- **Target Files:**
  1. `src/strategy/trainers/base_stream_trainer.py:1999, 2810`
  2. `src/mlops/hub_client.py:780-834`
  3. `cloud_train_pipeline.ipynb` (Cell 3, Cell 5) & CGH `E:\GrowMindset\Cloud GPU Hub\registry\templates\xgboost_optuna_wfo_v1.ipynb`
  4. Runtime cleanup: `cloud_job_state.json`, `models_staging/`, duplicate ZIPs in `models/cloud_artifacts/job_20261121_*`
- **Code-Ready Spec:**
  1. In `base_stream_trainer.py` (`L1999` & `L2810`): check `enable_post_promote and os.environ.get("DISABLE_POST_PROMOTE_HOOK", "0") != "1"` before spawning `run_post_promote_hook`.
  2. In `cloud_train_pipeline.ipynb` & CGH template:
     - Cell 3: set `os.environ["DISABLE_POST_PROMOTE_HOOK"] = "1"` BEFORE training starts.
     - Cell 5: import `SCHEMA_VERSION` from `src.data.feature_cache` (fallback `"v2.6_causal"`) instead of hardcoded `"v2.5_wfo"`.
  3. In `src/mlops/hub_client.py:787-834`:
     - Read `latest_champion_marker.json` inside `artifact_extract_dir` (if present).
     - Extract allowed newly-created candidate stems from `marker.get("champion_files", [])` (stripping directory and `_threshold.json`) PLUS any prefixes produced inside `job_staging_dir` (`CandidateHarvester`).
     - If `marker.get("status") == "NO_CANDIDATE"` and `not job_staging_prefixes`: skip staging completely, mark job cleanly processed as `COMPLETED_NO_CHAMP`, return `""` (zero collision, zero retry loop!).
     - When `marker` exists with `champion_files`, filter `collect_candidate_prefixes(artifact_extract_dir)` to ONLY keys in `allowed_new_bases` so legacy input champions in `models_champion/` are NEVER copied to `models_staging/`.
     - **Cloud Payload Guard invariant:** DO NOT touch `_package_dataset()` filters (`ALLOWED_EXTENSIONS`, `FORBIDDEN_EXTENSIONS`, `50 MB` cap, `< 500 MB` staging).
  4. Runtime recovery: remove failed candidate `MB_m1_match2_win_3161_45200f0142fc*` and copied legacy files from `models_staging/`, deduplicate repeated `artifact_*.zip`/`unpacked_*` downloads under `models/cloud_artifacts/job_20261121_*`, mark R1-CT shards terminal (`COMPLETED_NO_CHAMP`) in `cloud_job_state.json`.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_r1_ops_01" -v
  ```

---

#### Task `R1-OPS-02` (`AC-FOR-034`): Upgrade `daily_champion_auditor.py` to v2 `RealityGapEvaluator` & Restore Active/Shadow Champions
- **Linked Findings:** `A2.2`
- **Target Files:**
  1. `src/pipeline/daily_champion_auditor.py:66-100, 146-265`
  2. Runtime recovery: `config/trade_champions.json` (remove false `18:45/18:46` `daily_audit_fail` quarantine entries for `572_0205` and `215_0120`)
- **Code-Ready Spec:**
  1. Replace legacy subprocess `audit_champion_gene --model <name> --save` in `run_audit_for_model(model_name)` with v2 `RealityGapEvaluator(staging_dir=str(CHAMPION_DIR)).evaluate_candidate(str(thr_path), days=90)` (guarantees `audit_version="v2"`, `settlement_version=settlement_version_for_stream(...)`, `bundle_hash`, `strict_oos_start`, `in_sample_overlap_days=0`, `sandbox_simulated`).
  2. Update `process_champion(model_name)` to read `sandbox_simulated` (not legacy `audited` / `recorded` diff).
  3. Add Shadow & Positive-OOS Quarantine Guard in `process_champion()` / `_quarantine_model()`:
     - NEVER auto-quarantine models listed in `config/trade_champions.json#shadow_models`.
     - NEVER overwrite a v2 `_audit.json` with a legacy schema lacking `audit_version == "v2"`.
     - Only trigger auto-quarantine on genuine v2 `status == "FAIL"` with non-positive `sandbox_simulated.pnl <= 0` or blocking integrity/corrupt-artifact error.
  4. Restore `572_0205` (LIVE) and `215_0120` (SHADOW) in `config/trade_champions.json`, re-run `audit_champion_gene --all-active`.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_r1_ops_02" -v
  ```

---

#### Task `R1-OPS-03` (`AC-FOR-035`): Enforce `AMD-04` (`audit > holdout`) Natively in `report_mlops_v2_top10.py`
- **Linked Findings:** `A2.3`
- **Target Files:**
  1. `src/scripts/report_mlops_v2_top10.py:838-860, 935-1055`
- **Code-Ready Spec:**
  1. In `build_leaderboard()` (`report_mlops_v2_top10.py`), after building `stats["audit"] = read_audit_check(path)`:
     - Whenever `audit_path` exists and has `audit_version == "v2"` and `sandbox_simulated.pnl is not None`, **override** `stats["net_pnl"]`, `stats["sandbox_pnl"]`, `stats["audited_pnl"]`, `stats["win_rate"]`, `stats["max_drawdown_vnd"]`, `stats["total_trades"]`, `stats["audit_status"]`, `stats["production_safe"]`, `stats["settlement_version"]`, `stats["strict_oos_start"]`, and `stats["in_sample_overlap_days"]` directly from the v2 `_audit.json` (identical to `audit_champion_gene.py:1102-1132`).
     - Ensure standalone execution `python -m src.scripts.report_mlops_v2_top10` (triggered by cron `18:44`) ALWAYS produces `cache/holdout_results.json` 100% consistent with `models_champion/*_audit.json`.
  2. Re-run `python -m src.scripts.report_mlops_v2_top10` followed by `python -m src.scripts.post_train_audit --all-active` → confirm **`9/9 PASS`**.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_r1_ops_03" -v ; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } ; & .\.venv\Scripts\python.exe -m src.scripts.post_train_audit --all-active
  ```

---

### GÓI 2 — ML Training Core, Unhardcoded Fitness & Option 2 Hierarchical Parity (P0/P1)

#### Task `R1-ML-01` (`AC-FOR-036`): Fix `_evaluate_gene_on_daily_results()` Financial Streak & Scale-Invariant Fitness (Zero Hardcode)
- **Linked Findings:** `B1`
- **Target Files:**
  1. `src/strategy/trainers/base_stream_trainer.py:1103-1254`
- **Code-Ready Spec:**
  1. Implement the exact Section 2.2 formula in `_evaluate_gene_on_daily_results()`:
     - Losing-day streak increments iff `day_net_pnl <= 0` on active bet days (`day_bets > 0`, and for combo `day_bets >= n_combo`), resets to `0` iff `day_net_pnl > 0`.
     - Track `daily_rois`, `total_roi`, `t_stat_roi`, `max_dd_seen`, `losing_days`, `avg_bets_per_day`.
     - Compute `fitness` using the continuous scale-invariant equations (Section 2.2) so:
       - `thr_pct ∈ [0, 99]` stays **100% unhardcoded**.
       - A positive-edge selective strategy STRICTLY outscores a 97-number/day negative-edge strategy at any `kelly_fraction ∈ [0.001, 0.08]`.
       - A near-breakeven negative strategy STRICTLY outscores a deeply negative 97-number strategy even at `kelly_fraction = 0.001`.
       - Bankruptcy stays strictly negative (`<= -5.0`) without `-10,000` cliff distortion.
     - Keep `kelly_pnl = bankroll - INITIAL_BANKROLL` and `net_pnl = raw_pnl` untouched for Outer Gate & backward compatibility.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py tests/unit/test_cpcv_base_trainer.py -k "test_r1_ml_01 or test_two_tier_gate" -v
  ```

---

#### Task `R1-ML-02` (`F2-02*` / `AC-FOR-037`): Option 2 — Hierarchical Inner CV Parity, Micro PR-AUC, Regularization & 3 Dead Hooks
- **Linked Findings:** `A1.4`, `B3` (User confirmed **Phương án 2**)
- **Target Files:**
  1. `src/strategy/trainers/hierarchical_trainer.py:18-27, 193-315`
  2. `src/strategy/trainers/base_stream_trainer.py:929-1045, 2021-2038, 2099-2130, 2510-2535, 2823-2860`
- **Code-Ready Spec:**
  1. **Inner CV Hierarchical Parity (`base_stream_trainer.py` + `hierarchical_trainer.py`):**
     - Add overridable hook `_fit_and_predict_inner_fold(self, X_tr, y_tr, X_v, y_v, df_inner_tr, df_inner_val, val_kept_idx, tmp_params, sample_weight_train=None) -> np.ndarray` on `BaseStreamTrainer` (default: builds `self._make_inner_estimator(tmp_params)`, applies module `feature_weights`, fits, returns `predict_proba(X_v)[:, 1]`).
     - Override `_fit_and_predict_inner_fold()` on `HierarchicalStreamTrainer`: when `self.is_hierarchical` is `True`, train isolated `macro_model` + `micro_models` using `tmp_params` + `sample_weight_train` + module `feature_weights` (WITHOUT overwriting `self.model` or mutating `self._df_cache`!), wrap into a local `HierarchicalWrapper(macro_model, micro_models, self.stream_name, original_df=df_inner_val)`, set `set_predict_context(df_inner_val.loc[val_kept_idx, 'number'].astype(int).values)`, and return `wrapper.predict_proba(X_v)[:, 1]`.
  2. **Micro PR-AUC & Remove Dummy `num % 3` on `top2` (`hierarchical_trainer.py`):**
     - Set `self.is_hierarchical = (stream_name == "match2")` so `top2` runs clean single-stage classifier without dummy `num % 3` (and keep `thr_pct` unhardcoded!).
     - In `HierarchicalStreamTrainer.train()`: compute `val_micro_pr_auc` via `average_precision_score` on validation predictions of Micro models (weighted by group size) and return `{"val_micro_pr_auc": val_micro_pr_auc, "val_macro_pr_auc": ..., **macro_results}`.
  3. **Anti-Overfit Tree Regularization (`base_stream_trainer.py:2099-2130, 989-996, 2274-2280, 2764-2770`):**
     - Tighten `max_depth` search space to `trial.suggest_int("max_depth", 2, 3)` (matches empirical depth `2` of live profitable champions `572_0205` & `207_0421` and prevents 64-leaf day-memorization while offsetting Hierarchical Inner CV compute time by ~2×).
     - Add `min_child_weight`: `trial.suggest_int("min_child_weight", 10, 50, step=5)` into Optuna `params`, `_space` (CemeteryAwareSampler), `_inner_cv` `tmp_params`, Outer Gate `overridden_get_hyperparams_fold()`, Final Retrain `overridden_get_hyperparams_final()`, and Extract-Only `overridden_extract_hp()`.
     - **Keep `thr_pct` completely unhardcoded** (`[0, 99]` for non-combo streams).
  4. **Repair 3 Dead Governance Hooks (`base_stream_trainer.py`):**
     - `L2031`: Replace `self.feature_cols` with `self.get_features(_div_sub_df.columns.tolist())` (non-empty when champions exist).
     - `L2518`: Replace `self.target_col` with local variable `target_col`.
     - `L2839`: Look up `val_preds_map` using the canonical key `f"{cand.get('fold_id', 'unknown')}:{json.dumps(gene, sort_keys=True)}"` (matching `L2309`) so MAP-Elites `temporal_corr` computes real correlation.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_r1_ml_02 or test_f2_02" -v
  ```

---

#### Task `R1-ML-03` (`AC-FOR-038`): Strict Tier-2 Vault Hard-Gate (`pnl_vault >= 0`), Honest DSR (`actual_n_trials`), & Respect `--loops`
- **Linked Findings:** `A1.1`, `A1.2`, `A1.5`, `B2`
- **Target Files:**
  1. `src/strategy/trainers/base_stream_trainer.py:2185-2255, 2595-2680`
  2. `tests/unit/test_cpcv_base_trainer.py` (update/augment strict Vault Hard-Gate test while keeping `compute_vault_confidence_bound` utility test passing)
- **Code-Ready Spec:**
  1. **Respect `--loops` (`L2185-2195`):**
     ```python
     _completed_trials = sum(t.state.name == "COMPLETE" for t in study.trials)
     if max_trials_per_fold is not None:
         trials_to_run = max(0, max_trials_per_fold - _completed_trials)
     elif loops > 0:
         trials_to_run = max(0, loops - _completed_trials)
     elif _optuna_timeout_per_fold is not None:
         trials_to_run = _MAX_OPTUNA_TRIALS
     else:
         trials_to_run = max(20, _MAX_OPTUNA_TRIALS - existing_trials)
     ```
     *(Ensures `--loops 80 --budget 14400` runs at most 80 completed trials per fold instead of silently overriding to `1000`!)*
  2. **Honest DSR `n_trials` (`L2205-2254` & `L2598`):**
     - Accumulate `total_session_trials += sum(1 for t in study.trials if t.state.name == "COMPLETE")` across all folds.
     - Attach `"n_trials": total_session_trials` onto every candidate evaluated at `L2598` so `n_trials_search = max(int(cand.get("n_trials", 0)), total_session_trials, _MAX_OPTUNA_TRIALS)` reflects true multiple-testing count (`706`, not `50`).
  3. **Strict Tier-2 Vault Hard-Gate (`L2625-2678`):**
     - Tighten Vault risk caps per Sprint 48 / Section 1.3.4 (`VAULT_STRICTNESS_FACTOR = 0.80`):
       ```python
       vault_limit_dd       = limit_dd * VAULT_STRICTNESS_FACTOR
       vault_limit_l_streak = max(5, int(limit_l_streak * VAULT_STRICTNESS_FACTOR))
       ```
     - Replace Soft-Gate `or (...)` at `L2649-2653` with strict Hard-Gate:
       ```python
       tier2_pass = (
           pnl_vault >= 0.0
           and max_dd_vault <= vault_limit_dd
           and max_l_streak_vault <= vault_limit_l_streak
       )
       ```
     - Keep `vault_cb = compute_vault_confidence_bound(...)` for diagnostic metadata/logging ONLY — NEVER as a pass bypass when `pnl_vault < 0`.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py tests/unit/test_cpcv_base_trainer.py -k "test_r1_ml_03 or TestCPCVBaseTrainer" -v
  ```

---

#### Task `R1-ML-04` (`AC-FOR-039`): Single-Source `vault_cutoff` Alignment & Manifest Rotation
- **Linked Findings:** `A1.3`, `B4`
- **Target Files:**
  1. `src/strategy/trainers/base_stream_trainer.py:2716-2745`
  2. `src/data/partition_manifest.json` (rotate via `MonthlyVaultRotator.shift_manifest_window`)
- **Code-Ready Spec:**
  1. In `base_stream_trainer.py:2716-2741` (Final Retrain):
     - Resolve `_vault_cutoff_str` from the SAME `vault_cutoff` computed at `L1773` when `fold_strategy == "forward"` (only falling back to `get_vault_cutoff_date()` when `fold_strategy == "cpcv"` or `vault_cutoff` is unset).
     - Assert `assert_active_pool_only(_df_final_train["date"].astype(str).tolist(), vault_cutoff_date=_vault_cutoff_str, context="final_retrain")` unambiguously using that single source of truth.
  2. Run `MonthlyVaultRotator().shift_manifest_window(new_end_date=<latest_MB_draw_date>)` so `src/data/partition_manifest.json` shifts from stale `2026-08-15` (`vault_start = 2026-04-18`) to current `2026-11-20` (`vault_start ≈ 2026-07-24`), closing the 3-month split-brain completely.
- **Verification Command:**
  ```powershell
  & .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_r1_ml_04" -v
  ```

---

## 4. Checkpoints & Acceptance Gate (`CP-R1b-PRE-CT2`)

Before dispatching Cloud Train #2 (`m1_match2`, `m3_match2`), ALL checks below MUST be `100% GREEN`:
1. `pytest tests/unit/test_ml_forensic_remediation_v2.py -v` → **100% PASSED** (including new `test_r1_ops_01..03` & `test_r1_ml_01..04`).
2. `pytest tests/unit/test_cpcv_base_trainer.py tests/test_ml_recovery_wave2_train_wfo.py tests/test_ml_recovery_wave3_cloud_promote.py -v` → **100% PASSED**.
3. `python -m src.scripts.post_train_audit --all-active` → **`9/9 PASS`** (`572_0205`, `207_0421`, `215_0120` synced across `_audit.json`, `holdout_results.json`, `trade_champions.json`).
4. Local 1-loop smoke train of `Match2Trainer(module_name="m1")` with `--loops 3 --fold-strategy forward` → exit `0`, confirms Hierarchical Inner CV executes cleanly, zero warnings/crashes, `vault_cutoff` consistent, and `dinhso_core.zip < 500 MB`.
5. `python tools/taxonomy_guard.py --no-heal` → **`[PASS]`**.
6. `/qa-pro` Layer 1–6 verification against updated [requirement-contract-ml-forensic-remediation-v2.json](../planning/requirement-contract-ml-forensic-remediation-v2.json) (`AC-FOR-001..039`).
