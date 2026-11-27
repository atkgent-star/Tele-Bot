# Forensic Analysis — R1-CT 4h Cloud Train Results & Root-Cause Remediation Plan

## Metadata
- **Mục tiêu cốt lõi (Core Objective):** Phân tích nguyên nhân gốc rễ kết quả phiên huấn luyện Cloud Train `R1-CT` (`master_20261121_074509_xgboost_optuna_wfo_v1`, 4 giờ, `m1_match2` & `m3_match2`), hai sự cố vận hành (`ARTIFACT_RETRY` collision và cron `18:44` cách ly nhầm champion), và thiết kế phương án xử lý triệt để trước đợt huấn luyện tiếp theo.
- **Ngày phân tích:** `2026-11-21T19:40:00+07:00`
- **Phạm vi (Scope):** `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/trainers/hierarchical_trainer.py`, `src/mlops/hub_client.py`, `src/mlops/post_promote_hook.py`, `src/pipeline/daily_champion_auditor.py`, `src/scripts/audit_champion_gene.py`, `cloud_train_pipeline.ipynb`
- **Tài liệu liên kết (Internal References):**
  - Master Plan: [ml-forensic-remediation-v2-plan.md](../../stories/ml-forensic-remediation-v2-plan.md)
  - Task Tracker: [ml-forensic-remediation-v2-tasks.md](../../plans/ml-forensic-remediation-v2-tasks.md)
  - QA Pro R1 Report: [qa-pro-report-20261121-forensic-remediation-v2.md](../../qa/qa-pro-report-20261121-forensic-remediation-v2.md)

---

## 1. Tóm tắt kết quả thực chứng của `R1-CT` (4 giờ trên Kaggle)

| Shard | Model | Thời lượng | Tổng Optuna Trials (5 Folds) | Trials có `obj > 0` | Kết quả cuối | Đánh giá DoD (Mục 1.3.4) |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| `8dd9_shard1` (`AK8989`) | `m1_match2` | `197.5m` | `706` (`257/159/124/92/74`) | `47` (`25` F1, `22` F2, `0` F3–F5) | 1 ứng viên `MB_m1_match2_win_3161_45200f0142fc.pkl` (`max_depth=6`, `cpcv_10y=+3,161.8k`, **`vault_6m=-1,543.2k`**, `audited=-148,734 VND`, `status=FAIL`) | **KHÔNG ĐẠT** (Vault âm, Audit OOS âm, MaxDD `2.48M`, streak `24`) |
| `83d2_shard2` (`totnha`) | `m3_match2` | `194.6m` | `668` (`269/151/100/80/68`) | `0 / 668` | **`NO_CANDIDATE`** (tất cả gene bị loại ở Outer Gate) | **KHÔNG CÓ CANDIDATE** |

---

## 2. Phân tích 7 nguyên nhân gốc rễ (Root-Cause Analysis — Technical EN / Business VI)

### Nhóm A — 3 Lỗi cốt lõi ở tầng Huấn luyện ML (ML / Training Root Causes)

#### RC-ML-1: Lệch kiến trúc giữa Optuna Inner CV và Outer Gate / Final Retrain
- **Bằng chứng mã nguồn:**
  - `BaseStreamTrainer._inner_cv()` (`src/strategy/trainers/base_stream_trainer.py:1001-1041`) tối ưu siêu tham số trên **1 mô hình `XGBClassifier` phẳng**.
  - Khi đánh giá Outer Gate (`L2297`) và Final Retrain (`L2775`), `Match2Trainer` gọi `HierarchicalStreamTrainer.train()` (`src/strategy/trainers/hierarchical_trainer.py:214-314`) gồm **3 mô hình ghép tầng** (`macro_model` chia nhóm `00..49` vs `50..99` theo ngày + 2 `micro_models` trộn logit `0.35 * macro + 0.65 * micro`).
- **Tác động:**
  - `macro_model` gán nhãn theo ngày (mỗi ngày 50 số cùng nhãn) nên với `max_depth = 6` dễ dàng học thuộc từng ngày (`Train PR-AUC = 0.7483..0.9997` → `Val PR-AUC = 0.5221..0.5613`).
  - Trong `MB_m1_match2_win_3161_45200f0142fc_xai_importance.json`, **20/20 feature gain cao nhất** đều là biến cấp ngày (`regime_dim_*`, `mn_*`, `mt_*`, `bazi_*`), không có bất kỳ biến cấp số nào (`gan`, `freq_30`, `head`, `tail`, `trending_score`).
  - Hai `micro_models` đều có `Val PR-AUC = 0.2367..0.2469` (xấp xỉ base rate ngẫu nhiên `~0.24`).

