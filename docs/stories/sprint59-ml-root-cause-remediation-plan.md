---
title: "Sprint 59 (v5.3 Complete) — M1/M2/M3 Domain Repair, Backtest-vs-Random, Trade-Effective Live Execution & Zero-Hardcode ML"
description: "Kế hoạch tổng thể hoàn chỉnh 3.5 giai đoạn (khóa bảng giá OFFLINE thực tế 23k/80k): (1) Sửa tận gốc bug/gap domain M1/M2/M3 lên v2.7_domain_clean; (2) Backtest đối chứng chọn ngẫu nhiên (T-59-B1) + Exploratory Re-Audit v2 (T-59-B2); (3) Nâng cấp ML không hardcode, vá lỗ hổng P0 Live (Allocator/B2/Portfolio PF_MB_pa3/x2/x7), Regime/Drift Graduated Throttle, Retrain 3 tầng (14d + Drift RED), 3-Tier Observability (API/UI/Telegram) và đồng bộ Tài liệu Master."
sprint_id: "sprint-59-ml-root-cause-remediation-v5-3"
created_at: "2026-11-24T21:16:00+07:00"
updated_at: "2026-11-25T01:15:00+07:00"
status: "PLAN_V5_3_TRADE_EFFECTIVE_DOC_ALIGNED"
tags: [plan, prd, mlops, wfo, domain-repair, backtest, root-cause, live-trade, portfolio, sprint59]
related_docs:
  - docs/planning/prd.md
  - docs/planning/requirement-contract.json
  - docs/plans/task.md
  - docs/architecture/vltk-meta-learner-architecture.md
  - docs/brainstorm/feature-engineering-shadows.md
  - docs/brainstorm/feature-expansion-avatar-engines.md
  - docs/stories/sprint-18-vltk-gap-closure-plan.md
  - docs/stories/sprint-24-phase2-feature-engineering-plan.md
  - docs/analysis/features/feature-dead-columns-diagnosis-20261121.md
---

# Sprint 59 (v4 Final): Sửa Tận Gốc Domain M1/M2/M3, Backtest Đối Chứng Ngẫu Nhiên & Tiến Hóa ML Không Hardcode

## 1. Executive Summary & Core Principle (Song Ngữ EN/VI)

### 1.1 Overview (English — For AI Agent)
**Problem**: Empirical auditing (`2026-11-24`, `v2.6_causal`, `376,700` rows × `224` cols) proved two coupled failures:
1. **Domain Implementation Bugs & Gaps in M1, M2, M3**: Current feature matrix `v2.6_causal` is a degraded, bug-ridden shadow of the original M1, M2, and M3 trading methodologies (`WuxingEngine` wrong Five-Element table causing `Bong_Dominant` to drag down positive `Bong_Duong`/`Bong_Duong_Lon`; `FeatureEngineer` stripping all M3 sub-roles, M3 `confluence_count`, and M3 `rolling hit_rate`; `MeihuaEngine` missing Transformed/Mutual hexagrams; `IchingEngine` never emitting 16 numbers (`66..69, 76..79, 86..89, 96..99`); `FeatureEngineer` silently dropping 100% of 14 Ziwei major stars due to `major_stars` vs `majorStars` camelCase bug; M2 collapsing per-number `Sinh/Khac` into 53 date-constant counts while 5 simulated users cancel each other out; Qimen ignoring 99% of its 12.6KB chart; M1 dumping 40 MN/MT bleed-over cols as date-constants, missing all `nhip_*` cycle features, keeping dead `is_in_news=0`, and blowing up `regime_dim_8` to `3.24e+14` which destroys unscaled PCA).
2. **ML Training & Evaluation Structural Flaws**: 2-stage `HierarchicalStreamTrainer` (`00..49` vs `50..99` 50/50 noise), hardcoded `5x/10x` feature weights & `thr` anchor seeds, Inner-CV early-stopping leakage, polluted/objective-blind Cemetery, and lack of selection-bias-adjusted promotion + live capital protection.

**Solution Architecture (Strict 3-Phase Execution Order)**:
- **Phase 1 — Domain Methodology Repair (`E-59A`, `E-59B`, `E-59C`)**: Fix all verified code-vs-design bugs in M3, M2, and M1 engines + `FeatureEngineer` + rebuild clean causal matrix `v2.7_domain_clean`.
- **Phase 2 — Independent Backtest vs Random Gate (`E-59D`)**: Before running ANY Cloud Train, rigorously backtest repaired **M1, M2, M3 (both pure domain rules and clean single-stage ML)** across 2 separate regimes (`2016–2022` vs `2023–2026`) against `>= 2,000` Monte Carlo / Permutation random baselines under real **`offline`** payout (`match2: 115/400`, `top2: 10/700`). Only streams proving genuine lift over random (`GO`) proceed to Cloud Train; streams remaining random-equivalent (`NO-GO`) are refined or held at `NO_TRADE` — never operating a random-equivalent module.
- **Phase 3 — Zero-Hardcode ML Pipeline, Clean-Slate Reset & Live Protection (`E-591..E-596`, `E-598..E-599`)**: Direct Single-Stage 100-number architecture, zero hardcoded `5x/10x` weights or `thr` seeds, leak-free Inner CV (`df_inner_es`), continuous `min_daily_z_margin` selective abstention (`n_active_days >= 60`), 60-day Blind Holdout Vault, Versioned Cemetery v2 + clean reset, selection-bias-aware Promotion Gate (`roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`), and Live Capital Protection (`NO_TRADE` default + CUSUM/SPRT kill-switch).

### 1.2 Tóm Tắt Nghiệp Vụ (Vietnamese — Dành cho Hội Đồng & Vận Hành)
- **Nguyên tắc tối thượng:** *"Một module chỉ ngang chọn ngẫu nhiên thì KHÔNG ĐƯỢC PHÉP vận hành."* Tuy nhiên, không được vội kết luận phương pháp M1/M2/M3 vô hiệu khi **bản thân code thực thi đang mắc hàng loạt bug làm méo/hủy tín hiệu gốc**.
- **Lộ trình 3 Giai đoạn bắt buộc (không nhảy cóc):**
  1. **Giai đoạn 1 (Sửa tận gốc thuật toán & đặc trưng M1, M2, M3):** Khôi phục đúng 100% nguyên tắc thiết kế của M3 (Hà Đồ chuẩn, sub-role, confluence, rolling win-rate, Quẻ Biến/Hỗ, Kinh Dịch toàn dải), M2 (khôi phục 14 Chính Tinh Tử Vi `majorStars`, per-number Sinh/Khắc × Can-Chi ngày, Kỳ Môn 9 cung/Không Vong/Mã Tinh), và M1 (ánh xạ MN/MT theo từng số `00..99`, bổ sung Nhịp/Động lượng/Cầu G1-ĐB, khóa biên `regime_dim_8` + `StandardScaler` trước PCA 5D, bỏ `is_in_news`).
  2. **Giai đoạn 2 (Backtest kiểm chứng vượt trội so với chọn ngẫu nhiên):** Chạy backtest độc lập trên ma trận mới `v2.7_domain_clean` (2 giai đoạn tách biệt `2016–2022` & `2023–2026`, bảng giá `offline`) so sánh trực diện **Domain thuần + Clean ML** với **2,000 lần chọn ngẫu nhiên**. Dựa vào bảng kết quả backtest thực nghiệm này để chốt danh sách luồng `GO` và tinh chỉnh tiếp (nếu cần) trước khi đốt GPU Cloud.
  3. **Giai đoạn 3 (Hoàn thiện Pipeline ML không hardcode + Reset Trí nhớ + Bảo vệ vốn Live):** Bỏ toàn bộ mốc hardcode, vá Inner-CV leakage, bật Selective Abstention `min_daily_z_margin`, Blind Holdout 60 ngày, reset sạch Nghĩa trang/Optuna DB, gắn cổng phong Champion chống chọn-lọc-may-mắn (`roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`) và chốt chặn bảo vệ vốn Live (`CUSUM/SPRT`).

---

## 2. Sơ Đồ Luồng Thực Thi (Execution Pipeline)

```mermaid
flowchart LR
    P1["PHASE 1: Domain Repair\nT-59-D1 (M3) + T-59-D2 (M2) + T-59-D3 (M1)\n-> T-59-D4 Rebuild v2.7_domain_clean"] --> P2["PHASE 2: Backtest vs Random Gate\nT-59-B1 backtest_domain_vs_random.py\n(2016-22 vs 2023-26 | 2,000x Random Null)"]
    P2 -->|"Luồng GO\n(Vượt trội ngẫu nhiên)"| P3["PHASE 3: Zero-Hardcode ML & Protection\nT-59-01..11, T-59-13, T-59-14\n-> T-59-12 Local Benchmark & Cloud 6L1"]
    P2 -->|"Luồng NO-GO\n(Ngang ngẫu nhiên)"| REF["Dừng đốt GPU / Giữ NO_TRADE\nTinh chỉnh thêm quy tắc Domain trước khi train"]
```

---

## 3. Danh Mục Epics Đầy Đủ (10 Epics — 3 Giai Đoạn)

| Giai đoạn | Epic ID | Tên Epic | Priority | Effort | Bằng chứng / Vấn đề giải quyết |
|---|---|---|---|---|---|
| **Phase 1** | **E-59A** | M3 Autoregressive VLTK Domain Repair | **P0** | M (1.0d) | Sửa bảng Hà Đồ sai ở `wuxing_engine.py`, giữ nguyên sub-role (`Bong_Duong`/`Dau_Cuoi`...), thêm `m3_confluence_count` & `m3_hit_rate_7d/30d`, Quẻ Biến/Hỗ `meihua_engine.py`, sửa 16 số mù (`66..69, 76..79, 86..89, 96..99`) ở `iching_engine.py` |
| **Phase 1** | **E-59B** | M2 Astro/Bazi/Qimen/Ziwei Domain Repair | **P0** | M (1.0d) | Sửa bug `major_stars`→`majorStars` (khôi phục 14 Chính Tinh Tử Vi từ `0` cột), chuyển Ngũ Hành số × Can-Chi Ngày & per-number `Sinh/Khắc` (hết tự triệt tiêu 5 user), khai thác 9 cung/Không Vong/Mã Tinh từ 12.6KB Kỳ Môn |
| **Phase 1** | **E-59C** | M1 Statistical/Cycle/Bleed-Over & Regime Repair | **P0** | M (1.0d) | Chuyển 40 cột MN/MT date-constant → 6 cột ánh xạ theo số `00..99` (additive, giữ cột legacy), bổ sung Nhịp về (`nhip_*`), Động lượng (`freq_14/60/ratio`), Cầu G1/ĐB, log-clip `regime_dim_8` (`3.24e+14`), xóa `is_in_news` chết |
| **Phase 2** | **E-59D** | Independent Domain & ML Backtest vs Random Gate | **P0** | S (0.5d) | Backtest đối chứng 6 luồng (`M1/M2/M3 × match2/top2`) trước & sau sửa domain trên 2 giai đoạn `2016–22` vs `2023–26` so với `2,000` lần chọn ngẫu nhiên (offline `115/400`, `10/700`) → báo cáo `GO / REFINE / NO-GO` |
| **Phase 3** | **E-591** | Centralized `offline` Payout Resolution & Parity | P0 | S (0.5d) | `resolve_payout_mode(default="offline")` + lưu `payout_mode/cost/payout` vào `*_threshold.json` |
| **Phase 3** | **E-592** | Zero-Hardcode Direct Single-Stage 100-Number ML | P0 | S (0.5d) | Tắt Hierarchical `00..49`/`50..99` mặc định trên `match2`, giữ multi-hit `match_2_hits` cho `DailyRanker`, xóa toàn bộ hạt giống `thr` hardcode |
| **Phase 3** | **E-593** | Causal Feature Hygiene, Zero `5x/10x`, Scaled PCA & `cs_z_*` | P0 | M (1.0d) | Bỏ trọng số thủ công `5x/10x` (trả `1.0`), lọc `std=0` & loại `date-constant` khỏi nhánh Ranking trên Train, `StandardScaler` trước PCA 5D, thêm `cs_z_*` đồng bộ `ModelInference` |
| **Phase 3** | **E-594** | Leak-Free Inner CV, Selective Abstention & 60d Vault | P1 | M (1.0d) | Tách `df_inner_es` (15% cuối `df_inner_tr`) làm `eval_set`, xóa warm-start chéo fold ở `trainer_match3.py`, gene `min_daily_z_margin ∈ [0.0..2.5]` (`n_active_days >= 60`), mặc định `CPCV_VAULT_DAYS = 60` |
| **Phase 3** | **E-595** | Versioned Cemetery v2, Clean-Slate Reset & Focused `match2` Config | P1 | S (0.5d) | `CemeteryAwareSampler` v2 (`s59_v27_offline_single_stage`, `objective_mode`, `d=0.05`, Outer-only log), `reset_ml_memory.py`, khóa `autotrain_config.json` tập trung luồng `GO` (`m1/m2/m3_match2`, dừng đốt GPU 2D `top2`) |
| **Phase 3** | **E-598/599/596** | Selection-Bias Promotion Gate, Live Guard & TDD Gate | P0 | M (1.5d) | `roi_lcb > 0` hiệu chỉnh số ứng viên + `DSR >= 0.95` + `p_perm < 0.05` + Vault 60d + Recency-aware check; Live `NO_TRADE` mặc định + Grandfathering 3 Champion cũ + CUSUM/SPRT kill-switch; TDD 100% ACs + `taxonomy_guard` + Cloud ZIP `< 50MB` target (`< 500MB` cap) |
| **Phase 2.5–3** | **E-59G** | Live Optimization, Regime/Drift Wiring & 3-Tier Periodic Retrain (v5.2) | **P0** | M (1.5d) | `T-59-B2` Exploratory Re-Audit v2; `T-59-15` đồng bộ `B1_RegimeRadar` + sửa crash `M1Match2DriftSentinel` → `UnifiedDriftMonitor` + Graduated Throttle `1.0x/0.5x/0x`; `T-59-16` Retrain 3 tầng (14d + Drift RED), `MonthlyVaultRotator (60d)`, Exponential Time-Decay, bỏ cột `year` |
| **Phase 3** | **E-59H** | Portfolio Effectiveness, P0 Live Safety Fixes, 3-Tier UI/Telegram & Master Docs Sync (v5.3) | **P0** | M (1.5d) | `T-59-17` vá bug `a_allocator` thiếu `'LOSE'`, vá `B2_Calibrator` lọc `NO_TRADE` + dynamic weight, nâng cấp `PF_MB_pa3/x2/x7` (`m3_match2` trong `pa_current`, tôn trọng L1 `NO_TRADE`, `resolve_payout_mode()`, Throttle-at-1HD, Primary Vehicle); `T-59-18` API/UI/Telegram Visibility (ADR-006); `T-59-19` đồng bộ Tài liệu Master & Config |

