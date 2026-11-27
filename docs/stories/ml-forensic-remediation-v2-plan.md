# ML Forensic Remediation v2 — Code-Ready Master Plan & QA Checkpoints

> **Metadata (Dockit Standard)**
> - **Document ID:** `ml-forensic-remediation-v2-plan`
> - **Sprint ID:** `ml-forensic-remediation-v2`
> - **Target Objective (Mục tiêu cốt lõi):** Kế hoạch triển khai chi tiết dạng **code-ready** để xử lý triệt để toàn bộ **44 lỗi P0/P1/P2 (Bug, Break, Gap, Data Leakage)** đã kiểm chứng qua 13 nhánh model (`M1`, `M2`, `M3`, `M4`, `M8`, `A_Allocator`, `Portfolios`), đi kèm bộ **5 QA Checkpoints (`CP-0` → `CP-FINAL`)**, **24 tasks nguyên tử** và **Requirement Contract cho `/qa-pro` v4.0**.
> - **Created At:** `2026-11-21`
> - **Status:** `v2.1 — COUNCIL_REVIEWED, READY_FOR_APPROVAL` (Superpowers Hard-Gate: chưa chỉnh sửa mã nguồn cho đến khi user duyệt kế hoạch). Khi nội dung task nội tuyến mâu thuẫn với **Section 1.3 Council Addendum**, **Addendum thắng**.
> - **Related Documents (Internal Links):**
>   - [per-model-deep-forensic-analysis-20261121.md](../analysis/features/per-model-deep-forensic-analysis-20261121.md)
>   - [ml-e2e-deep-forensic-analysis-20261121.md](../analysis/features/ml-e2e-deep-forensic-analysis-20261121.md)
>   - [ml-forensic-remediation-v2-tasks.md](../plans/ml-forensic-remediation-v2-tasks.md)
>   - [requirement-contract-ml-forensic-remediation-v2.json](../planning/requirement-contract-ml-forensic-remediation-v2.json)
>   - [no-trade-recovery-action-plan.md](./no-trade-recovery-action-plan.md)

---

## 1. Feature Overview & Architectural Invariants

### 1.1 Technical Scope (English — For AI Agent)
- **Goal:** Eliminate all P0/P1 Data Leakage, Live Serving crashes/corruptions, Training/Outer-Gate settlement mismatches, Cloud Train sharding/packaging failures, and Portfolio execution deadlocks across all 13 model streams (`m1..m3_{match2,top2,combo2}`, `m3_center_*`, `m4_top2`, `m8_consensus`, `a_allocator`, `PF_MB_{x7,x2,pa3}`).
- **Non-Negotiable Invariants:**
  1. **Zero Data Leakage (`INV-LEAK`):** Strictly no target column in `X`, no same-day `T` result in rolling/history features (`center_freq_30d`), no same-day intraday MN/MT skew when Live runs pre-17:30, no in-sample overlap in 90d Sandbox Audit (`window_start > max(trained_at, harvested_at)`), no same-window `p_abs` calibration reuse, no Vault consumption in Final Retrain, and no in-sample L1 scoring for L2 (`combo2`/`m8`).
  2. **Single Source of Truth Settlement (`INV-SETTLE`):** `match2` uses multi-hit payout (`raw_hit_count` / `Counter`) consistently across Inner CV, Outer Gate Tier 1, Tier 2 Vault, and Sandbox Audit; `combo2` and `top2` strictly use `ONCE_PER_DAY` binary settlement.
  3. **Fail-Closed Serving & Grading (`INV-SAFE`):** `NO_TRADE` (`total_cost == 0`) MUST NEVER be graded as `"WIN"`; stale `latest.json` MUST NEVER grade past dates; `ComboMeta` `NO_TRADE` MUST NEVER be overwritten by L1 fallback; `SHADOW`/`QUARANTINED` components MUST NEVER enter LIVE portfolio orders.
  4. **Cloud Payload Guard (`INV-CLOUD`):** Payload `< 500 MB`, hard cap `< 50 MB/file`, zero `.jsonl`/`.db`, balanced round-robin sharding, zero duplicate shard execution.
  5. **Taxonomy & Regression Gate (`INV-QA`):** `tools/taxonomy_guard.py --no-heal` MUST exit `0` with `[PASS]`; all unit/regression tests and `/qa-pro` Layer 1–6 gates MUST be `100% GREEN`.

### 1.2 Tóm Tắt Nghiệp Vụ & Phân Đợt Triển Khai (Vietnamese — For Developers)

| Epic / Wave | Tên Đợt Triển Khai | Mức Ưu Tiên | Số Tasks | Cổng QA Bắt Buộc | Mục tiêu Đạt Được |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **E-FOR-01 (Wave 0)** | Stop-Bleeding, Live Safety & Cloud Dispatch Hygiene | **P0** | 7 (`F0-01..F0-07`) | **`CP-0`** | Chặn ngay sai lệch Live/DB/Grading (`infer_date=None`, chấm `NO_TRADE=WIN`, ghi đè `ComboMeta`, mở lại `PF_MB_x2/pa3` an toàn, sửa chia Shard CGH, restart services) |
| **E-FOR-02 (Wave 1)** | Zero Data Leakage & P0 Training Unblock | **P0** | 8 (`F1-01..F1-08`) | **`CP-1`** | Triệt tiêu 100% rò rỉ dữ liệu (`center_freq_30d`, `is_top3_center`, MN/MT skew, Audit overlap, Final Retrain Vault), gỡ tắc WFO multi-hit (`-13.9% EV`), `combo2` PR-AUC gate, `feature_weights` M2/M3, backfill 115 ngày `hit_count=-1` |
| **E-FOR-03 (Wave 2)** | Architecture Parity, `ComboMeta` Audit, `M8` & `A_Allocator` Revival | **P1** | 5 (`F2-01..F2-05`) | **`CP-2`** | Hỗ trợ `ComboMeta` 8-feature trong `RealityGapEvaluator`, bỏ dummy `num % 3` & siết regularization `top2`/`Hierarchical`, sửa `joblib.load` + OOF + binary target cho `M8`, sửa Fake CPCV + `oos_audit_summary.parquet` + Circuit Breaker cho `A_Allocator` |
| **E-FOR-04 (Wave 3)** | Feature Hygiene, `M4` Sniper Prep & Full E2E Certification | **P1/P2** | 4 (`F3-01..F3-04`) | **`CP-3` + `CP-FINAL`** | Dọn 78 cột rác M2 + 5 cột trùng M3 + job rác `cache_m3_top_parquet`, sửa `regime_dim_4..12`, nối `Top2Marginalizer` + RAM `float32` cho `m4_top2`, viết bộ test `test_ml_forensic_remediation_v2.py` & chạy `/qa-pro` 6 tầng |

---

### 1.3 Council Review Addendum (v2.1 — 2026-11-21)

