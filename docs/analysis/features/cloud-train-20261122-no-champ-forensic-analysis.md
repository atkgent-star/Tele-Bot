# Deep Forensic Analysis — Cloud Train 4-Stream Run (`master_20261121_182140`) Zero-Champion Investigation & Root-Cause Fixes

## Metadata
- **Mục tiêu cốt lõi (Core Objective):** Mổ xẻ toàn diện quá trình huấn luyện và kết quả thực tế của đợt Cloud Train 4 luồng (`m1_match2`, `m3_match2`, `m1_top2`, `m3_top2` — `master_20261121_182140_xgboost_optuna_wfo_v1`) nhằm phân tách rạch ròi giữa **lỗi kỹ thuật/toán học trong mã nguồn** với **bản chất Alpha thực tế của dữ liệu**, đồng thời đề xuất và triển khai bản vá triệt để.
- **Analysis Date:** `2026-11-22T10:45:00+07:00`
- **Status:** `ANALYZED_AND_FIXED`
- **Internal References:**
  - Remediation Master Plan: [ml-forensic-remediation-v2-plan.md](../../stories/ml-forensic-remediation-v2-plan.md)
  - R1-CT Remediation Plan: [r1-ct-remediation-plan.md](../../stories/r1-ct-remediation-plan.md)
  - QA Pro Final Report: [qa-pro-report-20261122-forensic-v2-final.md](../../qa/qa-pro-report-20261122-forensic-v2-final.md)
  - Core Trainer: [base_stream_trainer.py](../../../src/strategy/trainers/base_stream_trainer.py)

---

## 1. Tóm Tắt Điều Hành (Executive Summary — VI)

Đợt Cloud Train 4 luồng `master_20261121_182140_xgboost_optuna_wfo_v1` (`80 trials/fold × 5 forward folds`, `schema = v2.6_causal`, `vault_cutoff = 2026-07-24`) đã hoàn tất **4/4 shard không crash, không OOM, không kẹt lock** (`COMPLETED_NO_CHAMP`), nhưng **không có Champion mới nào vượt qua Outer Gate (`0/4`)**.

Kiểm toán sâu `dinh-so-xgboost-optuna-wfo-v1.log`, 4 file `optuna_wfo_*.db`, `evolution_cemetery.jsonl` và chạy tái hiện thực nghiệm trên ma trận `v2.6_causal` phát hiện **2 lỗi toán học/logic nghiêm trọng (P0)** trong `base_stream_trainer.py` kết hợp với **2 thực tế Alpha thật của thị trường**:

1. **BUG-ML-01 (P0 — Bùng nổ trùng xác suất / Tie Explosion & Train-Serve Skew):** Với cây nông có chính quy hóa mạnh (`max_depth=2..3`, `min_child_weight=25..50`), mỗi ngày 100 số chỉ còn `5–17` mức xác suất phân biệt (trung vị `9`). Điều kiện `pred >= np.percentile(preds, 99)` chọn **toàn bộ các số trùng đỉnh** — thực nghiệm trên `v2.6_causal` cho thấy `thr_pct=99` bị phân bổ trung vị **`7` số/ngày**, trung bình **`10.0` số/ngày**, cực đại **`50` số/ngày** (`40/59` ngày phân bổ `> 5` số) trong khi Live Trade chỉ chọn đúng `1` số. Hệ quả là `net_pnl` phẳng âm nặng (`-2,585` đến `-16,721`) ngay cả khi `inner_win_rate = 30.66%` (cao hơn mức hòa vốn `28.75%`) và `kelly_pnl = +379.64`.
2. **BUG-ML-02 (P0 — Méo thang đo DSR & lệch chuỗi Flat-Bet vs Kelly-PnL):**
   - Outer Gate chấm `pnl_10y` bằng `kelly_pnl` nhưng lại tính `sharpe_obs`/`DSR` bằng chuỗi flat-bet bị ô nhiễm bởi các ngày nổ tie 50 số. Kết quả: ứng viên tốt nhất của `m1_match2` (`hash 61c483a7`, **`pnl_10y = +55.3`**, **`pnl_vault = +26.2`**, `DD 9.8%/2.3%`) bị `DSR = 0.0000` và bị loại oan.
   - `compute_deflated_sharpe_ratio()` nhận **Annualized Sharpe** (`× sqrt(252)`) nhưng đặt thẳng vào công thức phương sai **per-period** Bailey–López de Prado `1 - skew*SR + (kurt-1)/4 * SR^2`, gây sụp phương sai ở phân phối lệch nặng (`top2` 1:70, `skew ≈ 8..10, kurt ≈ 70..100`) và tạo nghịch lý `m3_top2` đang lỗ `-70.6` lại nhận **`DSR = 1.0000`**.
3. **Bản chất Alpha thực tế (KHÔNG phải bug):**
   - `m1_top2` & `m3_top2` 2D có `Val PR-AUC = 0.0116` (sát mức ngẫu nhiên `0.0100`), `0/791` trials có fitness dương → cổng lọc đã bảo vệ vốn chính xác (không nới cổng 2D `top2`).
   - `m3_match2` có 2 ứng viên lãi OOS 10Y (`+311.3`, `+141.1`) nhưng lỗ trên The Vault 120 ngày gần nhất (`-767.2`, `-492.1`) → Tier-2 Vault Hard-Gate (`pnl_vault >= 0`) chặn đúng regime shift.

