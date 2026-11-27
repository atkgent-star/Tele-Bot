# ML End-to-End Deep Forensic Analysis & Audit Report (2026-11-21)

> **Metadata (Dockit Standard)**
> - **Document ID:** `ml-e2e-deep-forensic-analysis-20261121`
> - **Target Objective (Mục tiêu cốt lõi):** Báo cáo pháp y chuyên sâu toàn chuỗi ML (`/ml-analyze` + `/ml-audit`) từ bước giao bài Cloud Train → Feature Engineering & Data Leakage → ML/Hierarchical/Optuna → WFO/Outer Gate/Vault → Sandbox Audit & Live Serving cho **từng model** và **toàn bộ 17 Champion hiện hữu**, đối chiếu chuẩn tài liệu thiết kế để làm cơ sở lập kế hoạch xử lý triệt để.
> - **Audit Date:** `2026-11-21` (Dataset range: `2016-06-01` → `2026-11-20`, `3,763` draws; Overnight Cloud Job: `master_20261120_175612`).
> - **Scope:** All 12+ training streams (`m1..m3_match2`, `m1..m4_top2`, `m1..m3_combo2`, `m8_consensus`, `a_allocator`, `match3/top3/center`), 17 champions in `models_champion/`, 3 portfolios (`PF_MB_x7`, `PF_MB_x2`, `PF_MB_pa3`), 4 Kaggle GPU shard logs (`15+` GPU-hours), 6 Optuna SQLite DBs (`2,756` COMPLETE trials), and 81 Outer Gate cemetery records.
> - **Related Documents (Internal Links):**
>   - [per-model-deep-forensic-analysis-20261121.md](./per-model-deep-forensic-analysis-20261121.md) (Báo cáo phân tích chuyên sâu từng model — 13 sections chi tiết M1/M2/M3/M4/M8/AL)
>   - [no-trade-recovery-action-plan.md](../../stories/no-trade-recovery-action-plan.md)
>   - [ml-e2e-recovery-certification.md](../../reports/ml-e2e-recovery-certification.md)
>   - [evolution_engine.yaml](../../../config/evolution_engine.yaml)
>   - [trade_champions.json](../../../config/trade_champions.json)
>   - [base_stream_trainer.py](../../../src/strategy/trainers/base_stream_trainer.py)
>   - [hierarchical_trainer.py](../../../src/strategy/trainers/hierarchical_trainer.py)
>   - [trainer_combo_meta.py](../../../src/strategy/trainers/trainer_combo_meta.py)
>   - [reality_gap_evaluator.py](../../../src/strategy/reality_gap_evaluator.py)

---

## 1. Executive Summary (Tóm tắt Điều hành)

Cuộc kiểm định pháp y toàn chuỗi xác nhận **không phải do thị trường ngẫu nhiên đơn thuần** mà việc chạy Cloud Train qua đêm (`master_20261120_175612`, >15 giờ GPU) tạo ra **0 Champion mới** là kết quả của **nhiều lỗi toán học/kiến trúc nghiêm trọng (P0)** xếp chồng lên **vấn đề overfit mô hình & suy thoái feature (P1/P2)**.

### 1.1 Bảng Điểm Tổng Quan So Với Tài Liệu Chuẩn (Architecture vs. Reality Gap)

| Hạng mục / Quy chuẩn | Tài liệu / Spec chuẩn | Thực tế trong Code & Runtime | Trạng thái | Mức độ |
| :--- | :--- | :--- | :---: | :---: |
| **Golden Rule #1 (Inner CV == Outer Gate)** | `/ml-analyze` & `evolution_engine.yaml`: Phải đồng nhất công thức settlement giữa Inner CV và Outer Gate | **VI PHẠM NẶNG:** Inner CV (`L1055`) cộng đủ multi-hit (`0, 1, 2, 3`), nhưng Outer Gate Tier 1 (`L2418`) & Tier 2 Vault (`L2467`) ép nhị phân (`+1`), gây phạt oan **-13.9% EV** và giết **41 trial dương**! | **BREAK** | **P0** |
| **Combo2 Meta Gate Metric** | `trainer_combo_meta.py`: Lọc model có lợi thế xác suất vượt nền (~6.5%) | So sánh **PR-AUC** (`~0.05–0.07`) với ngưỡng **ROC-AUC** (`> 0.51`) tại `L168` → bất khả thi toán học, giết **100%** `combo2`! | **BUG** | **P0** |
| **Multi-Shard Dispatch** | Cloud GPU Hub chia đều N model cho K worker | `hub/api.py:L248-251` fallback nhét **toàn bộ 11 model** vào Shard 5 khi `sub_models == []`, giảm budget từ `172m` → `29m`/model | **BUG** | **P0** |
| **Top2 3-Digit (`m4_top2`)** | `trade_champions.json` đã disable `m4_top2`; trainer hỗ trợ 10Y trên Kaggle | `autotrain_config.json` vẫn giao `m4_top2`; ma trận 10Y (`3.76M×107`) phình `~13.5–18 GB` RAM → Kaggle OOM (`SIGKILL`); Optuna DB local bị Float Overflow (`3.52e14`) | **BREAK** | **P0** |
| **Data Leakage (Feature & WFO)** | `causal_wfo.py` + `feature_engineer.py`: Strict `T-1`, `gap >= 30d`, isolated vault | **SẠCH** ở Feature Matrix (`10Y max AUC = 0.5030` match2 / `0.5089` top2) & WFO Split. **NHƯNG CÓ SOFT LEAK** ở cửa sổ 90d Sandbox Audit của 3 Champion đang LIVE (trùng 15 ngày `2026-08-23..09-06` trước ngày tạo model `2026-09-05`) | **PARTIAL GAP** | **P1** |
| **Live PCA Preprocessing Parity** | `no-trade-recovery-action-plan.md` & `preprocessing_bundle.py`: Fail-closed nếu thiếu PCA | 14/14 champion `match2` trong `models_champion/` yêu cầu `pca_dim_0..4` nhưng **0 file `_pca_encoder.pkl` tồn tại**; 3 model LIVE chạy bằng ngoại lệ legacy zero-fill `pca_dim_* = 0.0` | **GAP** | **P1** |
| **Hierarchical Alpha / Regularization** | Tìm cạnh tranh dương ổn định qua 5 fold WFO | Overfit cực nặng (`max_depth` tới `6`, `feature_weights x10/x15`): Train PR-AUC cao gấp `1.7x–12x` Val PR-AUC; **0 trial dương ở Folds 3–5** trên toàn bộ 6 stream! | **ALPHA GAP** | **P1** |
| **Cloud Payload & Diff Export** | `AGENTS.md`: Payload `<500MB`, cấm `.jsonl`/`.db`, chỉ export model mới | Đã hotfix `cloud_train_pipeline.ipynb` & `hub_client.py` trong phiên này; **cần restart `uvicorn` (PID 523788)** để nạp code mới | **FIXED (PENDING RESTART)** | **P1** |
| **A_Allocator & M8 Consensus** | Huấn luyện trên OOS real predictions của M1/M2/M3 | Cloud Payload Guard chặn `*.jsonl` → `trainer_a_allocator.py` trên Kaggle **100% fallback về dữ liệu giả lập DB**; `a_allocator_v2_policy.json` & `m8_consensus.pkl` đều **không tồn tại** | **GAP** | **P1** |
| **Portfolios (`PF_MB_pa3`, `PF_MB_x2`)** | Không được dùng champion bị quarantine ở mode LIVE | Chỉ `PF_MB_x7` đã sửa sang `resolve_from_registry`; `PF_MB_pa3` & `PF_MB_x2` vẫn khóa cứng các `combo2` champion đã bị quarantine/fail ở `required_mode: LIVE` | **BREAK** | **P1** |

