---
title: "ML End-to-End Recovery Alpha Certification Report — Outcome B (Fail-Closed Capital Protection)"
document_type: "Quantitative Alpha Certification Report (Wave 5 Exit Deliverable)"
sprint_id: "ml-e2e-recovery-v1"
date: "2026-11-20"
outcome: "OUTCOME_B_ZERO_TRUE_ALPHA_FAIL_CLOSED"
contract_ref: "docs/planning/requirement-contract-ml-e2e-recovery.json"
task_tracker: "docs/plans/ml-e2e-recovery-tasks.md"
master_plan: "docs/stories/ml-e2e-recovery-master-plan.md"
---

# Báo Cáo Chứng Nhận Định Lượng ML End-to-End Recovery (Alpha Certification)

## 1. Tóm Tắt Điều Hành (Executive Summary — VI)

Chiến dịch **ML End-to-End Recovery** đã hoàn tất việc đại tu, sửa chữa và kiểm toán lại toàn bộ **35 lỗi và lỗ hổng kỹ thuật** (`BUG-A1..A8`, `BUG-1..13`, `BUG-W1..W4`, `BUG-D1..D4`, `BUG-P1..P5`, `GAP-ALPHA`) xuyên suốt toàn bộ chu trình sống của hệ thống học máy (Kiểm toán → Huấn luyện WFO → Điều phối Cloud → Suy luận & Phân bổ vốn → Freshness & SSoT Registry).

Sau khi loại bỏ 100% các nguồn rò rỉ dữ liệu (zero leakage, `fold_strategy="forward"`, `CPCV_VAULT_DAYS=120`, `EMBARGO_DAYS=30`), sửa lỗi đảo ngược xếp hạng (`BUG-3`), vá lỗ hổng kiểm toán ảo (`BUG-A1..A8`), và đồng bộ `ModelRegistry.get_best_model_path()` làm nguồn chân lý duy nhất (SSoT), hệ thống đã chạy kiểm định WFO tuần tự nhân quả đầy đủ **6/6 folds (`30/30` trials COMPLETE, `incomplete_folds: []`)** kết hợp đánh giá độc lập trên **120 ngày Holdout cuối (`2026-07-23` → `2026-11-19`, `12,000` dòng)**. Kết quả định lượng xác nhận:

> **KẾT QUẢ CHỨNG NHẬN (Alpha Certification Verdict): OUTCOME B — ZERO TRUE ALPHA FOUND (FAIL-CLOSED BẢO TOÀN VỐN 100%)**
> - **Clean Forward WFO (6/6 folds hoàn tất):** PR-AUC validation nhánh Micro dao động từ `0.2337` đến `0.2562` (trung bình `~0.2443`), tiệm cận xác suất ngẫu nhiên cơ sở (`base_rate = 0.2389`). Không có bất kỳ gene nào đạt `net_pnl > 0` (`status: "NO_CANDIDATE"`, `0` ứng viên vượt Outer Gate).
> - **Đo định lượng 120d Holdout (`2026-07-23` → `2026-11-19`):** `holdout_ap = 0.2400` (`ap_lift = +0.0011 < +0.005`), `holdout_log_loss = 0.6959` kém hơn baseline entropy hằng số (`constant_base_rate_logloss = 0.5498`), OOS Net PnL âm ở cả 3 ngưỡng `thr_pct=95/97/99` (`-10.05M ₫`, `-10.21M ₫`, `-7.74M ₫`, Sharpe âm `-2.34 .. -3.35`, `DSR = 0.0`).
> - **Hành động bảo vệ vốn:** Tất cả mô hình Layer-1 thua lỗ đều bị cách ly (`0/7` Layer-1 champions active trong `ModelRegistry`). Dry-run đầu-cuối `B2_Calibrator -> SwarmConsensusMatrix -> CombinatorialPortfolioEngine -> A_Allocator` chặn sạch lệnh ROI ảo `+3,557% / +4,572%` (`0` lệnh, `0 ₫` rủi ro).

---

## 2. Kết Quả Stage 5A Clean Forward WFO & Đo Định Lượng 120 Ngày Holdout (Quantitative Gates G1–G6)

