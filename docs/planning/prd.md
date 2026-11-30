---
title: Product Requirements Document
description: Tài liệu yêu cầu sản phẩm Định Số (DestinyQuant)
tags: [prd, planning]
---

# Product Requirements Document: Định Số (DestinyQuant)

> **[CẬP NHẬT 2026-05-30]**: Đã quy hoạch lộ trình mở rộng kiến trúc hệ thống sang đa luồng (Multi-Stream). Xem chi tiết tại: [multi-stream-architecture.md](../stories/multi-stream-architecture.md)
> **[CẬP NHẬT 2026-05-31]**: Sprint 14 — Evolution Engine v2 (Báo cáo Phân Hạng + ML Tự Tiến Hóa + Data 10-15 năm). PRD chi tiết: [sprint-14-prd.md](sprint-14-prd.md)
> **[CẬP NHẬT 2026-05-31]**: Thiết kế Kiến trúc Auto-Evolution Orchestrator (Phase C): [phase-c-orchestrator-design.md](../architecture/phase-c-orchestrator-design.md)
> **[CẬP NHẬT 2026-05-31]**: Tóm tắt Sprint 14 Phase C & D (L3 Center Digit, Orchestrator): [sprint-14-phase-c-brief.md](../stories/sprint-14-phase-c-brief.md)
> **[CẬP NHẬT 2026-05-31]**: Bổ sung Web UI cấu hình Telegram Bot (Zero-Trust): [feature-telegram-bot-ui-plan.md](../stories/feature-telegram-bot-ui-plan.md)
> **[CẬP NHẬT 2026-06-06]**: Hoàn tất Sprint 19 MLOps v2.0 (Anti-leakage, Feature Cache, OOF Stacking, Auto-Retrain). Báo cáo chi tiết: [sprint-19-walkthrough.md](../stories/sprint-19-walkthrough.md)
> **[CẬP NHẬT 2026-06-06]**: Lấp lỗ hổng Kiến trúc 3 Module VLTK Meta-Learner MLOps v2.0. Chi tiết xem tại: [vltk-mlops-architecture.md](../stories/vltk-mlops-architecture.md)
> **[CẬP NHẬT 2026-06-13]**: Sprint 27 — PolyWeather Integration (DEB Meta-Learner, DinhSo Risk Gate, Daemon Orchestrator). Xem chi tiết tại: [sprint-27-polyweather-integration-plan.md](../stories/sprint-27-polyweather-integration-plan.md)
> **[CẬP NHẬT 2026-07-02]**: V5 Agentic Trading — Lên kế hoạch cho các Module ML nâng cao (Epic 2, 3, 4, 5, 8, 9, 10). PRD chi tiết: [v5-agentic-prd.md](v5-agentic-prd.md)
> **[CẬP NHẬT 2026-08-23]**: Sprint 51 — Autonomous Swarm Commander (A_Allocator 2.0 Facade & Multi-Target Portfolio Engine). Xem chi tiết tại: [sprint51-a-allocator-evolution-plan.md](../stories/sprint51-a-allocator-evolution-plan.md)
> **[CẬP NHẬT 2026-08-24]**: Sprint 52 — Living Intelligence Regime Engine & Quarantine Gatekeeper (Zero Data Leakage Vault 30d, 7-Node V5 Graph, Vector Amplifier). Kiến trúc chi tiết: [living-intelligence-regime-architecture.md](../architecture/living-intelligence-regime-architecture.md) | SOP: [daily-regime-sentinel-sop.md](../architecture/daily-regime-sentinel-sop.md) | Kế hoạch: [sprint52-ml-efficiency-upgrade-plan.md](../stories/sprint52-ml-efficiency-upgrade-plan.md)
> **[CẬP NHẬT 2026-11-25]**: Sprint 59 (v5.3 Complete — Khóa bảng giá `OFFLINE` 23k/80k): (1) Phase 1 Domain Repair M1/M2/M3 → `v2.7_domain_clean` **[DONE]**; (2) Phase 2 Backtest vs Random (`T-59-B1` **[DONE]**) + Phase 2.5 Exploratory Re-Audit v2 (`T-59-B2`); (3) Phase 3 Zero-Hardcode ML (cạnh tranh `binary:logistic depth=2..4` vs `DailyRanker`, Causal Pruning, Time-Decay, Vault 60d, Retrain 3 tầng 14d + Drift RED), vá P0 `A_Allocator`/`B2_Calibrator`, tối ưu `PF_MB_pa3/x2/x7` (`m3_match2`, Throttle-at-1HD, Primary Vehicle), 3-Tier Observability (API/UI/Telegram — ADR-006) & đồng bộ Tài liệu Master. Kế hoạch chi tiết: [sprint59-ml-root-cause-remediation-plan.md](../stories/sprint59-ml-root-cause-remediation-plan.md)
> **[CẬP NHẬT 2026-11-26 — Sprint 60 Code-Ready v3]**: Zero-Hardcode ML Search Space cho Single-Model SOTA (`CatBoost_Poisson`, `LGBM_Poisson`, `ExtraTrees_Shallow`, `XGB_*` lưu `.joblib`), 7 schema profiles (`v2.7_m3_pure` giải phóng M3 khỏi 98.3% ảnh hưởng M1, `v2.7_m2_pure`, `v2.7_m1_core_plus` + 7 cột nhân quả Markov/Multi-hit/Reverse), bộ định tuyến 5 Ngũ Hành động **`M2ElementRouter`** (cửa sổ quan sát nhân quả `element_obs_window_days`), Cổng 2 chiều L1 (`raw_gap12` + `Low-Entropy/Low-Shift`), vá triệt để `PrizeResult.prize_list_2d` multi-hit / ES leak / PCA post-drop / Vault 0-trade, nối `regime_vector` nhân quả vào `A_Allocator` & `PF_MB_pa3` với 15 ACs, 12 Tasks và 4 QA Checkpoints (`CP-0..CP-3`). Báo cáo phân tích & thực nghiệm: [sprint60-m1-m2-m3-deep-analysis-and-experiments.md](../analysis/features/sprint60-m1-m2-m3-deep-analysis-and-experiments.md) | Kế hoạch Code-Ready v3: [sprint60-sota-selective-regime-plan.md](../stories/sprint60-sota-selective-regime-plan.md) | Contract: [requirement-contract-sprint60-sota-selective.json](requirement-contract-sprint60-sota-selective.json)
> **[CẬP NHẬT 2026-11-28 — Sprint 62 Plan v2.8.1 (POC-Verified & Seam-Reviewed)]**: Đóng lỗ hổng Retrain cho Champion hiện hữu (**`ChampionRefreshEngine`** khóa bất biến `feature_names` gốc — cấm nhồi `Arm C` vào `xgb_binary` cũ theo POC 480d, Uniform default, chu kỳ 60d, bọc tùy chọn Cổng lọc ngày `codebook_ood`/`d9` với `gate_mode="none"` thay nhánh `p_abs`, kiểm Multi-Seed `[42,137,2026]`, xuất đủ v2 `_preprocessing.json` + `_pca_encoder.pkl` + `promotion_evidence` qua Gate 13 sang `models_staging/`, miễn `diversity_gate` chỉ với `parent_champion_id`, tùy chọn `retire_parent`, vô hiệu hóa `daily_top_k_updater.py`, API/UI `MlAuditHub`) và nâng cấp tín hiệu Regime v2.8 (**`Arm C` `rx_<anchor>_x_d<k>`** cho Optuna mới + bump Cemetery `s62_v28_regime_cross_interact`, khôi phục **Causal 4D PCA `regime_dim_12..15`** + vá lỗi cache cũ `FeatureEngineer:L228`, mở rộng L1 Gate `low_spectral_flatness_d9`/`low_kurtosis_d3`/`codebook_ood` đồng bộ đủ 4 danh sách artifact, ưu tiên Uniform `[null, 1095]`) với 4 Epics, 6 Stories, **19 ACs**, 13 Tasks và 3 QA Checkpoints (`CP-0..CP-2`). **[Hội đồng R2 — v2.9.0]**: POC 1 seed không đủ bằng chứng (3 seed: Refresh không thắng Frozen, Gate không còn dương) → bổ sung Phase 0 (`T-62-00` POC-v2) làm cổng GO/NO-GO, mặc định `KEEP_PARENT` và gate `off`, chia 4 Phase, UI dời sang Phase 3. Kế hoạch chi tiết: [sprint62-champion-refresh-and-regime-v28-plan.md](../stories/sprint62-champion-refresh-and-regime-v28-plan.md) | Contract: [requirement-contract-sprint62-champion-refresh-regime.json](requirement-contract-sprint62-champion-refresh-regime.json) | Tasks: [sprint62-champion-refresh-regime-tasks.md](../plans/sprint62-champion-refresh-regime-tasks.md)
## 1. Feature Overview (English - For AI Agent)
**Feature Name**: DestinyQuant Core Engine
**Goal**: Build a Backtest and ML system to predict random number sequences (Sequence, Crypto hashes) using Metaphysics algorithms (Mai Hoa, Bát Tự).
**Target Users**: Personal Quant Researcher (Founder).