---

## 2. End-to-End Pipeline Forensic Audit (Phân tích Theo 6 Giai Đoạn)

```mermaid
flowchart LR
    S1["Stage 1: Dispatch & Sharding\n(BUG-SHARD-01, BUG-CFG-01)"] --> S2["Stage 2: Packaging & Notebook\n(Fixed, Pending Restart, pip waste)"]
    S2 --> S3["Stage 3: Feature Matrix & Leakage\n(Clean 10Y AUC, 33/253 Dead Feats)"]
    S3 --> S4["Stage 4: ML / Hierarchical / Optuna\n(Severe Overfit, BUG-CB2-01, BUG-M4-01)"]
    S4 --> S5["Stage 5: WFO / Outer Gate / DSR\n(BUG-WFO-01 -13.9% EV, BUG-DSR-01)"]
    S5 --> S6["Stage 6: Sandbox Audit & Live\n(15d Overlap, Zero-Fill PCA, PF Break)"]
```

### Stage 1: Giao Bài & Phân Mảnh (Dispatch, Sharding & Config)

1. **`BUG-SHARD-01` (P0) — Shard 5 bị nhét lại toàn bộ 11 model:**
   - **Vị trí:** `E:\GrowMindset\Cloud GPU Hub\hub\api.py:L248-251`
   - **Cơ chế lỗi:** Khi gửi `11` model với `num_workers = 5`, công thức `chunk_size = math.ceil(11 / 5) = 3` phân bổ: Shard 1 (`[0:3]`), Shard 2 (`[3:6]`), Shard 3 (`[6:9]`), Shard 4 (`[9:11]`), Shard 5 (`[11:14] = []`). Dòng fallback `models_per_shard.append(sub_models if sub_models else models_list)` lập tức gán **lại toàn bộ 11 model** cho Shard 5!
   - **Hậu quả thực tế (`master_20261120_175612`):** Shard 5 chạy trùng lặp toàn bộ 11 model với `budget = ~29m/model` (so với `172m/model` ở Shard 1–4), gây cạn kiệt trial & lỗi dây chuyền.
   - **Cách sửa chuẩn:** Phân chia kiểu balanced round-robin (`[models[i::n] for i in range(min(n, len(models)))]`) hoặc cắt giảm số worker thực tế xuống `min(num_workers, len(non_empty_chunks))`.
2. **`BUG-CFG-01` (P1) — Xung đột giữa `autotrain_config.json` và `config/trade_champions.json`:**
   - `config/trade_champions.json` đã tắt rõ `m4_top2` (`_disabled_models.m4_top2`), nhưng `autotrain_config.json` (`cloud_train.selected_models`) vẫn đưa `m4_top2` vào mọi đợt Cloud Train hàng ngày, gây crash Shard 2.
   - Đồng thời danh sách `models` tổng của `autotrain_config.json` vẫn liệt kê `m3_center_top3`, `m3_center_match3`, `m8_consensus`, `a_allocator` vốn chưa có đủ điều kiện dữ liệu/artifact trên Kaggle.

### Stage 2: Đóng Gói & Thực Thi Trên Kaggle Notebook (Packaging & Execution)

1. **Đã xử lý trong phiên `2026-11-21` (đã đồng bộ template CGH, chờ restart `uvicorn`):**
   - `cloud_train_pipeline.ipynb` Cell 2 (`Type: dir` branch khi Kaggle auto-unzip dataset) đã được bổ sung copy `payout_config.json`, `config/`, `models_champion/`, `models/` và tạo `_PRE_TRAIN_SNAPSHOT`.
   - Cell 5 đã viết lại thành diff-only export (chỉ xuất file model thực sự mới/thay đổi, đảm bảo `oos_pnl` là `float`, không re-export 17 legacy model hay `a_allocator_latest.json`).
   - `src/mlops/hub_client.py:L614-633` (`collect_candidate_prefixes`) đã chặn quét thư mục non-model (`.kaggle`, `src`, `config`, `cache`, `docs`) và loại bỏ file cấu hình.
2. **`BUG-NB-01` (P2) — Lãng phí ~3 phút/shard khi `pip install fastparquet`:**
   - Cell 1 của `cloud_train_pipeline.ipynb` chạy `pip install -q fastparquet` gặp `NewConnectionError` retry 5 lần trên Kaggle, tốn ~3 phút × 5 shard = 15 phút GPU dù `combo_feature_engineer.py` đã chuyển sang `pyarrow`-first.
3. **`BUG-SVC-01` (P1) — Tiến trình `uvicorn` đang chạy mã nguồn cũ:**
   - PID `523788` khởi động lúc `2026-11-20 17:36:12` — chưa nạp các bản vá `hub_client.py` và `cloud_dispatch.py` của ngày `2026-11-21`.

### Stage 3: Feature Engineering & Data Leakage Forensic Audit

#### 3.1 Kiểm định Data Leakage Định lượng trên Ma trận 10 Năm (`376,300` dòng × `253` feature số)