#### RC-ML-2: Lỗi toán học hàm `fitness`/`current_streak` gây Reward Hacking & `max_depth ∈ [2, 6]` gây Overfit
- **Bằng chứng Optuna DB (`optuna_wfo_m1_match2.db` & `optuna_wfo_m3_match2.db`) & mã nguồn `base_stream_trainer.py:1179-1222`:**
  - **Bẫy `max_depth = 5..6` ở `m1_match2`:** Tại Fold 1 (`257` trials), `max_depth = 5..6` chiếm **`236/257` trials (`91.8%`)** trong khi `max_depth = 2` chỉ được thử **`4` lần** và `max_depth = 3` chỉ **`6` lần**. Tại Fold 2 (`159` trials), `max_depth = 6` chiếm **`118/159` (`74.2%`)**. Toàn bộ `47` trial dương ở Fold 1–2 đều rơi vào `max_depth = 5..6` do khớp nhiễu trong Inner CV, nhưng sang Fold 3–5 có **`0/290`** trial dương và Vault lỗ `-1,543k`. Ngược lại, cả 2 champion đang có lãi thật (`572_0205`, `207_0421`) đều tự hội tụ ở **`max_depth = 2.0`**.
  - **Gốc rễ Reward Hacking 97 số/ngày ở `m3_match2` (KHÔNG phải vì mở tự do `thr_pct`, mà do 2 bug toán học trong `_evaluate_gene_on_daily_results()`):**
    1. **`current_streak = 0 if day_hits > 0 else current_streak + 1` (`L1179`):** Phân bổ 97/100 số/ngày (`thr_pct = 3`) có ~26 lần hit/ngày dù lỗ nặng `-755k/ngày`, nhưng vẫn reset `current_streak = 0` mỗi ngày nên bất tử trước `max_l_streak_limit`. Ngược lại, trial chọn lọc **có lãi thật** (`kelly_pnl = +20.98`, `net_pnl = +175k`, `WR = 28.85%`) dính án phạt phá sản `-10,000 × (1 − survival_ratio)` trên 1/3 inner fold nên `fitness` tụt xuống **`-221.00`** — thua cả gene 97 số lỗ `-89,948k` (`fitness = -90.22`)!
    2. **Thang đo `fold_pnl` tuyến tính theo `kelly_fraction` (`L1222`):** Khi EV âm, Optuna tối đa hóa `fitness` bằng cách hạ `kelly_fraction → 0.001` để bóp khoản lỗ tuyệt đối từ `-4,000` xuống `-80`.
  - **Nguyên tắc đã chốt (Addendum v2.2):** **ZERO hardcode số lượng vị thế chọn (`thr_pct`)** — sửa đúng định nghĩa ngày thua (`day_net_pnl <= 0`) và chuẩn hóa `fitness` bất biến với `kelly_fraction` để champion tự do 100% chọn số lượng vị thế tối ưu theo hiệu quả trade thực tế.

#### RC-ML-3: Lỗ hổng Tier-2 Vault Gate, DSR `n_trials` sai, Split-Brain `vault_cutoff` và bỏ qua `--loops`
- **Tier-2 Vault quá lỏng (`base_stream_trainer.py:2649-2653`):** Điều kiện Soft-Gate `-1.5 * sigma` & nới streak `× 1.5` đã thả `win_3161` với **`pnl_vault = -1,543.18k`** vượt qua Two-Tier Gate (vi phạm DoD Mục 1.3.4: Vault 120 ngày không âm).
- **DSR phồng ảo (`base_stream_trainer.py:2598`):** `n_trials_search` fallback về `_MAX_OPTUNA_TRIALS = 50` vì `cand` không lưu `"n_trials"` dù đã chạy `706` trials → `dsr = 1.000` ảo.
- **Split-Brain `vault_cutoff` (`base_stream_trainer.py:1773` vs `L2719`):** WFO dùng mốc động `2026-07-24` (`now - 120d`), nhưng Final Retrain đọc `src/data/partition_manifest.json` đóng băng từ `2026-08-15` (`vault_start = 2026-04-18`), cắt cụt 3 tháng dữ liệu mới nhất trước Vault.
- **Bỏ qua `--loops` (`base_stream_trainer.py:2188-2189`):** Khi có `--budget`, `trials_to_run` bị ép cứng thành `1000` thay vì tôn trọng `--loops 80`.

---

### Nhóm B — 4 Lỗi vận hành MLOps / Pipeline (MLOps Root Causes)

