---
title: Sprint 62 Plan — Champion Refresh Pipeline & Regime v2.8 Signal Upgrade
description: Kế hoạch kỹ thuật chi tiết đóng lỗ hổng Retrain cho Champion hiện hữu và nâng cấp tín hiệu Regime v2.8 (Arm C Cross-Interaction, Causal 4D PCA, Shift-Aware L1 Gates & Codebook OOD)
sprint: 62
version: v2.9.0-council-r2
date: 2026-11-28
status: COUNCIL_R2_PENDING_POC_V2_GATE
tags: [sprint-62, champion-refresh, regime-v28, cross-interaction, codebook-ood, planning]
references:
  - ../planning/prd.md
  - ../planning/requirement-contract-sprint62-champion-refresh-regime.json
  - ../plans/sprint62-champion-refresh-regime-tasks.md
  - ./sprint60-sota-selective-regime-plan.md
  - ./sprint61-autotrain-audit-hub-hardening-plan.md
---

# Sprint 62 Plan: Champion Refresh Pipeline & Regime v2.8 Signal Upgrade

> **Phạm vi & Nguyên tắc thực chứng (Evidence-Driven Scope):** Toàn bộ hạng mục trong kế hoạch này được thiết kế trực tiếp từ kết quả 3×4h Cloud CPCV (`master_20261127_190016_match2_3x4h_independent`) và 2 đợt kiểm định A/B Zero-Leakage (6 năm WFO `2,073` ngày + Blind Vault `60` ngày `2026-09-29..2026-11-27`, bảng giá `OFFLINE` 23k/80k Multi-Hit). Chỉ đưa vào phạm vi các cơ chế đã chứng minh **GO**; loại bỏ dứt khoát các hướng **NO-GO** để chống lãng phí tài nguyên và chống overfit.

---

## 1. Business Context & Root-Cause Summary (Ngữ cảnh nghiệp vụ & Nguyên nhân gốc)

### 1.1. Hai lỗ hổng kiến trúc trọng tâm cần giải quyết
1. **Lỗ hổng Retrain cho Champion hiện hữu (Champion Retrain Gap):**
   - Toàn bộ 5 Match2 Champions hiện tại (`572_0205`, `538_0202`, `588_0673`, `207_0421`, `215_0120`) vẫn đang dùng trọng số `.json` đóng băng từ **`2026-09-05..06`**; các vòng kiểm toán hằng ngày chỉ làm mới `p_abs` và `_audit.json`, không cập nhật trọng số mô hình.
   - Cơ chế cập nhật cũ `src/mlops/daily_top_k_updater.py` (cập nhật 7 ngày bằng `xgb_model=booster`) là mã chết (`0` caller trong `src/`), thiếu checkpoint `cache/models/*_latest.pkl`, và bỏ qua hoàn toàn Blind Vault / Audit Gate nên cực kỳ rủi ro nếu bật lại.
   - `continual_learning` (Phase 5) bị tắt vĩnh viễn (`enabled: false` trong `config/evolution_engine.yaml`) do xung đột trực tiếp với `diversity_gate` (`corr_threshold: 0.85`): mô hình kế thừa trọng số từ chính Champion cha luôn có `corr > 0.90` và bị loại ngay lập tức.
   - `Warm-Start` (`base_stream_trainer.py`) chỉ mượn bộ Gene cũ làm `Trial #0 (is_reference_only=True)` để tìm Champion **mới hoàn toàn** — hệ thống chưa có luồng **Champion Refresh** an toàn cho phép tái huấn luyện trọng số của Champion đã chứng minh hiệu quả trên dữ liệu mới mà vẫn giữ nguyên Gene/Schema và qua kiểm định Blind Vault + Shadow Review.
2. **Lỗ hổng Regime & Vector trên các mô hình Poisson/Ranking (`Sprint 60`):**
   - `BaseStreamTrainer.train()` (`L1599-1605`) loại toàn bộ `_date_constant_cols` khi chạy mục tiêu Ranking hoặc Poisson/Count — vô tình tước bỏ toàn bộ 16 chiều `regime_dim_0..15` khỏi `catboost_poisson`, `lgbm_poisson`, `xgb_poisson` (trong khi 2 Champion `xgb_binary` đang sinh lời thực chiến `572_0205` và `207_0421` nhận tới `16.93%` và `20.81%` tổng Gain từ `regime_dim_* + pca_dim_0..4`).
   - `src/scripts/build_regime_stats_cache.py` (`L30-31`) khởi tạo `MarketRegimeVectorBuilder()` mà không gọi `fit_pca()` / `load_pca_snapshot()`, khiến `regime_dim_12..15` rơi về nhánh fallback thô (`p90/std/max/min`, chỉ còn `3–7` giá trị duy nhất trong 60 ngày gần nhất), còn `cache/regime_pca/pca_202608.pkl` bị đóng băng từ `2026-08-16`.
   - Trong Blind Vault 60 ngày gần nhất (`2026-09-29..2026-11-27`), `regime_dim_0/1/7` gần như phẳng (`-0.01σ..+0.01σ`), khiến L1 Gate hiện hành bị "mù" trước cú dịch chuyển thị trường thực sự ở **`regime_dim_3 (Kurtosis = +1.13σ)`**, **`regime_dim_9 (Spectral_Flatness = +1.06σ)`**, và **Market Codebook K=6 Cluster #4** (nhảy từ `10.2%` lịch sử lên `45.0%`, gấp `4.4×`).

### 1.2. Bằng chứng định lượng A/B Zero-Leakage (Cơ sở quyết định GO / NO-GO)
| Thử nghiệm / Nhánh | M1 (`v2.7_m1_core`) | M2 (`v2.7_m2_pure`) | M3 (`v2.7_m3_pure`) | Quyết định |
| :--- | :---: | :---: | :---: | :---: |
| **Baseline Poisson (không Cross-Interact)** | 6Y `-2,079k` | 6Y `-3,919k` / Vault `-500k` | 6Y `-959k` / Vault `+60k` | Tham chiếu |
| **`Arm C`: `cs_z(anchor) × regime` + TruePCA** | 6Y **`-239k`** (`+1,840k`, `4/6` năm+, `p=0.0764`) | 6Y **`-1,679k`** (`+2,240k`) / Vault **`+300k` (`+21.74%`)** | 6Y **`-639k`** (`+320k`) / Vault **`+140k` (`+10.14%`)** | **✅ GO (E-62B)** |
| **Gate `G2`: `regime_dim_9 (Spectral_Flatness) <= p70`** | 6Y **`+986k` (`+3.20%`, `p=0.0365`, `1,338d`)** | 6Y `-3,014k` (hại M2) | 6Y `-2,054k` (hại M3) | **✅ GO — Optional Per-Stream (E-62C)** |
| **Gate `G1`: Codebook OOD `cb_min_dist <= p70`** | Vault `-180k → -75k`, MaxDD `453k → 348k` (`45/60d`) | Vault `-420k → -315k`, MaxDD `477k → 372k` | Vault `+5k`, giảm DD | **✅ GO — Sensor/Gate Only (E-62C)** |
| **Champion Refresh — `Uniform` (`half_life=None`)** | Vault 60d **`+380k` (`+27.54%`)** | N/A (incumbent quarantined) | Vault 60d **`+460k` (`+33.33%`, MaxDD `127k`)** | **✅ GO — Default Refresh (E-62A)** |
| **Champion Refresh — Short `Half-Life <= 365d`** | Giảm dần về `-180k` | — | Giảm dần về `-20k` | **❌ NO-GO** |
| **100×100 Transition/Co-occurrence `Matrix SVD`** | 6Y `-3,519k` (tệ hơn) | 6Y `-2,479k` (tệ hơn) | 6Y `-3,199k` (tệ hơn) | **❌ NO-GO (Out-of-Scope)** |
| **`Pattern VQ-Codebook` / `Market Codebook` làm Feature** | 6Y `-3,999k` / `-6,079k` | 6Y `-2,639k` / `-2,639k` | 6Y `-3,839k` / `-1,759k` | **❌ NO-GO (Out-of-Scope)** |

### 1.3. Bằng chứng POC Rolling Champion Refresh (`8 kỳ × 60 ngày = 480 ngày OOS`, `2025-08..2026-11`)

> ⚠️ **CẢNH BÁO (Hội đồng R2):** Bảng dưới chỉ dùng **seed 42**. Trung bình 3 seed, Refresh không thắng Frozen và các Gate không còn dương (xem mục 1.5, `C1–C6`). Mọi con số Ensemble **không tái hiện được** bằng production hiện tại (`C11`). Chỉ dùng bảng này như giả thuyết cần kiểm chứng ở Phase 0.
Thực nghiệm độc lập trên cả 5 Champion Match2 (`572_0205`, `538_0202`, `588_0673`, `207_0421`, `215_0120`, embargo 7 ngày, OFFLINE 23k/80k Multi-Hit — scripts `.abi_cache/tmp/poc_champion_refresh_rolling.py` & `poc_champion_refresh_gates.py`):

