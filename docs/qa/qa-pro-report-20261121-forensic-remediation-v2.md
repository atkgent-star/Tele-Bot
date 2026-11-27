# QA Pro Certification Report — ML Forensic Remediation v2 (Release-1 Local Pre-Cloud Gate)

## Metadata
- **Mục tiêu cốt lõi (Core Objective):** Báo cáo chứng nhận chất lượng 6 tầng (QA Pro Gate) cho toàn bộ phạm vi Release-1 local (`F0-00` → `F0-08`, `F1-R0`, `F1-03`, `F1-04a`, `F1-04`, `F1-04b`, `F1-06`, `F1-08`, `F2-05`, `F1-R1`, `F3-03`, `F3-04`), xác nhận điều kiện sạch trước khi kích hoạt Cloud Train đợt 1 (`R1-CT`).
- **Release / Scope:** `Release-1 (Pre-R1-CT Local Certification)`
- **Execution Date:** `2026-11-21T13:32:00+07:00`
- **Overall Verdict:** **PASSED** (`22/22` Release-1 Contract ACs, `6/6` Zero-Leakage Scan, `9/9` Post-Train Audit, `342/342` Unit Regression, `0` Taxonomy Violations)
- **Internal References:**
  - Remediation Plan: [ml-forensic-remediation-v2-plan.md](../stories/ml-forensic-remediation-v2-plan.md)
  - Task Tracker: [ml-forensic-remediation-v2-tasks.md](../plans/ml-forensic-remediation-v2-tasks.md)
  - Requirement Contract: [requirement-contract-ml-forensic-remediation-v2.json](../planning/requirement-contract-ml-forensic-remediation-v2.json)
  - Dead Feature Diagnosis: [feature-dead-columns-diagnosis-20261121.md](../analysis/features/feature-dead-columns-diagnosis-20261121.md)
  - Wave 0 CP-0 Report: [qa-pro-report-20261121-forensic-v2-cp0.md](./qa-pro-report-20261121-forensic-v2-cp0.md)

---

## 1. Executive Summary (Tóm Tắt Điều Hành — VI)

Toàn bộ các hạng mục sửa lỗi và kiểm định nội bộ của **Release-1** đã hoàn tất và vượt qua 6 tầng kiểm định QA Pro ở trạng thái **PASSED**. Ma trận đặc trưng 10 năm `MB` đã được tái tạo duy nhất một lần dưới chuẩn nhân quả `SCHEMA_VERSION = "v2.6_causal"` trong **`164.09 giây`** (`376,300` dòng × `269` cột, giai đoạn `2016-06-01..2026-11-20`), với bản sao lưu `v2.5_wfo` được bảo toàn tại `.abi_cache/tmp/cache_v2_5_backup/`.

Hệ thống đã sẵn sàng chuyển sang cổng **`R1-CT`** (Cloud Train đợt 1 cho 2 stream `m1_match2` và `m3_match2`), nhưng **chưa tự động phát lệnh lên Kaggle** theo đúng nguyên tắc kiểm soát vận hành.

---

## 2. 6-Layer QA Pro Scorecard (Technical Verification — EN)

| Layer | Gate Name | Status | Verified Empirical Evidence |
| :---: | :--- | :---: | :--- |
| **L1** | Contract Validation (`release == "R1"`) | **PASSED** | `22/22` R1 Acceptance Criteria (`AC-FOR-001..007`, `010`, `011`, `013`, `015`, `020`, `023`, `024`, `025..032`) verified programmatically against source files, config keys, and absence rules. (`10` remaining ACs belong to R2/R3 roadmap.) |
| **L2** | Zero-Leakage & Causal Schema (`F1-R1`) | **PASSED** | `python -m src.scripts.leakage_scan --all` → `6/6 PASS`: `0` target columns in `BaseStreamTrainer.get_features()` (`m1/m2/m3`), `max_abs_corr = 0.005626` (< `0.15`) across `248` numeric features, MN/MT bleed-over empirically matches `T-1` (`date_lag1`) on `15/15` sampled dates (and differs from Day `T` on `15/15`), `0` duplicate M3 aliases, `0` dead `regime_dim_4..12` columns, `3/3` active/shadow champions schema-compatible with finite `[0, 1]` probabilities. |
| **L3** | 9-Item Post-Train Audit Gate (`AC-FOR-031`) | **PASSED** | `python -m src.scripts.post_train_audit --all-active` → `9/9 PASS` across `MB_m1_match2_win_572_0205_m1_match2`, `MB_m3_match2_win_207_0421_m3_match2`, and `MB_m3_match2_win_215_0120_m3_match2` (Shadow). Includes `in_sample_overlap_days == 0`, `MULTI_HIT_PER_NUMBER` SSoT match, 5-day deterministic replay (`max_abs_diff = 0.0` over `500` rows), `bundle_hash` & `holdout_results.json` parity, 60-day baseline comparison, and `PromotionGate.validate` `ELIGIBLE` `3/3`. |
| **L4** | Cloud Train Payload Guard Dry-Run | **PASSED** | Local `_package_dataset()` dry-run built `export_to_kaggle/dinhso_core.zip` at **`46.0 MB`** (`< 500 MB` limit), `dinhso.db` uncompressed `7.22 MB`, `0` `.jsonl` files, `0` forbidden `.db`/`.sqlite` files (hardened `src/` copy ignore in `src/mlops/hub_client.py` to exclude `*.db`, `*.sqlite`, `*.jsonl`), `0` files `> 50 MB` in `models_champion/`, ZIP CRC `OK`. |
| **L5** | Safe Inference Dry-Run & Runtime Health | **PASSED** | `python -m src.scripts.ml_inference_runner --dry-run --force` verified: `table_model_signals` unchanged (`554 -> 554`), `infer_date = 2026-11-21`, `allocator_cache_date = 2026-11-21` (non-null), `allocator_is_no_trade = true`, `PF_MB_x7` keeps `m2_match2` in `SHADOW` (`effective_stake = 0.0`), L1 loads only `m1_match2` & `m3_match2` (blocks `m4_top2`, `m2_*`, ComboMeta, and shadow `215_0120`). Live services restarted & verified: `http://127.0.0.1:8888/api/pipeline/cloud_status` → `HTTP 200`, `http://127.0.0.1:8090/health` → `HTTP 200`. |
| **L6** | Regression Suite & Taxonomy Compliance | **PASSED** | `tests/unit/test_ml_forensic_remediation_v2.py`: **`17/17 PASSED` (`6.56s`)**. Full `tests/unit/` suite (excluding known unisolated legacy `test_closed_loop_drain_and_scope_hardening.py`): **`342 passed, 1 skipped, 0 failed` (`72.68s`)**. `python tools/taxonomy_guard.py --no-heal`: **`[PASS]` (`0` violations)**. |

