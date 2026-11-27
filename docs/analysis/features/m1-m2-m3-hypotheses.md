---
title: "Sprint 59 — Danh Sách 12 Giả Thuyết Đăng Ký Trước (Pre-Registered Hypotheses)"
description: "Đăng ký cố định tối đa 12 giả thuyết trước khi chạy Phase 2 Backtest đối chứng chọn ngẫu nhiên (T-59-B1), chống dò ngược p-hacking sau khi xem dữ liệu."
created_at: "2026-11-24T23:36:00+07:00"
design_cutoff_date: "2026-09-25"
task_id: "T-59-B1"
related_docs:
  - docs/stories/sprint59-ml-root-cause-remediation-plan.md
  - docs/analysis/features/sprint59-bug-ledger.md
---

# Danh Sách Giả Thuyết Đăng Ký Trước (Pre-Registered — `<= 12` Giả Thuyết)

- **Mốc đóng băng thiết kế (`design_cutoff_date` / `vault_cutoff` 60d):** `2026-09-25` (mọi đánh giá chia 2 giai đoạn `2016-06-01..2022-12-31` và `2023-01-01..2026-09-25`; cửa sổ `2026-09-26..2026-11-24` chỉ mở 1 lần để xác minh).
- **Bảng giá:** `offline` (`match2: 115/400`, BE `28.75%`; `top2: 10/700`, BE `1.4286%`).
- **Hiệu chỉnh đa phép thử:** Holm-Bonferroni (`alpha = 0.05`) trên toàn bộ 12 giả thuyết; tiêu chí `GO`: qua Holm, `roi_lcb > 0` và cùng dấu dương ở cả 2 giai đoạn.

## Danh Mục 12 Giả Thuyết Cố Định

| ID | Module | Target | Tên quy tắc / mô hình | Định nghĩa tín hiệu |
|---|---|---|---|---|
| **H01** | M1 | `match2` | `M1_nhip_zscore_reversion` | Top-K số có `nhip_zscore` cao nhất (nhịp về tiệm cận / vượt chu kỳ trung bình) |
| **H02** | M1 | `match2` | `M1_momentum_freq_ratio` | Top-K số có động lượng ngắn/dài hạn `freq_ratio_7_30` + `trending_score` cao nhất |
| **H03** | M1 | `match2` | `M1_g1_db_shadow_bleed` | Giao điểm tín hiệu Cầu rơi / Shadow G1-ĐB kết hợp `mn_mt_bleed_score` |
| **H04** | M1 | `match2` / `top2` | `M1_clean_single_stage_ml` | Mô hình Single-Stage sạch trên `v2.7_domain_clean` (so trực tiếp với `v2.6_causal`) |
| **H05** | M2 | `match2` | `M2_num_element_day_sinh` | Các số có Ngũ Hành Hà Đồ tương sinh/vượng với Can-Chi Ngày (`m2_num_rel_day_sinhnhap/binhhoa`) |
| **H06** | M2 | `match2` | `M2_qimen_palace_confluence` | Các số rơi vào Cung Trực Phù / Trực Sử / Mã Tinh và né Không Vong từ lá số Kỳ Môn 12.6KB |
| **H07** | M2 | `match2` | `M2_ziwei_bazi_combined` | Tổ hợp tín hiệu 14 Chính Tinh Tử Vi (`majorStars`) + `BZ/QM` per-number `rel` |
| **H08** | M2 | `match2` / `top2` | `M2_clean_single_stage_ml` | Mô hình Single-Stage sạch cho M2 trên `v2.7_domain_clean` (so trực tiếp với `v2.6_causal`) |
| **H09** | M3 | `match2` | `M3_wx_bong_duong_pair` | Tập tín hiệu `Bong_Duong` + `Bong_Duong_Lon` (tách khỏi `Bong_Dominant` sau khi sửa Hà Đồ) |
| **H10** | M3 | `match2` / `top2` | `M3_confluence_ge3` | Các số có `m3_confluence_count >= 3` (từ 3/5 engine VLTK M3 đồng thuận trong ngày T) |
| **H11** | M3 | `top2` | `M3_ls_dau_cuoi_mh_quebien` | Tổ hợp sub-role `LS:Dau_Cuoi` + `MH:Que_Bien` + `IC` toàn dải `00..99` |
| **H12** | M3 | `match2` / `top2` | `M3_clean_single_stage_ml` | Mô hình Single-Stage sạch cho M3 trên `v2.7_domain_clean` (so trực tiếp với `v2.6_causal`) |