| Cấu hình (`480` ngày OOS × 5 Champion) | Tổng PnL (5 Champ) | Mean ROI | Mean WR | Avg MaxDD | Consensus Ensemble (Top-1) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`Arm 0`: Frozen T0 (`2025-07`)** | `-5,920.0k` | `-10.72%` | `22.50%` | `1,666.6k` | `-1,120.0k` (`-10.14%`, `p=0.7026`) |
| **`Arm 0 + p_abs` (Legacy Gate)** | `-6,972.0k` | `-13.99%` | `21.67%` | `1,722.4k` | *(kém hơn không dùng `p_abs`)* |
| **`Arm 2`: Drift-Triggered Refresh** | `-2,640.0k` | `-4.78%` | `23.96%` | `1,326.8k` | *(kích 5–6/7 kỳ, kém Periodic)* |
| **`Arm 1`: Periodic Refresh 60d (`Uniform`, giữ nguyên Schema)** | **`-2,080.0k`** (`5/5` thắng Frozen) | `-3.77%` | `24.08%` | `1,176.2k` | **`+160.0k`** (`+1.45%`, `DD 925k`) |
| **`Arm 3`: Refresh + nhồi ép `Arm C` vào `xgb_binary` cũ** | **`-5,120.0k`** *(PHÁ HỎNG)* | `-9.27%` | `23.13%` | `1,703.6k` | *(cấm tuyệt đối trộn `Arm C` khi Refresh)* |
| **`Arm 1 + G1` (`Codebook OOD cb_min_dist <= p70`)** | **`+180.0k`** (`420d`) | **`+0.37%`** | `24.95%` | `924.4k` | **`+740.0k`** (`+7.66%`, `DD 583k`, `p=0.0639`) |
| **`Arm 1 + G2` (`Spectral_Flatness d9 <= p70`)** | **`+535.0k`** (`227d`) | **`+2.05%`** | **`25.37%`** | `701.6k` | **`+779.0k`** (`+14.92%`, `DD 485k`, `p=0.0519`) |
| **`Arm 1 + G1 + G2`** | **`+585.0k`** (`221d`) | **`+2.30%`** | `25.34%` | **`696.8k`** | **`+757.0k`** (`+14.89%`, `Sharpe +1.46`, `p=0.0439`) |

**4 Quy tắc kiến trúc khóa chặt từ POC:**
1. **Schema Immutability on Refresh:** Refresh chỉ refit trọng số trên đúng `feature_names` gốc của Champion cha — **tuyệt đối không** nhồi thêm cột `rx_*` (`Arm C`) vào Champion `xgb_binary` cũ (`Arm 3` sập `-3,040k`).
2. **Post-Refresh L1 Day Gate (`gate_mode = "none"`):** Gắn tùy chọn lớp cổng lọc ngày (mặc định `off`; chỉ bật `codebook_ood` / `low_spectral_flatness_d9` / `d9_and_codebook_ood` khi qua Cổng POC-v2) bên ngoài cây XGB và đặt `gate_mode = "none"` để bỏ nhánh `p_abs` cũ vốn làm hại (`-2,080k → -2,660k`).
3. **Mandatory Multi-Seed Stability Check (`[42, 137, 2026]`):** Chặn các Gene có `lr` cao nhạy seed như `588_0673` (`lr=0.1245`, Seed42 `-240k` vs 3-seed `-1,840k`) và lọc sớm Gene suy yếu dài hạn như `215_0120`.
4. **Periodic 60d Cadence:** Chu kỳ Refresh mặc định `60` ngày (đồng bộ `vault_days = 60`), vượt trội hơn chờ Drift (`Arm 2`).

### 1.4. Kết quả Rà soát Toàn diện Điểm Đấu nối Mã nguồn (10 Seam Review Findings `R1–R10`)
1. **`R1` (Silent Gate Bypass ở `model_inference.py:L1899` & `reality_gap_evaluator.py:L1122`):** Nhánh `if _gate_mode in ("raw_gap12", "none"):` bỏ qua hoàn toàn `evaluate_l1_selective_regime_gate()` nếu `gate_mode = "daily_z"` (mặc định legacy). **Khắc phục:** Bản Refresh gắn `G1/G2` bắt buộc xuất `gate_mode = "none"`, `gap_threshold = 0.0`.
2. **`R2` (Cache Stale-Column Bug ở `feature_engineer.py:L228` & `L1733`):** Điều kiện `c not in cached_df.columns` khiến `FeatureEngineer.build_dataset(use_cache=True)` **giữ mãi** 16 cột `regime_dim_*` suy biến cũ trong parquet cache thay vì cập nhật từ `cache/regime_stats_12d_MB.parquet`. **Khắc phục:** Drop & re-merge (refresh) `regime_dim_*` từ `regime_stats_12d_{region_code}.parquet` mỗi khi file này mới hơn hoặc hiện diện.
3. **`R3` (`MonthlyVaultRotator` & `freshness_guard.py:L205` PCA Sync):** `vault_rotator.py:L105` chỉ ghi `pca_YYYYMM.pkl` mà không ghi `pca_latest.pkl`; `freshness_guard.py` gọi `build_regime_stats_cache` không tham số. **Khắc phục:** `MonthlyVaultRotator` ghi thêm `pca_latest.pkl`, và `build_regime_stats_cache.py` tự động nạp/fit `pca_latest.pkl` theo `cutoff` nhân quả mặc định (`partition_manifest.json` hoặc `max_date - 60d`).
4. **`R4` (`PromotionGate` Gate 13 ở `promotion_gate.py:L335-360`):** Ứng viên Refresh có `candidate_id` mới nên không nằm trong `legacy_grandfathered_models` và sẽ bị chặn vĩnh viễn tại Gate 13 nếu thiếu `promotion_evidence`. **Khắc phục:** `ChampionRefreshEngine` tính và ghi đầy đủ `promotion_evidence` (từ causal Rolling/Vault OOS + `multiseed_verdict`) vào `*_threshold.json`.
5. **`R5` (`validate_live_preprocessing()` ở `preprocessing_bundle.py:L49-56`):** Mọi model mới trong `models_champion/` bắt buộc phải có `_preprocessing.json` v2 kèm SHA256 của `model`, `encode_maps`, `pca_encoder` (`_pca_encoder.pkl`), và optional `regime_codebook`. **Khắc phục:** `ChampionRefreshEngine` fit `VectorGeneEncoder` nhân quả (`< vault_cutoff - embargo`), lưu `_pca_encoder.pkl` và xuất đầy đủ manifest v2 + SHA256.
6. **`R6` (Thiếu `_regime_codebook.joblib` ở 4 danh sách Artifact Suffix & thiếu `rx_` ở `post_train_audit.py:L251`):** Bổ sung `"_regime_codebook.joblib"` vào cả 4 nơi: `hub_client.py:L613-628`, `candidate_harvester.py:L483-496,L604-606`, `post_train_audit.py:L47-58`, `preprocessing_bundle.py:L52-54`; đồng thời mở rộng Check 1 `post_train_audit.py:L251` chấp nhận tiền tố `"rx_"` (kiểm định anchor + regime base không dính `FORBIDDEN_TARGET_COLS`).
7. **`R7` (Thứ tự tính `rx_*` trước `_date_constant_cols` ở `base_stream_trainer.py:L1293,L1600`):** `_append_regime_cross_interactions()` bắt buộc chạy trước `drop_date_constant_before_pca` (`L1293`) và trước `L1600` để dùng `regime_dim_*` tạo cột biến thiên nội ngày `rx_*`, bảo đảm `rx_*` không lọt vào `_date_constant_cols`.
8. **`R8` (`CemeteryAwareSampler` Rule Version ở `base_stream_trainer.py:L645`):** Bump `CURRENT_RULE_VERSION` từ `"s60_v27_sota_selective"` lên `"s62_v28_regime_cross_interact"` để lịch sử từ chối Sprint 60 (chưa có `rx_*`, TruePCA, `d9`/`codebook_ood`) không cắt nhầm trial v2.8 mới.
9. **`R9` (Chống đúp dòng dõi khi Promote Champion Refresh):** Nếu promote bản Refresh mà vẫn để nguyên Champion cha trong `models_champion/`, danh mục `A_Allocator` có thể tính đúp cùng một dòng dõi (`corr ~ 0.90`). **Khắc phục:** Bổ sung cờ tùy chọn `retire_parent: bool = False` trong `POST /api/pipeline/promote-candidate` (`dinhso_engine.py:L3190`) để di chuyển có thể hoàn tác bản cha sang `models_champion/retired/` khi Operator xác nhận thay thế.
10. **`R10` (CatBoost tạo rác `catboost_info/` ở root):** Xác nhận chính xác thiếu `allow_writing_files=False` tại `src/strategy/trainers/sota_model_adapter.py:L228-237`; bổ sung trực tiếp tại adapter để triệt tiêu rác toàn hệ thống.

---

### 1.5. Kết luận Hội đồng Vòng 2 (Council Review R2 — thay thế các kết luận quá lạc quan ở 1.3)

> **Phương pháp:** 4 chuyên gia độc lập (Định lượng, Kiến trúc, MLOps, QA & Scope). Chuyên gia Định lượng và QA nộp báo cáo đầy đủ; 2 chuyên gia Kiến trúc/MLOps gặp lỗi model nên các điểm của họ được tự kiểm chứng trực tiếp trên mã nguồn (kết quả ghi ở `C9–C12`). Số liệu 3-seed do chuyên gia Định lượng tái lập; **bắt buộc xác minh lại ở Phase 0**.

**Kết luận chính: POC 1.3 là bằng chứng GỢI Ý, CHƯA đủ để khẳng định Refresh có edge dương hay để chọn Gate mặc định.**