Kiểm tra trực tiếp toàn bộ cache 10 năm (`cache/features/851e221b6fcb48bfbf56768095a8c888`, `2016-06-01` → `2026-11-20`, `3,763` ngày) và mã nguồn `src/strategy/feature_engineer.py`, `src/strategy/feature_builders/lottery_tech_builder.py`, `src/strategy/causal_wfo.py`:

| Kiểm tra Leakage | Phạm vi & Phương pháp | Kết quả Thực tế | Kết luận |
| :--- | :--- | :--- | :---: |
| **Single-Feature AUC vs `match_2_hits`** | Quét toàn bộ 253 feature số trên 376,300 mẫu (10 năm) | Top 3: `trending_score` (`0.5030`), `tail_freq_7` (`0.5026`), `head_freq_7` (`0.5021`); Min: `gan` (`0.4986`). Biên độ lệch khỏi `0.5000` chỉ `±0.0030` | **CLEAN (Zero Leak)** |
| **Single-Feature AUC vs `is_top_2`** | Quét toàn bộ 253 feature số trên 376,300 mẫu (10 năm) | Top 3: `head_freq_7` (`0.5089`), `freq_30` (`0.5064`), `drop_count` (`0.5064`); Min: `gan` (`0.4931`). Hoàn toàn nằm trong nhiễu thống kê (`SE ≈ 0.008`) | **CLEAN (Zero Leak)** |
| **Static Code Audit: `build_trending_matrix`** | `lottery_tech_builder.py:L50-59` | Dùng tường minh `.shift(1).rolling_mean(window_size=window)` → chỉ nhìn quá khứ `< T` | **CLEAN** |
| **Static Code Audit: `stat_features_all_days`, `m2_*`, `m3_*`** | `feature_engineer.py:L645, L1179-1248` | `gan`/`freq` tính từ `history_buffer` trước khi append ngày `T`; `m2`/`m3` dùng `date_lag1`, `date_lag2`, `date_lag3` | **CLEAN** |
| **Chronological WFO & Vault** | `causal_wfo.py` | Bắt buộc `train_dates.max() < val_dates.min()`, `gap_days >= 30`, Validation không chồng lấn, Vault cuối `120` ngày tách riêng | **CLEAN** |
| **Hierarchical Stage 1 Macro PR-AUC (`0.547`/`0.335`)** | `hierarchical_trainer.py:L251-278` | Nhãn Stage 1 là binary group winner (`match2`: 2 nhóm → base rate ~54%; `top2`: 3 nhóm → base rate ~33.3%). PR-AUC bằng đúng base rate (không phải leak, mà là zero lift) | **CLEAN (Not a Leak)** |
| **MN/MT Bleed-over Injection** | `feature_engineer.py:L1363-1398` | Hợp lệ theo trình tự thời gian (MN 16:15, MT 17:15 → MB 18:15), **nhưng gây Train/Serve Skew** nếu Live Inference chạy trước 17:30 (lúc MN/MT chưa có kết quả → toàn số `0`) | **SKEW RISK** |
| **90d Sandbox Audit của 3 Model LIVE** | `audit_champion_gene.py` & `_audit.json` | 3 model tạo ngày `2026-09-05`, nhưng cửa sổ audit chạy `2026-08-23..2026-11-20` → **chồng lấn 15 ngày In-Sample (`2026-08-23..09-06`)!** Chi tiết ở mục 3.2 | **SOFT LEAK (AUDIT)** |

#### 3.2 Feature Chết & Suy Thoái Dữ Liệu (`BUG-FEAT-01` — P2)

Quét phương sai (`std == 0`) trên toàn bộ 253 feature số phát hiện tỷ lệ feature chết rất cao:
- **33/253 feature chết tuyệt đối trong suốt 10 năm (`std == 0.0`):**
  - `is_in_news` (luôn bằng `0`).
  - **30/150 feature `m2_*` (`m2_*_sinh_count` và `m2_*_khac_count`):** `feature_engineer.py:L451-466` chỉ đếm `"SinhXuat"`/`"KhacXuat"` khi `signal_list` là `dict`, nhưng dữ liệu trong `table_user_vltk_signals.parquet` lưu dạng `list` → 30 cột này bằng `0` vĩnh viễn!
  - `regime_dim_11`: `min = 0.0000`, `max = 0.0000` suốt 3,763 ngày.
- **42/253 feature chết trong 180 ngày gần nhất**, đặc biệt nghiêm trọng:
  - **9 trên 16 chiều của Market Regime Vector (`regime_dim_4` → `regime_dim_12`) có `last60_std == 0.00000`** trong `cache/regime_stats_12d_MB.parquet`! Chỉ còn 7/16 chiều còn biến thiên ở hiện tại.
  - `tiet_khi_sin`, `tiet_khi_cos` có phương sai bằng `0` trong lát cắt cache 180 ngày.

### Stage 4: ML Training, Hierarchical Architecture & Optuna

1. **`BUG-CB2-01` (P0) — Nhầm PR-AUC với ROC-AUC giết 100% `combo2`:**
   - **Vị trí:** `src/strategy/trainers/trainer_combo_meta.py:L128, L168`
   - **Cơ chế:** Hàm `train()` trả về `val_auc = average_precision_score(y_val, preds)` (**PR-AUC**). Với xác suất nền của `combo2` khoảng `6.5%`, PR-AUC thực tế là `~0.05–0.07`. Thế nhưng dòng `L168` đặt cổng kiểm định `if val_auc > 0.51:` (ngưỡng của ROC-AUC!).
   - **Bằng chứng thực tế (`master_20261120_175612`):** `m3_combo2` Fold 1 (`+100đ`, `WR=11.11%`) và Fold 3 (`+100đ`, `WR=11.11%`) đều có lời nhưng bị loại ngay lập tức vì `val_auc = 0.068 < 0.51`.
   - **Thiếu dữ liệu đầu vào `combo2`:** `cache/combo_scores/scores_history.parquet` chỉ có `181` ngày (`2026-05-25..2026-11-21`, nhỏ hơn ngưỡng tối thiểu `561` ngày của WFO/CPCV) và chỉ có 2 cột `score_m1_match2`, `score_m3_match2` — **hoàn toàn thiếu `score_m2_match2`**, khiến `m2_combo2` không có feature nền nào!
