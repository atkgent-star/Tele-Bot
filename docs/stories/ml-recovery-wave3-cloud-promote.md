---
title: "Wave 3 Code-Ready Spec — Cloud Dispatch, Notebook Sync & Champion Promotion Pipeline"
document_type: "Code-Ready Implementation Spec (Wave 3 of 5)"
sprint_id: "ml-e2e-recovery-v1"
wave: 3
bugs_covered: ["BUG-D1", "BUG-D2", "BUG-D3", "BUG-D4", "BUG-P1", "BUG-P2", "BUG-P3", "BUG-P4"]
contract_acs: ["REC-16", "REC-17", "REC-18", "REC-19", "REC-20", "REC-21", "REC-22", "REC-23"]
depends_on: "docs/stories/ml-recovery-wave2-train-wfo.md"
master_plan: "docs/stories/ml-e2e-recovery-master-plan.md"
task_tracker: "docs/plans/ml-e2e-recovery-tasks.md"
---

# Wave 3 — Cloud Dispatch, Notebook Sync & Champion Promotion (Khôi Phục Đường Ống Cloud & Phong Champion)

> [!CAUTION]
> **CLOUD TRAIN PAYLOAD GUARD (`.agents/AGENTS.md`)**: Khi chỉnh sửa `src/mlops/hub_client.py`, TUYỆT ĐỐI KHÔNG sửa hay bypass bộ lọc `_package_dataset()` (`ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}`, `FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}`, `MAX_FILE_SIZE_BYTES = 50MB`, tổng staging `< 500MB`).

## 1. Business Objective (Mục Tiêu Nghiệp Vụ — VI)
Sửa **8 lỗi làm tê liệt toàn bộ đường ống Cloud GPU Hub và Promotion**:
- Giải phóng tình trạng **deadlock 11 ngày** trong `cloud_job_state.json` do thiếu trạng thái `DEAD_LETTER`/`PARTIAL_COMPLETED` và `try_recover_stale_state()` bỏ qua job `RUNNING` treo quá hạn.
- Đồng bộ hóa notebook local `cloud_train_pipeline.ipynb` và template CGH `xgboost_optuna_wfo_v1.ipynb`: sửa crash `m4_top2` → `trainer_top2_sniper`, bắt lỗi exit code (`subprocess.run(..., check=True)`), chuyển Cell 5 (`CEMETERY_DISTANCE_THRESHOLD`) lên **TRƯỚC** Cell 4 train, khôi phục tạo `latest_champion_marker.json` ở Cell 6, truyền `--fold-strategy forward`, và chống cấp trùng tài khoản Kaggle giữa các shard.
- Sửa lỗi chí mạng tại `hub_client.download_and_promote()` đang xé rách bundle v2 (`_preprocessing.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_activation.json`) và chọn nhầm `_pca_encoder.pkl` làm `main_model`.
- Hợp nhất đường ống phong Champion cho Local Train (không dùng `daemon=True` chết giữa chừng, ghi đủ `_audit.json` có provenance + `_activation.json`).
- Sửa `autonomous_pipeline.py`: sửa truy vấn `"LOSS"` → `["WIN", "LOSE", "LOSS"]` để Decay Detector không bị mù 100%, và sửa đường dẫn glob DB Cloud (`models/cloud_jobs/{job_id}/optuna_*.db`).

---

## 2. Code-Ready Specifications (EN — Exact File Changes)