---

## 4. Chi Tiết Yêu Cầu & Acceptance Criteria (Giai Đoạn 1 & 2 — Phần Mới Trọng Tâm)

### Epic E-59A: Sửa Tận Gốc Domain Module M3 (Autoregressive VLTK)
- **US-59A**: Là nhà nghiên cứu, tôi muốn cả 5 engine M3 tuân thủ đúng nguyên tắc toán học/huyền học trong tài liệu thiết kế và `FeatureEngineer` giữ nguyên toàn bộ thông tin vai trò, độ đồng thuận, và phong độ lịch sử của M3.
- **Acceptance Criteria**:
  - [ ] **AC-RC-D01 (`wuxing_engine.py`)**: Sửa `WuxingEngine.ELEMENT_MAP` về đúng chuẩn Hà Đồ (`1,6 → Thủy`, `2,7 → Hỏa`, `3,8 → Mộc`, `4,9 → Kim`, `5,0 → Thổ`) thống nhất 100% với `BaziTimeEngine.ELEMENT_NUMBERS`.
  - [ ] **AC-RC-D02 (`meihua_engine.py` & `iching_engine.py`)**:
    - `MeihuaEngine`: Sửa `TRIGRAM_NUMBERS` (hiện trùng: `16/61` ở Càn+Khảm, `27/72` ở Đoài+Ly, `38/83` ở Chấn+Tốn, `05/50` ở Tốn+Cấn+Khôn; 78/100 số không thuộc quái nào) cho khớp Ngũ Hành Bát Quái; bổ sung **Quẻ Biến** (đổi hào động `moving_line` trên 6 hào) và **Quẻ Hỗ** với tag sub-role riêng (`Que_Bien`, `Que_Ho`).
    - `IchingEngine`: Bổ sung ánh xạ để phủ đủ 100 số `00..99` (hiện không bao giờ sinh 16 số `66..69, 76..79, 86..89, 96..99` vì hexagram chỉ `00..63` và số lộn có đuôi `<= 6`).
  - [ ] **AC-RC-D03 (`feature_engineer.py` M3 Rich Signals)**:
    - Tách riêng từng **sub-role** quan trọng của M3 thành cột độc lập (ít nhất: `m3_WX_Bong_Duong`, `m3_WX_Bong_Duong_Lon`, `m3_WX_Bong_Dominant`, `m3_LS_Dau_Cuoi`, `m3_LS_Ghep_Tam`, `m3_LS_Lien_Ke`, `m3_MH_Ghep_Que`, `m3_MH_Que_Bien`, `m3_IC_Que_Chinh`, `m3_IC_So_Lon_Chinh`) — không gộp rác vào tín hiệu tốt!
    - Thêm **`m3_confluence_count`** (số engine M3 khác nhau cùng chọn con số đó trong ngày T) và **`m3_subrole_confluence_count`**.
    - Thêm **Rolling Win-Rate nhân quả (`T-1..T-7` và `T-1..T-30`)** cho từng engine M3 đọc từ `hit_count` đã đối soát trong `table_vltk_signals.parquet` (Zero Leakage — tuyệt đối không dùng `hit_count` ngày T), hoàn tất Sprint 18 Task 2.1.
  - [ ] **AC-RC-D04 (M3 History Refresh)**: Chạy lại `generate_vltk_history.py` + `settle_vltk_signals.py` + `export_to_parquet.py` để làm mới toàn bộ 10 năm `table_vltk_signals.parquet` không còn dòng quá khứ mang `hit_count = -1`.