### 2.1. Stage 5A Clean Forward WFO (6/6 Folds Completed)
- **Dataset:** `cache/features/851e221b6fcb48bfbf56768095a8c888` (`364,200` dòng train/WFO từ `2016-06-01` → `2026-07-22`; `12,000` dòng Independent Holdout từ `2026-07-23` → `2026-11-19`).
- **Completed Trials:** `fold1=5`, `fold2=5`, `fold3=5`, `fold4=5`, `fold5=5`, `fold6=5` (`incomplete_folds: []`, `status: "NO_CANDIDATE"`).
- **Micro Validation PR-AUC từng fold (Group 0 / Group 1):**
  - Fold 1: `0.2423` / `0.2380` | Fold 2: `0.2417` / `0.2562` | Fold 3: `0.2450` / `0.2461`
  - Fold 4: `0.2374` / `0.2337` | Fold 5: `0.2456` / `0.2424` | Fold 6: `0.2434` / `0.2401`

### 2.2. Bounded 120d Holdout Quantitative Metrics (`2026-07-23` → `2026-11-19`)
- `base_rate` (`holdout_positive_rate`): `0.238917` (`23.89%`)
- `holdout_ap`: `0.240031` (`ap_lift = +0.001115`)
- `holdout_log_loss`: `0.695892` vs `constant_base_rate_logloss`: `0.549828` (`logloss_gain = -0.146064`)
- `reload_max_abs_difference`: `0.0` (nhất quán tuyệt đối sau serialize/reload)
- **OOS Holdout Replay (120 ngày, payout chuẩn `MB_match2` 23/80):**
  - `thr_pct=95`: `703` lệnh, `25.18%` WR, Net PnL `-10,045,000 ₫`, MaxDD `12,780,000 ₫`, ROI `-12.43%`, Sharpe `-3.3455`, `DSR = 0.0`
  - `thr_pct=97`: `767` lệnh, `25.42%` WR, Net PnL `-10,205,000 ₫`, MaxDD `10,755,000 ₫`, ROI `-11.57%`, Sharpe `-2.9601`, `DSR = 0.0`
  - `thr_pct=99`: `429` lệnh, `24.24%` WR, Net PnL `-7,735,000 ₫`, MaxDD `7,900,000 ₫`, ROI `-15.68%`, Sharpe `-2.3366`, `DSR = 0.0`

| Cổng | Tiêu Chí Kiểm Định | Ngưỡng Yêu Cầu Tối Thiểu | Kết Quả Thực Tế Đo Được | Phán Quyết |
| :---: | :--- | :--- | :--- | :---: |
| **G1** | Out-of-Sample Average Precision (`holdout_ap`) | `holdout_ap > base_rate + 0.005` (`> 0.2439`) | `holdout_ap = 0.240031`, `base_rate = 0.238917` (`lift = +0.001115`) | **FAIL** |
| **G2** | Calibrated LogLoss (`holdout_log_loss`) | `holdout_log_loss < constant_base_rate_logloss` (`< 0.549828`) | `holdout_log_loss = 0.695892` vs `constant_baseline = 0.549828` (`gain = -0.1461`) | **FAIL** |
| **G3** | Strict Reality Gap Net PnL (`ONCE_PER_DAY`) | `sandbox_pnl_vnd > 0` VÀ `n_trades >= 25` | Holdout OOS âm cả 3 mức (`-7.74M` → `-10.21M ₫`); `0/7` L1 champions active | **FAIL** (Đã cách ly 100%) |
| **G4** | Deflated Sharpe Ratio (`dsr`) | `dsr >= 0.95` (hiệu chỉnh `n_trials=30`) | Sharpe `-2.34 .. -3.35`, `DSR = 0.0000` | **FAIL** |
| **G5** | v2 Bundle & Live Verification | `validate_live_preprocessing() == True` + `_activation.json` bound | Đạt chuẩn 100% qua E2E tests (`30/30` Wave tests + `35/35` Contract ACs) | **PASS** (Hạ tầng sẵn sàng) |
| **G6** | A_Allocator Calibration & EV Gate | Lệnh phát ra phải có `calibrated EV > 0` và cô lập từng luồng | Dry-run raw `0.52` → `B2` đưa về `0.2547`, `top2/top3 = None`, `0` lệnh (`0 ₫`) | **PASS** (Bảo vệ vốn thành công) |

---

## 3. Kiểm Chứng Stage 5B/5C, Dry-Run `A_Allocator` & Nhật Ký Kiểm Thử Hồi Quy (`/qa-pro`)

