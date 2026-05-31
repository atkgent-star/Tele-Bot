---
title: Master Checklist
description: Danh sách các công việc và kế hoạch triển khai MVP cho dự án Định Số.
tags: [planning, mvp, checklist]
---

# Master Checklist

## Cốt lõi (Core Goal)
Định Số Engine (DestinyQuant) - Dự đoán các chuỗi số dựa trên thuật toán Huyền Học.

## Danh sách công việc

### Sprint 1 — Scaffolding (Hoàn thành)
- [x] **Task 1.1: Setup Môi trường.** venv + dependencies (httpx, bs4, sqlalchemy). ✅
- [x] **Task 1.2: Tạo cấu trúc Project.** Thư mục src/, docs/, tests/, __init__.py. ✅
- [x] **Task 1.3: Migrate Code từ AI Trading.** vanly_client, astro_synthesis, meihua_oracle, backtest_engine, vectorized_backtester. ✅
- [x] **Task 1.4: Viết Scraper v1.** sequence_scraper.py (có lỗi parse — xem Audit). ⚠️
- [x] **Task 1.5: Tạo Database Schema.** SQLAlchemy models (daily_draws, predictions, ml_weights). ✅
- [x] **Task 1.6: Viết Backtester v1.** sequence_backtester.py (Broad/Exact/Triple/Quad/Cross). ✅
- [x] **Task 1.7: Runner MVP.** Chạy được Pipeline (nhưng dùng số hardcoded). ⚠️
- [x] **Task 1.8: Legal Scrub.** Xóa thuật ngữ nhạy cảm khỏi code & docs. ✅

### Sprint 2 — Post-Audit Fix (Đang làm)
> Chi tiết: [implementation-plan.md](../stories/implementation-plan.md)

- [x] **Task 2.1: Fix Scraper Parser** [BUG-001 🔴] — Viết lại parser cho đúng chuẩn XSMB. ✅
- [x] **Task 2.2: Gắn Scraper → DB** [BUG-003 🟡] — Lưu data cào vào SQLite. ✅
- [x] **Task 2.3: Bulk Scrape 365 ngày** — Tích lũy dữ liệu lịch sử. ✅
- [x] **Task 2.4: Statistical Strategy** — Module phân tích tần suất, số gan, hot/cold. ✅
- [x] **Task 2.5: Fix AstroSynthesis** [BUG-002 🔴] — Dọn import chết, viết AstroSynthesisLite. ✅
- [x] **Task 2.6: Dual-Scoring Pipeline** — Kết hợp Thống kê + Huyền học. ✅
- [x] **Task 2.7: Real Backtest Runner** [BUG-004 🟡] — Thay số hardcoded bằng Strategy thật. ✅
- [x] **Task 2.8: Cập nhật Docs** [BUG-005 🟢] — Checklist + PRD phản ánh đúng thực tế. ✅

### Sprint 3: Intelligence & ML Tuning (Hoàn thành)
- [x] **Task 3.1:** Tích hợp `Optuna` để tối ưu hóa siêu tham số (Hyperparameter Tuning). 
- [x] **Task 3.2:** Nâng cấp Tầng 1 với 6 tín hiệu thống kê (Advanced Statistical Filter).
- [x] **Task 3.3:** Xây dựng FastAPI Microservice (`src/api/server.py`) đóng gói thuật toán.
- [ ] **Task 3.4:** Viết Bot Telegram tự động gọi API đẩy dự đoán hàng ngày (Tùy chọn).

### Sprint 4: Advanced Predictive Architecture (Sắp tới)
> **Tài liệu:** 
> - PRD: [sprint-4-prd.md](sprint-4-prd.md)
> - Architecture: [sprint-4-ml-system.md](../architecture/sprint-4-ml-system.md)
> - Task Tracker: [sprint-4-tasks.md](../plans/sprint-4-tasks.md)

- [x] **Task 4.1:** Nâng cấp Database Schema để lưu trữ Multi-Engine Astro Cache và Event News.
- [x] **Task 4.2:** Viết bộ Data Aggregator gọi 14 Vanly API và News Crawler để dán nhãn (Labeling).
- [x] **Task 4.3:** Xây dựng Pipeline huấn luyện XGBoost và đánh giá Model Metrics.
- [x] **Task 4.4:** Refactor API Server để chạy model AI đã trained.

