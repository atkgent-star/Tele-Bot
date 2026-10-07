# Sprint 58 — Council Review (Hội Đồng AI / ML / DS)

## Metadata

| Field | Value |
|---|---|
| **Mục tiêu** | Review plan v1.0 Sprint 58, đối chiếu với code + artifact thật, đưa plan lên v1.1 |
| **Plan gốc** | [sprint58-m1top3-to-top2-sniper-plan.md](../../stories/sprint58-m1top3-to-top2-sniper-plan.md) |
| **Contract** | [requirement-contract-sprint58-top2-sniper.json](../../planning/requirement-contract-sprint58-top2-sniper.json) |
| **Ngày review** | 2026-10-06 |
| **Kết luận** | ❌ Plan v1.0 **KHÔNG ĐƯỢC PHÉP triển khai** — 6 lỗi chặn (BLOCKER), 7 lỗi lớn (MAJOR) |

---

## 1. Bằng Chứng Thực Tế (Evidence Base)

| # | Sự thật kiểm chứng | Nguồn |
|---|---|---|
| E1 | Champion là `MB_m1_top3_win_0_3cd1899`, đang nằm ở `models_champion/retired/legacy_zombies/` (đã bị retire, không ở root) | `models_champion/retired/legacy_zombies/` |
| E2 | Model 60 features, 23 cây; có `center_feat` (0–9) + feature 2 số (`gan`, `freq_30`, `is_shadow_pos_top_2`, `is_sub_100_top_2`...) → không gian 1000 = center × 2 số cuối | `MB_m1_top3_win_0_3cd1899.json` |
| E3 | OOS jsonl chỉ ghi `number` 0–99 (mất center digit), header `stream: top3` → chấm như Top3 thì 0 hit; chấm như Top2 thì có hit | `*_oos_audit.jsonl` |
| E4 | Gene thật: `thr_pct = 95` (**percentile**, mỗi fold có `threshold` ≈ 0.49–0.50). Con số `0.52` chỉ là ngưỡng proba tuyệt đối tìm ra **sau** khi nhìn dữ liệu OOS | `*_threshold.json`, `analyze_top3_gene_filtered.py` |
| E5 | Train range `2016-06-01 → 2026-07-30` **trùm lên** cửa sổ OOS `2024-08-04 → 2026-08-15` → OOS là của các fold model, **không phải** của artifact cuối. Forward OOS thật của artifact chỉ có từ 2026-07-31 | `lineage` trong `*_threshold.json` |
| E6 | Payout Top2 = **×70** (1 ăn 70), không phải ×18. Top3 cũng không phải ×800 | `recalculate_all_champions_holdout.py:23`, `report_mlops_v2_top10.py:233`, `*_as_top2_audit.json` |
| E7 | Hiệu suất Top2 (top-1/ngày, ×70): Full OOS +32.58M, WR 3.54%; nhưng **nửa sau WR 1.36% < break-even 1.43%**, drift 76.2%; Roll-90d **−2.61M, 0/87 hit** | `*_as_top2_audit.json` |
| E8 | Gene filter 0.52 (top-3 số/ngày): Roll-30d +160K, Roll-60d −350K, Roll-90d **−830K** (plan ghi +190K là sai) | `all_top2_gene_filtered_top3.json` |
| E9 | `STREAM_TARGET_MAP`, `STREAM_TO_TARGET`, `legacy_zombies` filter, `build_2digit_dataset()`, `_evaluate_gene_on_daily_results()` **không tồn tại** trong `src/` | grep toàn `src/` |
| E10 | `Top2Trainer` hiện tại dùng `HierarchicalStreamTrainer` với macro group **giả** (`num % 3`) — khác với M1_Top3 dùng `BaseStreamTrainer` phẳng | `trainer_top2.py`, `hierarchical_trainer.py:23-25` |
| E11 | `model_inference.py` kích hoạt model bằng **substring** `f"{mod}_{st}" in name` → tên `m1_top2_sniper` sẽ kích hoạt nhầm `m1_top2` (model đã fail) | `model_inference.py:85-120` |
| E12 | Scheduler inference chạy **18:40** và **20:00** (`daily_ingestion_and_inference_1/2`), không có job 19:00 | `dinhso_engine.py:1220-1235` |
| E13 | B3 Circuit Breaker đã có `_compute_kl_divergence()`; CIO có `compute_p_abs()` + `_infer_breakeven()` → tái sử dụng được | `b3_circuit_breaker.py`, `cio_confidence_advisor.py` |

---

## 2. Lỗi Chặn (BLOCKER)

### B1 — Sai hướng kỹ thuật: Retrain trên `is_top_2` (không gian 100) = tái tạo đúng model đã fail
- **ML Engineer**: Alpha của M1_Top3 đến từ không gian 1000 (center × 2 số) + trainer phẳng. Retrain trên 100 số với `is_top_2` chính là cấu hình của M1_Top2 cũ (−248, −1775).
- **Sửa**: Giữ nguyên không gian 1000, **gộp xác suất (marginalize)** về 100 số: `P(xy) = 1 − Π_c (1 − p(c,xy))` (hoặc `max_c`). Train target vẫn là `is_top_3`, nhưng **objective/gene chấm điểm theo payout Top2**.

### B2 — Alpha đang suy giảm, plan coi như "đã có alpha"
- **Data Scientist**: Roll-90d −2.61M (0/87 hit), WR nửa sau < break-even. Đưa vào live ngay = lỗ.
- **Sửa**: Thêm **Epic 0 — Forward Validation Gate**: chấm artifact trên forward thật (2026-07-31 → hôm nay) + 30 ngày **Shadow (paper trade)** trước khi trade tiền thật.

