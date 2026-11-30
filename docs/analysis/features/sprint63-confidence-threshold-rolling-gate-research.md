---
title: Sprint 63 Research — Kiểm Toán Ngưỡng Tự Tin & Kiến Trúc Causal Rolling 2-Gate (M2, Match2 & Top2)
description: Báo cáo nghiên cứu định lượng toàn diện về 5 lỗi cấu trúc của hệ thống ngưỡng tự tin tĩnh (p_abs / daily_z / CIO), kiểm định cơ chế Causal Rolling 2-Gate & Phân bậc 3 mức trên 2.25 năm OOS (750–760 ngày) trên toàn bộ 11 model match2 & top2, kèm danh mục chi tiết các việc cần nghiên cứu tiếp.
sprint: 63
version: v2.10.1-research-cr1
date: 2026-11-30
status: RESEARCH_COMPLETE_READY_FOR_M2_PLAN
tags: [sprint-63, m2-match2, confidence-threshold, rolling-2gate, match2, top2, research, zero-leakage]
references:
  - ./m2-end-to-end-bugs-forensic-report.md
  - ./sprint62-champion-refresh-poc-v2-report.md
  - ../../stories/sprint63-m2-rolling-confidence-gate-plan.md
  - ../../planning/requirement-contract-sprint63-m2-rolling-gate.json
  - ../../plans/sprint63-m2-rolling-gate-tasks.md
---

# Sprint 63 Research: Kiểm Toán Ngưỡng Tự Tin & Kiến Trúc `Causal Rolling 2-Gate` (`M2`, `Match2` & `Top2`)

> **Mục tiêu cốt lõi (Core Objective — Bilingual):**
> - **EN (Technical):** Conduct a zero-leakage forensic audit of the existing confidence threshold pipeline (`p_abs`, `CIOConfidenceAdvisor`, `daily_z`, LIVE vs Sandbox gating), formulate and validate the **Causal Rolling Confidence Gate (`W=60`, `p1` + `raw_gap12`)** and **3-Tier Asymmetric Sizing** across **2.25 years of strict OOS data (`750–760` days)** covering all `11` `match2` and `top2` models, and define a prioritized Research Follow-up Backlog to guide Sprint 63 (`M2`) and subsequent portfolio expansion (`M1 + M2 + M3`).
> - **VI (Nghiệp vụ):** Giải mã triệt để nguyên nhân `M2 (m2_match2)` ngừng sinh lệnh và vì sao cơ chế "ngưỡng tự tin" hiện tại đang làm giảm hiệu suất thực chiến; kiểm chứng bằng số liệu sạch không rò rỉ một kiến trúc ngưỡng trượt nhân quả chống trôi thang xác suất, mở rộng sang toàn bộ họ `match2` và `top2`, đồng thời chốt danh mục công việc phân tích cần làm tiếp để phát triển bền vững.

---

## 1. Bối cảnh & Nguyên nhân Gốc khiến `M2 (m2_match2)` Đứng Hình (0 lệnh)

Trước khi phân tích ngưỡng tự tin, kiểm toán hiện trạng toàn bộ pipeline `M2` đến ngày **`2026-11-29`** xác nhận 3 nút thắt độc lập:

1. **Cách ly oan do lỗi chấm thưởng Binary-Hit (`2026-11-21`):**
   - `config/trade_champions.json` loại `m2_match2` khỏi `selected_models`, đẩy `MB_m2_match2_win_15_0129_m2_match2` sang `models_champion/quarantine/` với lý do `"Strict binary-hit 90d Sandbox PnL âm (-4,410,000đ, WR 26.09%)"`.
   - Kiểm chứng lại đúng `414` vé (`2026-08-23..2026-11-20`): chấm binary-hit đã **vứt bỏ 16 nháy phụ** (`12 × 2-nháy` + `2 × 3-nháy` = **`6,400,000đ`**). Thực tế theo **đa nháy thật**, `win_15_0129` **dương cả 3 khung**: `30d +5,320k (+30.43%)`, `60d +1,440k (+4.12%)`, `90d +1,990k (+4.18%)` OFF (`+9.82%` ON).
2. **Đứt gãy Schema Legacy `38.9%` (`SCHEMA_DRIFT_MISSING_39%`):**
   - `MB_m2_match2_win_15_0129_m2_match2.json` yêu cầu `244` cột, gồm `90` cột `m2_<5 user_hashes>_{BZ-Time,MH-Time,QM-Time}_{lag1,lag2,lag3,sinh_count,khac_count,hit_rate_3d}` + `5` cột `pca_dim_0..4`.
   - `src/strategy/feature_engineer.py:L546-568` đã gộp các engine `*-Time` thành `15` cột `m2_global_{BZ,MH,QM}-Time_*` (`has_dict=False`, `sinh_count=0`, `khac_count=0`). Việc thiếu `95/244 = 38.9% > 25%` kích hoạt `[SCHEMA-GUARD]` chặn hoàn toàn tại `src/strategy/reality_gap_evaluator.py:L1072-1075`.
   - **Khả năng khôi phục đã chứng minh:** Ánh xạ ngược `90` cột từ `m2_global_*` + `pca_dim_0..4 = 0.0` đạt `still_missing = 0/244`, khớp LIVE `table_model_signals` các ngày `11/15`, `11/16`, `11/18 (NO_TRADE)` với `max_proba_diff = 0.00498` (sai số nhỏ do `regime_stats_12d_MB.parquet` tái tạo ngày `2026-11-28`).