> **Thành phần hội đồng & phạm vi thực tế:** 4 reviewer được triệu tập. **Quant Risk (devil's advocate)** hoàn thành báo cáo đầy đủ. **3 reviewer còn lại (ML Correctness, Live Safety, Cloud/QA Contract) dừng vì hết quota subagent (429)**, nên tổng hợp viên đã tự chạy kiểm chứng trực tiếp trên mã nguồn cho các mục trọng yếu của họ (call-site `run_allocator`, luồng status grading, `SCHEMA_VERSION`, sharding CGH, payload guard, signature portfolio, danh sách test bị ảnh hưởng, chế độ inference của `center_freq_30d`). Các mục **chưa được kiểm chứng đầy đủ** được đánh dấu `VERIFY-FIRST` và bắt buộc có test/đọc code trước khi sửa.

#### 1.3.1 Bản ghi phát hiện & xử lý

| ID | Mức | Nguồn | Phát hiện (bằng chứng) | Xử lý trong v2.1 |
| :-: | :-: | :--- | :--- | :--- |
| **AMD-01** | **BLOCKER** | Quant Risk | Chưa có Single Source of Truth cho settlement `match2`: live `grading_engine.py:306-309` dùng multi-hit (`times * m2_payout`), Inner CV multi-hit, **Outer Gate nhị phân**, **Sandbox Audit nhị phân và gắn nhãn `ONCE_PER_DAY`**; `promotion_gate.py:196` bắt `settlement_version == ONCE_PER_DAY` cho mọi model; `prize_contract.py` + test Q1 chỉ nói về combo2. Hướng đúng: multi-hit cho `match2`, `ONCE_PER_DAY` cho combo2/top2. | Thêm `F1-04a` (hợp đồng settlement theo stream + `promotion_gate` nhận version theo stream) và `F1-04b` (audit lại toàn bộ champion `match2` vì version cũ bị stale). Thêm bước **người dùng xác nhận quy tắc trả thưởng** (mục 1.3.3). |
| **AMD-02** | **BLOCKER** | Tổng hợp viên (đọc `grading_engine.py:363`) | Patch F0-02 gốc đặt `is_win=None`, nhưng L363 là `status = "WIN" if is_win else "LOSE"` → `NO_TRADE` bị chấm **LOSE**. Đồng thời patch gốc đổi `>= 0.0` thành `> 0.0`, **mâu thuẫn contract cũ `AC-AALL-008`** (`net_pnl >= 0.0`). Ngoài ra DB 60 ngày cho thấy status `NO_TRADE` vẫn tồn tại đúng (156 dòng), tức bug "NO_TRADE=WIN" **chưa được tái hiện bằng dữ liệu**. Việc nhân ×1000 cho nhánh fallback cũng **chưa kiểm chứng** đơn vị nhánh `targets`. | Viết lại F0-02: dùng cờ `is_no_trade`, giữ `>= 0.0`, gán status tường minh. **Test-first:** phải có test tái hiện (a_allocator `PENDING` với `targets` rỗng) trước khi sửa; đơn vị VND chỉ sửa nhánh nào test chứng minh lệch (`VERIFY-FIRST`). |
| **AMD-03** | **BLOCKER** | Quant Risk | Nguy cơ không còn model LIVE: `match2` LIVE chỉ còn 3 model; `combo2` hầu như hết LIVE; `m2_*` đã quarantine; DB 60 ngày: `PF_MB_x7` 17W/24L, `m3_match2` 5W/33L, `m1_combo2` 4W/42L, `m4_top2` 0W/30L. Đổi feature còn làm champion cũ (train 09/2026) có nguy cơ lệch schema khi suy luận. | Thêm `F0-00` (đóng băng + baseline + backup, kể cả repo CGH nằm ngoài workspace), chính sách **blackout** (mục 1.3.4), kill-switch, và kiểm tra tương thích `feature_names` của champion cũ trước khi deploy thay đổi feature. |
| **AMD-04** | **MAJOR** | Quant Risk + tổng hợp viên | F2-05 quarantine `win_215_0120` có thể loại champion duy nhất có OOS sạch; quy tắc nguồn sự thật giữa `holdout_results.json` (572_0205: −71.5M, FAIL) và `_audit.json` (+2.57M) chưa có; `207_0421` vắng trong `holdout_results.json`. | Đổi sang `SHADOW`; thêm **quy tắc ưu tiên nguồn** (audit v2 mới nhất theo `bundle_hash` là chuẩn, `holdout_results.json` được sinh lại từ audit, mâu thuẫn xử lý bằng audit lại, không sửa tay); tiêu chí gỡ shadow ở mục 1.3.4. |
| **AMD-05** | **MAJOR** | Tổng hợp viên (`feature_cache.py:44,63-64`) | Hằng số đúng là `SCHEMA_VERSION = "v2.5_wfo"` (tự xóa toàn bộ cache khi lệch), không phải `CACHE_SCHEMA_VERSION`. | Đã sửa F1-03. Thêm `F1-R0` (chẩn đoán feature chết/`regime_dim` **trước** rebuild) và `F1-R1` (rebuild đúng một lần). |
| **AMD-06** | **MAJOR** | Quant Risk + tổng hợp viên | Kế hoạch tuyến tính 4 wave làm Cloud Train bị chặn đến cuối Wave 3. Nhiều task không ảnh hưởng stream đang chọn (`m1/m3_match2`, `m1/m3_combo2`, `a_allocator`): `F1-01`/`F1-02` chỉ tác động dữ liệu 3D/center (không dùng bởi `m1/m3_match2` 2D), `F3-02` (`m4_top2` đã disabled), `F2-03` (M8 không nằm trong `selected_models`), các phần M2 (đã quarantine toàn bộ). | Tách **Release-1** (match2 `m1/m3` + `PF_MB_x7`), **Release-2** (combo2 + allocator), **Release-3/Backlog** (3D/center, M8, M4, M2). Chi tiết 1.3.2. |
| **AMD-07** | **MAJOR** | Tổng hợp viên (grep) | Patch portfolio chỉ nêu `pa_x7`; thực tế `pa_x2` (L110) và `pa_current` (L145) cùng đọc `m4_top2` mode; executor gọi `pa_x7(get_top_k_fn, comp_modes)` tại L208/210 và **không truyền `stake_table`**. | Mở rộng F0-04: áp cùng cơ chế cho `pa_x2`, `pa_current`; executor truyền `manifest["stake_table"]`; tham số mới có giá trị mặc định để không phá caller cũ. |
| **AMD-08** | **MAJOR** | Quant Risk | `m4_top2` đã `disabled` nhưng DB vẫn có 30 LOSE; `m2_*` quarantined vẫn sinh signal → cơ chế disable/quarantine **không chặn suy luận**. | Thêm `F0-08`: loader bỏ qua model nằm trong `_disabled_models`/`quarantined` (trừ `shadow_models`). |
| **AMD-09** | **MAJOR** | Tổng hợp viên (grep test) | Test hiện có sẽ bị ảnh hưởng: `tests/test_portfolio_spec.py`, `tests/test_portfolio_executor.py`, `tests/unit/test_no_trade_recovery_gates.py`, `tests/unit/test_cloud_train_and_allocator_hardening.py` (có tham chiếu `center_freq_30d`), `tests/test_ml_recovery_wave4_inference_allocator.py` (gọi positional `run_allocator("MB", x, "2026-11-19")` — vẫn tương thích với patch F0-01). **Không có test nào cho `GradingEngine`.** | Mỗi task phải cập nhật test liên quan **cùng commit**; thêm bộ test mới cho grading; chạy baseline test trước khi sửa (`F0-00`). |
| **AMD-10** | **MINOR** | Quant Risk | Thang chi phí khác nhau: lệnh portfolio `contracts=1` = 23,000 VND, trong khi vé audit `match2` = 115,000 VND (×5). | DoD và baseline phải nêu hệ số quy đổi; không so PnL portfolio với PnL champion trực tiếp. |
| **AMD-11** | **MINOR** | Tổng hợp viên (`api.py:255-258`) | CGH chia `n_trials` cho `workers` sau khi chia model; nếu giới hạn `workers = min(workers, len(models))` thì phải đặt **trước** dòng chia `n_trials`. Repo CGH nằm ngoài workspace. | F0-06: đặt clamp trước L255, backup `api.py` vào freeze folder, kiểm tra tổng ngân sách mỗi model. |
| **AMD-12** | **MINOR** | Tổng hợp viên (`inference` L1853-1873) | Chế độ inference của `center_freq_30d` dùng tracker cuối vòng (chỉ quá khứ) → **khớp** với bản vá causal; bản vá chỉ làm train khớp inference. | Giữ F1-01 (chuyển Release-3), thêm test khớp `mode="train"` với `mode="inference"`. |
| **AMD-13** | **MAJOR** | Khoảng trống chưa được kiểm chứng (3 reviewer mất quota) | Chưa kiểm chứng: (a) F1-05 chia val 60/40 khi chỉ có ~181 ngày (nguy cơ quá ít mẫu); (b) F1-06 đổi `feature_weights` ảnh hưởng warm-start; (c) `F1-03` biến `date_lag1` có sẵn tại điểm gọi `safe_bleed_over_inject` cho ngày inference; (d) payload guard có cho `cache/oos_audit_summary.parquet` lên Kaggle. | Mỗi mục thành bước `VERIFY-FIRST` trong task tương ứng (xem 1.3.5); chưa được coi là đã đúng. |

#### 1.3.2 Phân phối lại theo Release (31 task)

| Release | Phạm vi | Task | Điều kiện kết thúc |
| :---: | :--- | :--- | :--- |
| **R1** (bắt buộc trước Cloud Train đầu tiên) | `m1_match2`, `m3_match2`, `PF_MB_x7`, an toàn live | `F0-00` `F0-01` `F0-02*` `F0-03` `F0-04*` `F0-05` `F0-06*` `F0-07` `F0-08` · `F1-R0` `F1-03*` `F1-04a` `F1-04*` `F1-04b` `F1-06*` `F1-08` `F2-05*` · `F1-R1` `F3-03` `F3-04` `R1-CT` | `CP-0` → `CP-R1a` → `CP-R1b` → `CP-R1-SHADOW` |
| **R2** | `m1_combo2`, `m3_combo2`, `a_allocator` | `F1-05` `F2-01` `F2-02` `F2-04` | `CP-R2` (chỉ làm sau khi R1 có champion L1 mới, vì combo2 phụ thuộc điểm L1 OOF) |
| **R3 / Backlog** | 3D/center, `m4_top2`, `m8_consensus`, M2 | `F1-01` `F1-02` `F1-07` `F2-03` `F3-01` `F3-02` | `CP-R3` (mỗi mục chỉ bật lại khi stream được đưa lại vào `selected_models`) |

`*` = nội dung task đã được sửa theo Council; xem 1.3.6.

#### 1.3.3 Xác nhận quy tắc trả thưởng `match2` (Đã chốt — `2026-11-21 11:25`)
- **Quyết định chính thức của người dùng:** *"với match 2 ra bao nhiêu lần đc trả bấy nhiêu lần."*
- **Single Source of Truth đã khóa:**
  - `match2` → **`MULTI_HIT_PER_NUMBER`** (mỗi số xuất hiện `k` lần trong 27 giải được trả `k × match2_payout`, khớp hoàn toàn với live `grading_engine.py:306-309` và Inner CV `base_stream_trainer.py:1055`).
  - `combo2` & `top2` → **`ONCE_PER_DAY`** (thanh toán nhị phân tối đa 1 lần/ngày).
- **Trạng thái cổng `F1-04a` / `F1-04`:** **ĐÃ MỞ KHÓA** — sẵn sàng triển khai đồng bộ 4 nơi (`Inner CV`, `Outer Gate Tier 1`, `Tier 2 Vault`, `RealityGapEvaluator`) + cập nhật `promotion_gate.py:196`.

#### 1.3.4 Chính sách chuyển tiếp, DoD và kill-switch (bổ sung bắt buộc)

**Blackout policy:** nếu sau R1 có 0 champion LIVE hợp lệ thì hệ thống ở trạng thái `NO_TRADE` fail-closed (chấp nhận được), phát cảnh báo Telegram mỗi ngày, và **không hạ ngưỡng DoD để ép có model**. Thời hạn blackout tối đa 14 ngày; quá hạn thì quay lại hội đồng quyết định, không tự động cho model yếu chạy.

**Tiêu chí gỡ `SHADOW` / promote LIVE (mỗi champion `match2`):**
1. Cửa sổ audit thuần OOS: `window_start > max(trained_at, harvested_at)`, `in_sample_overlap_days == 0`.
2. ≥ 90 ngày OOS, ≥ 60 lệnh, `net_pnl > 0` theo `MULTI_HIT_PER_NUMBER`, hit-rate ≥ breakeven + 2 điểm % (breakeven `115/400 = 28.75%` theo từng lần hit).
3. `MaxDD ≤ 25%` vốn yêu cầu; Vault 120 ngày không âm; `p_abs` hiệu chuẩn trên cửa sổ **tách riêng** khỏi cửa sổ audit.
4. ≥ 14 ngày shadow forward, `net_pnl` shadow ≥ 0.
5. Quy tắc nguồn: audit v2 mới nhất theo `bundle_hash` là chuẩn; `holdout_results.json` được sinh lại từ audit.

**Kill-switch chuyển tiếp (`KILL_SWITCH_CUM_DD`):** tổng drawdown lũy kế portfolio > 3,000,000 VND **hoặc** 10 ngày thua liên tiếp → `NO_TRADE` toàn bộ; stake cap 1 contract; cấm LIVE champion có `holdout net_pnl < 0` trong khi chỉ sandbox dương (phải audit lại để thống nhất nguồn).

**Baseline trước khi sửa (`F0-00`):** xuất CSV từ `table_model_signals` 60 ngày theo `model_name × status` (số lệnh, `actual_pnl`), kèm hệ số quy đổi đơn vị (AMD-10), lưu `.abi_cache/tasks/ml-forensic-v2-baseline.json`.

**Post-train audit checklist (`R1-CT`, script `src/scripts/post_train_audit.py`):**
1. `feature_names` đúng schema, không chứa cột mục tiêu. 2. Quét tương quan feature–target ngày `T` ≈ 0. 3. Cửa sổ audit sau `trained_at`. 4. `settlement_version` đúng theo stream. 5. Payload `< 500 MB`, 0 file `.jsonl`/`.db`, 0 file `> 50 MB`. 6. Suy luận lại 5 ngày cũ cho kết quả xác định. 7. `holdout_results.json` ↔ `trade_champions.json` ↔ `_audit.json` đồng bộ hash. 8. So sánh với baseline. 9. Shadow N ngày rồi mới promote.

#### 1.3.5 Các bước `VERIFY-FIRST` (chưa kiểm chứng, bắt buộc làm trước khi sửa)
- **F1-05:** đếm số mẫu val thực tế; nếu tập chọn `top_k` sau khi chia nhỏ hơn 10 ngày hoặc ít hơn 30 lệnh thì dùng expanding-window `n_splits` thay vì chia 60/40 cố định.
- **F1-06:** xác nhận hành vi khi warm-start (code hiện bỏ qua feature weights khi `existing_model` có sẵn) và đo tác động lên top gain bằng 1 vòng smoke train.
- **F1-03:** xác nhận biến `date_lag1` trong phạm vi gọi `safe_bleed_over_inject` (`feature_engineer.py:1393`) và xử lý ngày inference khi `current_idx` ở cuối danh sách.
- **F2-04:** xác nhận `hub_client.py:190+` có sao chép `cache/oos_audit_summary.parquet` lên Kaggle hay loại trừ (đọc bộ lọc `cache/`), và notebook Cell 2 có copy `cache/`.
- **F0-02:** viết test tái hiện lỗi trước khi sửa; xác nhận đơn vị nhánh `targets` (VND hay kVND) bằng một ngày dữ liệu thật.

#### 1.3.6 Task mới và task đã sửa

**`F0-00` — Baseline, đóng băng và backup (làm đầu tiên).**
```powershell
$ts = Get-Date -Format "yyyyMMdd_HHmm"; $bk = ".abi_cache/tmp/freeze_$ts"
New-Item -ItemType Directory -Force $bk | Out-Null
Copy-Item config/trade_champions.json,cache/holdout_results.json,cache/cio_confidence_thresholds.json,autotrain_config.json,payout_config.json $bk
Copy-Item "models_champion/*_audit.json","models_champion/*_threshold.json","models_champion/PF_MB_*_portfolio.json" $bk
Copy-Item "E:\GrowMindset\Cloud GPU Hub\hub\api.py" "$bk\cgh_api.py.bak"
git diff > "$bk\wip_uncommitted.patch"; git tag "pre-forensic-v2-$ts"
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_cloud_train_and_allocator_hardening.py tests/unit/test_no_trade_recovery_gates.py tests/test_portfolio_spec.py tests/test_portfolio_executor.py tests/test_ml_recovery_wave4_inference_allocator.py -q 2>&1 | Tee-Object "$bk\baseline_tests.txt"
```
Ghi chú: `git tag` chỉ đánh dấu `HEAD`, không chứa thay đổi chưa commit, nên bắt buộc lưu `wip_uncommitted.patch`. Xuất baseline DB theo mục 1.3.4. **AC:** thư mục freeze có đủ file, `baseline_tests.txt` lưu trạng thái xanh/đỏ hiện tại.

**`F0-02*` — GradingEngine (đã sửa theo AMD-02).** Ba thay đổi: (1) khớp ngày chính xác khi đọc `a_allocator_{date}.json`, không đọc `latest.json` cho ngày quá khứ; (2) cờ `is_no_trade` → `status="NO_TRADE"`, `actual_pnl=0.0`, giữ `>= 0.0` cho phần còn lại; (3) M8 combo theo số chân (`len(parts)`) thay vì chuỗi tên model. Test tái hiện đi trước: tạo `a_allocator` `PENDING` với `targets` rỗng và khẳng định status cuối là `NO_TRADE`.

**`F0-04*` — Portfolio (đã mở rộng theo AMD-07).**
```python
# src/strategy/portfolio/portfolio_spec.py — áp dụng cho pa_x7, pa_x2, pa_current
def _is_inactive_mode(component_modes, key):
    return (component_modes or {}).get(key, "LIVE") in ("SHADOW", "DISABLED", "PAUSED", "SUSPENDED")

def pa_x7(get_top_fn, component_modes=None, stake_table=None):   # tham số mới có mặc định
    ...
# src/strategy/portfolio/portfolio_executor.py:208-210
comp_orders = pa_x7(get_top_k_fn, comp_modes, manifest.get("stake_table"))
```
Cập nhật `tests/test_portfolio_spec.py`, `tests/test_portfolio_executor.py`, `tests/unit/test_no_trade_recovery_gates.py` trong cùng commit.

**`F0-06*` — CGH sharding (đã sửa theo AMD-11).** Đặt `workers = min(workers, len(models_list))` và `models_per_shard = [models_list[i::workers] for i in range(workers)]` **trước** khối chia `n_trials`/`timeout_seconds` (`api.py:255-262`). Backup `api.py` đã nằm trong `F0-00`. **AC:** `11` model / `5` worker → kích thước `[3,2,2,2,2]`, hợp = đúng 11 model, 0 trùng; tổng ngân sách mỗi model không giảm so với trước.

**`F0-08` — Chặn suy luận model đã disable/quarantine (AMD-08).** Trong `load_m1_m2_models` và `run_combo_meta_inference`, bỏ qua mọi model nằm trong `_disabled_models` hoặc `quarantined` của `config/trade_champions.json`, trừ model nằm trong `shadow_models` (vẫn suy luận, ghi DB gắn tag `[SHADOW]`, không vào lệnh portfolio/Telegram). **AC:** sau một ngày chạy, `table_model_signals` không phát sinh dòng mới cho `m4_top2` và `m2_*`.

**`F1-R0` — Chẩn đoán feature chết trước rebuild (AMD-05).** Xác định `regime_dim_4..12` (`last60_std == 0`) và `is_in_news`, `tiet_khi_*` là hành vi thật hay lỗi pipeline; **chỉ sửa nếu là lỗi**, vì mọi thay đổi feature phải gom vào một lần rebuild. Kết quả ghi vào `docs/analysis/features/feature-dead-columns-diagnosis-20261121.md`.

**`F1-04a` — Hợp đồng settlement theo stream (AMD-01).**
```python
# src/data/prize_contract.py (thêm)
SETTLEMENT_MULTI_HIT = "MULTI_HIT_PER_NUMBER"
SETTLEMENT_ONCE_PER_DAY = "ONCE_PER_DAY"

def settlement_version_for_stream(stream: str) -> str:
    s = (stream or "").lower()
    return SETTLEMENT_MULTI_HIT if "match2" in s else SETTLEMENT_ONCE_PER_DAY

def settle_match2_day(selected, draw_numbers, payout, cost) -> dict:
    from collections import Counter
    c = Counter(str(n).zfill(2) for n in draw_numbers)
    hits = sum(int(c.get(str(n).zfill(2), 0)) for n in selected)
    return {"bets": len(selected), "hits": hits, "payout": hits * payout, "cost": len(selected) * cost}
```
Dùng chung cho `grading_engine`, `reality_gap_evaluator`, `base_stream_trainer` (Tier 1/Tier 2/Inner CV), `audit_champion_gene`. Sửa `src/mlops/promotion_gate.py:196` (và `model_registry.py`, `audit_hub_service.py` nếu có kiểm tra tương tự) thành `audit.get("settlement_version") == settlement_version_for_stream(stream)`. **AC:** số `"42"` về 2 lần → `hits=2`, thưởng `2×payout` ở cả 4 nơi; combo2/top2 vẫn 1 lần/ngày; promotion gate chấp nhận version đúng theo stream.

**`F1-04*`** dùng `settle_match2_day` thay cho các đoạn tự đếm; **bổ sung** khóa `raw_hit_count` vào bản ghi `oos_log_gene` tại `base_stream_trainer.py:2390` (hiện có biến cục bộ ở L2381 nhưng chưa chắc có trong log).

**`F1-04b` — Audit lại champion `match2`.** Sau `F1-04a/04`, mọi `_audit.json` `match2` cũ có `settlement_version` lệch nên bị stale. Chạy lại `audit_champion_gene` cho `572_0205`, `207_0421`, `215_0120`, sinh lại `holdout_results.json` từ audit, ghi lại baseline mới.

**`F1-06*`:** chỉ áp dụng M1 và M3 trong R1 (M2 hoãn sang R3); loại cột trùng `m3_key`/`m3_key_current` (giữ `_current`).

**`F2-05*`:** thực hiện theo AMD-04: thêm khóa `shadow_models` vào `config/trade_champions.json`, `ModelRegistry` hiểu khóa này, chuyển `win_215_0120` sang shadow, dọn file trùng `(1).json`, dời file quarantine ra khỏi gốc `models_champion/`, dời 35 file `a_allocator_YYYYMMDD.json` vào `.abi_cache/tmp/legacy_allocator_archive/` (Cloud đã có bộ lọc ngoại lệ nên dọn không gây mất dữ liệu).

**`F1-R1` — Rebuild cache 10Y đúng một lần.** Sau khi `F1-R0`, `F1-03`, `F1-06` chốt: đổi `SCHEMA_VERSION` → `"v2.6_causal"`, build lại ma trận, chạy quét rò rỉ (tương quan feature–target ≈ 0, `mn_*`/`mt_*` khớp `T-1`, không cột mục tiêu trong `X`). Trước khi rebuild: **kiểm tra champion cũ vẫn suy luận được** với schema mới (so `feature_names` model với cột mới; nếu lệch thì giữ cache v2.5 riêng cho champion cũ đến khi champion mới qua shadow). Đo và ghi thời gian rebuild thực tế (chưa có số liệu trong repo).

**`R1-CT` — Cloud Train đợt 1.** Chỉ `m1_match2` và `m3_match2`, `n_trials`/`max_hours` đặt theo thời gian đo ở `F1-R1`; chạy `post_train_audit.py` (mục 1.3.4); shadow 14 ngày; quyết định LIVE ở `CP-R1-SHADOW`.

#### 1.3.7 Checkpoint cập nhật

| Checkpoint | Thời điểm | Điều kiện Go / No-Go | Rollback |
| :---: | :--- | :--- | :--- |
| **`CP-0`** | Sau `F0-*` | Test `F0` + test hiện có không đỏ thêm so với `baseline_tests.txt`; taxonomy `[PASS]`; `:8888`/`:8090` HTTP 200; `a_allocator_latest.json` có `date` hợp lệ; DB không còn dòng mới của `m4_top2`/`m2_*`; grading trả `NO_TRADE` đúng | `git checkout` từng file + khôi phục từ `freeze_*` |
| **`CP-R1a`** | Sau `F1-R0..F1-08`, `F2-05`, trước rebuild | Test settlement 4 nơi khớp; audit overlap = 0; Final Retrain không dùng Vault; kiểm tra champion cũ tương thích schema; **người dùng đã xác nhận quy tắc trả thưởng** | Revert từng file; chưa chạm cache |
| **`CP-R1b`** | Sau `F1-R1` + `R1-CT` | `post_train_audit.py` 9/9; payload hợp lệ; so baseline | Khôi phục cache v2.5 + champion cũ |
| **`CP-R1-SHADOW`** | Sau ≥ 14 ngày shadow | Đạt tiêu chí 1.3.4; ngược lại giữ `NO_TRADE` (không hạ ngưỡng) | Giữ shadow/`NO_TRADE` |
| **`CP-R2` / `CP-R3`** | Sau R2/R3 | Test tương ứng + taxonomy + smoke train 1 vòng | Revert theo module |

---

### 1.4 Addendum v2.2 (2026-11-21 — R1-CT Code-vs-Docs Remediation & Zero-Hardcode Principle)

> **Cơ sở cập nhật:** Kiểm toán đối chiếu Code-vs-Docs sau phiên Cloud Train 4h `R1-CT` (`master_20261121_074509_xgboost_optuna_wfo_v1`) và quyết định kiến trúc của người dùng ngày `2026-11-21 23:00`. Chi tiết triển khai code-ready nằm tại kế hoạch con: [r1-ct-remediation-plan.md](./r1-ct-remediation-plan.md).

| ID | Nội dung cập nhật / Sửa tài liệu | Lý do & Quyết định đã chốt |
| :-: | :--- | :--- |
| **B1** | **Nguyên tắc ZERO Hardcode số lượng vị thế chọn (`thr_pct`)** — hủy bỏ yêu cầu khóa cứng `thr_pct ∈ [95, 99]` trong `F2-02` (`L714`). | Người dùng quy định số lượng vị thế chọn hoàn toàn do champion/ML tự quyết định theo hiệu quả giao dịch thực. Thay bằng sửa bug gốc trong `_evaluate_gene_on_daily_results()` (`R1-ML-01`): ngày thua tính theo `day_net_pnl <= 0` (không phải `day_hits == 0`) + hàm `fitness` bất biến với `kelly_fraction → 0.001`. |
| **B2** | **Khóa cứng Tier-2 Vault Hard-Gate (`pnl_vault >= 0`)** — loại bỏ nhánh Soft-Gate `-1.5σ` & nới streak `× 1.5` trong `base_stream_trainer.py`. | Khớp tuyệt đối Section 1.3.4 (*"Vault 120 ngày không âm"*) và Sprint 48/53; chặn lỗi thả `win_3161` lỗ `-1,543k` trên Vault qua Gate (`R1-ML-03`). |
| **B3** | **Chốt Phương án 2 — Đồng bộ Hierarchical trong cả Inner CV (`match2`)** + kéo `F2-02*` lên đợt `R1b` trước Cloud Train #2. | Giữ kiến trúc `HierarchicalStreamTrainer` cho `match2`, đồng bộ `_inner_cv()` chạy đúng `HierarchicalWrapper` khớp 100% Outer Gate & Final Retrain, trả `val_micro_pr_auc`, siết regularization cây `max_depth ∈ [2, 3]` + `min_child_weight ∈ [10, 50]`, bỏ dummy `num % 3` trên `top2`, sửa 3 dead hooks (`R1-ML-02`). |
| **B4** | **Single-Source `vault_cutoff` động (`forward WFO`) + xoay `partition_manifest.json`**. | Chấm dứt lệch 3 tháng giữa WFO (`2026-07-24`) và Final Retrain (`2026-04-18`) (`R1-ML-04`). |
| **OPS** | **Khắc phục vận hành MLOps (`R1-OPS-01..03`)** trước khi train lại. | Tắt `post_promote_hook` trong Kaggle container, lọc `hub_client.py` chỉ ingest candidate mới từ `latest_champion_marker.json`, nâng cấp `daily_champion_auditor.py` sang v2 `RealityGapEvaluator`, và áp `AMD-04` (`audit > holdout`) trực tiếp trong `report_mlops_v2_top10.py`. |

## 2. Code-Ready Task Specifications (bản gốc 24 task — đọc kèm Section 1.3 & Section 1.4)

---

### EPIC E-FOR-01 — Wave 0: Stop-Bleeding, Live Safety & Cloud Dispatch Hygiene (P0)

#### Task `F0-01`: Fix `run_allocator()` Argument-Swap Overwriting `infer_date = None`
- **Linked Bug:** `BUG-AALL-DATE` (`a_allocator` P0)
- **User Story:** Là hệ thống vận hành, tôi muốn `run_allocator(proba_dict, infer_date=infer_date)` bảo toàn đúng `infer_date`, để `cache/a_allocator_latest.json` không bao giờ ghi `"date": null` và stale-date guard hoạt động chuẩn.
- **Target File:** `src/pipeline/model_inference.py:1470-1478`
- **Code-Ready Patch:**
```python
# BEFORE (src/pipeline/model_inference.py:1470-1478)
def run_allocator(region_or_proba_dict, proba_dict=None, infer_date=None):
    """Chạy suy luận A_Allocator 2.0 (Autonomous Swarm Commander - Sprint 51 & 52)"""
    if isinstance(region_or_proba_dict, str):
        region = region_or_proba_dict
    else:
        region = "MB"
        infer_date = proba_dict
        proba_dict = region_or_proba_dict

# AFTER (Code-Ready)
def run_allocator(region_or_proba_dict, proba_dict=None, infer_date=None):
    """Chạy suy luận A_Allocator 2.0 (Autonomous Swarm Commander - Sprint 51 & 52)"""
    if isinstance(region_or_proba_dict, str):
        region = region_or_proba_dict
    else:
        region = "MB"
        # Preserve keyword infer_date; only use positional 2nd arg if string date passed (Giữ nguyên keyword infer_date)
        if infer_date is None and isinstance(proba_dict, str):
            infer_date = proba_dict
        proba_dict = region_or_proba_dict
```
- **Acceptance Criteria (`AC-FOR-001`):** Gọi `run_allocator(proba_dict, infer_date="2026-11-21")` ghi `"date": "2026-11-21"` vào `cache/a_allocator_latest.json` (không phải `null`); gọi `run_allocator("MB", proba_dict, "2026-11-21")` và `run_allocator(proba_dict, "2026-11-21")` đều giữ đúng `infer_date`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_01_run_allocator_preserves_infer_date" -v
```

---

#### Task `F0-02`: Fix `GradingEngine` (`NO_TRADE != WIN`, Strict Date Match, VND Unit Parity, M8 `combo3/4` Payout)
- **Linked Bugs:** `BUG-GRADE-ALL`, `BUG-GRADE-M8` (`a_allocator` P0, `m8_consensus` P1)
- **Target File:** `src/strategy/grading_engine.py:202-238, 285-315`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/strategy/grading_engine.py:223-237 (Strict date match; NEVER read latest.json for past dates)
if not targets:
    alloc_cache_paths = [
        f"cache/a_allocator_{date_str.replace('-', '')}.json",
        "cache/a_allocator_latest.json",
    ]
    for acp in alloc_cache_paths:
        if os.path.exists(acp):
            try:
                with open(acp, "r", encoding="utf-8") as acf:
                    candidate = json.load(acf)
                    # Strictly require exact date match — never cross-day grade via latest.json (Bắt buộc khớp ngày)
                    if str(candidate.get("date") or "") == str(date_str):
                        targets = candidate.get("targets", {})
                        break
            except Exception:
                pass

# PATCH 2 — src/strategy/grading_engine.py:285-315 (Unit parity VND + NO_TRADE status, NEVER WIN when total_cost == 0)
else:
    _K_TO_VND = 1000.0
    for p in preds:
        p_str = str(p).strip()
        if not p_str:
            continue
        if "-" in p_str:
            parts = [x.strip().zfill(2) for x in p_str.split("-") if x.strip()]
            c_k = len(parts)
            c_cost = float(payouts.get(f"combo{c_k}_cost", 50.0)) * _K_TO_VND
            c_payout = float(payouts.get(f"combo{c_k}_payout", 500.0 if c_k == 2 else (2000.0 if c_k == 3 else 5000.0))) * _K_TO_VND
            total_cost += c_cost
            if actual_lo and all(cn in actual_lo for cn in parts):
                total_reward += c_payout
        elif len(p_str) == 3:
            t3_cost = float(payouts.get("top3_cost", 10.0)) * _K_TO_VND
            t3_payout = float(payouts.get("top3_payout", 4000.0)) * _K_TO_VND
            total_cost += t3_cost
            if actual_top3 and p_str in actual_top3:
                total_reward += t3_payout
        else:
            m2_cost = float(payouts.get("match2_cost", 115.0)) * _K_TO_VND
            m2_payout = float(payouts.get("match2_payout", 400.0)) * _K_TO_VND
            total_cost += m2_cost
            p2 = p_str.zfill(2)
            times = actual_lo.count(p2) if actual_lo else 0
            if times > 0:
                total_reward += times * m2_payout

# ⚠️ SUPERSEDED bởi AMD-02 (Council): patch cũ `is_win=None` làm status rơi vào nhánh "LOSE" ở L363. Dùng cờ is_no_trade.
net_pnl = total_reward - total_cost
is_no_trade = (total_cost <= 0.0)      # khởi tạo is_no_trade=False ở đầu mỗi vòng signal
is_win = (net_pnl >= 0.0)              # GIỮ >= 0.0 cho portfolio-level (contract AC-AALL-008); chỉ no-trade bị loại
# L362-363 (đoạn gán chung) đổi thành:
#   if is_no_trade: signal.actual_pnl = 0.0; signal.status = "NO_TRADE"
#   else:           signal.actual_pnl = net_pnl; signal.status = "WIN" if is_win else "LOSE"

# PATCH 3 — M8 combo_3 / combo_4 per-ticket payout resolution by combo leg count (len(parts))
# Inside is_m8_combo branch: resolve combo{k}_cost & combo{k}_payout from len(parts) in {2, 3, 4} instead of model_name string!
```
- **Acceptance Criteria (`AC-FOR-002`):** (a) `total_cost == 0` ghi trạng thái `NO_TRADE` (không phải `WIN`); (b) file `a_allocator_latest.json` ngày khác không bao giờ được nạp để chấm ngày quá khứ; (c) nhánh fallback trả đơn vị VND đồng nhất với nhánh `targets`; (d) M8 `combo_3`/`combo_4` chấm đúng payout `combo3`/`combo4`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_02_grading_engine" -v
```

---

#### Task `F0-03`: Fix `ComboMeta` `NO_TRADE` Overwrite & Exclude `ComboMeta` from L1 `load_m1_m2_models`
- **Linked Bug:** `BUG-CB2-OVERWRITE` (`m1_combo2`/`m3_combo2` P0)
- **Target Files:** `src/scripts/ml_inference_runner.py:593-606`, `src/pipeline/model_inference.py:858-895`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/pipeline/model_inference.py (in load_m1_m2_models):
# Skip any champion whose _threshold.json has architecture == "ComboMeta" or is_pair_bet_mode == True
# so ComboMeta 8-feature models NEVER enter L1 100-number inference or pollute B2_Calibrator/A_Allocator.
if _is_combo_meta_model(champ_path):
    logger.info(f"[LOAD-SKIP] Bỏ qua ComboMeta {champ_path} khỏi L1 inference (xử lý riêng ở Phase 4.6).")
    continue

# PATCH 2 — src/scripts/ml_inference_runner.py:593-606:
combo_written = set()
try:
    combo_results = run_combo_meta_inference(infer_date)
    if isinstance(combo_results, dict):
        # Include ALL keys handled by run_combo_meta_inference (including NO_TRADE) so L1 never overwrites them!
        # (Giữ toàn bộ key đã xử lý kể cả NO_TRADE để Phase 5 không ghi đè bằng rác L1)
        combo_written = set(combo_results.keys())
    elif combo_results:
        combo_written = {
            f"{r.get('module')}_{r.get('stream')}"
            for r in combo_results
            if isinstance(r, dict) and r.get("module") and r.get("stream")
        }
except Exception as e:
    logger.warning(f"Lỗi Combo Meta Inference: {e}")
    combo_results = {}
```
- **Acceptance Criteria (`AC-FOR-003`):** Model `architecture=="ComboMeta"` không bao giờ bị nạp vào `run_m1_m2_inference()`; khi `run_combo_meta_inference()` trả `{"m1_combo2": []}` (`NO_TRADE`), `combo_written` chứa `"m1_combo2"` nên `save_all_signals_to_db` không ghi đè.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_03_combo_meta_no_overwrite" -v
```

---

#### Task `F0-04`: Harden `PortfolioExecutor`, `portfolio_spec.py` (`SHADOW` + `quarantined` + Per-Branch Degrade) & Fix `PF_MB_x2`/`PF_MB_pa3` + `dinhso_engine` Snapshot
- **Linked Bugs:** `BUG-PF-01`, `BUG-PA-X7-SHADOW`, `BUG-ENGINE-SNAP` (`a_allocator`/`m2_match2`/`m2_combo2` P0/P1)
- **Target Files:** `src/strategy/portfolio/portfolio_spec.py:70-108`, `src/strategy/portfolio/portfolio_executor.py:108-145, 225-238`, `src/dinhso_engine.py:665-678`, `models_champion/PF_MB_x2_portfolio.json`, `models_champion/PF_MB_pa3_portfolio.json`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/strategy/portfolio/portfolio_spec.py:74-103 (Respect SHADOW on ALL components & stake_table)
def _is_inactive_mode(component_modes, key):
    return (component_modes or {}).get(key, "LIVE") in ("SHADOW", "DISABLED", "PAUSED", "SUSPENDED")

def _safe_top(get_top_fn, component_modes, primary_key, fallback_key, k):
    if not _is_inactive_mode(component_modes, primary_key):
        res = get_top_fn(primary_key, k)
        if res:
            return res
    if fallback_key and not _is_inactive_mode(component_modes, fallback_key):
        return get_top_fn(fallback_key, k) or []
    return []

# Inside pa_x7(..., stake_table=None):
m1_nums = set(_safe_top(get_top_fn, component_modes, "m1_combo2", "m1_match2", 2))
m2_nums = set(_safe_top(get_top_fn, component_modes, "m2_combo2", "m2_match2", 4))
m3_nums = set(_safe_top(get_top_fn, component_modes, "m3_combo2", "m3_match2", 2))
...
cb2_stake = float((stake_table or {}).get("combo2_stake_vnd", 23000.0))
if cb2_stake > 0 and t1_cb1 and t1_cb2 and t1_cb1[0] != t1_cb2[0]:
    cb2_orders.append((t1_cb1[0], t1_cb2[0], cb2_stake))

# PATCH 2 — src/strategy/portfolio/portfolio_executor.py:121-143:
# (a) Cross-check config/trade_champions.json quarantined set -> force prod_safe = False if cand_id in quarantined!
# (b) Per-branch graceful degradation (Task 2.6): if at least 1 LIVE component is prod_safe, downgrade unhealthy
#     LIVE component to effective_mode="DEGRADED_SHADOW" (stake=0) instead of killing entire portfolio, unless
#     ZERO LIVE components are safe (then effective_mode = "NO_TRADE").
# (c) Update PF_MB_x2_portfolio.json & PF_MB_pa3_portfolio.json: set resolve_from_registry=True on LIVE components
#     and required_mode="SHADOW" for quarantined combo2 until clean ComboMeta champions pass audit.
# (d) In src/dinhso_engine.py:674: call save_daily_component_snapshot(infer_date, proba_dict) BEFORE run_all_portfolios_inference(infer_date).
```
- **Acceptance Criteria (`AC-FOR-004`):** (a) `pa_x7` không lấy phiếu từ `m2_match2` khi `mode="SHADOW"` và tạo `0` lệnh combo2 khi `combo2_stake_vnd=0.0`; (b) `get_portfolio_status` gắn `prod_safe=False` với mọi model trong `trade_champions.json:quarantined`; (c) degrade từng nhánh hoạt động khi ≥1 component LIVE khỏe và fail-closed `NO_TRADE` khi 0 component khỏe; (d) `dinhso_engine.py` gọi `save_daily_component_snapshot` trước `run_all_portfolios_inference`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_04_portfolio" -v
```

---

#### Task `F0-05`: Protect Production `holdout_results.json` in `scripts/m8_integration_test.py` & Stop Unconditional `run_m8_phase()`
- **Linked Bug:** `BUG-M8-SAFETY` (`m8_consensus` P1)
- **Target Files:** `scripts/m8_integration_test.py:40-72`, `src/dinhso_engine.py:666-670`, `src/scripts/ml_inference_runner.py:608-610`
- **Code-Ready Patch:**
  - `scripts/m8_integration_test.py`: Dùng `tempfile.TemporaryDirectory()` cho mock `holdout_results.json`, tuyệt đối không ghi đè `cache/holdout_results.json` production!
  - `dinhso_engine.py:668` & `ml_inference_runner.py:609`: Chỉ gọi `run_m8_phase(...)` khi `"m8_consensus"` nằm trong `selected_models` của `config/trade_champions.json` (và artifact tồn tại).
- **Acceptance Criteria (`AC-FOR-005`):** `scripts/m8_integration_test.py` không ghi vào `cache/holdout_results.json`; `ml_inference_runner.py` và `dinhso_engine.py` tôn trọng `trade_champions.json:selected_models` cho `m8_consensus`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_05_m8_safety" -v
```

---

#### Task `F0-06`: Fix CGH Balanced Sharding (`hub/api.py:244-254`), Remove `m4_top2`/`m3_center_*` from Cloud Config & Remove Offline `pip install fastparquet`
- **Linked Bugs:** `BUG-SHARD-01`, `BUG-CFG-01`, `BUG-NB-01` (P0/P1/P2)
- **Target Files:**
  - `E:\GrowMindset\Cloud GPU Hub\hub\api.py:244-254`
  - `autotrain_config.json:24-35, 38-51`
  - `src/mlops/hub_client.py:400-430` (`STAGE1_BASE_MODELS`)
  - `cloud_train_pipeline.ipynb` Cell 1 (synced to `E:\GrowMindset\Cloud GPU Hub\registry\templates\xgboost_optuna_wfo_v1.ipynb`)
- **Code-Ready Patch:**
```python
# PATCH — E:\GrowMindset\Cloud GPU Hub\hub\api.py:244-254 (Balanced Round-Robin Sharding — NO duplicate full-list fallback!)
models_list = shard_params.get("selected_models", [])
models_per_shard = []
if models_list and isinstance(models_list, list) and len(models_list) > 1 and workers > 1:
    effective_workers = min(workers, len(models_list))
    workers = effective_workers
    # Balanced round-robin distribution (Chia đều vòng tròn, không bao giờ có shard rỗng hay trùng lặp)
    models_per_shard = [models_list[i::workers] for i in range(workers)]
else:
    workers = 1
    models_per_shard = [models_list]
```
- **Config Patch:**
  - `autotrain_config.json`: Bỏ `"m4_top2"` khỏi `cloud_train.selected_models`; bỏ `"m3_center_top3"`, `"m3_center_match3"`, `"m4_top2"` khỏi active local `models` cho tới khi hoàn thành Wave 3.
  - `src/mlops/hub_client.py`: Gỡ `"m3_center_top3"`, `"m3_center_match3"` khỏi `STAGE1_BASE_MODELS`.
  - `cloud_train_pipeline.ipynb` Cell 1: Bỏ `pip install -q fastparquet` (dùng sẵn `pyarrow`), sync template sang CGH.
  - Backup & reset `models/optuna_wfo_m4_top2.db` (chứa float overflow `3.52e14`) sang `.abi_cache/tmp/`.
- **Acceptance Criteria (`AC-FOR-006`):** Chia `11` models / `5` workers cho đúng `[3, 2, 2, 2, 2]` với **0 trùng lặp** và union = đúng 11 models; `autotrain_config.json` không chứa `m4_top2` trong `cloud_train.selected_models`; Cell 1 không chứa `pip install -q fastparquet`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_06_cgh_sharding_and_config" -v
```

---

#### Task `F0-07`: Restart `uvicorn` (`:8888`) & Cloud GPU Hub (`:8090`) to Load All Hotfixes
- **Linked Bug:** `BUG-SVC-01` (P1)
- **Execution Command:** Stop stale PID `523788` (`uvicorn`) and PID `520392` (`hub.api`), start fresh background daemons, verify `GET http://127.0.0.1:8888/api/health` (or `/api/pipeline/cloud_status`) and `GET http://127.0.0.1:8090/health` return HTTP 200.
- **Acceptance Criteria (`AC-FOR-007`):** Cả 2 backend trả HTTP 200 với thời gian khởi động sau bản vá.

---

### ✅ CHECKPOINT `CP-0` (Wave 0 Exit Gate — Bắt buộc PASS trước khi sang Wave 1)
- [ ] `pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_" -v` → **100% PASSED**
- [ ] `pytest tests/unit/test_cloud_train_and_allocator_hardening.py tests/unit/test_no_trade_recovery_gates.py -v` → **100% PASSED**
- [ ] `python tools/taxonomy_guard.py --no-heal` → **`[PASS]`**
- [ ] Kiểm tra trực tiếp `GET http://127.0.0.1:8888/api/pipeline/cloud_status` & `http://127.0.0.1:8090/health` → **HTTP 200**
- [ ] Dry-run `run_allocator` ghi `"date"` là chuỗi `YYYY-MM-DD` (không phải `null`)

---

### EPIC E-FOR-02 — Wave 1: Zero Data Leakage & P0 Training Unblock (P0)

#### Task `F1-01`: Fix Same-Day Target Leakage in `center_freq_30d` (3D & Center Builders)
- **Linked Bug:** `BUG-LEAK-3D-01` (`m4_top2`, `m3_center_*`, `m3_top3`, `m3_match3` P0)
- **Target File:** `src/strategy/feature_engineer.py:1755-1792` AND `src/strategy/feature_engineer.py:2419-2454`
- **Code-Ready Patch:**
```python
# BEFORE (BOTH L1757-1790 AND L2421-2453 — LEAKS TODAY'S is_hit!)
is_hit = 1 if c_str in center_hits_today else 0
center_tracker[c_str]["history"].append(is_hit)
if len(center_tracker[c_str]["history"]) > 30:
    center_tracker[c_str]["history"].pop(0)
stats_for_today[c_str] = {
    "center_gan": center_tracker[c_str]["gan"],
    "center_freq_30d": sum(center_tracker[c_str]["history"]),
}
if is_hit:
    center_tracker[c_str]["gan"] = 0
else:
    center_tracker[c_str]["gan"] += 1

# AFTER (Code-Ready — STRICT CAUSAL T-1: Record features FIRST, update tracker AFTER!)
# 1. Record strictly causal stats using ONLY past days < T (Ghi đặc trưng từ quá khứ < T trước)
stats_for_today[c_str] = {
    "center_gan": center_tracker[c_str]["gan"],
    "center_freq_30d": sum(center_tracker[c_str]["history"]),
}
# 2. Update tracker AFTER recording day T features (Cập nhật trạng thái sau khi ghi ngày T)
is_hit = 1 if c_str in center_hits_today else 0
center_tracker[c_str]["history"].append(is_hit)
if len(center_tracker[c_str]["history"]) > 30:
    center_tracker[c_str]["history"].pop(0)
if is_hit:
    center_tracker[c_str]["gan"] = 0
else:
    center_tracker[c_str]["gan"] += 1
```
- **Acceptance Criteria (`AC-FOR-008`):** Unit test với chuỗi 5 ngày giả lập xác nhận `center_freq_30d` ngày `T` chỉ bằng tổng `is_hit` các ngày `< T` (bằng `0` ở ngày đầu tiên dù ngày `T` có hit) và khớp 100% giữa `mode="train"` và `mode="inference"`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_01_center_freq_30d_causal" -v
```

---

#### Task `F1-02`: Exclude `is_top3_center` & `match3_center_hits` from `meta_cols` + Respect `get_min_pnl_to_promote()` + Fix Center Payout
- **Linked Bugs:** `BUG-LEAK-CENTER-01`, `BUG-MIN-PNL-BYPASS`, `BUG-CENTER-PAYOUT` (`m3_center_*` P0)
- **Target Files:** `src/strategy/trainers/base_stream_trainer.py:425-431, 2587-2589`, `payout_config.json:9-10, 15-16`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/strategy/trainers/base_stream_trainer.py:425-431
meta_cols = [
    'date', 'number', 'is_inference', 'year', 'draw_year', 'calendar_year',
    'match_2_hits', 'match_2_hits_next_3_days', 'is_top_2',
    'match_3_hits', 'is_top_3', 'combo_2_hits', 'combo_3_hits',
    'm8_consensus_hits', 'number_3d', 'center', 'last2',
    'is_top3', 'match3_hits',
    'is_top3_center', 'match3_center_hits',  # Prevent 100% direct target leakage (Chặn target lọt vào X)
]

# PATCH 2 — src/strategy/trainers/base_stream_trainer.py:2587-2589
min_pnl_promote = float(self.get_min_pnl_to_promote())
tier1_pass = (
    pnl_10y > min_pnl_promote
    and max_dd_10y <= limit_dd
    and max_l_streak_10y <= limit_l_streak
    and dsr_pass
)
```
- **Payout Fix (`payout_config.json`):** Hiệu chỉnh `center_top3_payout` về mức 1-digit (`10.0` cost / `90.0` payout thay vì `4000.0`) và `center_match3` phản ánh đúng 1-digit auxiliary (hoặc đánh dấu `auxiliary_only: true`).
- **Acceptance Criteria (`AC-FOR-009`):** `get_features()` loại bỏ 100% `is_top3_center` & `match3_center_hits`; `TrainerCenterTop3` (`min_pnl=+inf`) không bao giờ vượt `tier1_pass`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_02_center_meta_cols_and_min_pnl" -v
```

---

#### Task `F1-03`: Fix Intraday MN/MT Same-Day Bleed-Over Train-Serve Skew
- **Linked Bug:** `BUG-BLEED-01` (`m1_match2`, `m1_top2`, `m2_*`, `m3_*` P0)
- **Target Files:** `src/strategy/feature_engineer.py:1365-1398`
- **Code-Ready Patch:**
```python
# BEFORE: reads draw_dict_mn.get(date_str, {}) (same-day T — always 0.0 when Live runs before 16:15/17:15!)
# AFTER: Strictly shift bleed-over to date_lag1 (T-1) so Train, Sandbox 90d, and Pre-16:15 Live have 100% distribution parity!
# (Dịch chuyển Bleed-over sang T-1 để đồng nhất tuyệt đối giữa Train, Sandbox và Live trước 16:15)
draw_mn = draw_dict_mn.get(date_lag1, {}) if (region_code == "MB" and date_lag1) else {}
draw_mt = draw_dict_mt.get(date_lag1, {}) if (region_code == "MB" and date_lag1) else {}
```
- **Note (đã sửa theo Council AMD-05):** Hằng số đúng là `SCHEMA_VERSION` tại `src/data/feature_cache.py:44` (hiện `"v2.5_wfo"`, L63-64 tự xóa toàn bộ cache khi lệch). Đổi thành `"v2.6_causal"`. **Chỉ bump MỘT LẦN** sau khi chốt toàn bộ thay đổi feature của Release-1 (xem task `F1-R0` và `F1-R1`), để không rebuild 10Y hai lần.
- **Acceptance Criteria (`AC-FOR-010`):** Feature `mn_dau_*`/`mt_dau_*` ngày `T` khớp đúng kết quả MN/MT ngày `T-1` ở cả `mode="train"` và `mode="inference"`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_03_bleed_over_t_minus_1" -v
```

---

#### Task `F1-04`: Unify Multi-Hit Settlement for `match2` Across Inner CV, Outer Gate Tier 1, Tier 2 Vault & `RealityGapEvaluator`
- **Linked Bugs:** `BUG-WFO-01` (`-13.9% EV` killing 41 positive trials), `BUG-SETTLE-01` (3-way mismatch) — P0
- **Target Files:** `src/strategy/trainers/base_stream_trainer.py:2380-2470`, `src/strategy/reality_gap_evaluator.py:655-657, 734-764`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/strategy/trainers/base_stream_trainer.py:2410-2420 (Outer Gate Tier 1)
_is_match_stream = "match" in self.stream_name.lower() and "combo" not in self.stream_name.lower()
_daily_eval = {}
for _r in oos_log_gene:
    if _r["allocated"]:
        _d = _r["date"]
        if _d not in _daily_eval:
            _daily_eval[_d] = {"bets": 0, "hits": 0}
        _daily_eval[_d]["bets"] += 1
        if _is_match_stream:
            # Preserve exact multi-hit count (0, 1, 2, 3...) matching Inner CV L1055 (Bảo toàn multi-hit)
            _daily_eval[_d]["hits"] += int(_r.get("raw_hit_count", 1 if _r["hit"] else 0))
        elif _r["hit"]:
            _daily_eval[_d]["hits"] += 1

# PATCH 2 — src/strategy/trainers/base_stream_trainer.py:2456-2469 (Outer Gate Tier 2 Vault)
for pos, orig_idx in enumerate(vault_kept_idx):
    ...
    raw_h_v = int(y_vault_raw.loc[orig_idx])
    if allocated:
        vault_daily_counts[date_str]["bets"] += 1
        if _is_match_stream:
            vault_daily_counts[date_str]["hits"] += raw_h_v
        elif raw_h_v > 0:
            vault_daily_counts[date_str]["hits"] += 1

# PATCH 3 — src/strategy/reality_gap_evaluator.py:656, 735-764 (Sandbox Audit parity for match2)
from collections import Counter
hit_counts_map = Counter(draw["numbers"])
hit_numbers = set(hit_counts_map.keys())
...
# Inside else (Match2):
n_hits = int(hit_counts_map.get(n_str, 0))
hit = n_hits > 0
day_hits += n_hits
t_payout_vnd = float(n_hits * payout * _K_VND_TO_VND)
```
- **Lưu ý quan trọng:** Đảm bảo `oos_log_gene` tại `base_stream_trainer.py:2385-2395` ghi sẵn key `"raw_hit_count": int(raw_hit_count)` vào mỗi bản ghi log.
- **Acceptance Criteria (`AC-FOR-011`):** Với 1 ngày giả lập số `"42"` xuất hiện **2 lần** trong 27 giải, cả Inner CV, Outer Gate Tier 1, Tier 2 Vault và `RealityGapEvaluator` đều tính `hits = 2` và trả thưởng `2 × match2_payout`, trong khi `combo2` & `top2` giữ đúng nhị phân `ONCE_PER_DAY`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_04_match2_multihit_parity" -v
```

---

#### Task `F1-05`: Fix `ComboMetaTrainer` PR-AUC Deadlock (`L168`), Stop `X_val` Reuse & Fix `ModelRegistry` PR-AUC Gate
- **Linked Bugs:** `BUG-CB2-01` (`m1/m2/m3_combo2` P0), `BUG-REG-AUC` (`m1_top2` P1)
- **Target Files:** `src/strategy/trainers/trainer_combo_meta.py:125-175`, `src/mlops/model_registry.py:19, 291`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/strategy/trainers/trainer_combo_meta.py:125-172
from sklearn.metrics import roc_auc_score, average_precision_score

# Split validation fold chronologically: first 60% for early-stopping + top_k selection, last 40% STRICTLY unseen OOS!
# (Tách fold val thành 60% chọn top_k và 40% OOS thuần chống snooping)
val_roc_auc = float(roc_auc_score(y_oos, oos_preds)) if len(np.unique(y_oos)) > 1 else 0.5
val_pr_auc = float(average_precision_score(y_oos, oos_preds)) if len(np.unique(y_oos)) > 1 else 0.0
baseline_rate = float(np.mean(y_oos)) if len(y_oos) > 0 else 0.07
pr_auc_lift = (val_pr_auc / baseline_rate) if baseline_rate > 0 else 0.0

if (
    holdout_pnl > 0
    and (val_roc_auc > 0.51 or pr_auc_lift >= 1.05)
    and len(best_trades) >= min_trades
    and holdout_pnl >= best_holdout_pnl
):
    ...

# PATCH 2 — src/mlops/model_registry.py:291 (Do NOT compare PR-AUC to 0.501 ROC-AUC threshold!)
# Check metric_type or allow explicit roc_auc / pr_auc_lift >= 1.05 for sparse streams (top2, combo2)
```
- **Acceptance Criteria (`AC-FOR-012`):** `ComboMetaTrainer` chấp nhận fold có `val_pr_auc = 0.078` trên baseline `0.070` (`lift = 1.11 >= 1.05`) và `val_roc_auc = 0.54`, đồng thời `top_k` chỉ được chọn trên phần selection split (không snooping trên phần OOS báo cáo PnL).
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_05_combo_meta_prauc_gate" -v
```

---

#### Task `F1-06`: Fix `feature_weights` for M1/M2/M3 (Add `"m2_"`, Stop M3 Dilution, Strip Bazi/Qimen from M1) + Remove Duplicate M3 Columns
- **Linked Bugs:** `BUG M2-3` (P0), `BUG M3-8`, `BUG M3-13` (P1)
- **Target Files:** `src/strategy/trainers/base_stream_trainer.py:433-448, 731-748, 1007-1020`, `src/strategy/feature_engineer.py:1265-1285`
- **Code-Ready Patch:**
```python
# PATCH 1 — src/strategy/trainers/base_stream_trainer.py (Both train() L731-743 AND _inner_cv() L1007-1018)
def _compute_module_feature_weights(self, columns) -> np.ndarray:
    """Module-specific feature weighting without cross-stream dilution (Trọng số đặc trưng tách biệt theo module)."""
    weights = np.ones(len(columns), dtype=float)
    for i, col in enumerate(columns):
        c = str(col).lower()
        if self.module_name == "m1":
            if any(k in c for k in ("gan", "nhip", "shadow", "freq", "trend")):
                weights[i] = 5.0
        elif self.module_name == "m2":
            if c.startswith("m2_") or "bazi" in c or "qimen" in c:
                weights[i] = 10.0
        elif self.module_name == "m3":
            if c.startswith("m3_") or "vltk" in c:
                weights[i] = 10.0
    return weights

# PATCH 2 — src/strategy/feature_engineer.py:1271-1281
# Emit ONLY f"{m3_key}_current" (remove duplicate alias row[m3_key] so no 100%-collinear pair exists for new training).
```
- **Acceptance Criteria (`AC-FOR-013`):** Với `module_name="m2"`, toàn bộ cột `m2_*` nhận trọng số `10.0` (không còn `1.0`); với `module_name="m3"`, chỉ `m3_*`/`vltk` nhận `10.0` (cột `gan`/`bazi` giữ `1.0`); với `module_name="m1"`, `bazi`/`qimen` không còn được boost `10.0`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_06_module_feature_weights" -v
```

---

#### Task `F1-07`: Close 115-Day `hit_count = -1` Hole in `table_user_vltk_signals` & Fix `freshness_guard.py`
- **Linked Bug:** `BUG M2-1` (`m2_match2`/`m2_top2` P0)
- **Target Files:** `src/pipeline/freshness_guard.py:137, 197-205`, plus one-time backfill execution
- **Code-Ready Patch & Data Command:**
  - Trong `freshness_guard.py`: Kiểm tra `COUNT(*) WHERE hit_count = -1 AND date < latest_draw_date` trên toàn bộ bảng (không chỉ 30 ngày), nếu `> 0` gọi `settle_vltk_signals --all` và gọi tiếp `export_to_parquet.py` để đồng bộ `docs/data/table_user_vltk_signals.parquet`.
  - Chạy lệnh backfill 1 lần:
```powershell
& .\.venv\Scripts\python.exe -m src.scripts.settle_vltk_signals --all && & .\.venv\Scripts\python.exe -m src.scripts.export_to_parquet
```
- **Acceptance Criteria (`AC-FOR-014`):** Truy vấn `dinhso.db` và `docs/data/table_user_vltk_signals.parquet` có **0 dòng MB ngày có kỳ quay `2026-06-15..2026-11-20`** còn mang `hit_count = -1`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_07_vltk_settled_zero_hole" -v
```

---

#### Task `F1-08`: Eliminate Sandbox Audit Overlap + Same-Window `p_abs` Leakage + Final Retrain Vault Leakage + `threshold_pct` Priority Bug
- **Linked Bugs:** `BUG-AUDIT-OVL-01`, `BUG-VAULT-RETRAIN`, `BUG-RGE-THR` (`m1_match2`/`m3_match2` P0/P1)
- **Target Files:** `src/strategy/reality_gap_evaluator.py:521, 1536-1550`, `src/strategy/trainers/base_stream_trainer.py:2689-2706`, `src/strategy/cio_confidence_advisor.py:27-69, 191-197`
- **Code-Ready Patch:**
  1. `reality_gap_evaluator.py:521`: Đọc `(gene_data.get("best_gene") or gene_data.get("gene") or {}).get("thr_pct") or gene_data.get("threshold_pct")` (đồng bộ với `db_persistence.py:225`).
  2. `reality_gap_evaluator.py:1536-1550`: Đọc `trained_at` / `harvested_at` / file mtime của model và kẹp cứng `effective_window_start = max(window_start, cutoff_date + 1 day)`; ghi tường minh `"in_sample_overlap_days": 0` và `"strict_oos_start"` vào `_audit.json`.
  3. `base_stream_trainer.py:2689-2706`: Khi Final Retrain, **chỉ fit trên Active Pool (`date < vault_cutoff`)**, KHÔNG tiêu thụ 120 ngày Vault (`df_full` cuối cùng) để đảm bảo post-promote 90d Sandbox Audit hoàn toàn unseen!
  4. `cio_confidence_advisor.py`: Lọc bỏ các model `quarantined`, ghi `champion_id` vào cache, và tách cửa sổ hiệu chuẩn `p_abs` khỏi 30 ngày cuối dùng kiểm định (hoặc dùng OOS Vault riêng).
- **Acceptance Criteria (`AC-FOR-015`):** Audit không bao giờ tính điểm ngày `<= trained_at`; Final Retrain khẳng định `assert_active_pool_only(train_dates, vault_cutoff)`; `reality_gap_evaluator` ưu tiên `best_gene.thr_pct`.
- **Verification Command:**
```powershell
& .\.venv\Scripts\python.exe -m pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f1_08_zero_audit_overlap_and_vault_isolation" -v
```

---

### ✅ CHECKPOINT `CP-1` (Wave 1 Exit Gate — Bắt buộc PASS trước khi chạy Cloud Train hoặc sang Wave 2)
- [ ] `pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_ or test_f1_" -v` → **100% PASSED**
- [ ] Empirical Zero-Leakage Scan trên `build_3digit_dataset` & `_build_center_dataset_base` & `build_dataset`: `center_freq_30d` causal `100%`, `is_top3_center`/`match3_center_hits` vắng mặt khỏi `X`, `mn_*/mt_*` dùng `T-1`, `table_user_vltk_signals` `hit_count=-1` trên ngày đã quay `== 0`
- [ ] Cloud Staging Dry-Run: `dinhso_core.zip` `< 500 MB`, `0` file `.jsonl`/`.db`, `0` file `> 50 MB`
- [ ] `python tools/taxonomy_guard.py --no-heal` → **`[PASS]`**

---

### EPIC E-FOR-03 — Wave 2: Architecture Parity, `ComboMeta` Audit, `M8` & `A_Allocator` Revival (P1)

#### Task `F2-01`: Add Native `ComboMeta` 8-Feature Support in `RealityGapEvaluator` + Out-Of-Fold L1 Score Exporter (`>= 600d`)
- **Linked Bugs:** `BUG-RGE-COMBO`, `BUG-EXPORT-OOF`, `BUG-EXPORT-PCA`, `BUG-CB2-STD` (`m1/m2/m3_combo2` P0)
- **Target Files:** `src/strategy/reality_gap_evaluator.py:1240-1310`, `src/strategy/combo_score_exporter.py:82-240`, `src/strategy/combo_pnl_evaluator.py:36`
- **Code-Ready Spec:**
  1. Trong `RealityGapEvaluator.calculate_candidate_audit()`: Kiểm tra `gene_data.get("architecture") == "ComboMeta"` hoặc `booster.feature_names` là tập con của 8 cột CB2 (`mean_score_a..is_double_head`) → rẽ nhánh gọi `ComboFeatureEngineer.build_cb2_dataset(module_name)` thay vì `_build_feature_matrix_90d()` và chấm đúng bằng `evaluate_combo_pnl` (`ONCE_PER_DAY`)!
  2. Trong `ComboScoreExporter`: Sửa `pca.transform()` chỉ truyền đúng `model_feature_names` (không truyền toàn bộ `num_cols`), từ chối ghi cột có `std < 0.005` (fail-closed thay vì chỉ log warning), và hỗ trợ đọc Out-Of-Fold predictions `>= 600d` từ WFO OOS parquet (thay vì dùng champion final chấm ngược In-Sample 180d!).
  3. Trong `combo_pnl_evaluator.py:36`: Ép `(int(num_a), int(num_b))` để hết chuỗi lỗi `"(np.int64(4), np.int64(38))"`.
- **Acceptance Criteria (`AC-FOR-016`):** `RealityGapEvaluator` chấm thành công model ComboMeta 8-feature (không báo `SCHEMA_DRIFT_MISSING_100%`); `combo_pnl_evaluator` xuất cặp JSON chuẩn `["04", "38"]`; `ComboScoreExporter` truyền đúng schema PCA và chặn cột sập phương sai `< 0.005`.

---

#### Task `F2-02`: Fix `HierarchicalStreamTrainer` Overfit, Remove Dummy `num % 3`, Align `top2` Search Space & Repair Dead Governance Hooks
> [!IMPORTANT]
> **SUPERSEDED bởi Section 1.4 Addendum v2.2 (2026-11-21):** Đưa lên đợt `R1b` dưới mã `R1-ML-02` tại [r1-ct-remediation-plan.md](./r1-ct-remediation-plan.md) — **gỡ bỏ hoàn toàn hardcode `thr_pct ∈ [95, 99]`** (số lượng vị thế chọn do ML tự học sau khi vá `fitness`/`current_streak` ở `R1-ML-01`) và bổ sung **Phương án 2 (Hierarchical Inner CV Parity)** cho `match2`.
- **Linked Bugs:** `BUG-HIER-01`, `BUG-TOP2-MOD3`, `BUG-DSR-01`, `BUG-GOV-01` (`m1/m2/m3_match2` & `top2` P0/P1)
- **Target Files:** `src/strategy/trainers/hierarchical_trainer.py:20-35, 210-315`, `src/strategy/trainers/base_stream_trainer.py:2011, 2060-2090, 2491, 2571, 2794`
- **Code-Ready Spec:**
  1. `hierarchical_trainer.py`: Trả về Micro PR-AUC (thay vì chỉ `macro_results`); với `top2` bỏ hoàn toàn dummy `num % 3` (dùng single-stage calibrated classifier thay vì chia 3 bucket vô nghĩa).
  2. `base_stream_trainer.py`: Siết `max_depth` ∈ `[2, 3]` (thay vì tới `6`), tăng `min_child_weight >= 10`; với `top2` giới hạn `thr_pct` ∈ `[95, 99]` và nâng `max_l_streak_limit` ∈ `[40, 180]`; sửa `n_trials_search` tại `L2571` dùng số trial hoàn tất thực tế của study (`len(completed_trials)`) thay vì mặc định `1000`.
  3. Sửa 3 dead hooks: `self.feature_cols` (`L2011`) → dùng `feature_cols` cục bộ; `self.target_col` (`L2491`) → dùng `target_col` cục bộ; `MAP-Elites` (`L2794`) tra cứu đúng khóa `val_preds_map` để `temporal_corr` hoạt động thật.
- **Acceptance Criteria (`AC-FOR-017`):** `Top2Trainer` không chia `num % 3`, `thr_pct` Optuna luôn trong `[95, 99]`; `HierarchicalStreamTrainer.train()` trả `val_micro_pr_auc`; DSR dùng `actual_n_trials`; `MAP-Elites` & `DiversityGate` có dữ liệu khác rỗng khi tồn tại champion.

---

#### Task `F2-03`: Revive `m8_consensus` (Fix `joblib.load`, Binarize `match_2_hits`, OOF Stacking, Schema Lock & Cloud Export)
- **Linked Bugs:** 5 P0 bugs in Section E.1 (`m8_consensus`)
- **Target Files:** `src/strategy/trainers/trainer_m8_consensus.py:158-407`, `src/pipeline/model_inference.py:1780-1870`, `src/strategy/swarm_consensus_matrix.py:175-185, 392`, `src/strategy/m8_consensus_engineer.py:65-128, 335-409`
- **Code-Ready Spec:**
  1. Đổi toàn bộ `pickle.load` đọc `m8_consensus` tại `model_inference.py:1787` và `swarm_consensus_matrix.py:180` sang **`joblib.load`**!
  2. Binarize `y_train["match_2_hits"] = (y_train["match_2_hits"] > 0).astype(int)` trước `MultiOutputClassifier.fit()`, và dùng `XGBClassifier` riêng từng output (tách `spw_match2 ≈ 3.1` và `spw_top2 ≈ 99.0` thay vì `avg_spw = 51.3`!).
  3. Khóa cứng danh sách cột cố định của Consensus Matrix (không phụ thuộc stream động), lọc `quarantined` trong `get_champions()`, handle `build_consensus_matrix() is None` trước unpack ở `model_inference.py:1839`, và tính `percentile` trên tập train (không phải toàn `X_val`).
  4. Lưu artifact vào `models_staging/MB_m8_consensus_win_*.pkl` kèm `_threshold.json` để Cloud Train Cell 5 export đúng; sửa `swarm_consensus_matrix.py:392` bỏ fallback substring `"top2"` (chỉ khớp đúng `"m2_top2"`).
- **Acceptance Criteria (`AC-FOR-018`):** Save-then-load `m8_consensus` round-trip qua `joblib` pass 100%; output `match_2_hits` là binary classifier (`len(classes_) == 2`); `swarm_consensus_matrix` không bao giờ gán nhầm `m4_top2` cho `m2_top2`.

---

#### Task `F2-04`: Fix `A_Allocator` V2 (Real CPCV, Cloud OOS Parquet, Calibrated Parity, Activate 4/7 Dead Genes & Circuit Breaker)
- **Linked Bugs:** 5 P0 bugs in Section F.1 (`a_allocator`)
- **Target Files:** `src/strategy/trainers/trainer_a_allocator.py:1197-1704`, `src/strategy/a_allocator.py:116-235`, `src/pipeline/model_inference.py:1699-1715`, `src/mlops/hub_client.py` (allow `cache/oos_audit_summary.parquet` `< 5 MB`)
- **Code-Ready Spec:**
  1. **Real CPCV (`trainer_a_allocator.py:1659-1699`):** Chia `raw_tuning_cache` thành 5 chronological folds (`train` tối ưu Optuna, `val` chấm Tier 1 OOS thật), chấm Tier 2 trên `raw_vault_cache` độc lập; bổ sung kiểm định `Sharpe >= 0.70`, `MaxDD <= 0.35`, `DSR >= 0.85` theo đúng `a-allocator-v2-system-design.md`.
  2. **Calibrated Train-Serve Parity & Cloud OOS Summary:** Xuất `cache/oos_audit_summary.parquet` (`< 5 MB`, lọc sạch `quarantined` & `retired/legacy_zombies`, đi qua `B2_Calibrator`) để cả Local & Kaggle train đúng phân phối xác suất Live (thay vì phụ thuộc `*.jsonl` 300MB bị Payload Guard chặn).
  3. **Wire Dead Genes & Drawdown Circuit Breaker:** Nối `leverage_cap`, `threshold_pct`, `regime_gate`, `synergy_boost_weight`, `anti_sniper_gate` và truyền `recent_drawdown_pct` thực từ `dinhso.db` vào `DynamicLeveragePolicy`; truyền `stake_frac` vào `simulate_single_day()` ở `reality_gap_evaluator.py:1030`.
  4. **Fix Consensus Dilution (`model_inference.py:1711-1715`):** Chia `cons_t` cho số luồng Top2 thực sự có mặt (`max(1, n_active_top2_streams)`) thay vì chia cứng `/ 3.0`.
- **Acceptance Criteria (`AC-FOR-019`):** Tier 1 CPCV không đánh giá trên tập Optuna vừa fit; `recent_drawdown_pct = 0.25` kích hoạt giảm đòn bẩy Circuit Breaker; `cons_t` không bị chia `3.0` khi chỉ có 1 stream Top2; `cache/oos_audit_summary.parquet` `< 5 MB`.

---

#### Task `F2-05`: Clean Legacy Blind Champions & Sync Split-Brain `holdout_results.json`
- **Linked Bugs:** `BUG-LEGACY-PCA-01`, `BUG-HOLDOUT-SYNC` (`m1_match2`/`m3_match2` P0/P1)
- **Target Files:** `config/trade_champions.json`, `models_champion/` (dọn file duplicate `*_audit (1).json`, di chuyển các quarantined root files vào `models_champion/quarantine/`, dọn 35 file `a_allocator_*.json` cũ về `.abi_cache/tmp/legacy_allocator_archive/`), đồng bộ `cache/holdout_results.json`.
- **Policy Guard (⚠️ SUPERSEDED bởi AMD-04):** KHÔNG quarantine cứng `win_215_0120`. Chuyển sang `SHADOW` (vẫn suy luận và ghi DB gắn tag `[SHADOW]`, không vào lệnh portfolio/Telegram) vì audit v2 `as_of 2026-11-20` có phần OOS thuần sau `harvested_at` (65 lệnh, +525k). Giữ `win_572_0205` + `win_207_0421` kèm nhãn `LEGACY_ZERO_PCA`; thu hồi `config/ml_legacy_champions.json` chỉ sau khi champion mới qua `CP-R1-SHADOW`.
- **Acceptance Criteria (`AC-FOR-020`):** `models_champion/` không còn file duplicate `(1).json`, không còn `a_allocator_2026*.json` rác, không còn model quarantined lẫn với active champions; `holdout_results.json` khớp 100% với `_audit.json`.

---

### ✅ CHECKPOINT `CP-2` (Wave 2 Exit Gate — Bắt buộc PASS trước khi sang Wave 3)
- [ ] `pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_ or test_f1_ or test_f2_" -v` → **100% PASSED**
- [ ] `pytest tests/unit/test_ml_recovery_wave3_cloud_promote.py tests/test_sprint58_top2_sniper.py tests/test_m8_swarm_consensus.py -v` → **100% PASSED**
- [ ] `python tools/taxonomy_guard.py --no-heal` → **`[PASS]`**
- [ ] Chạy thử local 1-loop smoke train cho `m1_match2`, `m2_match2`, `m3_match2`, `m1_combo2`, `m8_consensus`, `a_allocator` → **exit code 0, 0 crash, 0 schema drift**

---

### EPIC E-FOR-04 — Wave 3: Feature Hygiene, `M4` Sniper Prep & Full E2E Certification (P1/P2)

#### Task `F3-01`: Clean 78 Garbage M2 Columns, 4 Zero-Variance Bazi/Qimen Columns, `regime_dim_4..12` & Remove Orphan `cache_m3_top_parquet`
- **Linked Bugs:** `BUG-FEAT-01`, `BUG M3-7/Orphan` (P1/P2)
- **Target Files:** `src/strategy/feature_engineer.py:451-484`, `src/strategy/feature_builders/bazi_qimen_builder.py:27-46`, `src/scripts/build_regime_stats_cache.py`, `src/orchestrator.py:104`, `src/data/feature_cache.py`
- **Code-Ready Spec:**
  1. Bỏ sinh 30 cột `*-Time_sinh_count`/`_khac_count` (luôn `0`) và chống nhân bản 5× cho 3 engine `*-Time` (chỉ tạo 1 bộ cột chung thay vì 5 bản sao user).
  2. Điền thực `bazi_day_element` & `jieqi` (hoặc loại 4 cột 0-variance), bổ sung `skip_m2` vào `cache_key` của `FeatureCacheManager`.
  3. Kiểm tra & khôi phục phương sai cho `regime_dim_4..12` trong `build_regime_stats_cache.py`.
  4. Tắt job rác `cache_m3_top_parquet` ở `src/orchestrator.py:104`.
- **Acceptance Criteria (`AC-FOR-021`):** Số cột 0-variance (`std == 0`) trong ma trận 10Y giảm từ `33/253` xuống `<= 2`; `regime_dim_4..12` có `last60_std > 0` (hoặc được loại bỏ rõ ràng nếu deprecated); `orchestrator.py` không chạy `cache_m3_top_parquet`.

---

#### Task `F3-02`: Wire `Top2Marginalizer` + `float32` Memory Cap into `TrainerTop2Sniper` (`m4_top2`) & Connect Real Data to Drift Sentinel 20:15
- **Linked Bugs:** `BUG-M4-01`, `BUG-M4-MARGINAL`, `BUG-M4-SENTINEL` (`m4_top2` P0/P1)
- **Target Files:** `src/strategy/trainers/trainer_top2_sniper.py`, `src/strategy/feature_engineer.py` (3D `float32` downcast + window cap 3–5Y), `src/dinhso_engine.py:1320-1332`, `src/pipeline/notifications.py:279`
- **Code-Ready Spec:**
  1. Nối `self.marginalizer.marginalize(probs_1000, method="sum_normalized")` vào đánh giá Inner CV & Outer Gate của `TrainerTop2Sniper`, chấm trên `is_top_2` (100 số) với `p_abs` trên cùng thang `sum_normalized` (`0.01..0.05`).
  2. Ép `float32` + giới hạn cửa sổ `<= 1,500` ngày cho ma trận 3D để peak RAM `< 4 GB` (an toàn tuyệt đối trên Kaggle 16 GB).
  3. Nối `top2_sniper_drift_job()` (`dinhso_engine.py:1325`) đọc `recent_hits` thật từ `table_model_signals` thay vì `recent_hits=[]`, và thay hardcode path ở `notifications.py:279` bằng `ModelRegistry`.
- **Acceptance Criteria (`AC-FOR-022`):** `TrainerTop2Sniper` đánh giá đúng 100 số sau `sum_normalized` marginalization với `peak RAM < 4 GB`; `top2_sniper_drift_job` không truyền `recent_hits=[]`.

---

#### Task `F3-03`: Build Comprehensive Regression Test Suite (`tests/unit/test_ml_forensic_remediation_v2.py`)
- **Target File:** `tests/unit/test_ml_forensic_remediation_v2.py` (18+ deterministic unit tests ánh xạ 1-1 cho `F0-01` → `F3-02`, không phụ thuộc mạng hay GPU).
- **Acceptance Criteria (`AC-FOR-023`):** Toàn bộ test suite mới + test suite hồi quy hiện hữu (`L10`) chạy xanh 100%.

---

#### Task `F3-04`: Run Full `/qa-pro` 6-Layer Quality Gate + Clean Cloud Train Dry-Run Certification
- **Execution Steps:**
  1. Chạy Layer 1 Contract Validation đối chiếu [requirement-contract-ml-forensic-remediation-v2.json](../planning/requirement-contract-ml-forensic-remediation-v2.json).
  2. Chạy full backend pytest suite + `tools/taxonomy_guard.py --no-heal`.
  3. Rebuild `dinhso_core.zip` và kiểm tra payload `< 500 MB`, `0` file `.jsonl`/`.db`, `0` file `> 50 MB`.
  4. Chạy 1 đợt `ml_inference_runner.py --dry-run` xác nhận `a_allocator` có `"date"` hợp lệ, `PF_MB_x7` không ăn phiếu `m2_match2` SHADOW, `ComboMeta` không bị ghi đè.
  5. Cập nhật `.brain` và xuất báo cáo chứng nhận QA tại `docs/qa/qa-pro-report-20261121-forensic-remediation-v2.md`.

---

## 3. Master QA Checkpoints & Rollback Matrix

| Checkpoint | Thời điểm Chạy | Lệnh Kiểm Định Bắt Buộc (Exact Command) | Tiêu chí Go / No-Go | Rollback nếu FAIL |
| :---: | :--- | :--- | :--- | :--- |
| **`CP-0`** | Sau `F0-01..F0-07` | `pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_" -v && python tools/taxonomy_guard.py --no-heal` | 100% PASS, 0 taxonomy warn, API `:8888` & `:8090` HTTP 200 | `git checkout -- <file>` từng file Wave 0 và restart service |
| **`CP-1`** | Sau `F1-01..F1-08` | `pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_ or test_f1_" -v` + Zero-Leakage Audit script | 0 target leak, 0 `hit_count=-1` hole, multi-hit parity 4 nơi khớp 100%, ZIP `<500MB` | Giữ Wave 0, revert riêng file lỗi trong Wave 1 |
| **`CP-2`** | Sau `F2-01..F2-05` | `pytest tests/unit/test_ml_forensic_remediation_v2.py -k "test_f0_ or test_f1_ or test_f2_" -v` + 1-loop smoke train | ComboMeta audit không `SCHEMA_DRIFT`, M8 `joblib` round-trip OK, Allocator real CPCV | Revert riêng module hỏng (`m8` hoặc `a_allocator`), không ảnh hưởng Wave 0–1 |
| **`CP-3`** | Sau `F3-01..F3-03` | `pytest tests/unit/test_ml_forensic_remediation_v2.py tests/unit/test_cloud_train_and_allocator_hardening.py tests/unit/test_no_trade_recovery_gates.py -v` | 100% PASS, 0-variance features `<= 2`, M4 RAM `< 4GB` | Tắt `m4_top2` ở config nếu chưa đạt RAM budget |
| **`CP-FINAL`** | Sau `F3-04` | `/qa-pro` 6-Layer Gate vs `requirement-contract-ml-forensic-remediation-v2.json` | 6/6 Layers GREEN, 0 P0/P1 open, sẵn sàng bấm Cloud Train sạch | Chặn đẩy Cloud Train cho đến khi 6/6 Layers GREEN |