2. **`BUG-M4-01` (P0) — `m4_top2` OOM trên Kaggle 10Y & Optuna DB bị tràn số:**
   - Lỗi code (`get_target_col -> "is_top_3"`, `m4` trong `BaseStreamTrainer.get_features()`) đã được sửa và kiểm thử thành công cục bộ trên lát cắt 62 ngày (`62,000 × 107`, `24.95 MB`, `28.78s`).
   - Tuy nhiên khi chạy full 10 năm (`3,760` ngày = `3,760,000 × 107` dòng), riêng `df_full` đã chiếm `~1.51 GB`; quá trình `prepare_data` + `PCA` + `XGBoost DMatrix` tạo `4–5` bản sao `float64` đẩy đỉnh RAM lên `~13.5–18 GB` → vượt giới hạn RAM Kaggle (`SIGKILL` OOM).
   - Ngoài ra, `models/optuna_wfo_m4_top2.db` cục bộ vẫn lưu giá trị tràn số cũ (`Best Obj = 352,128,190,411,579.0`) cần xóa/reset trước khi train lại.
3. **`BUG-HIER-01` (P1) — Overfit nghiêm trọng & Báo cáo nhầm Metric ở `HierarchicalStreamTrainer`:**
   - **Vị trí:** `src/strategy/trainers/hierarchical_trainer.py:L285, L314`
   - Hàm `train()` trả về `macro_results` (Stage 1 Macro PR-AUC) thay vì Stage 2 Micro PR-AUC, làm lệch nhật ký và logic đánh giá.
   - Không gian tìm kiếm cho phép `max_depth` lên tới `6` kết hợp `feature_weights x10 / x15` trên tập feature nhiễu cao gây hiện tượng **overfit cực độ** trên tất cả 6 stream chính:
     - `m1_match2`: Train Micro PR-AUC `0.4165` → Val `0.2461` (Base `0.238`)
     - `m3_match2`: Train Micro PR-AUC `~0.38+` → Val `~0.244` (Base `0.238`)
     - `m1_top2`: Train Micro PR-AUC `0.1211` → Val `0.0137` (Base `0.010`)
     - `m2_top2`: Train Micro PR-AUC `0.1767` → Val `0.0148` (Base `0.010`)
     - `m3_top2`: Train Micro PR-AUC `0.1987` → Val `0.0159` (Base `0.010`)
   - Hệ quả rõ rệt trong `evolution_cemetery.jsonl`: **81/81 ứng viên bị loại đều tự ép `kelly_fraction → 0.0010` (mức sàn) và `thr_pct → 99%`** (chiến lược "cố gắng vào lệnh ít nhất để lỗ ít nhất"), và **Folds 3–5 có đúng 0 trial dương trên MỌI stream!**

### Stage 5: WFO / CPCV, Outer Gate, Tier 2 Vault & DSR

1. **`BUG-WFO-01` (P0 — NGHIÊM TRỌNG NHẤT) — Outer Gate vứt bỏ Multi-Hit (`2-hit`/`3-hit`) của `match2`:**
   - **Vị trí:** `src/strategy/trainers/base_stream_trainer.py:L1055-1056` (Inner CV) vs `L2418-2419` (Outer Gate Tier 1) & `L2467-2468` (Outer Gate Tier 2 Vault).
   - **Đối chiếu mã nguồn:**
     - Inner CV (`L1055-1056`): Cộng đúng số lần khớp thực tế `raw_targets_v[i]` (`0, 1, 2, 3`) cho `match2`.
     - Outer Gate Tier 1 (`L2418-2419`): `if _r["hit"]: _daily_eval[_d]["hits"] += 1` (chỉ cộng `+1` nhị phân!).
     - Outer Gate Tier 2 Vault (`L2467-2468`): `if hit_bool: vault_daily_counts[date_str]["hits"] += 1` (chỉ cộng `+1` nhị phân!).
   - **Tác động toán học (MB 27 giải, chi phí 23, payout 80):**
     - Kỳ vọng đúng (multi-hit): `E[hits] = 0.2700` → `EV = (0.27 × 80 - 23) / 23 = -6.09%`.
     - Kỳ vọng bị bóp méo (single-hit boolean): `P(hit >= 1) = 1 - 0.99^27 = 0.2377` → `EV = (0.2377 × 80 - 23) / 23 = -17.32%`.
     - **Chênh lệch: `-13.9%` doanh thu trả thưởng bị cắt mất oan uổng!**
   - **Thiệt hại đã xác minh từ Optuna DBs (`master_20261120_175612`):**
     - `m1_match2`: **25 trial dương ở Inner CV** (tốt nhất `+413.7k`) bị đẩy rớt xuống âm nặng tại Outer Gate (`best pnl_10y = -324.0`).
     - `m3_match2`: **16 trial dương ở Inner CV** (tốt nhất `+376.8k`) bị đẩy rớt xuống âm nặng tại Outer Gate (`best pnl_10y = -714.7`).
2. **`BUG-DSR-01` (P2) — Phạt DSR quá mức khi số trial thực chạy thấp:**
   - **Vị trí:** `src/strategy/trainers/base_stream_trainer.py:L2571`
   - `n_trials_search = int(cand.get("n_trials", _MAX_OPTUNA_TRIALS))` lấy mặc định `1000` dù các fold sau trên Kaggle chỉ kịp chạy `27–68` trial, khiến Deflated Sharpe Ratio (`min_dsr = 0.95`) chịu mức phạt multiple-testing cao giả tạo.

### Stage 6: Sandbox Audit & Live Serving (`/ml-audit`)

1. **`BUG-SETTLE-01` (P1) — Lệch 3 chiều về quy ước Settlement `match2`:**
   - Inner CV (`base_stream_trainer.py:L1055`): tính **multi-hit** (`raw_targets_v[i]`).
   - Outer Gate (`base_stream_trainer.py:L2418, L2467`): tính **single-hit boolean**.
   - Sandbox Reality Gap Evaluator (`reality_gap_evaluator.py:L656, L740-742`): ép `hit_numbers = set(draw["numbers"])` và cộng `day_hits += 1` (`settlement_version = "ONCE_PER_DAY"`).
   - **Cần chốt dứt khoát 1 chuẩn duy nhất (Single Source of Truth):** Nếu quy ước vận hành thực tế của `match2` thanh toán đa giải (multi-hit) thì cả Outer Gate và Reality Gap Evaluator phải cộng theo số lần xuất hiện thực tế (`Counter(draw["numbers"])[n_str]`); ngược lại nếu muốn chạy siêu bảo thủ `ONCE_PER_DAY` thì Inner CV cũng phải dùng nhị phân để không lệch pha.
