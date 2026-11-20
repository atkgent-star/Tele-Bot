---
title: "Wave 4 Code-Ready Spec — Live Inference, B2 Calibration, A_Allocator & Data Freshness"
document_type: "Code-Ready Implementation Spec (Wave 4 of 5)"
sprint_id: "ml-e2e-recovery-v1"
wave: 4
bugs_covered: ["BUG-1", "BUG-2", "BUG-8", "BUG-9", "BUG-10", "BUG-11", "BUG-12"]
contract_acs: ["REC-24", "REC-25", "REC-26", "REC-27", "REC-28", "REC-29", "REC-30"]
depends_on: "docs/stories/ml-recovery-wave3-cloud-promote.md"
master_plan: "docs/stories/ml-e2e-recovery-master-plan.md"
task_tracker: "docs/plans/ml-e2e-recovery-tasks.md"
---

# Wave 4 — Live Inference, Calibration, A_Allocator & Data Freshness (Phục Hồi Suy Luận & Phân Bổ Vốn Thực Chiến)

## 1. Business Objective (Mục Tiêu Nghiệp Vụ — VI)
Đóng toàn bộ **8 lỗ hổng của luồng tạo số hàng ngày (Live Inference & Capital Allocation)** để chấm dứt tình trạng phát lệnh ảo, rò rỉ PCA chéo giữa các model, và phân bổ 800k ₫/ngày dựa trên ROI ảo `+3,557%`:
- Xóa triệt để cơ chế `glob("*_pca_encoder.pkl")` lấy nhầm PCA của model khác (kể cả model đang bị cách ly), đồng thời sửa lỗi `.joblib` không khớp `direct_pca`.
- Chấm dứt **split-brain threshold**: `db_persistence._get_active_champion_threshold()` phải đọc đúng file Champion từ `ModelRegistry.get_best_model_path()` (SSoT) thay vì tự `glob` lôi ngưỡng của model audit-FAIL; chặn file `cache/cio_confidence_thresholds.json` cũ kỹ đè `p_abs` của Champion.
- Khôi phục **độ chính xác xác suất & EV** cho `B2_Calibrator`, `SwarmConsensusMatrix`, `CombinatorialPortfolioEngine`, và `A_Allocator`:
  - Không bao giờ bơm xác suất `Match2` (`~0.52`) sang `Top2` (1:70) hay `Top3` (1:400)! Tách biệt xác suất đã hiệu chuẩn theo từng stream (`stream_probas`).
  - Sửa công thức EV thành `EV = p * unit_payout - unit_cost` và **lọc cứng `ev > 0`** (nếu không có lệnh EV dương → trả về `orders = []`, `NO_TRADE`).
  - Thêm cờ bảo vệ khi thiếu `MB_a_allocator_v2_threshold.json` (fail-closed conservative mode).
- Hợp nhất đường chạy Combo2 (xóa lệch `p_abs * 0.85` vs strict `>= p_abs`, tôn trọng `n_combos_target` thay vì hardcode `head(2)`), sửa `combo_written` động trong `ml_inference_runner.py`, và gỡ hardcode `confidence_score=0.95` trong `portfolio_executor.py`.
- Bảo đảm dữ liệu đầu vào (`table_vltk_signals`, `table_user_vltk_signals`, `cache/regime_stats_12d_MB.parquet`) và `daily_champion_auditor --daily` luôn được làm mới trước suy luận.

---

## 2. Code-Ready Specifications (EN — Exact File Changes)

### Task W4-01 (`BUG-1`): Fix Model-Specific PCA Resolution & Delete Cross-Model PCA Glob
- **File:** [model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L1159-L1204)
- **Root Cause:**
  1. `L1165` only replaces `.json` and `.pkl`, forgetting `.joblib` and `.ubj` → all `.joblib` champions miss their own PCA file!
  2. `L1173-1198` globs `models_champion/*_{module}_{stream}_win_*_pca_encoder.pkl` across ALL champions (including quarantined ones!) and feeds another model's PCA projection into the live model!
