# QA Pro Report v4.0 — DinhSo ML Forensic Remediation v2 (Full R1 + R1b + R2 + R3 Certification)

## Metadata
- **Mục tiêu cốt lõi (Core Objective):** Báo cáo chứng nhận kiểm định chất lượng 10 tầng (`QA Pro Gate v4.0 — CP-FINAL`) cho toàn bộ phạm vi mã nguồn của kế hoạch **ML Forensic Remediation v2** (`Release-1`, `Release-1b`, `Release-2`, `Release-3`), xác thực đầy đủ tiêu chí hợp đồng, bảo toàn dữ liệu, hiệu năng suy luận và tính tương thích hồi quy trong khi đợt Cloud Train 4 luồng (`R1-CT`) đang vận hành trên Kaggle.
- **Release / Scope:** `ML Forensic Remediation v2 — Full Local Code Certification (R1 + R1b + R2 + R3)`
- **Execution Date:** `2026-11-22T02:29:00+07:00`
- **Overall Verdict:** **QA PASSED** (`10/10` Layers `L0..L10`, `39/39` Forensic v2 Contract ACs, `33/33` Forensic v2 Unit Tests, `432 passed / 1 skipped / 0 failed` Regression Suite, `0` Taxonomy Violations)
- **Internal References:**
  - Master Plan: [ml-forensic-remediation-v2-plan.md](../stories/ml-forensic-remediation-v2-plan.md)
  - Task Tracker: [ml-forensic-remediation-v2-tasks.md](../plans/ml-forensic-remediation-v2-tasks.md)
  - Requirement Contract (v2): [requirement-contract-ml-forensic-remediation-v2.json](../planning/requirement-contract-ml-forensic-remediation-v2.json)
  - Master Contract: [requirement-contract.json](../planning/requirement-contract.json)
  - Wave 0 CP-0 Report: [qa-pro-report-20261121-forensic-v2-cp0.md](./qa-pro-report-20261121-forensic-v2-cp0.md)
  - Release-1 Pre-Cloud Report: [qa-pro-report-20261121-forensic-remediation-v2.md](./qa-pro-report-20261121-forensic-remediation-v2.md)

---

## 1. Tóm Tắt Điều Hành (Business Summary — VI)

Toàn bộ hạng mục mã nguồn thuộc chiến dịch **ML Forensic Remediation v2** (từ Wave 0, Wave 1, nhóm vá lõi ML `R1-OPS/ML`, Release 2 `ComboMeta` + `A_Allocator V2`, đến Release 3 `Center causal T-1`, `m4_top2`, `m8_consensus`, `VLTK backfill`, `M2/Bazi hygiene`) đã được kiểm định độc lập qua đủ 10 tầng **QA Pro v4.0** và đạt trạng thái **QA PASSED**.

Các cải thiện trọng tâm đã được xác thực thực thi:
1. **Chống rò rỉ dữ liệu & chuẩn hóa Vault / Embargo:** `EMBARGO_DAYS = 30`, `DSR_PROMOTE_THRESHOLD = 0.95`, `vault_cutoff = 2026-07-25` đồng bộ đơn nguồn từ `partition_manifest.json`, `center_freq_30d` ghi nhận thuần quá khứ `< T` khớp 100% giữa train và inference, `meta_cols` chặn `is_top3_center` và `match3_center_hits`.
2. **Mạch phục hồi `A_Allocator V2` & `Top2 Sniper` (`m4_top2`):** `AllocatorTrainerV2` chạy CPCV 5-fold theo thứ tự thời gian trên tập tách rời, đọc/xuất `cache/oos_audit_summary.parquet` đã hiệu chuẩn (`19.2 KB < 5 MB`), kích hoạt đủ 7 tham số `PolicyGene` cùng chốt chặn Drawdown Circuit Breaker (`10%/20%/30%`) và sửa công thức `cons_t` theo số luồng thực tế. `TrainerTop2Sniper` gộp `sum_normalized` về 100 số trong giới hạn `float32 < 4 GB` và nối Drift Sentinel đọc lịch sử thắng/thua thật từ `dinhso.db`.
3. **An toàn vận hành song song Cloud Train:** Trong suốt quá trình kiểm định, không khởi động lại daemon `:8888`, không làm gián đoạn CGH `:8090`, không phát sinh biến đổi trái phép lên `dinhso.db` (`table_model_signals = 561` giữ nguyên, `PRAGMA quick_check = ok`) hay `cache/holdout_results.json` (`sha256` giữ nguyên `df7bac867e7dc43b`). Đã dọn file rác `0 byte` mang tên `=` khỏi thư mục gốc dự án.

---

## 2. 10-Layer QA Pro Scorecard (Technical Verification — EN)