2. **`BUG-AUDIT-01` (P1) — Bất thường trong 3 Champion đang được kích hoạt LIVE ngày `2026-11-21`:**
   - 3 model LIVE hiện tại (`MB_m1_match2_win_572_0205_m1_match2`, `MB_m3_match2_win_207_0421_m3_match2`, `MB_m3_match2_win_215_0120_m3_match2`) đều được sinh ngày **`2026-09-05`**, nhưng:
     1. **Thiếu toàn bộ `_pca_encoder.pkl` dù cây XGBoost yêu cầu `pca_dim_0..4`:** Cả `reality_gap_evaluator.py:L1281-1295` lẫn `model_inference.py:L1147-1206` đều dùng ngoại lệ `snapshotted legacy model` để điền `0.0` cho 5 chiều `pca_dim_0..4`. Tuy giữ được tính nhất quán Audit == Live (zero-fill parity), nhưng đồng nghĩa 5 nhánh feature PCA trong cây đang bị liệt hoàn toàn.
     2. **Chồng lấn 15 ngày In-Sample trong cửa sổ Audit 90 ngày (`2026-08-23..2026-11-20`):**
        - `win_572_0205` (`m1_match2`): Tổng `82t / +2,570,000đ` → Trùng `<2026-09-07`: `15t / +675,000đ` (`26.3%`) | **Thuần OOS `>=2026-09-07`: `67t / +1,895,000đ`** (Vẫn dương tốt).
        - `win_207_0421` (`m3_match2`): Tổng `84t / +1,540,000đ` → Trùng `<2026-09-07`: `15t / +275,000đ` (`17.9%`) | **Thuần OOS `>=2026-09-07`: `69t / +1,265,000đ`** (Vẫn dương tốt).
        - `win_215_0120` (`m3_match2`): Tổng `81t / +1,485,000đ` → Trùng `<2026-09-07`: `13t / +905,000đ` (**`60.9%` tổng lợi nhuận nằm ở 13 lệnh chồng lấn!**) | **Thuần OOS `>=2026-09-07`: `68t / +580,000đ`** (Yếu hơn hẳn khi loại overlap).
     3. **Thiếu đối chiếu 8-Metric (`recorded: None`, `audited: None`):** File `_audit.json` tái tạo lúc `2026-11-21 00:56` chỉ có `sandbox_simulated`, không có `recorded` để kiểm tra Reality Gap so với WFO gốc.
3. **`BUG-PF-01` (P1) — `PF_MB_pa3` và `PF_MB_x2` trỏ vào Champion đã bị Quarantine/Fail:**
   - `models_champion/PF_MB_pa3_portfolio.json` và `models_champion/PF_MB_x2_portfolio.json` vẫn đặt `required_mode: "LIVE"` cho `MB_m1_combo2_win_0_0012_m1_combo2`, `MB_m2_combo2_win_1410_0318_m2_combo2`, `MB_m3_combo2_win_0_0037_m3_combo2` (đã bị quarantine hoặc không tồn tại file model). Chỉ `PF_MB_x7_portfolio.json` được cập nhật đúng sang `resolve_from_registry: True`.

---

## 3. Detailed Per-Model Forensic Breakdown (Phân tích Chi Tiết Từng Model)

### 3.1 Tổng hợp Kết quả Huấn luyện & Audit theo Từng Stream (12+ Streams)

