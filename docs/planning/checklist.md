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
- [x] **Task 11.2:** Khởi tạo `trainer_de.py` (Luồng Top 2 2 số).
- [x] **Task 11.3:** Nâng cấp Astro-Features (Cửu Tinh) + Khởi tạo `trainer_top3_legacy.py`.
- [x] **Task 11.4:** Khởi tạo `trainer_combo_legacy.py` (Combo 2, Combo 3 + Sinh Khắc).
- [x] **Task 11.5:** Khởi tạo `trainer_news.py` (NLP Ontology tin tức/sổ mơ).
- [x] **Task 11.6:** Xây dựng `meta_optimizer_gym.py` (Phân bổ vốn Tầng 4).
- [x] **Task 11.7:** Xây dựng `avatar_evolution_gym.py` (Backtest Bát tự Tầng 5).
- [x] **Task 11.8:** Xây dựng `dinhso_engine.py` (Master Process Manager Tầng 7) & APScheduler.

### Sprint 5-8: Evolutionary Gym & RL Trading (Hoàn thành — Đã merge vào Sprint 11)
> Các Sprint này đã được hợp nhất vào kiến trúc Multi-Stream ở Sprint 11.
- [x] **Task 5.1-5.4:** Xây dựng Đấu trường ảo RL Trading Gym, Khai phá luật, Tối ưu ngưỡng cắt bằng Optuna.
- [x] **Task 5.5:** Evolutionary Gym (Bóc tách Match/Top 2, White-box Rule Mining, Tích hợp Offline Payout).
- [x] **Task 6.1:** Tích hợp Gan Ratio và Max Gan vào Feature Matrix (`feature_engineer.py`).
- [x] **Task 7.1:** Alpha Overlay — Ensemble Pipeline (Vận Lý + Thống Kê) (`ensemble_pipeline.py`).
- [x] **Task 8.1:** Super-Ensemble Gym (Kỳ Môn Giờ lottery draw + Khung 3 Ngày) (`trainer_l2_khung3.py`).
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
- [x] **Task 13.5:** Chạy lại `train_all_streams.py` để các model học bộ não mới. ✅ (Holdout Validation đã chạy)
- [x] **Task 13.6:** Viết Bot Telegram đẩy dự đoán hàng ngày. ✅ (Module `src/telegram_bot/` hoàn chỉnh)

### Tóm tắt Models đã sinh (Artifacts)
> Thư mục `/models/` — Tổng: **2700+ file JSON**
> - `xgb_vip_ensemble_win_*`: ~1700+ models VIP (PnL cao nhất: **+9,551,000 VND** MB, **+574,000 VND** MT)
> - `xgb_ensemble_v2_win_*`: ~850 models (PnL cao nhất: **+2,589,000 VND**)
> - `xgb_match_2_win_*`: ~40 models (Luồng Match_2, PnL cao nhất: **+1,192,000 VND**)
> - `xgb_khung3_win_*`: 8 models (Luồng Khung 3 Ngày, PnL cao nhất: **+405,000 VND**)
> - Luồng Top 2, 3 Center Digit, Combo, L3 Center Digit: Code xong, chờ data 10 năm để chạy.
> - `/models_champion/`: **111 Champions** đã qua Holdout Validation
> - `/models_archive/`: DNA Archive (JSON nhẹ 500 bytes) của models bị Eliminated

### Sprint 14: Evolution Engine v2 (Đang lên kế hoạch)
> **Tài liệu:**
> - PRD: [sprint-14-prd.md](sprint-14-prd.md)
> - Architecture: [evolution-engine-design.md](../architecture/evolution-engine-design.md)
> - Sprint Plan: [sprint-14-plan.md](../stories/sprint-14-plan.md)
> - Brainstorm: [evolution-engine-v2-2026-05-31.md](../brainstorm/evolution-engine-v2-2026-05-31.md)
> - Feasibility Analysis: [evolution-engine-feasibility.md](../analysis/features/evolution-engine-feasibility.md)
> - Performance & Efficiency Analysis: [dinh-so-performance-analysis.md](../analysis/features/dinh-so-performance-analysis.md)
> - **[CẬP NHẬT 2026-05-31]** Tóm tắt Phase C & D: [sprint-14-phase-c-brief.md](../stories/sprint-14-phase-c-brief.md)
> - **[CẬP NHẬT 2026-05-31]** Phase C Architecture: [phase-c-orchestrator-design.md](../architecture/phase-c-orchestrator-design.md)

**Phase A: Model Report Card & Leaderboard** ✅ (Hoàn thành 2026-05-31)
- [x] **Task A.1:** Tạo `ModelEvaluator` — Quét models, tính metrics, gán rank 5-Tier. ✅
- [x] **Task A.2:** Tạo `ModelLeaderboard` — Dashboard CLI + JSON export. ✅
- [x] **Task A.3:** Refactor output trainer → Sinh `*_report_card.json` chuẩn hóa. ✅
- [x] **Task A.4:** Cleanup `/models/` — Archive/delete Eliminated models. ✅ (`scripts/cleanup_models.py`)
- [x] **Task A.5:** Test & validate — Chạy leaderboard trên 111 champions hiện có. ✅

**Phase B: Data Scale-up & Advanced Validation** ✅ (Hoàn thành 2026-05-31)
- [x] **Task B.1:** Nâng cấp Scraper — `bulk_scrape.py` hỗ trợ `--days 3650 --region ALL`. ✅
- [x] **Task B.2:** Nâng cấp Scraper — Hỗ trợ MT/MN (`DailyDrawMT`, `DailyDrawMN`). ✅
- [x] **Task B.3:** Nâng cấp `astro_aggregator.py` — Hỗ trợ `--days 3650`. ✅
- [x] **Task B.4:** Optimize `build_dataset()` — Thêm `start_date`/`end_date` lazy load. ✅
- [x] **Task B.5:** Tạo `WalkForwardValidator` — 5 windows validation. ✅
- [x] **Task B.6:** Tạo `RandomTimeSplitValidator` — Random mix validation. ✅
- [ ] **Task B.7:** Test validation pipeline — Re-eval champions với 10Y data. ⏳ (Chờ cào xong 10 năm data)
- [x] **Task B.8:** Centralize PAYOUT_CONFIG (Online/Offline) — `evolutionary_gym.py`. ✅
- [x] **Task B.9:** Patch tất cả Trainers dùng `get_payout_config()` + `--bookmaker` flag. ✅

**Phase C: Auto-Evolution Orchestrator** ✅ (Hoàn thành 2026-05-31)
- [x] **Task C.1:** Thiết kế `dinhso_engine.py` (FastAPI + AsyncIOScheduler). ✅
- [x] **Task C.2:** Tích hợp `orchestrator.py` chạy Sequential chống OOM & DB Lock. ✅
- [x] **Task C.3:** Bổ sung Webhook Telegram Alerting và Disk Guard. ✅
- [x] **Task C.4:** Ngăn chặn Data Leakage (is_inference) cho ngày tương lai. ✅
- [x] **Task C.5:** Đã tạo Architecture Doc, duyệt Case Study cho AI Trading, viết tài liệu HDSD. ✅

**Phase D: Multi-Stream Activation** 🔧 (Code xong một phần, CHƯA PHÊ DUYỆT)
- [x] **Task D.1:** Audit & fix `trainer_de.py` — Config chuyển sang PAYOUT_CONFIG. ✅
- [x] **Task D.2:** Audit & fix `trainer_top3_legacy.py` — Dùng `top3_cost`/`top3_payout` từ config chung. ✅
- [x] **Task D.3:** Audit & fix `trainer_combo_legacy.py` — Hỗ trợ `combo2`/`combo3` + PAYOUT_CONFIG. ✅
- [x] **Task D.4:** Tạo `trainer_center_digit.py` — Kiến trúc 2-Stage (chỉ đoán Tâm Center Digit 0-9, ghép L2). ✅
- [ ] **Task D.5:** Cross-Region breeding — MB DNA → MT, MN. ❌ Chưa code.
- [ ] **Task D.6:** Full integration test — 1 vòng Evolution hoàn chỉnh. ❌ Chưa test.
- [x] **Task D.7 (RESOLVED):** L3 Center Digit đã được thêm vào PRD Section 6.1 (Bảng Streams).

**Phase E: Web Dashboard & Tele-Bot Integration** 📋 (Đang triển khai)
> **Tài liệu:**
> - Dashboard Architecture & UI Design: [dashboard-design.md](../architecture/dashboard-design.md)
> - Technical Risk Assessment: [dashboard-technical-risks.md](../architecture/dashboard-technical-risks.md)
> - Frontend Audit Report: [frontend-audit-report.md](../qa/frontend-audit-report.md)
> - Real-World Grading System Design: [real-world-grading-feedback.md](../analysis/features/real-world-grading-feedback.md)

- [x] **Task E.0:** Thiết kế Web UI cấu hình Telegram Bot an toàn (Zero-Trust) nhúng trong FastAPI (`/bot-setup`).
- [x] **Task E.0.1:** Bổ sung Polling Loop (`start_polling`) và Broadcast Worker vào `lifespan` của FastAPI để Bot thực sự nghe/nhận lệnh.
- [x] **Task E.0.2:** Tự động load Token từ `bot_config.json` khi Server khởi động để duy trì trạng thái Bot.
- [x] **Task E.1:** Thiết kế Architecture cho Frontend Control Center.
- [x] **Task E.2:** Thiết kế UI/UX Dashboard (Config Manager, Pipeline Trigger, Leaderboard, Live Logs).
- [x] **Task E.3:** Tích hợp Telegram Bot với Orchestrator (bắn tín hiệu tự động).
- [x] **Task E.4:** Triển khai Frontend Core UI (React/Vite). ✅
- [x] **Task E.4.1:** Xây dựng Tầng API & WebSocket Backend cho Dashboard (Scrape/ML triggers, Cron, Payouts, Live Logs). ✅
- [x] **Task E.4.2:** Kết nối API & WebSocket Frontend (Axios Proxy ngầm). ✅
- [x] **Task E.4.3:** Phát triển Hệ thống Tự động Chấm Điểm Thực Tế & Phản Hồi Vòng Lặp (Real-World Grading). ✅
- [x] **Task E.5:** End-to-end test toàn bộ hệ thống (Backend + Frontend + Tele-Bot). ✅
- [x] **Task E.6:** Nâng cấp Backend lưu cấu hình Inference vào `ModelSignal` & Hiển thị "Top Dự Báo Hôm Nay" lên giao diện Overview Frontend. ✅
- [x] **Task E.7:** Thực thi [Sprint 31: Dashboard Data Gap Fill](../stories/sprint-31-dashboard-gap-fill-plan.md) để lấp đầy 5 khoảng trống Mock Data giữa Frontend và Backend. ✅