### Sprint 11: Multi-Stream Betting Architecture (Đấu trường đa luồng)
> **Tài liệu:**
> - Architecture: [multi-stream-architecture.md](../stories/multi-stream-architecture.md)
> - Council Review: [council-review-multi-stream.md](../analysis/features/council-review-multi-stream.md)

- [x] **Task 11.1:** Thiết kế Database Schema `SignalDB` và `UserAvatarDB`.
- [x] **Task 11.2:** Khởi tạo `trainer_de.py` (Luồng Đề 2 số).
- [x] **Task 11.3:** Nâng cấp Astro-Features (Cửu Tinh) + Khởi tạo `trainer_3_cang.py`.
- [x] **Task 11.4:** Khởi tạo `trainer_xien.py` (Xiên 2, Xiên 3 + Sinh Khắc).
- [x] **Task 11.5:** Khởi tạo `trainer_news.py` (NLP Ontology tin tức/sổ mơ).
- [x] **Task 11.6:** Xây dựng `meta_optimizer_gym.py` (Phân bổ vốn Tầng 4).
- [x] **Task 11.7:** Xây dựng `avatar_evolution_gym.py` (Backtest Bát tự Tầng 5).
- [x] **Task 11.8:** Xây dựng `dinhso_engine.py` (Master Process Manager Tầng 7) & APScheduler.

### Sprint 5-8: Evolutionary Gym & RL Trading (Hoàn thành — Đã merge vào Sprint 11)
> Các Sprint này đã được hợp nhất vào kiến trúc Multi-Stream ở Sprint 11.
- [x] **Task 5.1-5.4:** Xây dựng Đấu trường ảo RL Trading Gym, Khai phá luật, Tối ưu ngưỡng cắt bằng Optuna.
- [x] **Task 5.5:** Evolutionary Gym (Bóc tách Lô/Đề, White-box Rule Mining, Tích hợp Offline Payout).
- [x] **Task 6.1:** Tích hợp Gan Ratio và Max Gan vào Feature Matrix (`feature_engineer.py`).
- [x] **Task 7.1:** Alpha Overlay — Ensemble Pipeline (Vận Lý + Thống Kê) (`ensemble_pipeline.py`).
- [x] **Task 8.1:** Super-Ensemble Gym (Kỳ Môn Giờ Xổ Số + Khung 3 Ngày) (`trainer_l2_khung3.py`).
- [x] **Task 8.2:** Inference Bot — Dự báo Chốt số Tự động (`inference_bot.py`).

### Sprint 12: DevOps & Hardening (Hoàn thành)
> Kết quả Audit: Vá 4 lỗ hổng P1/P2 nghiêm trọng.
- [x] **Task 12.1:** Fix OOM Memory Leak — Thêm `gc.collect()` vào vòng lặp Optuna.
- [x] **Task 12.2:** Fix Thread Blocking — Chuyển `dinhso_engine.py` sang `ProcessPoolExecutor`.
- [x] **Task 12.3:** Fix Statistical Illusion — Loại bỏ `class_weight='balanced'` trong Decision Tree.
- [x] **Task 12.4:** Externalize Config — Chuyển Odds hardcoded ra file `odds.json`.

### Sprint 13: Production Multi-Stream & Feature Engineering (Đang làm)
> **Tài liệu:**
> - SOP: [project-structure-sop.md](../architecture/project-structure-sop.md)
> - Feature Brief: [feature-engineering-shadows.md](../brainstorm/feature-engineering-shadows.md)

- [x] **Task 13.1:** Viết `train_all_streams.py` — Auto-Discovery quét `trainers/` bằng `glob`.
- [x] **Task 13.2:** Viết `ml_inference_runner.py` — Inference Runner với PA1 Fallback.
- [x] **Task 13.3:** Tạo SOP chuẩn hóa thư mục (`docs/architecture/project-structure-sop.md`).
- [x] **Task 13.4:** Nâng cấp `feature_engineer.py` — Thêm 9 cột Quant: Positive Shadow, Negative Shadow, Drop_Count, Repeat_Top, Subtract 100.
- [ ] **Task 13.5:** Chạy lại `train_all_streams.py` để các model học bộ não mới.
- [ ] **Task 13.6:** Viết Bot Telegram đẩy dự đoán hàng ngày (Kế thừa từ Task 3.4).