### User Stories (English)
- As a quant researcher, I want to automatically scrape daily sequence results so that I have a clean dataset for ML training.
- As a quant researcher, I want to run historical backtests over 10+ years of data so that I can validate the Win-rate of Mai Hoa hexagrams.
- As a quant researcher, I want the system to optimize its weights using ML so that it adapts to changing energies over time.
- As a user, I want to receive predictions via a Telegram Bot so that I can act on them easily before the draw.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Lõi Hệ Thống Định Số
**Mục tiêu**: Xây dựng hệ thống dự đoán Sequence Data/Crypto dựa trên thuật toán Huyền Học.
**Đối tượng sử dụng**: Nhà nghiên cứu cá nhân.

### User Stories (Vietnamese)
- Là nhà nghiên cứu, tôi muốn tự động thu thập dữ liệu Sequence Data mỗi ngày để xây dựng tập dữ liệu sạch cho ML.
- Là nhà nghiên cứu, tôi muốn chạy backtest trên dữ liệu 10 năm để kiểm chứng tỷ lệ thắng của quẻ Mai Hoa.
- Là nhà nghiên cứu, tôi muốn hệ thống tự học (ML) để điều chỉnh trọng số khi Vận Khí thay đổi.
- Là người dùng, tôi muốn nhận kết quả dự báo qua Telegram Bot để dễ dàng theo dõi trước giờ quay thưởng.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL scrape XSMB results daily at 18:35.
**REQ-F-002**: System SHALL connect to Vanly REST API (localhost:5173) to fetch Mai Hoa/Bát Tự data.
**REQ-F-003**: System SHALL execute VectorBT backtests on stored historical data.
**REQ-F-004**: System SHALL send Telegram notifications for predictions and post-draw results.