- **Exact Replacement (`L1159-1201`):**
  ```python
            # S53-5 + BUG-1 FIX: Strictly resolve THIS model's own PCA encoder via Path.stem (supports .joblib/.json/.ubj/.pkl)
            # NEVER glob across other champions in models_champion/ (Chặn tuyệt đối mượn PCA của model khác)
            from pathlib import Path as _Path
            best_pca_file = None
            if hasattr(model, "champion_path") and model.champion_path:
                _m_path = _Path(model.champion_path)
                direct_pca = _m_path.with_name(f"{_m_path.stem}_pca_encoder.pkl")
                if direct_pca.is_file() and not direct_pca.is_symlink():
                    best_pca_file = str(direct_pca)
                else:
                    # Check if booster actually requires pca_dim_0 -> log loud schema warning
                    _req_feats = getattr(model, "feature_names_in_", None) or (
                        model.get_booster().feature_names if hasattr(model, "get_booster") else []
                    ) or []
                    if any(str(f).startswith("pca_dim_") for f in _req_feats):
                        logger.warning(
                            f"[PCA-GUARD] Model '{_m_path.name}' requires pca_dim_* features but sibling "
                            f"'{direct_pca.name}' is missing! Refusing cross-model PCA glob."
                        )
  ```

---

### Task W4-02 (`BUG-11`, `BUG-11b`): Eliminate Split-Brain Threshold & Stale CIO Override in `db_persistence.py` AND `model_inference.py:resolve_p_abs()`
- **Files:**
  - [db_persistence.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/db_persistence.py#L119-L215)
  - [model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L637-L815) (`resolve_p_abs`)
- **Root Cause:**
  1. `db_persistence._get_active_champion_threshold()` globs `models_champion/*{model_name}*_threshold.json` ignoring quarantine and `is_model_audit_safe()`, picking threshold JSON of an audit-FAIL model (`win_855_0439`) while `ModelRegistry` loaded weights of `win_300_0344`.
  2. **`BUG-11b` (ABI Council Addition):** `model_inference.py:resolve_p_abs()` (`L637-815`) is the actual SSoT called by `run_m1_m2_inference` (`L1373`), `run_combo_meta_inference` (`L2209`), and `db_persistence`. At `L683-695`, Priority 2 unconditionally returns `cache/cio_confidence_thresholds.json` (`2026-10-05`, `p_abs=0.5031`) before checking the champion's own `_threshold.json` (`0.5746`)! And at `L705`, `best_champion_file.replace(".json", "_threshold.json").replace(".pkl", "_threshold.json")` **fails for `.joblib` and `.ubj` models**, falling through to the raw unquarantined glob at `L745-815`!
- **Exact Edits:**
  1. In **both** `db_persistence._get_active_champion_threshold()` and `model_inference.resolve_p_abs()`: resolve the active champion path FIRST via `ModelRegistry().get_best_model_path(module_name, stream_name)` when `best_champion_file` is not provided, and derive `th_path` via `Path(active_model_path).with_name(f"{Path(active_model_path).stem}_threshold.json")` (supporting `.joblib`, `.json`, `.ubj`, `.pkl` without raw directory globbing!).
     ```python
     from pathlib import Path as _Path
     from src.mlops.model_registry import ModelRegistry

     module_name = "m3" if "m3_" in model_name else ("m2" if "m2_" in model_name else ("m4" if "m4_" in model_name else "m1"))
     stream_name = model_name.replace(f"{module_name}_", "")
     reg = ModelRegistry()
     active_model_path = reg.get_best_model_path(module_name, stream_name)
     if not active_model_path:
         logger.warning(f"[THRESHOLD-SSoT] No audit-safe active champion for '{model_name}' -> fail-closed (thr=99, p_abs=1.0)")
         return (99, 1.0, 0.0, None)

     m_path = _Path(active_model_path)
     best_file = str(m_path.with_name(f"{m_path.stem}_threshold.json"))
     if not os.path.exists(best_file):
         logger.warning(f"[THRESHOLD-SSoT] Missing threshold JSON '{best_file}' for active model -> fail-closed")
         return (99, 1.0, 0.0, None)
     ```
  2. **Stale & Provenance CIO Guard inside `model_inference.py:resolve_p_abs()` (`L681-701`):**
     Read the champion's own `champion_p_abs` from `th_path` FIRST. Only allow `cache/cio_confidence_thresholds.json` to override `champion_p_abs` if:
     - `cio_entry.get("champion_id") == m_path.stem` (provenance match — prevents an old champion's CIO threshold from bleeding into a newly promoted champion!), AND
     - `computed_at` is `<= 14` days old, AND
     - `cio_p_abs >= champion_p_abs * 0.95` (CIO Advisor may tighten risk gates or adjust within 5%, NEVER slash an OOS threshold from `0.575` down to `0.503`!).

---

### Task W4-03 (`BUG-9`, `BUG-10` — CRITICAL): Fix B2 Calibration, Per-Stream Tensor Isolation & Positive-EV Portfolio Guard
- **Files:**
  - [b2_calibrator.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/b2_calibrator.py#L79-L145)
  - [model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L1505-L1575)
  - [swarm_consensus_matrix.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_consensus_matrix.py) (`build_tensor`)
  - [combinatorial_portfolio_engine.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/combinatorial_portfolio_engine.py#L100-L355)
  - [a_allocator.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py#L41-L115)
- **Root Cause Chain:**
  1. `B2_Calibrator` uses `w = 1.0` for `match2` & `combo2` (leaving `scale_pos_weight`-inflated logits ~`0.52` untouched when true base rate is `~0.24`).
  2. `model_inference.py:1541` (`run_allocator`) ignores calibrated `proba_dict` and grabs `proba_dict["_raw_probas"]`.
  3. `SwarmConsensusMatrix` blends all streams into a single `tensor[:, 0]` column (dominated by `match2 ~ 0.52`).
  4. `CombinatorialPortfolioEngine.solve_top2()` & `solve_top3()` plug `tensor[num, 0]` (`~0.52`) into 1:70 & 1:400 payouts → **+3,557% & +4,572% hallucinated ROI**, uses biased EV formula `p * payout - (1 - p) * cost`, and NEVER filters `ev <= 0`!
  5. `A_Allocator` runs `_DEFAULT_ALLOCATOR_POLICY` blindly even when `models_champion/MB_a_allocator_v2_threshold.json` does not exist!
- **Exact Edits:**
  1. **`b2_calibrator.py` (`L86-123`):**
     - Apply true Bayesian prior unweighting for `match2` (`scale_pos_weight` default `w = 3.17`, since MB base rate is `~0.24`, odds `(1-0.24)/0.24 ≈ 3.17` — or read exact `scale_pos_weight` from model metadata if available) and `combo2` (`w = 15.0` for pair base rate `~0.06` when single-number/pair weighted).
     - Add explicit `calibrate_full_for_allocator(raw_proba_dict)` method returning full 100-number **calibrated** probabilities per stream (`_calibrated_probas`), separate from threshold-filtered signals!
  2. **`model_inference.py` (`L1507` & `L1541`):**
     - Attach calibrated 100-number distributions as `proba_dict["_calibrated_probas"] = b2.calibrate_full_for_allocator(raw_proba_dict)` (called inside `ml_inference_runner.py` Phase 3.5 right after `b2.calibrate`).
     - In `run_allocator()` (`L1541`): read `source_probas = proba_dict.get("_calibrated_probas")` — NEVER `_raw_probas`! If `_calibrated_probas` is missing or empty → **FAIL-CLOSED (`is_no_trade = True`)**!
  3. **`swarm_consensus_matrix.py` (`build_tensor`):**
     - In addition to `tensor_matrix`, return explicit **`stream_probas: Dict[str, np.ndarray]`** keyed by canonical target (`"top2"`, `"top3"`, `"match2"`, `"match3"`, `"cb2"`, `"cb3"`), computed ONLY by averaging models belonging to that exact target stream! If no active model exists for `"top2"`, set `stream_probas["top2"] = None` (DO NOT copy `match2` probabilities into `top2`!).
  4. **`combinatorial_portfolio_engine.py` (`solve_top2`, `solve_top3`, `solve_match2`, `solve_combo`):**
     - Read ONLY target-matched probabilities:
       - `solve_top2`: read `p_vec = tensor_result.get("stream_probas", {}).get("top2")`; if `p_vec is None` → return empty `TargetAllocationResult(orders=[], metadata={"reason": "NO_CALIBRATED_TOP2_MODEL"})`!
       - `solve_top3`: read `p_vec = tensor_result.get("stream_probas", {}).get("top3")` (or calibrated `top2` * calibrated `center_p` ONLY if a real `top2` model exists); if missing → return empty!
       - `solve_match2`: read `p_vec = tensor_result.get("stream_probas", {}).get("match2")`; if `p_vec is None` → return empty!
       - `solve_combo`: read `p_vec = tensor_result.get("stream_probas", {}).get("cb2")` (or `p_i * p_j` using calibrated `match2` ONLY with pair shrinkage `<= 0.90` and real pair breakeven!).
     - **Fix EV Formula across ALL solvers (`L154`, `L230`, `L311`, combo):**
       ```python
       # Exact mathematical Expected Value (Kỳ vọng toán học chuẩn — không cộng trùng p * cost):
       # Gross return on win is unit_payout (includes stake recovery), net profit is (unit_payout - unit_cost)
       ev = p * unit_payout - unit_cost
       ```
     - **Strict Positive-EV Gate across ALL solvers:**
       ```python
       # Hard Capital Defense: ONLY emit orders with strictly positive EV (ev > 0.0)
       positive_orders = [o for o in orders if o["expected_value"] > 0.0]
       orders = positive_orders  # Empty list [] if 0 positive EV -> NO_TRADE (KHÔNG giữ lệnh EV âm!)
       total_cost = sum(o["cost_vnd"] for o in orders)
       expected_pnl = sum(o["expected_value"] for o in orders)
       expected_roi = (expected_pnl / total_cost * 100.0) if total_cost > 0 else 0.0
       ```
     - Add **Probability Sanity Ceiling Guard**: `top2` calibrated probability `> 0.15` or `top3 > 0.03` or `match2 > 0.65` triggers warning & `NO_TRADE` (prevents raw uncalibrated logit injection forever!).
  5. **`a_allocator.py` (`L41-115` — `BUG-9`):**
     - Track `self.using_default_policy: bool`. When `MB_a_allocator_v2_threshold.json` is missing, enforce **conservative guard**: `max_daily_budget_vnd = min(bankroll * 0.02, 100_000.0)` and require `min_active_audited_streams >= 2` (otherwise emit `NO_TRADE` with clear reason `"MISSING_ALLOCATOR_V2_POLICY"`).

---

### Task W4-04 (`BUG-12`): Unify Combo2 Inference Path, Fix Dynamic `combo_written` & Remove Portfolio Hardcoded `0.95`
- **Files:**
  - [model_inference.py](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) (`run_m1_m2_inference` & `run_combo_meta_inference`)
  - [ml_inference_runner.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py#L583-L595)
  - [portfolio_executor.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/portfolio_executor.py#L195-L255)
- **Exact Edits:**
  1. **`model_inference.py`:**
     - Remove `p_abs * 0.85` relaxation for combo streams in `run_m1_m2_inference()` — enforce exact `max_p >= p_abs` consistently across L1 and L2.
     - In `run_combo_meta_inference()`: read `n_combos_target = int(th_data.get("n_combos_target") or th_data.get("top_k") or 3)` and clamp `[1, 15]` instead of hardcoded `.head(2)`. Return a dict keyed by stream name (e.g., `{"m1_combo2": [...], ...}`) so caller knows WHICH streams actually wrote signals!
  2. **`ml_inference_runner.py` (`L584-592`):**
     ```python
     combo_written = set()
     try:
         combo_results = run_combo_meta_inference(infer_date)
         if isinstance(combo_results, dict):
             combo_written = {k for k, v in combo_results.items() if v}
         elif isinstance(combo_results, list):
             combo_written = {r.get("model_name") for r in combo_results if isinstance(r, dict) and r.get("model_name")}
     except Exception as e:
         logger.error(f"Lỗi Combo Meta Inference: {e}")
         combo_results = {}
     ```
  3. **`portfolio_executor.py` (`L195-255`):**
     - Replace hardcoded `"confidence_score": 0.95` with the weighted average calibrated confidence of the portfolio's active component signals (default `0.0` if no healthy component signals!).
     - Skip any constituent stream that is quarantined, expired, or has `NO_TRADE` (fail-closed: if all components are `NO_TRADE`, portfolio emits `NO_TRADE` with `confidence_score = 0.0`).

---

### Task W4-05 (`BUG-2`, `BUG-8`): Guarantee Data Freshness Pre-Inference & Wire Daily Auditor into Orchestrator
- **Files:**
  - [orchestrator.py](file:///e:/GrowMindset/Dinh%20so/src/orchestrator.py#L135-L163)
  - [ml_inference_runner.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/ml_inference_runner.py) (pre-inference freshness guard)
  - [dinhso_engine.py](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py#L1062-L1150) (`_run_scheduled_heal_check`)
- **Exact Edits:**
  1. **Pre-Inference Freshness Guard helper (`src/pipeline/freshness_guard.py`):**
     Before `ml_inference_runner.py` builds features for `infer_date`:
     - Check `MAX(date)` in `daily_draws` (say `last_draw_date`).
     - Check `table_vltk_signals`: if `MAX(date) < last_draw_date` or any row for `date <= last_draw_date` has `hit_count == -1` → automatically invoke `settle_vltk_signals --days 14` and `generate_daily_vltk --days 7 --region MB`.
     - Check `table_user_vltk_signals`: if any row with `date <= last_draw_date` has `hit_count == -1` → run `settle_vltk_signals --days 14`.
     - Check `cache/regime_stats_12d_MB.parquet`: if missing or `max(date) < last_draw_date` → invoke `build_regime_stats_cache`.
  2. **Wire `daily_champion_auditor --daily` into `orchestrator.py` (Step 4.72 right before `build_regime_stats_cache`):**
     ```python
     # BƯỚC 4.72 (BUG-8 FIX): Đảm bảo Active Champions luôn được re-audit định kỳ (không bị treo as_of quá 60 ngày)
     run_subprocess(f'"{sys.executable}" -m src.pipeline.daily_champion_auditor --daily', "daily_champion_auditor", process_tracker)
     ```
  3. **In `dinhso_engine.py` `_run_scheduled_heal_check()`:** Ensure auto-heal invokes `freshness_guard.ensure_pre_inference_freshness()` before running `ml_inference_runner` so standalone heal runs never operate on stale VLTK/Regime caches.

---

## 3. TDD Unit Tests & Verification Commands

Create `tests/test_ml_recovery_wave4_inference_allocator.py` covering:
1. `test_pca_resolution_supports_joblib_and_never_globs_other_champions`.
2. `test_db_persistence_threshold_uses_model_registry_ssot_and_blocks_stale_cio`.
3. `test_b2_calibrator_unweights_match2_and_run_allocator_rejects_raw_probas`.
4. `test_combinatorial_engine_never_feeds_match2_into_top2_and_blocks_negative_ev` (verifies `solve_top2` returns `orders=[]` when no `top2` stream exists, and `solve_match2` returns `orders=[]` when calibrated `p = 0.25 < 0.2875`).
5. `test_allocator_missing_policy_enforces_conservative_guard`.
6. `test_combo_written_records_only_actual_emitted_streams_and_respects_n_combos_target`.
7. `test_portfolio_executor_never_hardcodes_095_confidence`.
8. `test_freshness_guard_detects_stale_vltk_and_regime_parquet`.

```powershell
# Run Wave 4 Unit Tests
.venv\Scripts\python.exe -m pytest tests/test_ml_recovery_wave4_inference_allocator.py -v

# Dry-run Pre-Inference Freshness Check
.venv\Scripts\python.exe -m src.pipeline.freshness_guard --check-only

# Taxonomy Guard Check
.venv\Scripts\python.exe tools/taxonomy_guard.py
```

---

## 4. Definition of Done (Wave 4 Exit Criteria)
- [ ] All 8 unit tests in `tests/test_ml_recovery_wave4_inference_allocator.py` PASS.
- [ ] Zero cross-model `*_pca_encoder.pkl` glob in `src/pipeline/model_inference.py`.
- [ ] Dry-run `A_Allocator` on current DB produces **0 hallucinated +3,557% ROI orders** (and `NO_TRADE` when no positive-EV calibrated model exists).
- [ ] `table_vltk_signals`, `table_user_vltk_signals` (`hit_count != -1` for settled draws), and `cache/regime_stats_12d_MB.parquet` are 100% up-to-date through `MAX(daily_draws.date)`.
- [ ] Update Wave 4 statuses in [ml-e2e-recovery-tasks.md](file:///e:/GrowMindset/Dinh%20so/docs/plans/ml-e2e-recovery-tasks.md) before proceeding to [Wave 5](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave5-retrain-alpha-gate.md).