### Sprint 18: Lấp Lỗ Hổng Kiến Trúc VLTK (Gap Closure) (Chưa hoàn tất 100%)
> **Tài liệu:** [sprint-18-vltk-gap-closure-plan.md](../stories/sprint-18-vltk-gap-closure-plan.md)
- [x] **Task 18.1:** Mở Rộng Data Pipeline Cá Nhân Hóa & Time-based Engines (Layer 1A). ✅
- [ ] **Task 18.2:** Nâng Cấp Meta-Learner & Thuật Toán Chốt Số (Intersection Consensus). ⏳ *(Gap: Thiếu Features Layer 1C)*
- [x] **Task 18.3:** Quản Lý Vốn & Phân Bổ (Fractional Kelly, Position Router, Drawdown Guard). ✅
- [x] **Task 18.4:** Walk-Forward Backtesting & Tự Động Hóa (TTL Garbage Collection). ✅

### Sprint 19: VLTK MLOps Auto-Rolling Pipeline & Feature Enrichment (Đang làm)
> **Tài liệu:** 
> - [sprint-19-mlops-pipeline-plan.md](../stories/sprint-19-mlops-pipeline-plan.md) (Master Plan v2.0)
> - [sprint-19-module1-upgrade.md](../stories/sprint-19-module1-upgrade.md) (Module 1 Detail)

**Tuần 1: Cốt Lõi Data & Anti-Leakage**
- [ ] **Task 19.1:** Tạo `partition_manifest.json` băm 10 năm thành 120 blocks (Random 50/50 Train/Holdout) và `PartitionGuardedLoader`. ⏳
- [ ] **Task 19.2:** Sửa toàn bộ Rolling Feature, thêm `shift(1)` và viết `test_no_temporal_leakage()`. ⏳
- [ ] **Task 19.3:** Mã hóa Tiết khí (Cyclical Encoding) và thiết lập `Model Registry` (chỉ save model tốt). ⏳

**Tuần 2: 6 Nhánh Module 1 & Bộ phân bổ vốn**
- [ ] **Task 19.4:** Xây dựng `base_stream_trainer.py` và chuẩn hóa 6 trainers (Match 2, Match 3, Top 2, Top 3, Combo 2, Combo 3). ⏳
- [ ] **Task 19.5:** Xây dựng `module1_allocator.py` (Fractional Kelly, Correlation Penalty, Drawdown Protection). ⏳

**Tuần 3: Trí nhớ MLOps, Backtest & Auto-Pipeline**
- [ ] **Task 19.6:** Implement `FeatureCacheManager` để tăng tốc độ lấy Data. ⏳
- [ ] **Task 19.7:** Chạy Backtest với Random Block Subsampling (Baseline vs ML-Driven) và lưu cache kết quả. ⏳
- [ ] **Task 19.8:** Đóng gói class `BacktestReport` chuẩn hóa kết quả đầu ra. ⏳
- [ ] **Task 19.9:** Cập nhật `nightly_maintenance.py`: Incremental Training, Validate AUC, Promote Model và Hot-Reload. ⏳

**Tuần 4: Module 2 & Kẻ Thống Trị Level 1 (Meta-Evolution)**
- [ ] **Task 19.10:** Implement 6 Trainers cho Module 2 (Học Seed Properties). ⏳
- [ ] **Task 19.11:** Phát triển Module 4 Meta-Evolution sử dụng kỹ thuật OOF Stacking để gộp Module 1 & 2. ⏳

### Sprint 20: VLTK Meta-Evolution & Multi-Agent Swarm (Chuẩn bị thực thi)
> **Tài liệu:** [sprint-20-trending-matrix-plan.md](../stories/sprint-20-trending-matrix-plan.md) (Master Plan v3.0)
> Tích hợp tinh hoa từ các mô hình AI Hedge Fund và TradeMaster.

**Tuần 1: Rào chắn rò rỉ (Zero Data-Leakage) & Cấu trúc dữ liệu**
- [x] **Task 20.1:** Rà soát và vá lỗi Temporal Leakage bằng `shift(1)` trên toàn bộ hệ thống tính toán Feature hiện tại.
- [x] **Task 20.2:** Triển khai `PartitionGuardedLoader` (Khóa Hard-Block 5 năm) và `FeatureCacheManager` (Lưu cache Parquet).

**Tuần 2: Xây dựng Trending Matrix & Hiệu ứng Thác đổ (Bleed-over)**
- [x] **Task 20.3:** Xây dựng hàm `build_trending_matrix()` phân rã toàn bộ 27 giải (MB) và 18 giải (MN/MT) thành chuỗi số quán tính.
- [x] **Task 20.4:** Cập nhật `ml_inference_runner.py` để tiêm Cross-Platform Bleed-over (Nhịp độ MN/MT sang MB) theo thời gian thực.

**Tuần 3: Đấu trường Chuyên gia (Multi-Agent Council) & Nghĩa trang**
- [x] **Task 20.5:** Áp dụng Zero-Hallucination Guardrails, chia các Agent thành các Role (Macro, Momentum, Astro, Meta-Optimizer). Cập nhật `probation` Elo (14 ngày thử việc) cho Agent mới.
- [x] **Task 20.6:** Thiết lập **Graveyard Registry** (`graveyard.json`) với kỹ thuật **Fuzzy Hashing** (Similarity > 0.85) để chống Zombie.
- [x] **Task 20.7:** Implement **Genetic Crossover** (Lai ghép gen 50/50 + 10% đột biến) cho các Agent sắp phá sản trước khi tống vào Nghĩa trang.

**Tuần 4: Hệ thống Cân bằng, Đánh giá (PRUDEX) & Circuit Breaker**
- [x] **Task 20.8:** Xây dựng **M7 (Structural Anomaly Detector)** làm Circuit Breaker bảo vệ toàn hệ thống khỏi Thiên Nga Đen.
- [x] **Task 20.9:** Xây dựng **M5 (Regime Detector)** phân loại Chaos/Trending/Ranging bằng Entropy để cấp Multiplier cho các Module.
- [x] **Task 20.10:** Cập nhật Leaderboard sử dụng **PRUDEX-Compass** Normalized (PnL, Win Rate, Drawdown, Recovery, Diversity).
- [x] **Task 20.11:** Đảm bảo **M4 (The Allocator)** được train bằng **OOF Stacking (TimeSeriesSplit)** chống rò rỉ Level-1.
- [x] **Task 20.12:** Khởi chạy Full-Pipeline để Optuna sinh lứa "Chuyên gia" đầu tiên với hệ gen đa dạng.
- [x] **Task 20.12b (Extra):** Đã hoàn tất M6 Huyền Học Feedback Calibrator (Walk-Forward NSGA-II Optuna) sớm hơn dự kiến.

**Tuần 5: Frontend Dashboard & Visualization Upgrades**
- [ ] **Task 20.13:** **M5 & M7 Monitor UI:** Thêm Widget hiển thị "Thời tiết Vĩ mô" (Chaos/Trending/Ranging) và Trạng thái Cầu Dao Tổng (Circuit Breaker Status / KL Divergence Score).
- [ ] **Task 20.14:** **PRUDEX Leaderboard UI:** Tích hợp Radar Chart (Biểu đồ mạng nhện) hiển thị 5 trục sức mạnh của Agent. Thêm Badge hiển thị trạng thái của Agent (Probation, Active, Legend).
- [ ] **Task 20.15:** **Evolution & Graveyard View:** Thêm bảng thống kê "Nghĩa trang" hiển thị tỷ lệ đào thải (Death Rate), số lượng Agent Zombie bị từ chối, và lịch sử Lai ghép Gen (Crossover Lineage).
- [ ] **Task 20.16:** **Daily XAI Report (Explainable AI):** Nâng cấp hệ thống Report (Telegram & Dashboard) để liệt kê rõ: Top số chốt, do Agent nào Top xuất, đi kèm hiệu suất hiện tại của Agent đó (Vốn thực, Tổng PnL, Drawdown, Trạng thái). Đảm bảo tính minh bạch trước khi xuống tiền.

### Sprint 24: Matrix Pattern Mining & Feature Expansion (Hoàn thành)
> **Tài liệu:** [sprint-24-phase2-feature-engineering-plan.md](../stories/sprint-24-phase2-feature-engineering-plan.md)
- [x] **Task 24.1:** Mở rộng kho tàng Vận Lý (Feature Expansion) với 10 Engines: Thần Số, Lạc Thư, Ngũ Hành, Bát Tự...
- [x] **Task 24.2:** Quét đối chiếu Matrix Đa mục tiêu (Top2, Match2, Combo2/3/4).
- [x] **Task 24.3:** Xây dựng cơ chế phát hiện đồng thuận (Cross-Engine Consensus).
- [x] **Task 24.4:** Sinh Blueprint tự động cho các Expert dựa trên dữ liệu quá khứ.

### Sprint 26: Resource Optimization & Matrix Guard (Hoàn thành)
> **Tài liệu:** [sprint-26-resource-optimization.md](../stories/sprint-26-resource-optimization.md)
- [x] **Task 26.1:** Áp dụng Chunked Streaming xử lý file Parquet lớn, ngăn Out of Memory (OOM).
- [x] **Task 26.2:** Áp dụng Stream-to-Final-File Merge (ghi đè an toàn qua final.tmp) cho SQLite.
- [x] **Task 26.3:** Cấu hình MatrixPartitionGuard chặn Future Leakage tại mốc 2024-01-01.

