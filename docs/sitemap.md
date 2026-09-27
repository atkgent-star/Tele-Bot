---
title: System Sitemap & LLM Context Map
description: Sơ đồ toàn bộ hệ thống tài liệu và danh mục chỉ mục liên kết dành cho NotebookLM và AI context
keywords: [sitemap, documentation-map, llm-context, notebooklm, quant-engine]
robots: index, follow
---

# 🗺️ Sơ Đồ Hệ Thống Tài Liệu Định Số (System Sitemap)
### (Master Documentation Index & NotebookLM Research Index)

> **Mục tiêu**: Liệt kê toàn bộ các tài liệu chính thức theo từng phân hệ, hỗ trợ điều hướng nhanh và làm nguồn nạp context toàn vẹn cho các mô hình AI/LLM và Google NotebookLM.

---

## 👥 1. Nền Tảng Tri Thức & Người Dùng (Knowledge & Users)
- [`docs/personas/quant-trader-persona.md`](file:///e:/GrowMindset/Dinh%20so/docs/personas/quant-trader-persona.md) — Chân dung người dùng & vai trò vận hành.
- [`docs/jtbd/mlops-continuous-learning.md`](file:///e:/GrowMindset/Dinh%20so/docs/jtbd/mlops-continuous-learning.md) — Khung mục tiêu công việc cốt lõi (JTBD).
- [`docs/flows/mlops-closed-loop-flow.md`](file:///e:/GrowMindset/Dinh%20so/docs/flows/mlops-closed-loop-flow.md) — Sơ đồ quy trình khép kín 8 tầng và Live Inference.
- [`docs/knowledge-base.md`](file:///e:/GrowMindset/Dinh%20so/docs/knowledge-base.md) — Trung tâm tri thức Master Knowledge Base.

---

## 🏛️ 2. Bản Thiết Kế Kiến Trúc Kỹ Thuật (Architecture & Systems)
- [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) — Kiến trúc tổng thể hệ sinh thái Định Số.
- [`docs/architecture/a-allocator-v2-system-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/a-allocator-v2-system-design.md) — Thiết kế A_Allocator V2 & Multi-Target Portfolio.
- [`docs/architecture/combo-stream-dual-layer-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/combo-stream-dual-layer-architecture.md) — Kiến trúc 2 tầng Combo Streams.
- [`docs/architecture/database-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/database-design.md) — Thiết kế cơ sở dữ liệu SQLite WAL & Parquet.
- [`docs/architecture/data-flow-pipelines.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/data-flow-pipelines.md) — Bản đồ luồng dữ liệu thời gian thực.
- [`docs/architecture/pca-usage-map.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/pca-usage-map.md) — Bản đồ nén đặc trưng PCA 5-D.
- [`docs/architecture/auto-heal-engine-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/auto-heal-engine-architecture.md) — **[MỚI v2.13.4]** Kiến trúc Auto-Heal Engine: Smart Incremental Scraper, Startup Hook, Scheduled State Machine, Holiday Guard & ADRs.

---

## 📖 3. Quy Trình Vận Hành Tiêu Chuẩn (Standard Operating Procedures - SOP)
- [`docs/sop/system-operations-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md) — Cẩm nang vận hành Master hệ thống.
- [`docs/sop/sop-a-allocator-v2-governance.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-a-allocator-v2-governance.md) — Quy chuẩn quản trị Quán quân Allocator.
- [`docs/sop/sop-wfo-training.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-wfo-training.md) — Huấn luyện WFO & DSR Gate.
- [`docs/sop/sop-cloud-train-hub.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-cloud-train-hub.md) — Đóng gói Cloud Train Kaggle Hub.
- [`docs/sop/sop-live-inference-risk.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-live-inference-risk.md) — Vận hành Live & Dynamic Circuit Breaker.
- [`docs/sop/sop-zero-data-leakage-and-target-parity.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-zero-data-leakage-and-target-parity.md) — Phòng chống rò rỉ dữ liệu Lag-1.
- [`docs/sop/sop-post-promote-cio-update.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-post-promote-cio-update.md) — 6 chặng tự động hóa hậu thăng hạng Champion & nắn chỉnh P_abs.
- [`docs/sop/sop-leaderboard-debug.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-leaderboard-debug.md) — **[MỚI v2.16.1]** Vận hành, debug & mở rộng phân hệ trên Bảng Xếp Hạng Champions. Bao gồm quy ước đơn vị VNĐ (ADR-007) và quy tắc bộ lọc stream (ADR-008).
- [`docs/sop/sop-cross-machine-setup.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-cross-machine-setup.md) — **[MỚI 2026-09-21]** Quy trình cài đặt môi trường khi mở dự án trên máy mới hoặc sau khi Google Drive sync. Root cause `.venv` poisoned, scripts `setup-new-machine.ps1` & `start-backend.ps1`.
- [`docs/sop/sop-auto-heal-engine.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-auto-heal-engine.md) — **[MỚI v2.13.4]** SOP vận hành & Runbook xử lý sự cố cho Auto-Heal Engine. Bao gồm 4 Incident Scenarios, Daily Checklist và Configuration Reference.

---

## 📚 4. Đặc Tả Giao Tiếp Lập Trình (API References)
- [`docs/api/system-api-reference.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/system-api-reference.md) — Đặc tả toàn diện FastAPI Endpoints & SSE. **[v2.16.1]** Cập nhật schema `/api/leaderboard` với đầy đủ 11 fields mới.
- [`docs/api/trainers-allocator-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/trainers-allocator-api.md) — API các lớp Trainer & Allocator.
- [`docs/api/risk-circuit-breaker-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/risk-circuit-breaker-api.md) — API Dynamic Leverage & Circuit Breakers.
- [`docs/api/telegram-bot-and-signaldb-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/telegram-bot-and-signaldb-api.md) — API Telegram Bot Subsystem & SignalDB.

---

## 🛡️ 5. Kiểm Định Thể Chế & Báo Cáo Chất Lượng (Quality Gates & QA Pro)
- [`docs/qa/qa-pro-report-20260917-leaderboard-audit.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260917-leaderboard-audit.md) — **[MỚI v2.16.1]** Báo cáo QA Pro phiên kiểm toán 13 bugs Leaderboard (2026-09-17). Vitest 5/5 PASS, Vite build exit 0.
- [`docs/qa/qa-pro-report-20260914-a-allocator-hotfix.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260914-a-allocator-hotfix.md) — Báo cáo QA Pro v4.0 Sprint A_Allocator Hotfix (17/17 ACs PASS).
- [`docs/qa/qa-pro-report-20260906.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260906.md) — Báo cáo Institutional Gate v4.0 gốc (320 tests PASS).
- [`docs/stories/sprint-a-allocator-hotfix-plan.md`](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint-a-allocator-hotfix-plan.md) — Kế hoạch Sprint Hotfix Plan v1.1.
- [`docs/planning/requirement-contract-a-allocator-hotfix.json`](file:///e:/GrowMindset/Dinh%20so/docs/planning/requirement-contract-a-allocator-hotfix.json) — Hợp đồng nghiệm thu kỹ thuật.

---

## 🏛️ 6. Kiến Trúc — Ghi Chú Bổ Sung (ADRs)
- [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) — **[v2.16.1]** Đã thêm ADR-007 (Leaderboard Unit Convention) & ADR-008 (Stream Filter Rules).
- [`docs/architecture/auto-heal-engine-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/auto-heal-engine-architecture.md) — **[v2.13.4]** ADR-001 (heal_state.json vs DB), ADR-002 (60s startup delay), ADR-003 (2 attempts hard cap).

---

## 🚀 7. Lịch Sử Phát Hành (Release History)
- [`docs/releases/RELEASE_NOTES_v2.13.4.md`](file:///e:/GrowMindset/Dinh%20so/docs/releases/RELEASE_NOTES_v2.13.4.md) — **[v2.13.4]** Auto-Heal Engine: Smart Incremental Scraper, Startup Recovery Hook & Scheduled Inference State Machine với Holiday Guard.