### Data Validation Rules
- **Hexagram ID**: Must be between 1 and 64.
- **Sequence Number**: Must be exactly 2 digits (00-99) for standard prediction.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ (Auto-loop)
1. **Lấy dữ liệu (18:35 mỗi ngày)**: Scraper thu thập NDS và lưu vào SQLite.
2. **Nghiệm lý (18:40)**: Hệ thống lấy số dự đoán đã phát lúc sáng, so sánh với Sequence Data thực tế để cập nhật Win-rate.
3. **Tiến hóa (Đêm)**: ML Optimizer chạy thuật toán Hyperopt để điều chỉnh trọng số.
4. **Dự báo (Sáng hôm sau)**: Bot gọi Vanly API lấy quẻ Mai Hoa hôm nay, tính toán ra con số có xác suất cao nhất và gửi qua Telegram.

---

## 5. Non-Functional Requirements
### Performance
- **NFR-P01**: Backtest 10 năm data phải hoàn thành dưới 5 phút (tối ưu hóa Vectorized).
### Reliability
- **NFR-R01**: Bot Telegram phải tự động retry nếu API mạng lỗi.

---

## 6. Multi-Stream Betting Architecture (Kiến trúc 8 Luồng)

> **[CẬP NHẬT 2026-05-30]**: Hệ thống đã tiến hóa từ mô hình Match đơn giản sang Kiến trúc Đấu Trường Đa Luồng.
> Chi tiết: [multi-stream-architecture.md](../stories/multi-stream-architecture.md)