### Sprint 27: PolyWeather Integration - Production Ready (Hoàn thành)
> **Tài liệu:** [sprint-27-polyweather-integration-plan.md](../stories/sprint-27-polyweather-integration-plan.md)
- [x] **Task 27.1:** Tích hợp **DEB Meta-Learner**: Đánh giá dựa trên Brier Advantage thay vì Inverse Error.
- [x] **Task 27.2:** Áp dụng **ReLU Cutoff**: Tự động khóa vốn các chuyên gia thua Baseline ngẫu nhiên.
- [x] **Task 27.3:** Xây dựng **DinhSo Risk Gate**: Cơ chế `VETO` Dormant Match và `DOWNGRADE` khi thị trường Overbought.
- [x] **Task 27.4:** Thiết lập **Daemon Orchestrator**: Tạo health_check loop để kill zombie threads và tự động lấy `/diag` qua Telegram.

### Sprint 29: MLOps V2 - Cải Tiến Toàn Diện 24 Mô Hình ML (Hoàn thành)
> **Tài liệu:** [sprint-29-mlops-v2-upgrade-plan.md](../stories/sprint-29-mlops-v2-upgrade-plan.md)
- [x] **Task 29.1:** Chuyển đổi toàn bộ XGBoost Categorical Encoding từ `pd.get_dummies` sang `pd.factorize()` để chống OOM.
- [x] **Task 29.2:** Sửa lỗi ép kiểu Category thành `0` trong `base_stream_trainer.py` để khôi phục dữ liệu Huyền học cho M1/M2/M3.
- [x] **Task 29.3:** Tinh chỉnh hàm mục tiêu Optuna TPE (không cào bằng PnL âm thành -99999999) trên tất cả file Trainers.
- [x] **Task 29.4:** Bật log hiển thị Optuna (`INFO`) và gỡ bỏ `tree_method='hist'` bị lỗi C++ trên Windows.

### Sprint 32: Top-K Consensus (M8) & Advanced Combinations (Đang làm)
> **Tài liệu:** [meta-ensemble-plan.md](../stories/meta-ensemble-plan.md)
- [x] **Task 32.1:** Code `m8_consensus_engineer.py` tạo bộ Extract Feature (Ma trận đồng thuận) và Multi-label Target.
- [x] **Task 32.2:** Code `trainer_m8_consensus.py` cấu hình thuật toán XGBoost Multi-output.
- [x] **Task 32.3:** Tạo `m8_combo_generator.py` để sinh tổ hợp Combo không giới hạn từ Meta-Model với Budget Cap.
- [x] **Task 32.4:** Nâng cấp `ml_inference_runner.py` để tích hợp M8 và lưu kết quả vào DB.
- [x] **Task 32.5 (Hotfix):** Operationalization Phase 1 - Tái cấu trúc M8 Inference (Pipeline Pattern), dọn dẹp God Object (FeatureEngineer), khắc phục JSON Schema lỗi và vá OperationalError.

### Backlog / Nợ Kỹ Thuật (Technical Debt)

- [x] **Technical Debt 1:** Khôi phục dữ liệu Huyền học 11 năm (Mai Hoa/Tử Vi). ✅

### Sprint 34: Lean Ops v3.0 — CPU Governor & Target Columns (Hoàn thành 2026-06-26)
> **Tài liệu:** [sprint-34-lean-ops-plan.md](../stories/sprint-34-lean-ops-plan.md) | [system-operations-sop.md](../architecture/system-operations-sop.md)

- [x] **S1:** Fix 4 target columns (`match_3_hits`, `is_top_3`, `combo_2_hits`, `combo_3_hits`) trong `feature_engineer.py`. ✅
- [x] **S2:** Xóa `target_map` workaround trong `base_stream_trainer.py` — ánh xạ 1-1 trực tiếp. ✅
- [x] **S3:** Tạo `autotrain_config.json` v3.0 — schema `full_train`/`background_train` + Pydantic Model. ✅
- [x] **S4:** Implement CPU Governor (`_enforce_cpu_limit`) bằng `psutil.suspend/resume` qua daemon thread. ✅
- [x] **S5:** Xóa 3 scheduler jobs dư thừa khỏi `lifespan()`, tích hợp Adaptive Time Slicing. ✅
- [x] **S6:** Tạo `AutoTrainManager.jsx` — tab Frontend quản lý AutoTrain (CPU slider, model tick, adaptive preview). ✅
- [x] **Bug Audit B1:** Fix `NameError` (`start`/`end`) khi `full_train.enabled=False`. ✅ 🔴 Critical
- [x] **Bug Audit B2:** Fix memory leak `RUNNING_PROCESSES` — purge dead processes trước append. ✅ 🟠 High
- [x] **Bug Audit B3:** Fix logic `combo_2_hits`/`combo_3_hits` theo đúng khái niệm Combo 2/3. ✅ 🟠 High
- [x] **Bug Audit B4-B7:** Fix schema fallback, target_col validate, O(n²), CSS group. ✅ 🟡/🟢
- [x] **Rebuild Parquet cache** với `use_cache=False` sau khi fix target columns. ✅

**Còn lại (Manual validation):**
- [ ] **C4:** Vào AutoTrain UI, tick 20 models, bấm ▶ test từng model 1 loop để confirm không crash. ⏳
- [ ] **C5:** Set giờ test, để hệ thống chạy 1 đêm Full Train, kiểm tra log CPU Governor sáng hôm sau. ⏳

### Sprint B: Combo Meta-Learner (Layer 2) — Hoàn thành 2026-06-27
> **Tài liệu:** [sprint-b-combo-meta-learner-plan.md](../stories/sprint-b-combo-meta-learner-plan.md)

**Vấn Top giải quyết:** Loại bỏ hoàn toàn "Lãi Ảo" (Train-Serve Skew) trong mô hình Combo 2/3.  
Cũ: Model Combo train trên target đơn lẻ → đánh giá PnL sai luật.  
Mới: Layer 2 Meta-Learner train trên tổ hợp thật → Virtual Trading đúng luật All-or-Nothing.

- [x] **B1:** Tạo `src/strategy/combo_score_exporter.py` — Export điểm Layer 1 → Parquet. ✅
- [x] **B2:** Tạo `src/strategy/combo_feature_engineer.py` — Ma trận tổ hợp (Co-occur 30d + L1 Scores + Guided Sampling Top-35). ✅
- [x] **B3:** Tạo `src/strategy/combo_pnl_evaluator.py` — PnL Virtual Trading đúng luật Combo. ✅
- [x] **B4:** Tạo `src/strategy/trainers/trainer_combo_meta.py` — Tournament Walk-Forward 5Y. ✅
- [x] **B5-B5.2:** Deprecate `combo_2_hits`/`combo_3_hits` làm Layer-1 ML target, route combo streams vào Meta-Trainer. ✅
- [x] **B6:** Cập nhật `ml_inference_runner.py` — thêm Phase 4.6 (Combo Meta-Learner Inference). ✅
- [x] **B7-TDD:** `test_combo_pnl_evaluator.py` (3 tests PASS) + `test_combo_feature_engineer.py` (Anti-leakage PASS). ✅
- [x] **QA Pro:** 5-Layer Quality Gate toàn diện — Passed. ✅
- [x] **Performance Fix:** O(N) pandas lookup → O(1) set_index. ✅

**Còn lại (Cần chạy sau khi đủ Layer-1 Champions):**
- [ ] **C6:** Kích hoạt `m1_combo2` trong AutoTrain UI → chờ Layer 2 tạo được CB2 Champion đầu tiên. ⏳
- [ ] **C7:** Verify signal `[META - COMBO 2]` xuất hiện trong Dashboard sau Inference. ⏳

### Sprint 35: Match_3 Architecture (Sắp tới)
> **Tài liệu:** [feature-match-3-architecture-plan.md](../stories/feature-match-3-architecture-plan.md)

**Vấn Top giải quyết:** Tách biệt hoàn toàn mô hình Top_3 (1 giải Special) và Match_3 (23 giải MB). Giải quyết lỗi Train-Serve Skew do trộn chung target 3-digit vào matrix 100 dòng của Match_2 bằng Kiến trúc 2-Stage.

- [ ] **Task 35.1:** Refactor `feature_engineer.py`, tạo `build_center_dataset_top3()` và `build_center_dataset_match3()`.
- [ ] **Task 35.2:** Xây dựng `trainer_center_top3.py` và `trainer_center_match3.py`.
- [ ] **Task 35.3:** Cập nhật Inference Pipeline để kết hợp 2-Stage (Center_Digit + Champion Match_2).

### V5 Agentic Trading Upgrade (Đang lên kế hoạch)
> **Tài liệu:**
> - Master Brief: [v5-pb-master.md](../analysis/features/v5-pb-master.md)
> - PRD: [v5-agentic-prd.md](v5-agentic-prd.md)
> - Epics: [v5-agentic-epics.md](v5-agentic-epics.md)

**Epic 0: Predictability Validation v2 (Gatekeeper)**
- [x] **Task V5-0.1:** Chạy `epic0_mi_screening.py` đánh giá Mutual Information. ✅
- [x] **Task V5-0.2:** Chạy `epic0_permutation_test.py` thực hiện Permutation Test quyết định có Signal hay không. ✅ *(Kết quả: SIGNAL_DETECTED)*

**Epic 1: Agentic Core & Bridge Tasks (Đang làm)**
- [x] **Task V5-1.1:** Tích hợp `pydantic-graph`, xây dựng SubagentContextManager. ✅ (Đã code xong `v5_graph_runner.py`)
- [x] **Task V5-1.2:** **Bridge Task (ML Injection):** Trỏ `_isolated_ml_run` về `model_inference.py` để kết nối Graph với XGBoost thật. ✅
- [x] **Task V5-1.3:** **Bridge Task (AlertNode Webhook):** Nối TelegramNotifier vào AlertNode khi Graph Fail. ✅

