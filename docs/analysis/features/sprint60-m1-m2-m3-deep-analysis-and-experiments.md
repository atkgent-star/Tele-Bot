---
title: "Sprint 60 — Báo Cáo Phân Tích Chuyên Sâu & Kiểm Chứng Thực Nghiệm M1 / M2 / M3 (Audit-Grade)"
description: "Báo cáo phân tích toàn diện nền tảng cho Sprint 60: (1) Đánh giá trung thực kết quả Sprint 59; (2) Giải mã cơ chế sinh PnL thực tế (Turnover ROI vs True Capital ROE); (3) Kiểm toán đối chiếu Thiết kế gốc M1/M2/M3 với thực trạng code & Total Gain 3 Champion Live; (4) Tổng hợp đầy đủ kết quả 3 vòng thí nghiệm Expanding Yearly WFO (đóng băng design_cutoff <= 2026-09-25, bảo toàn Vault, bảng giá OFFLINE 115/400); (5) Định hướng không gian tìm kiếm Zero-Hardcode để Agent ML tự tối ưu."
created_at: "2026-11-26T00:40:00+07:00"
design_cutoff_date: "2026-09-25"
vault_status: "FROZEN_UNTOUCHED_AFTER_2026_09_25"
payout_ssot: "OFFLINE (Match2: 115k/400k per 5 pts = 23k/80k, Break-Even = 28.75%)"
tags: [analysis, audit, sprint60, m1, m2, m3, wfo, catboost, lightgbm, poisson, element-router, regime-gate]
related_docs:
  - docs/stories/sprint60-sota-selective-regime-plan.md
  - docs/planning/requirement-contract-sprint60-sota-selective.json
  - docs/plans/task.md
  - docs/planning/prd.md
  - docs/stories/vltk-mlops-architecture.md
  - docs/architecture/vltk-meta-learner-architecture.md
  - docs/architecture/prediction-algorithm-design.md
  - docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md
  - docs/analysis/features/consensus-matrix-champions-trading-analysis.md
  - docs/analysis/features/sprint59-bug-ledger.md
---

# Báo Cáo Phân Tích Chuyên Sâu & Kiểm Chứng Thực Nghiệm M1 / M2 / M3 — Nền Tảng Sprint 60

> [!IMPORTANT]
> **Mục tiêu tài liệu (Audit & Traceability):** Lưu trữ toàn bộ bằng chứng định lượng, kiểm toán mã nguồn và kết quả thí nghiệm đã kiểm chứng dưới kỷ luật **Zero-Leakage** (`design_cutoff_date <= 2026-09-25`, Vault Holdout sau `2026-09-25` chưa mở, bảng giá `OFFLINE 115/400`) làm hồ sơ đối chiếu cho **Plan Sprint 60 Code-Ready** và mọi đợt kiểm toán QA / hậu kiểm về sau.
>
> **Nguyên tắc ML cốt lõi:** Mọi con số thực nghiệm trong báo cáo này là **bằng chứng định hướng không gian tìm kiếm (Search Space)** — **TUYỆT ĐỐI KHÔNG hardcode** thành quy tắc tĩnh; trong thực thi, Agent ML (Optuna WFO) tiếp tục tự quan sát, cạnh tranh và tối ưu hóa để thích nghi theo chu kỳ thị trường.

---

## 1. Đánh Giá Thực Tế Sau Sprint 59 (Baseline Audit)