| Mã | Mức | Phát hiện | Hành động đã khóa vào plan |
| :--- | :---: | :--- | :--- |
| **C1** | 🔴 P0 | **Kiểm đa seed làm sụp đổ phần lãi.** Seed 42: `Arm0 -5,920k / Arm1 -2,080k / +G1 +180k / +G2 +535k`; Seed 137: `-5,040k / -4,480k / -1,420k / -425k`; Seed 2026: `-4,240k / -4,560k / -2,140k / -1,225k`. Trung bình 3 seed: `Arm0 -3,520k` vs **`Arm1 -3,600k`** (Refresh không thắng Frozen), `+G1 -1,020k`, `+G2 -985k`. Bảng 1.3 chỉ dùng seed 42. | Phase 0 (POC-v2) là cổng GO/NO-GO bắt buộc trước khi xây `ChampionRefreshEngine`. Mọi tuyên bố phải dựa trên trung bình ≥ 3 seed. |
| **C2** | 🔴 P0 | **`Arm 0` là hình nộm (strawman):** đóng băng 1 model seed 42 tại `2025-07-25` suốt 16 tháng, trong khi 5 Champion thật được huấn luyện `2026-09-05..09`. Trên kỳ `W8` (Vault), Champion đóng băng thật đạt `+3,100k` (5/5 dương) cao hơn `Arm 1` (`+1,180k`). | Đối chứng đúng là **Parent thật đang chạy** (không phải `T0 = 2025-07`) trên OOS sau `harvested_at` và Blind Vault. Mặc định `KEEP_PARENT`. |
| **C3** | 🔴 P0 | **Đa kiểm định chưa hiệu chỉnh:** ~55 + ~40 cấu hình đã thử; `p = 0.0439` chưa hiệu chỉnh. Holm/BH trên riêng 5 nhánh Ensemble cho `p_adj ≈ 0.22`. Hoán vị chỉ trên ngày đã lọc nên không kiểm được "gate có thắng chọn ngày ngẫu nhiên không". | Bật Gate chỉ khi block-bootstrap ghép cặp (`block >= 20d`) cho `q < 0.05` sau Holm/BH, tính theo `N_eff`. |
| **C4** | 🟡 P1 | **Rò rỉ/chồng lấn trong POC:** 420/480 ngày (`W1..W7`) nằm trong vùng đã dùng để chọn Gene; `StandardScaler + PCA(5)` fit trên toàn `tr_mask` rồi mới cắt ES 15%; `encode_maps` lấy từ Sept-2026; `eval_metric="logloss"` khác `aucpr` của `BaseStreamTrainer`. | POC-v2 sửa: fit scaler/PCA trên `in_tr`, đồng bộ `aucpr` và `min_child_weight`, chỉ chấm OOS sau `harvested_at` hoặc re-search lồng nhau. |
| **C5** | 🟡 P1 | **`N_eff` rất thấp:** `G2` autocorr lag1 `0.749` → `N_eff ≈ 21.5` trên 227 ngày (chỉ còn `10/60` ngày ở Vault); `G1` `N_eff ≈ 72`; 5 Champion tương quan cao nên `N_eff_models ≈ 2.2`, không phải 5. So `SumPnL` giữa 221/227/420/480 ngày là không cùng cơ sở. | Báo cáo bằng **ROI/ngày giao dịch** và LCB hiệu chỉnh `N_eff`; Gate yêu cầu `>= 20/60` ngày giao dịch ở Vault. |
| **C6** | 🟡 P1 | **Gate `G1+G2` không hơn `G2` đơn lẻ** (Ensemble `+779k → +757k`, Sharpe `1.47 → 1.46`). `G1` có lúc cho 87.5% ngày lọt qua (dịch phân phối) nên không còn là "bộ lọc p70". | Mặc định `post_refresh_gate_axis = "off"`; `G1/G2` chỉ là cảm biến theo dõi cho tới khi qua kiểm định C3. |
| **C7** | 🟡 P1 | **Rủi ro vòng lặp ở Gate 13 (`promotion_gate.py:L364-411`):** nếu `promotion_evidence` tính trên đúng cửa sổ Blind Vault 60d dùng cho `incumbent_comparison` thì tự đối chứng và dễ không đạt `p_perm < 0.05` do mẫu ngắn. | `promotion_evidence` tính từ chuỗi OOS trước Vault (`n_perm >= 200`, `min_active_days >= 120`), tách biệt với Vault. Nếu không qua Gate 13 → chỉ SHADOW, không promote. |
| **C8** | 🟡 P1 | **5 Champion thật không có `_preprocessing.json` / `_pca_encoder.pkl`** (chỉ có `.json`, `encode_maps`, `audit`, `equity_curve`, `oos_audit.jsonl`); model chứa `pca_dim_0..4` + 16 `regime_dim_*` (94 hoặc 109 cột). | Refresh phải lọc `pca_dim_*` khỏi `parent_feature_names` (89/104 cột gốc, giữ đúng thứ tự) rồi fit lại `VectorGeneEncoder` nhân quả. Chèn `rx_*` sau `_append_cross_sectional_day_features` (`base_stream_trainer.py:L1277`) và trước `_fit_feature_hygiene` (`L1282`). |
| **C9** | ✅ Đã kiểm | `load_evolution_config` dùng `yaml.safe_load` (`base_stream_trainer.py:L884-886`); khối lồng và list `null` nạp bình thường (bộ đọc dòng thủ công chỉ là fallback khi lỗi). | Không cần đổi; thêm test nạp `champion_refresh` + `[null, 1095]`. |
| **C10** | ✅ Đã kiểm | `gate_mode in ("raw_gap12","none")` (`base_stream_trainer.py:L1937-1976`) vẫn chọn số qua `_select_daily_mask_by_thr_pct(thr_pct=99)` = Top-1/ngày, **khớp cách chấm của POC**; nhánh `p_abs`/`min_daily_z_margin` chỉ chạy khi `gate_mode = daily_z`. | `gate_mode="none"` hợp lệ; thêm test parity Trainer ↔ Sandbox ↔ Live cho đúng kịch bản này. |
| **C11** | 🔴 P0 | **Ensemble đồng thuận 5 Champion không tồn tại trong production** (không có `consensus/ensemble` trong `src/`); `PF_MB_pa3_portfolio.json` ghim `m1=572_0205`, `m3=207_0421` với `resolve_from_registry`. Con số Ensemble `+757k` không thể tái hiện bằng `A_Allocator` hiện tại. | Loại Ensemble khỏi mọi AC/tuyên bố hiệu quả. Thay Champion trong PF cần cập nhật registry/`trade_champions.json` qua luồng Promote — kiểm chứng ở Phase 1 (`T-62-07`). |
| **C12** | 🟡 P1 | Đã có sẵn nơi ghi manifest: `dinhso_engine.py:L3104`, `model_registry.py:L60,L470`, `preprocessing_bundle.py`. | `ChampionRefreshEngine` **tái sử dụng** các hàm này, không viết lại bộ ghi manifest. |
| **C13** | 🟡 P1 | **AC mơ hồ/mâu thuẫn:** `AC-S62-08` ghi `nunique < 10` trong khi `AC-S62-07` yêu cầu `>= 15`; `leakage_scan.py:L355` mới duyệt `range(4, 13)`; grep `"Refresh"` trùng icon `RefreshCw`; thiếu ngưỡng `multiseed_verdict`. | Đã sửa ở AC và contract (xem v2.9.0). |
| **C14** | 🟡 P1 | **Quá tải cho 1 sprint:** 12 tasks, 3 task cỡ L, 7 hệ thống con. UI chưa cần ở MVP: `MlAuditHub.jsx` chưa có bảng quản trị Champion để gắn nút; CLI đẩy vào `models_staging/` đã dùng được luồng Duyệt/Từ chối sẵn có. | Tách 4 phase với cổng GO/NO-GO (mục 1.6). UI/API dời sang Phase 3. |
| **C15** | 🟢 P2 | Bug điều kiện `Arm 2` trong POC: so `wr_pct < 28.75` nhưng `wr_pct` là tỷ lệ thắng nhị phân; điểm hòa vốn 28.75% thuộc về `mean(hits)`. Số `AC-S62-16` còn ghi `16/16`. | POC-v2 sửa điều kiện; sửa text `19/19`. |

### 1.6. Lộ trình giao hàng theo Phase & Tiêu chí đăng ký trước (Pre-registered Criteria)

| Phase | Nội dung | Tasks | Cổng GO/NO-GO để sang Phase kế tiếp |
| :--- | :--- | :--- | :--- |
| **Phase 0 — POC-v2 (bắt buộc)** | Làm lại POC sạch: fit scaler/PCA chỉ trên `in_tr`; `aucpr` + `min_child_weight` đồng bộ trainer; sửa `Arm 2`; chấm sau `harvested_at`; 3 seed; báo cáo ROI/ngày; block-bootstrap ghép cặp + Holm/BH; so với Parent thật. Báo cáo lưu `docs/analysis/features/sprint62-champion-refresh-poc-v2-report.md`. | `T-62-00` | **GO** nếu trung bình 3 seed: Refresh có ROI/ngày `>` Parent, `LCB95 > 0` sau hiệu chỉnh `N_eff`, và `>= 3/5` Champion có `>= 2/3` seed dương. **NO-GO** → chỉ giữ CLI Shadow tối giản hoặc bỏ E-62A, tập trung Phase 2. |
| **Phase 1 — MVP Refresh CLI** | `T-62-11` → `T-62-08` → `T-62-07` (CLI, `KEEP_PARENT` mặc định, gate `off`). | `T-62-11`, `T-62-08`, `T-62-07` | Dry-run `572_0205` và `207_0421` vào `models_staging/` qua được `validate_live_preprocessing()`, Gate 13, `leakage_scan`, `multiseed >= 2/3`. |
| **Phase 2 — Regime v2.8 cho Optuna mới** | PCA nhân quả, `rx_*`, Codebook cảm biến, gate mở rộng, config. | `T-62-01..06` (theo thứ tự `01 → 02, 04, 06 → 03, 05`) | `regime_dim_12..15` `nunique >= 15`; parity 4 chiều `< 1e-6`; `cb_min_dist` không lọt vào `X_train`; 5 Champion cũ chạy xanh. |
| **Phase 3 — API/UI & Release** | API, UI (nếu Phase 0/1 GO), QA Gate. | `T-62-09`, `T-62-10`, `T-62-12` | `pytest` 100%, `vitest`, `vite build`, `taxonomy_guard`, `leakage_scan`, Cloud ZIP `< 500MB`. |