**Epic 2-10: Các Module Thuật Toán Nâng Cao**
- [x] **Task D.1:** Audit & fix `trainer_de.py` — Config chuyển sang PAYOUT_CONFIG. ✅
- [x] **Task D.2:** Audit & fix `trainer_top3_legacy.py` — Dùng `top3_cost`/`top3_payout` từ config chung. ✅
- [x] **Task D.3:** Audit & fix `trainer_combo_legacy.py` — Hỗ trợ `combo2`/`combo3` + PAYOUT_CONFIG. ✅
- [x] **Task D.4:** Tạo `trainer_center_digit.py` — Kiến trúc 2-Stage (chỉ đoán Tâm Center Digit 0-9, ghép L2). ✅
- [ ] **Task D.5:** Cross-Region breeding — MB DNA → MT, MN. ❌ Chưa code.
- [ ] **Task D.6:** Full integration test — 1 vòng Evolution hoàn chỉnh. ❌ Chưa test.
- [x] **Task D.7 (RESOLVED):** L3 Center Digit đã được thêm vào PRD Section 6.1 (Bảng Streams).

**Phase E: Web Dashboard & Tele-Bot Integration** 📋 (Đang triển khai)
> **Tài liệu:**
> - Dashboard Architecture & UI Design: [dashboard-design.md](../architecture/dashboard-design.md)
> - Technical Risk Assessment: [dashboard-technical-risks.md](../architecture/dashboard-technical-risks.md)
> - Frontend Audit Report: [frontend-audit-report.md](../qa/frontend-audit-report.md)
> - Real-World Grading System Design: [real-world-grading-feedback.md](../analysis/features/real-world-grading-feedback.md)

- [x] **Task E.0:** Thiết kế Web UI cấu hình Telegram Bot an toàn (Zero-Trust) nhúng trong FastAPI (`/bot-setup`).
- [x] **Task E.0.1:** Bổ sung Polling Loop (`start_polling`) và Broadcast Worker vào `lifespan` của FastAPI để Bot thực sự nghe/nhận lệnh.
- [x] **Task E.0.2:** Tự động load Token từ `bot_config.json` khi Server khởi động để duy trì trạng thái Bot.
- [x] **Task E.1:** Thiết kế Architecture cho Frontend Control Center.
- [x] **Task E.2:** Thiết kế UI/UX Dashboard (Config Manager, Pipeline Trigger, Leaderboard, Live Logs).
- [x] **Task E.3:** Tích hợp Telegram Bot với Orchestrator (bắn tín hiệu tự động).
- [x] **Task E.4:** Triển khai Frontend Core UI (React/Vite). ✅
- [x] **Task E.4.1:** Xây dựng Tầng API & WebSocket Backend cho Dashboard (Scrape/ML triggers, Cron, Payouts, Live Logs). ✅
- [x] **Task E.4.2:** Kết nối API & WebSocket Frontend (Axios Proxy ngầm). ✅
- [x] **Task E.4.3:** Phát triển Hệ thống Tự động Chấm Điểm Thực Tế & Phản Hồi Vòng Lặp (Real-World Grading). ✅
- [x] **Task E.5:** End-to-end test toàn bộ hệ thống (Backend + Frontend + Tele-Bot). ✅
- [x] **Task E.6:** Nâng cấp Backend lưu cấu hình Inference vào `ModelSignal` & Hiển thị "Top Dự Báo Hôm Nay" lên giao diện Overview Frontend. ✅
- [x] **Task E.7:** Thực thi [Sprint 31: Dashboard Data Gap Fill](../stories/sprint-31-dashboard-gap-fill-plan.md) để lấp đầy 5 khoảng trống Mock Data giữa Frontend và Backend. ✅

### Sprint 18: Lấp Lỗ Hổng Kiến Trúc VLTK (Gap Closure) (Chưa hoàn tất 100%)
> **Tài liệu:** [sprint-18-vltk-gap-closure-plan.md](../stories/sprint-18-vltk-gap-closure-plan.md)
- [x] **Task 18.1:** Mở Rộng Data Pipeline Cá Nhân Hóa & Time-based Engines (Layer 1A). ✅
- [ ] **Task 18.2:** Nâng Cấp Meta-Learner & Thuật Toán Chốt Số (Intersection Consensus). ⏳ *(Gap: Thiếu Features Layer 1C)*
- [x] **Task 18.3:** Quản Lý Vốn & Phân Bổ (Fractional Kelly, Position Router, Drawdown Guard). ✅
- [x] **Task 18.4:** Walk-Forward Backtesting & Tự Động Hóa (TTL Garbage Collection). ✅

### Sprint 19: VLTK MLOps Auto-Rolling Pipeline & Feature Enrichment (Đang làm)
> **Tài liệu:** 
> - [sprint-19-mlops-pipeline-plan.md](../stories/sprint-19-mlops-pipeline-plan.md) (Master Plan v2.0)
> - [sprint-19-module1-upgrade.md](../stories/sprint-19-module1-upgrade.md) (Module 1 Detail)

**Tuần 1: Cốt Lõi Data & Anti-Leakage**
- [ ] **Task 19.1:** Tạo `partition_manifest.json` băm 10 năm thành 120 blocks (Random 50/50 Train/Holdout) và `PartitionGuardedLoader`. ⏳
- [ ] **Task 19.2:** Sửa toàn bộ Rolling Feature, thêm `shift(1)` và viết `test_no_temporal_leakage()`. ⏳
- [ ] **Task 19.3:** Mã hóa Tiết khí (Cyclical Encoding) và thiết lập `Model Registry` (chỉ save model tốt). ⏳

**Tuần 2: 6 Nhánh Module 1 & Bộ phân bổ vốn**
- [ ] **Task 19.4:** Xây dựng `base_stream_trainer.py` và chuẩn hóa 6 trainers (Match 2, Match 3, Top 2, Top 3, Combo 2, Combo 3). ⏳
- [ ] **Task 19.5:** Xây dựng `module1_allocator.py` (Fractional Kelly, Correlation Penalty, Drawdown Protection). ⏳

**Tuần 3: Trí nhớ MLOps, Backtest & Auto-Pipeline**
- [ ] **Task 19.6:** Implement `FeatureCacheManager` để tăng tốc độ lấy Data. ⏳
- [ ] **Task 19.7:** Chạy Backtest với Random Block Subsampling (Baseline vs ML-Driven) và lưu cache kết quả. ⏳
- [ ] **Task 19.8:** Đóng gói class `BacktestReport` chuẩn hóa kết quả đầu ra. ⏳
- [ ] **Task 19.9:** Cập nhật `nightly_maintenance.py`: Incremental Training, Validate AUC, Promote Model và Hot-Reload. ⏳

**Tuần 4: Module 2 & Kẻ Thống Trị Level 1 (Meta-Evolution)**
- [ ] **Task 19.10:** Implement 6 Trainers cho Module 2 (Học Seed Properties). ⏳
- [ ] **Task 19.11:** Phát triển Module 4 Meta-Evolution sử dụng kỹ thuật OOF Stacking để gộp Module 1 & 2. ⏳

### Sprint 20: VLTK Meta-Evolution & Multi-Agent Swarm (Chuẩn bị thực thi)
> **Tài liệu:** [sprint-20-trending-matrix-plan.md](../stories/sprint-20-trending-matrix-plan.md) (Master Plan v3.0)
> Tích hợp tinh hoa từ các mô hình AI Hedge Fund và TradeMaster.

**Tuần 1: Rào chắn rò rỉ (Zero Data-Leakage) & Cấu trúc dữ liệu**
- [x] **Task 20.1:** Rà soát và vá lỗi Temporal Leakage bằng `shift(1)` trên toàn bộ hệ thống tính toán Feature hiện tại.
- [x] **Task 20.2:** Triển khai `PartitionGuardedLoader` (Khóa Hard-Block 5 năm) và `FeatureCacheManager` (Lưu cache Parquet).

**Tuần 2: Xây dựng Trending Matrix & Hiệu ứng Thác đổ (Bleed-over)**
- [x] **Task 20.3:** Xây dựng hàm `build_trending_matrix()` phân rã toàn bộ 27 giải (MB) và 18 giải (MN/MT) thành chuỗi số quán tính.
- [x] **Task 20.4:** Cập nhật `ml_inference_runner.py` để tiêm Cross-Platform Bleed-over (Nhịp độ MN/MT sang MB) theo thời gian thực.

**Tuần 3: Đấu trường Chuyên gia (Multi-Agent Council) & Nghĩa trang**
- [x] **Task 20.5:** Áp dụng Zero-Hallucination Guardrails, chia các Agent thành các Role (Macro, Momentum, Astro, Meta-Optimizer). Cập nhật `probation` Elo (14 ngày thử việc) cho Agent mới.
- [x] **Task 20.6:** Thiết lập **Graveyard Registry** (`graveyard.json`) với kỹ thuật **Fuzzy Hashing** (Similarity > 0.85) để chống Zombie.
- [x] **Task 20.7:** Implement **Genetic Crossover** (Lai ghép gen 50/50 + 10% đột biến) cho các Agent sắp phá sản trước khi tống vào Nghĩa trang.

**Tuần 4: Hệ thống Cân bằng, Đánh giá (PRUDEX) & Circuit Breaker**
- [x] **Task 20.8:** Xây dựng **M7 (Structural Anomaly Detector)** làm Circuit Breaker bảo vệ toàn hệ thống khỏi Thiên Nga Đen.
- [x] **Task 20.9:** Xây dựng **M5 (Regime Detector)** phân loại Chaos/Trending/Ranging bằng Entropy để cấp Multiplier cho các Module.
- [x] **Task 20.10:** Cập nhật Leaderboard sử dụng **PRUDEX-Compass** Normalized (PnL, Win Rate, Drawdown, Recovery, Diversity).
- [x] **Task 20.11:** Đảm bảo **M4 (The Allocator)** được train bằng **OOF Stacking (TimeSeriesSplit)** chống rò rỉ Level-1.
- [x] **Task 20.12:** Khởi chạy Full-Pipeline để Optuna sinh lứa "Chuyên gia" đầu tiên với hệ gen đa dạng.
- [x] **Task 20.12b (Extra):** Đã hoàn tất M6 Huyền Học Feedback Calibrator (Walk-Forward NSGA-II Optuna) sớm hơn dự kiến.