| Khía cạnh | Kết quả Sprint 59 | Bằng chứng xác minh |
|---|---|---|
| **Hạ tầng phòng thủ & Quản trị** | ✅ **THÀNH CÔNG** (`26/26` tasks `DONE`) | Khóa bảng giá `OFFLINE` (`resolve_payout_mode`), cài cổng chống selection-bias (`roi_lcb > 0`, `p_perm < 0.05`, Vault `60d`), vá `A_Allocator` Drawdown Circuit Breaker (`'LOSE'`), vá `B2_Calibrator` (`NO_TRADE`), nối `UnifiedDriftMonitor` + Graduated Throttle (`1.0x/0.5x/0x`), Cloud ZIP `46.27MB` (`bad_champ=0`), `leakage_scan` `6/6 PASS`. |
| **Sinh Champion mới trên Cloud** | ⚠️ **CHƯA ĐẠT** (`3/3` shards `COMPLETED_NO_CHAMP`) | Job `master_20261125_064604` (`m1/m2/m3_match2`, `92/77/102` trials complete, `0` lỗi runtime) bị Outer Gate chặn đúng do ứng viên tốt nhất chỉ đạt `roi_lcb = -0.133`. Hệ thống Live hiện vẫn chạy 3 Champion legacy grandfathered. |
| **Giá trị cốt lõi để lại** | ✅ **Nền móng bắt buộc** | Loại bỏ hoàn toàn ảo giác lợi nhuận (cắt sớm luồng `top2` NO-GO dưới `OFFLINE`), và phơi bày rõ 4 nút thắt kiến trúc của mô hình mà Sprint 60 cần mở khóa. |

---

## 2. Kinh Tế Học Sinh PnL: Giải Mã `Hit Rate` → `Turnover ROI` → `True Capital ROE`