### Epic E-59B: Sửa Tận Gốc Domain Module M2 (Bát Tự, Kỳ Môn, Tử Vi & Personal VLTK)
- **US-59B**: Là nhà nghiên cứu, tôi muốn khôi phục 100% dữ liệu Tử Vi, Kỳ Môn 9 cung và mối quan hệ Sinh/Khắc ở cấp độ **từng con số `00..99`** thay vì bị mất key JSON hoặc tự triệt tiêu qua 5 user mô phỏng.
- **Acceptance Criteria**:
  - [ ] **AC-RC-D05 (Khôi phục 14 Chính Tinh Tử Vi)**: Sửa [`feature_engineer.py:379-397`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py#L379-L397) đọc cả `majorStars` (camelCase từ iztro) lẫn `major_stars`, bóc đúng tên sao từ dict `star["name"]` và ánh xạ thành nhóm đặc trưng Tử Vi sạch (không để `0` cột `ziwei_*` như hiện tại).
  - [ ] **AC-RC-D06 (Per-Number Ngũ Hành × Can-Chi Ngày & Per-Number Sinh/Khắc)**:
    - Tạo nhóm đặc trưng **phụ thuộc trực tiếp con số `00..99`** cho M2: Ngũ Hành Hà Đồ của chính con số (`num_element`) đối chiếu với `bazi_day_element`, `bazi_month_element` (Tiết Khí) → sinh các cờ per-number `m2_num_rel_day_binhhoa`, `m2_num_rel_day_sinhnhap`, `m2_num_rel_day_sinhxuat`, `m2_num_rel_day_khacnhap`, `m2_num_rel_day_khacxuat` (phương sai nội ngày > 0, không bị triệt tiêu bởi 5 user!).
    - Với `BZ-Personal` / `QM-Personal`: bóc `rel` của từng số trong `signal_list` dict thay vì vứt bỏ; sửa lỗi ghi đè `rel` tại [`bz_personal_engine.py:75,104`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vltk/bz_personal_engine.py#L75) và lỗi `PALACE_ELEMENTS.get("0")` tại [`qm_personal_engine.py:28`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vltk/qm_personal_engine.py#L28).
  - [ ] **AC-RC-D07 (Khai thác 12.6KB Kỳ Môn Độn Giáp)**: Nâng cấp [`bazi_qimen_builder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_builders/bazi_qimen_builder.py) & [`qm_time_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vltk/qm_time_engine.py) trích xuất `zhiFuGong`, `zhiShiGong`, `kongWangGong`, `maStar`, `dunType` và ánh xạ thành cờ **per-number** theo Cửu Cung Lạc Thư (`m2_qm_in_zhifu_palace`, `m2_qm_in_zhishi_palace`, `m2_qm_in_kongwang`, `m2_qm_is_mastar_pair`) cho từng số `00..99`.

### Epic E-59C: Sửa Tận Gốc Domain Module M1 (Thống Kê, Nhịp, Cầu, MN/MT Bleed-Over & Regime)
- **US-59C**: Là nhà nghiên cứu, tôi muốn M1 sở hữu đầy đủ đặc trưng Nhịp, Động lượng, Cầu rơi G1/ĐB, MN/MT bleed-over ánh xạ chuẩn theo từng con số và vector Regime không nổ biên độ.
- **Acceptance Criteria**:
  - [ ] **AC-RC-D08 (Per-Number MN/MT Bleed-Over & Gộp Đủ Tỉnh)**:
    - Sửa [`feature_engineer.py:269,295`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py#L269) — **BỎ HẠNG MỤC NÀY (v5)**: bảng `daily_draws_mn/mt` lưu `province='ALL'` (1 dòng/ngày, đã gộp tỉnh) nên không có lỗi ghi đè tỉnh.
    - Bổ sung (additive) **6 cột ánh xạ trực tiếp theo từng số `00..99`** bên cạnh 40 cột legacy `mn_dau_0..9` / `mt_duoi_0..9` (không xóa khỏi schema legacy): `mn_head_for_num`, `mn_tail_for_num`, `mt_head_for_num`, `mt_tail_for_num`, `mn_exact_hit_num`, `mt_exact_hit_num` (giữ strict causal `date_lag1` chống leakage).
  - [ ] **AC-RC-D09 (Bổ sung Nhịp, Động Lượng Đa Khung & Cầu G1)**:
    - Tính strictly causal từ `history_buffer` (T-1 trở về trước): `nhip_mean` (nhịp về trung bình 90d), `nhip_std`, `nhip_zscore = (gan - nhip_mean) / (nhip_std + 1.0)`, `freq_14`, `freq_60`, `freq_ratio_7_30 = (freq_7 / 7) / (freq_30 / 30 + 1e-4)`, `is_g1_drop`, `is_g1_shadow_pos`, `is_g1_shadow_neg`.
    - Loại `is_in_news` (chết 100%, `event_feature_cache` rỗng) khỏi `selected_features` của schema mới `v2.7`; vẫn giữ trong schema legacy `v2.6` cho Champion cũ.
  - [ ] **AC-RC-D10 (Khóa Biên `regime_dim_8` & Rebuild `v2.7_domain_clean`)**:
    - Sửa [`market_regime_builder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_builders/market_regime_builder.py) nén log/clip `regime_dim_8` (`np.sign(x) * np.log1p(np.abs(x))`) và `regime_dim_11` sao cho mọi `regime_dim_0..15` có biên độ hữu hạn, không còn giá trị `3.24e+14`.
    - Cập nhật `SCHEMA_VERSION = "v2.7_domain_clean"` trong [`src/data/feature_cache.py`](file:///e:/GrowMindset/Dinh%20so/src/data/feature_cache.py) và rebuild cache sạch + chạy `leakage_scan.py` PASS 6/6.

### Epic E-59D: Backtest Đối Chứng Độc Lập M1, M2, M3 So Với Chọn Ngẫu Nhiên (Cổng Quyết Định Phase 2)
- **US-59D**: Là nhà nghiên cứu, sau khi sửa sạch bug/gap domain của M1, M2, M3, tôi muốn chạy bài backtest đối chứng đầy đủ trên dữ liệu 10 năm (`2016–2022` vs `2023–2026`, bảng giá `offline`) so với 2,000 lần chọn ngẫu nhiên để khẳng định dứt khoát module nào thực sự vượt trội ngẫu nhiên, module nào cần tinh chỉnh tiếp hoặc loại bỏ.
- **Acceptance Criteria**:
  - [ ] **AC-RC-B01 (`src/scripts/backtest_domain_vs_random.py`)**: Chạy độc lập 3 lớp trên ma trận mới `v2.7_domain_clean` (bảng giá `offline`: `match2 115/400`, `top2 10/700`):
    1. **Lớp 1 — Pure Domain Rules**: Đánh giá từng tín hiệu/quy tắc lõi của M1 (Nhịp, Động lượng, Shadow, Bleed-Over), M2 (Tử Vi, Ngũ Hành số × Can-Chi, Kỳ Môn 9 cung), M3 (Hà Đồ chuẩn `Bong_Duong`, `Dau_Cuoi`, `Que_Bien`, `m3_confluence >= 3`).
    2. **Lớp 2 — Clean Single-Stage Walk-Forward ML**: Đánh giá từng trong 6 luồng (`m1/m2/m3 × match2/top2`) bằng mô hình Single-Stage sạch (trên `v2.7_domain_clean` vs `v2.6_causal` cũ để đo trực tiếp **mức cải thiện Trước vs Sau sửa domain**!).
    3. **Lớp 3 — Random Null Benchmark (`>= 2,000` lần Monte Carlo / Permutation cùng số lệnh/ngày)**: Tính chính xác `Hit Rate`, `Lift vs Random (%)`, `ROI offline (%)`, `z_vs_random`, `z_vs_breakeven`, `p_perm`, và **tính nhất quán 2 giai đoạn (`2016–2022` vs `2023–2026`)**.
  - [ ] **AC-RC-B02 (Báo cáo Quyết định `GO / REFINE / NO-GO`)**: Xuất báo cáo chuẩn Dockit tại `docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md` phân hạng rõ từng trong 6 luồng:
    - **`GO`**: `p_perm < 0.05`, vượt trội chọn ngẫu nhiên ở cả 2 giai đoạn (`2016–22` & `2023–26`) → đưa vào `selected_models` đẩy Cloud Train.
    - **`REFINE`**: Có tín hiệu ở sub-feature nhưng bị nhiễu kéo tụt → chỉ rõ cột cần cắt/tinh chỉnh thêm.
    - **`NO-GO`**: Đã sửa sạch 100% bug domain mà vẫn ngang chọn ngẫu nhiên → dừng đốt GPU & khóa `NO_TRADE` cho luồng đó.

---

## 5. Chi Tiết Yêu Cầu & Acceptance Criteria (Giai Đoạn 3 — Kế Thừa Nguyên Vẹn `/grill-me` + Review v3)

### 5.1 Quyết Định Kiến Trúc Đã Chốt Qua `/grill-me` + Hiệu Chỉnh v5.2/v5.3 (Hợp Nhất Duy Nhất)
1. **Payout Mode (`offline` ĐÃ KHÓA BỞI CHỦ VỐN — 23k/80k, BE 28.75%):** Vận hành thực tế và sát hạch thống nhất 100% theo bảng giá `offline` (`match2 115/400`, `top2 10/700`, `combo2 50/500`) qua helper duy nhất `resolve_payout_mode(default="offline")` (đọc `explicit_mode` → `DINHSO_PAYOUT_MODE` → `config/evolution_engine.yaml#payout_mode` → `"offline"`), áp dụng xuyên suốt **Trainers → PortfolioSpec → GradingEngine → RealityGapEvaluator → Telegram** và lưu vào `*_threshold.json`.
2. **Phạm vi Luồng (Hợp nhất v5.2/v5.3):** Phase 1–2 kiểm chứng đủ cả 6 luồng L1, nhưng từ Phase 3 trở đi **tập trung 100% GPU Cloud Train và vốn thực chiến vào các luồng `match2` đạt `GO` (`m1_match2`, `m3_match2`, `m2_match2`) + Danh mục giao thoa `PF_MB_pa3 / x2 / x7`**. Dừng đốt GPU mặc định cho 2D `top2` (`m1/m2/m3_top2`); tách riêng mọi nghiên cứu `top2` sang luồng 3D/1000-số (`m4_top2`).
3. **Luồng Sát Hạch 1 Chuẩn Duy Nhất:** `ML → Stitched 5-Fold WFO (DSR >= 0.95 & roi_lcb > 0 & p_perm < 0.05 & Recency Consistency 2023-26 > 0) → Blind Holdout 60 ngày gần nhất (Vault >= 0) → Sandbox 30/60d RealityGapEvaluator → Phong Champion`.
4. **Zero-Hardcode ML Discovery & Cạnh Tranh Công Bằng Họ Mô Hình (Hợp nhất v5.2):** Bỏ phân đôi `00..49`/`50..99` (`HierarchicalStreamTrainer`), bỏ trọng số thủ công `5x/10x`, bỏ toàn bộ hạt giống `thr` cố định (`97/99`, `96/99`), bỏ cột `year`. Cho Optuna cạnh tranh công bằng giữa **`XGBClassifier(binary:logistic, max_depth=2..4)`** (giữ đặc trưng ngữ cảnh ngày + xác suất toàn cục cho Sniper `p_abs`) và **`DailyRanker(rank:ndcg/rank:pairwise)`** (loại cột date-constant).
5. **Feature Hygiene, Causal Pruning & Scaled PCA:** Lọc toán học chỉ trên Train (`std < 1e-12`, loại `date-constant` khỏi nhánh Ranking, giữ ở Binary kết hợp **Univariate/Gain Top-K Pruning** chống loãng SNR `v2.7`), `StandardScaler` + clip `[-10, 10]` trước PCA 5D, bổ sung `cs_z_*` nội ngày đồng bộ Train ↔ Inference.
6. **Leak-Free Inner CV, Selective Abstention & Exponential Time-Decay:** Tách `df_inner_es` (15% cuối `df_inner_tr`) cho `eval_set`, thêm gene liên tục `min_daily_z_margin ∈ [0.0..2.5]` (`n_active_days >= 60`), thêm `sample_decay_half_life_days ∈ [365, 730, 1095, inf]`, mặc định `CPCV_VAULT_DAYS = 60`.
7. **Cemetery v2, Reset Trí Nhớ Sạch & Bảo Vệ Vốn 3 Tầng:** Nâng cấp `CemeteryAwareSampler` v2 (`s59_v27_offline_single_stage`, `objective_mode`, `d=0.05`, miễn prune warm-start, chỉ log Outer Gate); `reset_ml_memory.py`; **Grandfathering Policy** cho 3 Champion cũ đang lãi kèm `UnifiedDriftMonitor (CUSUM/SPRT)` + Graduated Throttle (`1.0x/0.5x/0x`) + 3-Tier Observability (API/UI/Telegram).

### 5.2 User Stories & Acceptance Criteria Chi Tiết (E-591 .. E-599)

#### Epic E-591: Centralized `offline` Payout Resolution & Metadata Parity
- **US-591**: Là nhà nghiên cứu, tôi muốn pipeline đọc `payout_mode` tập trung qua helper chuẩn (mặc định `offline`) và ghi đủ thông số giá vé/trả thưởng vào Champion metadata để Train–Audit–Serve khớp tuyệt đối.
  - [ ] **AC-RC-001**: [`src/strategy/evolutionary_gym.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/evolutionary_gym.py) cung cấp `resolve_payout_mode(explicit_mode=None)` đọc theo thứ tự: `explicit_mode` → `DINHSO_PAYOUT_MODE` → `config/evolution_engine.yaml#payout_mode` → mặc định `"offline"`. `config/evolution_engine.yaml` ghi rõ `payout_mode: "offline"`.
  - [ ] **AC-RC-002**: `BaseStreamTrainer`, `ComboMetaTrainer`, `AllocatorTrainer` dùng `resolve_payout_mode()` thay vì hardcode `"offline"`, đồng thời ghi `payout_mode`, `cost_per_bet`, `win_payout` vào `*_threshold.json` và `gate_metrics`.
  - [ ] **AC-RC-003**: Gọi trực tiếp `get_payout_config("MB", "offline")` hoặc `"online"` tương thích ngược 100%.

#### Epic E-592: Zero-Hardcode Direct Single-Stage 100-Number Architecture
- **US-592**: Là nhà nghiên cứu, tôi muốn cả 6 luồng chạy Direct Single-Stage trên toàn bộ 100 số `00..99` (bỏ tầng Macro 50/50 nhiễu và bỏ hạt giống `thr` hardcode) để Optuna tự do hình thành bộ tham số tối ưu.
  - [ ] **AC-RC-004**: `HierarchicalStreamTrainer.__init__` mặc định `self.is_hierarchical = False` cho cả `match2` và `top2`; chỉ bật lại nếu `DINHSO_ENABLE_HIERARCHICAL_MATCH2=1`. Giữ nguyên `HierarchicalWrapper` cho bundle `.joblib` cũ.
  - [ ] **AC-RC-005**: `BaseStreamTrainer._fit_and_predict_inner_fold()` & `train()` giữ nhãn multi-hit thô `match_2_hits` (`0, 1, 2, 3+`) cho `match2` `DailyRanker` (`ndcg@5`) và `is_top_2` cho `top2` `DailyRanker` (`ndcg@10`).
  - [ ] **AC-RC-006**: Xóa toàn bộ khối enqueue hạt giống `thr` hardcode (`(97, 99)` cho `match2` và `(96, 99)` cho `top2`) trong `BaseStreamTrainer.run_infinite_loop()` — giữ toàn miền tự do `[0..99]`.

#### Epic E-593: Causal Feature Hygiene, Zero `5x/10x` Weights, Scaled PCA & `cs_z_*`
- **US-593**: Là nhà nghiên cứu, tôi muốn bỏ trọng số thủ công `5x/10x` và lọc cột `std=0` / `date-constant` hoàn toàn trên tập Train để cây nông không lãng phí nút chia.
  - [ ] **AC-RC-007**: `BaseStreamTrainer._fit_feature_hygiene(X_train, dates_train)` tính **chỉ trên Train**: xóa cột `std < 1e-12` và ghi nhận `self._date_constant_cols` (các cột có within-day std `< 1e-12`).
  - [ ] **AC-RC-008**: `_compute_module_feature_weights(columns)` trả về trọng số đồng đều `1.0` (bỏ toàn bộ hardcode `5x`/`10x`); khi chạy Ranking (`rank_ndcg`/`rank_pairwise`), loại bỏ hoàn toàn các cột thuộc `self._date_constant_cols` trước khi fit/predict (giữ nguyên ở nhánh Binary).
  - [ ] **AC-RC-009**: Lưu `selected_features` và `date_constant_cols` vào `*_preprocessing.json`; `ModelInference` tái dựng khớp 100% thứ tự cột.
- **US-594**: Là nhà nghiên cứu, tôi muốn PCA 5D được chuẩn hóa trước bằng `StandardScaler` và bổ sung đặc trưng z-score nội ngày `cs_z_*`.
  - [ ] **AC-RC-010**: [`VectorGeneEncoder.fit_transform()`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vector_gene_encoder.py) chuẩn hóa `StandardScaler` (chỉ trên Train) + clip `[-10.0, 10.0]` rồi mới `PCA(n_components=5)`; `transform()` kiểm tra `getattr(self, "scaler", None)` để tương thích ngược `.pkl` cũ.
  - [ ] **AC-RC-011**: `_append_cross_sectional_day_features(df, X)` tạo đặc trưng z-score nội ngày `cs_z_*` (100% causal trong ngày T, zero cross-day lookahead) dùng chung tại `BaseStreamTrainer` và `ModelInference`.

#### Epic E-594: Leak-Free Inner CV, ML Selective Abstention & 60d Blind Holdout
- **US-595**: Là nhà nghiên cứu, tôi muốn triệt tiêu rò rỉ early-stopping trong `_inner_cv()` và rò rỉ warm-start chéo fold ở `trainer_match3.py`.
  - [ ] **AC-RC-012**: Trong `BaseStreamTrainer._inner_cv()`, cắt `15%` cuối (`15–30` ngày) của `df_inner_tr` làm `df_inner_es` truyền vào `eval_set`; `df_inner_val` hoàn toàn sạch khi dự báo và tính `fitness`.
  - [ ] **AC-RC-013**: `TrainerMatch3.train()` xóa nhánh `fit_params['xgb_model'] = existing_model.get_booster()`.
- **US-596**: Là nhà nghiên cứu, tôi muốn ML tự học biên độ tự tin để đứng ngoài ngày tín hiệu phẳng và áp dụng Blind Holdout 60 ngày gần nhất đúng thiết kế.
  - [ ] **AC-RC-014**: `_select_daily_mask_by_thr_pct(day_preds, thr_pct, min_z_margin=0.0)` tính `daily_z = (max(day_preds) - median(day_preds)) / (std(day_preds) + 1e-9)`; nếu `min_z_margin > 0` và `daily_z < min_z_margin` thì đứng ngoài (`PASS`). Optuna gợi ý `min_daily_z_margin ∈ [0.0, 2.5]` — không hardcode `%` coverage, chỉ yêu cầu tối thiểu `n_active_days >= 60` trên Stitched WFO để DSR hợp lệ thống kê; đồng bộ 100% trong `threshold.json` và `ModelInference`.
  - [ ] **AC-RC-015**: Chỉnh mặc định `CPCV_VAULT_DAYS` trong `BaseStreamTrainer` về `"60"` ngày gần nhất (vẫn cho phép override qua biến môi trường `CPCV_VAULT_DAYS`).

#### Epic E-595: Versioned Cemetery v2, Clean-Slate Reset & Cloud Config
- **US-597**: Là người vận hành MLOps, tôi muốn Nghĩa trang phân tách theo `rule_version` & `objective_mode` và có script archive/reset sạch trí nhớ lỗi thời trước chu kỳ train mới.
  - [ ] **AC-RC-016**: `CemeteryAwareSampler` gắn `CURRENT_RULE_VERSION = "s59_v27_offline_single_stage"`, chỉ lọc bản ghi trùng `rule_version` & `objective_mode`, mặc định `CEMETERY_DISTANCE_THRESHOLD = "0.05"`, miễn prune warm-start trial, và chỉ ghi cemetery từ Outer/Stitched Gate (không ghi nhiễu từ Fold-1 Inner CV).
  - [ ] **AC-RC-017**: Tạo [`src/scripts/reset_ml_memory.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/reset_ml_memory.py) (`--dry-run` / `--execute`) archive `cache/evolution_cemetery.jsonl` và `models/optuna_wfo_*.db` vào `.abi_cache/tmp/ml_memory_archive_<timestamp>/` rồi reset sạch; tuyệt đối bảo vệ `models_champion/`, `dinhso.db`, `cache/holdout_results.json`. Cập nhật `autotrain_config.json#cloud_train.selected_models` theo các luồng đạt `GO` ở `T-59-B1` (hỗ trợ đầy đủ tới 6 luồng kể cả `m2_top2`).

#### Epic E-596: TDD Verification & Pre-Cloud Packaging Gate
- **US-598**: Là trưởng nhóm QA, tôi muốn toàn bộ ACs có test tự động, giữ tương thích 3 Champion cũ, Taxonomy Guard `[PASS]` và Cloud ZIP `< 500MB`.
  - [ ] **AC-RC-018**: `tests/unit/test_sprint59_root_cause_remediation.py` + `test_ml_forensic_remediation_v2.py`, `test_vector_gene_encoder.py`, `test_inner_cv_purged.py`, `test_base_stream_trainer.py` PASS `100%`.
  - [ ] **AC-RC-019**: `ml_inference_runner --dry-run` PASS; `tools/taxonomy_guard.py --no-heal` PASS; `dinhso_core.zip < 500MB` (`BAD_CHAMP = 0`).

#### Epic E-598: Selection-Bias-Aware Promotion Gate (Kế thừa Review v3)
- **US-600**: Là nhà vận hành, tôi muốn Champion chỉ được phong khi bằng chứng thống kê vượt qua yếu tố chọn-lọc-may-mắn giữa nhiều ứng viên.
  - [ ] **AC-RC-023**: Gate tính `roi_lcb = mean_roi_stitched - z_alpha * SE` với `z_alpha` hiệu chỉnh theo số ứng viên đã thử (Bonferroni/DSR), yêu cầu `roi_lcb > 0` **và** `DSR >= 0.95`.
  - [ ] **AC-RC-024**: Vault 60d là điều kiện **cần** (`pnl_vault >= 0`, `max_dd` trong giới hạn), không thay thế cho `roi_lcb`; báo cáo bắt buộc ghi `vault_power` (xác suất chiến lược ngẫu nhiên qua Vault 60d ≈ `39%`).
  - [ ] **AC-RC-025**: Permutation test xáo trộn nhãn `>= 200` lần cho top-1 ứng viên; chỉ phong Champion khi `p_perm < 0.05`.
  - [ ] **AC-RC-026**: Mọi ngưỡng gate đọc tập trung từ `config/evolution_engine.yaml#promotion_gate` và lưu đủ vào `*_threshold.json` (`promotion_evidence`).

#### Epic E-599: Live Capital Protection (Kế thừa Review v3)
- **US-601**: Là chủ vốn, tôi muốn hệ thống mặc định đứng ngoài khi thiếu bằng chứng và tự động ngắt Champion khi kết quả thực tế xấu đi.
  - [ ] **AC-RC-027**: `ModelInference` và [`PromotionGate`](file:///e:/GrowMindset/Dinh%20so/src/mlops/promotion_gate.py) mặc định chặn/`NO_TRADE` nếu Champion mới thiếu `promotion_evidence` (`roi_lcb`, `p_perm`, `vault_power`) trong `*_threshold.json` hoặc `daily_z < min_daily_z_margin`, đồng thời đồng bộ [`RealityGapEvaluator`](file:///e:/GrowMindset/Dinh%20so/src/strategy/reality_gap_evaluator.py) (Sandbox 30/60/90d) đọc đúng `feature_schema_version`, `selected_features`, `min_daily_z_margin`, `VectorGeneEncoder` (có `scaler`) — giữ tương thích ngược 3 Champion cũ.
  - [ ] **AC-RC-028**: Tích hợp kill-switch CUSUM/SPRT trực tiếp vào hạ tầng [`quarantine_failed_champions.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/quarantine_failed_champions.py) & [`PromotionService`](file:///e:/GrowMindset/Dinh%20so/src/mlops/promotion_service.py) (`_activation.json`) — không tạo file rời rạc; khi PnL live lệch xấu vượt ngưỡng → tự động cách ly (`SUSPENDED`/quarantine) và ghi cảnh báo.
  - [ ] **AC-RC-029**: Vốn phân bổ mỗi ngày bị chặn bởi `max_daily_stake_pct` và Kelly phân số lấy từ gene `kelly_fraction` của Champion; `A_Allocator` cộng dồn không vượt trần danh mục.
  - [ ] **AC-RC-030**: Báo cáo live hằng ngày so sánh PnL thực với phân phối kỳ vọng của Champion (`z_live`); lệch `< -2` trong 30 ngày kích hoạt cảnh báo Telegram.

---

## 6. Critical Use Cases (Đầy Đủ 5 Use Cases: Phase 1 → Phase 2 → Phase 3)

### UC-59A: Sửa Tận Gốc Domain M1/M2/M3 & Rebuild Ma Trận `v2.7_domain_clean`
1. Sửa 3 engine M3 (`wuxing_engine`, `meihua_engine`, `iching_engine`), chạy lại `generate_vltk_history.py` + `settle_vltk_signals.py` + `export_to_parquet.py`.
2. Sửa lỗi `majorStars`, per-number Ngũ Hành × Can-Chi, per-number `rel` Sinh/Khắc & Kỳ Môn 9 cung cho M2; sửa per-number MN/MT (6 cột), Nhịp về, Cầu G1, log-clip `regime_dim_8` cho M1 trong `feature_engineer.py`.
3. Nâng `SCHEMA_VERSION = "v2.7_domain_clean"`, rebuild cache 10 năm và xác nhận `leakage_scan.py` PASS 6/6.

### UC-59B: Backtest Đối Chứng Độc Lập M1/M2/M3 So Với Chọn Ngẫu Nhiên
1. Chạy `src/scripts/backtest_domain_vs_random.py --streams all --n-perm 2000` trên ma trận `v2.7_domain_clean` (bảng giá `offline`).
2. So sánh Pure Domain Rules + Clean Single-Stage ML (`v2.7` vs `v2.6`) với phân phối Null 2,000 lần chọn ngẫu nhiên trên 2 giai đoạn `2016–2022` và `2023–2026`.
3. Xuất báo cáo `docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md` phân hạng `GO / REFINE / NO-GO` cho cả 6 luồng; chỉ các luồng `GO` mới được đưa sang Giai đoạn 3 & Cloud Train.

### UC-591: Chu Trình Huấn Luyện Sạch Không Hardcode (Luồng `GO` — OFFLINE — Vault 60d)
1. Operator chạy `reset_ml_memory.py --execute` (archive cemetery & Optuna DB cũ).
2. Trainer đọc `resolve_payout_mode()` → `"offline"`, `CPCV_VAULT_DAYS=60`, chạy Direct Single-Stage 100 số cho các luồng `GO`.
3. Tại từng Inner Split và Outer Fold, `prepare_data(fit_encoders=True)` chạy lọc `std=0`, loại `date-constant` khỏi nhánh Ranking, thêm `cs_z_*`, chuẩn hóa `StandardScaler + PCA(5)`, và trọng số feature đồng đều `1.0`.
4. `_inner_cv()` tách `df_inner_es` khỏi `df_inner_tr` để `df_inner_val` hoàn toàn sạch; Optuna tự do khám phá `thr_pct ∈ [0..99]` và `min_daily_z_margin ∈ [0.0..2.5]` không có hạt giống hardcode.
5. Ứng viên vượt Stitched 5-Fold WFO (`DSR >= 0.95`, `roi_lcb > 0`, `p_perm < 0.05`, `n_active_days >= 60`, `kelly_pnl > 0`) và Pre-Vault 60d Blind Holdout (`pnl_vault >= 0`) được phong Champion kèm đủ manifest & `promotion_evidence`.

### UC-592: Suy Luận Live Đồng Bộ 100% & Bảo Vệ Vốn (Train–Serve Parity)
1. `ModelInference` load Champion mới (`.pkl`/`.json`) + `*_preprocessing.json` + `*_threshold.json`, kiểm tra `promotion_evidence` và trạng thái `SUSPENDED` từ `live_guard.py`.
2. Tính `cs_z_*` nội ngày T, áp `encode_maps`, lọc đúng `selected_features`, transform `VectorGeneEncoder` (tự nhận diện có/không `scaler`).
3. Kiểm tra `p_abs` và `min_daily_z_margin`: nếu biên độ Z ngày T `< min_daily_z_margin` thì ghi `PASS (LOW_CONVICTION)`; giới hạn vốn theo `max_daily_stake_pct` & Kelly phân số.

### UC-593: Reset Trí Nhớ ML An Toàn (`reset_ml_memory.py`)
1. Archive `cache/evolution_cemetery.jsonl` và `models/optuna_wfo_*.db` sang `.abi_cache/tmp/ml_memory_archive_<timestamp>/` kèm manifest tổng hợp để rollback khi cần.
2. Tạo file cemetery rỗng mới, xác nhận `models_champion/`, `dinhso.db`, `cache/holdout_results.json` bất biến 100% (`sha256` không đổi).

---

## 7. Non-Functional Requirements (NFRs)

- **NFR-P01 (Latency)**: Thời gian `prepare_data()` (bao gồm lọc feature hygiene + `cs_z_*` + Scaled PCA) trên `376,700` dòng `< 3.0s`; Inference 100 số ngày T giữ nguyên SLA `< 200ms`.
- **NFR-R01 (Zero Leakage)**: `StandardScaler`, `PCA`, `zero-variance filter`, `date-constant mask`, `m3_hit_rate_7d/30d`, `nhip_*`, và `df_inner_es` bắt buộc chỉ dùng dữ liệu quá khứ strictly causal (`< T`, trước `embargo_cutoff` và `vault_cutoff`).
- **NFR-C01 (Backward Compatibility)**: 100% các Champion cũ (`MB_m1_match2_win_572_0205`, `MB_m3_match2_win_207_0421`, `MB_m3_match2_win_215_0120`) tiếp tục load và chạy `--dry-run` không lỗi.
- **NFR-S01 (Cloud Payload & Taxonomy)**: `dinhso_core.zip < 500MB`, `0` file `.jsonl`/`.db`/`>50MB` từ `models_champion/`, và `tools/taxonomy_guard.py --no-heal` trả `[PASS]`.

---

## 8. Bằng Chứng Thực Nghiệm Baseline & Quản Trị Rủi Ro (Kế Thừa Council Review v3)

### 8.1 Số Liệu Đối Chứng Baseline Trước Khi Sửa Domain (`v2.6_causal`, OFFLINE `match2 115/400`)

| # | Phát hiện (đo trên `v2.6_causal` trước sửa domain) | Số liệu thực nghiệm | Tác động thiết kế vào Plan v4 |
|---|---|---|---|
| **F1** | Heuristic đơn giản trên `v2.6_causal` không lãi bền | 6 feature × 2 chiều: ROI `-17.7% .. +0.8%` (`freq_30(+)` `+0.79%` kỳ 2023–26 nhưng `-2.54%` kỳ 2016–22) | Bắt buộc sửa tận gốc Domain M1/M2/M3 (Phase 1) trước khi kết luận, sau đó kiểm chứng lại bằng `T-59-B1` (Phase 2). |
| **F2** | Phương sai may rủi chọn-lọc rất lớn | Chọn ngẫu nhiên 2023–26 (`1,408` ngày): ROI TB `-6.34%`, độ lệch `4.79%`, p95 `+1.53%`, max `+9.19%` (~10% chiến lược ngẫu nhiên vẫn dương trên 4 năm) | Promotion Gate phải hiệu chỉnh multiple-testing (`roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`) chứ không chỉ kiểm tra `PnL > 0`. |
| **F3** | Sức kiểm định thống kê của Vault 60 ngày thấp | Độ lệch ROI 60d ≈ `23%` → xác suất chiến lược ngẫu nhiên qua `Vault >= 0` ≈ `39%` | Giữ Vault 60d làm kiểm tra mù bắt buộc theo thiết kế, kết hợp `roi_lcb` trên Stitched 8Y + permutation test + kill-switch live làm lớp bảo vệ chính. |
| **F4** | 3 Champion cũ lãi ngắn hạn do tập trung 5 số nóng | `m1_match2_572`: 27/68 lần thắng (`39.7%`), 72% lệnh dồn vào 5 số (`75,93,91,94,99`); tương quan tần suất theo số `<=2022` vs `>=2023` là `-0.0850` | Tuyệt đối không tin OOS ngắn hạn; áp dụng Live Guard (`CUSUM/SPRT`, `z_live`) theo dõi liên tục sau phong hạng. |
| **F5** | [GIẢ THUYẾT, chưa đạt ý nghĩa sau hiệu chỉnh đa phép thử — xem 10.1/10.2] Tín hiệu domain M3 bị `FeatureEngineer` cũ làm méo | `WuxingEngine` dùng bảng sai khiến `Bong_Dominant` (`0.2644`) kéo tụt `Bong_Duong`/`Bong_Duong_Lon` (`0.2877`/`0.2889`, dương cả 2 kỳ); `m3_confluence >= 3` đạt `0.2911` (`top2 1.49%`); `LS:Dau_Cuoi` đạt `top2 1.60%` | Ưu tiên số 1 cho `T-59-D1` (sửa bảng Hà Đồ, tách sub-role, thêm `m3_confluence_count` & rolling WR) và đo lại ở `T-59-B1`. |

### 8.2 Rủi Ro & Biện Pháp Giảm Thiểu

| Rủi ro | Mức độ | Biện pháp giảm thiểu |
|---|---|---|
| Sau khi sửa sạch bug M1/M2/M3, vẫn có luồng không vượt trội chọn ngẫu nhiên ở bảng `offline` (`-6.1%` / `-30%`) | Cao | Cổng `T-59-B1` (Phase 2) phân loại minh bạch `GO / REFINE / NO-GO`: luồng `NO-GO` dừng đốt GPU & giữ `NO_TRADE` — tuyệt đối không vận hành module ngang ngẫu nhiên. |
| Tắt `HierarchicalStreamTrainer` và xóa hạt giống `thr` hardcode làm lệch assertion trong test cũ | Trung bình | Cập nhật có chủ đích tại `T-59-11` kèm test xác minh opt-in flag `DINHSO_ENABLE_HIERARCHICAL_MATCH2=1` và backward-compat `HierarchicalWrapper`. |
| `min_daily_z_margin` quá cao dẫn đến ít ngày giao dịch, làm méo Sharpe/DSR | Cao | Khóa điều kiện thống kê `n_active_days >= 60` trên Stitched WFO + `roi_lcb` trừ sai số chuẩn `SE` theo đúng `n_active_days`. |

---

## 9. Bảng Tác Vụ Chi Tiết Theo Đúng Thứ Tự Thực Thi (26 Tasks — Đầy Đủ v5.3)

| Thứ tự | Task ID | Phase | File đích | Thay đổi kỹ thuật cụ thể | Lệnh kiểm chứng |
|---:|---|---|---|---|---|
| 0 | **T-59-D0** | Phase 1 | `docs/analysis/features/sprint59-bug-ledger.md`, `config/evolution_engine.yaml` | Đối soát sổ bug M1/M2/M3 (`FIXED`/`OPEN`/`OBSOLETE`) và ghi `design_freeze.design_cutoff_date = "2026-09-25"` trước khi sửa code (xem 10.3, 10.5). **[DONE]** | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_domain_fixes.py -k design_cutoff` |
| 1 | **T-59-D1** | Phase 1 | `wuxing_engine.py`, `meihua_engine.py`, `iching_engine.py`, `feature_engineer.py` | Sửa bảng Hà Đồ M3, thêm Quẻ Biến/Hỗ, sửa ánh xạ Kinh Dịch 00..99, giữ sub-role M3 + `m3_confluence_count` + `m3_hit_rate_7d/30d`, chạy lại `generate_vltk_history` + `settle` + `export_to_parquet`. **[DONE]** | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_domain_fixes.py -k M3DomainRepair` |
| 2 | **T-59-D2** | Phase 1 | `feature_engineer.py`, `bz_personal_engine.py`, `qm_personal_engine.py`, `qm_time_engine.py`, `bazi_qimen_builder.py` | Sửa `major_stars`→`majorStars` (khôi phục 14 Chính Tinh Tử Vi), thêm đặc trưng per-number Ngũ Hành số × Can-Chi Ngày & per-number `rel` Sinh/Khắc, khai thác 9 cung/Không Vong/Mã Tinh Kỳ Môn 12.6KB. **[DONE]** | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_domain_fixes.py -k M2DomainRepair` |
| 3 | **T-59-D3** | Phase 1 | `lottery_tech_builder.py`, `market_regime_builder.py`, `feature_engineer.py` | Chuyển 40 cột MN/MT date-constant → 6 cột ánh xạ theo số `00..99` (additive, giữ 40 cột legacy), thêm `nhip_mean/std/zscore`, `freq_14/60/ratio`, Cầu G1, log-clip `regime_dim_8`, bỏ cột chết `is_in_news`. **[DONE]** | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_domain_fixes.py -k M1DomainRepair` |
| 4 | **T-59-D4** | Phase 1 | `src/data/feature_cache.py`, `src/scripts/leakage_scan.py` | Nâng `SCHEMA_VERSION = "v2.7_domain_clean"`, rebuild cache 10 năm sạch, chạy `leakage_scan.py` xác nhận 6/6 PASS & 0 cột nổ biên độ / 0 cột chết. **[DONE]** | `.\.venv\Scripts\python.exe -m src.scripts.leakage_scan` |
| 5 | **T-59-B1** | **Phase 2** | `src/scripts/backtest_domain_vs_random.py`, `docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md` | **BACKTEST ĐỐI CHỨNG NGẪU NHIÊN (pre-registered, Holm/FDR, MDE, `design_cutoff_date`):** So sánh M1/M2/M3 (`v2.7` vs `v2.6` vs `2,000` lần chọn ngẫu nhiên) trên 2 kỳ `2016–22` & `2023–26` (offline `115/400` & `10/700`). **[DONE]** | `.\.venv\Scripts\python.exe src/scripts/backtest_domain_vs_random.py --streams all --n-perm 2000` |
| 6 | **T-59-B2** | **Phase 2.5 (Exploratory Re-Audit v2)** | `src/scripts/backtest_domain_vs_random.py`, `docs/analysis/features/m1-m2-m3-domain-backtest-vs-random.md` | **Backtest Khám phá v2 (khóa `design_cutoff_date=2026-09-25`, sửa 5 lỗi/bias của B1):** Encode đủ 10 cột phân loại, Expanding Yearly WFO (retrain từng năm, embargo 30d), so sánh `XGBClassifier(binary:logistic, depth=2)` vs `DailyRanker`, lọc ngày tự tin `p_abs` (`All/Top50%/Top25%`), test đặc trưng gọn (`pruned`) & giao thoa `M1 ∩ M3`, xuất `OFFLINE` (chính) kèm `ONLINE` (tham chiếu). | `.\.venv\Scripts\python.exe src/scripts/backtest_domain_vs_random.py --streams all --mode expanding_wfo --n-perm 2000` |
| 7 | **T-59-01** | Phase 3 | `config/evolution_engine.yaml`, `src/strategy/evolutionary_gym.py` | Khóa `payout_mode: "offline"` trong config và cung cấp `resolve_payout_mode(default="offline")` duy nhất. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k payout` |
| 8 | **T-59-02** | Phase 3 | `base_stream_trainer.py`, `trainer_combo_meta.py`, `trainer_a_allocator.py`, `portfolio_spec.py`, `grading_engine.py` | Thay toàn bộ hardcode `"offline"`/`23000`/`80000` bằng `resolve_payout_mode()` & `get_payout_config()`, lưu `payout_mode/cost/payout` vào `*_threshold.json` (đồng bộ 100% Train–Portfolio–Grading). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k payout_parity` |
| 9 | **T-59-03** | Phase 3 | `hierarchical_trainer.py`, `base_stream_trainer.py` | Tắt Hierarchical mặc định (`match2` Single-Stage 100 số), hỗ trợ multi-hit `match_2_hits` trên `DailyRanker`, xóa toàn bộ hạt giống `thr` hardcode, mở cạnh tranh công bằng `binary:logistic (depth=2..4)` vs `rank_ndcg/rank_pairwise`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k single_stage` |
| 10 | **T-59-04** | Phase 3 | `src/strategy/vector_gene_encoder.py` | Thêm `StandardScaler` + clip `[-10, 10]` trước PCA 5D (backward-compat `.pkl` cũ). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_vector_gene_encoder.py tests/unit/test_sprint59_root_cause_remediation.py -k pca` |
| 11 | **T-59-05** | Phase 3 | `base_stream_trainer.py`, `model_inference.py` | Bỏ hardcode `5x/10x` (trả `1.0`), bỏ cột `year`, lọc `std < 1e-12`, loại `date-constant` khỏi nhánh Ranking trên Train + **Causal Top-K Feature Pruning** cho nhánh Binary, đồng bộ `selected_features` manifest. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k hygiene` |
| 12 | **T-59-06** | Phase 3 | `base_stream_trainer.py`, `model_inference.py` | Thêm `_append_cross_sectional_day_features()` tạo `cs_z_*` nội ngày T đồng bộ Train–Inference. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k cross_sectional` |
| 13 | **T-59-07** | Phase 3 | `base_stream_trainer.py`, `trainer_match3.py` | Tách `df_inner_es` (15% cuối `df_inner_tr`) làm `eval_set` để `df_inner_val` sạch; bỏ warm-start booster chéo fold ở `trainer_match3.py`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_inner_cv_purged.py tests/unit/test_sprint59_root_cause_remediation.py -k leak_free` |
| 14 | **T-59-08** | Phase 3 | `base_stream_trainer.py`, `model_inference.py` | Thêm gene `min_daily_z_margin ∈ [0.0..2.5]` (`n_active_days >= 60`, không hardcode `%` coverage) đồng bộ `ModelInference`; mặc định `CPCV_VAULT_DAYS = 60`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k abstention` |
| 15 | **T-59-09** | Phase 3 | `base_stream_trainer.py` | `CemeteryAwareSampler` v2 (`s59_v27_offline_single_stage`, `objective_mode`, `d=0.05`, miễn prune warm-start, chỉ log Outer Gate). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k cemetery` |
| 16 | **T-59-10** | Phase 3 | `src/scripts/reset_ml_memory.py`, `autotrain_config.json`, `config/trade_champions.json` | Tạo & chạy `reset_ml_memory.py` archive + reset sạch `evolution_cemetery.jsonl` & local `optuna_wfo_*.db`; cập nhật `autotrain_config.json` chỉ chạy các luồng `match2` đạt `GO` từ `T-59-B2` (bỏ 2D `top2`), dọn `m1_combo2`/`m3_combo2` đã quarantine khỏi `trade_champions.json`. | `.\.venv\Scripts\python.exe src/scripts/reset_ml_memory.py --dry-run` |
| 17 | **T-59-13** | Phase 3 | `base_stream_trainer.py`, `config/evolution_engine.yaml` | Selection-Bias-Aware Promotion Gate: `roi_lcb > 0` (có hỗ trợ Recency Consistency `2023–26 > 0` tương thích Time-Decay), `DSR >= 0.95`, permutation test `p_perm < 0.05`, Vault 60d + ghi `promotion_evidence` & `calibration_weight`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k promotion_gate` |
| 18 | **T-59-14** | Phase 3 | `src/strategy/reality_gap_evaluator.py`, `src/mlops/promotion_gate.py`, `src/scripts/quarantine_failed_champions.py`, `src/pipeline/model_inference.py` | Đồng bộ chuỗi Sandbox 30/60d → PromotionGate → Quarantine: hỗ trợ `v2.7`/`min_daily_z_margin`/`promotion_evidence`, chính sách **Grandfathering** cho 3 Champion cũ đang lãi, tích hợp `cusum_kill_switch` & `z_live` vào `quarantine_failed_champions.py`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k live_guard` |
| 19 | **T-59-15** | **Phase 3 (v5.2 - Shift/Regime)** | `src/scripts/run_b1_radar.py`, `src/strategy/a_allocator.py`, `src/strategy/m1_match2_drift_sentinel.py`, `src/dinhso_engine.py`, `src/strategy/portfolio/portfolio_executor.py` | Đồng bộ `B1_RegimeRadar` ghi cả `cache/system_state.json` & `cache/regime_state_latest.json`; sửa crash `AttributeError` tại `m1_match2_drift_job` (`check_all` + đọc `table_model_signals` thật) thành **UnifiedDriftMonitor** (CUSUM/SPRT/`z_live`/PSI cho `m1/m2/m3_match2` & `PF_MB_pa3/x2/x7`); gắn nhãn `SHADOW_SKIPPED` cho `Top2SniperDriftSentinel`; nối **Graduated Throttle (`1.0x / 0.5x / 0x`)** vào `A_Allocator` & `PortfolioExecutor`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k regime_drift` |
| 20 | **T-59-16** | **Phase 3 (v5.2 - Periodic Retrain)** | `src/dinhso_engine.py`, `src/data/vault_rotator.py`, `src/strategy/trainers/base_stream_trainer.py`, `autotrain_config.json`, `config/evolution_engine.yaml` | Kiến trúc **Retrain 3 Tầng**: đổi `cloud_train` sang chu kỳ **14 ngày + Drift-Triggered (`cooldown=7d`)**; đấu nối `MonthlyVaultRotator` (`vault_days=60`, refit Scaled PCA snapshot); thêm **Exponential Time-Decay Sample Weight** (`sample_decay_half_life_days ∈ [365, 730, 1095, inf]`). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k periodic_retrain` |
| 21 | **T-59-17** | **Phase 3 (v5.3 - Live Trade Hardening)** | `src/strategy/a_allocator.py`, `src/strategy/b2_calibrator.py`, `src/strategy/portfolio/portfolio_spec.py`, `src/strategy/portfolio/portfolio_executor.py`, `models_champion/PF_MB_*_portfolio.json` | **Vá 2 bug P0 Live + Nâng cấp Portfolio thực chiến:** (1) Thêm `'LOSE'` vào SQL `_compute_recent_drawdown_pct()` trong `a_allocator.py:148`; (2) Loại `NO_TRADE` khỏi `B2_Calibrator.fit()` & đọc `calibration_weight` động từ `*_threshold.json`; (3) Nối `m3_match2` vào `pa_current()` (`PF_MB_pa3`), tôn trọng trạng thái L1 `NO_TRADE/LOW_CONVICTION` trong `PortfolioExecutor`, áp quy tắc **Throttle-at-1HD** (YELLOW lọc giao thoa `M1 ∩ M3` hoặc giảm `>= 2 HĐ → 1 HĐ`) và chỉ định **`PF_MB_pa3` là Primary Live Execution Vehicle** (trần tổng phơi nhiễm liên-danh mục). | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k portfolio_live_safety` |
| 22 | **T-59-18** | **Phase 3 (v5.3 - 3-Tier Observability)** | `src/dinhso_engine.py`, `src/frontend_app/src/components/Overview.jsx`, `src/frontend_app/src/components/AutoTrainManager.jsx`, `src/pipeline/notifications.py` | **Đáp ứng chuẩn ADR-006 (Backend + API + UI) & PRD `REQ-F-004`:** Expose `unified_drift`, `graduated_throttle`, `payout_mode`, `retrain_policy` qua `GET /api/system/defenses`, `GET /api/confidence-status`, `GET /api/portfolio/status`; hiển thị Badge Throttle/Drift/Payout trên `Overview.jsx` & lịch Retrain 14d trên `AutoTrainManager.jsx`; cập nhật bản tin Telegram hiển thị Throttle (`GREEN/YELLOW/RED`), Hệ số vốn (`1.0x/0.5x/0x`), `OFFLINE` và lý do `NO_TRADE`. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k observability && npm --prefix src/frontend_app run build` |
| 23 | **T-59-11** | Phase 3 | `tests/unit/test_sprint59_root_cause_remediation.py`, `tests/unit/test_ml_forensic_remediation_v2.py` | Hoàn thiện bộ TDD 100% ACs (Phase 1 + 2 + 2.5 + 3 gồm `E-59G`, `E-59H`) & đồng bộ assertion `is_hierarchical`/seeds cũ. | `.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py tests/unit/test_ml_forensic_remediation_v2.py` |
| 24 | **T-59-19** | **Phase 3 (v5.3 - Docs Sync)** | `docs/architecture/system-architecture.md`, `docs/sop/system-operations-sop.md`, `docs/planning/prd.md` | Cập nhật Tài liệu Master lên chuẩn hiện hành (Vault 60d, Retrain 3 tầng 14d, port `:8888`, `PF_MB_pa3/x2/x7`, `UnifiedDriftMonitor`, `Graduated Throttle`, `OFFLINE` SSoT; backup trước khi dọn đoạn trùng lặp ở `prd.md`). | `.\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal` |
| 25 | **T-59-12** | Phase 3 — Final Gate | `src/scripts/ml_inference_runner.py`, `tools/taxonomy_guard.py`, `src/mlops/hub_client.py` | Final Gate (`/qa-pro` 10 tầng): dry-run inference tương thích 3 Champion cũ + schema `v2.7`, `taxonomy_guard --no-heal` `[PASS]`, Cloud ZIP `< 50MB` target (`< 500MB` hard cap, `BAD_CHAMP = 0`) → Đẩy Cloud Train **chỉ cho các luồng `match2` đạt `GO` ở `T-59-B2`**. | `.\.venv\Scripts\python.exe -m src.scripts.ml_inference_runner --dry-run --force && .\.venv\Scripts\python.exe tools/taxonomy_guard.py --no-heal` |


---

## 10. Council Review v5 — Chỉnh Sửa & Bổ Sung Sau Rà Soát Chéo Plan ↔ Code ↔ Dữ Liệu (2026-11-24T22:45)

> **Metadata**: Mục này sửa 7 nhận định sai hoặc chưa kiểm chứng của v4 và bổ sung 6 hạng mục còn thiếu. Số liệu đo trực tiếp trên `dinhso.db`, `models_champion/*.json` và `requirement-contract.json`.

### 10.1 Đính chính (v4 nói sai hoặc chưa kiểm chứng)

| # | Nhận định v4 | Kết quả kiểm chứng v5 | Xử lý |
|---|---|---|---|
| C1 | `IchingEngine` "mù 15% nhóm 67..99" | Thực tế **16 số** không bao giờ được sinh: `66..69, 76..79, 86..89, 96..99` (hexagram chỉ `00..63`, số lộn có đuôi `<= 6`). Cụm "parity khóa chẵn" không có bằng chứng nên đã bỏ | Sửa `AC-RC-D02` và bảng epic |
| C2 | `MeihuaEngine` chỉ thiếu Quẻ Biến/Hỗ | Còn **trùng bảng số**: `16/61` (Càn+Khảm), `27/72` (Đoài+Ly), `38/83` (Chấn+Tốn), `05/50` (Tốn+Cấn+Khôn); **78/100 số không thuộc quái nào** | Bổ sung vào `AC-RC-D02` |
| C3 | "MN/MT bị ghi đè tỉnh, cần gộp đủ tỉnh" (`AC-RC-D08`) | Sai: `daily_draws_mn/mt` có `province='ALL'`, 1 dòng/ngày (đã gộp). Không có lỗi ghi đè | Bỏ hạng mục, giữ phần ánh xạ per-number |
| C4 | F5: `Bong_Duong` và `confluence>=3` là tín hiệu "dương ở cả 2 kỳ" | Chỉ là **giả thuyết**: khoảng 50 phép thử, z cao nhất `+2.09`, ngưỡng Bonferroni `3.29` → chưa sub-role nào đạt. Ngoài ra `Bong_Duong` dùng bảng `BONG_DUONG`, không dùng `ELEMENT_MAP`, nên sửa `ELEMENT_MAP` chỉ ảnh hưởng `Bong_Dominant` | Gắn nhãn giả thuyết; đưa vào danh sách pre-registered (10.2) |
| C5 | Phase 1 "thay 40 cột MN/MT, bỏ `is_in_news`" | Sẽ **làm hỏng cả 3 Champion cũ**: mỗi model dùng **41 cột** thuộc nhóm này (`mn_*`, `mt_*`, `is_in_news`) | Chuyển sang additive + schema versioning (10.4) |
| C6 | `E-597` / `AC-RC-020..022` (edge feasibility) | v4 đã xóa khỏi Plan và `task.md` nhưng **contract vẫn còn `FEAT-RC-597`** → `/qa-pro` L8/L9 sẽ FAIL | Gộp MDE vào `T-59-B1`, sửa contract trỏ về `backtest_domain_vs_random.py` |
| C7 | Dùng các báo cáo forensic cũ (M2-1, M3-1: dữ liệu VLTK đứt 143 ngày) | Đã lỗi thời: `table_vltk_signals.parquet` hiện phủ tới `2026-11-24`, chỉ còn 5 dòng chưa đối soát (đúng cho ngày hôm nay) | Cần sổ đối soát bug (`T-59-D0`) để khỏi sửa lại việc đã xong |

### 10.2 Giao Thức Thống Kê Cho Phase 2 (bổ sung bắt buộc)

**(a) Sức kiểm định (MDE)** — hit-rate tối thiểu để `roi_lcb > 0` (offline, một phía 95%):

| Cửa sổ | `match2` k=1 | `match2` k=3 | `top2` k=1 | `top2` k=3 |
|---|---|---|---|---|
| 10 năm (3,767 ngày) | `>= 30.14%` (+11.6%) | `>= 29.55%` (+9.5%) | `>= 1.70%` (+70%) | `>= 1.58%` (+58%) |
| 2016–22 (2,400 ngày) | `>= 30.50%` (+12.9%) | `>= 29.76%` (+10.2%) | `>= 1.76%` (+76%) | `>= 1.62%` (+62%) |
| 2023–26 (1,408 ngày) | `>= 31.03%` (+14.9%) | `>= 30.07%` (+11.4%) | `>= 1.86%` (+86%) | `>= 1.68%` (+68%) |
| Vault 60 ngày | `>= 39.8%` (+47%) | `>= 35.1%` (+30%) | `>= 3.54%` (+254%) | `>= 2.65%` (+165%) |

Hệ quả:
1. Muốn lãi bền dưới `offline`, `match2` cần vượt ngẫu nhiên **+9.5% đến +14.9% tương đối** (từ `27.00%` lên `29.55%..31.03%`). Riêng **`top2` (`10/700`, 1 ăn 70)**: tỷ lệ thắng/số thực tế chỉ cần **`1.47%..1.79%` (đều dưới `2%`!)**, nhưng vì nền ngẫu nhiên là `1.00%` nên mức tăng **tương đối** cần đạt là **`+47%..+79%`** (nếu chọn dàn vừa `k=10..30` số: tỷ lệ thắng ngày ngẫu nhiên `10%..30%` → cần `15.25%..44.19%`, giảm lift cần thiết từ `+79%` ở `k=1` xuống `+47%..+52%`). Giữ đủ cả 6 luồng (`m1/m2/m3 × match2/top2`) đi qua đo thực nghiệm `T-59-B1` (kể cả `k=1..5` lẫn dàn `k=10..30`).
2. **Vault 60 ngày & Sandbox 30/60 ngày (`RealityGapEvaluator` + `PromotionGate` sẵn có):** Trên 60 ngày, phương sai mẫu rất lớn nên chỉ là **cổng kiểm tra thực chiến bắt buộc** (xác nhận không lỗi Train–Serve Skew & PnL gần nhất dương), PHẢI đứng cùng bằng chứng dài hạn Stitched 8Y (`roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`).
3. **Thống nhất với `VaultGuard` sẵn có:** `design_cutoff_date = 2026-09-25` chính là `vault_cutoff` của cửa sổ `CPCV_VAULT_DAYS = 60` có sẵn — áp dụng chung cho cả bước thiết kế Phase 1–2 (`backtest_domain_vs_random.py`), không đẻ khái niệm tách rời.

**(b) Pre-registration**: trước khi chạy `T-59-B1`, ghi cố định vào `docs/analysis/features/m1-m2-m3-hypotheses.md` danh sách tối đa **12 giả thuyết** (mỗi module tối đa 4 quy tắc, cộng 1 mô hình ML sạch cho mỗi luồng). Không thêm quy tắc sau khi đã xem kết quả.

**(c) Hiệu chỉnh đa phép thử**: p-value hoán vị phải qua **Holm** (hoặc BH-FDR 5%) trên toàn bộ họ giả thuyết. Tiêu chí `GO` = qua Holm **và** `roi_lcb > 0` ở **cả hai** kỳ `2016–22` và `2023–26` **và** cùng dấu.

**(d) Ngân sách feature**: Phase 1 thêm tối đa **30 cột mới** (6 MN/MT, khoảng 9 Nhịp/Động lượng/G1, khoảng 10 sub-role M3, khoảng 5 per-number M2). Cột thêm sau đó phải qua vòng pre-registration mới.

**(e) Time-box**: `REFINE` tối đa **1 vòng** (không quá 2 ngày công); sau đó bắt buộc chốt `GO` hoặc `NO-GO`, tránh dò tham số vô hạn.

### 10.3 Giao Thức Đóng Băng Dữ Liệu (chống rò rỉ do người phân tích)

- Các phiên phân tích đã xem số liệu đến `2026-11-24`, kể cả 60 ngày cuối (ví dụ số `75` đạt `42.35%` trong `Sep–Nov 2026`). Vì vậy 60 ngày này **không còn "mù" đối với việc thiết kế**.
- Quy định: `design_cutoff_date = 2026-09-25`. Mọi quyết định thiết kế, chọn giả thuyết, tinh chỉnh ở Phase 1–2 chỉ dùng dữ liệu `<= design_cutoff_date`. Ghi vào `config/evolution_engine.yaml#design_freeze` và `*_threshold.json`.
- Cửa sổ `2026-09-26 → 2026-11-24` chỉ được mở **một lần** để xác minh cuối; các ngày phát sinh sau `2026-11-24` là dữ liệu mù thật (forward). Báo cáo phong hạng ghi rõ số ngày forward đã tích lũy.

### 10.4 Tương Thích Ngược & Schema Versioning

- Phase 1 chỉ **thêm cột** (additive). Không xóa hay đổi tên `mn_dau_*`, `mt_*`, `is_in_news`, `year`... khỏi schema `legacy_v2.6`.
- Mỗi Champion ghi `feature_schema_version` (`v2.6_causal` hoặc `v2.7_domain_clean`) vào manifest và `*_threshold.json`; `ModelInference` dựng đúng bộ cột theo phiên bản. Champion cũ chạy nguyên trạng cho tới khi bị thay thế.
- Cột chết hoặc nổ biên độ chỉ bị loại ở tầng `selected_features` của Champion mới (đã có ở `AC-RC-009`), không xóa khỏi ma trận chung.

### 10.5 Đối Soát Sổ Bug (trước khi sửa)

- Tạo `docs/analysis/features/sprint59-bug-ledger.md`: đối chiếu toàn bộ bug/gap trong các báo cáo forensic M1/M2/M3 (07–08/11/2026) với trạng thái hiện tại (`FIXED` / `OPEN` / `OBSOLETE`), kèm lệnh kiểm tra làm bằng chứng.
- Chỉ đưa vào `T-59-D1..D3` những mục `OPEN`; ghi rõ mục đã xong (ví dụ dữ liệu VLTK đã tới `2026-11-24`).

### 10.6 Cây Quyết Định Sau Phase 2 & Tiêu Chí Dừng

| Kết quả `T-59-B1` | Hành động |
|---|---|
| Có luồng `GO` | Phase 3 cho luồng đó; Cloud Train với `selected_models` = danh sách `GO` |
| Chỉ có `REFINE` | 1 vòng tinh chỉnh (time-box 2 ngày), chạy lại đúng giả thuyết đã đăng ký |
| Tất cả `NO-GO` | **Không đẩy Cloud Train.** Giữ `NO_TRADE`; báo cáo trung thực cho chủ vốn kèm 3 lựa chọn: (1) nguồn tín hiệu mới, (2) xem lại bảng giá, (3) dừng. Các hạng mục bảo vệ không phụ thuộc Champion mới (`T-59-03..09`, `T-59-13/14`) vẫn có giá trị và được giữ lại |

### 10.7 Acceptance Criteria & Task Bổ Sung

- [ ] **AC-RC-D00**: `docs/analysis/features/sprint59-bug-ledger.md` có trạng thái đối soát và lệnh kiểm tra cho mọi mục; `config/evolution_engine.yaml#design_freeze.design_cutoff_date = "2026-09-25"`.
- [ ] **AC-RC-D11**: Ma trận `v2.7_domain_clean` chứa đủ cột legacy; `feature_schema_version` có trong manifest Champion; 3 Champion cũ chạy `--dry-run` PASS sau Phase 1.
- [ ] **AC-RC-B03**: `backtest_domain_vs_random.py` đọc danh sách giả thuyết đã đăng ký, báo cáo MDE theo cửa sổ, p-value hoán vị đã hiệu chỉnh Holm (`holm_adjust`), và từ chối chạy quy tắc không có trong danh sách.
- [ ] **AC-RC-B04**: Báo cáo ghi `design_cutoff_date`, số ngày forward và kỳ vọng MDE trước khi có kết quả.
- Task mới: **`T-59-D0`** (sổ bug + freeze) chạy trước `T-59-D1`; `T-59-B1` nâng cấp theo `AC-RC-B03/B04`. Ước lượng công sức: **khoảng 10–11 ngày công** (v4 chưa nêu).

### 10.8 Câu Hỏi Cần Chủ Vốn Quyết Định

1. Chấp nhận `design_cutoff_date = 2026-09-25` và coi 60 ngày cuối là cửa sổ xác minh một lần (không còn mù hoàn toàn), kèm tích lũy ngày forward thật?
2. Chấp nhận kỳ vọng trung thực: `top2` gần như chắc chắn `NO-GO` dưới bảng `offline`, còn `match2` cần vượt ngẫu nhiên `+10%..+15%`?

---

## 11. Council Re-Audit v5.2 — Chỉnh Hướng Từ Thực Nghiệm Phase 2, Tối Ưu Live Trade, Vá Shift/Regime & Retrain Định Kỳ (2026-11-25)

> **Metadata**: Cập nhật trực tiếp từ bằng chứng rà soát chéo của Hội đồng `/abi` sau khi chạy `T-59-B1`, kiểm toán 3 Champion active trên 76 ngày OOS tương lai thuần (`2026-09-10 → 2026-11-24`), kiểm toán Live DB (`table_model_signals` & `PF_MB_pa3/x2/x7`), và kiểm toán toàn bộ hệ thống Shift/Regime + Retrain Scheduler hiện hữu.

### 11.1 Bằng Chứng Thực Nghiệm Chỉnh Hướng (Sửa 5 Sai Lầm Của `T-59-B1` v1)

1. **Dữ liệu 10 năm CÓ tín hiệu chuỗi thời gian vượt ngẫu nhiên thật (`Zero-Fit`, `Zero-Leakage`, `0` ngày trùng lặp trong `3,767` kỳ):**
   - 5 đặc trưng thuần nhân quả `T-1` cùng dấu dương ở **cả 2 giai đoạn `P1 (2016–22)` và `P2 (2023–26)`**: `trending_score` (`z = +3.70`, dương `10/11` năm), `m3_WX_Bong_Duong` (`z = +3.13`), `head_freq_7` (`z = +2.54`), `freq_60` (`z = +2.43`), `freq_14/30` (`z = +2.00 / +1.87`).
   - Tổ hợp phẳng 0 tham số (`comp_mom_m3`, `Top-5/ngày`) đạt:
     - `P1 (2016–22, 2,359d)`: `HR = 28.21%` (`z = +2.67`, `p = 0.0070`, `ROI_online = +3.46%`).
     - `P2 (2023–26, 1,348d)`: `HR = 28.47%` (`z = +2.42`, `p = 0.0100`, `ROI_online = +4.40%`).
     - `Tổng 10 năm (3,707d)`: `HR = 28.31%` (**`z = +3.57`, `p = 0.0010`**, **`ROI_online = +3.80%`**, `ROI_offline = -1.54%`); `Vault 60d`: `HR = 28.00%` (`ROI_online = +2.67%`).
   - **Ý nghĩa thiết kế cho Live Trade:** Tín hiệu gốc đã lãi bền dưới bảng `online` (`27.27%` hòa vốn), và chỉ còn thiếu `~0.5%–1.5%` để vượt bền vững ngưỡng `offline` (`28.75%`). Vì vậy mục tiêu tối ưu của ML không phải "tạo phép màu từ số 0", mà là **khuếch đại chọn lọc từ `28.3%` lên `>= 29.5%–31%`** qua 4 đòn bẩy đã kiểm chứng.
2. **5 lỗi của `T-59-B1` v1 phải sửa trong `T-59-B2`:**
   - **L1 (Code Bug):** `pd.api.types.is_numeric_dtype` đã âm thầm xóa mất 10 cột phân loại (`head`, `tail`, `sum_2`, `bazi_*`, `qimen_*`) — đúng nhóm nằm trong Top Gain của Champion thực chiến.
   - **L2 (Lệch họ mô hình):** Chỉ chạy `DailyRanker(rank:ndcg, depth=3)` và loại sạch cột ngữ cảnh ngày; khi chạy lại bằng `XGBClassifier(binary:logistic, depth=2)` (kiến trúc của cả 3 Champion đang lãi) + Expanding Yearly WFO, `M1_v2.6` trên `P1` nhảy từ `27.20% (-5.4%, z=+0.15)` lên **`29.94% (+4.13% off, z=+2.11)`**, và khi lọc `Top 25%` ngày tự tin cao đạt **`32.33% (+12.46% off, z=+2.77)`**.
   - **L3 (Bỏ Sniper Selectivity):** Ép giao dịch 100% số ngày thay vì áp dụng `p_abs` / `min_daily_z_margin` đứng ngoài ngày nhiễu.
   - **L4 (Model tĩnh 4 năm + Nhồi 30 cột chưa lọc):** Nhồi toàn bộ 30 cột mới (kể cả cột nhiễu `nhip_zscore`, `H05..H07`) làm loãng SNR khiến `v2.7` thua `v2.6` → bắt buộc áp dụng **Feature Pruning nhân quả trên Train** (chỉ giữ cột mang thông tin thực, bỏ cột `year` gây nhớ năm).
   - **L5 (Chỉ nhìn đơn luồng `Top-1`):** Thực chiến Live DB (`2026-09-28 → 2026-11-24`) chứng minh tầng danh mục giao thoa **`PF_MB_pa3` (`+4,907,000 đ`, `HR=38.55%`, `z=+4.66`, `ROI=+48.38%`)**, `PF_MB_x2` (`+2,654,000 đ`, `33.81%`), `PF_MB_x7` (`+1,921,000 đ`, `34.73%`) vượt trội hoàn toàn việc chạy đơn lẻ từng model.

### 11.2 Bốn Đòn Bẩy Tối Ưu Hóa Hiệu Quả Live Trade (Cập Nhật Kiến Trúc Phase 3)

1. **Giữ `XGBClassifier(binary:logistic, max_depth=2..4)` cạnh tranh công bằng với `DailyRanker` (`objective_mode` mở cho Optuna):**
   - Với `match2`, `binary:logistic` (`max_depth=2`, `reg_lambda >= 2.0`, `min_child_weight >= 25`) cho phép cây học tương tác `Regime ngày × Momentum số` và xuất xác suất toàn cục để bộ lọc Sniper `p_abs` tách ngày mạnh khỏi ngày nhiễu.
   - Loại bỏ tuyệt đối cột `year` khỏi `get_features()` của Champion mới (ngăn mô hình ghi nhớ năm quá khứ như 3 Champion cũ).
2. **Feature Pruning nhân quả (Chống pha loãng `v2.7`):**
   - Trong `_fit_feature_hygiene()` (chỉ chạy trên tập Train từng fold), ngoài lọc `std < 1e-12`, bổ sung bước **Univariate / Gain Top-K Pruning** (ưu tiên các cụm đặc trưng sạch đã chứng minh + `cs_z_*`, loại các cột `v2.7` không cải thiện Inner CV) để tránh nhồi `> 100` cột nhiễu vào cây nông.
3. **Ưu tiên tuyệt đối `match2` (`m1_match2`, `m3_match2`, `m2_match2`) + Danh mục Giao thoa (`PF_MB_pa3/x2/x7`):**
   - Dừng đốt GPU cho 2D `m1_top2`, `m2_top2`, `m3_top2` mặc định (cần `+50%..+107%` lift, thực chứng `0/791` trials dương ở Cloud Train `2026-11-22` và `0` bằng chứng dương ở `T-59-B1`). Nếu phát triển `top2` sẽ tách riêng sang luồng chuyên biệt 3D/1000-số (`m4_top2` Sniper).
   - Chuẩn hóa đồng bộ giữa luồng L1 live (`m1_match2`, `m3_match2`) và danh mục `PF_MB_pa3/x2/x7` — triệt tiêu lỗi lệch phiên bản model phát tín hiệu đầu tháng 10/2026.
4. **Học thích ứng Shift bằng Exponential Time-Decay Sample Weight:**
   - Bổ sung tham số `sample_decay_half_life_days ∈ [365, 730, 1095, inf]` trong `BaseStreamTrainer` để dữ liệu 1–2 năm gần nhất mang trọng số cao hơn giai đoạn xa (`2016–2018`), giúp model bắt nhịp sự dịch chuyển pha (`P1 → P2 → 2026`) mà không làm mất độ bền thống kê 10 năm.

### 11.3 Kiểm Toán & Vá Toàn Diện Hệ Thống Nhận Diện Shift / Regime (`T-59-15`)

Kiểm toán trực tiếp mã nguồn ngày `2026-11-25` phát hiện **5 lỗ hổng vận hành thực tế** cần vá dứt điểm:

| Thành phần hiện có | Thực trạng kiểm chứng (2026-11-25) | Kế hoạch vá dứt điểm (`T-59-15`) |
|---|---|---|
| `B1_RegimeRadar` (`run_b1_radar.py`) ↔ `A_Allocator` & `PortfolioExecutor` | **Đứt dây tên file:** B1 ghi `cache/system_state.json` (`Chaos, 1.0`), nhưng `a_allocator.py:288` đọc `cache/regime_state_latest.json` (không tồn tại) nên luôn rơi về `NORMAL_REGIME`; `PortfolioExecutor` không đọc B1. | Đồng bộ `B1_RegimeRadar` ghi cả `cache/system_state.json` & `cache/regime_state_latest.json`; nối `A_Allocator` và `PortfolioExecutor` đọc trực tiếp trạng thái Regime để áp dụng **Graduated Throttle**. |
| `M1Match2DriftSentinel` (`dinhso_engine.py:1405-1417`) | **Crash `AttributeError` mỗi tối 20:20:** Gọi `sentinel.check_all(recent_hits=[])` nhưng class không có hàm `check_all` và truyền mảng rỗng `[]`; file `cache/m1_match2_drift_report.json` không tồn tại. | Bổ sung `check_all()`, nối đọc kết quả thực chiến thật từ `table_model_signals` trong `dinhso.db`, hạ `baseline_hitrate` về chuẩn thực tế (`0.305` thay vì `0.38`) và mở rộng thành **UnifiedDriftMonitor** bao phủ `m1/m2/m3_match2` & `PF_MB_pa3/x2/x7`. |
| `B3_CircuitBreaker` (KL + IF) | `audit_logs: []` (chưa từng bật): `D_KL(14d \|\| 365d) > 0.15` chỉ bắt lệch phân phối số biên, **không bắt được Concept Drift** (edge decay trong live). | Giữ B3 làm cầu dao dị thường dữ liệu; bổ sung tầng **Concept Drift (CUSUM/SPRT + `z_live` 30d/60d + PSI xác suất)** trong `UnifiedDriftMonitor` + `quarantine_failed_champions.py`. |
| `Top2SniperDriftSentinel` (`20:15`) | Mù (`sample_size = 0`, `MB_m4_top2` đang `SHADOW`). | Ghi rõ trạng thái `SHADOW_SKIPPED` thay vì báo giả `STABLE`, tránh cảm giác an toàn ảo trên Dashboard. |
| `RegimeRouter` (`src/strategy/regime_router.py`) | **Dead code 100%** (0 file gọi trong toàn `src/`). | Giữ ở chế độ nghiên cứu (không gắn mù vào live để tránh tăng độ phức tạp và overfit trên mẫu chia 3); dùng `regime_dim_0..15` (đã khóa biên) + Graduated Throttle làm cơ chế thích ứng Regime gọn và tin cậy hơn. |

**Cơ chế Giảm Ga Theo Nấc (Graduated Live Throttle — Bảo vệ vốn chủ động khi gặp Shift):**
- **🟢 `GREEN` (`z_live >= -1.0`, `CUSUM < h_warn`, B1 ổn định):** Chạy `1.0x` khối lượng chuẩn.
- **🟡 `YELLOW` (`-2.0 < z_live < -1.0` hoặc `CUSUM >= h_warn` hoặc `B1 == Chaos` kéo dài ≥ 3 ngày):** Tự động hạ **`0.5x` khối lượng**, gửi cảnh báo Telegram và bật cờ `retrain_recommended = true`.
- **🔴 `RED` (`z_live <= -2.0` trên ≥ 30 lệnh, hoặc `CUSUM >= h_kill`, hoặc `DD > 3M` / `10` phiên thua liên tiếp):** Tự động chuyển luồng/Champion sang **`SHADOW / SUSPENDED` (`0x` vốn)** và kích hoạt **Event-Driven Retrain** (qua `CloudDispatchCoordinator`, có `cooldown = 7` ngày chống spam GPU).

### 11.4 Kiến Trúc Retrain Định Kỳ 3 Tầng Cập Nhật Thay Đổi Thị Trường (`T-59-16`)

Kiểm toán cho thấy lịch cũ đang bị nghịch lý: `cloud_train` chạy mù **mỗi ngày lúc `09:00` (`6h/ngày`)** (vừa lãng phí GPU cho 2D `top2`, vừa gây multiple-testing overfit khi chỉ thêm `1/3767` dữ liệu mỗi ngày), trong khi `MonthlyVaultRotator` lại là **dead code** chưa hề được đấu nối và vẫn hardcode `vault_days = 120`.

Plan v5.2 chuẩn hóa thành **Kiến trúc Retrain 3 Tầng**:

| Tầng | Chu kỳ | Phạm vi thực thi | Mục tiêu thích ứng thị trường |
|---|---|---|---|
| **Tầng 1 — Nhanh (Daily Adaptive)** | Hàng ngày `18:40` & `20:20` (`< 30s`, không train lại XGBoost) | `FreshnessGuard` cập nhật `regime_stats_12d_MB.parquet` → `B1_RegimeRadar` ghi đồng bộ 2 file → `CIOConfidenceAdvisor` rà `p_abs` → `UnifiedDriftMonitor` tính `CUSUM/SPRT/z_live/PSI` → cập nhật **Graduated Throttle (`1.0x/0.5x/0x`)**. | Phát hiện Shift & hạ ga tức thì trong 24h; bảo vệ vốn trước khi model kịp lỗ sâu. |
| **Tầng 2 — Trung (Bi-weekly Rolling + Drift-Triggered Cloud Retrain)** | **Định kỳ 14 ngày** (mùng 1 & 15 hàng tháng lúc `09:00`) **HOẶC tự kích hoạt ngay khi Drift chạm `RED`** (`cooldown_days = 7`) | Chạy `MonthlyVaultRotator` (`vault_days = 60` thống nhất, trượt cửa sổ Vault mới nhất, refit `StandardScaler + PCA` snapshot mới) → đẩy Cloud Train **tập trung 100% GPU cho `m1_match2`, `m3_match2`, `m2_match2`** (bật Exponential Time-Decay + Feature Pruning) → **Champion-Challenger Swap** (chỉ thay thế Champion đang live nếu Challenger vượt Stitched WFO `roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`, Vault 60d `>= 0` và Sandbox `RealityGapEvaluator` 30/60d). | Cập nhật trọng số theo chế độ thị trường mới mà không gây overfit do train hàng ngày; đảm bảo Champion luôn tươi (`staleness <= 30–45 ngày`). |
| **Tầng 3 — Chậm (Quarterly Structural Audit)** | Định kỳ **90 ngày** (đầu mỗi quý) | Chạy lại `backtest_domain_vs_random.py --mode expanding_wfo` kiểm tra feature decay, cắt đặc trưng chết, kiểm toán lại tỷ trọng danh mục `PF_MB_pa3 / x2 / x7` và lưu sổ theo dõi forward thật. | Giữ bộ đặc trưng tinh gọn, chống phình chiều dữ liệu theo thời gian. |

### 11.5 Acceptance Criteria Bổ Sung Cho v5.2 (`FEAT-RC-59G`)

- [ ] **AC-RC-B05 (`T-59-B2`)**: `backtest_domain_vs_random.py` sửa bug bỏ rơi 10 cột phân loại, hỗ trợ `--mode expanding_wfo` (retrain hàng năm, embargo 30d), so sánh `XGBClassifier(binary:logistic, depth=2)` vs `DailyRanker`, lọc `p_abs` (`All/Top50%/Top25%`), báo cáo song song `ONLINE` & `OFFLINE` và giao thoa `M1 ∩ M3`.
- [ ] **AC-RC-031 (`T-59-15`)**: `B1_RegimeRadar` ghi đồng bộ `cache/system_state.json` & `cache/regime_state_latest.json`; `M1Match2DriftSentinel.check_all()` tồn tại và đọc `table_model_signals` thật (hết crash `20:20`, tạo được `cache/m1_match2_drift_report.json`); `PortfolioExecutor` & `A_Allocator` áp dụng Graduated Throttle (`1.0x / 0.5x / 0x`).
- [ ] **AC-RC-032 (`T-59-16`)**: `_check_cloud_train_schedule()` hỗ trợ `cadence_days` (mặc định `14` ngày) + `drift_triggered` (cooldown `7` ngày), `autotrain_config.json` tập trung luồng `match2` có tín hiệu thực; `MonthlyVaultRotator` đồng bộ `vault_days = 60`; `BaseStreamTrainer` hỗ trợ `sample_decay_half_life_days` và loại cột `year` khỏi `get_features()`.

---

## 12. Trade-Effective Execution & Project Compliance Hardening (v5.3 Complete — `2026-11-25`)

> **Metadata**: Hoàn thiện các lỗ hổng thực chiến được phát hiện khi đối chiếu trực tiếp Plan v5.2 với mã nguồn vận hành (`portfolio_spec.py`, `portfolio_executor.py`, `a_allocator.py`, `b2_calibrator.py`, `grading_engine.py`, `dinhso_engine.py`, `Overview.jsx`, `AutoTrainManager.jsx`, `notifications.py`) và bộ Tài liệu Master của dự án (`PRD`, `System Architecture`, `Operations SOP`, `QA-Pro v4.0 ADR-006`).
> **Quyết định chủ vốn đã khóa (`2026-11-25`):** Bảng giá giao dịch thực tế = **`OFFLINE`** (`match2: 23,000đ/HĐ — ăn 80,000đ/nháy`, hòa vốn `28.75%`; `top2: 10/700`; `combo2: 50/500`).

### 12.1 Khóa Nhất Quán Bảng Giá `OFFLINE` Toàn Pipeline (`Train → Audit → Portfolio → Grading → Telegram`)
Vì chủ vốn giao dịch thực tế ở bảng giá **`offline`**, toàn bộ hệ thống bắt buộc tối ưu và hạch toán thống nhất dưới một nguồn sự thật duy nhất `resolve_payout_mode(default="offline")`:
1. **Xóa hardcode ẩn ở tầng thực chiến (`T-59-02` mở rộng):**
   - [`src/strategy/portfolio/portfolio_spec.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/portfolio/portfolio_spec.py#L264) (`simulate_pa` & `format_orders_to_grading_targets`): bỏ hardcode `23000.0`/`80000.0`, đọc đơn giá/thưởng động từ `get_payout_config("MB", resolve_payout_mode())` (giá trị `offline` tương đương `23,000đ/HĐ` & `80,000đ/nháy`).
   - [`src/strategy/grading_engine.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/grading_engine.py#L11): `load_payout_config()` gọi `resolve_payout_mode()` làm mặc định thay vì chuỗi tĩnh `"offline"`.
2. **Chiến lược vượt ngưỡng hòa vốn `28.75%` của `OFFLINE`:**
   - Do tín hiệu lõi phẳng 10 năm đạt `28.31%` (`z = +3.57`, gần sát ngưỡng `28.75%`), mục tiêu tối ưu hóa hiệu quả trade dưới `offline` dựa trên **3 đòn bẩy cộng hưởng**:
     1. **Sniper Selectivity (`p_abs` + `min_daily_z_margin`):** Đứng ngoài ngày nhiễu, chỉ vào lệnh Top `25%–60%` ngày có độ tự tin cao (thực nghiệm M1 `Top 25%` đạt `32.33%`, `+12.46%` offline).
     2. **Giao thoa đa não (`M1 ∩ M3` / `PF_MB_pa3 / x2 / x7`):** Tận dụng chênh lệch cấu trúc giữa M1 (thống kê/động lượng) và M3 (VLTK autoregressive) để đẩy hit-rate vượt xa `30%–38%`.
     3. **Bảo toàn vốn chủ động (`Graduated Throttle + CUSUM/SPRT + Circuit Breaker`):** Cắt nhanh khi gặp regime shift thay vì chịu drawdown kéo dài.

### 12.2 Vá 2 Bug P0 Âm Thầm Trong `A_Allocator` & `B2_Calibrator` (`T-59-17`)
Kiểm toán mã nguồn phát hiện 2 lỗi trực tiếp làm hỏng cơ chế quản trị vốn và nắn xác suất:
1. **`A_Allocator` Drawdown Circuit Breaker đang bị mù 100% (`a_allocator.py:148`):**
   - [`grading_engine.py:398`](file:///e:/GrowMindset/Dinh%20so/src/strategy/grading_engine.py#L398) lưu phiên thua với `status = "LOSE"`.
   - Nhưng [`a_allocator.py:148`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py#L148) lại lọc `WHERE status IN ('WIN', 'LOSS', 'HIT', 'MISS')` — bỏ sót `'LOSE'`, khiến `_compute_recent_drawdown_pct()` luôn trả về `0.0`.
   - **Khắc phục:** Đổi query thành `status IN ('WIN', 'LOSE', 'LOSS', 'HIT', 'MISS')` và bổ sung unit test xác minh Drawdown 10%/20%/30% kích hoạt đúng trên bản ghi `'LOSE'` của `grading_engine.py`.
2. **`B2_Calibrator` nhiễm nhãn `NO_TRADE` & hardcode trọng số `w = 3.17` (`b2_calibrator.py:46-126`):**
   - [`b2_calibrator.py:46,55`](file:///e:/GrowMindset/Dinh%20so/src/strategy/b2_calibrator.py#L46-L55) lọc `status != "PENDING"` và gán `1 if status == "WIN" else 0` → mọi ngày `NO_TRADE` bị học nhầm thành thua (`0`), bóp chết xác suất calibrated.
   - Đồng thời `w = 3.17` đang hardcode tĩnh, sai lệch với model `binary:logistic` có `sample_decay` hoặc `DailyRanker`.
   - **Khắc phục:** Chỉ lấy `status IN ('WIN', 'LOSE', 'LOSS')` khi fit `IsotonicRegression`; đọc `calibration_weight` (hoặc `scale_pos_weight` thực tế / `1.0` nếu đã calibrated) từ `*_threshold.json` của Champion trước khi fallback về `3.17`.

### 12.3 Nâng Cấp Hiệu Quả Thực Chiến Tầng Portfolio (`PF_MB_pa3 / x2 / x7`), Quy Tắc Throttle & Chính Sách Chuyển Tiếp (`T-59-17`)
1. **Sửa lỗi bỏ rơi `m3_match2` trong `PF_MB_pa3` (`portfolio_spec.py:189-197`):**
   - Hiện [`PF_MB_pa3_portfolio.json`](file:///e:/GrowMindset/Dinh%20so/models_champion/PF_MB_pa3_portfolio.json#L19-L23) khai báo `m3_match2: LIVE`, nhưng `pa_current()` chỉ đọc `m1` + `m2` (`SHADOW`).
   - **Khắc phục:** Bổ sung nhánh giao thoa `m3_match2` (khi `LIVE`) vào `pa_current()` — ưu tiên boost hợp đồng cho số nằm trong giao thoa `M1 ∩ M3` (và `M2` khi `LIVE`), đồng thời giữ tương thích ngược nếu `m3_match2` ở chế độ `SHADOW`.
2. **Tôn trọng tín hiệu đứng ngoài (`NO_TRADE / LOW_CONVICTION`) từ L1 tại `PortfolioExecutor`:**
   - Khi toàn bộ các nhánh L1 `LIVE` thành phần đều trả `NO_TRADE` (do `p_max < p_abs` hoặc `daily_z < min_daily_z_margin`), `PortfolioExecutor.execute_inference()` bắt buộc trả **`status = "NO_TRADE"` (`reason = "UPSTREAM_L1_LOW_CONVICTION"`)** thay vì ép vào lệnh từ fallback/DB cũ; tính `confidence_score` thực từ xác suất L1 thay vì gán cứng `0.80`.
3. **Quy tắc Graduated Throttle khi `match2_contracts_cap = 1` (Tránh nghịch lý `0.5 × 1 HĐ`):**
   - **Khi `contracts >= 2`:** `GREEN = 1.0x`, `YELLOW = max(1, floor(contracts * 0.5))`, `RED = 0` (`NO_TRADE`).
   - **Khi đang ở chế độ Recovery `match2_contracts_cap = 1`:**
     - `GREEN`: giữ nguyên số lệnh chuẩn (`1 HĐ/số`).
     - `YELLOW`: **thu hẹp chọn lọc** — chỉ phân bổ tối đa `1` số có **giao thoa `M1 ∩ M3`** (hoặc Top-1 độ tự tin cao nhất nếu vượt `p_abs + 0.02`, ngược lại `NO_TRADE`).
     - `RED`: dừng hoàn toàn (`0 HĐ` — `NO_TRADE / SHADOW`).
   - **Quy tắc Graduation (Thoát Recovery 1 HĐ → Dynamic Sizing):** Chỉ nâng `match2_contracts_cap` vượt `1 HĐ` theo `kelly_fraction` & `max_daily_stake_pct` khi Portfolio đạt `>= 30` phiên live `GREEN` liên tiếp với `z_live >= 0` và `DD < 10%`.
4. **Chỉ định 1 Phương Tiện Thực Thi Chính (Primary Execution Vehicle — Chống Phân Bổ Trùng Vốn):**
   - Khai báo trong `config/evolution_engine.yaml#portfolio_execution`: `primary_vehicle: "PF_MB_pa3"` (các danh mục còn lại `PF_MB_x2`, `PF_MB_x7` và `A_Allocator` vẫn chạy chấm điểm đối chứng trên DB, nhưng Telegram & Capital Governor tách bạch rõ **Lệnh Thực Thi Chính** vs **Lệnh Đối Chứng**, đảm bảo tổng vốn thực tế/ngày không vượt `max_daily_stake_pct` (`<= 5%` mặc định, trần cứng `15%` bankroll theo ADR).
5. **Chính Sách Chuyển Tiếp (Grandfathering) & Tương Thích Time-Decay:**
   - **Legacy Grandfathering:** 3 Champion cũ đang chứng minh lãi thực 76 ngày (`MB_m1_match2_win_572_0205`, `MB_m3_match2_win_207_0421`, `MB_m3_match2_win_215_0120`) được đánh dấu `legacy_grandfathered: true` (miễn yêu cầu `promotion_evidence` mới của `AC-RC-027`) và tiếp tục vận hành dưới sự bảo vệ thời gian thực của `UnifiedDriftMonitor (CUSUM/SPRT)` + Graduated Throttle cho tới khi: (a) Drift chạm `RED`, hoặc (b) có Challenger mới trên `v2.7` vượt toàn bộ Promotion Gate + Sandbox 30/60d thay thế.
   - **Recency-Aware Promotion Gate (`T-59-13` ↔ `T-59-16`):** Khi Trainer sử dụng `sample_decay_half_life_days < inf`, Promotion Gate kiểm tra song song: (1) Stitched 5-Fold OOS `roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`; **và** (2) Giai đoạn gần `2023–2026` phải có `ROI_offline > 0` (tránh trường hợp model cũ chỉ thắng `2016–2019` rồi lỗ ở regime mới).

### 12.4 Tách Bạch Kỷ Luật Thống Kê Cho `T-59-B2` (Exploratory Re-Audit v2)
Để không vi phạm kỷ luật Pre-Registration của Mục 10.2(b):
- `T-59-B1` giữ nguyên trạng thái đã đóng sổ (Pre-Registered Phase 2).
- `T-59-B2` được gắn nhãn tường minh là **Vòng Re-Audit Khám Phá (`Exploratory v2`, `design_cutoff_date = 2026-09-25`)** nhằm sửa 5 bug kỹ thuật của `B1` và định chuẩn cấu hình kiến trúc cho Phase 3 (`binary:logistic depth=2` vs `DailyRanker`, `p_abs`, pruned features, `M1 ∩ M3`).
- Mọi quyết định phong Champion thực chiến sau `T-59-B2` bắt buộc qua đầy đủ **Stitched 5-Fold WFO (`roi_lcb > 0`, `DSR >= 0.95`, `p_perm < 0.05`) + Blind Vault 60d + theo dõi Forward thật sau `2026-11-24`**.

### 12.5 Chuẩn Hóa 3-Tier Observability (`ADR-006`) & Đồng Bộ Tài Liệu Master (`T-59-18`, `T-59-19`)
1. **3-Tier Observability (`T-59-18` — Backend + API + Frontend + Telegram):**
   - **API:** Bổ sung trường `unified_drift`, `graduated_throttle` (`level: GREEN|YELLOW|RED`, `multiplier`, `reason`), `payout_mode` (`"offline"`), `primary_vehicle` vào `GET /api/system/defenses`, `GET /api/confidence-status`, `GET /api/portfolio/status`; bổ sung `retrain_policy` (`cadence_days`, `drift_cooldown_days`, `next_scheduled_date`) vào `GET /api/settings/autotrain`.
   - **Frontend UI:** Hiển thị **Throttle & Drift Banner** (`GREEN 1.0x / YELLOW 0.5x / RED 0x` + `OFFLINE`) tại [`Overview.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/Overview.jsx) và hiển thị/chỉnh được `cadence_days` (`14` ngày) + trạng thái `Drift-Triggered Retrain` tại [`AutoTrainManager.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/AutoTrainManager.jsx).
   - **Telegram (`PRD REQ-F-004`):** Cập nhật [`src/pipeline/notifications.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/notifications.py) in rõ tiêu đề: Chế độ giá (`OFFLINE 23/80`), Trạng thái Throttle (`🟢 1.0x / 🟡 0.5x / 🔴 0x`), Phương tiện chính (`PF_MB_pa3`), và lý do nếu `NO_TRADE` (`LOW_CONVICTION / DRIFT_RED / CIRCUIT_BREAKER`).
2. **Đồng Bộ Tài Liệu Master & Guardrails (`T-59-19` & `T-59-12`):**
   - Cập nhật [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) và [`docs/sop/system-operations-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md) phản ánh đúng hệ thống thực tế (`Vault 60d`, `Retrain 3 Tầng 14d`, API port `:8888`, `PF_MB_pa3/x2/x7`, `UnifiedDriftMonitor`, `Graduated Throttle`, `OFFLINE` SSoT).
   - Sao lưu và sửa lỗi lặp nội dung ở [`docs/planning/prd.md`](file:///e:/GrowMindset/Dinh%20so/docs/planning/prd.md) (tuân thủ Rule 3 khi thực thi `T-59-19`).
   - Giữ phạm vi rõ ràng với **Avatar Bazi Cá nhân hóa (PRD Mục 8)**: Sprint 59 tối ưu tín hiệu chung M2 per-number; tầng cá nhân hóa theo lá số khách hàng (`avatar_evolution_gym.py`) giữ nguyên trạng và tách khỏi phạm vi tối ưu lõi Sprint 59.
   - Kiểm soát Cloud Payload trong `T-59-12`: đảm bảo `dinhso_core.zip < 50MB` (mục tiêu SOP) và tuyệt đối `< 500MB` (hard cap CGH, `0` file `.jsonl`/`.db`/`>50MB` từ `models_champion/`).

### 12.6 Acceptance Criteria Bổ Sung Cho v5.3 (`FEAT-RC-59H`)
- [ ] **AC-RC-033 (`T-59-17` — P0 Allocator & B2 Fixes)**: `A_Allocator._compute_recent_drawdown_pct()` đọc đủ `'LOSE'` trong `table_model_signals` (kích hoạt đúng Circuit Breaker 10%/20%/30%); `B2_Calibrator.fit()` loại bỏ `NO_TRADE` khỏi tập huấn luyện Isotonic và đọc `calibration_weight` động từ `*_threshold.json`.
- [ ] **AC-RC-034 (`T-59-17` — Portfolio Live Effectiveness & OFFLINE Parity)**: `pa_current()` hỗ trợ giao thoa `m3_match2` khi `LIVE`; `PortfolioExecutor` trả `NO_TRADE (UPSTREAM_L1_LOW_CONVICTION)` khi các nhánh L1 `LIVE` đều đứng ngoài và áp quy tắc **Throttle-at-1HD**; `portfolio_spec.py` & `grading_engine.py` dùng `resolve_payout_mode(default="offline")`; `config/evolution_engine.yaml` cấu hình rõ `portfolio_execution.primary_vehicle: "PF_MB_pa3"`.
- [ ] **AC-RC-035 (`T-59-14/17` — Legacy Grandfathering & Recency Gate)**: 3 Champion cũ mang cờ `legacy_grandfathered` được chạy tiếp dưới bảo vệ `UnifiedDriftMonitor (CUSUM/SPRT)` cho tới khi Drift `RED` hoặc bị thay thế bởi Challenger `v2.7` mới; Promotion Gate xác minh `ROI_offline (2023–26) > 0` song song Stitched `roi_lcb > 0` khi bật Time-Decay.
- [ ] **AC-RC-036 (`T-59-18` — 3-Tier Observability ADR-006)**: `GET /api/system/defenses` & `GET /api/portfolio/status` trả đủ `unified_drift`, `graduated_throttle`, `payout_mode`, `primary_vehicle`; `Overview.jsx` hiển thị trạng thái Throttle/Drift; `AutoTrainManager.jsx` hiển thị/cấu hình `cadence_days` (`14` ngày); `src/pipeline/notifications.py` gửi đầy đủ Throttle + `OFFLINE` + lý do `NO_TRADE` qua Telegram; `npm run build` exit 0.
- [ ] **AC-RC-037 (`T-59-19/12` — Master Docs & Payload Parity)**: `docs/architecture/system-architecture.md` & `docs/sop/system-operations-sop.md` đồng bộ với Sprint 59 v5.3 (`Vault 60d`, `Retrain 14d`, `:8888`, `OFFLINE`); Cloud ZIP `< 50MB` target (`< 500MB` hard cap, `BAD_CHAMP = 0`); `tools/taxonomy_guard.py --no-heal` trả `[PASS]`.
