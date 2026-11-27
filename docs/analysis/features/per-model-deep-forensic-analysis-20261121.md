# Per-Model Deep Forensic Analysis & Audit Report (2026-11-21)

> **Metadata (Dockit Standard)**
> - **Document ID:** `per-model-deep-forensic-analysis-20261121`
> - **Target Objective (Mục tiêu cốt lõi):** Phân tích pháp y chuyên sâu từng mô hình trong toàn hệ thống DinhSo (`m1_match2`, `m1_top2`, `m1_combo2`, `m2_match2`, `m2_top2`, `m2_combo2`, `m3_match2`, `m3_top2`, `m3_combo2`, `m3_center_match3`/`m3_center_top3`, `m4_top2`, `m8_consensus`, `a_allocator` + Portfolios) dựa trên mã nguồn thực tế, log chạy, Optuna DB, Parquet cache, `dinhso.db` và đối chiếu với các tài liệu thiết kế/báo cáo lịch sử.
> - **Audit Date:** `2026-11-21`
> - **Related Documents (Internal Links):**
>   - [ml-e2e-deep-forensic-analysis-20261121.md](./ml-e2e-deep-forensic-analysis-20261121.md) (Báo cáo tổng quan pipeline 6 tầng)
>   - [m1-end-to-end-bugs-forensic-report.md](./m1-end-to-end-bugs-forensic-report.md)
>   - [m2-end-to-end-bugs-forensic-report.md](./m2-end-to-end-bugs-forensic-report.md)
>   - [m3-end-to-end-bugs-forensic-report.md](./m3-end-to-end-bugs-forensic-report.md)
>   - [sprint58-council-review.md](./sprint58-council-review.md)
>   - [m8-gap-analysis-deep.md](./m8-gap-analysis-deep.md)
>   - [a-allocator-v2-system-design.md](../../architecture/a-allocator-v2-system-design.md)
>   - [no-trade-recovery-action-plan.md](../../stories/no-trade-recovery-action-plan.md)

---

## 0. Ma Trận Sức Khỏe Toàn Bộ 13 Nhánh Model (Master Health & Leakage Matrix)

| Section | Model | Trạng thái Live (`2026-11-21`) | Data Leakage? | Số lỗi P0 | Lỗi chí mạng nhất (Root Cause) |
| :---: | :--- | :--- | :---: | :---: | :--- |
| **A.1** | **`m1_match2`** | LIVE (`win_572_0205`, legacy 05/09) | **YES (3 vectors)** | **3** | Legacy `year` #2 Gain, 38.3% nhánh PCA bị ép `0.0` (Static Attractor `"93"` ×14d), 7/12 top gain là MN/MT skew, trùng 14d + `p_abs` cùng cửa sổ 94s |
| **A.2** | **`m1_top2`** | **DEAD (0 champions)** | **YES (2 vectors)** | **3** | Dummy `num % 3` phá mục tiêu 1%, `thr_pct in [0,99]` gây phá sản 568/568 trial (`max=-538.5`), PR-AUC vs ngưỡng `0.501` ở `ModelRegistry` |
| **A.3** | **`m1_combo2`** | **DEAD (quarantined)** | **YES (3 vectors)** | **4** | Deadlock `val_auc` PR-AUC (`0.077`) vs `> 0.51`; 57.5% L1 in-sample leakage; `RealityGapEvaluator` fail 100% `SCHEMA_DRIFT`; lỗi ghi đè `NO_TRADE` ở DB |
| **B.1** | **`m2_match2`** | **DEAD (quarantined, SHADOW)** | **Artifact `year` + Skew cực nặng** | **3** | Bản vá `feature_weights x15` **quên thêm `"m2_"`** (150 cột M2 bị dìm 15:1); lỗ hổng **115 ngày `hit_count=-1`**; 78/150 cột M2 rác/clone |
| **B.2** | **`m2_top2`** | **DEAD (0 champions)** | **Skew nặng** | **3** | 93/93 trial âm (`max=-1,017`); dummy `num % 3` + mất weight `"m2_"` + `hit_rate_3d` đo 27 giải thay vì 1 giải; substring hijacking `["m2_top2","top2"]` |
| **B.3** | **`m2_combo2`** | **DEAD (quarantined)** | **YES (2 vectors)** | **4** | `scores_history.parquet` có **0 cột `score_m2_*`**; `RealityGapEvaluator` 100% fail ComboMeta; kéo chết `PF_MB_pa3` & `PF_MB_x2` (`COMPONENT_HEALTH_FAIL`) |
| **C.1** | **`m3_match2`** | LIVE (`win_207`, `win_215`, legacy 05/09) | **YES (3 vectors)** | **2** | 34% nhánh PCA ép `0.0`, chỉ 2% nhánh `m3_*`; `win_215` lấy **64.6% lãi từ 18 ngày overlap** + `p_abs` cùng cửa sổ 96s; Live DB WR chỉ **`13.16%`** (5W/33L) |
| **C.2** | **`m3_top2`** | **DEAD (0 champions)** | Clean ở WFO | **1** | `run_m3_on_the_fly` đã tắt, 453/453 trial âm (`-967..-1,057`); `run_allocator()` chia cố định `/3.0` làm loãng 33% Top2; `cache_m3_top_parquet` chạy rác mỗi ngày |
| **C.3** | **`m3_combo2`** | **DEAD (quarantined, `p_abs=1.0`)** | **YES (2 vectors)** | **3** | Live DB **0W/9L (0% WR)**; `score_m3_match2` sập phương sai `std=0.001266`; 57.5% in-sample L1 leak; 18-day micro-folds khóa `p_abs=1.0`; deadlock `>0.51` |
| **C.4** | **`m3_center_*` & `3D`** | **DEAD (0 champions)** | **YES (100% DIRECT LEAK)** | **4** | **Target `is_top3_center`/`match3_center_hits` lọt thẳng vào `X`!**; **`center_freq_30d` leak ngày `T`**; payout giả 400x/970x trên bài toán 1 chữ số; `L2588` bypass `min_pnl=+inf`; 3D VLTK đóng băng 140 ngày |
| **D.1** | **`m4_top2`** | **DISABLED (quarantined)** | **YES (2 vectors)** | **4** | **`center_freq_30d` leak ngày `T`** (`L1761-1778`); `TrainerTop2Sniper` tạo `Top2Marginalizer` rồi bỏ không (lỗ cấu trúc -93% + OOM 10Y); lệch scale `sum_normalized` (`~0.02`) vs `p_abs=0.50`; Drift Sentinel stub rỗng |
| **E.1** | **`m8_consensus`** | **DEAD (no artifact)** | **YES (2 vectors)** | **5** | **Crash `joblib.dump` vs `pickle.load`**; In-sample stacking leak; `match_2_hits` không binarize (`multi:softprob` + `avg_spw=51.3`); Cloud drop `.pkl`; `m8_integration_test.py` ghi đè `holdout_results.json` thật! |
| **F.1** | **`a_allocator` + PF** | **KẸT `NO_TRADE` (`date: null`)** | **YES (Fake CPCV)** | **6** | **Bug hoán đổi tham số `infer_date=None`** phá stale guard; **Fake CPCV 100% In-Sample**; 4/7 gen chết + tắt Circuit Breaker; B2 nén Match2 `<0.2875`; `grading_engine` chấm `NO_TRADE` là `WIN` & đọc `latest.json` xuyên ngày; `PF_MB_x2/pa3` chết |

---

## Section A — Nhóm M1 (Statistical Macro Models)

### A.1. `m1_match2`