| Model Stream | Architecture / Trainer | Trạng thái Cloud Train (`master_20261120_175612`) | Optuna / WFO Evidence | Champion LIVE Hiện Tại | Bug / Gap Chính | Kết luận |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **`m1_match2`** | `HierarchicalStreamTrainer` (`trainer_match2.py`) | Hoàn tất 5 folds (Shard 1) — **0 champ mới** | `400+` trials; **25 trial dương ở Inner CV** (max `+413.7k`), nhưng Outer Gate best `pnl_10y = -324.0`; Train `0.4165` → Val `0.2461` | `MB_m1_match2_win_572_0205` (`+1.895M` thuần OOS `>=Sep-07`, zero-fill PCA) | `BUG-WFO-01` (mất multi-hit `-13.9% EV`), `BUG-HIER-01` (overfit), `BUG-AUDIT-01` (thiếu PCA) | **FIX P0 (WFO) + REGULARIZE** |
| **`m2_match2`** | `HierarchicalStreamTrainer` (`trainer_match2.py`) | Hoàn tất 5 folds (Shard 3) — **0 champ mới** | Folds 3–5 có `0` trial dương; 30/150 feature `m2_*_sinh/khac_count` chết (`std=0`) | **KHÔNG CÓ** (`win_15_0129` AUDIT FAIL & SHADOW) | `BUG-WFO-01`, `BUG-FEAT-01` (30 cột M2 chết), thiếu dữ liệu M2 mạnh | **FIX P0 + FIX M2 FEATS** |
| **`m3_match2`** | `HierarchicalStreamTrainer` (`trainer_match2.py`) | Hoàn tất 5 folds (Shard 4) — **0 champ mới** | **16 trial dương ở Inner CV** (max `+376.8k`), Outer Gate best `pnl_10y = -714.7`; Folds 3–5 `0` trial dương | `MB_m3_match2_win_207_0421` (`+1.265M` thuần OOS), `win_215_0120` (`+580k` thuần OOS, 60.9% PnL là overlap) | `BUG-WFO-01`, `BUG-HIER-01`, `BUG-AUDIT-01` (ưu tiên `win_207_0421`, cân nhắc tách `win_215_0120`) | **FIX P0 (WFO) + REGULARIZE** |
| **`m1_top2`** | `HierarchicalStreamTrainer` (`trainer_top2.py`) | Hoàn tất 5 folds (Shard 1) — **0 champ mới** | Train PR-AUC `0.1211` → Val `0.0137` (Base `0.010`); toàn bộ cemetery đẩy `kelly=0.001`, `thr=99%` | **KHÔNG CÓ** | `BUG-HIER-01` (overfit `8.8x`), tỷ lệ dương cực thưa (`1%`) | **OVERFIT — CẦN R&D REGULARIZATION** |
| **`m2_top2`** | `HierarchicalStreamTrainer` (`trainer_top2.py`) | Hoàn tất 5 folds (Shard 3) — **0 champ mới** | Train PR-AUC `0.1767` → Val `0.0148` (Base `0.010`, overfit **`11.9x`**!) | **KHÔNG CÓ** | `BUG-HIER-01` + 30 cột `m2_*` chết | **OVERFIT NẶNG** |
| **`m3_top2`** | `HierarchicalStreamTrainer` (`trainer_top2.py`) | Hoàn tất 5 folds (Shard 4) — **0 champ mới** | Train PR-AUC `0.1987` → Val `0.0159` (Base `0.010`, overfit **`12.5x`**!) | **KHÔNG CÓ** | `BUG-HIER-01` (overfit cực đoan trên target 1%) | **OVERFIT NẶNG** |
| **`m4_top2`** | `TrainerTop2Sniper` (`trainer_top2_sniper.py`, 3-digit 000–999) | **CRASH Shard 2** (code bugs cũ + OOM 10Y) | Code bugs đã sửa (verify 62d OK `24.95MB`), nhưng 10Y `3.76M×107` ăn `13.5–18GB` RAM; Optuna DB local bị Float Overflow `3.52e14` | **DISABLED** (`win_0_3cd1899` `ROE=-42.18%`, quarantined) | `BUG-M4-01` (10Y OOM + Overflow DB), `BUG-CFG-01` (vẫn bị dispatch trong `autotrain_config.json`) | **TẮT KHỎI CLOUD CHO ĐẾN KHI TỐI ƯU RAM** |
| **`m1_combo2`** | `ComboMetaTrainer` (`trainer_combo_meta.py`) | Chạy trên Shard 1 — **0 champ mới** | Bị giết bởi cổng `val_auc > 0.51` dù dùng PR-AUC (~0.06); `scores_history.parquet` chỉ có `181d` (`<561d`) | **KHÔNG CÓ** (`win_1500` Kelly=0 Phantom, quarantined) | `BUG-CB2-01` (PR-AUC vs ROC-AUC), thiếu lịch sử score dài hạn (`181d`) | **FIX P0 (GATE) + BACKFILL SCORES** |
| **`m2_combo2`** | `ComboMetaTrainer` (`trainer_combo_meta.py`) | Chạy trên Shard 3 — **0 champ mới** | `scores_history.parquet` có **0 cột `score_m2_*`** → không có tín hiệu nền; đồng thời dính `BUG-CB2-01` | **KHÔNG CÓ** | `BUG-CB2-01` + thiếu hoàn toàn `score_m2_match2` | **BLOCKED (CHỜ `m2_match2` + FIX P0)** |
| **`m3_combo2`** | `ComboMetaTrainer` (`trainer_combo_meta.py`) | Chạy trên Shard 4 — **0 champ mới** | Fold 1 & Fold 3 đều **dương (`+100đ`, `WR=11.11%`)** nhưng bị giết bởi `val_auc=0.068 < 0.51`; `cb2_dataset_m3` chỉ có `182d` | **KHÔNG CÓ** (`win_100` Kelly=0 Phantom, quarantined) | `BUG-CB2-01` (giết oan model dương!), thiếu lịch sử score `>561d` | **FIX P0 (GATE) + BACKFILL SCORES** |
| **`m8_consensus`** | `M8ConsensusTrainer` (`trainer_m8_consensus.py`) | Bị crash `TypeError` trước hotfix (đã fix graceful exit 0) | Không có file `models_champion/m8_consensus.pkl`/`.joblib`; thiếu đồng bộ tín hiệu 3 nhánh M1/M2/M3 | **KHÔNG CÓ** | `BUG-M8-01` — phụ thuộc upstream M1/M2/M3 OOS matrix | **BLOCKED BY UPSTREAM** |
| **`a_allocator`** | `AllocatorTrainer` (`trainer_a_allocator.py`) | Không có artifact `a_allocator_v2_policy.json` | Cloud Payload Guard cấm `*.jsonl` → trên Kaggle luôn fallback sang Tier-2 DB synthetic frequency heuristic (`L120`) | Chạy rule-based / DB sanitized (`NO_TRADE` fallback) | `BUG-AALL-01` — không bao giờ học từ real OOS audit trên Cloud | **FIX P1 (DÙNG PARQUET SUMMARY <5MB)** |
| **`match3 / top3 / center_* / combo3`** | `trainer_match3.py`, `trainer_top3.py`, `trainer_center_*.py`, `trainer_combo3.py` | Không nằm trong `cloud_train.selected_models` (chỉ nằm trong `models` tổng) | Chưa có champion hoạt động trong `models_champion/` | **KHÔNG CÓ** | Chưa kích hoạt Cloud Train; cần tránh đưa vào khi lõi `match2/top2/combo2` chưa ổn định | **DEFER (PHASE D)** |

### 3.2 Chi Tiết `/ml-audit` Cho Toàn Bộ 17 Champion Trong `models_champion/`