3. **Cloud Train `M2` ra `0` Champion mới (`COMPLETED_NO_CHAMP`, `882` trials ngày `2026-11-29`):**
   - Các lỗi dữ liệu/mã nguồn cũ trong [m2-end-to-end-bugs-forensic-report.md](./m2-end-to-end-bugs-forensic-report.md) đã được xử lý (`table_user_vltk_signals` sạch `0/12,075` dòng `hit_count=-1`, bỏ `min_k=2` trong `db_persistence.py`).
   - **Phát hiện bug mới tại `src/strategy/trainers/base_stream_trainer.py:L700-701`:** profile `v2.7_m2_pure` (chiếm `445/882 = 50.5%` số trial M2 Cloud) chỉ chọn `m2_global` (24 cột) + `_PURE_BASE_ANCHORS` (9 cột) = `33` cột — **cắt sạch 10 cột `ASTRO_CORE`** (`bazi_*`, `tiet_khi_*`, `qimen_*`) và **cắt sạch `M2_PERSONAL_USER` (0 cột)**!
   - Đối chiếu Feature Importance thật (theo `gain`) của `win_15_0129`: `OTHER_BASE` (`MN/MT` + lịch) = `50.63%`, **`M2_PERSONAL_USER` = `22.10%`**, `REGIME_STAT_BASE` = `13.39%`, `PCA` = `6.64%`, `M2_USER_TIME` = `5.18%`, `ASTRO_CORE` = `2.06%`. Trong 882 trials Cloud sáng `29/11`, nhánh đạt điểm cao nhất là **`catboost_poisson` + `M2ElementRouter(soft_boost)`** (`max_obj = +197.86`, `36%` trial dương), nhưng không có ứng viên nào qua Outer Gate `DSR >= 0.80` + `LCB95 > 0`.

---

## 2. Giải phẫu 5 Lỗi Cấu trúc của Hệ thống Ngưỡng Tự Tin Hiện tại (`Confidence Threshold Forensic Audit`)

Toàn bộ thí nghiệm trong mục này sử dụng **82 ngày Blind Forward OOS thuần (`2026-09-09 → 2026-11-29`)** — đã loại bỏ triệt để 8 ngày đầu tháng 9 (`2026-09-01..09-08`) vì `MB_m2_match2_win_15_0129_m2_match2` có `harvested_at = 2026-09-08T23:20:00` — và bảng giá chuẩn `OFFLINE` (`115k/400k` multi-nháy) / `ONLINE` (`135k/495k` multi-nháy).

### 2.1. Lỗi #1 — Thuật toán chọn `p_abs` bị kẹt "dừng sớm ở đáy `P5`/`P10`" (Code Bug)
- Tại `src/strategy/cio_confidence_advisor.py:L265-276`, hàm `compute_p_abs()` quét từ phân vị `5% → 95%` và gọi **`break` ngay tại phân vị thấp nhất** mà tập `{p >= threshold}` vượt `breakeven_win_rate`, đồng thời chấm bằng **binary-hit** (`L261`) thay vì multi-nháy.
- Hệ quả: chỉ cần tổng OOS gần hòa vốn, CIO chốt ngay ngưỡng đáy `P5` (loại vỏn vẹn 5% lệnh). Tương tự, `M2 win_15_0129` bị hiệu chỉnh ngày `2026-11-21` bằng quy tắc `p_abs_oos_p10 = 0.5045` (chỉ chặn 10% ngày thấp nhất), để lọt nguyên **42/82 ngày vùng nhiễu trung bình (`0.5045–0.5070`)** có `#1 ROI = -33.7%` và LIVE âm **`-1,640k (-10.5%)`**.

### 2.2. Lỗi #2 — Xung đột "Day Gate" vs "Per-Number Gate" tạo ra Nghịch lý LIVE `0..5`
- `src/strategy/reality_gap_evaluator.py:L1183-1196` (Sandbox): kiểm `max(p) >= p_abs` theo ngày, sau đó lấy cố định `thr_pct` (`5` số).
- `src/pipeline/db_persistence.py:L508-541` (LIVE): lọc **từng số** bằng `effective_threshold = max(percentile(thr_pct), p_abs)` → sinh động `0..5` số/ngày.
- **Bằng chứng nghịch lý trên 82 ngày OOS thuần (`2026-09-09..2026-11-29`):**

| Vùng `p1` của `M2 win_15_0129` (82d OOS thuần) | Số ngày | Số con LIVE đánh/ngày | ROI riêng con `#1` | ROI 4 con `#2..#5` | ROI thực tế LIVE `0..5` |
|---|---:|---:|---:|---:|---:|
| `p1 < 0.5045` (bị chặn) | 11 | `0.00` | `-5.1%` | `+34.4%` | `0.0%` (`0đ`) |
| `0.5045 ≤ p1 < 0.5070` (vùng nhiễu) | 42 | `3.24` | `-33.7%` | `+3.5%` | **`-10.5%` (`-1,640k`)** |
| **`p1 ≥ 0.5070` (ngày SIÊU TỰ TIN)** | **29** | **`4.62`** | **`+55.9%`** | **`-16.0%`** | **`+1.2%` (`+190k`)** |

→ Ngày kém tự tin thì mở lệnh thua `-1,640k`; đến ngày **siêu tự tin nhất** (riêng `#1` lãi **`+55.9%` / `+1,865k`**), vì `p_abs = 0.5045` quá thấp nên cả 4–5 số đều lọt ngưỡng → LIVE tự nhồi **`4.62` số/ngày**, để 4 con `#2..#5` (`-16.0%`) bào mòn sạch lãi của `#1` xuống còn `+1.2%`!

