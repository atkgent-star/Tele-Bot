# 🛡️ QA PRO REPORT v4.0 — DinhSo Sprint 62 Phase 2 (Regime v2.8 + Safety & Hygiene)

> **Mục tiêu (Metadata):** Báo cáo kiểm định chất lượng 10 tầng theo chuẩn Institutional Quality Gate v4.0 (sau khi khắc phục 5 fixture test phụ thuộc thời gian `2026-11-29`, đồng bộ pattern contract `AC-S62-08`, và tối ưu bộ nhớ `leakage_scan.py` chống OOM).

- 📅 **Thời gian hoàn tất:** `2026-11-29T00:22:00+07:00`
- 🔬 **Phạm vi:** Sprint 62 Phase 2 (`T-62-01..06`, `T-62-08`, `T-62-11`, `T-62-12`); nhánh `E-62A` (`T-62-07`, `T-62-09`, `T-62-10`) giữ nguyên trạng thái `DEFERRED (POC-v2 NO-GO)`
- 📄 **Contract:** [requirement-contract-sprint62-champion-refresh-regime.json](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract-sprint62-champion-refresh-regime.json) (`v1.2` — `19` ACs: `12` Active, `7` Deferred `E-62A`)

---

## 📊 Bảng Tổng Hợp Scorecard 10 Tầng

| Layer | Nội Dung Kiểm Tra | Status | Bằng Chứng Thực Thi (Execution Evidence) |
|:---|:---|:---:|:---|
| **L0** | Reality Audit (Code thật + Invariants) | ✅ | Đọc `base_stream_trainer.py`, `model_inference.py`, `dynamic_leverage_policy.py`, `partition_manifest.json`, `hub_client.py`: `EMBARGO_DAYS=30`, Two-Tier Gate + DSR, `get_vault_cutoff_date() == "2026-09-30"`, `resolve_model_pca_encoder`, Drawdown Circuit Breaker `10% / 20% / 30%` |
| **L1** | Contract Source Verification | ✅ | Đọc `requirement-contract-sprint62-champion-refresh-regime.json`: `19` ACs (`12` Active Phase 2 + Safety/Hygiene, `7` Deferred `E-62A` theo POC-v2 NO-GO) |
| **L2** | Environment & `py_compile` | ✅ | `18/18` file Python trong phạm vi Sprint 62 compile exit `0` |
| **L3** | Security & Cloud Payload Guard | ✅ | `0` tracked secret files trên `2,766` file git; `_package_dataset()` tạo `dinhso_core.zip = 46.49 MB` (`< 500 MB`), `927` entries, `models_champion = 34` files, `bad_champ_count = 0`, `bad_leak_count = 0` |
| **L4** | Unit & Negative Path Testing | ✅ | `test_sprint62_champion_refresh_and_regime.py`: **8/8 PASS**; 4 negative paths (`empty_df`, `NaN/Inf` trong `rx_*`, fail-closed `NaN cb_min_dist`, unfitted `MarketRegimeCodebook`) PASS |
| **L5** | Interface Contract Testing | ✅ | 4 sidecar registries đồng bộ `_regime_codebook.joblib` (đã vá `candidate_harvester.py:L496`) + `validate_live_preprocessing()` SHA256 verify OK |
| **L6** | End-to-End Smoke Test (Data thật) | ✅ | Nạp `cache/regime_stats_12d_MB.parquet` (`3,771` rows), kiểm `regime_dim_12..15`, fit & reload `MarketRegimeCodebook` (đã vá `@property is_fitted_` tại `regime_codebook.py:L60`), chạy `ml_inference_runner --dry-run --force` (`infer_date=2026-11-29`) PASS |
| **L7** | Performance & Latency SLA | ✅ | Chạy 20 vòng lặp E2E (`_append_regime_cross_interactions` + `transform_distance` + L1 Gate): **Median = 8.669 ms**, **p95 = 12.101 ms** (`< 200 ms` SLA) |
| **L8** | Contract Compliance | ✅ | **12/12 Active ACs PASSED**, `7/7` ACs `E-62A` giữ trạng thái `DEFERRED_E62A_POC_NOGO` |
| **L9** | UI DOM & Frontend Build Gate | ✅ | Frontend `vitest` (`test:gate`): **6 files / 21 tests PASSED**; `vite build`: **2,375 modules built in 4.18s** (`0` error) |
| **L10** | Full Regression Guard | ✅ | `pytest tests/unit -q`: **509 passed, 1 skipped (`0 failed`)**; `leakage_scan.py`: **PASS 6/6** (`377,100` rows × `261` cols, `max_abs_corr=0.00611`); `taxonomy_guard.py --no-heal`: **PASS**; `catboost_info_exists = False` |

---

## 🛠️ Các Lỗi Đã Phát Hiện & Khắc Phục Trong Chu Kỳ QA Pro

1. **Bug Production phát hiện ở L5/L6:**
   - [regime_codebook.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/regime_codebook.py#L60): Bổ sung `@property is_fitted_` giúp `base_stream_trainer.py` nhận diện đúng trạng thái đã fit của `MarketRegimeCodebook`.
   - [candidate_harvester.py](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py#L496): Bổ sung `'_regime_codebook.joblib'` vào `meta_suffixes` của nhánh local `_find_weights_file()`.
2. **Tối ưu bộ nhớ ở L10 (`leakage_scan.py`):**
   - [leakage_scan.py](file:///e:/GrowMindset/Dinh%20so/src/scripts/leakage_scan.py#L209): Chuyển `_check_feature_target_corr()` từ cấp phát ma trận `float64` toàn phần (`457 MiB` gây `_ArrayMemoryError` trên `377,100` rows) sang tính tương quan Pearson từng cột (`< 5 MB`), giữ nguyên toán học & kết quả `PASS 6/6`.
3. **Cô lập 5 fixture test phụ thuộc ngày `2026-11-29`:**
   - [test_council_hardening_failure_paths.py](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_council_hardening_failure_paths.py) & [test_promotion_service.py](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_promotion_service.py): Dùng `_fresh_as_of()` thay `"2026-09-30"` vượt ngưỡng 60 ngày và cô lập `SessionLocal` vào SQLite tạm `council_isolated.db`.
   - [test_ml_forensic_remediation_v2.py](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_ml_forensic_remediation_v2.py#L2122): Kiểm chứng `QM-Time > 0` trên train window `df_tr` và tổng 3 global Time engines `> 0` trên `day_inf` (vì ngày `2026-11-29` Kỳ Môn tự nhiên có 0 số).

---

## 🧹 Archive Optuna & Cloud Payload Guard

- **Archive Optuna DB (`src/scripts/reset_ml_memory.py --execute`):** Đã chuyển `optuna_wfo_m1_match2.db`, `m2`, `m3` (`10.9 MB`) + `evolution_cemetery.jsonl` vào `.abi_cache/tmp/ml_memory_archive_20261129_000128/`; xóa 3 DB cũ khỏi `models/` và reset cemetery.
- **Cloud Payload (`_package_dataset()`):** `dinhso_core.zip = 46.49 MB` (`< 500 MB`), `models_champion = 34` files, `0` `.jsonl`/`.db`/vượt `50 MB`.

---

## 🎯 Kết Luận

- **Verdict:** ✅ **QA PASSED (10/10 Layers)** — Đủ điều kiện thực hiện `/release v2.18.0`.