| # | Model Prefix (`models_champion/`) | Stream | Quarantine? | Audit Status | PCA (`Has/Exp`) | Sandbox 90d (`Trades / WR / PnL`) | Thuần OOS `>=2026-09-07` | Chẩn đoán Pháp y |
| :-: | :--- | :--- | :---: | :---: | :---: | :--- | :--- | :--- |
| 1 | `MB_m1_match2_win_572_0205_m1_match2` | `m1_match2` | **NO (LIVE)** | `PASS` | `False / True` | `82t / 36.59% / +2,570,000đ` | **`67t / +1,895,000đ`** | **Đạt điều kiện giữ LIVE tạm thời**, nhưng cần ghi nhận chạy zero-fill PCA & `recorded=None` |
| 2 | `MB_m3_match2_win_207_0421_m3_match2` | `m3_match2` | **NO (LIVE)** | `PASS` | `False / True` | `84t / 33.33% / +1,540,000đ` | **`69t / +1,265,000đ`** | **Đạt điều kiện giữ LIVE tạm thời**, cần ghi nhận zero-fill PCA & `recorded=None` |
| 3 | `MB_m3_match2_win_215_0120_m3_match2` | `m3_match2` | **NO (LIVE)** | `PASS` | `False / True` | `81t / 33.33% / +1,485,000đ` | **`68t / +580,000đ`** | **CẢNH BÁO:** `60.9%` PnL (`+905k`) đến từ 13 lệnh chồng lấn In-Sample `<Sep-07`! Đứng sau `win_207_0421` |
| 4 | `MB_m1_match2_win_42_0097_m1_match2` | `m1_match2` | YES | `FAIL` | `False / True` | `82t / 28.05% / âm` | — | Đúng quarantine (WR 28.05% dưới hòa vốn binary 28.75%) |
| 5 | `MB_m1_match2_win_164_0064_m1_match2` | `m1_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 6 | `MB_m1_match2_win_1917_0538_m1_match2` | `m1_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 7 | `MB_m1_match2_win_588_0673_m1_match2` | `m1_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 8 | `MB_m1_match2_win_86_0051_m1_match2` | `m1_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 9 | `MB_m2_match2_win_15_0129_m2_match2` | `m2_match2` | YES | `FAIL` | `False / True` | `414t / 26.09% / âm` | — | Đúng quarantine (hiện đang ở `SHADOW` trong `PF_MB_x7`) |
| 10 | `MB_m3_match2_win_113_0341_m3_match2` | `m3_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 11 | `MB_m3_match2_win_220_0273_m3_match2` | `m3_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 12 | `MB_m3_match2_win_337_0474_m3_match2` | `m3_match2` | YES | `FAIL` | `False / True` | Legacy FAIL | — | Đúng quarantine |
| 13 | `MB_match2_win_320_114786_match2` | `match2` (legacy) | YES | `PASS` (old) | `False / True` | `90t / 36.67%` (snapshot cũ) | Thua trên 60d mới | Đã quarantine đúng ngày `2026-11-21` |
| 14 | `MB_match2_win_793_114737_match2` | `match2` (legacy) | YES | `PASS` (old) | `False / True` | `450t / 36.89%` (snapshot cũ) | Thua trên 60d mới | Đã quarantine đúng ngày `2026-11-21` |
| 15 | `MB_m1_combo2_win_1500` | `m1_combo2` | YES | `PASS` (old) | `False / False` | Kelly=0 Phantom | `-4.2M` | Đúng quarantine |
| 16 | `MB_m3_combo2_win_100` | `m3_combo2` | YES | `PASS` (old) | `False / False` | Kelly=0 Phantom | — | Đúng quarantine |
| 17 | `MB_m4_top2_win_0_3cd1899` | `m4_top2` | YES | `PASS` (old) | `False / False` | `ROE = -42.18%` | — | Đúng quarantine + Disabled |

---

## 4. Consolidated Bug / Break / Gap Registry (Danh mục Lỗi Chuẩn hóa)