#### RC-OPS-1: `post_promote_hook` chạy ngay bên trong Kaggle container
- `BaseStreamTrainer.run_infinite_loop()` bật mặc định `enable_post_promote=True` (`L2810`), khiến Kaggle container tự chạy `daily_champion_auditor.py --daily --since-hours 2` làm thay đổi file `*_audit.json` của 3 champion cũ nằm trong `/kaggle/working/models_champion/`.

#### RC-OPS-2: `hub_client.py` thu thập lại champion cũ gây `Candidate staging collision` & vòng lặp `ARTIFACT_RETRY`
- `hub_client.py:793-796` gọi `collect_candidate_prefixes(artifact_extract_dir)` quét toàn bộ thư mục giải nén từ Kaggle (bao gồm `models_champion/` cũ đã bị Shard 1 sửa `_audit.json`). Khi Shard 1 và Shard 2 cùng về local, `models_staging/` đụng 2 bản `MB_m1_match2_win_572_0205_m1_match2_audit.json` khác SHA-256 → `_copy_candidate_staging_file` ném `Candidate staging collision` → kẹt `ARTIFACT_PENDING` và tải lặp lại file ~95 MB (5 lần ở Shard 2, 3 lần ở Shard 1), bất chấp Shard 2 đã ghi `status = NO_CANDIDATE`.

#### RC-OPS-3: Cron hậu quay `18:44` (`daily_champion_auditor.py`) phá hỏng `_audit.json` v2 & cách ly oan champion đang lãi
- `daily_champion_auditor.py:71-74` gọi nhánh legacy `audit_champion_gene --model <name> --save`, so sánh nhầm lab CV `recorded = 572,060đ` (`90` lệnh) với Pure OOS `audited = 2,980,000đ` (`68` lệnh, `diff_n = 24.4% <= 35%` nên không vào nhánh `window_size_mismatch`) → phán `PnL Diff 80.8% > 50% (FAIL)`, ghi đè file `_audit.json` v2 (814 dòng) thành bản legacy 51 dòng thiếu `bundle_hash`/`strict_oos_start`, rồi tự động đẩy `572_0205` và `215_0120` vào `quarantined` (`daily_audit_fail`).

#### RC-OPS-4: `report_mlops_v2_top10.py` chạy hậu kỳ ghi đè `cache/holdout_results.json` lệch khỏi `_audit.json` v2
- Lúc `18:44:02`, job tạo lại `holdout_results.json` bằng công thức cũ (`2,415,000 / 735,000 / -175,000`) làm mất đồng bộ AMD-04 (`audit > holdout`).

---

## 3. Phương án khắc phục triệt để (2 Giai đoạn)

### Giai đoạn 1 — Khắc phục khẩn cấp & Khóa cứng Pipeline MLOps (P0 — làm ngay)
1. **Chốt sạch trạng thái `R1-CT` & thu hồi tài nguyên đĩa:**
   - Từ chối `MB_m1_match2_win_3161_45200f0142fc` (Vault âm, OOS âm); dọn các file candidate lỗi + bản sao champion cũ trong `models_staging/`; dọn các bản `artifact_*.zip` / `unpacked_*` trùng lặp trong `models/cloud_artifacts/job_20261121_*` (chỉ giữ log/DB tham khảo nếu cần); đánh dấu `8dd9_shard1` & `83d2_shard2` đã xử lý terminal (`NO_CANDIDATE`) trong `cloud_job_state.json` để dứt điểm vòng lặp `ARTIFACT_RETRY`.
2. **Vá vĩnh viễn `hub_client.py` + `cloud_train_pipeline.ipynb` + `base_stream_trainer.py`:**
   - Trong `cloud_train_pipeline.ipynb` (Cell 3/4): đặt `os.environ["DISABLE_POST_PROMOTE_HOOK"] = "1"` (hoặc truyền `--no-post-promote` vào trainer) để Kaggle **KHÔNG BAO GIỜ** chạy `daily_champion_auditor` đè lên champion cũ; cập nhật `schema_version` trong marker thành `SCHEMA_VERSION` động (`v2.6_causal`).
   - Trong `src/mlops/hub_client.py:791-805`: khi `latest_champion_marker.json` có `status == "NO_CANDIDATE"` và `job_staging_dir` không có candidate harvested mới → trả ngay `NO_CANDIDATE` (0 copy, 0 collision); khi có `champion_files` mới → **CHỈ thu thập prefix nằm trong `latest_champion_marker.json["champion_files"]` hoặc `job_staging_dir`**, loại bỏ hoàn toàn các champion input cũ trong `artifact_extract_dir/models_champion/`.
