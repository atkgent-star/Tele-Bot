# QA Pro Verification Report — Sprint 63 (`M2 (m2_match2)` Revival & `CausalRollingConfidenceGate`)

> **Metadata / Mục tiêu cốt lõi:** Báo cáo kiểm định chất lượng 10 tầng (`/qa-pro` v4.0) cho **Sprint 63** (`M2 (m2_match2)` Revival, `CausalRollingConfidenceGate`, Multi-Hit Settlement Parity, `CIOConfidenceAdvisor`, Next-Gen M2 Search Space & Optuna Cloud Guard), làm cơ sở phát hành **`v2.19.0`** và mở khóa đợt huấn luyện Cloud GPU mới cho `m2_match2`.
>
> **Links:** [PRD §13](../planning/prd.md) · [Sprint 63 Plan](../stories/sprint63-m2-rolling-confidence-gate-plan.md) · [Sprint 63 Tasks](../plans/sprint63-m2-rolling-gate-tasks.md) · [Release Notes v2.19.0](../releases/RELEASE_NOTES_v2.19.0.md)

- **Date / Thời gian:** `2026-11-30`
- **Target Version:** `v2.19.0` (từ baseline `v2.18.0` / commit `4849398`)
- **Final Verdict / Kết luận:** **PASS (10/10 Layers Verified — Ready for Release `v2.19.0` & M2 Cloud Dispatch)**

---

## 1. 10-Layer Institutional QA Pro Scorecard

| Tầng (Layer) | Hạng mục kiểm định | Lệnh / Công cụ kiểm chứng | Kết quả quan sát (Observed) | Trạng thái |
|---|---|---|---|---|
| **L0** | Invariants & Domain Rules | `qa_pro_verify_sp63.py` | `vault_cutoff_date=2026-10-02`, `cb_tiers_ok=True`, `cemetery_version=s63_v29_m2_rolling_gate`, `valid_schemas_count=8`, `catboost_info_at_root=False` | ✅ PASS |
| **L1** | Codebase Cleanliness & Hygiene | `git status -s` & non-SP63 diff review | Các thay đổi sạch sẽ đúng phạm vi Sprint 63 (`rolling_confidence_gate.py` 539 dòng + `leakage_scan.py` QA fix); `logs/partition_audit.log` khôi phục sạch trước commit | ✅ PASS |
| **L2** | Static Compile & Taxonomy | `python -m py_compile` (10 files) & `tools/taxonomy_guard.py --no-heal` | `PY_COMPILE_EXIT=0` trên 10/10 file; `taxonomy_guard.py` exit `0` (9 cảnh báo từ ngữ không chặn trong tài liệu nghiên cứu/story) | ✅ PASS |
| **L3** | Security & Cloud Payload Guard | Git secret scan & `hub_client._package_dataset()` | `tracked_files=2773`, `bad_secrets=0`; `dinhso_core.zip = 46.5 MB` (`< 500 MB`, `948` entries, `models_champion` copy `39` file, bỏ qua `7` file cấm, `bad_champ_count=0`, `rolling_gate_leaks=0`) | ✅ PASS |
| **L4** | Sprint 63 Targeted Unit Suite | `pytest tests/unit/test_sprint63_m2_rolling_gate.py -v` | `25 passed` trước bổ sung regression test + bao gồm 1 test hồi quy mới (`test_leakage_scan_legacy_m2_compat_shim` = 26 test đạt trong L10) | ✅ PASS |
| **L5** | Schema & Real Feature Compatibility | `ml_inference_runner.py --dry-run` & `v2.7_m2_pure` inspection | `v2.7_m2_pure=43` cột (`10 ASTRO_CORE` restored); `--dry-run` exit `0`, `[M2-COMPAT-SHIM] 95 cột (time=90, pca=5)`, `pf_mb_x7_m2_match2.mode=SHADOW`, `production_safe=True`, `effective_stake=0.0` | ✅ PASS |
| **L6** | End-to-End Inference & 90d Parity | `run_m1_m2_inference` (`2026-11-29`) & `90d` Audit | `m2_status=PENDING`, `picks=["51"]`, `gate_mode=rolling_2gate`, `submode=sniper_2gate`, `tier=T2`, `r_p1=55.0`, `r_raw_gap12=83.33`; M1/M3 byte-identical | ✅ PASS |
| **L7** | Inference Latency SLA | `qa_pro_verify_sp63.py` (20-loop M2 compat + rolling gate) | `median=2.237 ms`, `p95=3.221 ms` (`< 100 ms` SLA) | ✅ PASS |
| **L8** | Contract ACs & Zero-Leakage Scan | `pre_qa_verify_sprint63.py` & `src/scripts/leakage_scan.py` | **27/27 Contract ACs VERIFIED**; `leakage_scan.py` **PASS 6/6** (`rows=377200, cols=261, max_abs_corr=0.006112, models=6` sau khi vá compat shim M2) | ✅ PASS |
| **L9** | Frontend Quality Gate & Build | `npm run test:gate` & `npm run build` (`src/frontend_app`) | `vitest`: `6 files / 21 tests passed` (exit `0`); `vite build`: `2375 modules` in `2.97s` (build lại lần cuối cùng `v2.19.0`) | ✅ PASS |
| **L10** | Full Unit Regression Suite | `pytest tests/unit -q --tb=short` | **`535 passed, 1 skipped`** (`214.02s`, exit `0`) sau bản vá cuối | ✅ PASS |