### 6.1 Danh sách Luồng AI (Trainers)

| # | Luồng (Trainer) | File | Mô tả | Payout |
|---|----------------|------|-------|--------|
| S1 | **Match_2 (Intraday)** | `trainer_l2_intraday.py` | Dự báo Broad Match (27 hits/ngày) | Tỷ lệ 1/80 |
| S2 | **Top_2 Match** | `trainer_de.py` | Dự đoán Top_2 Sequence (Exact Match) | Tỷ lệ 1/99 |
| S3 | **Top_3 Match** | `trainer_top3_legacy.py` | Dự đoán 3 số cuối Top_3 | Tỷ lệ 1/400 |
| S4 | **Combo Signal** | `trainer_combo_legacy.py` | Tổ hợp 2-3 Signal cùng về trong 1 ngày | Tỷ lệ 1/15 |
| S5 | **Rolling Window (3-Day)** | `trainer_l2_khung3.py` | Dự đoán trong cửa sổ 3 ngày liên tiếp | Tỷ lệ 1/80 |
| S6 | **Ensemble (Tổng hợp)** | `trainer_ensemble.py` | Kết hợp tất cả tín hiệu + Vận Lý | Đa dạng |
| S7 | **News NLP** | `trainer_news.py` | Phân tích Ontology tin tức/sổ mơ | Hỗ trợ |
| S8 | *(Dự trữ)* | — | Mở rộng trong tương lai | — |

### 6.2 Feature Engineering Requirements (Yêu cầu Đặc Trưng Học)

> **SOP**: [feature-engineering-shadows.md](../brainstorm/feature-engineering-shadows.md)

Các nhóm Features đầu vào cho mô hình XGBoost:

| Nhóm | Cột (Features) | Trạng thái |
|------|----------------|-----------|
| **Thống Kê Cơ Bản** | `freq_last_7d`, `freq_last_30d`, `gan_ratio`, `max_gan` | ✅ Đã có |
| **Vận Lý / Huyền Học** | `bazi_day_stem`, `bazi_day_branch`, `qimen_duty_door`, ... | ✅ Đã có |
| **shadow Số (Shadow)** | `is_shadow_pos_top_2`, `is_shadow_neg_top_2` | ✅ Sprint 13 |
| **Match Rơi / repeat Top 2 (Drop/Repeat)** | `is_repeat_top_full`, `is_repeat_top_head`, `is_repeat_top_tail`, `is_repeat_top_sum`, `drop_count` | ✅ Sprint 13 |
| **Số Bù (Subtract 100)** | `is_sub_100_top_2` | ✅ Sprint 13 |

---

## 7. Data Ingestion Strategy (Chiến lược Dữ Liệu Quá Khứ & Tương Lai)

Hệ thống yêu cầu luồng dữ liệu khép kín để đảm bảo ML không bị "đói" data:
*   **Dữ liệu Quá khứ (Historical 5-Years):** Sử dụng các script `bulk_scrape.py` (draw_result) và `prefetch_user_astro.py` (Vận lý) để quét liên tục dữ liệu từ 2019-2026. Data được lưu vào 2 bảng cốt lõi là `DailyDraw` và `RegionalAstroCache` trong `dinhso.db` để huấn luyện ra 899+ models.
*   **Dữ liệu Tương lai (Future/Real-time):** Trình quản lý tiến trình `dinhso_engine.py` sử dụng `APScheduler` tự động chạy ngầm mỗi ngày. Lúc 18:35 cào draw_result mới nhất, đối chiếu PnL, và lúc 19:00 kích hoạt `vanly_client.py` gọi API lấy Bát tự/Kỳ Môn ngày mai để chốt số sớm.