**Tuần 5: Frontend Dashboard & Visualization Upgrades**
- [ ] **Task 20.13:** **M5 & M7 Monitor UI:** Thêm Widget hiển thị "Thời tiết Vĩ mô" (Chaos/Trending/Ranging) và Trạng thái Cầu Dao Tổng (Circuit Breaker Status / KL Divergence Score).
- [ ] **Task 20.14:** **PRUDEX Leaderboard UI:** Tích hợp Radar Chart (Biểu đồ mạng nhện) hiển thị 5 trục sức mạnh của Agent. Thêm Badge hiển thị trạng thái của Agent (Probation, Active, Legend).
- [ ] **Task 20.15:** **Evolution & Graveyard View:** Thêm bảng thống kê "Nghĩa trang" hiển thị tỷ lệ đào thải (Death Rate), số lượng Agent Zombie bị từ chối, và lịch sử Lai ghép Gen (Crossover Lineage).
- [ ] **Task 20.16:** **Daily XAI Report (Explainable AI):** Nâng cấp hệ thống Report (Telegram & Dashboard) để liệt kê rõ: Top số chốt, do Agent nào Top xuất, đi kèm hiệu suất hiện tại của Agent đó (Vốn thực, Tổng PnL, Drawdown, Trạng thái). Đảm bảo tính minh bạch trước khi xuống tiền.

### Sprint 24: Matrix Pattern Mining & Feature Expansion (Hoàn thành)
> **Tài liệu:** [sprint-24-phase2-feature-engineering-plan.md](../stories/sprint-24-phase2-feature-engineering-plan.md)
- [x] **Task 24.1:** Mở rộng kho tàng Vận Lý (Feature Expansion) với 10 Engines: Thần Số, Lạc Thư, Ngũ Hành, Bát Tự...
- [x] **Task 24.2:** Quét đối chiếu Matrix Đa mục tiêu (Top2, Match2, Combo2/3/4).
- [x] **Task 24.3:** Xây dựng cơ chế phát hiện đồng thuận (Cross-Engine Consensus).
- [x] **Task 24.4:** Sinh Blueprint tự động cho các Expert dựa trên dữ liệu quá khứ.

### Sprint 26: Resource Optimization & Matrix Guard (Hoàn thành)
> **Tài liệu:** [sprint-26-resource-optimization.md](../stories/sprint-26-resource-optimization.md)
- [x] **Task 26.1:** Áp dụng Chunked Streaming xử lý file Parquet lớn, ngăn Out of Memory (OOM).
- [x] **Task 26.2:** Áp dụng Stream-to-Final-File Merge (ghi đè an toàn qua final.tmp) cho SQLite.
- [x] **Task 26.3:** Cấu hình MatrixPartitionGuard chặn Future Leakage tại mốc 2024-01-01.

### Sprint 27: PolyWeather Integration - Production Ready (Hoàn thành)
> **Tài liệu:** [sprint-27-polyweather-integration-plan.md](../stories/sprint-27-polyweather-integration-plan.md)
- [x] **Task 27.1:** Tích hợp **DEB Meta-Learner**: Đánh giá dựa trên Brier Advantage thay vì Inverse Error.
- [x] **Task 27.2:** Áp dụng **ReLU Cutoff**: Tự động khóa vốn các chuyên gia thua Baseline ngẫu nhiên.
- [x] **Task 27.3:** Xây dựng **DinhSo Risk Gate**: Cơ chế `VETO` Dormant Match và `DOWNGRADE` khi thị trường Overbought.
- [x] **Task 27.4:** Thiết lập **Daemon Orchestrator**: Tạo health_check loop để kill zombie threads và tự động lấy `/diag` qua Telegram.

### Sprint 29: MLOps V2 - Cải Tiến Toàn Diện 24 Mô Hình ML (Hoàn thành)
> **Tài liệu:** [sprint-29-mlops-v2-upgrade-plan.md](../stories/sprint-29-mlops-v2-upgrade-plan.md)
- [x] **Task 29.1:** Chuyển đổi toàn bộ XGBoost Categorical Encoding từ `pd.get_dummies` sang `pd.factorize()` để chống OOM.
- [x] **Task 29.2:** Sửa lỗi ép kiểu Category thành `0` trong `base_stream_trainer.py` để khôi phục dữ liệu Huyền học cho M1/M2/M3.
- [x] **Task 29.3:** Tinh chỉnh hàm mục tiêu Optuna TPE (không cào bằng PnL âm thành -99999999) trên tất cả file Trainers.
- [x] **Task 29.4:** Bật log hiển thị Optuna (`INFO`) và gỡ bỏ `tree_method='hist'` bị lỗi C++ trên Windows.

### Sprint 32: Top-K Consensus (M8) & Advanced Combinations (Đang làm)
> **Tài liệu:** [meta-ensemble-plan.md](../stories/meta-ensemble-plan.md)
- [x] **Task 32.1:** Code `m8_consensus_engineer.py` tạo bộ Extract Feature (Ma trận đồng thuận) và Multi-label Target.
- [x] **Task 32.2:** Code `trainer_m8_consensus.py` cấu hình thuật toán XGBoost Multi-output.
- [x] **Task 32.3:** Tạo `m8_combo_generator.py` để sinh tổ hợp Combo không giới hạn từ Meta-Model với Budget Cap.
- [x] **Task 32.4:** Nâng cấp `ml_inference_runner.py` để tích hợp M8 và lưu kết quả vào DB.
- [x] **Task 32.5 (Hotfix):** Operationalization Phase 1 - Tái cấu trúc M8 Inference (Pipeline Pattern), dọn dẹp God Object (FeatureEngineer), khắc phục JSON Schema lỗi và vá OperationalError.

### Backlog / Nợ Kỹ Thuật (Technical Debt)

- [x] **Technical Debt 1:** Khôi phục dữ liệu Huyền học 11 năm (Mai Hoa/Tử Vi). ✅

### Sprint 34: Lean Ops v3.0 — CPU Governor & Target Columns (Hoàn thành 2026-06-26)
> **Tài liệu:** [sprint-34-lean-ops-plan.md](../stories/sprint-34-lean-ops-plan.md) | [system-operations-sop.md](../architecture/system-operations-sop.md)

- [x] **S1:** Fix 4 target columns (`match_3_hits`, `is_top_3`, `combo_2_hits`, `combo_3_hits`) trong `feature_engineer.py`. ✅
- [x] **S2:** Xóa `target_map` workaround trong `base_stream_trainer.py` — ánh xạ 1-1 trực tiếp. ✅
- [x] **S3:** Tạo `autotrain_config.json` v3.0 — schema `full_train`/`background_train` + Pydantic Model. ✅
- [x] **S4:** Implement CPU Governor (`_enforce_cpu_limit`) bằng `psutil.suspend/resume` qua daemon thread. ✅
- [x] **S5:** Xóa 3 scheduler jobs dư thừa khỏi `lifespan()`, tích hợp Adaptive Time Slicing. ✅
- [x] **S6:** Tạo `AutoTrainManager.jsx` — tab Frontend quản lý AutoTrain (CPU slider, model tick, adaptive preview). ✅
- [x] **Bug Audit B1:** Fix `NameError` (`start`/`end`) khi `full_train.enabled=False`. ✅ 🔴 Critical
- [x] **Bug Audit B2:** Fix memory leak `RUNNING_PROCESSES` — purge dead processes trước append. ✅ 🟠 High
- [x] **Bug Audit B3:** Fix logic `combo_2_hits`/`combo_3_hits` theo đúng khái niệm Combo 2/3. ✅ 🟠 High
- [x] **Bug Audit B4-B7:** Fix schema fallback, target_col validate, O(n²), CSS group. ✅ 🟡/🟢
- [x] **Rebuild Parquet cache** với `use_cache=False` sau khi fix target columns. ✅

**Còn lại (Manual validation):**
- [ ] **C4:** Vào AutoTrain UI, tick 20 models, bấm ▶ test từng model 1 loop để confirm không crash. ⏳
- [ ] **C5:** Set giờ test, để hệ thống chạy 1 đêm Full Train, kiểm tra log CPU Governor sáng hôm sau. ⏳

### Sprint B: Combo Meta-Learner (Layer 2) — Hoàn thành 2026-06-27
> **Tài liệu:** [sprint-b-combo-meta-learner-plan.md](../stories/sprint-b-combo-meta-learner-plan.md)

**Vấn Top giải quyết:** Loại bỏ hoàn toàn "Lãi Ảo" (Train-Serve Skew) trong mô hình Combo 2/3.  
Cũ: Model Combo train trên target đơn lẻ → đánh giá PnL sai luật.  
Mới: Layer 2 Meta-Learner train trên tổ hợp thật → Virtual Trading đúng luật All-or-Nothing.

- [x] **B1:** Tạo `src/strategy/combo_score_exporter.py` — Export điểm Layer 1 → Parquet. ✅
- [x] **B2:** Tạo `src/strategy/combo_feature_engineer.py` — Ma trận tổ hợp (Co-occur 30d + L1 Scores + Guided Sampling Top-35). ✅
- [x] **B3:** Tạo `src/strategy/combo_pnl_evaluator.py` — PnL Virtual Trading đúng luật Combo. ✅
- [x] **B4:** Tạo `src/strategy/trainers/trainer_combo_meta.py` — Tournament Walk-Forward 5Y. ✅
- [x] **B5-B5.2:** Deprecate `combo_2_hits`/`combo_3_hits` làm Layer-1 ML target, route combo streams vào Meta-Trainer. ✅
- [x] **B6:** Cập nhật `ml_inference_runner.py` — thêm Phase 4.6 (Combo Meta-Learner Inference). ✅
- [x] **B7-TDD:** `test_combo_pnl_evaluator.py` (3 tests PASS) + `test_combo_feature_engineer.py` (Anti-leakage PASS). ✅
- [x] **QA Pro:** 5-Layer Quality Gate toàn diện — Passed. ✅
- [x] **Performance Fix:** O(N) pandas lookup → O(1) set_index. ✅