**Tiêu chí thành công (đăng ký trước):** `>= 3/5` Champion Refresh đạt `multiseed >= 2/3`, Vault 60d `ROI > 0%`, `MaxDD <= MaxDD_parent`, `>= 20/60` ngày giao dịch.

**Tiêu chí dừng (kill-switch):** `positive_ratio < 0.66` → `REJECT_MULTISEED_UNSTABLE`; Vault `0` lệnh hoặc `MaxDD > 1.5×` Parent → chặn promote; phát hiện leak hoặc parity `>= 1e-6` → tắt `use_regime_cross_interact`; sau promote, nếu 30 lệnh live có `z_live <= -2.0` hoặc lỗ lũy kế `> 3.0M VND` → ngắt RED và khôi phục bản cha từ `models_champion/retired/`.

---

## 2. Technical Architecture & Data Flow (Kiến trúc kỹ thuật — EN)

### 2.1. End-to-End Architecture Flow
```mermaid
flowchart LR
    DB["dinhso.db + Feature Cache (v2.7)"] --> PCA["Causal 4D PCA Fit (date < vault_cutoff)"]
    PCA --> REG["cache/regime_stats_12d_MB.parquet (16D TruePCA)"]
    REG --> CB["MarketRegimeCodebook K=6 (date < vault_cutoff)"]
    REG --> RX["_append_regime_cross_interactions (cs_z(anchor) x regime_dim_k)"]
    DB --> RX
    RX --> TRAIN["BaseStreamTrainer (CPCV / Optuna) & ChampionRefreshEngine"]
    CB --> GATE["evaluate_l1_selective_regime_gate (d0/d1/d3/d7/d9 + cb_min_dist)"]
    TRAIN --> STG["models_staging/ (Lineage: parent_champion_id, refresh_generation)"]
    STG --> VAULT["Blind Vault 60d + Incumbent Side-by-Side Comparison"]
    VAULT --> DIV["Diversity Gate (Exempt parent_champion_id ONLY)"]
    DIV --> AUDIT["ML Audit Hub / PromotionGate (Shadow Review -> Promote)"]
    GATE --> INF["ModelInference & RealityGapEvaluator (100% Parity)"]
```

### 2.2. Module & Symbol Contracts (Exact Code Integration Points)

| Module / File | New or Modified Symbols | Responsibility & Invariants |
| :--- | :--- | :--- |
| `src/mlops/champion_refresh.py` *(NEW)* | `ChampionRefreshEngine`, `RefreshSpec`, `RefreshResult`, `refresh_champion_weights()` | Refit an existing Champion's frozen Gene + **immutable original `feature_names`** (FORBIDDEN from injecting `rx_*` into legacy `xgb_binary`) on causal history `< vault_cutoff_date - embargo_days` (`embargo = 7d`), default `sample_decay_half_life_days = None` (Uniform), enforce `half_life >= 730` guard, run **3-seed stability (`[42, 137, 2026]`)**, fit causal `VectorGeneEncoder` (`_pca_encoder.pkl`) + optional `MarketRegimeCodebook` (`_regime_codebook.joblib`), support optional `post_refresh_gate_axis` (`codebook_ood` default / `low_spectral_flatness_d9` / `d9_and_codebook_ood` / `off`) with **`gate_mode = "none"`** when active, compute Blind Vault 60d `incumbent_comparison` + `promotion_evidence` (Gate 13 compatible), and export complete v2 `_preprocessing.json` bundle to `models_staging/` with `parent_champion_id`, `refresh_generation`, `refresh_mode="in_place_refit"`. Never overwrites `models_champion/`. |
| `src/scripts/refresh_champion_weights.py` *(NEW)* | CLI `--champion <id>`, `--half-life`, `--gate-axis`, `--dry-run`, `--vault-days 60` | Operator & scheduled CLI wrapper around `ChampionRefreshEngine` with inter-process FileLock (`cache/champion_refresh.lock`). |
| `src/mlops/daily_top_k_updater.py` *(MODIFY)* | `DEPRECATED_LEGACY_UPDATER = True`, `run_daily_update()` guard | Permanently disarm dead 7-day incremental overwrite path (raises `RuntimeError` pointing to `src/scripts/refresh_champion_weights.py` unless explicit legacy override; logs warning). |
| `src/strategy/feature_builders/market_regime_builder.py` *(MODIFY)* | `MarketRegimeVectorBuilder.fit_pca_causal()`, `ensure_pca_fitted()`, `DEFAULT_PCA_SNAPSHOT_PATH` | Enforce strictly causal PCA fit (`date < cutoff_date`), save/load `cache/regime_pca/pca_latest.pkl`, log fallback warning if PCA missing, record `pca_cutoff_date` metadata. |
| `src/scripts/build_regime_stats_cache.py` & `src/data/vault_rotator.py` & `src/strategy/feature_engineer.py` *(MODIFY)* | `build_and_save_regime_cache(region_code, output_path, pca_cutoff_date=None)`, `MonthlyVaultRotator.refit_regime_pca()`, `FeatureEngineer.build_dataset()` (`L226-235, L1731-1737`) | Fit/load causal 4D PCA (`pca_latest.pkl`) before `compute_batch(df_raw)` (safe for zero-arg `freshness_guard.py:L205`), sync `pca_latest.pkl` from `MonthlyVaultRotator`, and fix `FeatureEngineer` cache merge to **refresh/overwrite** existing `regime_dim_*` columns from `cache/regime_stats_12d_{region}.parquet` so TruePCA reaches `use_cache=True` paths immediately. |
| `src/strategy/regime_codebook.py` *(NEW)* | `MarketRegimeCodebook` (`fit`, `transform_distance`, `calibrate_ood_threshold`, `save`, `load`) | Causal `StandardScaler + KMeans(n_clusters=6, random_state=42)` fit strictly on daily 16D regime vectors with `date < cutoff_date`. Exposes `cb_min_dist` & `cb_cluster_id` ONLY for L1 gate / risk-throttle sensor (never as raw L1 tree features). |
| `src/strategy/trainers/base_stream_trainer.py` *(MODIFY)* | `_PURE_BASE_ANCHORS` (+`regime_dim_3`, `regime_dim_9`), `REGIME_CROSS_ANCHORS`, `REGIME_CROSS_DIMS`, `_append_regime_cross_interactions()`, `CemeteryAwareSampler.CURRENT_RULE_VERSION = "s62_v28_regime_cross_interact"`, `DEFAULT_REGIME_GATE_AXIS_CHOICES` (+`low_spectral_flatness_d9`, `low_kurtosis_d3`, `codebook_ood`, `d9_and_codebook_ood`), `calibrate_l1_selective_thresholds()`, `evaluate_l1_selective_regime_gate()`, `_precompute_existing_champion_predictions(exclude_champion_ids=...)` | (1) Compute within-day causal `rx_<anchor>_x_d<k>` cross-interactions **before** `_date_constant_cols` pruning (`L1293, L1600`) so they survive into Poisson/Ranking models; (2) Support 4 new optional per-stream L1 gates (`d9`, `d3`, `cb_min_dist`); (3) Bump Cemetery rule version to `s62_v28_regime_cross_interact`; (4) Exempt `parent_champion_id` ONLY during refresh diversity check; (5) Persist `parent_champion_id`, `refresh_generation`, `codebook_ood_threshold`, `regime_cross_interact_cols` in `*_threshold.json` and `*_preprocessing.json`. |
| `src/strategy/reality_gap_evaluator.py` *(MODIFY)* | `_load_codebook_for_model()`, `calculate_candidate_audit()` | Compute `rx_*` via shared `_append_regime_cross_interactions()`, load optional `*_regime_codebook.joblib`, pass `regime_dim_3`, `regime_dim_9`, `cb_min_dist` into `evaluate_l1_selective_regime_gate()`. |
| `src/pipeline/model_inference.py` *(MODIFY)* | Live inference feature & gate block (`L1885-1965`) | Parity with Trainer & Sandbox: compute `rx_*` if present in `feature_names`, load optional `*_regime_codebook.joblib`, pass `regime_dim_3`, `regime_dim_9`, `cb_min_dist` into `evaluate_l1_selective_regime_gate()`, emit explicit gate reasons (`REGIME_SPECTRAL_FLATNESS_GATE`, `REGIME_KURTOSIS_GATE`, `REGIME_CODEBOOK_OOD_GATE`). |
| `src/scripts/leakage_scan.py` & `src/scripts/post_train_audit.py` *(MODIFY)* | `prepare_champion_dmatrix_frame()`, Check 5 (`regime_dim_4..15`), Check 1 (`rx_*` whitelist + sibling `_regime_codebook.joblib`) | Recompute `rx_*` features for audit parity, allow `rx_*` in Check 1 while validating base columns against `FORBIDDEN_TARGET_COLS`, discover `_regime_codebook.joblib`, and assert `regime_dim_12..15` are non-degenerate (`nunique >= 15` on last 60d). |
| `src/mlops/candidate_harvester.py` & `src/mlops/preprocessing_bundle.py` & `src/mlops/hub_client.py` *(MODIFY)* | Sibling artifact suffix lists (`_regime_codebook.joblib`) & SHA256 verification | Copy, harvest from Cloud artifacts (`hub_client.py:L613-628`), and verify SHA256 of optional `*_regime_codebook.joblib` alongside `*_element_router.joblib` while keeping Cloud ZIP `< 500MB` (`.joblib < 50MB`, block `*.jsonl`/`*.db`). |
| `config/evolution_engine.yaml` *(MODIFY)* | `champion_refresh`, `retrain_policy.sample_decay_half_life_options`, `sprint62` | Set `sample_decay_half_life_options: [null, 1095]` (Uniform primary), add `champion_refresh` guardrails (`cadence_days: 60`, `default_half_life_days: null`, `min_allowed_half_life_days: 730`, `default_post_refresh_gate_axis: "off"`, `multiseed_seeds: [42, 137, 2026]`, `embargo_days: 7`, `vault_days: 60`, `shadow_staging_only: true`), add `sprint62` allowlists (`enable_regime_cross_interact`, extended `regime_gate_axis_allowlist`). |
| `src/dinhso_engine.py` *(MODIFY)* | `POST /api/pipeline/refresh-champion`, `GET /api/pipeline/refresh-status`, `POST /api/pipeline/promote-candidate` (`retire_parent: bool = False`) | Locked endpoint to trigger safe Champion Refresh into `models_staging/` (validates `champion_id`, blocks path traversal -> 400, FileLock -> 409, exposes `incumbent_comparison` & `multiseed_verdict`), plus optional `retire_parent` archival to `models_champion/retired/` on manual promotion to prevent lineage double-counting. |
| `src/frontend_app/src/services/api.js` & `src/frontend_app/src/components/MlAuditHub.jsx` *(MODIFY)* | `triggerChampionRefresh()`, `getChampionRefreshStatus()`, Refresh button + lineage & multi-seed badge | Allow operator to trigger Shadow Refresh for an active Champion directly from ML Audit Hub, select optional `post_refresh_gate_axis`, view `parent_champion_id` / `Gen #` / Multi-Seed verdict & `Vault 60d: Refresh vs Parent` delta, and optionally retire superseded parent on Promote. |
| `src/strategy/trainers/sota_model_adapter.py` & `tests/unit/test_a_allocator_facade.py`, `test_sprint60_sota_selective_regime.py`, `test_match2_retrain_step1_hardening.py` *(MODIFY)* | Add `allow_writing_files=False` at `sota_model_adapter.py:L228-237`; isolate drift-report & Optuna DB assertions | Permanently prevent `catboost_info/` root pollution and fix all 4 environment-coupled unit test failures found during `/qa`. |

