---
title: Sprint 62 Phase 0 (T-62-00) — Champion Refresh POC-v2 Report
description: Báo cáo kiểm định thực chứng không rò rỉ (3-seed, BaseStreamTrainer parity, Paired Block-Bootstrap + Holm/BH-FDR) và phán quyết GO/NO-GO cho Epic E-62A (Champion Refresh)
sprint: 62
task: T-62-00
ac: AC-S62-19
date: 2026-11-28
verdict: NO-GO
tags: [sprint-62, poc-v2, champion-refresh, go-no-go, zero-leakage, block-bootstrap]
references:
  - ../../stories/sprint62-champion-refresh-and-regime-v28-plan.md
  - ../../planning/requirement-contract-sprint62-champion-refresh-regime.json
  - ../../plans/sprint62-champion-refresh-regime-tasks.md
---

# Sprint 62 Phase 0 (T-62-00): Leak-Free Champion Refresh POC-v2 Report

> **Phán quyết chính thức (`AC-S62-19`):** **🔴 `NO-GO` (`0/3` tiêu chí đạt)** cho luồng tự động/định kỳ `ChampionRefreshEngine` (`E-62A`) và **🔴 `NO-GO (keep off)`** cho mọi cổng lọc ngày mặc định (`G1 Codebook OOD`, `G2 Spectral_Flatness d9`, `G1+G2`).
>
> **Hành động theo quy tắc đã đăng ký trước:** Dừng/hoãn xây dựng `ChampionRefreshEngine` (`T-62-07`), Refresh API (`T-62-09`) và nút Refresh UI (`T-62-10`); giữ nguyên 5 Champion đang hoạt động trên đĩa (`KEEP_PARENT`), chỉ giữ phần vô hiệu hóa mã chết `daily_top_k_updater.py` (`T-62-08`) và dồn toàn lực sang **Phase 2 — Regime v2.8 cho các vòng Optuna Cloud Train mới (`T-62-01..T-62-06`)** cùng **Test Hygiene (`T-62-11..T-62-12`)**.

---

## 1. Experimental Protocol (Thiết kế thí nghiệm không rò rỉ — EN)

- **Script & Raw JSON:** `.abi_cache/tmp/poc_champion_refresh_v2.py` (`236.9s`), output `.abi_cache/tmp/poc_v2_results.json`.
- **Dataset:** `cache/features/851e221b6fcb48bfbf56768095a8c888` (`377,000` rows, `2016-06-01..2026-11-27`) + `cache/regime_stats_12d_MB.parquet`.
- **Exact `BaseStreamTrainer` Parity & Zero-Leakage Controls (fixing all Council R2 `C1–C6, C15` flaws):**
  1. Split training window (`date <= cut_dt`, `embargo = 7d`) into `in_tr` (first `85%` unique dates) and `in_es` (last `15%` unique dates).
  2. Fit categorical `encode_maps` and `VectorGeneEncoder(n_components=5)` **strictly on `in_tr` ONLY** (zero leakage into `in_es` or OOS test window).
  3. Match production XGBoost binary parameters: `eval_metric="aucpr"`, `n_estimators=300`, `early_stopping_rounds=20`, `min_child_weight`, `scale_pos_weight = neg/pos`, `Uniform` sample weights (`half_life = None`).
  4. Evaluate **all 3 seeds (`42`, `137`, `2026`)** on every single arm (`Arm0_Frozen`, `Arm1_Periodic`, `Arm2_DriftFixed`, `Arm1_G1`, `Arm1_G2`, `Arm1_G12`).
  5. Fix `Arm 2` trigger condition to exact OFFLINE break-even (`mean_hits < 23/80 = 0.2875`).
  6. Settlement: exact **OFFLINE 23k/80k Multi-Hit**, primary metric **ROI per trading day (%)**.
  7. Inference: **Paired Circular Block-Bootstrap** (`block_len = 20d`, `B = 2000`), Bartlett-kernel `N_eff`, cross-model `N_eff_models`, **Holm-Bonferroni (`p_holm`)** and **Benjamini-Hochberg FDR (`q_bh`)** across `m = 8` hypotheses.

---

## 2. Scope A — True OOS Blind Vault 60d vs Real Saved Disk Parents (`2026-09-29..2026-11-27`)

Đối chứng công bằng trực tiếp giữa **5 Champion thật đang lưu trên đĩa** (`harvested_at: 2026-09-05..09`) và **bản Refresh 3-seed (`train <= 2026-09-22`, embargo `7d`)** trên đúng 60 ngày Blind Vault:

| Champion | Real Disk Parent (Top-1 60d) | Audit SSoT (1 HĐ) | Refresh S42 | Refresh S137 | Refresh S2026 | Refresh 3S-ProbAvg | Pos Seeds | 3S + G1 (`45d`) | 3S + G2 (`10d`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`572_0205`** (`m1`) | **`+540.0k` (`+39.13%`)** | `+1,078.0k` (`54d`) | `-20.0k` | `-500.0k` | `+140.0k` | `-20.0k` (`-1.45%`) | `1/3` | `+5.0k` (`+0.48%`) | `+10.0k` (`+4.35%`) |
| **`538_0202`** (`m1`) | **`+940.0k` (`+68.12%`)** | `+826.0k` (`58d`) | `-20.0k` | `-340.0k` | `+140.0k` | `-100.0k` (`-7.25%`) | `1/3` | `+85.0k` (`+8.21%`) | `+10.0k` (`+4.35%`) |
| **`588_0673`** (`m1`) | **`+140.0k` (`+10.14%`)** | `+998.0k` (`54d`) | `+60.0k` | `-20.0k` | `-340.0k` | `-20.0k` (`-1.45%`) | `1/3` | `+85.0k` (`+8.21%`) | `-150.0k` (`-65.22%`) |
| **`207_0421`** (`m3`) | **`+860.0k` (`+62.32%`)** | `+723.0k` (`59d`) | `-340.0k` | `-180.0k` | `-180.0k` | `-500.0k` (`-36.23%`) | `0/3` | `-155.0k` (`-14.98%`) | `+10.0k` (`+4.35%`) |
| **`215_0120`** (`m3`) | **`+620.0k` (`+44.93%`)** | `+438.0k` (`54d`) | `-340.0k` | `-100.0k` | `-180.0k` | `-180.0k` (`-13.04%`) | `0/3` | `+5.0k` (`+0.48%`) | `-70.0k` (`-30.43%`) |
| **TỔNG 5 CHAMPIONS** | **`+3,100.0k` (`+44.93%`)** | — | — | — | — | **`-820.0k` (`-11.88%`)** | **`0/5`** | `+25.0k` (`+0.48%`) | `-190.0k` (`-16.52%`) |

- **Delta (`Refresh 3S − Real Parent`):** **`-56.81%`** (`90% CI [-99.77%, -19.71%]`, `p_boot = 0.9875`).
- **`ROI_LCB95(N_eff = 60.0)` của Refresh 3S:** **`-43.47%`** (`< 0`).
- **Tỷ lệ Champion đạt `>= 2/3` seed dương:** **`0/5`** (thất bại tuyệt đối trước ngưỡng `>= 3/5`).

---

## 3. Scope B — Leak-Free 8×60d Rolling Benchmark (`480` ngày, `2025-08-01..2026-11-27`)

*(Lưu ý: `W1..W7` nằm trong giai đoạn chọn Gene tháng `2026-09`, kết quả này dùng để kiểm chứng tính ổn định 3 seed và kiểm định cổng Gate.)*

| Arm (`5` Champions gộp) | Seed 42 | Seed 137 | Seed 2026 | 3S-Mean PnL | 3S-ProbAvg PnL | 3S-ProbAvg ROI% | `N_eff` | `ROI_LCB95` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Arm0_Frozen`** (`T0=2025-07`) | `-5,760.0k` | `-3,680.0k` | `-3,520.0k` | **`-4,320.0k`** | **`-3,440.0k`** | **`-6.23%`** | `480.0` | `-16.67%` |
| **`Arm1_Periodic`** (`60d Uniform`) | `-6,080.0k` | `-5,600.0k` | `-6,800.0k` | **`-6,160.0k`** | **`-5,200.0k`** | **`-9.42%`** | `480.0` | `-19.54%` |
| **`Arm2_DriftFixed`** (`mean_hits < 0.2875`) | `-4,480.0k` | `-5,840.0k` | `-4,160.0k` | `-4,826.7k` | `-5,680.0k` | `-10.29%` | `480.0` | `-19.92%` |
| **`Arm1_G1`** (`Codebook OOD <= p70`, `420d`) | `-4,140.0k` | `-4,220.0k` | `-5,340.0k` | `-4,566.7k` | `-2,060.0k` | `-4.27%` | `420.0` | `-15.41%` |
| **`Arm1_G2`** (`SpecFlat d9 <= p70`, `227d`) | `-2,985.0k` | `-1,465.0k` | `-2,585.0k` | `-2,345.0k` | `-25.0k` | `-0.10%` | `227.0` | `-14.54%` |
| **`Arm1_G12`** (`G1 + G2`, `221d`) | `-2,935.0k` | `-1,095.0k` | `-2,295.0k` | `-2,108.3k` | `+345.0k` | `+1.36%` | `221.0` | `-13.42%` |

- **Tương quan chéo giữa 5 Champion:** `mean pairwise daily PnL corr = 0.442` → **`N_eff_models = 1.81 / 5`** (5 Champion cũ chỉ tương đương ~1.8 mô hình độc lập).
- **Hoạt động cổng Gate:** `G1` mở `420/480d` (`N_eff_gate = 91.28`, `45/60d` ở Vault); `G2` mở `227/480d` (`N_eff_gate = 36.21`, chỉ còn **`10/60d` ở Vault `< 20/60`**).

---

## 4. Paired Circular Block-Bootstrap & Multiple-Testing Correction (`block=20d`, `B=2000`, `m=8`)

| Giả thuyết kiểm định | `Delta ROI` | `LCB95` | `p_raw` | `p_holm` | `q_bh (FDR)` | Kết luận |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `ScopeA_Vault_Refresh3S_vs_RealParent` | `-56.81%` | `-99.77%` | `0.9875` | `1.0000` | `0.9875` | ❌ FAIL (Refresh thua nặng) |
| `ScopeA_Vault_G1_vs_Refresh3S` | `+12.37%` | `+0.00%` | `0.1474` | `0.7370` | `0.2948` | ❌ Chưa có ý nghĩa |
| `ScopeA_Vault_G2_vs_Refresh3S` | `-4.64%` | `-81.16%` | `0.6307` | `1.0000` | `0.9161` | ❌ FAIL (`10/60d < 20`) |
| `ScopeB_480d_Arm1_vs_Arm0Frozen` | `-3.19%` | `-11.16%` | `0.7226` | `1.0000` | `0.9161` | ❌ Refresh kém Frozen cả 3 seed |
| `ScopeB_480d_Arm2Drift_vs_Arm0Frozen` | `-4.06%` | `-12.61%` | `0.8016` | `1.0000` | `0.9161` | ❌ Drift kém Frozen |
| `ScopeB_480d_G1_vs_Arm1Ungated` | `+5.16%` | `+2.17%` | `0.0130` | `0.1040` | `0.1040` | ⚠️ Gợi ý tích cực (`q > 0.05`, chưa bật mặc định) |
| `ScopeB_480d_G2_vs_Arm1Ungated` | `+9.32%` | `+1.56%` | `0.0515` | `0.3090` | `0.1373` | ❌ `q > 0.05` & Vault `10/60d` |
| `ScopeB_480d_G12_vs_Arm1Ungated` | `+10.78%` | `+2.62%` | `0.0325` | `0.2275` | `0.1300` | ❌ `q > 0.05` & Vault `10/60d` |

---

## 5. Final Governance Decision (`AC-S62-19` Gate Outcome)

1. **Epic E-62A (`ChampionRefreshEngine` + Refresh API + Refresh UI): 🔴 `NO-GO / DEFERRED`.**
   - Khi loại bỏ hoàn toàn rò rỉ `in_es` PCA/encode_maps và đồng bộ đúng `eval_metric="aucpr"` + 3 seed, việc tái huấn luyện định kỳ trên bộ Gene `xgb_binary` cũ **thua cả bản đóng băng `Arm 0` trên cả 3 seed (`-9.42%` vs `-6.23%`)** và **thua rất nặng (`-56.81% ROI`) so với 5 Champion thật đang chạy trên Blind Vault 60d**.
   - **Lý do gốc rễ:** Giá trị của 5 Champion `xgb_binary` cũ nằm ở đúng tổ hợp cây + điểm dừng đã được Optuna/CPCV chốt ở `2026-09`, không phải ở một công thức siêu tham số tổng quát có thể tự tái tạo lợi nhuận khi refit lại từ đầu.
   - **Quyết định:** Giữ `KEEP_PARENT` cho 5 Champion hiện hành; chỉ thực hiện **`T-62-08` (vô hiệu hóa mã chết `daily_top_k_updater.py`)** để đóng rủi ro ghi đè mù. Hoãn `T-62-07`, `T-62-09`, `T-62-10`.
2. **Default Post-Refresh Gates (`G1 / G2 / G1+G2`): 🔴 `KEEP OFF`.**
   - Không có gate nào đạt `q_bh < 0.05`; riêng `G2` chỉ còn `10/60` ngày ở Vault (`< 20/60`). Tuy nhiên, `G1 Codebook OOD` có mức nâng ghép cặp `+5.16%` (`p_raw = 0.0130`, `45/60` ngày Vault) nên vẫn xứng đáng đưa vào làm **tùy chọn per-stream trong không gian tìm kiếm Optuna ở Phase 2** (chỉ được thăng hạng nếu tự qua được CPCV + Gate 13).
3. **Hướng triển khai tối ưu ngay tiếp theo — Phase 2 (`T-62-01..T-62-06`) + Hygiene (`T-62-08`, `T-62-11`, `T-62-12`):**
   - Khôi phục **Causal 4D PCA (`regime_dim_12..15`)** + vá lỗi giữ cột cũ trong `FeatureEngineer:L228`.
   - Bổ sung **`Arm C` Cross-Interaction (`rx_<anchor>_x_d<k>`)** cho các vòng Optuna Cloud Train mới (`catboost_poisson`, `lgbm_poisson`, `xgb_poisson`) + bump `CemeteryAwareSampler`.
   - Xây dựng **`MarketRegimeCodebook` (`K=6`, Gate-Only sensor)** + 4 trục L1 Gate tùy chọn theo luồng + ưu tiên `Uniform [null, 1095]` trong `config/evolution_engine.yaml`.
   - Sửa 4 unit test phụ thuộc ổ đĩa + thêm `allow_writing_files=False` cho CatBoost (`T-62-11`) và chốt QA Gate (`T-62-12`).