**Còn lại (Cần chạy sau khi đủ Layer-1 Champions):**
- [ ] **C6:** Kích hoạt `m1_combo2` trong AutoTrain UI → chờ Layer 2 tạo được CB2 Champion đầu tiên. ⏳
- [ ] **C7:** Verify signal `[META - COMBO 2]` xuất hiện trong Dashboard sau Inference. ⏳

### Sprint 35: Match_3 Architecture (Sắp tới)
> **Tài liệu:** [feature-match-3-architecture-plan.md](../stories/feature-match-3-architecture-plan.md)

**Vấn Top giải quyết:** Tách biệt hoàn toàn mô hình Top_3 (1 giải Special) và Match_3 (23 giải MB). Giải quyết lỗi Train-Serve Skew do trộn chung target 3-digit vào matrix 100 dòng của Match_2 bằng Kiến trúc 2-Stage.

- [ ] **Task 35.1:** Refactor `feature_engineer.py`, tạo `build_center_dataset_top3()` và `build_center_dataset_match3()`.
- [ ] **Task 35.2:** Xây dựng `trainer_center_top3.py` và `trainer_center_match3.py`.
- [ ] **Task 35.3:** Cập nhật Inference Pipeline để kết hợp 2-Stage (Center_Digit + Champion Match_2).

### V5 Agentic Trading Upgrade (Đang lên kế hoạch)
> **Tài liệu:**
> - Master Brief: [v5-pb-master.md](../analysis/features/v5-pb-master.md)
> - PRD: [v5-agentic-prd.md](v5-agentic-prd.md)
> - Epics: [v5-agentic-epics.md](v5-agentic-epics.md)

**Epic 0: Predictability Validation v2 (Gatekeeper)**
- [x] **Task V5-0.1:** Chạy `epic0_mi_screening.py` đánh giá Mutual Information. ✅
- [x] **Task V5-0.2:** Chạy `epic0_permutation_test.py` thực hiện Permutation Test quyết định có Signal hay không. ✅ *(Kết quả: SIGNAL_DETECTED)*

**Epic 1: Agentic Core & Bridge Tasks (Đang làm)**
- [x] **Task V5-1.1:** Tích hợp `pydantic-graph`, xây dựng SubagentContextManager. ✅ (Đã code xong `v5_graph_runner.py`)
- [x] **Task V5-1.2:** **Bridge Task (ML Injection):** Trỏ `_isolated_ml_run` về `model_inference.py` để kết nối Graph với XGBoost thật. ✅
- [x] **Task V5-1.3:** **Bridge Task (AlertNode Webhook):** Nối TelegramNotifier vào AlertNode khi Graph Fail. ✅

**Epic 2-10: Các Module Thuật Toán Nâng Cao**
- [x] **Epic 6:** Autonomous Lifecycle & Data Contracts (Fail-Fast Polling). ✅ DONE - [Kế hoạch](../stories/epic6-autonomous-lifecycle-plan.md)
- [x] **Epic 11:** Unified Report Schema (READ_ONLY Architecture). ✅ DONE - [Kế hoạch](../stories/epic11-unified-report-plan.md)
- [x] **Epic 3:** Hierarchical 2-Stage. ✅ DONE - [Kế hoạch](../stories/epic3-hierarchical-model-plan.md) *(Đã giải quyết ADR-002)*
- [x] **Epic 4:** CMA-ES Evolutionary Gym (Global Gene Optimization). ✅ DONE - [Kế hoạch](../stories/epic4-cmaes-gym-plan.md)
- [x] **Epic 9:** Cross-Stream Portfolio Optimizer. ✅ DONE - [Kế hoạch](../stories/epic9-cross-stream-portfolio-plan.md)
- [x] **Epic 5:** Debate Swarm & XAI (LLM Judge cho XAI). ✅ DONE - [Kế hoạch](../stories/epic5-debate-swarm-plan.md)
- [x] **Epic 2:** Divergence Scanner & Anti-Sniper. ✅ DONE - [Kế hoạch](../stories/epic2-divergence-scanner-plan.md)
- [x] **Epic 7:** Feature Intelligence & Sentinel. ✅ DONE (Core) - [Kế hoạch](../stories/epic7-feature-sentinel-plan.md)
- [x] **Epic 10:** CIO Strategic Brain. ✅ DONE - [Kế hoạch](../stories/epic10-cio-strategic-brain-plan.md)
- [x] **Epic 8:** ClickHouse Data Infra. ✅ DONE (Pending Run) - [Kế hoạch](../stories/epic8-clickhouse-infra-plan.md)

### Epic 12: Vanguard Architecture (Sprint 38-41)
> **Tài liệu:**
> - Kế hoạch gốc: [epic-12-vanguard-architecture-plan.md](../stories/epic-12-vanguard-architecture-plan.md)
> - PRD B3 Circuit Breaker: [prd-epic12-sprint41.md](prd-epic12-sprint41.md)

- [x] **Sprint 38 (A v1 Interim):** Xóa m4_meta cũ, code `a_allocator` với TimeSeriesSplit (chống rò rỉ KFold), refactor Blast Radius. ✅
- [x] **Sprint 39 (B1 Regime Radar):** Code `b1_regime_radar` (HMM), tích hợp vào `orchestrator.py`. ✅
- [x] **Sprint 40 (B2 Calibrator):** Code `b2_calibrator` nắn chỉnh xác suất (Isotonic/Platt), wire vào `a_allocator`. ✅
- [x] **Sprint 41 (B3 Circuit Breaker):** Code cầu dao tổng (KL Divergence + Isolation Forest), auto-reset, shadow mode 7 ngày, chặn đứng Inference nếu thị trường sập. ✅

### Sprint 45: Cloud Pipeline Hardening & Polars Phase 1 (Đã hoàn thành)
> **Tài liệu:** [sprint45-cloud-hardening-polars-plan.md](../stories/sprint45-cloud-hardening-polars-plan.md)

**Mục tiêu:** Sửa dứt điểm lỗi WFO Kaggle trả về Champion bị thiếu features do cache cũ, đồng thời loại bỏ các hotfix string-replace tạm bợ trên cloud. Bước đầu migrate cache sang Polars để chuẩn bị cho Phase 2.

- [x] **Task 45.1:** Fix `auto_mlops.py` & `hub_client.py` exclude `*.parquet` khi đóng gói zip. ✅
- [x] **Task 45.2:** Xóa Hotfix Cell Kaggle, đọc `distance_threshold` từ ENV. ✅
- [x] **Task 45.3:** Fix dung lượng upload (loại trừ file db Optuna khổng lồ). ✅
- [x] **Task 45.4:** Thay `os.system` bằng `subprocess` trong `extract_json_only.ipynb` & validate `encode_maps` bắt buộc có bazi. ✅
- [x] **Task 45.5:** Xây dựng Gatekeeper `smoke_test_champion` check PnL và features trước khi kéo về. ✅
- [x] **Task 45.6:** Standardized encode_maps fallback warning logging trong inference. ✅
- [x] **Task 45.7:** Làm rõ CEMETERY_DISTANCE_THRESHOLD qua ENV variable. ✅
- [x] **Task 45.8:** Sửa độ dài md5 `gene_hash` từ 7 -> 12 ký tự để chống collision. ✅
- [x] **Task 45.9:** Thêm Version Tagging tự động cho Kaggle Dataset Metadata. ✅
- [x] **Task 45.10:** Polars Migration Phase 1 - Tối ưu `read_parquet` / `write_parquet` trong `feature_cache.py`. ✅
- [x] **Task 45.11:** Chạy test suite `test_polars_cache.py` (Pass 100%). ✅

**🏛️ Council Review Post-Fixes (2026-08-03):**
- [x] **GAP-1 CRITICAL FIX:** Khôi phục `*.json` champion models trong ZIP gửi Kaggle — `auto_mlops.py` & `hub_client.py` bỏ `'*.json'` khỏi ignore pattern. Đây là nguyên nhân gốc khiến train cold start 9h+. ✅ 🔴
- [x] **GAP-2 FIX:** Đổi `print()` → `logger.warning()` cho encode_maps fallback trong `model_inference.py`. ✅ 🟡
- [x] **GAP-4 FIX:** Xóa duplicate `logger = logging.getLogger()` trong `feature_cache.py`. ✅ 🟢
- [x] **Pandas4Warning FIX (User):** Thêm `'str'` vào `select_dtypes` trong `base_stream_trainer.py`. ✅ 🟡
- [x] **B2_Calibrator FIX:** Clamp probability `min(1.0, ...)` tránh `ValueError` khi Brier Score > 1.0. ✅ 🔴
- [x] **QA Pro Final:** 101 passed, 1 skipped — toàn bộ test suite xanh sau tất cả fixes. ✅

### Sprint 46: Cross-Region Breeding (Lai tạo liên miền)
- [ ] **Task 46.1:** Khởi tạo cơ chế Cross-Region DNA Crossover (Lấy siêu tham số Miền Bắc để Warm-start hoặc Lai ghép cho đài Miền Trung/Miền Nam).
- [ ] **Task 46.2:** Cập nhật Evolution Engine hỗ trợ đa khu vực (Region-aware fitness scoring).
- [ ] **Task 46.3:** Viết test suite cho luồng Cross-Region.