### 2.3. Canonical Artifact Schema Additions (Backward-Compatible / Additive)
Các trường mới bổ sung vào `*_threshold.json` & `*_preprocessing.json` (mọi trường đều có default an toàn để **100% tương thích ngược** với 5 Champion cũ `572_0205`, `538_0202`, `588_0673`, `207_0421`, `215_0120`):
```json
{
  "parent_champion_id": "MB_m1_match2_win_572_0205_m1_match2",
  "refresh_generation": 1,
  "refresh_mode": "in_place_refit",
  "gate_mode": "none",
  "gap_threshold": 0.0,
  "sample_decay_half_life_days": null,
  "regime_gate_axis": "codebook_ood",
  "regime_spectral_flatness_threshold": 0.7421,
  "regime_kurtosis_threshold": null,
  "codebook_ood_threshold": 4.2185,
  "codebook_artifact": "MB_m1_match2_win_..._regime_codebook.joblib",
  "regime_cross_interact_enabled": false,
  "regime_cross_interact_cols": [],
  "multiseed_verdict": {
    "seeds": [42, 137, 2026],
    "positive_seeds": 3,
    "positive_ratio": 1.0,
    "passed": true
  },
  "incumbent_comparison": {
    "parent_vault_pnl": 540.0,
    "refreshed_vault_pnl": 380.0,
    "parent_vault_max_dd": 180.0,
    "refreshed_vault_max_dd": 127.0,
    "post_refresh_gate_axis": "codebook_ood",
    "recommended_action": "SHADOW_REVIEW"
  }
}
```

### 2.4. Train ↔ Sandbox ↔ Live ↔ Audit Parity Matrix
| Layer / Component | `regime_dim_12..15` (TruePCA) | `rx_*` Cross-Interact | `d9 / d3` Gate | `cb_min_dist` Codebook OOD Gate |
| :--- | :---: | :---: | :---: | :---: |
| **Feature Cache (`build_regime_stats_cache.py`)** | Fit strictly `date < cutoff` -> `pca_latest.pkl` | N/A (computed dynamically from `cs_z × regime`) | Reads `regime_dim_9`, `regime_dim_3` | Reads `regime_dim_0..15` |
| **Trainer (`base_stream_trainer.py`)** | Consumes cached 16D parquet | `_append_regime_cross_interactions()` | `calibrate_l1_selective_thresholds()` | Fits `MarketRegimeCodebook` on train `date < vault_cutoff` |
| **Sandbox (`reality_gap_evaluator.py`)** | Reads same 16D parquet | Same `_append_regime_cross_interactions()` | Same `evaluate_l1_selective_regime_gate()` | Loads `*_regime_codebook.joblib` |
| **Live (`model_inference.py`)** | Reads same 16D parquet (freshness-checked) | Same `_append_regime_cross_interactions()` | Same `evaluate_l1_selective_regime_gate()` | Loads `*_regime_codebook.joblib` |
| **Audit (`leakage_scan.py` & `post_train_audit.py`)** | Check 5 asserts `nunique >= 15` (60d) | `prepare_champion_dmatrix_frame()` computes `rx_*` | Verifies finite gate thresholds | Verifies codebook `.joblib` SHA256 & `< 50MB` |

---

## 3. Epics, User Stories & Acceptance Criteria

### Epic E-62A: Safe Champion Refresh Pipeline (Đóng Gap Retrain cho Champion hiện hữu)

#### US-621: In-Place Gene-Preserving Champion Refresh Engine (Story Points: `L`)
> **Business Value:** Cho phép hệ thống tái huấn luyện trọng số của các Champion đang hoạt động tốt (`572_0205`, `207_0421`, ...) trên dữ liệu mới nhất mà không làm mất Gene/Schema đã kiểm chứng, không ghi đè mù lên Production, và không hủy hoại hiệu suất bằng short half-life.

- **AC-S62-01 (Causal Refit & Staging Isolation):** `ChampionRefreshEngine.refresh_champion_weights(champion_id, ...)` đọc Gene + Schema + `model_family` của Champion gốc từ `models_champion/`, cắt dữ liệu huấn luyện nghiêm ngặt `date < vault_cutoff_date - embargo_days` (`embargo_days = 7`, `vault_days = 60`), tái huấn luyện trọng số sạch (không dùng `xgb_model=prev_booster`), và ghi toàn bộ artifact mới sang `models_staging/` với `parent_champion_id`, `refresh_generation = parent_gen + 1`, `refresh_mode = "in_place_refit"`. Thư mục `models_champion/` **không bị sửa đổi** cho tới khi Operator bấm Promote.
- **AC-S62-02 (Uniform Decay Default & Short Half-Life Guard):** `ChampionRefreshEngine` mặc định dùng **`sample_decay_half_life_days = None` (Uniform)**; từ chối (`ValueError`) bất kỳ cấu hình `sample_decay_half_life_days < 730` trừ khi truyền cờ tường minh `allow_short_half_life=True`. Bản ghi đầu ra bắt buộc kèm `incumbent_comparison` so sánh song song PnL / WR / MaxDD trên cùng cửa sổ Blind Vault 60 ngày giữa bản Refresh và Champion gốc (bảng giá `OFFLINE` 23k/80k Multi-Hit).
- **AC-S62-03 (Retire Dead Legacy Updater):** `src/mlops/daily_top_k_updater.py` được gắn cờ `DEPRECATED_LEGACY_UPDATER = True`; hàm `run_daily_update()` chặn chạy mặc định (raise `RuntimeError` hướng dẫn sang `src/scripts/refresh_champion_weights.py`) để tuyệt đối không ai vô tình kích hoạt cơ chế ghi đè 7 ngày không qua Vault/Audit.
- **AC-S62-18 (POC-Hardened Refresh Production Readiness — Schema Immutability, Post-Refresh L1 Gate, Multi-Seed, v2 Manifest & Gate 13 Evidence):**
  - `ChampionRefreshEngine` khóa bất biến `feature_names` của Champion cha (cấm tuyệt đối trộn `rx_*` vào Champion `xgb_binary` cũ — tránh suy giảm `-3,040k` như POC `Arm 3`).
  - Hỗ trợ `post_refresh_gate_axis` (**`off` mặc định**; chỉ bật `codebook_ood` | `low_spectral_flatness_d9` | `d9_and_codebook_ood` sau khi qua Cổng POC-v2 `AC-S62-19`): khi kích hoạt, tự động đặt **`gate_mode = "none"`, `gap_threshold = 0.0`** để `ModelInference` và `RealityGapEvaluator` chạy đúng `evaluate_l1_selective_regime_gate()` thay vì nhánh `p_abs` legacy.
  - Chạy kiểm định **Multi-Seed `[42, 137, 2026]`** (`multiseed_verdict`), xuất trọn bộ v2 `_preprocessing.json` + `_pca_encoder.pkl` (qua `validate_live_preprocessing()`) + `promotion_evidence` (qua `PromotionGate` Gate 13).
  - `POST /api/pipeline/promote-candidate` hỗ trợ cờ tùy chọn `retire_parent: bool = False` để lưu trữ bản cha sang `models_champion/retired/` khi thay thế dòng dõi.

#### US-622: Parent-Lineage Diversity Exemption & Safe Refresh API/UI (Story Points: `M`)
> **Business Value:** Gỡ nút thắt khiến bản Refresh không bị `diversity_gate` giết nhầm vì tương quan với chính Champion cha, đồng thời cung cấp nút điều khiển và huy hiệu dòng dõi minh bạch trên ML Audit Hub.