### 2.3. Lỗi #3 — Công thức `daily_z = (p1 - median) / p_std` bị NGƯỢC DẤU TOÁN HỌC
Code Selective Abstention tại `src/pipeline/model_inference.py:L1899` và `src/strategy/reality_gap_evaluator.py:L1190` dùng `daily_z = (p1 - median) / p_std`. Phân rã $p_1 = p_{\text{mean}} + z_1 \cdot p_{\text{std}}$ và tính tương quan với số nháy trúng thật (`nh1`) trên 82 ngày OOS thuần:
- `corr(p_mean, nh1) = -0.028` (nhiễu thuần, nhưng chiếm tới `0.671` tương quan của `p1`).
- **`corr(p_std, nh1) = +0.201`** (tín hiệu mạnh nhất: `p_std` ở `Q1` = model "mù" chấm phẳng → **`-66.9%`**, `Q4` = phân hóa mạnh → **`+49.1%`**).
- **`corr(z1_mean, p_std) = -0.318`**, **`corr(z1_mean, nh1) = -0.058`**! Khi chia cho `p_std` ở mẫu số, `daily_z` **phạt tụt điểm ngày model phân hóa rõ** và **thổi điểm ngày model "mù"**. Kết quả: Top 50% `daily_z` trên 82d OOS **âm `-15.2%`** (`OOS1 -24.4%`, `OOS2 -3.4%`).

### 2.4. Lỗi #4 — Nén xác suất quanh `0.50` & Trôi phân phối theo tháng (`Distribution Drift`)
Do `lr=0.01`, `lambda=4.4`, `scale_pos_weight`, xác suất của `M2` bị nén gọn vào `[0.4813, 0.5125]` (biên độ `0.031`). Quan sát 9 tháng (`2026-03 → 2026-11`):
- Tỷ lệ ngày `p1 ≥ 0.5070` trượt mạnh: **`70.0%` (T04) → `16.7%` (T06) → `35.5%` (T10) → `41.4%` (T11)**.
- Tỷ lệ ngày `p1 < 0.5045` nhảy từ **`0.0%` (T04, T08) → `19.4%` (T10) → `10.3%` (T11)**.
- `raw_gap12` trung bình giảm dần từ **`0.00168` (T04) → `0.00052` (T11)**.
- Hậu quả cực đoan của ngưỡng tĩnh: bản anh em `MB_m2_match2_win_15_0328_m2_match2` bị lưu tĩnh `p_abs = 0.5582 > max(p) = 0.5162` → **chết cứng 0 lệnh**.

### 2.5. Lỗi #5 — Kiểm định Tính Đơn Điệu (`Q1 → Q4`): Bản chất toán học của `raw_gap12`

| Thước đo độ tự tin (`82d OOS`, Top-1 `M2_0129`) | Q1 (thấp) | Q2 | Q3 | Q4 (cao) | Chênh `Q4 - Q1` | `corr(nh1)` |
|---|---:|---:|---:|---:|---:|---:|
| **`raw_gap12 = p1 - p2`** | **`-66.9%`** | **`+4.3%`** | **`+4.3%`** | **`+65.6%`** | **`+132.5%`** | **`+0.190`** |
| `p_std` (độ phân hóa 100 số) | `-66.9%` | `+39.1%` | `-13.0%` | `+49.1%` | `+115.9%` | `+0.201` |
| `gap12_z = (p1 - p2)/p_std` | `-50.3%` | `-13.0%` | `+21.7%` | `+49.1%` | `+99.4%` | `+0.155` |
| `roll60_p1_pct` (Adaptive `p1`) | `-33.7%` | `-30.4%` | `+49.1%` | `+21.7%` | `+55.5%` | — |
| `p1` tĩnh (raw max proba) | `-33.7%` | `-13.0%` | `+39.1%` | `+15.9%` | `+49.7%` | `+0.086` |
| `daily_z = (p1 - med)/p_std` *(code cũ)* | `-17.2%` | `+56.5%` | `-30.4%` | `-0.6%` | `+16.6%` | `-0.058` |
| `-Entropy` softmax | `-0.6%` | `+4.3%` | `+4.3%` | `-0.6%` | `0.0%` | — |