### Sprint 50: Polars Engine Modernization & Multi-Tier Swarm ML Evolution (Đã hoàn thành)
> **Tài liệu:** [sprint50-polars-and-meta-ml-evolution-plan.md](../stories/sprint50-polars-and-meta-ml-evolution-plan.md)

**Mục tiêu:** Nâng cấp toàn diện Polars Phase 2 & 3 trên toàn hệ thống và tiến hóa học máy cho M8 Consensus & A_Allocator dựa trên kho 500 Swarm Sub-Champions.

- [x] **Task 50.1:** Polars Feature Builder Migration (`feature_engineer.py`, `lottery_tech_builder.py`, `combo_feature_engineer.py`). ✅
- [x] **Task 50.2:** Polars Zero-Copy Dataset Slicing (`base_stream_trainer.py`). ✅
- [x] **Task 50.3:** Polars SQLite DB Scanner (`swarm_subchampion_extractor.py`). ✅
- [x] **Task 50.4:** Euclidean Parameter Diversity Clustering (Top 25 Sub-Champions / stream). ✅
- [x] **Task 50.5:** Đóng gói Registry & Prediction Matrix Parquet ZSTD. ✅
- [x] **Task 50.6:** Polars Consensus Matrix Generator 500-D (`m8_consensus_engineer.py`). ✅
- [x] **Task 50.7:** Multi-Output XGBoost Stacking Classifier with Tiered Weighted Voting (`trainer_m8_consensus.py`). ✅
- [x] **Task 50.8:** Polars Zero-Copy OOF Pivot Engine (`trainer_a_allocator.py`). ✅
- [x] **Task 50.9:** Regime-Conditioned Optuna WFO Evolution (`trainer_a_allocator.py`). ✅
- [x] **Task 50.10:** Post-Cloud Auto-Trigger Hook & Payload Guard (`hub_client.py`). ✅
- [x] **Task 50.11:** Comprehensive Test Suite & Benchmark (100% tests pass, Latency < 50ms, 4 unit test suites). ✅

### Sprint 51: Autonomous Swarm Commander (A_Allocator 2.0) (Đã hoàn thành)
> **Tài liệu:** [sprint51-a-allocator-evolution-plan.md](../stories/sprint51-a-allocator-evolution-plan.md)

**Mục tiêu:** Xây dựng A_Allocator 2.0 Facade, tích hợp 100-D Swarm Consensus Matrix, bộ giải tổ hợp đa mục tiêu 6 Targets (Top2, Top3, Match2, CB2, CB3, CB4) và Dynamic Leverage Policy.

- [x] **Task 51.1:** Swarm Genetic Harvester (`swarm_consensus_matrix.py`). ✅
- [x] **Task 51.2:** Cross-Sectional Tensor Matrix Generator 100x33 (`swarm_consensus_matrix.py`). ✅
- [x] **Task 51.3:** Set Synergy Miner & Joint Probabilities (`combinatorial_portfolio_engine.py`). ✅
- [x] **Task 51.4:** Multi-Target Combinatorial Solver 6 Targets với EV > 0 (`combinatorial_portfolio_engine.py`). ✅
- [x] **Task 51.5:** Dynamic Leverage & Regimes (BALANCED, SNIPER_OVERDRIVE, DEFENSIVE) (`dynamic_leverage_policy.py`). ✅
- [x] **Task 51.6:** Regime-Conditioned Risk Gate (`dynamic_leverage_policy.py`). ✅
- [x] **Task 51.7:** A_Allocator Policy Trainer với Custom Allocator Fitness (`trainer_a_allocator.py`). ✅
- [x] **Task 51.8:** Two-Tier Outer Gate & Bootstrap Confidence Bound (`trainer_a_allocator.py`). ✅
- [x] **Task 51.9:** Unified Facade `A_Allocator` (`src/strategy/a_allocator.py`). ✅
- [x] **Task 51.10:** Archive legacy scripts sang `src/strategy/archive/v1_interim/`. ✅
- [x] **Task 51.11:** Telegram 100% Taxonomy Multi-Target Broadcast Format. ✅
- [x] **Task 51.12:** Dashboard Allocator Widget (`AllocatorWidget.jsx`). ✅

### Sprint 52: ML Efficiency & Living Intelligence Regime Engine (Đã hoàn thành)
> **Tài liệu:** [sprint52-ml-efficiency-upgrade-plan.md](../stories/sprint52-ml-efficiency-upgrade-plan.md) | **Kiến trúc:** [living-intelligence-regime-architecture.md](../architecture/living-intelligence-regime-architecture.md) | **SOP:** [daily-regime-sentinel-sop.md](../architecture/daily-regime-sentinel-sop.md)

**Mục tiêu:** Khóa 11 Champion âm vốn khỏi luồng Live Trade, tích hợp Inference-Time Vector Amplifier, xây dựng Daily Regime Sentinel Agent (18:40), nâng cấp V5 Graph 7 Nodes và thiết lập Zero Data Leakage WFO (Vault 30d, Embargo 5d, Sample Weights).

- [x] **Task 52.1 & 52.2 (Epic 1):** Quarantine Gatekeeper — `active_only=True`, `min_pnl=0.0` trong `SwarmGeneticHarvester` & `load_best_model()`. ✅
- [x] **Task 52.3 & 52.4 (Epic 2):** Anti-Leakage Data Engine — Purged Embargo 5d, The Fresh Vault 30d, Exponential Time-Decay Weights $w_t = e^{\lambda t}$. ✅
- [x] **Task 52.5 & 52.6 (Epic 3):** Vector Gene Encoder & Inference Vector Amplifier — PCA 5-D, Cosine Affinity Modulation, Vector-Filtered Combo Solver. ✅
- [x] **Task 52.7 & 52.8 (Epic 4):** Daily Regime Sentinel Agent (18:40) & V5 Agentic Graph 7 Nodes (`RegimeReadNode` + `VectorAmplifyNode`). ✅
- [x] **Task 52.9 & 52.10 (Epic 5):** Drawdown & Streak Penalized Fitness Metric, Warm-Start Hooks. ✅
- [x] **Task 52.11 & 52.12 (Epic 6):** Sandbox Backtest Audit — Giảm >90% drawdown 60 ngày, Vector Cosine Combinatorial Solver verified. ✅
- [x] **Task 52.13 & 52.14 (Epic 7):** Full 6-Layer QA Pro Certification (23/23 unit tests PASSED) & Brain Sync v2.13.0. ✅

---

### Sprint 2.0: ML Evolution Foundation Layer (Làm trước Phase 6-10)
> **Tài liệu:** [sprint-ml-evolution-stage2-final-v1.2.md](sprint-ml-evolution-stage2-final-v1.2.md) · [Council Review v1.1](Claude%20review/ml-evolution-stage23-review-v1.1.md)

**Mục tiêu:** Xây dựng thư viện nền tảng dùng chung cho Stage 2 & 3 — đóng lớp bug tái diễn lần thứ 3 (atomic write, Vault leakage, artifact naming) trước khi implement Phase 6-10.

#### Task 2.0.1 — state_utils.py (đóng C2, M3)
- [x] **Task 2.0.1:** Tạo `src/mlops/state_utils.py` — `atomic_write()` + `file_lock()` + `load_json_safe()`. ✅
- [x] **Task 2.0.1t:** Viết `tests/test_state_utils.py` — `test_atomic_write_no_corrupt`, `test_file_lock_concurrent_2_processes`, `test_file_lock_timeout_raises`. ✅

#### Task 2.0.2 — vault_guard.py (đóng C4)
- [x] **Task 2.0.2:** Tạo `src/mlops/vault_guard.py` — `assert_active_pool_only()` runtime assertion. ✅
- [x] **Task 2.0.2a:** Gọi `assert_active_pool_only()` ở `AutoFeatureEvolver.discover_features()` (X_train + X_val). ✅
- [x] **Task 2.0.2b:** Gọi `assert_active_pool_only()` ở `SymbolicFeatureMiner.mine_formulas()`. ✅
- [x] **Task 2.0.2c:** Gọi `assert_active_pool_only()` ở caller `DoubleEnsembleSampleReweighter` trong `base_stream_trainer.py`. ✅
- [x] **Task 2.0.2d:** Gọi `assert_active_pool_only()` ở `RegimeRouter.fit()`. ✅
- [x] **Task 2.0.2t:** Viết `tests/test_vault_guard.py` — `test_blocks_vault_dates`, `test_passes_active_pool`. ✅

#### Task 2.0.3 — artifact_naming.py (đóng H5, C1)
- [x] **Task 2.0.3:** Tạo `src/mlops/artifact_naming.py` — `compute_feature_mask_hash()`, `champion_artifact_path()`, `double_ensemble_artifact_path()`, `pca_encoder_artifact_path()`. ✅

#### Task 2.0.4 — _precompute_existing_champion_predictions() (đóng C3)
- [x] **Task 2.0.4:** Thêm method `_precompute_existing_champion_predictions()` vào `base_stream_trainer.py` (~line 1045) & gọi trước outer WFO loop (~line 1625). ✅
- [x] **Task 2.0.4a:** Khai báo `existing_champion_preds_cache` và dùng chung cho Phase 2 (Diversity Gate) + Phase 8 (Marginal IC). ✅

---

### Sprint ML-Evo Phase 6: MAP-Elites 3D Behavioral Grid
> **Tài liệu:** [sprint-ml-evolution-stage2-final-v1.2.md § III](sprint-ml-evolution-stage2-final-v1.2.md) · **Sau Sprint 2.0 hoàn thành**

**Mục tiêu:** Chuyển từ Diversity Gate thụ động sang MAP-Elites chủ động. Phân vùng Champion theo 3D behavioral space.