---

## 2. Phát hiện & Khắc phục trong quá trình QA Pro (Bugs Found & Fixed)

1. **`src/scripts/leakage_scan.py` (`champion_schema_compatibility` FAIL cho legacy `M2 win_15`):**
   - **Triệu chứng / Root Cause:** Khi `MB_m2_match2_win_15_0129_m2_match2` được khôi phục vào `models_champion/` & `cache/holdout_results.json`, `leakage_scan.py` gọi `prepare_champion_dmatrix_frame()` nhưng chưa áp dụng SSoT `apply_m2_legacy_time_compat_shim()`, dẫn tới báo thiếu 90 cột `m2_<hash>_{BZ,MH,QM}-Time_*` (`missing_non_pca`).
   - **Khắc phục:** Bổ sung lời gọi `apply_m2_legacy_time_compat_shim(work, fnames, fill_pca=False)` vào `prepare_champion_dmatrix_frame()` trong [`src/scripts/leakage_scan.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/leakage_scan.py) và thêm unit test hồi quy `test_leakage_scan_legacy_m2_compat_shim` trong [`tests/unit/test_sprint63_m2_rolling_gate.py`](file:///e:/GrowMindset/Dinh%20so/tests/unit/test_sprint63_m2_rolling_gate.py).
   - **Kết quả sau sửa:** `leakage_scan.py` ánh xạ đúng `90` cột legacy M2 và đạt `PASS 6/6` trên cả `6/6` model Active/Shadow (`M1/M2/M3`), giữ nguyên fail-closed với model thiếu cột không thuộc legacy shim.

---

## 3. Ranh giới an toàn & Hạng mục chuyển tiếp (Boundaries & Deferred)

- **Không ảnh hưởng Champion đang Live:** Champion `M1` (`572`/`588`), `M3` (`207`/`215`) và chính sách tắt `top2`/`combo2` hoàn toàn giữ nguyên (`byte-identical`).
- **Shadow Pilot & Deferred Items:** `T-63-10` (30-Day Shadow Pilot) giữ trạng thái `BACKLOG` để chạy song song theo lịch quay thực tế; hiển thị badge tier `Rolling Gate` trên UI/Telegram (`CR1-F1`/`CR1-F2`) đã được tách sang Sprint 64 theo đúng phạm vi đã phê duyệt.