### B3 — Ngưỡng 0.52 bị chọn sau khi nhìn dữ liệu (selection bias / data snooping)
- **Sửa**: Ngưỡng phải được chọn bằng **nested walk-forward** (chọn trên fold train, chấm trên fold sau). Không hardcode 0.52; proba hiện chưa calibrate (≈0.5 cho sự kiện 1%) nên ngưỡng tuyệt đối không mang sang model mới được.

### B4 — Payout sai (×18 / ×800)
- **Sửa**: Top2 = ×70 (stake 1 → nhận 70). Break-even WR (1 số/ngày) = 1/70 = **1.43%**. Mọi AC/DoD về payout phải sửa.

### B5 — Plan tham chiếu symbol không tồn tại (E9)
- **Sửa**: Bỏ `STREAM_TARGET_MAP`, `STREAM_TO_TARGET`, `build_2digit_dataset`, `_evaluate_gene_on_daily_results`. Thay bằng điểm tích hợp thật: `STREAMS` list (`model_inference.py:430`), vòng `for st in [...]` (L93, L117), `model_registry.py:321` glob, `TrainerTop3._get_dataframe()`.

### B6 — Va chạm tên `m1_top2_sniper` (E11)
- **Sửa**: Đặt tên champion **không chứa chuỗi `m1_top2`**. Đề xuất: module mới `m4` → `MB_m4_top2_win_*` (m4 = "Top3-Marginalized Sniper"), hoặc stream riêng `t2snp`. → **Cần user chốt (D1)**.

---

## 3. Lỗi Lớn (MAJOR)

| # | Vấn đề | Sửa |
|---|---|---|
| M1 | "WinRate ~27-28%, base rate ~20%" — sai số liệu | Top-1/ngày: WR 3.54% vs base 1%; Top-3/ngày: WR 7.8–9.5% vs base 3% |
| M2 | Drift trigger "WinRate 30d < 50% baseline" — vô nghĩa thống kê (30 lệnh × p=3.5% ≈ 1 hit; P(0 hit) ≈ 34%) | Dùng **CUSUM/SPRT** trên hit-rate so với break-even 1.43% + Binomial test cửa sổ 120 ngày; PSI cho phân phối proba & feature |
| M3 | Drift job 18:45 "trước inference 19:00" — sai lịch | Chạy **20:15** (sau job 20:00), kết quả áp dụng cho phiên kế tiếp |
| M4 | Không có cơ chế Champion/Challenger khi retrain | Model retrain chỉ thay thế nếu **thắng incumbent** trên forward 90 ngày gần nhất (PnL & DSR) |
| M5 | Champion đang ở `retired/legacy_zombies/` — `model_registry` chỉ glob root `CHAMPION_DIR` | Bước "Resurrect" có kiểm soát: copy + đổi tên + ghi `lineage.resurrected_from` |
| M6 | OOS jsonl mất `center` digit → không reproduce/audit được | Patch writer OOS: ghi thêm `center`, `number3`, `stream_eval` |
| M7 | Telegram "Đứng ngoài" mỗi ngày → spam | Chỉ gửi khi TRADE; NO_TRADE gom vào bản tin tổng hằng ngày |

---

## 4. Điểm Giữ Nguyên (Đúng hướng)

- ✅ Kế thừa `BaseStreamTrainer` phẳng, **không** dùng Hierarchical (giả thuyết E10 giải thích vì sao Top2 cũ fail).
- ✅ Gene filter (đứng ngoài khi không đủ điều kiện) là cốt lõi — giảm DD 4.56M → 1.59M.
- ✅ Tái sử dụng B3 KL-divergence + CIO P_abs.
- ✅ Cooldown retrain (giữ 7 ngày) + tuân thủ Cloud Payload Guard 50MB.

---

## 5. Kiến Trúc Đề Xuất v1.1

```mermaid
flowchart TD
    A["build_3digit_dataset - 1000 rows/day"] --> B["TrainerTop3 flat - target is_top_3"]
    B --> C["Marginalizer: P(xy) = 1 - prod(1 - p(c,xy))"]
    C --> D["Nested WFO threshold - objective = Top2 PnL x70"]
    D --> E{"Forward Gate + 30d Shadow"}
    E -- PASS --> F["Live: TRADE khi P(xy) >= thr"]
    E -- FAIL --> G["Giữ Shadow, không trade tiền thật"]
    F --> H["Drift Sentinel 20:15 - CUSUM + PSI + KL"]
    H -- ALERT --> I["Retrain Challenger - rolling window"]
    I --> J{"Challenger thắng Incumbent 90d?"}
    J -- YES --> F
    J -- NO --> F
```

---

## 6. Quyết Định Cần User Chốt

| ID | Câu hỏi | Đề xuất hội đồng |
|---|---|---|
| D1 | Tên champion | `MB_m4_top2` (module m4 = Top3-Marginalized) |
| D2 | Số lượng số/ngày | Top-1 (WR 3.54%, DD thấp) làm mặc định; Top-3 làm biến thể gene |
| D3 | Thời gian Shadow trước khi trade thật | 30 ngày hoặc đủ 20 lệnh, lấy cái đến sau |
| D4 | Phương pháp gộp xác suất | `1 − Π(1 − p)` (chuẩn xác suất) vs `max_c` (bảo thủ) — chọn bằng nested WFO |