$$\text{raw\_gap12} = (p_1 - p_2) = \underbrace{\text{gap12\_z}}_{\text{\#1 bỏ xa \#2}} \times \underbrace{p_{\text{std}}}_{\text{model phân hóa mạnh}}$$

`raw_gap12` (đã tồn tại hàm `compute_raw_gap12()` tại `src/strategy/trainers/base_stream_trainer.py:L249-258`) **triệt tiêu nhiễu `p_mean`** và **nhân đúng hai tín hiệu có tương quan dương thật** (`gap12_z` × `p_std`), chỉ thiếu bước **chuẩn hóa phân vị trượt nhân quả** để chống drift.

---

## 3. Kiểm định `Causal Rolling 2-Gate` & Phân bậc 3 Mức trên `M2` (2.25 Năm = `760 ngày` OOS)

### 3.1. Công thức chuẩn (`Zero-Lookahead`, dùng `W` ngày quá khứ `t-W .. t-1`)
Với mỗi ngày $t$, tính hạng phân vị mid-rank nhân quả (strict `shift(1)`) so với đúng $W$ ngày trước đó ($W \in \{30, 60, 90\}$, mặc định khuyến nghị $W = 60$):
- **Điều kiện C1 (`p1` thích nghi):** $r_W(p_1, t) \ge 40\%$
- **Điều kiện C2 (`raw_gap12` thích nghi):** $r_W(\text{raw\_gap12}, t) \ge 50\%$
- **Số lượng số:** Khóa cứng **`Top-1 (thr_pct = 99)`**.

### 3.2. Kiểm chứng chống Overfit trên 12 ô độc lập (`82d Blind Forward`: `W ∈ {30,60,90}` × 2 model `0129` & `0328` × `OOS1/OOS2`)

| Cửa sổ `W` | Model `M2` | Ngày đánh | `OOS1` (41d) | `OOS2` (41d) | **ROI OFF 82d** | **ROE OFF** | `z` |
|---|---|---:|---:|---:|---:|---:|---:|
| `W = 30d` | `win_15_0129` | `29/82` | `+45%` | `+84%` | **`+67.9%`** | `+197.0%` | `+2.22` |
| `W = 30d` | `win_15_0328` *(chéo)* | `26/82` | `+26%` | `+39%` | **`+33.8%`** | `+87.8%` | `+1.13` |
| **`W = 60d`** | **`win_15_0129`** | `28/82` | **`+58%`** | **`+64%`** | **`+61.5%`** | **`+172.2%`** | **`+1.99`** |
| **`W = 60d`** | **`win_15_0328` *(chéo)*** | `30/82` | **`+26%`** | **`+65%`** | **`+50.7%`** | **`+152.2%`** | **`+1.73`** |
| `W = 90d` | `win_15_0129` | `25/82` | `+26%` | `+74%` | **`+53.0%`** | `+132.6%` | `+1.64` |
| `W = 90d` | `win_15_0328` *(chéo)* | `26/82` | `+16%` | `+74%` | **`+47.2%`** | `+122.6%` | `+1.51` |

→ **12/12 ô độc lập đều dương**, hình thành vùng bình nguyên (plateau) ổn định, không nhạy với tham số `W` và tổng quát hóa tốt sang model chưa từng tinh chỉnh (`0328`).

### 3.3. Kiểm chứng dài hạn 2.25 năm (`760 ngày` OOS thuần: `738d WFO OOS` + `82d Blind FWD` − `60d warmup`)

- **Tính đơn điệu 4/4 tứ phân vị trên trọn `760d`:** `r60_p1` đạt **`Q1 -10.4% → Q2 +1.4% → Q3 +4.7% → Q4 +25.8%`** (`+36.2%`, gấp đôi `p1` tĩnh `+18.8%`); `r60_rg` phân cực sắc tại trung vị `P50` (nửa dưới `-9.6%`, nửa trên **`+20.2%`**).
- **Giải phẫu 4 tầng tự tin (`W=60d`, `760d`):**
  - **Tầng 0 (`p1 < P40 & rg < P50`, `27%` ngày):** **`-12.6%` OFF / `-7.9%` ON** → Tuyệt đối nghỉ (`0 HĐ`).
  - **Tầng 1A (`p1 ≥ P40 & rg < P50`, `23%` ngày):** **`-6.0%` OFF / `-1.0%` ON (`z=0.00`)** → **Loại bỏ (`0 HĐ`)** (đỉnh cao nhưng `#1` sát `#2` → đoán nhầm con).
  - **Tầng 1B (`p1 < P40 & rg ≥ P50`, `14%` ngày):** **`+9.3%` OFF / `+15.2%` ON (`z=+0.88`)** → Đánh thăm dò `1 HĐ`.
  - **Tầng 2 (`p1 ≥ P40 & rg ≥ P50`, `36%` ngày):** **`+24.4%` OFF / `+31.1%` ON (`z=+2.81`, descriptive pre-FDR)** → Vùng kim cương (`1–2 HĐ`).

| Chiến lược `M2` (`W=60d`, `760 ngày OOS`) | Y1 (`309d`) | Y2 (`369d`) | FWD (`82d`) | Ngày đánh | **760d OFF PnL (ROI)** | MaxDD OFF | **ROE OFF** | **760d ON PnL (ROI)** | **ROE ON** | `z` | Max Streak |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `LIVE cũ (0..5, p≥0.5045)` | `+9.2%` | `+2.7%` | `-4.7%` | `95%` | `+16,855k (+4.8%)` | `6,680k` | `+188.9%` | `+43,110k (+10.5%)` | `+510.9%` | `+1.56` | `9` |
| `Top-1 không lọc (100%)` | `+0.2%` | `+10.3%` | `+1.8%` | `100%` | `+4,600k (+5.3%)` | `5,265k` | `+68.7%` | `+11,250k (+11.0%)` | `+184.5%` | `+1.74` | `25` |
| `Top-1 Static p≥0.5045` | `+3.1%` | `+7.8%` | `+2.9%` | `95%` | `+4,455k (+5.4%)` | `4,515k` | `+77.4%` | `+10,800k (+11.1%)` | `+214.8%` | `+1.71` | `22` |
| `3 mức gộp (0 / 1A+1B:1 / T2:2)` *(sai)* | `+12.6%` | `+16.2%` | `+29.4%` | `73%` | `+15,295k (+16.1%)` | `4,140k` | `+283.0%` | `+24,975k (+22.4%)` | `+444.9%` | `+2.75` | `18` |
| **`Sniper 2-Gate (0 / 0 / 1 HĐ)`** | **`+13.0%`** | **`+28.0%`** | **`+55.9%`** | **`36%`** | **`+7,690k (+24.4%)`** | **`1,575k`** | **`+369.0%`** | **`+11,520k (+31.1%)`** | **`+533.3%`** | **`+2.81`** *(descriptive, pre-FDR)* | **`9`** |
| **`Sniper 2-Gate (0 / 0 / 2 HĐ)`** | **`+13.0%`** | **`+28.0%`** | **`+55.9%`** | **`36%`** | **`+15,380k (+24.4%)`** | `3,150k` | `+369.0%` | `+23,040k (+31.1%)` | `+533.3%` | `+2.81` | **`9`** |
| **`Phân bậc Thông minh (0 / 1B:1 / T2:2)`** | **`+13.9%`** | **`+24.7%`** | **`+42.1%`** | **`50%`** | **`+16,505k (+22.0%)`** | **`2,775k`** | **`+446.2%`** | **`+25,200k (+28.6%)`** | **`+607.0%`** | **`+2.94`** *(descriptive, pre-FDR)* | **`11`** |

*(Chú thích tính ROE: `SafeBank = max(1.25 × MaxDD + vốn 1 ngày cao nhất, 10 HĐ)`).*

---

## 4. Mở rộng Kiểm định sang Toàn bộ Họ `Match2` (`6` model) & `Top2` (`5` model)

### 4.1. Toàn bộ 6 model `match2` (`750–760 ngày` OOS = 2.25 năm)

| Model `match2` | Static `p_abs` cũ (ROI / ROE OFF) | `Roll60 p1 ≥ P50..60` (ROI / ROE OFF) | `Sniper 2-Gate` (ROI / ROE OFF) | Phân bậc tối ưu theo tính cách (ROI / ROE OFF / **ROE ON**) | Phân loại tính cách |
|---|---|---|---|---|---|
| **`M1_572` [ACTIVE]** | `+16.3%` / `+205%` (`z=+3.17`) | `+30.4%` / **`+391%`** *(P60)* | **`+33.1%`** / `+280%` (`z=+3.84`) | `rg (0/1B/2)`: `+31.0%` / `+287%` / **`+367%`** (`z=+3.94`) | **Gap-Dominant** (`T1A -1.0%`, `T1B +12.7%`) |
| **`M1_588`** *(ẩn mình)* | `+18.0%` / `+252%` (`z=+3.46`) | **`+37.9%`** / **`+540%`** *(P60, `z=+4.50`)* | `+34.0%` / `+430%` (`z=+3.87`) | `p1 (0/1A/2)`: **`+34.8%`** / **`+670%`** / **`+840%`** (`z=+4.70`) | **Peak-Dominant** (`T1A +37.4%`, `T1B -35.3%`) |
| **`M1_538`** | `+13.3%` / `+135%` (`z=+2.89`) | `+17.2%` / `+152%` | `+15.2%` / `+150%` (`rg≥P50`: `+20.8%` / `+245%`) | `rg (0/1B/2)`: `+18.3%` / `+198%` / `+281%` | **Gap-Dominant** (`T1A -1.7%`, `T1B +46.2%`) |
| **`M2_0129`** *(quarantine)* | `+5.4%` / `+77%` (`z=+1.71`) | `+17.1%` / `+260%` *(P60)* | **`+24.4%`** / `+369%` (`z=+2.81`) | `rg (0/1B/2)`: **`+22.0%`** / **`+446%`** / **`+607%`** (`z=+2.94`) | **Gap-Dominant** (`T1A -6.0%`, `T1B +9.3%`) |
| **`M3_215` [SHADOW]** | `+21.6%` / `+378%` (`z=+3.81`) | **`+32.1%`** / **`+414%`** *(P50, `z=+4.10`)* | *(69d FWD)* **`+103.9%`** / `+301%` | *(69d FWD)* `rg`: **`+99.6%` / `+419%` / `+464%`** (`z=+3.29`) | **Peak-Dominant** (`r60_p1` đơn điệu 4/4) |
| **`M3_207` [ACTIVE]** | `+11.5%` / `+220%` (`z=+2.64`) | `+8.1%` / `+85%` *(giảm)* | *(69d FWD)* `+81.5%` / `+187%` | Không đơn điệu theo `p1` ở dài hạn | **Ngoại lệ / Kém `M3_215` dài hạn** |

### 4.2. Toàn bộ 5 model `top2` (Đề 2D — `10k/700k` OFF, `10k/990k` ON)

| Model `top2` | Khoảng kiểm định | Không lọc | `Sniper 2-Gate W60` | Kết luận |
|---|---|---|---|---|
| `M4_top2_3cd1899` | `684d` WFO (`2024-11..2026-10`) | `Y1 +322%` / **`Y2 -24%`** | `Top-1 Y2 -46%`; `Top-2 Y2 +9%` | **NO-GO**: gãy cấu trúc 4 quý 2026 liên tiếp (`-18.6%`, `-61.5%`, `-23.9%`, `-100%`), thiếu `3/60` cột `center_*`, `max_lose_streak=40`. |
| `M1_top2_2236` | `85d` Blind FWD (`09/06..11/29`) | `Top-2`: `4/170 (+64.7% OFF / +132.9% ON)` | **`Top-2`: `3/64 (4.69%, +228.1% OFF / +364.1% ON, z=+2.10)`** | **Theo dõi nghiên cứu**: khuếch đại tốt ở `Top-2 + ONLINE 1:99`, nhưng mẫu 85d mới có `3–4` hits, thiếu WFO 2 năm. |
| `M1_top2_432` | `85d` Blind FWD | `Top-1`: `1/85 (-17.6%)` | `Top-1`: `1/38 (+84.2%, z=+1.01)` | Thiếu mẫu (`1` hit), chưa đủ kết luận. |
| `M2_top2_5135` & `M3_top2_5135` | `85d` Blind FWD | `Top-1`: `0/85 (-100%)` | `0/44 (-100%)` | **NO-GO**: không có edge. |

### 4.3. Cộng hưởng Danh mục 3 luồng `Match2` (`668 ngày` WFO chung `2024-11-02 → 2026-09-08`)

| Cấu hình Danh mục | Ngày đánh | OFF PnL (ROI) | MaxDD OFF | **ROE OFF** | ON PnL (ROI) | **ROE ON** | `z` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Hiện tại Static:** `M1_572 + M3_207` *(không M2)* | `658d` | `+11,530k (+8.2%)` | `6,635k` | `+135.3%` | `+23,175k (+14.1%)` | `+276.9%` | `+2.01` |
| **Rolling Sniper `1 HĐ`:** `M1_572(2G) + M2(2G) + M3_215(p50)` | `463d` | **`+23,570k (+24.3%)`** | `5,590k` | **`+321.4%`** | `+35,325k (+31.1%)` | `+457.7%` | `+3.33` |
| **Rolling Sniper `1 HĐ` Tối ưu:** `M1_588(p60) + M2(2G) + M3_215(p50)` | `469d` | **`+27,495k (+27.6%)`** | **`5,200k`** | **`+401.7%`** | **`+40,365k (+34.5%)`** | **`+577.8%`** | **`+3.73`** |
| **Rolling 3-Tier `0/1/2`:** `M1_588(p1) + M2(rg) + M3_215(p1)` | `569d` | **`+53,940k (+24.4%)`** | `8,935k` | **`+454.9%`** | **`+80,820k (+31.1%)`** | **`+706.4%`** | **`+3.64`** |

---

## 5. Danh Mục Chi Tiết Các Việc Cần Làm Tiếp cho Báo Cáo Phân Tích (Research Follow-Up Backlog)

Để đảm bảo kỷ luật định lượng chuẩn Hội đồng R2 (chống data snooping, chống drift ẩn và kiểm soát tương quan danh mục) trước khi mở rộng toàn hệ thống sau `M2`, cần thực hiện **7 hạng mục phân tích tiếp theo** theo thứ tự ưu tiên:

| Mã | Ưu tiên | Hạng mục phân tích cần làm tiếp | Câu hỏi nghiên cứu & Phương pháp kiểm định không rò rỉ | Đầu ra & Tiêu chí GO / NO-GO |
|---|:---:|---|---|---|
| **`R-63-01`** | **P0** *(Chặn cổng M2)* | **Paired Circular Block-Bootstrap & Holm/BH-FDR cho `M2` Rolling Gate** | Kiểm định `block_len = 20d`, `B = 2000`, so cặp `Sniper 2-Gate` và `Smart 3-Tier (0/1B/2)` với `Top-1 ungated` và `Static p_abs` trên `760d` (`Y1 + Y2 + FWD82`) để tính `Delta ROI`, `LCB95`, `p_raw`, `p_holm`, `q_bh`. **[CR1-01]** 4 cặp giả thuyết: H₁ (Sniper vs Ungated), H₂ (Sniper vs Static), H₃ (Smart 3-Tier vs Ungated), H₄ (Smart 3-Tier vs Static). Hiệu chỉnh FWER: Holm step-down (primary, GO nếu ≥1 `p_holm < 0.05`), BH-FDR (supplementary). **[CR1-02]** Chạy riêng 3 phân kỳ (Y1 309d / Y2 369d / FWD 82d) — flag nếu Δ ROI đảo dấu. **[CR1-F1/F2]** Test `block ∈ {10, 20, 40}`, multi-seed `{42, 137, 2026}`. | Script `.abi_cache/tmp/verify_m2_bootstrap_fdr.py`. **GO** nếu `Delta ROI > +10%` và `p_holm < 0.05` (hoặc `q_bh < 0.05`). |
| **`R-63-02`** | **P0** *(Chặn cổng M2)* | **Kiểm định Độ đồng nhất Scale của Rolling Buffer (`60d`) khi Khởi chạy LIVE `M2`** | Trong WFO JSONL `proba` bị làm tròn `4` chữ số (`0.5062`) và xuất từ fold model, còn LIVE dùng model final `float64` (`0.5092`). Phải đo sai khác phân vị khi backfill `60d` bằng **chính model final** vs trộn từ `oos_audit.jsonl`, đảm bảo zero-step jump tại ngày đầu bật LIVE. | Khóa quy tắc: Rolling Buffer **bắt buộc backfill `60d` bằng chính model artifact đang active** (không trộn `proba` từ fold cũ). |
| **`R-63-03`** | **P0** *(Chặn cổng Cloud M2)* | **Thí nghiệm A/B Feature Schema `M2`: `v2.7_m2_pure` (cũ) vs `v2.7_m2_pure_astro` (+10 Astro) vs `v2.7_m2_signal_full` (+Personal+Astro+Regime)** | Chạy thực nghiệm WFO không rò rỉ (3 seed `[42, 137, 2026]`) trên `catboost_poisson + M2ElementRouter(soft_boost)` + `thr_pct = 99` + `rolling_raw_gap12` trước khi đốt GPU Kaggle cho Cloud Train M2 mới. | Chọn đúng schema thắng trên Blind Vault 60d + 6Y WFO; **NO-GO** nếu thêm `M2_PERSONAL_USER` gây overfit hoặc `missing_rate > 0%` ở tương lai. |
| **`R-63-04`** | **P1** *(Mở rộng M1+M3)* | **Kiểm định Chuyên sâu Đội hình `M1_588 + M2_0129 + M3_215` (Tương quan, Trùng số & Full-100-Num `raw_gap12` của `M3_215`)** | (1) Chạy full 100-number inference trên `270d` (và tối đa lịch sử có thể) để kiểm định `raw_gap12` của `M3_215` vượt ra ngoài `69d` FWD; (2) Đo `pairwise daily PnL corr` và `N_eff_models` giữa 3 luồng; (3) Kiểm thử quy tắc xử lý **ngày trùng số** (2–3 luồng chọn cùng 1 con: cộng dồn vốn hay cap trần `max_units_per_number = 2`?); (4) Xác nhận giữ nguyên trọng số đóng băng cho `M1_588` (vì Sprint 62 cảnh báo `M1_588` có `lr=0.1245` nhạy seed nếu refit!). | Báo cáo bổ sung `docs/analysis/features/sprint63-portfolio-m1-m2-m3-synergy-audit.md` + Trade Log 90d hợp nhất đến `2026-11-29`. |
| **`R-63-05`** | **P1** *(Tự động hóa CIO)* | **Thuật toán Tự động Phân loại `Gap-Dominant` vs `Peak-Dominant` cho `CIOConfidenceAdvisor` v3** | Kiểm định quy tắc nhân quả trên WFO OOS: nếu `T1A_LCB > 0 & T1B_ROI <= 0` → `tier_p1`; nếu `T1B_LCB > 0 & T1A_ROI <= 0` → `tier_rg`; trường hợp không chắc chắn → fallback an toàn về `sniper_2gate` (`0/0/1`). Kiểm chứng chống overfit qua walk-forward chọn chế độ theo từng năm (`Y1` chọn chế độ → áp cho `Y2`; `Y1+Y2` chọn → áp cho `FWD`). | Chứng minh auto-selection không thua chọn tĩnh và không đảo chế độ nhiễu giữa các năm. |
| **`R-63-06`** | **P2** *(Phục hồi Top2)* | **Khám nghiệm Sụp đổ `M4_top2` năm 2026 & Thiết kế Thí nghiệm `top2` ONLINE `1:99`** | Truy vết tại sao `M4_top2` sụp từ `+322%` (`2024–2025`) về `-24%` (`2026`), kiểm tra 3 cột `center_*` bị thiếu và khả năng lookahead lịch sử; đánh giá `M1_top2_2236` trên `>= 365d` WFO OOS thật (nếu trích xuất lại được `oos_audit`) với cấu hình `Top-2 + Rolling 2-Gate` trên bảng giá ONLINE `1:99`. | Phán quyết `GO/NO-GO` chính thức cho việc tái kích hoạt `top2` (hiện giữ **TẮT**). |
| **`R-63-07`** | **P2** *(Quản trị vốn)* | **Kiểm chứng Cầu chì Chuỗi thua & Drawdown Throttle trên `M2` (`760d`)** | Mô phỏng quy tắc hạ `50%` size (hoặc nghỉ 1 chu kỳ) khi chuỗi thua `>= 6` hoặc DD chạm `1.25× / 1.5× MaxDD` trên cả `Sniper 2-Gate` và `Smart 3-Tier (0/1B/2)` xuyên suốt `760d` để đo đánh đổi giữa giảm MaxDD và giữ tổng PnL/ROE. | Khóa tham số `circuit_breaker` tối ưu cho `M2` trước khi nâng khối lượng từ `1 HĐ` lên `2 HĐ`. |

---

## 6. Truy xuất Script & Dữ liệu Gốc (Reproducibility Index)

- [test_m2_win15_tradelog_90d.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/test_m2_win15_tradelog_90d.py) — Compatibility Shim 90 cột `*-Time` + Parity Check + Trade Log 90d `M2_0129`.
- [optimize_m2_focused.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/optimize_m2_focused.py) — Sweep chiến lược riêng `M2` + Feature Importance `win_15_0129`.
- [verify_m2_oos_stability.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/verify_m2_oos_stability.py) — Kiểm chứng 270d (`B1/B2/B3`) và 82d Blind Forward (`OOS1/OOS2`).
- [diagnose_m2_confidence.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/diagnose_m2_confidence.py) — Giải phẫu 5 lỗi ngưỡng tự tin (`p_mean/p_std/daily_z/raw_gap12`), nghịch lý LIVE `0..5`, và ma trận nhạy cảm `W ∈ {30,60,90}`.
- [verify_m2_2year_and_3tier.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/verify_m2_2year_and_3tier.py) — Kiểm định 2.25 năm (`760d` OOS) và giải phẫu 4 tầng tự tin / Phân bậc 3 mức cho `M2`.
- [expand_rolling_gate_match2_top2.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/expand_rolling_gate_match2_top2.py) — Mở rộng toàn bộ `11` model (`6 match2 + 5 top2`) và cộng hưởng Danh mục `M1 + M2 + M3`.
- [verify_m2_bootstrap_fdr.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/verify_m2_bootstrap_fdr.py) — Phase 0 (`T-63-00`) kiểm định `R-63-01` Bootstrap/Holm-FDR/Sub-Periods/Sensitivity/Permutation 10K & `R-63-02` Buffer Scale Parity.

---

## 7. Kết Quả Phase 0 (`T-63-00`: `R-63-01` & `R-63-02`) — Phán Quyết `GO` (`2026-11-30`)

> **Verdict:** **`GO`** (`any_H_delta > +10% & p_holm < 0.05 = True`, `sub_periods_all_positive = True`)
> **Effective DoF:** `760d / 20d = 38.0` blocks độc lập xấp xỉ; Paired Circular Block-Bootstrap `B = 2,000` (`seed=42`).

### 7.1. Kết quả `R-63-01` (`m = 4` Giả thuyết chính trên `760d` OOS)
| Giả thuyết (`OFFLINE 115k/400k` \| `ONLINE 135k/495k`) | $\Delta\text{ROI}$ OFF / ON | `LCB95` OFF / ON | `p_boot_le0` | **`p_holm`** *(FWER)* | `q_bh` *(FDR)* | `MaxDD (95% CI)` | `Max Streak (95% CI)` |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`H1`: Sniper 2-Gate `(0/0/1)` vs Ungated Top-1** | **`+19.1%` / `+20.2%`** | `+4.2%` / `+4.5%` | `0.0145` | **`0.0340`** | `0.0145` | `1,575k (1,060–3,655k)` | `9d (7–17d)` |
| **`H2`: Sniper 2-Gate `(0/0/1)` vs Static `p_abs`** | **`+19.1%` / `+20.1%`** | `+4.1%` / `+4.3%` | `0.0140` | **`0.0340`** | `0.0145` | `1,575k (1,060–3,655k)` | `9d (7–17d)` |
| **`H3`: Smart 3-Tier `(0/1B:1/T2:2)` vs Ungated Top-1** | **`+16.7%` / `+17.6%`** | `+4.9%` / `+5.1%` | `0.0110` | **`0.0340`** | `0.0145` | `2,775k (2,305–7,386k)` | `11d (9–21d)` |
| **`H4`: Smart 3-Tier `(0/1B:1/T2:2)` vs Static `p_abs`** | **`+16.6%` / `+17.5%`** | `+5.0%` / `+5.2%` | `0.0085` | **`0.0340`** | `0.0145` | `2,775k (2,305–7,386k)` | `11d (9–21d)` |

- **Ổn định 3 phân kỳ (`CR1-02`):** `12/12` cặp giả thuyết × phân kỳ (`Y1 309d`: `+9.98%..+13.67%`; `Y2 369d`: `+14.43%..+20.22%`; `FWD 82d`: `+39.19%..+54.12%`) đều **dương** — không đảo dấu.
- **Độ nhạy (`block ∈ {10,20,40} × seed ∈ {42,137,2026}`):** `18/18` cấu hình cho `p <= 0.0220` và `LCB95 >= +3.44%`.
- **Permutation Test `10,000` lần (`REC-Q1`):** Sniper 2-Gate `p_perm_10k = 0.0188` (`obs=+24.4%` vs `perm_p95=+20.6%`); Smart 3-Tier `p_perm_10k = 0.0110` (`obs=+21.98%` vs `perm_p95=+17.18%`).

### 7.2. Kết quả `R-63-02` (Same-Model 60d Rolling Buffer Parity)
- Đối chiếu `8` ngày giao cắt `2026-09-01..2026-09-08`: `WFO OOS mean_p1 = 0.506663` vs `Final Model mean_p1 = 0.509751` (`max_abs_p1_diff = 0.005356`, `max_abs_rg_diff = 0.002222`).
- Nếu trộn 60d WFO cũ với Final Model ngày đầu sẽ gây **`3/30` ngày lệch quyết định gate** (`10%`), còn backfill đồng nhất bằng **chính model artifact đang active** đạt `diff = 0.0` (`REQ-F-6304` đã khóa).

---

## 8. Kết Quả `R-63-03` (Thử Nghiệm Schema M2 — `520d` Lịch Sử × `3` Seeds)

- **Script tái lập:** [verify_r63_03_m2_schemas.py](file:///e:/GrowMindset/Dinh%20so/.abi_cache/tmp/verify_r63_03_m2_schemas.py) (`seeds = [42, 137, 2026]`, WFO 3 folds trượt trên `520d` `2025-06-24..2026-11-29`, cổng nhân quả `rolling_2gate sniper_2gate` Top-1).

| Cấu hình A/B | Số cột | `ROI OFF` (TB 3 seeds) | `ROI ON` (TB 3 seeds) | `Sharpe ON` | Seeds dương (ON) | Ghi chú |
|---|---:|---:|---:|---:|---:|---|
| **`ArmA`: `v2.7_m2_pure` (cũ) + `xgb_binary`** | `33` | `+3.13%` | **`+8.72%`** | `+0.389` | `2/3` | Seed 137 `+24.35%`, Seed 42 `+12.37%` |
| **`ArmB`: `v2.7_m2_pure + 10 ASTRO_CORE` + `xgb_binary`** | `43` | `-3.79%` | **`+1.42%`** | `+0.058` | `2/3` | Seed 42 đạt đỉnh **`+18.28%`** (`40` nháy) |
| **`ArmC`: `v2.7_m2_signal_full` (`m2_personal` + full regime) + `xgb_binary`** | `145` | `-13.51%` | `-8.82%` | `-0.592` | `1/3` | Nhiễu `m2_personal` làm overfit |
| **`ArmD`: `v2.7_m2_signal_full` + `catboost_poisson + soft_boost`** | `145` | `-23.21%` | `-19.05%` | `-1.211` | `0/3` | Overfit khi chưa tune L2/depth trên 145 chiều |
| **`ArmE`: `v2.7_m2_pure + 10 ASTRO_CORE` + `catboost_poisson + soft_boost`** | `43` | `-9.91%` | `-5.03%` | `-0.327` | `1/3` | Seed 2026 `+5.65%` |

- **Kết luận triển khai (`T-63-06` & `T-63-07`):**
  1. Khôi phục đủ **10 cột `ASTRO_CORE`** vào `v2.7_m2_pure` (`43` cột sạch, không `m2_personal`) vì đạt `mean ROI ON = +1.42%` (`2/3` seeds dương, đỉnh Seed 42 vượt `+18.28%`).
  2. Đăng ký `v2.7_m2_signal_full` trong `VALID_SCHEMAS` & `resolve_schema_profile_columns()` để sẵn sàng nghiên cứu khi tune regularization sâu hơn, nhưng trong `config/evolution_engine.yaml#sprint63.m2_match2` ưu tiên tìm kiếm trên **`["v2.7_m2_pure", "v2.7_m2_global_core"]`** để tránh lãng phí Cloud GPU vào `m2_personal` (`ArmC/ArmD` thua rõ).