3. **Khôi phục 3 champion hiện tại & vá triệt để `daily_champion_auditor.py` + `report_mlops_v2_top10.py`:**
   - Gỡ 2 mục `daily_audit_fail` lúc `18:45/18:46` của `572_0205` và `215_0120` trong `config/trade_champions.json`.
   - Sửa `src/pipeline/daily_champion_auditor.py` để dùng đúng luồng audit v2 (`RealityGapEvaluator` / `audit_champion_gene --all-active` theo `MULTI_HIT_PER_NUMBER`, `strict_oos_start > cutoff`), **không bao giờ** ghi đè schema v2 bằng bản legacy 51 dòng và **không bao giờ** auto-quarantine model thuộc `shadow_models` hoặc model có Pure OOS dương vì khác cửa sổ với lab CV.
   - Đồng bộ lại `report_mlops_v2_top10.py` ưu tiên đọc `sandbox_simulated` từ `_audit.json` v2 (AMD-04) để cron `18:44` không còn làm lệch `cache/holdout_results.json`.
   - Chạy lại `audit_champion_gene --all-active` và `post_train_audit --all-active` xác nhận `9/9 PASS` trên dữ liệu đến `2026-11-21`.

### Giai đoạn 2 — Vá triệt để tầng ML / Training (`R1-ML-01..04` / `F2-02*`) trước khi chạy Cloud Train đợt mới (P0/P1)
> **Kế hoạch triển khai code-ready đã đồng bộ:** [r1-ct-remediation-plan.md](../../stories/r1-ct-remediation-plan.md) (Master Plan Section 1.4 Addendum v2.2).

1. **Sửa toán học hàm `fitness` & `current_streak` — ZERO hardcode số lượng vị thế chọn (`R1-ML-01`):**
   - Giữ nguyên không gian `thr_pct ∈ [0, 99]` hoàn toàn tự do cho ML tự quyết định số lượng vị thế chọn.
   - Đổi định nghĩa chuỗi thua sang `day_net_pnl <= 0` (chấm dứt lỗ hổng chọn 97 số bất tử streak) và chuẩn hóa hàm `fitness` theo `total_roi` + `t_stat_roi` + Kelly risk-adjusted return bất biến với `kelly_fraction → 0.001`.
2. **Phương án 2 (Người dùng đã chốt) — Đồng bộ Hierarchical trong cả Inner CV & hoàn tất `F2-02*` (`R1-ML-02`):**
   - Giữ `HierarchicalStreamTrainer` (Macro + 2 Micro + monotonic log-odds) cho `match2`, đồng bộ `_inner_cv()` chạy đúng `HierarchicalWrapper` qua hook `_fit_and_predict_inner_fold()` khớp 100% Outer Gate & Final Retrain, trả `val_micro_pr_auc`.
   - Bỏ chia nhóm dummy `num % 3` trên `top2` (chuyển single-stage classifier, KHÔNG hardcode `thr_pct`).
   - Siết regularization cây chống học vẹt ngày: `max_depth ∈ [2, 3]` và `min_child_weight ∈ [10, 50]` (tương thích với `max_depth = 2` của 2 champion đang lãi `572_0205`, `207_0421` và bù tốc độ cho Hierarchical Inner CV).
   - Sửa 3 dead governance hooks (`self.feature_cols`, `self.target_col`, MAP-Elites `val_preds_map` lookup).
3. **Khóa cứng Tier-2 Vault Hard-Gate, DSR trung thực, `--loops` & Single-Source `vault_cutoff` (`R1-ML-03`, `R1-ML-04`):**
   - Sửa `base_stream_trainer.py:2649`: **bắt buộc `pnl_vault >= 0.0`** (xóa bỏ nhánh Soft-Gate `-1.5 * sigma` và nới streak `× 1.5`), áp chuẩn `VAULT_STRICTNESS_FACTOR = 0.80` đúng DoD Mục 1.3.4 & Sprint 48.
   - Sửa `n_trials_search` tại `base_stream_trainer.py:2598` dùng **tổng số trials hoàn tất thực tế trên toàn bộ các study** (`sum(completed_trials)`) thay vì fallback `50`.
   - Tôn trọng `--loops` khi chạy kèm `--budget` (không ép cứng `1000`).
   - Dùng 1 nguồn `vault_cutoff` động duy nhất giữa `forward WFO` và `Final Retrain`, đồng thời xoay `src/data/partition_manifest.json` về ngày quay hiện tại.
4. **Chạy smoke train local 1 vòng + `/qa-pro` đối chiếu Contract `AC-FOR-001..039` → Cloud Train đợt 2 → `post_train_audit --job latest` (`9/9`) → Shadow 14 ngày.**