#### 1. Đối chiếu Tài liệu vs Thực tế (Spec vs Reality)
- **Thiết kế:** Luồng thống kê thuần (`m1`) dự đoán `match_2_hits` (MB 27 giải, chi phí 115k / thưởng 400k offline), dùng 2-stage `HierarchicalStreamTrainer` (Macro `00-49` vs `50-99` + Micro), 5-D PCA fit trên Train + 16-D Market Regime, WFO/CPCV + Two-Tier Outer Gate + DSR ≥ 0.95.
- **Trạng thái các bug cũ (báo cáo `2026-11-01` & `2026-11-07`):**
  - **Đã vá trong code mới:** Loại `year` (`base_stream_trainer.py:426`), gỡ double-filter (`model_inference.py:1377-1397`), ưu tiên `best_gene.thr_pct` (`db_persistence.py:224-230`), bỏ `min_k=2` (`db_persistence.py:510-516`), làm tươi `regime_stats_12d_MB.parquet` (`max_date=2026-11-20`), bắt buộc lưu `_pca_encoder.pkl` cho model mới (`base_stream_trainer.py:1361-1388`).
  - **Vẫn đang hỏng ở Production:** Champion LIVE duy nhất `MB_m1_match2_win_572_0205_m1_match2.json` là **artifact legacy cũ 77 ngày (`2026-09-05`)** được miễn kiểm qua `config/ml_legacy_champions.json:11`. Nó **vẫn chia nhánh trên `year` (Gain #2 = 26.273)**, **38.3% tổng số nhánh (115/300, `pca_dim_2` #1 weight=36) bị ép `0.0`** do thiếu `_pca_encoder.pkl`, không có `.pkl` HierarchicalWrapper, và rơi vào **Static Attractor** (5 số `93,75,94,91,99` chiếm `60/82 = 73.2%` lệnh 90d; chọn `"93"` **14 ngày liên tiếp** `2026-08-31..09-13`).

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:93` / `cloud_train_pipeline.ipynb:165` → `trainer_match2.py --module m1 --fold-strategy forward` (Cloud Shard 4, `hub_client.py:422`).
2. **Features:** `BaseStreamTrainer.get_features()` (`base_stream_trainer.py:422-450`) bỏ `m2_*`, `m3_*`, `year`, **nhưng vẫn giữ toàn bộ cột Astro/Bazi/Qimen/News/MN-MT Bleed-Over + 16-D Regime**. `prepare_data()` (`L549`) ép nhãn `y = np.clip(y, 0, 1)`.
3. **ML / Optuna:** `optuna_wfo_m1_match2.db` có 569 COMPLETE / 8 PRUNED, `max_val = 251.45`. `_inner_cv()` (`L980`) huấn luyện **XGBClassifier phẳng** với GAN + time-decay weights (`L983-996`), `feature_weights = 10.0` cho cả `"bazi"` & `"qimen"` (`L1007-1020`), chấm multi-hit (`L1055-1056`).
4. **WFO / Outer Gate:** Đột ngột đổi sang 2-stage **`HierarchicalStreamTrainer`** (`L2277`) với GAN-only weights; Tier 1 (`L2418`) & Tier 2 Vault (`L2467`) **ép đếm binary hit (`+= 1`)** cắt `-13.9% EV`; Final Retrain (`L2689-2732`) fit trên **100% `df_full`** (ăn luôn 120d Vault!) và bỏ sạch sample weights.
5. **Sandbox Audit:** `reality_gap_evaluator.py` chạy `572_0205` trên `2026-08-23..2026-11-20` với `pca_dim_* = 0.0`, `p_abs=0.506`, `thr_pct=99.0` → 82 lệnh, 30 hit (`36.59% WR`), `+2,570,000 VND PASS` (`2026-11-21T00:57:53`). Live DB `table_model_signals` all-time: 24W / 23L / 1 PENDING (`2026-11-21: ["92"]`).
6. **Live Serving:** `validate_live_preprocessing()` (`preprocessing_bundle.py:31-35`) miễn kiểm nhờ SHA-256 legacy; `run_m1_m2_inference()` ghi log `[PCA-GUARD]` rồi ép `pca_dim_0..4 = 0.0`.

#### 3. Kết luận Data Leakage (`m1_match2`)
- **XÁC NHẬN 3 VECTOR LEAKAGE / SKEW ĐANG HOẠT ĐỘNG:**
  1. **Intraday MN/MT Same-Day Skew (P0):** `feature_engineer.py:1365-1401` + `lottery_tech_builder.py:65-80` bỏ qua tham số `is_inference`, nạp kết quả MN/MT cùng ngày `T` (**7/12 Top Gain features** của `572_0205`) lúc Train & Sandbox 90d, nhưng Live Inference chạy trước 16:15/17:15 nhận toàn `0.0`.
  2. **Overlap 14 ngày + Same-Window `p_abs` Calibration Leakage (P0):** `572_0205` lưu ngày `2026-09-05`, nhưng Audit 90d bắt đầu `2026-08-23` (14 ngày trùng `+390k VND`), và `p_abs = 0.506` được hiệu chuẩn lúc `2026-11-21T00:56:19` trên **chính cửa sổ 90 ngày đó**, chỉ **94 giây trước** khi chạy Audit (`00:57:53`)!
  3. **Final Retrain ăn luôn 120d Vault + Legacy `year` (P0/P1):** `base_stream_trainer.py:2689-2705` train bản cuối trên 100% `df_full`; `572_0205` giữ `year` ở Gain #2 (`26.273`).

#### 4. Danh mục Bug / Break / Gap (`m1_match2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BREAK** | `models_champion/MB_m1_match2_win_572_0205_m1_match2.json`, `config/ml_legacy_champions.json:11`, `src/mlops/preprocessing_bundle.py:31-35` | Legacy SHA-256 whitelist cho phép model cũ chạy LIVE khi mất `_pca_encoder.pkl` (115/300 = `38.3%` splits ép `0.0`), dính `year` (#2 Gain `26.273`), không có Micro `.pkl` → Static Attractor (`93,75,94,91,99` = 73.2% lệnh 90d; `"93"` 14 ngày liên tiếp). |
| **P0** | **BUG** | `src/strategy/feature_engineer.py:1365-1401`, `src/strategy/feature_builders/lottery_tech_builder.py:65-80` | `safe_bleed_over_inject` bỏ qua `is_inference`: 40 cột `mn_*/mt_*` (7/12 top gain của `572_0205`) có dữ liệu thật khi Train/Sandbox nhưng bằng `0.0` khi Live chạy trước giờ quay MN/MT. |
| **P0** | **LEAKAGE** | `models_champion/MB_m1_match2_win_572_0205_m1_match2_audit.json:14-16`, `cache/cio_confidence_thresholds.json:10-15`, `src/strategy/trainers/base_stream_trainer.py:2689-2705` | Audit 90d trùng 14 ngày pre-save (`+390k`), `p_abs=0.506` calibrate trên cùng cửa sổ trước 94 giây; Final Retrain dùng 100% `df_full` làm rò rỉ 120d Vault vào Audit hậu promote. |
| **P1** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:980, 1055-1056, 2274-2277, 2410-2420, 2462-2468, 2730` | Lệch 4 chiều: Inner CV (flat XGB + GAN+decay + multi-hit) ≠ Outer Gate (2-stage Hierarchical + GAN-only + binary-hit `-13.9% EV`) ≠ Final Retrain (no weights) ≠ Sandbox (`reality_gap_evaluator.py:740`, binary-hit). |
| **P1** | **BUG** | `src/strategy/trainers/hierarchical_trainer.py:176-185, 267-272, 314` | Gộp log-odds `0.35*logit(P_macro)+0.65*logit(P_micro)` giữa 2 thang `spw` lệch nhau (`~1.0` vs `~3.17`); `train()` chỉ trả về `macro_results`, bỏ rơi Micro metrics. |
| **P1** | **BUG** | `src/strategy/reality_gap_evaluator.py:521` | Đọc `threshold_pct` trước `gene.thr_pct` (bỏ sót fix `db_persistence.py:225`) → lệch `k` giữa Sandbox và Live trên JSON cũ. |
| **P1** | **BUG** | `cache/holdout_results.json` vs `*_572_0205_*_audit.json` | Split-brain state: `holdout_results.json` vẫn ghi `572_0205` là `-71,549,000 FAIL / production_safe: False`, trái ngược với `_audit.json` (`+2.57M PASS`). |
| **P1** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:434, 731-748, 1007-1020, 2011, 2491, 2571, 2794` | (a) M1 thống kê vẫn trộn Bazi/Qimen và boost `x10`; (b) `self.feature_cols` (`L2011`) & `self.target_col` (`L2491`) không tồn tại làm **chết Diversity Gate & Marginal IC**; (c) DSR hardcode `n_trials=50/1000`; (d) MAP-Elites `temporal_corr` luôn `0.0` (`L2794`). |
| **P2** | **GAP** | `src/dinhso_engine.py:1265-1266`, `src/pipeline/db_persistence.py:139-142` | Không có Drift Sentinel cho `m1_match2`; fallback glob ở `db_persistence.py:139-142` không lọc `quarantined`. |

---

### A.2. `m1_top2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Luồng thống kê dự đoán `is_top_2` (tỷ lệ nền `1.0%`, chi phí 10k / thưởng 700k offline, hòa vốn `1.4286%`). Báo cáo `combo2-to-top2-cross-stream-analysis.md` (735d OOS) đã chứng minh `m1_top2` thuần sụp đổ ngay từ Top-2 (`-28.57% ROI`), kém xa luồng chéo `m1_combo2 → top2`, nhưng chưa từng triển khai routing chéo.
- **Thực tế:** **TUYỆT CHỦNG 100%** — `0` champion trong `models_champion/`, `0` trong `quarantine/`, `0` tín hiệu mọi thời đại trong `dinhso.db`. `optuna_wfo_m1_top2.db` có **568 COMPLETE + 57 PRUNED trials với `MAX(value) = -538.555`** (0 trial dương!).

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:95` / `hub_client.py:411` (Shard 2) → `trainer_top2.py --module m1`.
2. **Features & Target:** `is_top_2` (`1/100` số/ngày), chung bộ feature & PCA như `m1_match2` (kể cả MN/MT bleed-over skew).
3. **ML / Optuna:** `scale_pos_weight ≈ 99.0` (`L567-573`) không calibrate (`calibrate_probabilities()` ở `L607` là dead code). Optuna quét `thr_pct in [0, 99]` (`L2074`) → **96% miền tìm kiếm phân bổ 4–100 số/ngày** (≥70 số lỗ ngay lập tức!).
4. **WFO / Outer Gate:** Đổi sang `HierarchicalStreamTrainer` chia nhóm bằng **`num % 3`** (`# Dummy frequency bucket`, `hierarchical_trainer.py:23-25`), xé nhỏ target 1% làm 3 phần vô nghĩa → `0` champion vượt qua.
5. **Sandbox & Live:** Không bao giờ tới được; ngoài ra `ModelRegistry.save_and_promote()` (`model_registry.py:19, 291`) đòi `val_auc >= 0.501` trong khi `BaseStreamTrainer.train()` lưu **PR-AUC (`~0.01–0.02`)** dưới key `"val_auc"`!

#### 3. Kết luận Data Leakage (`m1_top2`)
- Lỗi leak tĩnh 5 năm cũ (`leak-investigation-top2.md`) đã được thay bằng `causal_wfo.py`, **nhưng còn 2 vector:** (1) Intraday MN/MT same-day skew (`feature_engineer.py:1365-1401`) và (2) Final Retrain ăn luôn 120d Vault (`base_stream_trainer.py:2689-2705`).

#### 4. Danh mục Bug / Break / Gap (`m1_top2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BUG** | `src/strategy/trainers/hierarchical_trainer.py:23-25, 176-185, 210-211, 314` | Chia 3 nhóm Macro bằng `num % 3` (dummy bucket) xé nát nhãn 1% thành 3 Micro model siêu thưa; trộn logit lệch thang `spw=2` vs `spw=99`; trả sai metric Macro. |
| **P0** | **BREAK** | `src/strategy/trainers/base_stream_trainer.py:2073-2077, 567-573, 607-620` | Tìm kiếm `thr_pct in [0, 99]` khiến 96% trial phá sản (`568` trial, `MAX = -538.555`); `spw ≈ 99.0` không calibrate (`calibrate_probabilities` là dead code). |
| **P0** | **BUG** | `src/strategy/feature_engineer.py:1365-1401`, `src/strategy/feature_builders/lottery_tech_builder.py:65-80` | Intraday MN/MT same-day skew (`0.0` lúc Live vs có số liệu lúc Train/Sandbox). |
| **P1** | **BUG** | `src/mlops/model_registry.py:19, 291` vs `src/strategy/trainers/base_stream_trainer.py:792-796` | So sánh PR-AUC (`~0.01–0.02`) với ngưỡng `MIN_AUC_TO_PROMOTE = 0.501` — bất khả thi toán học! |
| **P1** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:980, 2011, 2491, 2689-2705, 2794` | Kế thừa toàn bộ lỗi nền: Flat Inner CV vs Hierarchical Outer Gate; Final Retrain ăn Vault; Diversity/Marginal IC/MAP-Elites hỏng. |

---

### A.3. `m1_combo2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Layer-2 **ComboMeta** (`trainer_combo_meta.py`, stream `cb2`) học 8 feature cấp cặp (`mean_score_a..is_double_head`) từ `scores_history.parquet`, dự đoán `cb2_won` (~7.09% base rate; chi phí 50k / thưởng 500k, hòa vốn `10.0%`).
- **Thực tế:** **DEADLOCK VĨNH VIỄN (`NO_SAFE_MODEL`)** dù vẫn được tick trong `config/trade_champions.json:5`.
  - `MB_m1_combo2_win_1500.json` bị **quarantine** (`-4,200,000 VND`, `WR 5.17%`); live `table_model_signals`: **4W / 42L (`8.70% WR`)**, dừng hẳn sau `2026-11-19`; `cio_confidence_thresholds.json:2-8` khóa `p_abs = 1.0` (`n_trades=18`).
  - Log Kaggle `2026-11-20` (`job_20261120_120630...shard1`): Fold 1 đạt `PnL=+1,500d, WR=13.33%, Bet=90, AUC=0.0773` nhưng bị loại ngay tại `L168` (`0.0773 > 0.51 == False`) → `NO_CANDIDATE`!

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:97` / `cloud_train_pipeline.ipynb:160` → `trainer_combo_meta.py --module m1 --stream cb2`. Legacy `trainer_combo2.py` vẫn bị gọi bởi `backtest_runner.py:10` (dùng nhãn sai `combo_2_hits = daily_lo_counts >= 2`).
2. **Features:** `ComboScoreExporter` chỉ chấm **180 ngày** (`scores_history.parquet`: `2026-05-25..2026-11-21`, 18,100 dòng) bằng champion `572_0205` hiện tại → `ComboFeatureEngineer` lấy Top-35/ngày (`595` cặp/ngày, `107,695` dòng).
3. **ML / CV:** Bỏ qua `--loops`, `--budget`, `--fold-strategy`; không có Optuna. Do chỉ có `181` ngày, CPCV (`>=240d`) & WFO (`>=561d`) đều fail → rơi xuống `PurgedTimeSeriesSplit` (~15–18 ngày val/fold). **Deadlock `L168`: `val_auc > 0.51` trên PR-AUC (`~0.07`).** Không có Vault/DSR.
4. **Sandbox Audit:** `RealityGapEvaluator` truyền ma trận 100 số L1 thay vì 8 cột CB2 → **`SCHEMA_DRIFT_MISSING_100%` ABORT**! File `win_1500_audit.json` chỉ `PASS` nhờ replay 30 lệnh cũ từ `TRADE_LOG` (`2026-08-16..08-30`).
5. **Live Serving:** **Lỗi tiềm ẩn P0 cực nguy hiểm (`ml_inference_runner.py:547-606`):** `load_m1_m2_models()` nạp `m1_combo2` ComboMeta vào `run_m1_m2_inference()` (8 cột cặp toàn `0.0` làm bẩn `B2_Calibrator`/`A_Allocator`); và khi `run_combo_meta_inference()` ghi `NO_TRADE`, `m1_combo2` bị bỏ khỏi `combo_written` (`L598`) khiến `save_all_signals_to_db` (`L606`) **GHI ĐÈ `NO_TRADE` bằng rác L1**!

#### 3. Kết luận Data Leakage (`m1_combo2`)
- **XÁC NHẬN TRIPLE DATA LEAKAGE (P0):**
  1. **L1 In-Sample Score Leakage:** `572_0205` (train đến `2026-09-05`) chấm ngược lại `2026-05-25..2026-09-05` → **104/181 ngày (`57.5%`) của `cb2_dataset_m1.parquet`** và **100% 15 ngày audit của `win_1500`** là điểm L1 In-Sample! (Top 4 Gain của `win_1500` đều là score L1 → OOS sập từ `20%` xuống `5.17%`).
  2. **Early-Stopping + `top_k` Selection Reuse:** Cùng 1 tập `X_val` (15–18 ngày) vừa dùng cho `early_stopping`, vừa quét chọn `top_k in [1,2,3,5]`, vừa báo cáo `"oos_pnl"`.
  3. **Kế thừa MN/MT Skew & PCA-zero** từ `572_0205`. *(Lưu ý: `co_occur_30d` tại `combo_feature_engineer.py:212` sạch vì có `.shift(1)`).*

#### 4. Danh mục Bug / Break / Gap (`m1_combo2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BUG** | `src/strategy/trainers/trainer_combo_meta.py:128, 168`, `src/strategy/trainers/base_stream_trainer.py:792-796` | Deadlock `val_auc (PR-AUC ~0.07) > 0.51` → loại sạch 100% model kể cả Fold dương (`+1,500d`, `WR=13.33%` ngày `2026-11-20`). |
| **P0** | **LEAKAGE** | `src/strategy/combo_score_exporter.py:93-95, 142-240`, `src/strategy/trainers/trainer_combo_meta.py:69-93, 127-154` | 57.5% `cb2_dataset_m1` là L1 In-Sample; 180d làm gãy CPCV/WFO; `X_val` bị tái sử dụng 3 lần (early stop + `top_k` + OOS PnL). |
| **P0** | **BREAK** | `src/strategy/reality_gap_evaluator.py:312-368, 560-590, 1242-1305` | Không hỗ trợ kiến trúc ComboMeta → luôn báo `SCHEMA_DRIFT_MISSING_100%` FAIL với mọi model ComboMeta mới. |
| **P0** | **BUG** | `src/scripts/ml_inference_runner.py:547-558, 594-606`, `src/pipeline/model_inference.py:858-888, 2468-2524` | `load_m1_m2_models` nạp ComboMeta vào nhánh L1 (bẩn Allocator) và `save_all_signals_to_db` **ghi đè `NO_TRADE`** của ComboMeta bằng rác L1! |
| **P1** | **BUG** | `src/strategy/combo_score_exporter.py:171-185`, `src/pipeline/model_inference.py:1976-1991, 2154, 2201, 2245-2299` | PCA trong exporter truyền sai tập cột bị nuốt exception; `_predict_combo_meta_pairs(meta_model, None)` là dead mock; `max(n_combos_target, k_recommended)` chỉ phóng to `top_k`; nhánh legacy L1 dùng `start_date=infer_date` (1 ngày, phá `gan`/`freq`). |
| **P1** | **BUG** | `src/strategy/trainers/trainer_combo_meta.py:39, 60-61, 226, 266-271` | Bỏ qua `--budget`/`--fold-strategy`/`--loops`; fallback payout `(1.0, 10.0)` lệch đơn vị với `* 1000.0` (`L226`); không Optuna/Vault/DSR. |
| **P2** | **HYGIENE** | `models_champion/MB_m1_combo2_win_1500_audit (1).json`, `cache/holdout_results.json` | File duplicate `(1).json` rác; `holdout_results.json` vẫn hiển thị model quarantined `win_1500` là `+1,050,000 PASS`. |

---

## Section B — Nhóm M2 (VLTK Personal / Astro Models)

> **Tổng quan họ M2:** **0/3 model được phép LIVE.** Cả 3 Optuna DB cục bộ (`optuna_wfo_m2_match2/top2/combo2.db`) có **100% trials COMPLETE âm PnL**. Kiểm tra đối chiếu với báo cáo cũ `m2-end-to-end-bugs-forensic-report.md`: **BUG M2-3 đã bị vá lỗi ngược (quên thêm từ khóa `"m2_"`)**, **BUG M2-1 còn nguyên lỗ hổng 115 ngày chưa settle (`2026-06-15..10-08`)**, chỉ BUG M2-6 (`regime_stats`) và M2-7 (`min_k=2`) được sửa triệt để.

### B.1. `m2_match2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Chuyên gia VLTK Personal / Astro Match2 (`m1_features` + 150 cột `m2_*` + 5-D PCA + 16-D Regime).
- **Thực tế:** Duy nhất 1 artifact legacy `MB_m2_match2_win_15_0129_m2_match2.json` (`2026-09-05`, flat JSON, không `_pca_encoder.pkl`, không `_preprocessing.json`), đã **QUARANTINED** ngày `2026-11-21` sau khi lỗ **`-4,410,000 VND`** (`ROI -9.26%`, `WR 26.09%`, 414 lệnh/82 ngày). `optuna_wfo_m2_match2.db`: `79/79` trial âm (`max = -121.47`). `PF_MB_x7_portfolio.json:13-18` đặt `m2_match2` ở `SHADOW`.

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:101` / `hub_client.py:423` (Shard 4) → `trainer_match2.py --module m2`.
2. **Features (`feature_engineer.py:413-484, 1175-1256`):**
   - **Lỗ hổng 115 ngày `hit_count = -1`:** Mọi scheduler (`orchestrator.py:95`, `dinhso_engine.py:2160`, `freshness_guard.py:201`) chỉ chạy `settle_vltk_signals --days 30` (không bao giờ `--all`), để lại **2,950 dòng MB `hit_count = -1` từ `2026-06-15..2026-10-08`** (52% cửa sổ Sandbox 90d bị ép `25` cột `m2_*_hit_rate_3d = 0.0`!).
   - **78/150 cột `m2_*` là rác:** 30 cột `sinh_count`/`khac_count` = `0` tuyệt đối (vì `*-Time` lưu JSON `list`, không phải `dict` tại `feature_engineer.py:451`); **48 cột trùng lặp tuyệt đối 5×** (`BZ/QM/MH-Time` tính ngoài vòng lặp user ở `backfill_vltk_signals.py:130-136` rồi nhân bản cho 5 user!).
   - **4/10 cột Bazi/Qimen hằng số 0-variance:** `bazi_day_element = "Unknown"` (`bazi_qimen_builder.py:27`), `bazi_hour_branch = '酉'`, `tiet_khi_sin = 0.0`, `tiet_khi_cos = 1.0` (`regional_astro_cache.parquet` có 0 `jieqi`).
   - **Mất tín hiệu M2 ngày `T`:** Bản vá lookahead đẩy `date_lag1 = T-1` (`L1141`) nhưng không tạo cột `m2_*_current` như M3.
3. **ML / Optuna:** **Lỗi vá hỏng BUG M2-3 (`base_stream_trainer.py:731-743, 1007-1015`)** — thêm `"m2"` vào `if module_name in ("m1","m2","m3")` với `boost_val=15.0`, **nhưng danh sách từ khóa thiếu `"m2_"`!** → 150 cột `m2_*` bị dìm **1:15** so với `gan`/`shadow` của M1!
4. **WFO / Outer Gate & Sandbox:** Kế thừa lỗi lệch Inner CV (flat, multi-hit) vs Outer Gate (Hierarchical, binary-hit) vs Sandbox (binary-hit). Artifact `win_15_0129` có `121/700` splits PCA ép `0.0` và `19` splits vào `year` (Rank #5 Gain `23.375`).
5. **Live Serving & Portfolio:** `pa_x7()` (`portfolio_spec.py:76, 91-93`) **không kiểm tra `component_modes['m2_match2'] == "SHADOW"`**, chỉ ăn may trả `[]` vì `m2_match2` không còn tín hiệu mới sau `2026-11-19`.

#### 3. Kết luận Data Leakage & Skew (`m2_match2`)
- **Temporal Lookahead:** Hết trong `feature_engineer.py` (`date_lag1 = T-1`), **nhưng artifact `win_15_0129` vẫn dính `year` leakage (19 splits, Gain #5)**.
- **Train-Serve Skew Cực Nặng:** 17.3% splits PCA = `0.0`; 52% cửa sổ audit `hit_rate_3d = 0.0`; `gene.thr_pct = 99.0` lệch `best_gene.thr_pct = 95.0`; `FeatureCacheManager` (`feature_engineer.py:129`) không hash `skip_m2` vào `cache_key`; 150 cột gắn cứng vào 5 MD5 hash user dễ gãy schema.

#### 4. Danh mục Bug / Break / Gap (`m2_match2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:731-743, 1007-1015` | **Broken fix BUG M2-3:** `feature_weights` boost `15.0` nhưng danh sách từ khóa **thiếu `"m2_"`** → toàn bộ 150 cột `m2_*` mang trọng số `1.0`, bị lấn át 15:1 bởi M1. |
| **P0** | **BUG** | `src/orchestrator.py:95`, `src/dinhso_engine.py:2160`, `src/pipeline/freshness_guard.py:137, 201` | Chỉ chạy `settle_vltk_signals --days 30` & không xuất lại parquet → **2,950 dòng MB `hit_count = -1` suốt 115 ngày (`2026-06-15..10-08`)**, xóa trắng 25 cột `m2_*_hit_rate_3d` trên 47/90 ngày Audit! |
| **P0** | **BREAK** | `models_champion/MB_m2_match2_win_15_0129_m2_match2.json` | Artifact duy nhất thiếu `_pca_encoder.pkl` (121/700 splits = `0.0`), dính `year` (19 splits), flat JSON, lỗ `-4,410,000 VND` (`WR 26.09%`). |
| **P1** | **BUG** | `src/strategy/feature_engineer.py:451-483`, `src/scripts/backfill_vltk_signals.py:130-191`, `src/strategy/feature_builders/bazi_qimen_builder.py:27-46` | 78/150 cột `m2_*` là rác (30 all-zero `sinh/khac` + 48 bản sao 5× của `*-Time`) + 4/10 cột Bazi/Qimen hằng số 0-variance. |
| **P1** | **BUG** | `src/strategy/portfolio/portfolio_spec.py:76, 91-93` | `pa_x7()` không kiểm tra `required_mode: "SHADOW"` của `m2_match2` — rủi ro bỏ phiếu vào lệnh LIVE nếu `m2_match2` ghi signal SHADOW. |
| **P1** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:980, 1056, 2386, 2418` vs `reality_gap_evaluator.py:740` | Lệch Flat Inner CV vs Hierarchical Outer Gate và lệch multi-hit vs binary-hit. |
| **P2** | **GAP** | `src/strategy/feature_engineer.py:129-133, 1175-1235`, `src/scripts/generate_daily_vltk.py` | Thiếu tín hiệu M2 ngày `T`; không có generator M2 sau `2027-06-09`; `cache_key` thiếu `skip_m2`; nhiều nơi glob `*.json` bỏ sót `.pkl` mới. |

---

### B.2. `m2_top2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Chuyên gia Top2 (1% base rate, payout ×70) nhánh M2 VLTK Personal.
- **Thực tế:** **TUYỆT CHỦNG 100%** — `0` file trong `models_champion/`, `0` tín hiệu trong `dinhso.db`, `optuna_wfo_m2_top2.db` có **93/93 trial âm sâu (`max = -1,017.46`, `min = -9,711.64`)**. Vẫn tiêu tốn tài nguyên Cloud Shard 1 (`hub_client.py:405`) mỗi đêm.

#### 2. Trace Toàn Chuỗi & Điểm Gãy Đặc Thù
- Kế thừa trọn bộ lỗi dữ liệu/trọng số của `m2_match2` (thiếu `"m2_"` trong `feature_weights`, 115 ngày `hit_count=-1`, 78/150 cột rác) + lỗi kiến trúc `m1_top2` (`num % 3` dummy macro grouping, `thr_pct in [0, 99]`, `max_l_streak_limit <= 80`, `spw=99` không calibrate).
- **Lệch ngữ nghĩa đặc thù:** `settle_vltk_signals.py:130` & `backfill_vltk_signals.py:148` tính `hit_count` theo **27 giải Match2**, KHÔNG phải Giải Đặc Biệt `is_top_2` → 25 cột `m2_*_hit_rate_3d` nhiễu hoàn toàn với bài toán Top2!
- **Lỗi gán nhầm model ở Swarm Consensus (`swarm_consensus_matrix.py:392`):** `_find_model_idx(model_names, ["m2_top2", "top2"])` dùng substring fallback `"top2"`, âm thầm gán nhầm `m2_top2` sang `m4_top2`/`m1_top2` khi `m2_top2` vắng mặt!
- **Lệch thang `p_abs`:** `candidate_harvester.py:234` đặt fallback `BASE_RATES["top2"] = 0.025` trong khi model `spw=99` xuất raw proba quanh `~0.50` → Confidence Gate luôn pass 100%!

#### 3. Kết luận Data Leakage & Skew (`m2_top2`)
- Temporal lookahead sạch trong `feature_engineer.py` hiện tại (artifact retired `win_-528` có 222 splits vào `year`), nhưng **Train-Serve & Semantic Skew cực cao** (`num % 3` vs Flat CV, `hit_rate_3d` Match2 vs Top2, `p_abs=0.025` vs `~0.50`, substring hijacking).

#### 4. Danh mục Bug / Break / Gap (`m2_top2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BREAK** | `models/optuna_wfo_m2_top2.db`, `models_champion/` | 0 champion, 93/93 trial âm sâu (`max=-1,017.46`), vẫn bị dispatch Cloud Shard 1. |
| **P0** | **BUG** | `src/strategy/trainers/hierarchical_trainer.py:23-25, 210-211, 273-309` | Chia dummy `num % 3` xé nhỏ mẫu dương 1% (~12 mẫu/năm/group). |
| **P0** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:741, 1013`, `src/orchestrator.py:95` | Thiếu từ khóa `"m2_"` trong `feature_weights x15` + lỗ hổng 115 ngày `hit_count=-1`. |
| **P1** | **BUG** | `src/strategy/swarm_consensus_matrix.py:392` | Substring fallback `["m2_top2", "top2"]` gán nhầm `m2_top2` bằng `m4_top2`/`m1_top2` khi `m2_top2` vắng mặt. |
| **P1** | **BUG** | `src/mlops/candidate_harvester.py:234`, `src/scripts/settle_vltk_signals.py:130` | `BASE_RATES["top2"]=0.025` lệch thang `spw=99` (`~0.50`); `m2_*_hit_rate_3d` đo hit 27 giải thay vì Top2. |
| **P2** | **GAP** | `src/strategy/trainers/base_stream_trainer.py:2062, 2073-2074, 2089` | Miền `thr_pct [0..99]` và `max_l_streak_limit <= 80` không phù hợp tần suất 1%. |

---

### B.3. `m2_combo2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Layer-2 Pair Meta-Learner (`ComboMetaTrainer`) học từ `score_m2_*` trong `scores_history.parquet`.
- **Thực tế:** **DEADLOCK KÉP TOÀN CHUỖI & KÉO CHẾT 2 PORTFOLIO:**
  - Champion legacy L1 `MB_m2_combo2_win_1410_0318_m2_combo2.json` (244 features) bị quarantine ngày `2026-11-19` sau khi lỗ **`-18,500,000 VND`** (`ROI -42.53%`, `WR 5.75%` / 870 vé).
  - **`scores_history.parquet` có đúng ZERO cột `score_m2_*`** (chỉ có `score_m1_match2`, `score_m3_match2`) → `ComboFeatureEngineer.build_cb2_dataset("m2")` trả DataFrame rỗng → không thể train lẫn serve!
  - **`PF_MB_pa3_portfolio.json:13-18` & `PF_MB_x2_portfolio.json:13-18` vẫn ghim cứng `win_1410_0318` ở `required_mode: LIVE`** → kéo chết cả 2 portfolio thành `NO_TRADE (COMPONENT_HEALTH_FAIL)` ngày `2026-11-20` & `2026-11-21`!

#### 2. Trace Toàn Chuỗi & Điểm Gãy Đặc Thù
- **Cloud Dispatch Break:** `m2_combo2` chạy ở Shard 1 (`hub_client.py:403`) song song với `m2_match2` ở Shard 4 (`L423`); `cloud_train_pipeline.ipynb` không chạy `ComboScoreExporter` trước khi train ComboMeta.
- **L1 Exporter Deadlock (`combo_score_exporter.py:21-43, 176-185`):** `ModelRegistry.get_best_model_path("m2", st)` trả `None` cho mọi stream M2 → return sớm không có `score_m2_*`. Ngay cả khi có model mới, L176 truyền sai toàn bộ `num_cols` vào `pca.transform()` làm nuốt exception và ép PCA = `0.0`.
- **Trainer & Audit Deadlocks:** Giống `m1_combo2` (`val_auc > 0.51` trên PR-AUC; `RealityGapEvaluator` 100% `SCHEMA_DRIFT_MISSING_100%`; `trainer_combo_meta` bỏ qua `--budget`/`--loops`/`--fold-strategy`; `model_inference.py:2324` lọc `p_abs` trong khi trainer không lọc `p_abs`).

#### 3. Kết luận Data Leakage & Skew (`m2_combo2`)
- **NẶNG:** In-sample L1 meta-leakage (`ComboScoreExporter`), tái sử dụng `X_val` 3 lần (early-stop + `top_k` + OOS PnL), 100% schema break giữa Trainer (8 pair features) vs Audit (100 L1 features), và lệch quy tắc chọn `p_abs`/`top_k` lúc Live.

#### 4. Danh mục Bug / Break / Gap (`m2_combo2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BREAK** | `src/strategy/combo_score_exporter.py:21-43`, `src/strategy/combo_feature_engineer.py:147-155`, `cache/combo_scores/scores_history.parquet` | `scores_history.parquet` có **0 cột `score_m2_*`** → `build_cb2_dataset("m2")` trả DataFrame rỗng, khóa chết hoàn toàn train & serve. |
| **P0** | **BREAK** | `src/strategy/reality_gap_evaluator.py:562-590, 1242` | `RealityGapEvaluator` luôn nạp ma trận L1 → 100% fail `SCHEMA_DRIFT_MISSING_100%` với mọi model ComboMeta. |
| **P0** | **BUG / LEAKAGE** | `src/strategy/trainers/trainer_combo_meta.py:72-93, 127-172`, `src/strategy/combo_score_exporter.py:82-240` | Deadlock PR-AUC `> 0.51`; In-Sample L1 meta-leakage; 3× reuse `X_val`; không có Vault/DSR. |
| **P0** | **BREAK** | `models_champion/PF_MB_pa3_portfolio.json:13-18`, `PF_MB_x2_portfolio.json:13-18`, `src/strategy/portfolio/portfolio_executor.py:121-131` | Cả 2 portfolio ghim cứng `win_1410_0318` (đã quarantine) ở `LIVE` → kéo chết cả `PF_MB_pa3` & `PF_MB_x2` thành `COMPONENT_HEALTH_FAIL`. |
| **P1** | **BUG** | `src/mlops/hub_client.py:403, 423`, `src/strategy/combo_score_exporter.py:176-185`, `src/pipeline/model_inference.py:2154, 2285-2299, 2324` | Shard 1 (`m2_combo2`) chạy song song Shard 4 (`m2_match2`) không export score; PCA exporter truyền sai chiều; selection rule `p_abs`/`top_k` lệch giữa train & live. |

---

## Section C — Nhóm M3 (VLTK Autoregressive 2D & 3D Models)

> **Đối chiếu 17 lỗi cũ (`m3-end-to-end-bugs-forensic-report.md`, Nov 8):** Đã vá `M3-1` (2D MB đã sống đến `2026-11-21`, nhưng MT/MN vẫn 0 dòng & 3D đóng băng `2026-07-04`), `M3-2` (tắt `run_m3_on_the_fly`), `M3-11` (`settle_vltk_signals`), `M3-14` (`ConsensusRouter` MB). **Vẫn mở hoặc nặng thêm:** `M3-3/M3-4` (active champions mất PCA & chỉ 2% nhánh `m3_*`), `M3-5` (`p_abs=1.0`), `M3-7` (`m3_top2` chết), `M3-8` (`feature_weights` pha loãng), `M3-9` (`MLBrain` đóng băng `2026-06-16`), `M3-10` (3D chết), `M3-13` (tạo 5 cặp cột trùng lặp 100%), `M3-15` (`vltk_meta_learner.xgb` & `month % 3`), **`M3-16` (nặng hơn: `score_m3_match2` tụt `std = 0.001266`!)**.

### C.1. `m3_match2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Luồng VLTK Autoregressive Match2 khai thác 5 động cơ (`NUM_5digit`, `WX_BongDuong`, `LS_DoiXung`, `MH_TienThien`, `IC_6Hao`) qua `HierarchicalStreamTrainer` + PCA + WFO/Outer Gate.
- **Thực tế:** Hai champion đang LIVE (`MB_m3_match2_win_207_0421` và `MB_m3_match2_win_215_0120`) đều là **flat XGBoost JSON cũ ngày `2026-09-05`** (trước backfill VLTK!):
  - Chỉ **6/300 splits (`2.0%`)** dùng `m3_*`, nhưng **103/300 (`34.3%`) và 102/300 (`34.0%`) splits dùng `pca_dim_0..4`** — toàn bộ bị ép `0.0` do không có `_pca_encoder.pkl` (miễn kiểm qua legacy whitelist `ml_legacy_champions.json:24-25`), cộng `3–4` splits vào `year`.
  - Kết quả Static Attractor: `win_207_0421` chỉ chọn `26/100` số trong 90 ngày, **50% lệnh (`42/84`) dồn vào đúng 3 số `93` (×17), `91` (×14), `75` (×11)**.
  - **Hiệu suất Live thực tế trong `dinhso.db` (`2026-09-28..2026-11-21`):** **5 WIN / 33 LOSE (`13.16% WR` so với hòa vốn `28.75%`)**, 12 NO_TRADE, 1 PENDING (`2026-11-21: ["92"]`).
  - Bản retrain hậu vá `win_3840_4a664062a3b8.pkl` (`2026-11-08`, có Hierarchical + PCA) vẫn có **0 cột `m3_*` trong Top-20 Gain** và fail audit (`-1,574,740 VND`, `WR 21.37%`).

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `autotrain_config.json:32` / `hub_client.py:429` (Shard 5) → `trainer_match2.py --module m3`.
2. **Features:** `table_vltk_signals.parquet` (18,815 dòng, chỉ có MB, sạch causal `T-1`). Tuy nhiên `feature_engineer.py:1271-1281` sinh **5 cặp cột trùng lặp 100%** (`{m3_key}` == `{m3_key}_current`).
3. **ML / Optuna:** `optuna_wfo_m3_match2.db`: Fold 1 `-176.77`, Fold 2 `+456.11`, Fold 3 `-47.19`. `feature_weights` (`L738-742, L1010-1014`) gắn cùng mức `15.0` cho `m3_` lẫn `gan/nhip/bazi/shadow/qimen` → pha loãng hoàn toàn lợi thế trọng số M3!
4. **WFO / Outer Gate:** Lệch Flat Inner CV vs Hierarchical Outer Gate; Outer Gate (`L2411-2420, L2456-2468`) drop multi-hit; `_save_swarm_champion_with_audit` (`L1333, 1489-1565`) đặt tên file theo `pnl_10y` (`win_3840`) nhưng ghi `oos_pnl = -801` gây lệch đơn vị `49.1%` khi audit.
5. **Sandbox Audit & Live Serving:** 3 model quarantined (`win_113`, `win_220`, `win_337`) vẫn nằm ở thư mục gốc `models_champion/`; `db_persistence.py:692-693` để sót tag cũ `[M3 — MetaOptimizer PASS]` trên hàng `2026-11-21`.

#### 3. Kết luận Data Leakage (`m3_match2`)
- **Feature `table_vltk_signals`:** **SẠCH (CAUSAL)** — kiểm chứng trực tiếp các ngày `2026-06-14`, `06-15`, `11-19`, `11-20` khớp 100% `NumerologyEngine(DB[T-1])`.
- **Active Champions (`win_207_0421` & `win_215_0120`):** **LEAKAGE NGHIÊM TRỌNG (3 NGUỒN):**
  1. **Trùng 14–18 ngày In-Sample trong Audit 90d (`2026-08-23..2026-11-20`):**
     - `win_215_0120` (`+1,485,000 VND` tổng): giai đoạn trùng đến `harvested_at` (`<=2026-09-09`, 16 lệnh) chiếm **`+960,000 VND` (`64.6%` tổng lãi!, `43.75% WR`)**; phần thuần OOS `>2026-09-09` (65 lệnh) chỉ còn `30.77% WR` / `+525k` (nhiễu).
     - `win_207_0421` (`+1,540,000 VND` tổng): thuần OOS `>2026-09-05` là `24/70` (`34.29% WR`, `+1,550k`), nhưng 50% lệnh dồn vào 3 số tĩnh `93/91/75` với PCA bị ép `0.0`.
  2. **Same-Window `p_abs` Calibration Leakage:** Cả hai model calibrate `p_abs` (`0.503` / `0.5052`) lúc `2026-11-21T00:56:19` — **96 giây trước** khi Audit chạy trên chính cửa sổ 90 ngày đó (`00:57:55/58`).
  3. **98.1% In-Sample `oos_audit.jsonl` + `year` splits:** File `_oos_audit.jsonl` (`2024-09-03..2026-09-21`) có `727/741` ngày là In-Sample; model vẫn còn 3–4 splits vào `year`.

#### 4. Danh mục Bug / Break / Gap (`m3_match2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BUG** | `src/mlops/preprocessing_bundle.py:31-35`, `config/ml_legacy_champions.json:24-25`, `src/pipeline/model_inference.py:1140-1152, 1205-1206` | Legacy whitelist cho phép `win_207` & `win_215` chạy LIVE dù **34% splits PCA bị ép `0.0`** và chỉ 2% splits dùng `m3_*` → Live DB WR rớt còn **`13.16%`** (5W/33L). |
| **P0** | **LEAKAGE** | `src/strategy/reality_gap_evaluator.py:1536-1545`, `MB_m3_match2_win_215_0120_*_audit.json` | Audit 90d không kẹp `window_start > trained_at` và dùng `p_abs` calibrate trước 96 giây trên cùng cửa sổ → `win_215_0120` lấy **64.6% lãi** từ 18 ngày overlap. |
| **P1** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:2411-2420, 2456-2468, 980, 1333, 1489-1565` | Outer Gate/Vault drop multi-hit; Flat Inner CV ≠ Hierarchical Outer Gate; lỗi lệch đơn vị filename `win_3840` vs `oos_pnl=-801`. |
| **P1** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:738-742, 1010-1014`, `src/strategy/feature_engineer.py:1271-1281` | `feature_weights` pha loãng (boost `m3_` bằng đúng `gan/bazi/qimen` = `15.0` → `win_3840` có `0` cột `m3_*` trong Top-20 gain); sinh 5 cặp cột trùng lặp 100% (`m3_key == m3_key_current`). |
| **P2** | **HYGIENE** | `src/pipeline/db_persistence.py:692-693`, `cache/holdout_results.json`, `models_champion/` | Sót tag cũ trên DB; 3 model quarantined nằm ở root `models_champion/`; `holdout_results.json` thiếu `win_207` và lỗi nhân 1000× `win_220` (`-94.8M`). |

---

### C.2. `m3_top2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thực tế:** **CHẾT HOÀN TOÀN (`0` champions).** `run_m3_on_the_fly()` đã bị khóa về `return []` (`model_inference.py:908-914`) trong khi chưa có champion WFO nào vượt Outer Gate (`optuna_wfo_m3_top2.db`: **453/453 trial âm**, best `-967.73` đến `-1,057.22`). Live DB all-time: **1W / 18L (`5.26% WR`), 26 NO_TRADE**.

#### 2. Điểm Gãy Đặc Thù & Danh mục Bug / Break / Gap (`m3_top2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BREAK** | `src/pipeline/model_inference.py:908-914`, `models/optuna_wfo_m3_top2.db` | Tắt on-the-fly trước khi có WFO champion thay thế (453/453 trial âm sâu) → luôn ghi NO_TRADE (`conf=0.0`). |
| **P1** | **BUG** | `src/pipeline/model_inference.py:1699, 1711-1715` | `run_allocator()` tính `cons_t = (m1_t + m2_t + m3_t) / 3.0` chia cứng cho `3.0` kể cả khi `m3_top2`/`m2_top2` vắng mặt (`0.0`), làm **loãng 33.3%–66.7% đồng thuận Top2**! |
| **P1** | **BUG** | `src/strategy/trainers/hierarchical_trainer.py:23-25`, `src/strategy/trainers/base_stream_trainer.py:980, 2073-2074` | Dummy `num % 3` xé nhỏ nhãn 1%; Flat Inner CV vs Hierarchical Outer Gate; `thr_pct in [0, 99]` gây phá sản hàng loạt. |
| **P2** | **GAP** | `src/orchestrator.py:104`, `src/strategy/cache_m3_top_parquet.py:14-89`, `src/strategy/ml_brain.py:82-89` | `orchestrator.py:104` vẫn chạy `cache_m3_top_parquet` mỗi ngày xây 36,200 dòng parquet (`use_cache=False`) cho nhánh đã chết; `MLBrain` đóng băng từ `2026-06-16`. |

---

### C.3. `m3_combo2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thực tế:** **GÃY TOÀN CHUỖI, QUARANTINED & KHÓA `p_abs = 1.0`.**
  - Duy nhất `MB_m3_combo2_win_100.json` (`2026-11-08`, chỉ có **18 lệnh / 2 thắng** trên 18 ngày `2026-08-30..09-16`, Live DB **0W / 9L = `0.00% WR`**) bị quarantine `2026-11-21`, nhưng `m3_combo2` vẫn được tick trong `config/trade_champions.json:7`.
  - **`score_m3_match2` trong `scores_history.parquet` sụp đổ phương sai nghiêm trọng hơn cả Nov 8: `std = 0.001266`** (range `[0.4918, 0.5077]`, gần như hằng số nhiễu!).
  - `cio_confidence_thresholds.json` khóa cứng `p_abs = 1.0` (`insufficient_sample_default_block`, `n_trades=18`).

#### 2. Kết luận Data Leakage (`m3_combo2`)
- **LEAKAGE P0 NGHIÊM TRỌNG:**
  1. **57.5% In-Sample L1 Score Leakage:** `104/181` ngày (`2026-05-25..09-05`) trong `scores_history.parquet` (và `7/18` ngày audit của `win_100`) được chấm In-Sample bởi `win_207_0421`.
  2. **In-Fold `top_k` Snooping (`trainer_combo_meta.py:137-155`):** Tối ưu `top_k in [1,2,3,5]` trực tiếp trên `X_val` rồi ghi làm `holdout_pnl` mà không có Vault/DSR.

#### 3. Danh mục Bug / Break / Gap (`m3_combo2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **LEAKAGE** | `src/strategy/combo_score_exporter.py:82-240` | Chấm ngược In-Sample bằng L1 champion hiện tại (57.5% dữ liệu bị leak) thay vì Out-Of-Fold predictions. |
| **P0** | **BUG** | `src/strategy/combo_score_exporter.py:170-185, 234-240`, `cache/combo_scores/scores_history.parquet` | `score_m3_match2` sập phương sai `std = 0.001266` do L1 mất PCA; exporter chỉ log warning `<0.005` rồi vẫn ghi cột nhiễu vào parquet! |
| **P0** | **BUG** | `src/strategy/trainers/trainer_combo_meta.py:72-92, 128, 165-171`, `cache/cio_confidence_thresholds.json` | Deadlock `val_auc (PR-AUC) > 0.51`; lookback 180d làm gãy CPCV/WFO tạo fold 18 ngày (`n_trades=18 < 20`) → khóa vĩnh viễn `p_abs = 1.0`; `RealityGapEvaluator` fail 100% `SCHEMA_DRIFT`. |
| **P1** | **LEAKAGE / BREAK** | `src/strategy/trainers/trainer_combo_meta.py:39, 137-171, 265-271`, `cloud_train_pipeline.ipynb` Cell 4 | `top_k` snooping trên `X_val`, không có Vault/DSR/Optuna; Cloud không chạy `ComboScoreExporter` trước khi train. |
| **P2** | **BUG** | `src/strategy/combo_pnl_evaluator.py:36`, `models_champion/MB_m3_combo2_win_100_oos_audit.jsonl:2` | Ghi chuỗi numpy hỏng `"(np.int64(4), np.int64(38))"` trong log audit; còn tồn tại `trainer_combo2.py` cũ gây nhập nhằng. |

---

### C.4. `m3_center_match3`, `m3_center_top3` (và `m3_match3`, `m3_top3`)

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế:** Theo `match3_top3_gap_analysis.md:10,49`, hệ thống đã bỏ kiến trúc 4-model Cross-Join (`center_*`) để chuyển sang Unified 3-Digit Ranker (`TrainerTop3`/`TrainerMatch3`). Tuy nhiên `autotrain_config.json:39-40` và `hub_client.py:414,420,427,428` (`STAGE1_BASE_MODELS`) **vẫn còn danh sách cả 4 model này**.
- **Thực tế:** **0 champions**, `optuna_wfo_m3_center_match3.db` trống (0 trials), `optuna_wfo_m3_top3.db` 219/219 trial thua nặng (`-8,325` → `-781,000`), `table_vltk_signals_3d = 0 rows`, `docs/data/m3_signals_3d.parquet` đóng băng **140 ngày từ `2026-07-04`**.

#### 2. Kết luận Data Leakage (`m3_center_*` & `3D`)
- **LEAKAGE THẢM HỌA P0 (2 LỖI RÒ RỈ TRỰC TIẾP 100%):**
  1. **Target Lọt Thẳng Vào Input `X` (`base_stream_trainer.py:425-431`):** `meta_cols` liệt kê `'is_top3'`, `'match3_hits'` nhưng **QUÊN `'is_top3_center'` và `'match3_center_hits'`** → nhãn đích được đưa trực tiếp vào `X_train`/`X_val` và cả PCA (`PR-AUC ≈ 1.000` giả tạo)!
  2. **Same-Day Target Leakage ở `center_freq_30d` (`feature_engineer.py:1757-1779` & `L2421-2443`):** `center_tracker[c_str]["history"].append(is_hit)` chạy **TRƯỚC** khi tính `sum(history)` cho ngày `T` → rò rỉ kết quả ngày `T` trên toàn bộ cả 4 model 3D (`m3_center_top3`, `m3_center_match3`, `m3_top3`, `m3_match3`) và `m4_top2`!

#### 3. Danh mục Bug / Break / Gap (`m3_center_*` & `3D`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **LEAKAGE** | `src/strategy/trainers/base_stream_trainer.py:425-431`, `trainer_center_top3.py`, `trainer_center_match3.py` | **100% Direct Target-in-Features Leakage:** `is_top3_center` và `match3_center_hits` không có trong `meta_cols` → lọt thẳng vào `X` và PCA! |
| **P0** | **LEAKAGE** | `src/strategy/feature_engineer.py:1757-1779, 2421-2443` | **Same-Day Lookahead Leakage:** `center_freq_30d` cộng `is_hit` của chính ngày `T` trước khi xuất feature ngày `T` (còn Inference chỉ cộng 30 ngày quá khứ → vừa leak vừa skew!). |
| **P0** | **BUG** | `src/strategy/trainers/base_stream_trainer.py:2588` vs `trainer_center_*.py:28-32`, `trainer_top3.py:26`, `trainer_match3.py:30` | Vòng WFO chính `L2588` hardcode `pnl_10y > 0`, **bỏ qua hoàn toàn `get_min_pnl_to_promote()`** → cho phép `center_*` (`min_pnl=+inf`) bị leak promote chui, trong khi chặn chết `TrainerTop3`/`TrainerMatch3` (`min_pnl=-inf`). |
| **P0** | **BUG** | `payout_config.json:9-10, 15-16`, `src/strategy/evolutionary_gym.py:56, 59`, `src/strategy/reality_gap_evaluator.py:126, 129` | Áp payout 3 chữ số **400× (`4000/10`)** cho bài toán 1 chữ số `center_top3` (tỷ lệ nền `10%`!) và `2000/115` cho `center_match3` (`~91%` hit!) → đoán mò đạt `+3,900% ROI` giả! |
| **P1** | **BUG** | `src/strategy/trainers/trainer_center_match3.py:10, 25-26`, `src/strategy/feature_engineer.py:2023-2051, 2327-2610` | `TrainerCenterMatch3` không override `prepare_data`/`train` nên ép count target thành binary `~91%` toàn số `1`; `m3_center_*` có **0 feature M3/VLTK**; `m3_signals_3d.parquet` đóng băng `2026-07-04`, `table_vltk_signals_3d = 0 rows`. |
| **P1** | **BREAK** | `src/pipeline/model_inference.py:858, 964-974`, `autotrain_config.json:39-40`, `src/mlops/hub_client.py:414-428` | `center_*` không có trong `STREAMS` của `load_m1_m2_models`, không có nhánh infer 10 dòng, nhưng vẫn chiếm slot Cloud/Local config. |
| **P2** | **BUG** | `src/strategy/feature_engineer.py:1649, 1667, 2331` | Hardcode bảng `DailyDraw` (MB only), bỏ qua `MT`/`MN`. |

---

## Section D — Nhóm M4 (3-Digit Sniper)

### D.1. `m4_top2`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế (`sprint58-council-review.md`):** Giữ không gian 1,000 số (`is_top_3`) rồi marginalize về 100 số (`Top2Marginalizer`), tối ưu ngưỡng theo payout Top2 (`×70`), chạy Forward Gate + 30d Shadow + Drift Sentinel 20:15 (SPRT/Binomial/PSI/KL) + Champion/Challenger Gate.
- **Thực tế:** Đã bị **disable ở Live** (`config/trade_champions.json:31-34, 194-199`: thua 28/28 ngày do Noisy-OR thổi phồng proba lên `99.95%`), **nhưng vẫn còn trong `autotrain_config.json:27, 50`** đốt GPU mỗi đêm!
  - Artifact `MB_m4_top2_win_0_3cd1899` **KHÔNG phải do `TrainerTop2Sniper` huấn luyện** mà là bản copy từ `MB_m1_top3_win_0_3cd1899.json` (`2016-06-01..2026-07-30`).
  - `TrainerTop2Sniper` khởi tạo `self.marginalizer = Top2Marginalizer()` (`L33`) rồi **KHÔNG BAO GIỜ GỌI** trong lúc train/WFO!
  - Drift Sentinel 20:15 (`dinhso_engine.py:1325`) là **stub rỗng** (`recent_hits=[]`).

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:119` / `cloud_train_pipeline.ipynb:153-154` → `trainer_top2_sniper.py --module m4`.
2. **Features:** `build_3digit_dataset()` (`feature_engineer.py:1527-2260`), 1,000 dòng/ngày (`3.76M × 107` trên 10Y → đỉnh RAM `13.5–18 GB` gây Kaggle OOM `SIGKILL`).
3. **ML / Optuna / WFO:** Chạy thẳng `BaseStreamTrainer` trên nhãn `is_top_3` (`0.1%` base rate) với payout `top2` (`×70`) **mà không marginalize về 100 số và không chấm `is_top_2`** → kỳ vọng toán học `0.001 × 70 = 0.07` (lỗ cấu trúc **-93%**!). `optuna_wfo_m4_top2.db` cục bộ còn rác Float Overflow `3.52e14`.
4. **Sandbox Audit:** `recalculate_all_champions_holdout.py:317` dùng `method="noisy_or"` (`proba ≈ 0.9995`) chấm `2024-09-17..2026-10-09` (~90% In-Sample!), sau đó `audit_champion_gene.py:637-645` ghi đè `aud["pnl"]=2002` tạo ra `_audit.json` tự mâu thuẫn (`status: PASS` trong khi `ROE = -42.18%`, `WR = 1.10% < 1.43%`!). `reality_gap_evaluator.py` không có nhánh 3D-marginalized.
5. **Live Serving:** `model_inference.py:1307` đổi sang `method="sum_normalized"` (`p_i ≈ 0.01–0.03`), nhưng `_threshold.json:38-39` giữ `p_abs = 0.50` → nếu mở lại sẽ **100% NO_TRADE vĩnh viễn**! `cio_confidence_advisor.py:212` cũng chỉ quét `["m1","m2","m3"]`, bỏ qua `m4`.

#### 3. Kết luận Data Leakage (`m4_top2`)
- **FAIL (2 LỖI P0 LEAKAGE + 2 LỖI SKEW):**
  1. **Same-Day Target Leakage ở `center_freq_30d`** (`feature_engineer.py:1761-1778`) — vừa leak lúc train, vừa skew lúc inference!
  2. **~90% In-Sample Contamination** trong `MB_m4_top2_win_0_3cd1899_oos_audit.jsonl` (`2024-09-17..2026-10-09` trên model train đến `2026-07-30`).

#### 4. Danh mục Bug / Break / Gap (`m4_top2`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **LEAKAGE** | `src/strategy/feature_engineer.py:1761-1778` | `center_freq_30d` append `is_hit` của ngày `T` trước khi tính tổng 30 ngày → rò rỉ nhãn ngày `T` & lệch phân phối khi Live. |
| **P0** | **BUG** | `src/strategy/trainers/trainer_top2_sniper.py:26-41`, `base_stream_trainer.py:1702-1938, 2371-2420` | Khởi tạo `Top2Marginalizer` nhưng **không bao giờ gọi** khi train/WFO → chấm `is_top_3` (0.1%) theo payout `×70` (lỗ cấu trúc -93%) + 10Y OOM `13.5–18GB` + DB overflow `3.52e14`. |
| **P0** | **BREAK** | `src/pipeline/model_inference.py:1307, 1327-1387`, `MB_m4_top2_win_0_3cd1899_threshold.json:38-39` | Live dùng `sum_normalized` (`p ≈ 0.01–0.03`) nhưng `_threshold.json` & audit dùng `noisy_or` (`p ≈ 0.9995`, `p_abs = 0.50`) → 100% NO_TRADE vĩnh viễn; `cio_confidence_advisor.py:212` bỏ qua `m4`. |
| **P0** | **LEAKAGE / BUG** | `src/scripts/audit_champion_gene.py:637-645`, `MB_m4_top2_win_0_3cd1899_audit.json:7-46` | Ghi đè kết quả audit từ JSONL 90% in-sample → đánh dấu `PASS, production_safe: true` ngay cả khi `ROE = -42.18%`, `WR = 1.10%`! |
| **P1** | **GAP / BUG** | `src/dinhso_engine.py:1320-1332`, `src/pipeline/notifications.py:279`, `autotrain_config.json:27, 50` | Drift Sentinel 20:15 truyền `recent_hits=[]` (stub rỗng); `notifications.py:279` hardcode path model cũ; `autotrain_config.json` vẫn bật `m4_top2` trên Cloud. |

---

## Section E — Nhóm M8 (Swarm Consensus)

### E.1. `m8_consensus`

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế (`m8-gap-analysis-deep.md`, `round3/round4`, `swarm-consensus-h4-vs-h3-analysis.md`):** Meta-learner `MultiOutputClassifier(XGBClassifier)` trên Consensus Matrix không leak, Quality Gate (`avg_auc >= 0.52`, `bets >= 50`, `max_dd <= 0.50`), sinh tối đa 10 Combo 2/3/4 mỗi ngày, chấm điểm đúng theo từng `combo_type`.
- **Thực tế:** **CHẾT HOÀN TOÀN Ở PRODUCTION & SẼ CRASH 100% NGAY KHI CÓ MODEL!**
  - Dù một số lỗi Round 3/4 đã vá (dời `run_m8_phase()` xuống sau `save_all_signals_to_db()`, thêm `BoosterWrapper`, nối `M8_MIN_BETS`/`M8_MAX_DRAWDOWN`), hiện tồn tại **5 lỗi P0 chí mạng**, trong đó `cache/models/m8_consensus_latest.pkl` không tồn tại trên đĩa và nếu có sẽ nổ `UnpicklingError` vì **lưu bằng `joblib.dump` nhưng đọc bằng `pickle.load`**!

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:120` / `hub_client.py:434` (`STAGE2_META_MODELS`) / `cloud_train_pipeline.ipynb:168-169` chạy `--loops 200 --budget ...` — nhưng `trainer_m8_consensus.py` **bỏ qua `--budget` và lặp vô ích 200 lần y hệt nhau với `seed=42` và `folds[-1]`**!
2. **Features:** `prepare_m8_features()` ưu tiên `swarm_subchampions_registry.json`, fallback `holdout_results.json` (**không lọc `quarantined`**); `build_consensus_matrix()` chấm toàn bộ 10 năm `df_full` bằng các Grand Champion hiện tại (**In-Sample Stacking Leakage!**); `_get_model_features()` (`m8_consensus_engineer.py:360-409`) **không nạp PCA (`pca_dim_0..4 = 0.0`)**.
3. **ML / WFO / Gate:** `split_data()` chỉ lấy `folds[-1]`; `train()` fit `MultiOutputClassifier` trực tiếp lên `match_2_hits` nguyên `{0,1,2,3,4}` (**không binarize** → XGBoost chuyển thành `multi:softprob` chỉ lấy xác suất về đúng 1 giải!) với `avg_spw ≈ 51.3` bóp méo xác suất; `evaluate()` lấy `np.percentile(pred_m2, 85)` trên toàn bộ 365 ngày `X_val` (lookahead!) và mô phỏng lệnh đơn Match2 thay vì Combo 2/3/4!
4. **Cloud Export Drop:** `promote_if_qualified()` lưu vào `cache/models/m8_consensus_latest.pkl` (ngoài `models_champion/`/`models_staging/`, không có `*_threshold.json`) → Cell 5 `cloud_train_pipeline.ipynb` **vứt mất trắng artifact**!
5. **Live Serving & Grading:** `dinhso_engine.py:668` & `ml_inference_runner.py:609` chạy `run_m8_phase()` vô điều kiện dù không có trong `trade_champions.json`; Live gọi `get_champions("t2")` raise `ValueError` khi thiếu T2; `model_inference.py:1839` unpack `X_m8, _ = None` → `TypeError`; cột động `{st}_vote_count` gây `XGBoost feature_names mismatch`; `grading_engine.py:202-207` chấm **mọi `combo_3`/`combo_4` của M8 bằng payout `combo2` (`500.0`)**!
6. **Nguy cơ phá dữ liệu từ Test Script:** `scripts/m8_integration_test.py:44` **ghi đè trực tiếp `cache/holdout_results.json` production** bằng mock JSON!

#### 3. Kết luận Data Leakage (`m8_consensus`)
- **FAIL (2 LỖI P0 LEAKAGE + 5 LỖI P0 CRASH/BREAK):** (1) Severe In-Sample Stacking Leakage trong `build_consensus_matrix()` trên 10 năm `df_full`; (2) Future Lookahead trong `np.percentile(pred_m2, 85)` trên toàn bộ 365 ngày `X_val`.

#### 4. Danh mục Bug / Break / Gap (`m8_consensus`)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **CRASH** | `src/strategy/trainers/trainer_m8_consensus.py:382` vs `src/pipeline/model_inference.py:1785-1787` & `src/strategy/swarm_consensus_matrix.py:178-180` | Trainer lưu bằng **`joblib.dump`**, nhưng cả `run_m8_phase()` và `SwarmGeneticHarvester` nạp bằng **`pickle.load`** → crash 100% (`UnpicklingError`) ngay khi có artifact! |
| **P0** | **LEAKAGE** | `src/strategy/trainers/trainer_m8_consensus.py:456-468`, `src/strategy/m8_consensus_engineer.py:229-273` | **In-Sample Stacking Leakage:** Chạy các Grand Champions đã train 2016–2026 trên chính `df_full` để sinh `X_train`/`X_val` (docstring nói không chồng lấn là sai sự thật). |
| **P0** | **BUG** | `src/strategy/trainers/trainer_m8_consensus.py:173-207, 233, 242`, `src/pipeline/model_inference.py:1867` | `match_2_hits` không binarize (`{0,1,2,3,4}`) → XGBoost đổi sang `multi:softprob`, `[:, 1]` chỉ tính xác suất khớp **đúng 1 giải** (bỏ ≥2 giải); `avg_spw ≈ 51.3` bóp méo nghiêm trọng xác suất. |
| **P0** | **BREAK** | `src/pipeline/model_inference.py:1793-1851`, `src/strategy/m8_consensus_engineer.py:275-279, 342-346` | Train dùng `get_consensus_agents()`, Live gọi `get_champions("m2"+"t2")` (raise `ValueError` khi thiếu T2); `X_m8, _ = None` → `TypeError`; cột động `{st}_vote_count` gây mismatch schema XGBoost. |
| **P0** | **BREAK** | `cloud_train_pipeline.ipynb:206, 242`, `src/strategy/trainers/trainer_m8_consensus.py:369-388` | Lưu vào `cache/models/m8_consensus_latest.pkl` ngoài `models_champion/`/`models_staging/` → Cloud Train mất trắng artifact, luôn báo `NO_CANDIDATE`. |
| **P1** | **BUG** | `src/strategy/grading_engine.py:202-207, 347-353`, `src/strategy/m8_consensus_engineer.py:65-128, 360-409` | Chấm mọi `combo_3`/`combo_4` của M8 theo payout `combo2` (`500.0`); `get_champions()` không lọc `quarantined`; `_get_model_features()` không nạp PCA (`0.0`). |
| **P1** | **SAFETY / BUG** | `scripts/m8_integration_test.py:44-69`, `src/strategy/trainers/trainer_m8_consensus.py:243, 413-489`, `src/scripts/h4_daily_inference.py:90-144` | `m8_integration_test.py` ghi đè `cache/holdout_results.json` thật; lookahead `np.percentile` trên `X_val`; lặp vô ích 200 lần cùng `seed=42`; `h4_daily_inference.py` hardcode model đã retire và không áp trần 35 HĐ/số. |

---

## Section F — Nhóm AL (`a_allocator` & Portfolio Executor)

### F.1. `a_allocator` (+ `PF_MB_x7`, `PF_MB_x2`, `PF_MB_pa3`)

#### 1. Đối chiếu Tài liệu vs Thực tế
- **Thiết kế (`a-allocator-v2-system-design.md`, `no-trade-recovery-action-plan.md`):** Hợp nhất 6 luồng qua Consensus Tensor + Shannon Entropy + Divergence → `CombinatorialPortfolioEngine` + `DynamicLeveragePolicy` (`PolicyGene` học qua CPCV/WFO) → Two-Tier Soft-Gate (`Sharpe >= 0.70, MaxDD <= 0.35, WR >= 0.40, DSR >= 0.85`). No-Trade Recovery Task 2.1–2.6 yêu cầu sửa `CIOConfidenceAdvisor`, validator `p_abs <= p99`, chuyển cả 3 Portfolio sang `ModelRegistry` SSoT và **degrade từng nhánh**.
- **Thực tế:**
  - **0 Champion V2 hợp lệ:** `MB_a_allocator_v2` đã bị quarantine (`-9,523,610 VND`, `ROE -82.37%`); `optuna_a_allocator_v2.db` có **2,694/2,694 trial âm** (`best = -1.291`); `optuna_wfo_allocator_unified.db` có **499/499 trial âm** (`best = -3,309.67`); 40+ vòng train gần nhất đều FAIL Two-Tier Gate (`prob_positive = 0.077`).
  - **Live `A_Allocator` kẹt cứng `NO_TRADE` với `"date": null`** trong `cache/a_allocator_latest.json:3` do 2 lỗi P0 (bug hoán đổi tham số `infer_date = None` + `B2_Calibrator` nén Match2 xuống `~0.255 < 0.2875`).
  - **Portfolios:** Chỉ `PF_MB_x7` chạy `TRADE` (`2026-11-21`, Match2-only); `PF_MB_x2` và `PF_MB_pa3` **vẫn ghim cứng 3 `combo2` bị quarantine và chết cứng `COMPONENT_HEALTH_FAIL`** — Task 2.6 (degrade từng nhánh) **chưa được code**.

#### 2. Trace Toàn Chuỗi 6 Giai Đoạn
1. **Dispatch:** `dinhso_engine.py:117-118` / `hub_client.py:435` / `cloud_train_pipeline.ipynb:166-167` → `trainer_a_allocator.py --stream unified_v2`.
2. **OOS Harvesting:** `AllocatorTrainerV2._build_real_preds_cache()` (`trainer_a_allocator.py:1396-1483`) đọc **raw** `*_oos_audit.jsonl` kể cả `retired/legacy_zombies/*_oos_audit.jsonl` (**không lọc quarantine, không gọi `B2_Calibrator`**), và trên Kaggle bị Payload Guard chặn `*.jsonl` khiến legacy `AllocatorTrainer` rơi về DB giả lập `m1=m2=m3`.
3. **ML / Optuna / Gate:** `run_infinite_loop()` (`L1659-1699`) chạy Optuna trên toàn bộ `raw_tuning_cache` **không chia CPCV/WFO fold nào**, rồi chấm Tier 1 trên **chính `raw_tuning_cache` đó (100% In-Sample!)**. **4/7 tham số của `PolicyGene` là tham số chết** (`threshold_pct`, `regime_gate`, `synergy_boost_weight`, `anti_sniper_gate`). `verify_two_tier_soft_gate()` (`L1332-1394`) thiếu hẳn `Sharpe >= 0.70`, `MaxDD <= 0.35`, `WR >= 0.40`, `DSR >= 0.85` như spec.
4. **Sandbox Audit:** `reality_gap_evaluator.py:1023-1030` tính `stake_frac` (drawdown circuit breaker) rồi **vứt đi không truyền vào `simulate_single_day()`**!
5. **Live Serving & Grading:**
   - `model_inference.py:1470-1477`: bug `else: infer_date = proba_dict` ghi đè `infer_date = None` → phá hỏng toàn bộ stale-date guard!
   - `a_allocator.py:196-213`: `leverage_cap`, `_regime_gate`, `_anti_sniper_gate`, `_synergy_boost_weight`, `p_abs_threshold` đều không được dùng; `recent_drawdown_pct` luôn `0.0` → **3-tier Drawdown Circuit Breaker không bao giờ kích hoạt**!
   - `grading_engine.py:223-237, 285-313`: đọc nhầm `cache/a_allocator_latest.json` của hôm nay để chấm mọi ngày quá khứ (`or "latest" in acp`), chấm `NO_TRADE` (`net_pnl == 0.0`) thành **`status = "WIN"`** (`L313`), và trộn đơn vị **kVND vs VND (lệch 1,000×)**!

#### 3. Kết luận Data Leakage & Runtime Safety (`a_allocator`)
- **FAIL NGHIÊM TRỌNG (1 P0 In-Sample Gate Leakage + 5 P0 Live/Grading Bugs):** Fake CPCV 100% In-Sample, ô nhiễm nguồn `retired/legacy_zombies`, mất `infer_date` phá stale-date guard, và `grading_engine` làm sai lệch toàn bộ sổ cái `a_allocator`.

#### 4. Danh mục Bug / Break / Gap (`a_allocator` & Portfolio Executor)

| Sev | Loại | Vị trí (`file:line`) | Nguyên nhân gốc & Bằng chứng |
| :-: | :-: | :--- | :--- |
| **P0** | **BUG** | `src/pipeline/model_inference.py:1470-1477`, `cache/a_allocator_latest.json:3` | **Argument-Swap Bug:** Khi gọi `run_allocator(proba_dict, infer_date=infer_date)`, nhánh `else:` gán `infer_date = proba_dict` (bằng `None`!) → `"date": null` trên live, vô hiệu hóa toàn bộ stale-cache guard và `regime_state_{date}.json`. |
| **P0** | **BREAK** | `src/strategy/trainers/trainer_a_allocator.py:1416-1483` vs `src/strategy/b2_calibrator.py:171-211` & `combinatorial_portfolio_engine.py:141, 450, 463` | Train đọc **raw OOS** + `retired/legacy_zombies` không qua `B2_Calibrator`; Live qua `B2_Calibrator` (`w=3.17`) nén Match2 xuống `~0.255 < 0.2875` → 0 lệnh EV dương → kẹt `NO_TRADE` vĩnh viễn. |
| **P0** | **LEAKAGE** | `src/strategy/trainers/trainer_a_allocator.py:1659-1699` | **Fake CPCV (100% In-Sample Tier 1):** Không chia fold nào — Optuna fit trên toàn bộ `raw_tuning_cache` rồi dùng chính nó làm `cpcv_eval`! |
| **P0** | **BUG** | `src/strategy/trainers/trainer_a_allocator.py:1197-1226`, `src/strategy/a_allocator.py:116-126, 196-213`, `dynamic_leverage_policy.py:53-65, 179-263` | **4/7 tham số `PolicyGene` là tham số chết**; `recent_drawdown_pct` không bao giờ truyền (luôn `0.0`) làm **tê liệt 3-tier Drawdown Circuit Breaker**! |
| **P0** | **BUG** | `src/strategy/grading_engine.py:223-237, 285-313` | `a_allocator` luôn fallback đọc `a_allocator_latest.json` cho mọi ngày quá khứ (`or "latest" in acp`); chấm `NO_TRADE` (`net_pnl == 0.0`) là **`"WIN"`**; nhánh fallback tính **kVND** trong khi nhánh `targets` tính **VND** (lệch 1,000×)! |
| **P0** | **BREAK** | `src/strategy/portfolio/portfolio_executor.py:108-142`, `PF_MB_x2_portfolio.json`, `PF_MB_pa3_portfolio.json` | 2/3 portfolio ghim cứng 3 `combo2` đã quarantine và không có cơ chế degrade từng nhánh → chết cứng `COMPONENT_HEALTH_FAIL`. |
| **P1** | **BUG** | `src/strategy/portfolio/portfolio_spec.py:75-102`, `portfolio_executor.py:121-139, 227-235`, `dinhso_engine.py:665-678` | `pa_x7` bỏ qua `required_mode: "SHADOW"` của `m2_match2` và hardcode `combo2` stake `23000.0`; `get_portfolio_status` không check `quarantined`; `compute_portfolio_confidence` luôn trả hằng `0.80`; `dinhso_engine` không gọi `save_daily_component_snapshot()` trước `run_all_portfolios_inference`. |
| **P1** | **BUG / GAP** | `reality_gap_evaluator.py:1023-1036`, `ml_inference_runner.py:348-355, 512-518`, `model_inference.py:782`, `cio_confidence_advisor.py:27-69, 191-197`, `trainer_a_allocator.py:1332-1394` | `reality_gap_evaluator` bỏ quên `stake_frac`; verification mode ghi đè `a_allocator_latest.json` live; Telegram Allocator không chặn `NO_TRADE`/stale date; `resolve_p_abs` thiếu validator `p_abs <= p99`; `verify_two_tier_soft_gate` thiếu MaxDD/WR/DSR; Cloud Payload Guard chặn `*.jsonl`. |
| **P2** | **HYGIENE** | `models_champion/a_allocator_*.json` (35 files) | 35 file cache ngày cũ nằm ở thư mục gốc `models_champion/`. |

---

## Section G — Lộ Trình Khắc Phục Theo Ưu Tiên (Master Remediation Plan)

### Wave 0 — Stop-Bleeding & Live Safety (Làm Ngay Trước Khi Chạy Phiên Kế Tiếp)
1. **Vá `model_inference.py:1470-1477`** (`run_allocator` argument-swap `infer_date=None`) và **`grading_engine.py:223-313`** (không chấm `NO_TRADE` thành `WIN`, không đọc `latest.json` cho ngày quá khứ, đồng nhất đơn vị VND, chấm đúng `combo_3`/`combo_4` của M8).
2. **Khóa lỗi ghi đè `NO_TRADE` của `ComboMeta`** tại `ml_inference_runner.py:547-606` (không nạp ComboMeta vào `run_m1_m2_inference` L1; giữ nguyên trạng thái `NO_TRADE` trong `combo_written`).
3. **Vá `portfolio_spec.py:76-102` & `PF_MB_x2/pa3`:** Tôn trọng `SHADOW` của `m2_match2`, đọc `combo2_stake_vnd` từ manifest, check `quarantined` trong `get_portfolio_status()`, cập nhật `PF_MB_x2`/`PF_MB_pa3` sang `resolve_from_registry` hoặc degrade từng nhánh.
4. **Ngăn phá dữ liệu & đốt GPU:** Sửa `scripts/m8_integration_test.py` không chạm `cache/holdout_results.json` production; gỡ `m4_top2` và `m3_center_*` khỏi `autotrain_config.json` & `STAGE1_BASE_MODELS`; vá **CGH `hub/api.py:248-251`** (balanced sharding); gỡ `pip install fastparquet` ở Cell 1 `cloud_train_pipeline.ipynb`; restart `uvicorn` (`:8888`) & CGH (`:8090`).

### Wave 1 — Diệt Toàn Bộ Data Leakage & P0 Training Deadlocks (Bắt Buộc Trước Đợt Cloud Train Tiếp Theo)
5. **Diệt 4 nguồn Data Leakage P0:**
   - Thêm `'is_top3_center'`, `'match3_center_hits'` vào `meta_cols` (`base_stream_trainer.py:425-431`).
   - Đảo thứ tự `center_freq_30d` trong `feature_engineer.py:1757-1779` & `L2421-2443` (tính `sum(history)` **TRƯỚC** khi `append(is_hit)`).
   - Vá `safe_bleed_over_inject` (`feature_engineer.py:1365-1401`) dùng `T-1` hoặc tắt hoàn toàn MN/MT cùng ngày cho đến khi Live chạy sau 17:30.
   - Kẹp `window_start > max(trained_at, harvested_at)` trong `reality_gap_evaluator.py:1536-1545` + tách riêng tập calibrate `p_abs` khỏi tập 90d Sandbox Audit + tách 120d Vault khỏi Final Retrain (`base_stream_trainer.py:2689-2705`).
6. **Gỡ 4 P0 Training Deadlocks:**
   - **Đồng bộ Settlement (`base_stream_trainer.py:2418, 2467` + `reality_gap_evaluator.py:740`):** Đồng nhất multi-hit cho `match2` giữa Inner CV, Outer Gate, Vault và Sandbox.
   - **Vá `trainer_combo_meta.py:128, 168` & `reality_gap_evaluator.py:562, 1242`:** Đổi ngưỡng `val_auc` PR-AUC sang `> baseline * 1.05` (hoặc dùng ROC-AUC riêng); hỗ trợ kiến trúc ComboMeta 8-feature trong `RealityGapEvaluator`; xây Out-Of-Fold L1 score history `>= 600` ngày để thay thế In-Sample 180d.
   - **Vá `base_stream_trainer.py:741, 1013`:** Thêm `"m2_"` cho M2, chỉ boost riêng `m3_`/`vltk` cho M3 (không pha loãng cùng `gan/bazi/qimen`), tách Bazi/Qimen khỏi M1.
   - **Chạy `settle_vltk_signals --all` + `export_to_parquet.py`** để lấp sạch lỗ hổng **115 ngày `hit_count = -1` (`2026-06-15..10-08`)** của M2 và cập nhật `freshness_guard.py`.
   - **Vá `base_stream_trainer.py:2588`** kiểm tra `self.get_min_pnl_to_promote()` và sửa payout `center_top3`/`center_match3` trong `payout_config.json`.

### Wave 2 — Đồng Bộ Kiến Trúc, Sửa `m4`, `m8`, `a_allocator` & Loại Bỏ Legacy Blind Models
7. **Loại bỏ sự phụ thuộc vào 3 legacy models mất PCA (`572_0205`, `207_0421`, `215_0120`):** Ngay khi Wave 1 sinh ra Champion mới có đủ `_pca_encoder.pkl` + `_preprocessing.json` + không `year`, thu hồi ngoại lệ legacy whitelist (`config/ml_legacy_champions.json`) và hạ cấp `win_215_0120` trước.
8. **Chỉnh kiến trúc `HierarchicalStreamTrainer` & `Top2`:** Bỏ dummy `num % 3` ở `top2`, đồng bộ Inner CV với Outer Gate, thu hẹp `thr_pct` cho `top2` về `[95, 99]` và siết `max_depth ∈ [2, 3]`, sửa `ModelRegistry` không dùng `MIN_AUC_TO_PROMOTE = 0.501` trên PR-AUC, sửa các hook Diversity/Marginal IC/MAP-Elites/DSR (`L2011, 2491, 2571, 2794`).
9. **Sửa `m8_consensus`:** Thống nhất `joblib.load` (xóa `pickle.load`), binarize `match_2_hits`, xuất model vào `models_champion/` kèm `_threshold.json`, dùng OOF stacking, sửa `train/serve` schema & `avg_spw`.
10. **Sửa `a_allocator`:** Chia CPCV/WFO thật (không in-sample), nạp dữ liệu qua `cache/oos_audit_summary.parquet` (<5MB) đã qua `B2_Calibrator`, kích hoạt 4/7 gen chết & `recent_drawdown_pct`, sửa `cons_t` chia cho số luồng thực có (không chia cứng `/3.0`).
11. **Làm sạch Feature & Tối ưu `m4_top2`:** Bỏ 78 cột rác M2 + 5 cột trùng M3 + 4 cột Bazi hằng số; sửa `regime_dim_4..12`; nối `Top2Marginalizer` thật vào `TrainerTop2Sniper` (dùng `float32` + cửa sổ 3–5Y chống OOM) và nối dữ liệu thật vào Drift Sentinel 20:15; xóa job rác `cache_m3_top_parquet` ở `orchestrator.py:104`.