---

## 8. Avatar Bazi Exploitation (Cá nhân hóa Bát Tự Người Chơi)

Dự án không chỉ Allocate đồng mọi người chơi (Broad Prediction) mà còn cá nhân hóa hoàn toàn theo lá số Bát Tự (Tầng 5):
*   **Đăng ký Người chơi:** Quản lý qua `setup_user_encryption.py` và `backtest_users.py`. Thông tin khách hàng thật (Họ tên, Ngày sinh) được mã hóa.
*   **Tương Sinh Ngũ Hành:** Hệ thống dịch lá số người chơi ra Hành bản mệnh (Kim, Mộc, Thủy, Hỏa, Thổ). Khi AI chốt số (ví dụ con 69 - Mệnh Kim), nó sẽ đối chiếu với Bát Tự người chơi:
    *   *Hợp (Thổ sinh Kim / Kim hòa Kim)*: Cấp lệnh Allocate.
    *   *Khắc (Hỏa khắc Kim)*: Hủy lệnh hoặc giảm Vốn (Momentum Multiplier).
*   **A/B Testing:** `avatar_evolution_gym.py` chạy giả lập song song giữa 1 người Allocate theo AI thuần (Baseline) và 1 người Allocate có bọc lót Bát Tự cá nhân để chứng minh hiệu năng của Vận Khí.

---

## 9. Technical Audit (29/05/2026)

> [!CAUTION]
> Kết quả đánh giá kỹ thuật sau khi hoàn thành Task 1-4 (MVP Sprint 1).

### Các vấn đề phát hiện

| # | Mức độ | Vấn Top | File liên quan | Hậu quả |
|---|--------|--------|----------------|---------|
| BUG-001 | 🔴 Critical | **Scraper parse sai data** — HTML xskt bọc mỗi chữ số trong `<span>` riêng, `re.findall(r'\d+')` tách rời từng ký tự thay vì lấy nguyên cụm số | `src/services/sequence_scraper.py` | Toàn bộ Backtest chạy trên data rác → kết quả vô nghĩa |
| BUG-002 | 🔴 Critical | **astro_synthesis.py import 4 module không tồn tại** (`energy_calculator`, `planetary_hours`, `numerology_calculator`, `astro_fuzzy_scorer`) | `src/astro/astro_synthesis.py` | Crash ngay khi gọi `AstroSynthesis.calculate()` |
| BUG-003 | 🟡 Major | **Database không được sử dụng** — Scraper cào xong không lưu vào SQLite, data chỉ nằm trong RAM | `src/runner.py`, `src/data/database.py` | Mất dữ liệu sau mỗi lần chạy, không tích lũy lịch sử |
| BUG-004 | 🟡 Major | **Runner dùng số hardcoded** — Chưa có Strategy thật (Vanly, Thống kê, Mai Hoa) | `src/runner.py` | Backtest không chứng minh được gì |
| BUG-005 | 🟢 Minor | **Checklist chưa cập nhật** — Không phản ánh đúng trạng thái thực tế | `docs/planning/checklist.md` | Mất kiểm soát tiến độ |

### Kết luận Audit
- **Hạ tầng (Infra)**: Tốt — venv, DB schema, project structure đều chuẩn.
- **Data Layer**: KHÔNG ĐẠT — Scraper parse sai → phải viết lại parser.
- **Logic Layer**: KHÔNG ĐẠT — Chưa có Strategy → phải viết module Strategy.
- **Integration Layer**: KHÔNG ĐẠT — astro_synthesis.py copy nguyên xi, chưa adapt.