| Layer | Check Scope | Status | Observed Execution Evidence |
| :---: | :--- | :---: | :--- |
| **L0** | Reality Audit & 5+ Core Invariants | **PASSED** | Verified in source & runtime: `DSR_PROMOTE_THRESHOLD = 0.95`, `pnl_10y > min_pnl_promote` (`get_min_pnl_to_promote()`), `EMBARGO_DAYS = 30`, `get_vault_cutoff_date() == manifest == "2026-07-25"`, `_pca_encoder.pkl` transform parity in `model_inference.py`, 3-tier Circuit Breaker (`0.10 / 0.20 / 0.30`) in `dynamic_leverage_policy.py`, `run_chronological_cpcv` & `export_oos_audit_summary` in `trainer_a_allocator.py`. |
| **L1** | Contract Source Verification | **PASSED** | Loaded `docs/planning/requirement-contract-ml-forensic-remediation-v2.json` (`6` features, `39` ACs) and `docs/planning/requirement-contract.json` (`37` features, `82` ACs). |
| **L2** | Environment & `py_compile` | **PASSED** | `py_compile.compile(..., doraise=True)` exited `0` across all `69` modified/new `.py` files reported by `git status --porcelain`. |
| **L3** | Security, Payload Guard & Taxonomy | **PASSED** | `0` secret files (`*.pem`, `*.key`, `.env.production`); exported calibrated `cache/oos_audit_summary.parquet` = `19.2 KB` (`4,551` rows, `< 5 MB`); inspected `export_to_kaggle/dinhso_core.zip` = `46.07 MB` (`< 500 MB`, CRC `OK`, `0` `.jsonl`, `0` `.db` in `models_champion/`, `0` files `> 50 MB`); `tools/taxonomy_guard.py --no-heal` -> `[PASS]`. |
| **L4** | Unit & Negative Path Testing | **PASSED** | `pytest tests/unit/test_ml_forensic_remediation_v2.py -v --tb=short` -> **`33 passed, 0 failed` (`10.00s`)**, covering `F0-01` through `F3-02`, `R1-OPS`, `R1-ML` + boundary/negative paths. |
| **L5** | Interface Contract & Runtime Health | **PASSED** | Signature/schema parity verified (`DynamicLeveragePolicy.evaluate_trading_stance`, `AllocatorTrainerV2.simulate_single_day`, `ModelRegistry`, `Top2Marginalizer`, `B2_Calibrator`); `http://127.0.0.1:8888/api/pipeline/cloud_status` -> `HTTP 200`; `http://127.0.0.1:8090/health` -> `HTTP 200`. |
| **L6** | End-to-End Real-Data Smoke Tests | **PASSED** | `leakage_scan --all` -> `6/6 PASS` (`376,400` rows × `269` cols, `schema=v2.6_causal`, `max_abs_corr=0.005612`, `mn_mt_t_minus_1` 15/15 verified); `post_train_audit --all-active` -> `9/9 PASS`; `ml_inference_runner --dry-run --force` -> `db_writes_skipped=true`, `infer_date=2026-11-22`, `allocator_cache_date=2026-11-22`, `allocator_is_no_trade=true`, `pf_mb_x7_m2_match2 SHADOW effective_stake=0.0`; DB & holdout hashes unchanged (`561` rows, `quick_check=ok`). |
| **L7** | Performance & Latency SLA (`< 200ms`) | **PASSED** | 15-iteration medians: `DynamicLeveragePolicy.evaluate_trading_stance = 0.054 ms`, `B2_Calibrator.calibrate_array = 0.023 ms`, `Top2Marginalizer.marginalize(sum_normalized) = 5.261 ms`, `TrainerTop2Sniper.enforce_float32_memory_cap = 0.727 ms`, `A_Allocator.allocate = 3.420 ms` (all well under `200 ms` target). |
| **L8** | 3-Tier Feature Compliance Assertion | **PASSED** | `docs/planning/requirement-contract-ml-forensic-remediation-v2.json`: **`39/39` ACs PASSED** across R1, R1b, R2, R3. Master contract (`requirement-contract.json`): **`73/82`** (the `9` remaining items are pre-existing non-file `env:`/`Telegram` string descriptors from Sprint 56). |
| **L9** | UI DOM Compliance Audit | **PASSED** | `forensic_v2` frontend entries: `0/0` (`N/A` backend scope); `master` contract UI DOM entries: **`2/2` PASSED** (`0` UI gaps). |
| **L10** | Full Regression Guard | **PASSED** | Full `tests/unit` (excluding legacy unisolated `test_closed_loop_drain_and_scope_hardening.py`) + 10 core `tests/test_*.py` suites -> **`432 passed, 1 skipped, 0 failed` (`70.26s`)**; post-run integrity verified (`table_model_signals = 561`, `holdout_results.json sha256 = df7bac867e7dc43b`, `PRAGMA quick_check = ok`). |

---

## 3. Master Contract Informational Note (`requirement-contract.json`)

The `9/82` unmet assertions in the older [requirement-contract.json](../planning/requirement-contract.json) (`AC-S56-002`, `003`, `004`, `006`, `007`, `025`, `027`, `032`, `033`) use non-file `env:<VAR>` or `Telegram Bot API` syntax strings in Sprint 56 definitions and were already observed at `CP-0`; they are out of scope for **ML Forensic Remediation v2**, which achieved **`39/39` (`100%`)** strict compliance.

---

## 4. Trạng Thái Cloud Train Song Hành (`R1-CT` External Gate)

- **Master Job:** `master_20261121_182140_xgboost_optuna_wfo_v1` (4 shards × `80` trials, `timeout=14400s`, `promotion_mode="review"`).
- **Trạng thái tại thời điểm chứng nhận:** 4/4 shards (`m1_match2` — `TaiLocBD`, `m3_match2` — `ak9191`, `m1_top2` — `travel99`, `m3_top2` — `willbd`) đang chạy ổn định (`RUNNING`) trên CGH `:8090` / Kaggle; chưa bị gián đoạn bởi vòng QA Pro.
- **Cổng kế tiếp:** Sau khi 4 shard hoàn tất và trả artifact về `models_staging/`, chạy `python -m src.scripts.post_train_audit --job latest` để đóng mục `R1-CT` và đánh giá shadow 14 ngày trước khi kích hoạt Cloud Train đợt 2 (`m1_combo2`, `m3_combo2`, `a_allocator`).

---

## 5. Kết Luận (Final Verdict)

- **QA PRO v4.0 VERDICT:** **✅ QA PASSED (`10/10` Layers GREEN — Sẵn sàng commit checkpoint & tiếp tục vận hành Cloud Train)**.