| ID | Mức độ | File & Dòng | Mô tả Lỗi / Gap | Tác động |
| :--- | :---: | :--- | :--- | :--- |
| **`BUG-WFO-01`** | **P0** | [base_stream_trainer.py](../../../src/strategy/trainers/base_stream_trainer.py#L2418-L2468) | Outer Gate Tier 1 & Tier 2 Vault đếm `match2` nhị phân (`+1`) thay vì cộng `raw_targets_v[i]` multi-hit như Inner CV (`L1055`) | Phạt oan `-13.9% EV`, giết **41 trial dương** qua đêm |
| **`BUG-CB2-01`** | **P0** | [trainer_combo_meta.py](../../../src/strategy/trainers/trainer_combo_meta.py#L128-L168) | Dùng PR-AUC (`~0.06`) so với ngưỡng ROC-AUC (`> 0.51`) | Giết **100%** model `combo2` (kể cả Fold dương `+100đ`) |
| **`BUG-SHARD-01`** | **P0** | `E:\GrowMindset\Cloud GPU Hub\hub\api.py:L248-251` | Fallback `sub_models if sub_models else models_list` đổ toàn bộ 11 model vào Shard 5 | Chạy trùng lặp, tụt budget từ `172m` → `29m`/model |
| **`BUG-M4-01`** | **P0** | [trainer_top2_sniper.py](../../../src/strategy/trainers/trainer_top2_sniper.py), [feature_engineer.py](../../../src/strategy/feature_engineer.py#L1667) | Ma trận 10Y 3-digit `3.76M×107` ăn `13.5–18GB` RAM → Kaggle OOM; `optuna_wfo_m4_top2.db` tràn số `3.52e14` | Crash toàn bộ Shard chứa `m4_top2` |
| **`BUG-HIER-01`** | **P1** | [hierarchical_trainer.py](../../../src/strategy/trainers/hierarchical_trainer.py#L285-L314) | Trả sai metric (Macro thay vì Micro PR-AUC); `max_depth=6` + `feature_weights x10/x15` gây overfit cực nặng | Overfit `1.7x–12.5x`, `0` trial dương ở Folds 3–5 |
| **`BUG-SETTLE-01`** | **P1** | [reality_gap_evaluator.py](../../../src/strategy/reality_gap_evaluator.py#L656-L745) | Ép `set(draw["numbers"])` (`ONCE_PER_DAY`) cho `match2` trong khi Inner CV dùng multi-hit | Lệch 3 chiều giữa Inner CV vs Outer Gate vs Sandbox Audit |
| **`BUG-AUDIT-01`** | **P1** | [audit_champion_gene.py](../../../src/scripts/audit_champion_gene.py), [reality_gap_evaluator.py](../../../src/strategy/reality_gap_evaluator.py#L1281-L1295) | 3 champion LIVE thiếu `_pca_encoder.pkl` (chạy zero-fill), trùng 15 ngày In-Sample (`2026-08-23..09-06`), `recorded=None` | Phóng đại `+60.9%` PnL của `win_215_0120`; không có đối chiếu 8-metric |
| **`BUG-AALL-01`** | **P1** | [trainer_a_allocator.py](../../../src/strategy/trainers/trainer_a_allocator.py#L52-L120) | Payload Guard chặn `*.jsonl` → Kaggle luôn fallback về Tier-2 DB giả lập; thiếu `a_allocator_v2_policy.json` | `A_Allocator` không học được từ OOS thực tế trên Cloud |
| **`BUG-PF-01`** | **P1** | `models_champion/PF_MB_pa3_portfolio.json`, `PF_MB_x2_portfolio.json` | Khóa cứng 3 `combo2` champion bị quarantine/fail ở `required_mode: LIVE` | Rủi ro lỗi thực thi hoặc chặn lệnh ở portfolio `pa3`/`x2` |
| **`BUG-CFG-01`** | **P1** | `autotrain_config.json` vs `config/trade_champions.json` | `autotrain_config.json` vẫn dispatch `m4_top2` dù đã disable | Phí 1 GPU shard mỗi đêm |
| **`BUG-SVC-01`** | **P1** | Running `uvicorn` (PID `523788`) | Chưa restart sau khi vá `hub_client.py` & `cloud_dispatch.py` | API backend chưa chạy code vá mới |
| **`BUG-DSR-01`** | **P2** | [base_stream_trainer.py](../../../src/strategy/trainers/base_stream_trainer.py#L2571) | Mặc định `n_trials_search = 1000` dù fold chỉ chạy `27–68` trial | Phạt DSR nặng giả tạo |
| **`BUG-FEAT-01`** | **P2** | [feature_engineer.py](../../../src/strategy/feature_engineer.py#L451-L466), `cache/regime_stats_12d_MB.parquet` | `33/253` feature chết suốt 10Y (30 cột `m2_*_sinh/khac`, `is_in_news`, `regime_dim_11`) + `9/16` `regime_dim` chết 60 ngày gần đây | Nhiễu chiều dữ liệu, giảm chất lượng PCA & cây XGBoost |
| **`BUG-NB-01`** | **P2** | [cloud_train_pipeline.ipynb](../../../cloud_train_pipeline.ipynb) Cell 1 | Chạy `pip install fastparquet` bị lỗi mạng retry 5 lần | Lãng phí ~3 phút/shard (~15 phút GPU/đợt) |

---

## 5. Prioritized Remediation Roadmap (Lộ Trình Xử Lý Đề Xuất)

### Phase A — P0 Blockers (Bắt buộc sửa trước đợt Cloud Train tiếp theo)
1. **Đồng bộ Multi-Hit Settlement (`BUG-WFO-01` + `BUG-SETTLE-01`):**
   - Thống nhất 1 chuẩn duy nhất giữa `base_stream_trainer.py` (Inner CV, Outer Gate Tier 1 `L2418`, Tier 2 Vault `L2467`) và `reality_gap_evaluator.py` (`L656, L740`): với `match2` đếm đúng số lần xuất hiện (multi-hit `raw_target` / `Counter`), trong khi `combo2` & `top2` giữ đúng `ONCE_PER_DAY`.
2. **Sửa Cổng `ComboMetaTrainer` (`BUG-CB2-01`):**
   - Đổi `L168` trong `trainer_combo_meta.py` thành kiểm định PR-AUC vượt baseline (ví dụ `val_pr_auc > baseline_rate * 1.05`) HOẶC tính thêm `roc_auc_score` riêng cho ngưỡng `> 0.51`.
   - Backfill `scores_history.parquet` đủ `>= 600` ngày cho `m1_match2`, `m2_match2`, `m3_match2` (hoặc sinh từ OOS predictions) để mở khóa `m1/m2/m3_combo2`.
3. **Sửa Sharding CGH & Config (`BUG-SHARD-01` + `BUG-CFG-01` + `BUG-NB-01` + `BUG-SVC-01`):**
   - Vá `E:\GrowMindset\Cloud GPU Hub\hub\api.py:L248-251` dùng balanced round-robin sharding, bỏ fallback đổ toàn bộ 11 model vào shard rỗng.
   - Bỏ `m4_top2` khỏi `autotrain_config.json` (`cloud_train.selected_models`) cho tới khi tối ưu xong RAM 3-digit; xóa/backup `models/optuna_wfo_m4_top2.db` bị tràn số.
   - Gỡ `pip install fastparquet` khỏi Cell 1 `cloud_train_pipeline.ipynb` và đồng bộ lại template CGH.
   - Restart `uvicorn` (`:8888`) và CGH (`:8090`).

### Phase B — P1 Live Safety, Audit Integrity & Cloud Allocator
4. **Siết chặt Audit & Portfolio (`BUG-AUDIT-01` + `BUG-PF-01`):**
   - Cập nhật `audit_champion_gene.py` tự động cắt `window_start = max(window_start, model_train_end_date + 1d)` để chấm dứt hoàn toàn In-Sample overlap 15 ngày.
   - Đánh giá lại vai trò `win_215_0120` (vì 60.9% PnL 90d đến từ 13 lệnh overlap); ưu tiên `win_572_0205` (`m1_match2`) và `win_207_0421` (`m3_match2`).
   - Cập nhật `PF_MB_pa3_portfolio.json` và `PF_MB_x2_portfolio.json` chuyển sang `resolve_from_registry: True` hoặc `SHADOW` cho tới khi có champion `combo2` mới đạt chuẩn.
5. **Mở khóa `A_Allocator` trên Cloud (`BUG-AALL-01`):**
   - Xuất file tổng hợp OOS nhẹ dạng Parquet (`cache/oos_audit_summary.parquet`, `< 5 MB`, nằm trong diện được phép đóng gói) thay vì phụ thuộc vào `models_champion/*_oos_audit.jsonl` (vốn bị Payload Guard chặn vì nặng 100–315 MB).

### Phase C — P1/P2 Alpha Quality, Regularization & Feature Hygiene
6. **Chống Overfit cho `HierarchicalStreamTrainer` (`BUG-HIER-01` + `BUG-DSR-01`):**
   - Sửa `train()` trả về đúng Micro PR-AUC.
   - Siết chặt regularization cho XGBoost (`max_depth` ∈ `[2, 3]`, tăng `min_child_weight`, `reg_lambda`, giảm hoặc bỏ `feature_weights x10/x15`) để thu hẹp khoảng cách Train/Val PR-AUC (nhất là nhánh `top2`).
   - Dùng đúng số trial thực tế đã chạy (`len(study.trials)`) khi tính DSR tại `base_stream_trainer.py:L2571`.
7. **Làm sạch 42 Feature Chết & Regime Vector (`BUG-FEAT-01`):**
   - Sửa parser `m2_*_sinh_count`/`_khac_count` trong `feature_engineer.py:L451-466` (hoặc loại bỏ cột chết), kiểm tra lại pipeline sinh `cache/regime_stats_12d_MB.parquet` để phục hồi `regime_dim_4..12`, và đảm bảo guard thời gian cho MN/MT bleed-over khi inference chạy trước 17:30.
8. **Tối ưu RAM cho `m4_top2` (`BUG-M4-01`):**
   - Ép `float32`, dùng cửa sổ 3–5 năm (`~1.5M` dòng) hoặc streaming chunking/downsampling lớp âm khi build ma trận 3-digit trước khi bật lại `m4_top2` trên Cloud.