> Xem chi tiết Implementation Plan tại: [implementation-plan.md](../stories/implementation-plan.md)

---

## 10. Cập Nhật Phạm Vi Sprint 59 (v5.3)

> **[CẬP NHẬT 2026-11-25 — Sprint 59 v5.3]**:
> - **Kế hoạch triển khai lõi**: Xem chi tiết tại [sprint59-ml-root-cause-remediation-plan.md](../stories/sprint59-ml-root-cause-remediation-plan.md) (`v2.7_domain_clean`, Single-Stage 100-number competition, `Vault 60d`, `OFFLINE` payout SSoT `23k/80k`, `PF_MB_pa3` Primary Vehicle, `UnifiedDriftMonitor` + Graduated Throttle `1.0x/0.5x/0x`, 3-Tier Retrain `cadence_days: 14` + Drift `RED`).
> - **Phân tách phạm vi Avatar Bazi (Mục 8)**: Sprint 59 chỉ tối ưu tín hiệu lõi chung theo từng con số (`M2` per-number / `PF_MB_*`). Tầng cá nhân hóa theo lá số Bát Tự người dùng tại Mục 8 (`avatar_evolution_gym.py`, `setup_user_encryption.py`) được giữ nguyên trạng và tách biệt khỏi phạm vi tối ưu lõi của Sprint 59.

---

## 11. Cập Nhật Phạm Vi Sprint 60 (Code-Ready v3 — SOTA Multi-Family, `M2ElementRouter`, Cổng 2 Chiều L1 & QA 4 Chặng)

> **[CẬP NHẬT 2026-11-26 — Sprint 60 Code-Ready v3]**:
> - **Báo cáo phân tích & thực nghiệm (Audit-Grade)**: [sprint60-m1-m2-m3-deep-analysis-and-experiments.md](../analysis/features/sprint60-m1-m2-m3-deep-analysis-and-experiments.md) (đóng băng `<= 2026-09-25`, `OFFLINE 115/400`, bảo toàn Vault Holdout).
> - **Kế hoạch triển khai Code-Ready v3**: [sprint60-sota-selective-regime-plan.md](../stories/sprint60-sota-selective-regime-plan.md) · **Contract (15 ACs)**: [requirement-contract-sprint60-sota-selective.json](requirement-contract-sprint60-sota-selective.json) · **Tracker (12 Tasks)**: [task.md](../plans/task.md)
> - **Trọng tâm & Triết lý Zero-Hardcode**: (1) Đóng dứt điểm lỗ hổng nền tảng (`PrizeResult.prize_list_2d` multi-hit, ES leak, PCA post-drop, Vault 0-trade cả Outer & Pre-Vault, `n_trials_search`, Cemetery `s60_v27_sota_selective`); (2) Mở Optuna Search Space Zero-Hardcode theo hướng thực nghiệm (`v2.7_m3_pure` 33 cột, `v2.7_m2_pure`, `v2.7_m1_core_plus` + 7 cột nhân quả Markov/Multi-hit/Reverse, `MultiFamilyModelAdapter` lưu `.joblib`); (3) Xây dựng `M2ElementRouter` 5 Ngũ Hành với cửa sổ quan sát nhân quả động `element_obs_window_days` để Agent M2 tự học chiến lược chọn Hành tối ưu; (4) Đồng bộ Cổng 2 chiều L1 (`raw_gap12` + `Low-Entropy/Low-Shift`, `Flat 1x`) & `regime_vector` nhân quả xuyên suốt Trainer → Audit/LeakageScan → Inference → `A_Allocator` & `PF_MB_pa3`, kiểm định nghiêm ngặt qua 4 cổng QA Checkpoints (`CP-0..CP-3`).

---

## 12. Cập Nhật Phạm Vi Sprint 61 (Code-Ready — AutoTrain Manager & ML Audit Hub Hardening)