- [x] **Task 6.1:** Tạo `src/mlops/map_elites_archive.py` — `EliteEntry`, `BehavioralDescriptor`, `MapElitesArchive`. ✅
  - [x] **6.1a:** `MAP_ELITES_CONFIG`: `archive_type="grid"`, `n_cells=125` (=5³), **không** phải `cvt`/200. **(H1 FIX)** ✅
  - [x] **6.1b:** `try_add()` dùng `file_lock()` + `_load()` trước khi quyết định. **(C2 FIX)** ✅
  - [x] **6.1c:** `_save()` dùng `atomic_write()` từ `state_utils`. **(C2 FIX)** ✅
  - [x] **6.1d:** `apply_regime_discount()` dùng age-aware decay — Elite <14 ngày gần như không bị phạt. **(H2 FIX)** ✅
  - [x] **6.1e:** `get_coverage()` và `get_empty_niches_count()` chia cho 125, nhất quán với thực tế. **(H1 FIX)** ✅
- [x] **Task 6.2:** Patch `base_stream_trainer.py` — Phase 6 hook (~line 2295, sau `save_res`). ✅
  - [x] **6.2a:** `feature_mask_hash` lấy từ `compute_feature_mask_hash()` hoặc `gate_metrics_dict["feature_mask_hash"]`, **không** phải `pca_ev_ratio`. **(C1 FIX)** ✅
  - [x] **6.2b:** `avg_daily_bets` tính từ `oos_log_gene`, `temporal_corr` tính từ `val_preds_map` (outer scope). ✅
- [x] **Task 6.3:** Tạo `src/mlops/map_elites_gc.py` — `gc_orphaned_champions()` weekly GC job. **(H3 FIX)** ✅
  - [x] **6.3a:** Move vào `models_champion_archive/`, không xóa thẳng. ✅
  - [x] **6.3b:** Chỉ move file KHÔNG được `archive.cells` VÀ `trade_champions.json` tham chiếu. ✅
- [x] **Task 6.4:** Cập nhật `config/evolution_engine.yaml` — thêm `map_elites: {enabled: true}`. ✅
- [x] **Task 6.t:** Viết `tests/test_map_elites_archive.py` & `tests/test_map_elites_gc.py`: ✅
  - `test_feature_mask_hash_is_hash_not_float` (verify C1)
  - `test_concurrent_try_add_no_data_loss` (verify C2)
  - `test_n_cells_equals_125` (verify H1)
  - `test_age_aware_discount_spares_new_elites` (verify H2)
  - `test_gc_moves_orphaned_champions_only` (verify H3)

---

### Sprint ML-Evo Phase 7: AutoFE — Genetic Feature Discovery
> **Tài liệu:** [sprint-ml-evolution-stage2-final-v1.2.md § IV](sprint-ml-evolution-stage2-final-v1.2.md) · **Song song Phase 6**

**Mục tiêu:** Tự động khám phá feature mới bằng OpenFE + gplearn. Trigger 4 tuần/lần khi diversity_index < 0.30.

- [x] **Task 7.1:** Tạo `src/strategy/feature_builders/auto_feature_evolver.py` — `AutoFeatureEvolver.discover_features()`. ✅
  - [x] **7.1a:** Gọi `assert_active_pool_only(X_train.index)` + `assert_active_pool_only(X_val.index)` ở đầu hàm. **(C4 FIX)** ✅
  - [x] **7.1b:** Walk-Forward Guard: `X_val.index.min() > X_train.index.max()`. ✅
- [x] **Task 7.2:** Tạo `src/strategy/feature_builders/symbolic_feature_miner.py` — `SymbolicFeatureMiner.mine_formulas()`. ✅
  - [x] **7.2a:** Gọi `assert_active_pool_only(X_train.index)` ở đầu hàm. **(C4 FIX)** ✅
- [x] **Task 7.3:** Patch `base_stream_trainer.py` — Phase 7 hook trigger (sau outer filtered_candidates loop). ✅
  - [x] **7.3a:** Dùng `subprocess.Popen` thay `threading.Thread` — tránh GIL contention + exception bị nuốt. **(M2 FIX)** ✅
  - [x] **7.3b:** Persisted timestamp: `cache/autofe_last_run_{stream}.json` + `file_lock` trước khi spawn. **(M3 FIX)** ✅
  - [x] **7.3c:** Điều kiện trigger: `days_since_last >= 28` OR `diversity_index < 0.30`. ✅
- [x] **Task 7.4:** Cập nhật `evolution_engine.yaml` — `autofe_enabled: false`, `autofe_trigger_days: 28`. ✅
- [x] **Task 7.t:** Viết `tests/test_auto_feature_evolver.py` & `tests/test_symbolic_feature_miner.py`. ✅

---

### Sprint ML-Evo Phase 8: Marginal IC Reward
> **Tài liệu:** [sprint-ml-evolution-stage2-final-v1.2.md § VI](sprint-ml-evolution-stage2-final-v1.2.md) · **Sau Sprint 2.0 precompute cache sẵn sàng**

**Mục tiêu:** Thưởng cho candidate có tín hiệu bù trừ pool Champion hiện tại (Marginal IC), thay vì IC thô đơn lẻ.

- [x] **Task 8.1:** Patch `base_stream_trainer.py` — Phase 8 hook (sau `_deduplicate_swarm`, trước outer `for cand in filtered_candidates`). ✅
  - [x] **8.1a:** `_pool_preds_for_ic = list(existing_champion_preds_cache.values())` — **không** lọc `val_preds_map`. **(C3 FIX)** ✅
  - [x] **8.1b:** Log cảnh báo khi `existing_champion_preds_cache` rỗng (chưa có Champion nào). ✅
  - [x] **8.1c:** Thêm `TOP_K_AFTER_RERANK` cap sau `filtered_candidates.sort(...)` — re-rank thực sự ảnh hưởng promotion. **(M1 FIX)** ✅
- [x] **Task 8.2:** Cập nhật `evolution_engine.yaml`: `alpha_ic_weight: 0.0` (TẮT mặc định), `top_k_after_rerank: 5`. ✅
- [x] **Task 8.t:** Viết test `test_marginal_ic_real_pool_differs_from_empty` — assert `|empty_r - real_r| > 1e-6`. **(C3 verify)** ✅

---

### Sprint ML-Evo Phase 9: DoubleEnsemble + RegimeRouter
> **Tài liệu:** [sprint-ml-evolution-stage2-final-v1.2.md § VII](sprint-ml-evolution-stage2-final-v1.2.md) · **Sau Phase 6-8 ổn định ≥ 2 tuần**

**Mục tiêu:** Sample reweighting DoubleEnsemble + Router 3 chuyên gia theo Regime (TrendingUp / HighVolatility / Sideways).

- [x] **Task 9.1:** Tạo/cập nhật `src/mlops/double_ensemble_reweighter.py`. ✅
  - [x] **9.1a:** Thêm `predict_double_ensemble(sub_models, X_test)` — tổng hợp từ 6 sub-model. **(H5 FIX)** ✅
  - [x] **9.1b:** Thêm `save_double_ensemble_artifact()` dùng `double_ensemble_artifact_path()` từ `artifact_naming.py`. **(H5 FIX)** ✅
- [x] **Task 9.2:** Cập nhật `src/strategy/regime_router.py`. ✅
  - [x] **9.2a:** Định nghĩa `REGIME_FEATURE_COLUMNS` rõ ràng (rolling_volatility_7d, hit_rate_trend_14d, ...). **(M4 FIX)** ✅
  - [x] **9.2b:** Thêm `_label_clusters()` — gán nhãn "TrendingUp/HighVolatility/Sideways" theo thống kê cluster, không dùng 0/1/2 tùy tiện. **(M4 FIX)** ✅
  - [x] **9.2c:** Gọi `assert_active_pool_only(regime_dates)` trong `RegimeRouter.fit()`. **(C4 FIX)** ✅
- [x] **Task 9.3:** Patch `base_stream_trainer.py` — Vault Guard trước `_build_xgb_with_double_ensemble()`. **(C4 FIX)** ✅

---

### Sprint ML-Evo Phase 10: Caruana Greedy Stacking
> **Tài liệu:** [sprint-ml-evolution-stage2-final-v1.2.md § VIII](sprint-ml-evolution-stage2-final-v1.2.md) · **Cùng Sprint Phase 9**

**Mục tiêu:** Thay Naive Average ensemble bằng Caruana Greedy Selection tối ưu cho A_Allocator + M8 Consensus.

- [x] **Task 10.1:** Tạo/cập nhật `src/mlops/caruana_ensemble_selector.py`. ✅
  - [x] **10.1a:** Sửa tên class `CasuanaGreedySelector` → `CaruanaGreedySelector` xuyên suốt codebase. **(H4 FIX)** ✅
  - [x] **10.1b:** Thêm `select_bagged(n_bags=5, bag_frac=0.8)` — giảm overfit OOF khi pool ~15 models. **(H4 FIX)** ✅
  - [x] **10.1c:** Caller logic: pool <20 dùng `select_bagged()`, pool ≥20 dùng `select()`. ✅
- [x] **Task 10.2:** Sửa import trong `trainer_m8_consensus.py` và `trainer_a_allocator.py` → `CaruanaGreedySelector`. **(H4 FIX)** ✅
- [x] **Task 10.t:** Viết `tests/test_caruana_greedy_selector.py`:
  - `test_class_name_is_caruana_not_casuana` ✅
  - `test_select_bagged_lower_variance_than_single_run` (pool ~15 models) ✅

---

### Sprint ML-Evo: Verification Gate (Chạy sau khi Phase 6+7+8 stable ≥ 2 tuần)
- [ ] **Verify-1:** `map_elites_archive.json` — mọi entry có `feature_mask_hash` dạng hash 8 ký tự, không phải float.
- [ ] **Verify-2:** Chạy 2 phiên train song song (Cloud + Local) ghi cùng archive — không mất Elite nào (C2 verify).
- [ ] **Verify-3:** `models_champion/` sau 2-3 tuần — không còn file mồ côi (H3 verify).
- [ ] **Verify-4:** QD Score và Diversity Index đo thực tế ≥ 2 tuần — review lại "Dự Phóng Hiệu Quả" trong plan.
- [ ] **Verify-5:** IC pool size trong Phase 8 log > 0 sau khi Sprint 2.0 `_precompute_cache` hoạt động (C3 verify).