### Tóm tắt Models đã sinh (Artifacts)
> Thư mục `/models/` — Tổng: **899 file JSON**
> - `xgb_ensemble_v2_win_*`: ~850 models (PnL cao nhất: **+2,589,000 VND**)
> - `xgb_match_2_win_*`: ~40 models (Luồng Match_2, PnL cao nhất: **+1,192,000 VND**)
> - `xgb_khung3_win_*`: 8 models (Luồng Khung 3 Ngày, PnL cao nhất: **+405,000 VND**)
> - Luồng Top_2, Top_3, Combo: Chưa sinh model (Đang chạy / Chờ Feature Engineering mới).
> - `xgb_vip_ensemble_win_*`: ~1700+ models VIP (PnL cao nhất: **+9,551,000 VND** MB)
> - `/models_champion/`: **111 Champions** đã qua Holdout Validation

### Sprint 14: Evolution Engine v2 (Đang lên kế hoạch)
> **Tài liệu:**
> - PRD: [sprint-14-prd.md](sprint-14-prd.md)
> - Architecture: [evolution-engine-design.md](../architecture/evolution-engine-design.md)
> - Sprint Plan: [sprint-14-plan.md](../stories/sprint-14-plan.md)
> - Brainstorm: [evolution-engine-v2-2026-05-31.md](../brainstorm/evolution-engine-v2-2026-05-31.md)
> - Feasibility Analysis: [evolution-engine-feasibility.md](../analysis/features/evolution-engine-feasibility.md)

**Phase A: Model Report Card & Leaderboard**
- [ ] **Task A.1:** Tạo `ModelEvaluator` — Quét models, tính metrics, gán rank 5-Tier.
- [ ] **Task A.2:** Tạo `ModelLeaderboard` — Dashboard CLI + JSON export.
- [ ] **Task A.3:** Refactor output trainer → Sinh `*_report_card.json` chuẩn hóa.
- [ ] **Task A.4:** Cleanup `/models/` — Archive/delete Eliminated models.
- [ ] **Task A.5:** Test & validate — Chạy leaderboard trên 111 champions hiện có.

**Phase B: Data Scale-up & Advanced Validation**
- [ ] **Task B.1:** Nâng cấp Scraper — Bulk scrape MB 2011-2020.
- [ ] **Task B.2:** Nâng cấp Scraper — Bulk scrape MT/MN 2011-2020.
- [ ] **Task B.3:** Batch prefetch Vanly API 10 năm × 3 regions.
- [ ] **Task B.4:** Optimize `build_dataset()` — Index, chunk, lazy load.
- [ ] **Task B.5:** Tạo `WalkForwardValidator` — 5 windows validation.
- [ ] **Task B.6:** Tạo `RandomTimeSplitValidator` — Random mix validation.
- [ ] **Task B.7:** Test validation pipeline — Re-eval champions với 10Y data.

**Phase C: Auto-Evolution Orchestrator**
- [ ] **Task C.1:** Tạo `EvolutionOrchestrator` Phase 1 (Evaluate).
- [ ] **Task C.2:** Tạo Phase 2 (Select) — Pick Champions, prune Eliminated.
- [ ] **Task C.3:** Tạo `DNABreeder` — Crossover + Mutation logic.
- [ ] **Task C.4:** Tạo Phase 3 (Breed) — Tích hợp Breeder vào Orchestrator.
- [ ] **Task C.5:** Tạo Phase 4 (Deploy) — Cập nhật Production Roster.
- [ ] **Task C.6:** Tích hợp APScheduler — Chạy weekly.

**Phase D: Multi-Stream Activation**
- [ ] **Task D.1:** Audit & fix `trainer_de.py` — Kích hoạt module Đề.
- [ ] **Task D.2:** Audit & fix `trainer_3_cang.py` — Kích hoạt module 3 Càng.
- [ ] **Task D.3:** Audit & fix `trainer_xien.py` — Kích hoạt module Xiên.
- [ ] **Task D.4:** Cross-Region breeding — MB DNA → MT, MN.
- [ ] **Task D.5:** Full integration test — 1 vòng Evolution hoàn chỉnh.