- **AC-S62-04 (Parent-Only Diversity Gate Exemption):** `BaseStreamTrainer._precompute_existing_champion_predictions()` và hàm kiểm tra `diversity_gate` hỗ trợ tham số `exclude_champion_ids: Optional[Set[str]]`: khi đánh giá ứng viên Refresh có `parent_champion_id`, chỉ miễn so tương quan với **chính `parent_champion_id`**; vẫn giữ nguyên ngưỡng `corr < 0.85` với mọi Champion anh/chị/em khác trong cùng luồng.
- **AC-S62-05 (Refresh API & Concurrency Lock):** Backend `src/dinhso_engine.py` mở 2 endpoint: `POST /api/pipeline/refresh-champion` (xác thực `champion_id` tồn tại trong `models_champion/`, chặn path traversal -> HTTP 400, khóa `FileLock` chống chạy trùng -> HTTP 409 khi đang chạy, hỗ trợ `dry_run` & `half_life_days`, trả `operation_id` + đường dẫn staging) và `GET /api/pipeline/refresh-status` trả trạng thái lần chạy gần nhất + `incumbent_comparison`.
- **AC-S62-06 (ML Audit Hub Refresh Control & Lineage Badge):** `src/frontend_app/src/components/MlAuditHub.jsx` + `src/frontend_app/src/services/api.js` bổ sung nút **"Refresh Weights (Shadow)"** cho từng Champion hoạt động (có hộp thoại xác nhận, trạng thái loading/error rõ ràng), hiển thị badge dòng dõi (`Gen #N` / `Parent`) và bảng so sánh nhanh `Vault 60d: Refresh vs Parent` trên thẻ Staging Candidate trước khi Operator quyết định Promote.

---

### Epic E-62B: Regime Cross-Interaction (`Arm C`) & True Causal 4D PCA (`regime_dim_12..15`)

#### US-623: Causal 4D PCA Restoration in Regime Cache & Pure Anchors (Story Points: `M`)
> **Business Value:** Khôi phục 4 chiều PCA ẩn (`regime_dim_12..15`) đang bị suy biến thành thống kê thô (`3–7` giá trị duy nhất), đồng thời đưa `regime_dim_3` (`Kurtosis`) và `regime_dim_9` (`Spectral_Flatness`) vào tập mỏ neo sạch cho M2/M3.

- **AC-S62-07 (Causal PCA Fit in Regime Cache Builder):** `MarketRegimeVectorBuilder` hỗ trợ `fit_pca_causal(df_raw, cutoff_date)` và `src/scripts/build_regime_stats_cache.py` bắt buộc fit/nạp snapshot PCA nhân quả (`cache/regime_pca/pca_latest.pkl`, chỉ fit trên `date < cutoff_date`) trước khi gọi `compute_batch(df_raw)`. Kết quả `cache/regime_stats_12d_MB.parquet` phải đạt `nunique >= 15` và `std > 1e-6` trên cả 4 cột `regime_dim_12..15` trong 60 ngày gần nhất; dữ liệu sau `cutoff_date` chỉ được gọi `transform()`, tuyệt đối không leak.
- **AC-S62-08 (Audit Parity on Latent Dims):** `src/scripts/leakage_scan.py` (Check 5) mở rộng kiểm định `regime_dim_4..15` (bao gồm 4 chiều PCA mới `12..15`), báo FAIL nếu bất kỳ chiều nào trong 60 ngày cuối bị suy biến (`std <= 1e-6` hoặc `nunique < 15`; đồng bộ `leakage_scan.py` `range(4, 16)`).
- **AC-S62-09 (Pure Schema Anchor Expansion):** `_PURE_BASE_ANCHORS` trong `src/strategy/trainers/base_stream_trainer.py` bổ sung `regime_dim_3` (`Kurtosis`) và `regime_dim_9` (`Spectral_Flatness`) vào cạnh `regime_dim_0, 1` để các profile `v2.7_m2_pure` và `v2.7_m3_pure` sử dụng trực tiếp được L1 Gate mới và Cross-Interaction.
- **AC-S62-17 (Cache-Refresh Parity for TruePCA & Full Artifact Lifecycle):**
  - `FeatureEngineer` (`src/strategy/feature_engineer.py:L226-235, L1731-1737`) làm mới (drop & re-merge) các cột `regime_dim_*` từ `cache/regime_stats_12d_{region_code}.parquet` ngay cả khi `use_cache=True` để không kẹt dữ liệu `regime_dim_12..15` suy biến cũ trong feature parquet.
  - `MonthlyVaultRotator.refit_regime_pca()` đồng bộ `cache/regime_pca/pca_latest.pkl` cùng với `pca_YYYYMM.pkl`; `build_regime_stats_cache.py` chạy không tham số (qua `freshness_guard.py:L205`) luôn tự nạp/fit PCA nhân quả.
  - Bổ sung `"_regime_codebook.joblib"` đồng bộ ở cả 4 điểm (`hub_client.py:L613-628`, `candidate_harvester.py`, `post_train_audit.py:L47-58`, `preprocessing_bundle.py:L52-54`), cập nhật `post_train_audit.py:L251` chấp nhận `"rx_"` (kiểm tra base cols không nằm trong `FORBIDDEN_TARGET_COLS`), và bump `CemeteryAwareSampler.CURRENT_RULE_VERSION = "s62_v28_regime_cross_interact"`.

#### US-624: Number-Level Regime Cross-Interactions (`Arm C`: `cs_z(anchor) × regime`) (Story Points: `L`)
> **Business Value:** Đưa thông tin trạng thái thị trường vào mô hình Poisson/Ranking (`catboost_poisson`, `lgbm_poisson`, `xgb_poisson`) mà không bị `_date_constant_cols` loại bỏ — nâng PnL 6 năm WFO trên cả 3 module (`+1,840k` M1, `+2,240k` M2, `+320k` M3) theo thực chứng A/B.

- **AC-S62-10 (Causal Within-Day Cross-Interaction Generator):** Xây dựng hàm dùng chung `_append_regime_cross_interactions(df, X, anchors=None, regime_dims=None)` trong `base_stream_trainer.py` tính `rx_<anchor>_x_d<k> = cs_z_<anchor> * regime_dim_<k>` cho nhóm anchor cốt lõi (`gan_ratio`, `freq_last_30d`/`freq_30`, `nhip_zscore`, `freq_last_7d`/`freq_7`) × nhóm regime chủ lực (`regime_dim_0, 1, 3, 7, 9`). Các cột `rx_*` biến thiên nội ngày giữa 100 số (`00..99`) nên **không** bị liệt vào `_date_constant_cols` và được giữ nguyên khi huấn luyện Poisson/Ranking; đảm bảo `0` NaN/Inf và chỉ bật theo cờ Optuna/config (`use_regime_cross_interact: bool`) để không phá tương thích Champion cũ.
- **AC-S62-11 (4-Way Inference & Audit Parity):** `BaseStreamTrainer`, `RealityGapEvaluator`, `ModelInference`, và `leakage_scan.py` (`prepare_champion_dmatrix_frame`) dùng chung `_append_regime_cross_interactions()` khi tên cột `rx_*` xuất hiện trong `feature_names` / `preprocessing.json`. Kiểm định parity chứng minh sai lệch đặc trưng và điểm dự báo giữa Train ↔ Sandbox ↔ Live là `< 1e-6`.

---

### Epic E-62C: Shift-Aware L1 Gates (`Spectral_Flatness d9`, `Kurtosis d3`, `Codebook OOD`) & Uniform Decay Priority

#### US-625: Causal Market Codebook OOD Sensor & Shift-Aware L1 Gates (Story Points: `L`)
> **Business Value:** Nhận diện chính xác các cú dịch chuyển phân phối dạng `Kurtosis` (`+1.13σ`), `Spectral_Flatness` (`+1.06σ`), và vùng trạng thái lạ (`Codebook Cluster #4` tăng 4.4×) bằng cơ chế chọn lọc từng luồng và cảm biến rủi ro OOD — tuyệt đối không nhồi Codebook thành raw tree feature.

- **AC-S62-12 (Causal Market Codebook Sensor — Gate-Only Invariant):** Tạo `src/strategy/regime_codebook.py` (`MarketRegimeCodebook`: `StandardScaler + KMeans(n_clusters=6, random_state=42)`) fit thuần nhân quả trên vector 16D `date < cutoff_date`, xuất `cb_min_dist` (khoảng cách Euclid tới tâm cụm gần nhất) và ngưỡng phân vị `codebook_ood_threshold` (ví dụ `p70` / `p80`), lưu thành `*_regime_codebook.joblib` (`< 1MB`), copy & kiểm SHA256 trong `candidate_harvester.py` và `preprocessing_bundle.py`. Khẳng định các cột `cb_min_dist` / `cb_cluster_id` / `cb_dist_*` bị **loại trừ hoàn toàn** khỏi ma trận `X_train` của cây L1 (chỉ dùng tại L1 Gate).
- **AC-S62-13 (Extended Per-Stream L1 Selective Regime Gate):** Mở rộng `calibrate_l1_selective_thresholds()` và `evaluate_l1_selective_regime_gate()` (đồng bộ ở `base_stream_trainer.py`, `reality_gap_evaluator.py`, `model_inference.py`) hỗ trợ thêm 4 trục `regime_gate_axis` tùy chọn theo từng luồng trong Optuna: `low_spectral_flatness_d9` (`regime_dim_9 <= thr`), `low_kurtosis_d3` (`regime_dim_3 <= thr`), `codebook_ood` (`cb_min_dist <= thr`), và `d9_and_codebook_ood`. Trả về mã lý do minh bạch (`REGIME_SPECTRAL_FLATNESS_GATE`, `REGIME_KURTOSIS_GATE`, `REGIME_CODEBOOK_OOD_GATE`) và giữ nguyên 100% hành vi của 5 trục legacy (`off`, `low_w1_d0`, `low_entropy_d1`, `low_entropy_d1_and_low_drift_d7`, `legacy_d0_d1`).
- **AC-S62-14 (Uniform Decay Priority Config):** Cập nhật `config/evolution_engine.yaml`: chuyển `retrain_policy.sample_decay_half_life_options` sang `[null, 1095]` (ưu tiên Uniform, loại bỏ `365` khỏi tìm kiếm Match2 mặc định), bổ sung khối `champion_refresh` (`default_half_life_days: null`, `min_allowed_half_life_days: 730`, `embargo_days: 7`, `vault_days: 60`, `shadow_staging_only: true`), và cập nhật `sprint62` allowlists (`enable_regime_cross_interact`, `regime_gate_axis_allowlist`).