---

## 3. F1-R1 10Y Feature Cache Rebuild Metrics

| Metric | Measured Value |
| :--- | :--- |
| `SCHEMA_VERSION` | `v2.6_causal` |
| Rebuild Wall-Clock Time (Local CPU, 10Y MB) | **`164.09 seconds`** (`~2m 44s`) |
| Matrix Dimensions | `376,300` rows × `269` columns (down from `274` after removing 5 collinear M3 raw aliases) |
| Date Span | `2016-06-01` .. `2026-11-20` (`3,763` trading days) |
| Cache Key | `851e221b6fcb48bfbf56768095a8c888` (`cache/features/cache_registry.json`) |
| Rollback Backup (`v2.5_wfo`) | `.abi_cache/tmp/cache_v2_5_backup/` (`851e221b6fcb48bfbf56768095a8c888` + `cache_registry.json`) |
| Max Day-T Feature-Target `|corr|` | `0.005626` (`trending_score` vs `match_2_hits`; threshold `< 0.15`) |
| Active/Shadow Champion Schema Compatibility | `3/3 PASS` (`572_0205`: `94` feats; `207_0421`: `109` feats; `215_0120`: `109` feats; `0` missing non-PCA base cols) |

---

## 4. Strict Pure-OOS Champion Audit Snapshot (`MULTI_HIT_PER_NUMBER`)

| Candidate ID | Role | Strict OOS Window | Overlap Days | Trades | Win Rate | Strict OOS PnL (VND) | Max DD (VND) | PromotionGate |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `MB_m1_match2_win_572_0205_m1_match2` | `ACTIVE` | `2026-09-08..2026-11-20` | `0` | `67` | `38.81%` | `+2,695,000` | `575,000` | `ELIGIBLE` |
| `MB_m3_match2_win_207_0421_m3_match2` | `ACTIVE` | `2026-09-06..2026-11-20` | `0` | `71` | `32.39%` | `+1,035,000` | `1,035,000` | `ELIGIBLE` |
| `MB_m3_match2_win_215_0120_m3_match2` | `SHADOW` | `2026-09-10..2026-11-20` | `0` | `65` | `29.23%` | `+125,000` | `1,110,000` | `ELIGIBLE (Shadow)` |

---

## 5. R1-CT Launch Readiness & Recommended Parameters

- **Status:** **READY FOR USER APPROVAL (`R1-CT` NOT DISPATCHED AUTOMATICALLY)**.
- **Target Streams (Section 1.3.6):** `["m1_match2", "m3_match2"]` (2 streams, 2 Kaggle workers — zero model duplication under CGH round-robin sharding).
- **Recommended Budget (sized from `164.09s` local cache build):**
  - Feature build overhead on Kaggle CPU/GPU: `~2.5–3.5` minutes per worker.
  - Recommended `n_trials`: `60`–`80` per stream (`max_hours = 4` per shard, ample margin within Kaggle 9h–12h session limits).
- **Post-Cloud Gate:** Run `python -m src.scripts.post_train_audit --job latest` (`9/9 PASS` mandatory) followed by `>= 14` days `SHADOW` forward verification before `CP-R1-SHADOW` LIVE promotion decision.

---

## 6. Final Certification Verdict

**QA PRO RELEASE-1 LOCAL GATE: PASSED**