### Task W3-01 (`BUG-D1`): Fix `cloud_dispatch.py` Terminal Statuses & Stale `RUNNING` Self-Healing
- **File:** [cloud_dispatch.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/cloud_dispatch.py#L41-L51) & [L107-L221](file:///e:/GrowMindset/Dinh%20so/src/mlops/cloud_dispatch.py#L107-L221)
- **Exact Edits:**
  1. **Expand `TERMINAL_DISPATCH_STATUSES` (`L41-50`):**
     ```python
     TERMINAL_DISPATCH_STATUSES = {
         CloudDispatchStatus.COMPLETE.value,
         CloudDispatchStatus.RETRYABLE_FAILED.value,
         "FAILED",
         "COMPLETED",
         "PARTIAL_COMPLETED",
         "DEAD_LETTER",
         "EXPIRED",
         "CANCELLED",
         "REJECTED",
         "DONE",
         "AUDIT_QUEUED",
         "COMPLETED_NO_CHAMP",
     }
     ```
  2. **Add Case 3 (Stale `RUNNING` / `PENDING` TTL + Hub Reconcile) inside `try_recover_stale_state()`:**
     ```python
                # Case 3 (BUG-D1 FIX): Kẹt RUNNING / PENDING quá max_hours + 2h hoặc Hub báo terminal
                if dispatch_status in ("RUNNING", "PENDING"):
                    last_at_str = state.get("last_dispatched_at", "")
                    max_hours = float(state.get("max_hours", 9.0) or 9.0)
                    stale_ttl_hours = max(max_hours + 2.0, 12.0)
                    try:
                        age_hours = (datetime.now() - datetime.fromisoformat(last_at_str)).total_seconds() / 3600.0
                    except Exception:
                        age_hours = stale_ttl_hours + 1.0

                    # Check whether all shards in state are already terminal
                    shards_map = state.get("shards", {}) or {}
                    all_shards_terminal = bool(shards_map) and all(
                        str(v).upper() in TERMINAL_DISPATCH_STATUSES for v in shards_map.values()
                    )
                    if all_shards_terminal or age_hours >= stale_ttl_hours:
                        reason = "ALL_SHARDS_TERMINAL" if all_shards_terminal else f"STALE_RUNNING_{age_hours:.1f}H"
                        logger.warning(f"[CloudDispatch] Recovering stuck {dispatch_status} job ({reason}) -> COMPLETE")
                        state["status"] = "PARTIAL_COMPLETED" if all_shards_terminal else "EXPIRED"
                        state["dispatch_status"] = "COMPLETE"
                        state["active_intent"] = None
                        state["recovered_reason"] = reason
                        tmp_p = f"{self.state_file}.tmp"
                        with open(tmp_p, "w", encoding="utf-8") as f:
                            json.dump(state, f, indent=2, ensure_ascii=False)
                        os.replace(tmp_p, self.state_file)
                        return True
     ```

---

### Task W3-02 (`BUG-D2`, `BUG-D3`, `BUG-D4`): Synchronize `cloud_train_pipeline.ipynb` & CGH Template `xgboost_optuna_wfo_v1.ipynb`
- **Files:**
  - Local: `cloud_train_pipeline.ipynb`
  - CGH active template: `e:\GrowMindset\Cloud GPU Hub\registry\templates\xgboost_optuna_wfo_v1.ipynb`
- **Exact Cell Fixes (must be 100% identical between both notebooks!):**
  1. **Cell 3 (Pre-Train Environment — MERGE old Cell 5 BEFORE training!):**
     ```python
     # BUG-D4 FIX: Set Cemetery & Causal WFO env vars BEFORE Cell 4 training starts
     os.environ.setdefault("CEMETERY_DISTANCE_THRESHOLD", "0.05")
     os.environ.setdefault("CPCV_VAULT_DAYS", "120")
     os.environ.setdefault("EMBARGO_DAYS", "30")
     ```
  2. **Cell 4 (Trainer Dispatch Matrix — fix `m4_top2` crash, unify `ComboMeta`, fail fast on exit code):**
     ```python
     import subprocess

     STREAM_TRAINER_MAP = {
         "m1_match2": ["python", "-m", "src.strategy.trainers.trainer_match2", "--module", "m1", "--fold-strategy", "forward"],
         "m2_match2": ["python", "-m", "src.strategy.trainers.trainer_match2", "--module", "m2", "--fold-strategy", "forward"],
         "m3_match2": ["python", "-m", "src.strategy.trainers.trainer_match2", "--module", "m3", "--fold-strategy", "forward"],
         "m1_combo2": ["python", "-m", "src.strategy.trainers.trainer_combo_meta", "--module", "m1", "--stream", "cb2"],
         "m2_combo2": ["python", "-m", "src.strategy.trainers.trainer_combo_meta", "--module", "m2", "--stream", "cb2"],
         "m3_combo2": ["python", "-m", "src.strategy.trainers.trainer_combo_meta", "--module", "m3", "--stream", "cb2"],
         "m4_top2":   ["python", "-m", "src.strategy.trainers.trainer_top2_sniper", "--module", "m4", "--fold-strategy", "forward"],
     }

     if target_stream not in STREAM_TRAINER_MAP:
         raise ValueError(f"Unsupported TARGET_STREAM='{target_stream}'. Allowed: {sorted(STREAM_TRAINER_MAP)}")

     cmd = STREAM_TRAINER_MAP[target_stream] + ["--loops", str(N_TRIALS), "--budget", str(int(MAX_HOURS * 3600))]
     print(f"[CLOUD-TRAIN] Executing: {' '.join(cmd)}")
     proc = subprocess.run(cmd, check=False)
     if proc.returncode != 0:
         raise RuntimeError(f"Trainer failed with exit code {proc.returncode} for {target_stream}")
     ```
  3. **Cell 6 (Artifact Export + `latest_champion_marker.json` — BUG-D3 FIX):**
     - Collect new candidates from BOTH `models_staging/` and `models_champion/` created during this run (including all v2 bundle sidecars: `.joblib`, `.json`, `_threshold.json`, `_encode_maps.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_preprocessing.json`, `_equity_curve.json`, `_xai_importance.json`, excluding `*.jsonl` > 20MB to keep artifacts lean).
     - **ALWAYS write `latest_champion_marker.json`** (even when `candidates_exported == 0`, with `"status": "NO_CANDIDATE"` so CGH distinguishes clean zero-alpha completion from crashed kernel!).
  4. **CGH Shard Account Dedup & `max_hours` Parity (`BUG-D4`):**
     - Add config check in `src/mlops/hub_client.py` (`submit_sharded_job()`) so `max_hours` reads directly from `autotrain_config.json#cloud_train.max_hours` (no hardcoded `6.0` override) and logs shard count vs available Kaggle accounts (`n_shards <= n_active_accounts` guard).

---

### Task W3-03 (`BUG-P1` — CRITICAL): Fix `hub_client.download_and_promote()` v2 Bundle Suffixes & `main_model` Selection
- **File:** [hub_client.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py#L664-L692)
- **Root Cause:**
  1. Missing suffixes `_preprocessing.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_activation.json`, `_audit.json` → splits one v2 champion into 3–4 fake broken prefixes!
  2. `L679`: `if p.endswith('.pkl'): main_model = p` picks `_pca_encoder.pkl` instead of `.joblib`/`.json`!
- **Exact Replacement (`L664-692`):**
  ```python
                    BUNDLE_SIDECAR_SUFFIXES = (
                        "_macro_only.json",
                        "_encode_maps.json",
                        "_threshold.json",
                        "_preprocessing.json",
                        "_activation.json",
                        "_audit.json",
                        "_oos_audit.jsonl",
                        "_calibration.json",
                        "_equity_curve.json",
                        "_xai_importance.json",
                        "_equity_curve.png",
                        "_xai_importance.png",
                        "_pca_encoder.pkl",
                        "_regime_scaler.pkl",
                    )
                    MODEL_WEIGHT_EXTS = (".joblib", ".ubj", ".json", ".pkl")

                    if fname.endswith((".json", ".ubj", ".pkl", ".joblib", ".jsonl", ".png")):
                        base = fname
                        matched_sidecar = False
                        for suffix in BUNDLE_SIDECAR_SUFFIXES:
                            if base.endswith(suffix):
                                base = base[:-len(suffix)]
                                matched_sidecar = True
                                break
                        if not matched_sidecar:
                            for ext in MODEL_WEIGHT_EXTS:
                                if base.endswith(ext):
                                    base = base[:-len(ext)]
                                    break
                        prefixes.setdefault(base, []).append(os.path.join(root, fname))

            staged_candidate_bases = []
            for base, file_paths in prefixes.items():
                # BUG-P1 FIX: Prefer primary weight files (.joblib -> .ubj -> .json -> non-sidecar .pkl)
                main_model = None
                for ext in (".joblib", ".ubj", ".json", ".pkl"):
                    for p in file_paths:
                        if os.path.basename(p) == f"{base}{ext}":
                            main_model = p
                            break
                    if main_model:
                        break

                if not main_model:
                    logger.warning(f"⚠️ Không tìm thấy file model chính cho {base}")
                    continue
  ```
- **Verify Cloud Payload Guard Untouched:** Do NOT touch `_package_dataset()` filters (`ALLOWED_EXTENSIONS`, `FORBIDDEN_EXTENSIONS`, `MAX_FILE_SIZE_BYTES = 50MB`).

---

### Task W3-04 (`BUG-P2`): Unify Local Champion Staging, Non-Daemon Hook & Activation Stage
- **Files:**
  - [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L2692-L2705) (and `L1913-1922`)
  - [pipeline_state.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/pipeline_state.py#L19)
  - [post_promote_hook.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/post_promote_hook.py#L356-L395)
- **Root Cause:** Local training writes directly to `models_champion/` without `_activation.json`, launches `post_promote_hook` in `daemon=True` thread (killed immediately when CLI process exits!), and `_STAGE_RUNNERS` has no activation stage → `ModelRegistry` denies live execution for every local v2 champion!
- **Exact Edits:**
  1. In `pipeline_state.py` `L19`: Add `"activation_verify"` stage at the end of `STAGES`:
     ```python
     STAGES = ["holdout_refresh", "audit", "onnx_export", "cio_update", "quarantine_check", "activation_verify"]
     ```
  2. In `post_promote_hook.py`: Implement `_stage_activation_verify(champion_hash: str)` and register it in `_STAGE_RUNNERS`:
     - Resolve `model_name = _hash_to_model_name(champion_hash)`.
     - Call `resolve_candidate_bundle("models_champion", model_name)` to compute exact `bundle_hash`.
     - Verify `_audit.json` exists, has `status == "PASS"` and `production_safe is True`, and stamp `candidate_id` + `bundle_hash` if missing.
     - Run `run_post_promote_inference(model_name, bundle_hash=resolved.bundle_hash, champion_dir="models_champion")`.
     - ONLY if inference verification passes → call `set_candidate_activation_state("models_champion", model_name, active=True, pending_verification=False, bundle_hash=resolved.bundle_hash)`.
     - Otherwise → `set_candidate_activation_state(..., active=False, pending_verification=True)` and raise so stage marks `failed` (fail-closed!).
  3. In `base_stream_trainer.py` (`L2696-2705` and `L1914-1922`): Replace `daemon=True` fire-and-forget thread with synchronous execution (`run_post_promote_hook(_c_hash)` when `enable_post_promote=True`), or non-daemon thread `.join(timeout=300)` so CLI scripts NEVER kill promotion mid-flight!

---

### Task W3-05 (`BUG-P3`, `BUG-P4`): Fix `autonomous_pipeline.py` Decay Detector (`"LOSE"`) & Cloud DB Glob Path
- **File:** [autonomous_pipeline.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py#L104-L118) & [L197-L202](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py#L197-L202)
- **Exact Edits:**
  1. **Fix Decay Detector (`L105-108` — `BUG-P3`):**
     ```python
                recent_signals = db.query(ModelSignal).filter(
                    ModelSignal.date >= cutoff,
                    ModelSignal.status.in_(["WIN", "LOSE", "LOSS"])
                ).all()
     ```
  2. **Fix Cloud Optuna DB Glob (`L198-201` — `BUG-P4`):**
     ```python
            if job_id:
                matching_dbs = sorted(set(
                    glob.glob(f"models/*{job_id}*.db")
                    + glob.glob(f"models/cloud_jobs/{job_id}/*.db")
                    + glob.glob(f"models/cloud_jobs/*{job_id}*/*.db")
                ))
                allowed_dbs = matching_dbs
                logger.info(f"🎯 [STAGE 1/8] Harvest giới hạn theo job_id '{job_id}': {allowed_dbs}")
     ```
  3. **Fix `CandidateHarvester` v2 Sidecar Preservation (`BUG-P5` — ABI Council Addition):**
     - **File:** [candidate_harvester.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py#L479-L598)
     - **Root Cause:** `meta_suffixes` at `L482-493` is missing `"_preprocessing.json"`, `"_activation.json"`, `"_pca_encoder.pkl"`, `"_regime_scaler.pkl"`, allowing `_find_weights_file()` to misidentify `_preprocessing.json` or `_pca_encoder.pkl` as the model weights file! Moreover, `L589-597` only copies the single weight file into `models_staging/`, leaving behind all v2 sidecars (`_preprocessing.json`, `_encode_maps.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_macro_only.json`).
     - **Exact Fix:**
       - Add `"_preprocessing.json"`, `"_activation.json"`, `"_pca_encoder.pkl"`, `"_regime_scaler.pkl"` to `meta_suffixes` in `_find_weights_file()`.
       - In `harvest_from_db()` (`L589-598`): when copying `weights_file` from a source directory into `self.staging_dir`, also copy all existing sibling sidecars (`_preprocessing.json`, `_encode_maps.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_macro_only.json`, `_calibration.json`, `_equity_curve.json`, `_xai_importance.json`) and regenerate/rebind `_preprocessing.json` `candidate_id` if the filename stem was normalized.

---

## 3. TDD Unit Tests & Verification Commands

Create `tests/test_ml_recovery_wave3_cloud_promote.py` covering:
1. `test_cloud_dispatch_recovers_dead_letter_and_stale_running_state`.
2. `test_cloud_notebooks_in_sync_map_m4_top2_and_emit_marker_json` (parses BOTH `cloud_train_pipeline.ipynb` and CGH `xgboost_optuna_wfo_v1.ipynb`, verifies `trainer_top2_sniper`, `CEMETERY_DISTANCE_THRESHOLD` before trainer call, `latest_champion_marker.json`, `subprocess.run`, and zero `trainer_m4_top2`).
3. `test_hub_client_groups_v2_bundle_and_never_picks_pca_as_main_model` (creates mock `.joblib` + `_preprocessing.json` + `_pca_encoder.pkl` + `_encode_maps.json` + `_threshold.json`, confirms single candidate prefix and `main_model.endswith(".joblib")`).
4. `test_hub_client_payload_guard_still_blocks_jsonl_db_and_over_50mb`.
5. `test_post_promote_activation_verify_writes_bound_activation_json` (verifies `ModelRegistry` accepts activated v2 bundle and rejects unverified bundle).
6. `test_autonomous_pipeline_decay_detector_counts_LOSE_rows` (inserts 2 WIN + 8 LOSE rows → asserts `win_rate_14d == 0.20` and `decay_detected is True`).
7. `test_autonomous_pipeline_stage1_finds_cloud_jobs_subdir_dbs`.

```powershell
# Run Wave 3 Unit Tests
.venv\Scripts\python.exe -m pytest tests/test_ml_recovery_wave3_cloud_promote.py -v

# Verify Cloud Payload Guard Staging Size (< 500MB)
.venv\Scripts\python.exe -m pytest tests/ -k "payload or hub_client" -v
```

---

## 4. Definition of Done (Wave 3 Exit Criteria)
- [ ] All 7 unit tests in `tests/test_ml_recovery_wave3_cloud_promote.py` PASS.
- [ ] Local `cloud_train_pipeline.ipynb` and CGH `registry/templates/xgboost_optuna_wfo_v1.ipynb` are 100% synced and validated by automated notebook parser test.
- [ ] `cloud_job_state.json` cleanly recovers from stuck `RUNNING` state on `try_recover_stale_state()`.
- [ ] Cloud Train Payload Guard (`<50MB`/file, `<500MB` total, no `.jsonl`/`.db`) verified intact.
- [ ] Update Wave 3 statuses in [ml-e2e-recovery-tasks.md](file:///e:/GrowMindset/Dinh%20so/docs/plans/ml-e2e-recovery-tasks.md) before proceeding to [Wave 4](file:///e:/GrowMindset/Dinh%20so/docs/stories/ml-recovery-wave4-inference-allocator.md).