---

### Epic E-62D: Test Isolation Hygiene, TDD & Final QA Gate

#### US-626: Hermetic Unit Tests, Clean Workspace & Full Regression Gate (Story Points: `M`)
> **Business Value:** Đưa toàn bộ bộ `pytest tests/unit` về trạng thái xanh tuyệt đối (loại bỏ 4 bài test phụ thuộc trạng thái file cục bộ và loại bỏ rác `catboost_info/` ở thư mục gốc), đồng thời đảm bảo độ phủ 100% cho Sprint 62.

- **AC-S62-15 (Fix 4 Env-Coupled Tests & Stop `catboost_info/` Pollution):** Sửa cô lập 4 bài test đang phụ thuộc trạng thái ổ đĩa (`tests/unit/test_a_allocator_facade.py` ×2, `tests/unit/test_sprint60_sota_selective_regime.py::test_sprint60_regime_wiring_allocator_executor_and_api`, `tests/unit/test_match2_retrain_step1_hardening.py::test_legacy_forward_match2_optuna_dbs_archived`) dùng `tmp_path`/mock drift & kiểm định schema `MAXIMIZE` thay vì yêu cầu xóa DB sau Cloud Train; thêm `allow_writing_files=False` cho CatBoost trong adapter/test để không sinh `catboost_info/` ở root.
- **AC-S62-16 (Full TDD Coverage & Cloud Payload Guard):** Bộ `tests/unit/test_sprint62_champion_refresh_and_regime.py` + `src/frontend_app/src/components/MlAuditHub.test.jsx` bao phủ `19/19` ACs (gồm `AC-S62-19` Cổng POC-v2); chạy xanh toàn bộ `pytest tests/unit`, `vitest`, `vite build`, `tools/taxonomy_guard.py --no-heal`, `src/scripts/leakage_scan.py`, và xác minh đóng gói Cloud Train ZIP `< 500MB` (`bad_champ = 0`, `0` file `*.jsonl`/`*.db`, mọi file `< 50MB`).

---

## 4. Detailed Use Cases (Ca sử dụng chi tiết)

### UC-621: Operator Triggers Safe Champion Weight Refresh (Shadow Staging)
- **Actor:** Quant Researcher (qua UI `MlAuditHub.jsx` hoặc CLI `src/scripts/refresh_champion_weights.py`).
- **Preconditions:** Champion gốc (VD: `MB_m1_match2_win_572_0205_m1_match2`) tồn tại trong `models_champion/` kèm `*_threshold.json`; `dinhso.db` và `cache/regime_stats_12d_MB.parquet` đã cập nhật.
- **Main Flow:**
  1. Operator chọn Champion cần làm mới và nhấn **"Refresh Weights (Shadow)"** (hoặc chạy CLI `--champion MB_m1_match2_win_572_0205_m1_match2`).
  2. Backend lấy `FileLock`, nạp Gene + Schema + `model_family` của Champion gốc, khóa `sample_decay_half_life_days = None` (Uniform).
  3. Hệ thống cắt tập huấn luyện `date < vault_cutoff_date - 7d`, huấn luyện lại mô hình sạch, kiểm định trên Blind Vault 60d song song với Champion gốc (OFFLINE 23k/80k Multi-Hit).
  4. Kiểm tra Diversity Gate với `exclude_champion_ids = {parent_champion_id}` (chỉ miễn với chính cha nó, vẫn kiểm tương quan với các Champion khác).
  5. Xuất toàn bộ bundle (`.json`/`.joblib`, `_threshold.json`, `_preprocessing.json`, `_encode_maps.json`, `_regime_codebook.joblib` nếu có) sang `models_staging/` với `parent_champion_id` và `incumbent_comparison`.
  6. UI hiển thị Staging Candidate kèm delta `Vault 60d: Refresh vs Parent`; Operator quyết định Promote (qua `PromotionGate`) hoặc Reject.
- **Alternate / Failure Flows:**
  - Nếu truyền `half_life_days = 180` không có cờ override -> HTTP 400 / `ValueError`.
  - Nếu tiến trình Refresh khác đang chạy -> HTTP 409 `REFRESH_ALREADY_RUNNING`.
  - Nếu Refresh tạo ra 0 lệnh trên Blind Vault -> đánh dấu `recommended_action = "REJECT_VAULT_ZERO_TRADES"`.

### UC-622: Zero-Leakage Training & Live Inference with `Arm C` Cross-Interactions + TruePCA
- **Actor:** CPCV Trainer (`base_stream_trainer.py`) & Daily Live Inference (`model_inference.py`).
- **Main Flow:**
  1. `build_regime_stats_cache.py` fit PCA 4D trên `date < vault_cutoff_date`, lưu `cache/regime_pca/pca_latest.pkl`, và transform toàn lịch sử thành `cache/regime_stats_12d_MB.parquet` với `regime_dim_12..15` không suy biến.
  2. Trong Optuna trial, khi `use_regime_cross_interact=True`, `BaseStreamTrainer` gọi `_append_regime_cross_interactions()` sinh các cột `rx_<anchor>_x_d<k>`. Vì mỗi số `00..99` trong cùng ngày có `cs_z_<anchor>` khác nhau, các cột `rx_*` không phải hằng theo ngày nên đi trọn vẹn vào `catboost_poisson`/`lgbm_poisson`/`xgb_poisson`.
  3. Danh sách cột `rx_*` được ghi vào `*_preprocessing.json` và `feature_names_in_`.
  4. Khi chạy Sandbox (`RealityGapEvaluator`) hoặc Live (`ModelInference`), hệ thống phát hiện tiền tố `rx_` trong danh sách đặc trưng của mô hình và gọi đúng hàm `_append_regime_cross_interactions()` trên bảng dữ liệu ngày T (hoàn toàn nhân quả từ `T-1` và z-score nội ngày T), bảo đảm sai số `< 1e-6`.