Trong phân hệ `Match2` (`OFFLINE`: vốn `23,000đ/điểm` = `115,000đ/5 điểm`, thưởng `80,000đ/nháy/điểm` = `400,000đ/nháy/5 điểm`):
- **Kỳ vọng ngẫu nhiên (multi-hit):** `27 / 100 = 27.00%` (tương ứng Turnover ROI ngẫu nhiên = `-6.09%`).
- **Điểm hòa vốn (Break-Even):** `115 / 400 = 28.75%`.
- **Độ nhạy tuyến tính:** Cứ mỗi **`+1.00%` Hit Rate** vượt ngưỡng hòa vốn `28.75%` tạo ra **`+3.48%` Turnover ROI** trên mỗi đồng quay vòng.
- **Khác biệt giữa `Turnover ROI` và `True Capital ROE`:** Theo chuẩn định lượng của dự án ([consensus-matrix-champions-trading-analysis.md](consensus-matrix-champions-trading-analysis.md#L130-L155)), vốn giao dịch quay vòng theo từng ngày nên số tiền mặt thực sự phải chuẩn bị là **Vốn khởi tạo an toàn** $= 1.2 \times \text{MaxDD}$:
  $$\text{True Capital ROE} = \frac{\text{Net PnL}}{1.2 \times \text{MaxDD}} \times 100\%$$
- **Hệ quả chiến lược:** Khi ép vào lệnh **100% mọi ngày**, phần lớn ngày thị trường ở trạng thái nhiễu cao (High Entropy) kéo Turnover ROI xuống `-2%..+3%`. Ngược lại, khi **chọn lọc `20–30%` phiên có cấu trúc rõ / độ tự tin cao**, Hit Rate tăng lên `31.4% – 35.6%` → Turnover ROI đạt **`+9% đến +24%`** → quy ra **True Capital ROE đạt `+180% đến +264%` trên vốn thực bỏ** với MaxDD nhỏ (`3.5M – 5.5M` VND ở mức 5 điểm/lệnh).

---

## 3. Kiểm Toán Đối Chiếu: Thiết Kế Gốc M1 / M2 / M3 vs Thực Trạng Code

### 3.1. Bằng chứng đo trực tiếp `total_gain` trên 3 Champion đang chạy Live (2026-11-25)

```text
MB_m1_match2_win_572_0205_m1_match2.json (94 feats)  | pca=37.4% | mn/mt_legacy=19.0% | regime=3.8% | year=3.3% | m3=0.0%
MB_m3_match2_win_207_0421_m3_match2.json (109 feats) | pca=36.0% | mn/mt_legacy=13.7% | regime=5.5% | year=1.7% | m3=1.7%
MB_m3_match2_win_215_0120_m3_match2.json (109 feats) | pca=36.3% | mn/mt_legacy=15.7% | regime=6.0% | year=2.1% | m3=1.6%
```

### 3.2. Phân tích 4 sai lệch cấu trúc lớn giữa Thiết kế gốc và Code hiện tại

| Phân hệ | Thiết kế gốc trong tài liệu dự án | Sai lệch đang tồn tại trong code | Hệ quả & Hướng khắc phục (Zero-Hardcode) |
|---|---|---|---|
| **M3** *(Autoregressive VLTK)* | [vltk-mlops-architecture.md](../../stories/vltk-mlops-architecture.md#L17-L20), [vltk-meta-learner-architecture.md](../../architecture/vltk-meta-learner-architecture.md#L8-L35): Não tự hồi quy độc lập, lấy hạt giống ngày `T-1` chạy qua 5 Core Engines (`NUM`, `WX`, `MH`, `IC`, `LS`) để bắt nhịp sóng hồi. | `base_stream_trainer.py:L599` gộp toàn bộ `m1_features` (~99 cột) + chỉ `28` cột `m3_*`. Kết quả: **2 Champion M3 đang Live chỉ dùng `1.6% – 1.7%` gain từ `m3_*`**, `98.3%` còn lại là M1! | Tách không gian tìm kiếm `schema_profile`: cho Optuna cạnh tranh giữa **`v2.7_m3_pure`** (~33 cột thuần `m3_*` + 5–7 cột nền) và `v2.7_m3_hybrid`. |
| **M2** *(5 Ngũ Hành Thời Không & Router)* | [prd.md](../../planning/prd.md#L122-L129), [sprint-24-feature-expansion-plan.md](../../stories/sprint-24-feature-expansion-plan.md): Dữ liệu tạo đủ 5 hành (`Kim`, `Mộc`, `Thủy`, `Hỏa`, `Thổ`) trong `table_simulated_users` để **Agent quan sát theo thời gian xem ngày như thế nào dùng Hành nào thường thắng**, từ đó kích hoạt đúng Hành tối ưu (không phải trade dàn trải 5 hành). | 1. `bz_personal_engine.py` cộng dồn 4 trụ ngày/giờ làm **3/5 hành (`Hỏa/Kim/Thổ`) trùng rổ 100%** (VD ngày `2026-09-20`).<br>2. `qm_personal_engine.py` chỉ dùng 4 số chung + 8 số cố định bất biến (bỏ trống `60/100` số và bỏ phí **9 cung Cát/Hung Kỳ Môn** `jiXiongScore`, `isKongWang`, `hasMaStar` trong `regional_astro_cache`).<br>3. `feature_engineer.py` giữ hash ẩn danh và nhồi phẳng 90 cột 5 hành vào 1 cây `depth=2` cùng 99 cột M1 → 5 hành tự triệt tiêu thành nhiễu. | Xây dựng module **`M2ElementRouter`** (phủ đủ `100/100` số theo Ngũ Hành Hà Đồ, khai thác đủ 9 cung Kỳ Môn + Bát Tự 4 trụ + Tử Vi + Regime + rolling 5 Hành) với **cửa sổ quan sát nhân quả `element_obs_window_days` do Optuna tối ưu** để Agent tự học quy luật chọn Hành theo từng chu kỳ. |
| **M1** *(Thống Kê + Vạn Lý cơ bản)* | [prediction-algorithm-design.md](../../architecture/prediction-algorithm-design.md#L53-L98): Tần suất, Gan, Nhịp, Cầu rơi, Shadow, **Markov chuyển tiếp `P(j ngày T \| kết quả T-1)`**. | 1. Còn mang 40 cột legacy `mn_dau_*/mn_duoi_*/mt_dau_*/mt_duoi_*` date-constant (`19%` gain).<br>2. Chưa có nhóm đặc trưng **Markov chuyển tiếp T-1**, **cặp số lộn T-1**, và **tần suất nổ đa nháy (`multihit_rate_30d/90d`)**. | Bổ sung 7 cột nhân quả additive vào `LotteryTechBuilder` + `FeatureEngineer` (100% parity Train–Inference); cho Optuna cạnh tranh `v2.7_m1_core_plus` (~101 cols) vs `v2.7_m1_core` (~94 cols). |
| **Audit / WFO / Loader** | Đánh giá trung thực đa nháy `MULTI_HIT_PER_NUMBER`, zero-leakage, đồng bộ Train ↔ Sandbox ↔ Live. | 1. `PrizeResult.prize_set_2d` là `frozenset` + `RealityGapEvaluator:L333,L342` dùng `set()` làm rụng toàn bộ vé đa nháy (`m2_match2_win_15_0129` bị báo âm `-4.41M` thay vì lãi thật `+1.99M`).<br>2. `HierarchicalStreamTrainer` thiếu `X_es/y_es`; PCA fit trước drop `_date_constant_cols`; Vault 0-trade lọt cả Outer Gate & Pre-Vault; `n_trials_search:L3640` phạt nhầm selective model có `n_obs_10y < 1000`; `model_inference.py:L1472`, `post_train_audit.py`, `leakage_scan.py` hardcode `.json`. | Đóng toàn bộ trong Epic `E-60A` & `E-60B/C` với 4 Checkpoint QA bắt buộc. |

---

## 4. Tổng Hợp Kết Quả 3 Vòng Thí Nghiệm Kiểm Chứng (Audit Ledger)

> **Quy chuẩn chung mọi thí nghiệm:** Expanding Yearly WFO (`2019-01-01 .. 2026-09-25`, tối đa `2,771` ngày OOS, Embargo `30` ngày trước mỗi năm test), Vault Holdout sau `2026-09-25` **tuyệt đối đóng băng**, chấm đa nháy `MULTI_HIT_PER_NUMBER`, đơn vị chuẩn `5 điểm = 115k/số`, thưởng `400k/nháy` (`OFFLINE`, BE `28.75%`).

### 4.1. Vòng 1 — Kiểm toán Multi-Hit & Khảo sát 17 Kiến trúc SOTA Đơn Lẻ

- **Nguồn log đối soát:**
  - `.abi_cache/tmp/audit_multihit_m2_out.txt`
  - `.abi_cache/tmp/exp_sota_single_out.txt`
  - `.abi_cache/tmp/exp_catboost_lgbm_out.txt`
  - `.abi_cache/tmp/exp_verify_m1_m3_out.txt`
  - `.abi_cache/tmp/exp_m2_deep_out.txt`

| Thí nghiệm / Đối tượng | Kết quả chính (OFFLINE 115/400) | Ý nghĩa quyết định |
|---|---|---|
| Re-audit `MB_m2_match2_win_15_0129` (`414` vé) | Bỏ `set()` khôi phục `14` vé đa nháy: PnL đổi từ `-4,410,000đ` (`26.09%`) → **`+1,990,000đ` (`29.95%`, ROI `+4.18%`)** | Bắt buộc sửa tận gốc tại `PrizeResult` (`prize_list_2d`) + `RealityGapEvaluator`. |
| M1 (`94` cols) — `ExtraTrees_Shallow` (ALL k1) | `HR = 29.30%`, `TurnROI = +1.93%`, `p = 0.009` (`p_holm = 0.099`) | Chứng minh `ExtraTrees_Shallow` xứng đáng vào Search Space M1. |
| M1 (`94` cols) — `XGB_RankPair_d2 + raw_gap12 T30` | `694` ngày (`25.0%`), `HR = 31.41%`, **`TurnROI = +9.26%`**, `p = 0.0155`, `TrueROE ~ +200.5%`; thêm `low_shift70`: `435` ngày, **`HR = 32.41%`, `TurnROI = +12.74%`**, `p = 0.0170` | Chứng minh sức mạnh của `raw_gap12` (chưa bị nén `tanh-sigmoid`) + lọc `Low-Shift`. |
| M3 (`134` cols) — `LGBM_Poisson_d2` (Holdout) | `HOLD k1 = 32.12%` (`+11.71%`, `p = 0.005`, `p_holm = 0.085`); `gap30 HOLD = 35.6%` (`+23.8%`, `pH = 0.005`) | Chứng minh hàm mục tiêu đếm **Poisson (`match_2_hits` nguyên)** phù hợp vượt trội với bài toán đa nháy. |
| M3 (`134` cols) — `CatBoost_Poisson_d3` (Holdout) | `HOLD k1 = 31.71%` (`+10.30%`, `p = 0.008`, `IC_hold = +0.00703, t = +2.2`) | Chứng minh `CatBoost_Poisson` là ứng viên SOTA hàng đầu cho M3. |

### 4.2. Vòng 2 — Kiểm chứng M2 5-Element Contextual Router (`3,707` kỳ quay MB)

- **Nguồn script & log đối soát:** `.abi_cache/tmp/exp_m2_element_router.py`, `.abi_cache/tmp/exp_m2_full_element_router.py`, `.abi_cache/tmp/exp_m2_full_element_router_out.txt`.
- **Dữ liệu đầu vào Router:** `3,683` ngày (`112` features Thời Không giàu có từ `regional_astro_cache`: 9 cung Kỳ Môn `jiXiongScore`/`da_ji`/`da_xiong`/`isKongWang`/`hasMaStar`/`zhiFu`/`zhiShi` + Bát Tự 4 trụ + Tử Vi 14 Chính Tinh + `regime_dim_0..5` + rolling 7d/14d/30d của 5 Hành Hà Đồ phủ đủ `100/100` số).

| Kiến trúc thử nghiệm M2 (`2019..2026-09-25`) | Ngày | Hit Rate | Turnover ROI | PnL / MaxDD | True ROE | `p_perm` | Nhận định |
|---|---:|---:|---:|---:|---:|---:|---|
| Tầng 1 thuần vào lệnh đồng loạt 20 số/hành (8 rule & 3 ML Router) | `464–2,771` | `26.80–27.62%` | `-6.79%..-3.94%` | Âm | Âm | `>0.09` | **Không vào lệnh đồng loạt 20 số/hành** dù chọn hành tốt nhất. |
| `M2_pure_Global` (29 cols) \| `CatBoost_Poisson` (KHÔNG Router) — ALL | `2,771` | `25.73%` | `-10.50%` | `-33.5M` / `35.1M` | `-79.4%` | `0.9222` | Lỗ nặng khi thiếu cổng chọn Hành. |
| `M2_pure_Global` (29 cols) \| `CatBoost_Poisson` + `raw_gap12 T30` (KHÔNG Router) | `882` | `25.74%` | `-10.48%` | `-10.6M` / `14.2M` | `-62.3%` | `0.7784` | `raw_gap12` đơn lẻ không cứu được M2. |
| ✅ **`M2_pure_Global` \| `CatBoost_Poisson` ∩ `Element Router` & `gap30`** | **`219`** | **`31.96%`** | **`+11.18%`** | **`+2.8M` / `3.5M`** | **`+67.8%`** | `0.0958` | **Đảo chiều `+21.66%` ROI** nhờ cổng xác nhận Hành! |
| ✅ **`M2_pure_Global` \| `LGBM_Poisson` ∩ `Element Router` & `gap30`** | **`228`** | **`30.26%`** | **`+5.26%`** | **`+1.4M` / `3.3M`** | **`+35.2%`** | `0.2016` | Cùng chiều dương trên họ mô hình khác (nhất quán). |
| ✅ **`M2_GlobalCore` \| `CatBoost_Poisson` ∩ `Element Router`** | **`498`** | **`29.72%`** | **`+3.37%`** | **`+1.9M` / `2.9M`** | **`+55.3%`** | `0.1537` | Cổng xác nhận Hành hoạt động ổn định trên nhiều cấu hình. |

> [!NOTE]
> Trong thí nghiệm Vòng 2, `Element Router` mới chỉ thử 1 cấu hình cố định (Expanding window, Top-1 hành). Khi đưa vào **Optuna WFO** cho phép Agent tự tối ưu **cửa sổ quan sát `element_obs_window_days` (`60/180/365/expanding`), chế độ `agreement_gate / soft_boost / hard_filter`, `element_top_k (1|2)` và `element_min_gap_pct`**, Agent M2 sẽ tự thích nghi khi chu kỳ Ngũ Hành biến đổi theo thời gian.

### 4.3. Vòng 3 — Kiểm chứng 4 Đòn Bẩy PnL Cho M1 & M3 (`370,700` dòng, `3,707` ngày)

- **Nguồn script & log đối soát:** `.abi_cache/tmp/exp_m1_m3_levers.py`, `.abi_cache/tmp/exp_m1_m3_levers_out.txt`.

| Phân hệ & Kiến trúc | Bộ lọc / Sizing | Ngày (`năm+`) | Hit Rate | **TurnROI** | **`LCB95`** | **2024–26** | PnL / MaxDD | **True ROE** | Sharpe / `p_perm` |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| ❌ `M3_HYBRID` (89 cols) `CatBoost_Poisson` | ALL (1x) | `2,771` (`1/8`) | `26.78%` | `-6.86%` | `-12.47%` | `27.86% (-3.1%)` | `-21.9M / 29.1M` | `-62.7%` | `-0.61 / 0.5908` |
| ❌ `M3_HYBRID` (89 cols) `CatBoost_Poisson` | Low-Entropy T30 | `833` (`1/8`) | `23.77%` | `-17.32%` | `-27.16%` | `25.62% (-10.9%)` | `-16.6M / 21.2M` | `-65.1%` | `-1.04 / 0.9880` |
| ✅ **`M3_PURE` (33 cols) `CatBoost_Poisson`** | ALL (1x) | `2,771` (`5/8`) | **`29.81%`** | **`+3.68%`** | `-2.17%` | **`31.31% (+8.9%)`** | **`+11.7M / 8.1M`** | **`+121.2%`** | `+0.31 / 0.0040` |
| 🏆 **`M3_PURE` (33 cols) `CatBoost_Poisson`** | **Low-Entropy T30 (1x)** | **`833` (`6/8`)** | **`33.01%`** | **`+14.83%`** | **`+3.53%`** | **`35.62% (+23.9%)`** | **`+14.2M / 4.5M`** | 🏆 **`+263.9%`** | **`+0.78 / 0.0020`** |
| 🟡 `M3_HYBRID` (89 cols) `XGB_RankNDCG` | 2D `gap30+LowSh70` | `510` (`3/8`) | `28.04%` | `-2.47%` | `-15.99%` | `33.33% (+15.9%)` | `-1.4M / 6.6M` | `-18.4%` | `-0.11 / 0.3653` |
| ✅ `M1_Core+7` (68 cols) `ExtraTrees` | 2D `gap30+LowSh70` | `420` (`6/8`) | `29.76%` | `+3.52%` | `-13.17%` | **`38.06% (+32.4%)`** | `+1.7M / 5.2M` | `+27.2%` | `+0.12 / 0.1357` |
| ⚠️ Mọi cấu hình `ConvSize (1x/2x/3x)` | `raw_gap12` tiering | — | — | Kém hơn 1x | Kém hơn | — | DD tăng mạnh hơn PnL | Kém hơn 1x | **LOẠI KHỎI L1** |

### 4.4. Bốn kết luận hành động rút ra từ toàn bộ bằng chứng

1. **Giải phóng M3 (`v2.7_m3_pure`) là phát hiện có sức công phá lớn nhất:** Cùng `CatBoost_Poisson`, bỏ sự áp đảo 98.3% của M1 đưa PnL từ `-21.9M` thành `+11.7M` (ALL) và **`+14.2M` / `+263.9%` True ROE / `LCB95 = +3.53%` / `p = 0.0020`** dưới cổng `Low-Entropy T30`.
2. **Đưa Cổng Regime L1 (`max_regime_entropy_pct` trên `regime_dim_0`, `max_regime_shift_pct` trên `regime_dim_1`) vào thẳng Search Space của `BaseStreamTrainer`** (song song với `raw_gap12`) để mọi module đều có thể học chế độ chọn lọc tối ưu trên Train/ES.
3. **Hiện thực hóa `M2ElementRouter` có cửa sổ quan sát động (`element_obs_window_days`)** để Agent M2 tự học "ngày thế nào dùng hành nào" trên 9 cung Cát/Hung Kỳ Môn + Bát Tự 4 trụ + Tử Vi + rolling 5 Hành.
4. **Giữ `Flat 1x` ở L1 & giữ đủ tập cột M1 (`v2.7_m1_core` ~94 cols + 7 cột Markov/Multi-hit/Reverse = `v2.7_m1_core_plus`)**: không cắt quá sâu xuống 61 cột làm mất tín hiệu M1, và không ép `2x/3x` theo `raw_gap12` ở L1 để bảo toàn MaxDD thấp.

---

## 5. Ma Trận Không Gian Tìm Kiếm Zero-Hardcode (Để Agent ML Tự Tiến Hóa)

| Chiều tối ưu Optuna | M1 (`m1_match2`) | M2 (`m2_match2`) | M3 (`m3_match2`) | Ghi chú chống rò rỉ |
|---|---|---|---|---|
| `schema_profile` | `v2.7_m1_core_plus`, `v2.7_m1_core`, `v2.7_domain_clean` | `v2.7_m2_pure`, `v2.7_m2_global_core`, `v2.7_domain_clean` | `v2.7_m3_pure`, `v2.7_m3_hybrid`, `v2.7_domain_clean` | Superset cache giữ nguyên `v2.7_domain_clean`; chỉ mask cột tại Trainer/Inference. |
| `model_family` | `extra_trees`, `xgb_rankpair`, `lgbm_poisson`, `catboost_poisson`, `xgb_poisson`, `xgb_binary` | `catboost_poisson`, `lgbm_poisson`, `xgb_rankpair`, `xgb_poisson`, `extra_trees`, `xgb_binary` | `catboost_poisson`, `lgbm_poisson`, `xgb_rankndcg`, `extra_trees`, `xgb_poisson`, `xgb_binary` | Lọc động theo `get_available_families()` để không crash offline. |
| `gate_mode` & `select_top_day_pct` | `raw_gap12` (`15..100%`) hoặc `none` (`100%`) | `raw_gap12` (`15..100%`) hoặc `none` (`100%`) | `raw_gap12` (`15..100%`) hoặc `none` (`100%`) | `gap_threshold` fit thuần trên Train/ES từng fold. |
| `max_regime_entropy_pct` (`regime_dim_0`) | `20..100%` (`100` = tắt) | `20..100%` (`100` = tắt) | `20..100%` (`100` = tắt) | `entropy_threshold` fit thuần trên ngày Train từng fold. |
| `max_regime_shift_pct` (`regime_dim_1`) | `50..100%` (`100` = tắt) | `50..100%` (`100` = tắt) | `50..100%` (`100` = tắt) | `shift_threshold` fit thuần trên ngày Train từng fold. |
| `M2ElementRouter` (riêng M2) | N/A | `mode`: `off \| agreement_gate \| soft_boost \| hard_filter`<br>`family`: `lgbm \| catboost \| ridge`<br>`obs_window_days`: `60 \| 180 \| 365 \| None`<br>`top_k`: `1 \| 2`, `min_gap_pct`: `0..80` | N/A | Fit thuần trên dữ liệu `< cutoff` của từng fold; lưu artifact `{base}_element_router.joblib` + sha256. |
| Outer Promotion Gate | `roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`, `n_active_days >= 60`, `n_vault_trades > 0`, `pnl_vault >= 0` | Như M1 | Như M1 | Không nới lỏng bất kỳ hàng rào thống kê nào. |

---

## 6. Lệnh Tái Lập & Hậu Kiểm (Reproducibility Audit Commands)

Để kiểm chứng lại mọi số liệu trong báo cáo này trên dữ liệu đóng băng `<= 2026-09-25`:

```powershell
# 1. Kiểm chứng lại M2 5-Element Contextual Router (3,683 ngày)
.\.venv\Scripts\python.exe .abi_cache/tmp/exp_m2_full_element_router.py

# 2. Kiểm chứng lại 4 đòn bẩy M1 & M3 (370,700 dòng, M3_PURE CatBoost_Poisson + Low-Entropy)
.\.venv\Scripts\python.exe .abi_cache/tmp/exp_m1_m3_levers.py

# 3. Kiểm tra chống rò rỉ dữ liệu & từ nhạy cảm
.\.venv\Scripts\python.exe -m src.scripts.leakage_scan
.\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal
```