### 3.1. Kiểm chứng Stage 5B/5C & Dry-Run `A_Allocator` (Chống ROI Ảo)
- **ModelRegistry SSoT (`ModelRegistry().get_best_model_path()`):** `0/7` Layer-1 directional streams active (`m1/m2/m3_match2`, `m1/m2/m3_top2`, `m4_top2` đều `None`). Chỉ còn `1` artifact Layer-2 cũ (`MB_m3_combo2_win_100.json`, `as_of=2026-11-08`, `n_trades=18 < 25` G3, `Kelly=0 Phantom`), không đủ điều kiện `>= 2` stream cho Stage 5C nên toàn hệ thống giữ trạng thái **Fail-Closed `NO_TRADE`**.
- **Dry-Run Live Pipeline (`.abi_cache/tmp/verify_allocator_dryrun.py`):**
  - *Kịch bản 1 (1 stream `MB_m1_match2` raw `0.52`):* `B2_Calibrator` nắn chỉnh về `0.2547`, `SwarmConsensusMatrix` cô lập `top2/top3/cb2 = False` (`None`), `A_Allocator` trả `is_no_trade=True` (`MISSING_ALLOCATOR_V2_POLICY`), `0` lệnh (`0 ₫`).
  - *Kịch bản 2 (2 streams `MB_m1_match2` + `MB_m2_match2` raw `0.52`):* `B2` nắn chỉnh về `0.2547` (< breakeven `28.75%`), conservative budget cap `100,000 VND`, `CombinatorialPortfolioEngine` chặn toàn bộ lệnh EV âm và cô lập `top2/top3 = None` → tổng vốn phát ra `0 ₫` (`fake_roi_orders_blocked: True`).

### 3.2. Kết quả Toàn Bộ Bộ Kiểm Thử Hồi Quy & `/qa-pro` 10-Layer Gate

- **ML Recovery TDD Suite (Waves 1–4):** **30/30 PASSED** (`test_ml_recovery_wave1_audit.py` 7/7, `wave2` 8/8, `wave3` 7/7, `wave4` 8/8).
- **Full Legacy Regression Suite (`tests/unit/` + `wfo_splitter`, `hierarchical_fallback`, `combo2_settlement`, `combo_thr_pct`, `sprint53`, `evolution_phase0_5/1`):** **384 passed, 1 skipped, 0 failed**.
- **Requirement Contract (`.abi_cache/tmp/pre_qa_verify_ml_e2e_recovery.py`):** **35/35 ACs (`REC-01`..`REC-35`) PASSED**.
- **Data Freshness Guard (`python -m src.pipeline.freshness_guard --check-only`):** Exit `0` (`"is_fresh": true`, `"latest_draw_date": "2026-11-19"`, `"missing": []`).
- **Taxonomy Guard (`tools/taxonomy_guard.py --no-heal`):** Exit `0` (`[PASS] Source code is clean. No sensitive words found.`).
- **Cloud Train Payload Guard (`src/mlops/hub_client.py`):** Bảo toàn tuyệt đối `ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}`, `FORBIDDEN_EXTENSIONS` (cấm `.jsonl`, `.db`), `MAX_FILE_SIZE_BYTES = 50MB`, tổng payload `< 500MB`.

---

## 4. Bàn Giao & Hướng Đi Nghiên Cứu Tiếp Theo (Next R&D Steps)

Hạ tầng MLOps hiện tại đã hoàn toàn sạch sẽ, minh bạch và vượt qua toàn diện kiểm định hồi quy. Nguyên nhân không tìm thấy Alpha ở Stage 5A nằm ở bản chất của **Feature Space hiện tại** (các đặc trưng thống kê và Gan đơn giản không tạo được PR-AUC lift vượt `+0.005` để bù đắp biên chi phí giao dịch `23/80`).

**Khuyến nghị R&D cho các Sprint tiếp theo:**
1. **Nghiên cứu Feature Engineering Mới:** Mở rộng không gian đặc trưng phi tuyến tính (Fourier Spectral Analysis, GARCH Volatility Clusters, Macro Metaphysical Interaction Tensors).
2. **Khai thác Tín hiệu Tương Quan Cao Tầng:** Tận dụng 16-D Market Regime Vectors và ma trận đồng thuận bầy đàn Swarm để tìm kiếm Alpha ở quy mô phân bổ danh mục thay vì bắt lẻ từng số đơn vị.
3. **Duy trì Nguyên Tắc Kỷ Luật Vốn:** Tiếp tục áp dụng nghiêm ngặt chính sách Fail-Closed: chỉ phát lệnh khi có mô hình vượt qua toàn diện 6 Cổng G1–G6.