---

## 2. Empirical 4-Shard Telemetry Scorecard (Technical — EN)

| Shard / Stream | Account | Runtime | Trials (F1..F5) | Sub/Main Val PR-AUC | Positive Optuna Fitness Trials | Best Outer Gate Candidate (`pnl_10y` / `pnl_vault` / `DSR`) | Root Rejection Cause |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| `fa55_shard1` (`m1_match2`) | `TaiLocBD` | `151.4m` | `346/400` (`80,80,80,62,44`) | `0.2414` (max `0.2493`) | `8/346` | **`+55.3` / `+26.2` / `0.0000`** (`DD 9.8%/2.3%`) | **BUG-ML-01 + BUG-ML-02** (flat-bet tie distortion killed DSR) |
| `d2af_shard2` (`m3_match2`) | `ak9191` | `160.6m` | `331/400` (`80,80,76,54,41`) | `0.2421` (max `0.2561`) | `6/331` | **`+311.3` / `-767.2` / `0.7378`** (`DD 6.2%`) | Genuine Tier-2 Vault 120d negative + DSR `< 0.95` |
| `48fa_shard3` (`m1_top2`) | `travel99` | `124.0m` | `400/400` (`80×5`) | `0.0116` (max `0.0143`) | `0/400` | `-1249.1` / `-1486.2` / `0.0000` | No 2D Top2 edge (`WR < 1.43%` breakeven) |
| `a487_shard4` (`m3_top2`) | `willbd` | `131.4m` | `391/400` (`80,80,80,80,71`) | `~0.011` | `0/391` | `-70.6` / `-471.6` / **`1.0000`** | No 2D Top2 edge + **BUG-ML-02** (false `DSR = 1.0` on loss) |

---

## 3. Experimental Reproduction of Root Causes (Technical — EN)

### 3.1 Tie-Explosion Reproduction (`v2.6_causal`, 59 OOS Days, `thr_pct = 99`)
- `depth=2, mcw=25`: `unique_probas/day` = `37..57` (median `48`), `bets_per_day` = median `1.0`, mean `2.6`, max `13` (`7/59` days `> 5` bets).
- `depth=3, mcw=50` (exact params of `m1_match2` candidate `61c483a7`): `unique_probas/day` = `5..17` (median `9.0`), **`bets_per_day` = median `7.0`, mean `10.0`, max `50`** (`40/59` days `> 5` bets!).

### 3.2 DSR Scale Distortion Reproduction (`compute_deflated_sharpe_ratio`)
- **Before fix (annualized SR plugged directly into per-period variance):**
  - Noise `daily_SR = +0.010` (`ann = +0.16`, `skew = 10.0`, `kurt = 100.0`, `n = 575`, `trials = 391`) -> `inner_ann = 0.0` -> **`DSR = 1.0000`** (catastrophic false positive!).
- **After fix (per-period `sr_p = sharpe_observed / sqrt(252)` + `max(1e-6, non_norm_var)`):**
  - Noise `daily_SR = +0.010` (`ann = +0.16`, `skew = 10.0`, `kurt = 100.0`) -> **`DSR = 0.0140`** (correctly rejected).
  - Losing `m3_top2` (`ann = -0.30`, `skew = 8.0`, `kurt = 70.0`) -> **`DSR = 0.0020`** (correctly rejected).
  - Solid edge (`ann = 3.50`, `n = 500`, `trials = 10`) -> **`DSR = 0.9995`** (`>= 0.95` PASS).

---

## 4. Implemented Remediation & Operational Recommendations

1. **Deterministic Top-K Tie-Capping (`_select_daily_mask_by_thr_pct` in `base_stream_trainer.py`):** Caps daily selected bets at `max_k = max(1, round(n * (100 - thr_pct) / 100))` with deterministic descending `mergesort` tie-breaking + flat-constant guard (`std < 1e-9 -> 0 bets`), wired identically into `_inner_cv()`, Outer Gate `df_val`, and Outer Gate `df_vault`.
2. **Scale-Consistent DSR & Kelly-ROI Parity (`base_stream_trainer.py`):** Per-period Bailey–López de Prado conversion inside `compute_deflated_sharpe_ratio()`, and Outer Gate DSR computed directly from `_gate_eval_10y["daily_rois"]` (exact same return stream as `pnl_10y`).
3. **Minor Pipeline Fixes:** Fixed `loaded_l1_models` dry-run snapshot in `ml_inference_runner.py` and `m8_consensus_oos_audit.jsonl` filename parsing in `trainer_a_allocator.py`.
4. **Operational Next Step:** Restart Local API `:8888` to load all updated modules into RAM, then prioritize next Cloud Train specifically on **`m1_match2` & `m3_match2`** (with the tie-cap + DSR fixes packaged fresh) rather than burning GPU quota on 2D `m1_top2`/`m3_top2` (which have 0/791 positive trials; use 1000-digit `m4_top2` `TrainerTop2Sniper` if Top2 is revisited).