### UC-623: Shift-Aware L1 Gating (`Spectral_Flatness d9`, `Kurtosis d3`, `Codebook OOD`)
- **Actor:** CPCV Trainer, Sandbox Evaluator & Live Inference Engine.
- **Main Flow:**
  1. Trên tập Train (`date < vault_cutoff_date`), `MarketRegimeCodebook(n_clusters=6)` fit trên 16D `regime_dim_0..15`, đồng thời `calibrate_l1_selective_thresholds()` hiệu chỉnh ngưỡng phân vị (`p50`/`p70`) cho trục Optuna đã chọn (`low_spectral_flatness_d9`, `low_kurtosis_d3`, `codebook_ood`, hoặc `d9_and_codebook_ood`).
  2. Trong ngày T thực chiến (ví dụ giai đoạn thị trường nhảy sang Cluster #4 lạ hoặc `Spectral_Flatness` vọt `+1.06σ`), `ModelInference` tính `cb_min_dist` qua `*_regime_codebook.joblib` và truyền `regime_dim_3, regime_dim_9, cb_min_dist` vào `evaluate_l1_selective_regime_gate()`.
  3. Nếu vượt ngưỡng phân vị đã hiệu chỉnh, L1 Gate chủ động chuyển sang trạng thái `PASS / NO_TRADE` kèm mã lý do tường minh (`REGIME_SPECTRAL_FLATNESS_GATE` / `REGIME_CODEBOOK_OOD_GATE`) trước khi xuống tới `PortfolioExecutor`.

---

## 5. Edge Cases, NFRs & Out-of-Scope (Biên xử lý, Phi chức năng & Ngoại phạm vi)

### 5.1. Edge Cases
1. **Legacy Champions thiếu `parent_champion_id`, `rx_*`, `*_regime_codebook.joblib`:** Mọi loader (`ModelInference`, `RealityGapEvaluator`, `leakage_scan.py`, `post_train_audit.py`) phải fallback an toàn (bỏ qua bước sinh `rx_*` nếu không có trong `feature_names`, bỏ qua Codebook gate nếu `regime_gate_axis` thuộc nhóm legacy).
2. **Độ lệch chuẩn nội ngày `std < 1e-12` hoặc `regime_dim_*` bị NaN:** `_append_regime_cross_interactions()` gán `0.0` và `np.nan_to_num(..., nan=0.0, posinf=0.0, neginf=0.0)` — không bao giờ phát sinh `NaN`/`Inf`.
3. **Refresh Champion thuộc họ `xgb_binary` cũ (như `572_0205`, `207_0421`) so với họ `.joblib` Sprint 60 (`catboost_poisson`, `lgbm_poisson`):** `ChampionRefreshEngine` tự phát hiện định dạng `.json` vs `.joblib` và tái sử dụng đúng `schema_profile` / `feature_columns` của bản gốc.
4. **Cloud Train Payload Guard (`.agents/AGENTS.md`):** File `*_regime_codebook.joblib` chỉ nặng `~5–20 KB` (`<< 50MB`), thuộc allowlist `.joblib`; tuyệt đối không lưu log `.jsonl` hay `.db` vào `models_champion/`. Tổng dung lượng ZIP upload Kaggle giữ `< 500MB`.

### 5.2. Non-Functional Requirements (NFRs)
- **Zero Data Leakage:** PCA 4D, Codebook K=6, và mọi ngưỡng phân vị L1 Gate chỉ được fit trên `date < vault_cutoff_date` (`embargo >= 7d` cho Refresh, `>= 30d` cho forward WFO); `leakage_scan.py` PASS 100%.
- **Parity Accuracy:** Sai lệch tối đa giữa Train, Sandbox và Live đối với `rx_*`, `cb_min_dist` và xác suất dự báo `< 1e-6`.
- **Performance:** Thời gian tính `_append_regime_cross_interactions()` cho 10 năm (`~360k` dòng) `< 2.0s`; `MarketRegimeCodebook.fit()` trên `3,600` ngày `< 0.5s`; Refresh 1 Champion cục bộ `< 60s`.
- **Safety:** `ChampionRefreshEngine` **không bao giờ** ghi đè trực tiếp `models_champion/` — bắt buộc đi qua `models_staging/` và `PromotionGate`.

### 5.3. Explicitly Out-of-Scope (NO-GO theo kiểm định định lượng)
- ❌ **KHÔNG** đưa `100×100` Transition / Co-occurrence `Matrix SVD` vào làm đặc trưng L1 (thực chứng 6Y WFO suy giảm `-1.0M` đến `-3.3M` trên cả 3 module).
- ❌ **KHÔNG** đưa `Pattern VQ-Codebook` (`pat_vq_*`) hoặc `Market Codebook` (`cb_id`, `cb_dist_0..5`, `cb_cond_hit_rate`) vào làm raw tree feature (suy giảm `-1.1M` đến `-6.0M` trên cả 3 module).
- ❌ **KHÔNG** bật lại `daily_top_k_updater.py` (7-day incremental overwrite) và không cho phép short `Half-Life <= 365d` làm mặc định cho Match2 Refresh/Retrain.
- ❌ **KHÔNG** nhồi `Arm C` (`rx_*`) vào Champion `xgb_binary` cũ trong luồng `ChampionRefreshEngine` (POC `Arm 3` chứng minh sập từ `-2,080k` xuống `-5,120k`; `Arm C` chỉ dùng cho Optuna tìm kiếm mới trên Poisson/Ranking).
- ❌ **KHÔNG** sửa mã nguồn sản xuất trong phiên `/plan` này (tuân thủ Superpowers Hard-Gate — chờ User phê duyệt).

---

## 6. Granular Bite-Sized Task Breakdown (`T-62-01..T-62-12`)

> Bảng theo dõi vật lý chi tiết được đồng bộ tại [sprint62-champion-refresh-regime-tasks.md](../plans/sprint62-champion-refresh-regime-tasks.md) và bảng Master [task.md](../plans/task.md).

| Task ID | Epic | Trọng tâm công việc | Tệp tác động chính | Ước lượng |
| :--- | :---: | :--- | :--- | :---: |
| **T-62-01** | E-62B | Khôi phục Causal 4D PCA (`fit_pca_causal`, `pca_latest.pkl`) trong `MarketRegimeVectorBuilder`, `build_regime_stats_cache.py`, `MonthlyVaultRotator`; vá `FeatureEngineer` (`L228, L1733`) luôn refresh `regime_dim_*` trên `use_cache=True`; mở rộng `leakage_scan.py` Check 5 (`regime_dim_4..15`) & `_PURE_BASE_ANCHORS` (`+d3, +d9`) | `market_regime_builder.py`, `build_regime_stats_cache.py`, `vault_rotator.py`, `feature_engineer.py`, `leakage_scan.py`, `base_stream_trainer.py` | M |
| **T-62-02** | E-62B | Xây dựng `_append_regime_cross_interactions()` (`Arm C`: `rx_<anchor>_x_d<k>`) chạy trước `_date_constant_cols` (`L1293, L1600`), gắn cờ Optuna `use_regime_cross_interact`, lưu manifest `_preprocessing.json` & bump `CemeteryAwareSampler.CURRENT_RULE_VERSION = "s62_v28_regime_cross_interact"` | `base_stream_trainer.py` | M |
| **T-62-03** | E-62B | Đồng bộ 4 chiều `rx_*` Cross-Interact sang `RealityGapEvaluator`, `ModelInference`, `leakage_scan.py`, `post_train_audit.py` (mở rộng Check 1 `L251` cho `rx_*`, parity `< 1e-6`, giữ 100% tương thích 5 Champion cũ) | `reality_gap_evaluator.py`, `model_inference.py`, `leakage_scan.py`, `post_train_audit.py` | M |
| **T-62-04** | E-62C | Tạo `MarketRegimeCodebook` (`K=6`, causal fit `< cutoff`, `cb_min_dist` Gate-Only, cấm tuyệt đối vào `X_train`), bổ sung `_regime_codebook.joblib` đồng bộ cả 4 nơi (`hub_client.py:L613`, `candidate_harvester.py`, `post_train_audit.py:L47`, `preprocessing_bundle.py:L52`) | `src/strategy/regime_codebook.py`, `hub_client.py`, `candidate_harvester.py`, `post_train_audit.py`, `preprocessing_bundle.py` | M |
| **T-62-05** | E-62C | Mở rộng `calibrate_l1_selective_thresholds()` & `evaluate_l1_selective_regime_gate()` với 4 trục tùy chọn per-stream (`low_spectral_flatness_d9`, `low_kurtosis_d3`, `codebook_ood`, `d9_and_codebook_ood`) + đồng bộ Trainer/Sandbox/Live | `base_stream_trainer.py`, `reality_gap_evaluator.py`, `model_inference.py` | M |
| **T-62-06** | E-62C | Cập nhật `config/evolution_engine.yaml`: ưu tiên `sample_decay_half_life_options: [null, 1095]`, thêm khối `champion_refresh` (`cadence_days: 60`, `default_post_refresh_gate_axis: "off"`, `multiseed_seeds: [42, 137, 2026]`) & allowlist `sprint62` | `config/evolution_engine.yaml`, `base_stream_trainer.py` | S |
| **T-62-07** | E-62A | Xây dựng `ChampionRefreshEngine` (`src/mlops/champion_refresh.py`) & CLI (`src/scripts/refresh_champion_weights.py`): khóa bất biến `feature_names` gốc (cấm nhồi `rx_*`), Uniform default, guard `half_life >= 730`, tùy chọn `post_refresh_gate_axis` đặt `gate_mode="none"`, kiểm Multi-Seed `[42, 137, 2026]`, fit `_pca_encoder.pkl` + v2 `_preprocessing.json` + `promotion_evidence` (qua Gate 13), Blind Vault 60d + `incumbent_comparison`, xuất `models_staging/` | `src/mlops/champion_refresh.py`, `src/scripts/refresh_champion_weights.py` | L |
| **T-62-08** | E-62A | Gắn miễn trừ `exclude_champion_ids = {parent_champion_id}` trong Diversity Gate (`base_stream_trainer.py`) & vô hiệu hóa an toàn `src/mlops/daily_top_k_updater.py` | `base_stream_trainer.py`, `src/mlops/daily_top_k_updater.py` | S |
| **T-62-09** | E-62A | Thêm API `POST /api/pipeline/refresh-champion` & `GET /api/pipeline/refresh-status` (FileLock 409, allowlist 400, `post_refresh_gate_axis`) + cờ tùy chọn `retire_parent: bool = False` ở `POST /api/pipeline/promote-candidate` | `src/dinhso_engine.py` | M |
| **T-62-10** | E-62A | Nâng cấp `api.js` & `MlAuditHub.jsx`: nút **"Refresh Weights (Shadow)"** + chọn `post_refresh_gate_axis` + lineage/Multi-Seed badge + `Vault 60d: Refresh vs Parent` + tùy chọn `retire_parent` khi Promote + test `MlAuditHub.test.jsx` | `api.js`, `MlAuditHub.jsx`, `MlAuditHub.test.jsx` | M |
| **T-62-11** | E-62D | Cô lập 4 unit test phụ thuộc ổ đĩa (`test_a_allocator_facade.py` ×2, `test_sprint60_...`, `test_legacy_forward_match2_optuna_dbs_archived`) & thêm `allow_writing_files=False` tại `sota_model_adapter.py:L228-237` triệt tiêu `catboost_info/` ở root | `test_a_allocator_facade.py`, `test_sprint60_sota_selective_regime.py`, `test_match2_retrain_step1_hardening.py`, `sota_model_adapter.py` | S |
| **T-62-12** | E-62D | Hoàn thiện bộ TDD `tests/unit/test_sprint62_champion_refresh_and_regime.py` phủ **`19/19` ACs** + chạy Final QA Gate (`CP-2`: full pytest, vitest, vite build, `leakage_scan`, `taxonomy_guard --no-heal`, Cloud ZIP `< 500MB`) | `tests/unit/test_sprint62_champion_refresh_and_regime.py`, `src/mlops/hub_client.py` | M |

---

## 7. QA Checkpoints & Verification Strategy (`CP-0`, `CP-1`, `CP-2`)

| Checkpoint | Thời điểm | Tiêu chí PASS bắt buộc |
| :--- | :--- | :--- |
| **CP-0 (Feature & Gate Core)** | Sau `T-62-01..T-62-06` | `build_regime_stats_cache.py` tạo `regime_dim_12..15` (`nunique >= 15`); `rx_*` parity `< 1e-6` giữa Train/Sandbox/Live; `cb_min_dist` bị loại khỏi `X_train`; `leakage_scan.py` PASS 100%. |
| **CP-1 (Champion Refresh E2E)** | Sau `T-62-07..T-62-10` | Dry-run Refresh `572_0205` & `207_0421` xuất bundle vào `models_staging/` với `parent_champion_id`, `incumbent_comparison`, không đụng `models_champion/`; Diversity Gate chỉ miễn `parent_champion_id`; API trả đúng `200/400/409`; `MlAuditHub.test.jsx` PASS. |
| **CP-2 (Final Release Gate)** | Sau `T-62-11..T-62-12` | `pytest tests/unit` 100% PASS (`0` failed); Frontend `vitest` & `vite build` PASS; `tools/taxonomy_guard.py --no-heal` PASS; `catboost_info/` không xuất hiện ở root; Cloud ZIP `< 500MB` (`bad_champ = 0`, `0` `.jsonl`/`.db`). |