> **[CẬP NHẬT 2026-11-26 — Sprint 61 Code-Ready]**:
> - **Báo cáo phân tích 15 nhóm lỗi & khoảng trống**: [autotrain-audit-hub-bug-analysis.md](../analysis/features/autotrain-audit-hub-bug-analysis.md)
> - **Kế hoạch triển khai Code-Ready**: [sprint61-autotrain-audit-hub-hardening-plan.md](../stories/sprint61-autotrain-audit-hub-hardening-plan.md) · **Contract (20 ACs)**: [requirement-contract-sprint61-autotrain-audit-hub.json](requirement-contract-sprint61-autotrain-audit-hub.json) · **Tracker (14 Tasks `T-61-01..T-61-14`)**: [task.md](../plans/task.md)
> - **Trọng tâm**: (1) Diệt tận gốc 2 bẫy tử thần Stage 3 (`STRICT_OOS_ZERO_DAYS`) & Stage 4 (`HORIZON_NOT_EVALUABLE`) và nạp dữ liệu Astro thật (`regional_astro_cache.parquet`) cho `M2ElementRouter`; (2) Thống nhất công thức 8-Metric Audit SSoT, bật cưỡng chế `PromotionGate` Gate 13 theo config, lọc nhiễu `PF_*_audit.json`/orphan và dọn sạch 53 file rác (`kaggle.json`, ...) trong `models_staging/`; (3) Cứng hóa Backend AutoTrain Manager (`RLock`, `abort_reserved_intent`, đóng split-brain `selected_models`, Quick-Train `shell=False`, Webhook & Stale Recovery, Local Dispatcher & Harvester Lock); (4) Vá trọn bộ bug giao diện `MlAuditHub.jsx` & `AutoTrainManager.jsx` và đồng bộ 4 tài liệu SOP/Architecture/PRD qua 3 cổng QA Checkpoints (`CP-0..CP-2`).

---

## 13. Cập Nhật Phạm Vi Sprint 63 (M2 Revival & `Causal Rolling Confidence Gate`)

> **[CẬP NHẬT 2026-11-30 — Sprint 63 M2 Plan]**:
> - **Báo cáo nghiên cứu định lượng (`M2`, `Match2` & `Top2`, `750–760d` OOS)**: [sprint63-confidence-threshold-rolling-gate-research.md](../analysis/features/sprint63-confidence-threshold-rolling-gate-research.md)
> - **Kế hoạch `/plan` chuyên biệt cho `M2`**: [sprint63-m2-rolling-confidence-gate-plan.md](../stories/sprint63-m2-rolling-confidence-gate-plan.md) · **Contract (27 ACs)**: [requirement-contract-sprint63-m2-rolling-gate.json](requirement-contract-sprint63-m2-rolling-gate.json) · **Tracker (`T-63-00..T-63-10`)**: [sprint63-m2-rolling-gate-tasks.md](../plans/sprint63-m2-rolling-gate-tasks.md)
> - **Trọng tâm**: (1) Gỡ khóa `M2 (win_15_0129)` bằng Shared Legacy `*-Time` Compat Shim (`0/244` cột thiếu) & sửa settlement **đa nháy thật** trong `RealityGapEvaluator`; (2) Thay ngưỡng `p_abs` tĩnh / `daily_z` ngược dấu / LIVE `0..5` bằng **`CausalRollingConfidenceGate`** (`W=60`, `shift(1)`, khóa `Top-1 / thr=99`, hỗ trợ `sniper_2gate [0/0/1]` và `smart_tier_rg [0/1B:1/T2:2]`) đồng bộ 100% giữa Inference ↔ DB Persistence ↔ Sandbox Audit; (3) Sửa `CIOConfidenceAdvisor` (multi-nháy EV scan + rolling bypass); (4) Vá `v2.7_m2_pure` trả lại `10` cột `ASTRO_CORE` + tối ưu search space Cloud Train M2 (`thr=99`, `rolling_2gate`, `catboost_poisson + soft_boost`).
