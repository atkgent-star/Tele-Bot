---
title: Master Knowledge Base & System Index
description: Trung tâm tra cứu tri thức kỹ thuật toàn diện cho Định Số Quant ML Engine - Hỗ trợ AI, LLM và NotebookLM
keywords: [knowledge-base, index, sitemap, quant-ml, dinhso-engine, architecture]
robots: index, follow
---

# 📚 Trung Tâm Tri Thức Định Số Quant ML Engine
### (Master Knowledge Base & Architecture Index)

> **Mục Đích**: Cung cấp mục lục tra cứu toàn diện, liên kết liền mạch toàn bộ các tài liệu thiết kế, quy trình chuẩn (SOP) và tài liệu tham chiếu API của hệ thống. Tương thích 100% với Google NotebookLM và AI Context Engines.

---

## 👥 0. Tri Thức Người Dùng & Sơ Đồ Vận Hành (Knowledge Foundation)

| Tài Liệu | Mô Tả | Đường Dẫn Nhanh |
|:---|:---|:---:|
| **Hồ Sơ Chân Dung Người Dùng (Personas)** | Chân dung 3 vai trò nòng cốt: Quant ML Researcher, Fund Risk Governor, Production DevOps Operator. | [`quant-trader-persona.md`](file:///e:/GrowMindset/Dinh%20so/docs/personas/quant-trader-persona.md) |
| **Mục Tiêu Nghiệp Vụ Cốt Lõi (JTBD)** | Khung Jobs-To-Be-Done cho chu trình MLOps tự học, quản trị vốn thực và kiểm định thể chế. | [`mlops-continuous-learning.md`](file:///e:/GrowMindset/Dinh%20so/docs/jtbd/mlops-continuous-learning.md) |
| **Sơ Đồ Quy Trình Khép Kín 8 Tầng (Flows)** | Sơ đồ Mermaid & Trình tự Sequence từ thu hoạch, kiểm toán Sandbox, thăng hạng đến Live Inference. | [`mlops-closed-loop-flow.md`](file:///e:/GrowMindset/Dinh%20so/docs/flows/mlops-closed-loop-flow.md) |

---

## 🏛️ 1. Tài Liệu Kiến Trúc Kỹ Thuật (Architecture & Design)

| Tài Liệu | Mô Tả | Đường Dẫn Nhanh |
|:---|:---|:---:|
| **Hệ Thống Kiến Trúc Tổng Thể** | Bản thiết kế kiến trúc toàn diện, Two-Tier Gate, DSR, PCA 5-D và các quyết định thiết kế (ADRs). | [`system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) |
| **Kiến Trúc A_Allocator V2 & Multi-Stream ML** | Thiết kế 4 tầng, Shannon Entropy ($H \approx 6.64$), phân kỳ nội sinh, đối soát 27 giải và Soft-Gate 2 tầng. | [`a-allocator-v2-system-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/a-allocator-v2-system-design.md) |
| **Kiến Trúc 2 Lớp & Tổ Hợp Ngược Combo** | Giải quyết nghịch lý phân vị, toán $C(N, k) \ge T$, Dual-Layer representation và Dynamic Sizing. | [`combo-stream-dual-layer-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/combo-stream-dual-layer-architecture.md) |
| **Thiết Kế Cơ Sở Dữ Liệu** | Thiết kế bảng SQLite WAL, ma trận Parquet và cơ chế cách ly vùng cấm (The Vault Quarantine). | [`database-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/database-design.md) |
| **Bản Đồ Luồng Dữ Liệu** | Luồng dữ liệu chi tiết từ Data Ingestion $\rightarrow$ Feature Engineering $\rightarrow$ WFO $\rightarrow$ Live Inference. | [`data-flow-pipelines.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/data-flow-pipelines.md) |
| **Điều Tra Rò Rỉ Lookahead Bias** | Bóc tách nguyên nhân lệch 97.9% PnL của model 46894495, Lookahead Bias Lag-1, và Target Skew. | [`feature-leakage-and-target-skew-audit.md`](file:///e:/GrowMindset/Dinh%20so/docs/analysis/features/feature-leakage-and-target-skew-audit.md) |
| **Kiến Trúc Bộ Lọc Tự Tin CIO & Ngưỡng P_abs** | Thiết kế phòng thủ xác suất, quét Percentile hòa vốn OOS Audit, và chuỗi cứu hộ 4 tầng. | [`cio-confidence-gate-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/cio-confidence-gate-architecture.md) |
| **Kiến Trúc Auto-Heal Engine** | **[MỚI v2.13.4]** State Machine 4 trạng thái (PENDING/INFERENCE_DONE/NO_DRAW_DAY/ABORTED), Smart Incremental Scraper, 4 Scheduled Jobs, ADRs cho thiết kế phiến. | [`auto-heal-engine-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/auto-heal-engine-architecture.md) |

---

## 📖 2. Quy Trình Vận Hành Tiêu Chuẩn (SOPs)

| Quy Trình | Mã SOP | Đối Tượng Áp Dụng | Đường Dẫn |
|:---|:---:|:---|:---:|
| **Vận Hành Toàn Diện Hệ Thống (Master)** | `SOP-OPS-MASTER-01` | 5 chu kỳ vận hành hàng ngày: Thu thập, Live Trading, MLOps, Cloud Train, Rollback. | [`system-operations-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md) |
| **Huấn Luyện WFO & DSR Gate** | `SOP-QUANT-01` | Walk-Forward Optimization, Optuna TPESampler, Cemetery-Aware, Deflated Sharpe Ratio. | [`sop-wfo-training.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-wfo-training.md) |
| **Đóng Gói & Train Trên Kaggle GPU** | `SOP-MLOPS-02` | Bộ lọc Payload Guard $< 50\text{MB}$, Gửi & Nhận artifacts tự động từ Cloud GPU Hub. | [`sop-cloud-train-hub.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-cloud-train-hub.md) |
| **Vận Hành Live & Quản Trị Vốn** | `SOP-EXEC-03` | Chấm điểm Alpha Synergy, kích hoạt Dynamic Circuit Breaker 3 tầng, cảnh báo Model Decay. | [`sop-live-inference-risk.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-live-inference-risk.md) |
| **Phòng Chống Rò Rỉ & Khớp Nhãn** | `SOP-MLOPS-04` | Nguyên tắc Lag-1 Tuyệt Đối (T-1), chuẩn hóa nhãn cặp Combo 2, Fit-on-Train, Cemetery SOP. | [`sop-zero-data-leakage-and-target-parity.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-zero-data-leakage-and-target-parity.md) |
| **Huấn Luyện & Vận Hành A_Allocator V2** | `SOP-QUANT-05` | Huấn luyện `--stream unified_v2`, kiểm định Soft-Gate, quản trị cách ly `staging/gate_fail/` và nạp vốn động. | [`sop-a-allocator-v2-governance.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-a-allocator-v2-governance.md) |
| **Huấn Luyện, Di Trú & Vận Hành Combo (CB2/CB3)** | `SOP-QUANT-06` | Quy chuẩn search space [1, 15] vé, di trú Dual-Layer, kiểm toán OOS 738 ngày, Live Sizing. | [`sop-combo-stream-governance.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-combo-stream-governance.md) |
| **Tự Động Hóa Thăng Hạng & Nắn Chỉnh P_abs** | `SOP-MLOPS-06` | Chu trình Post-Promote 6 chặng: holdout -> audit -> onnx -> cio_update -> quarantine -> inference. | [`sop-post-promote-cio-update.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-post-promote-cio-update.md) |
| **Vận Hành Auto-Heal Engine** | `SOP-OPS-07` | **[MỚI v2.13.4]** Runbook 4 Incident Scenarios, Daily Checklist, cào thủ công, và configuration reference cho State Machine. | [`sop-auto-heal-engine.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-auto-heal-engine.md) |

---

## 📚 3. Tài Liệu Tham Chiếu Lập Trình (API Reference)

| Phân Hệ API | Chức Năng Chính | Đường Dẫn |
|:---|:---|:---:|
| **Đặc Tả Toàn Diện FastAPI Engine (Master)** | Toàn bộ 42 REST endpoints: Leaderboard, Autonomous MLOps, Autotrain, Cloud Train, Defenses, SSE Stream. | [`system-api-reference.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/system-api-reference.md) |
| **Trainers & Allocators API** | `BaseStreamTrainer`, `compute_deflated_sharpe_ratio()`, `A_Allocator`, `PolicyGene`, `WFOSplitter`. | [`trainers-allocator-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/trainers-allocator-api.md) |
| **Risk Governor & Circuit Breakers API** | `compute_final_stake_fraction()`, `DynamicLeveragePolicy`, `LiveBacktestDivergenceMonitor`. | [`risk-circuit-breaker-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/risk-circuit-breaker-api.md) |
| **Telegram Bot Subsystem & SignalDB** | FastAPI Webhook, Broadcast API, XSS Sanitization, `DailyDraw` (27 giải), `Prediction` & SQLite WAL. | [`telegram-bot-and-signaldb-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/telegram-bot-and-signaldb-api.md) |

---

## 🛡️ 4. Kiểm Định Chất Lượng & Nhật Ký Phát Hành (Quality Gates & Releases)

| Tài Liệu | Nội Dung Chính | Đường Dẫn |
|:---|:---|:---:|
| **Báo Cáo QA Pro v4.0 (Institutional Gate)** | Kiểm định 10 tầng thể chế đạt 100% Green, 320/320 tests pass, 36/36 ACs 3-Tier compliance. | [`qa-pro-report-20260906.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260906.md) |
| **Báo Cáo QA Pro v4.0 (A_Allocator Hotfix)** | Kiểm định 10 tầng thể chế cho Sprint A_Allocator Hotfix v1.1 đạt 100% Green (17/17 ACs verified). | [`qa-pro-report-20260914-a-allocator-hotfix.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260914-a-allocator-hotfix.md) |
| **Kế Hoạch Sprint A_Allocator Hotfix Plan v1.1** | Kế hoạch toàn diện 4 Phase giải quyết dứt điểm 10 lỗi kỹ thuật của A_Allocator và MLOps Dashboard. | [`sprint-a-allocator-hotfix-plan.md`](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint-a-allocator-hotfix-plan.md) |
| **Release Notes v2.12.1** | Điểm nhấn phát hành v2.12.1: Windows CRT Fix, Concurrency Hardening, A_Allocator 2.0 Real ML. | [`RELEASE_NOTES_v2.12.1.md`](file:///e:/GrowMindset/Dinh%20so/docs/releases/RELEASE_NOTES_v2.12.1.md) |
| **Báo Cáo QA Pro v4.0 (P_abs CIO Fix)** | Kiểm định 10 tầng thể chế cho Hotfix P_abs CIO Update đạt 100% Green (5/5 ACs verified). | [`qa-pro-report-20260916-cio-pabs-fix.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260916-cio-pabs-fix.md) |
| **Release Notes v2.13.4 (Auto-Heal Engine)** | **[MỚI]** Auto-Heal Engine: Smart Incremental Scraper, Startup Recovery Hook & Scheduled Inference State Machine. 10/10 QA layers PASSED, 21 regression tests GREEN. | [`RELEASE_NOTES_v2.13.4.md`](file:///e:/GrowMindset/Dinh%20so/docs/releases/RELEASE_NOTES_v2.13.4.md) |
| **Báo Cáo QA Pro v4.0 (Auto-Heal Engine)** | **[MỚI v2.13.4]** Kiểm định 10 tầng Institutional Quality Gate cho Auto-Heal Engine. 20/20 ACs verified, 10/10 unit tests, 21/21 regression PASS. | [`qa-pro-report-20260925-auto-heal-scrape-inference.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20260925-auto-heal-scrape-inference.md) |
| **Báo Cáo QA Pro v4.0 (AutoTrain & ML Audit Hub Hardening)** | **[MỚI v2.13.5]** Kiểm toán toàn diện 15 Findings (F1–F15), 15 ACs (AC-01–AC-15), 17 PRs. 76/76 unit & regression tests 100% GREEN, Frontend Vite build exit 0. | [`qa-pro-report-20261001-autotrain-hardening.md`](file:///e:/GrowMindset/Dinh%20so/docs/qa/qa-pro-report-20261001-autotrain-hardening.md) |

---

## 🔍 5. Chỉ Mục Tra Cứu Khái Niệm Cốt Lõi (Glossary)

* **CPCV (Combinatorial Purged Cross-Validation)**: Kỹ thuật phân chia tập dữ liệu huấn luyện tổ hợp có thanh lọc Lookahead Leakage.
* **DSR (Deflated Sharpe Ratio)**: Chỉ số Sharpe đã được hiệu chỉnh độ lệch và số lượng trials để triệt tiêu may mắn ngẫu nhiên (PBO). Ngưỡng chuẩn: $\text{DSR} \ge 0.95$.
* **The Vault**: Tập dữ liệu Holdout 120 ngày gần nhất được niêm phong tuyệt đối, chỉ phục vụ kiểm toán sau khi mô hình đã đóng băng.
* **Dynamic Circuit Breaker**: Cơ chế tự động giảm vốn $50\% \rightarrow 75\% \rightarrow 100\%$ khi Drawdown 20 ngày chạm các mốc $10\% \rightarrow 20\% \rightarrow 30\%$.
* **Payload Guard**: Bộ lọc bảo vệ đóng gói Cloud Kaggle luôn $< 50\text{MB}$, cấm các tệp `.jsonl` và `.db`.
* **Shannon Entropy ($H$)**: Thước đo mức độ hỗn loạn của phân phối xác suất 100 số, đạt cực đại $\approx 6.64$ bits khi phân phối đều. Mức entropy thấp báo hiệu sự tập trung thông tin của thị trường.
* **Endogenous Divergence**: Độ lệch chuẩn mẫu đo lường sự phân kỳ quan điểm xuyên suốt 6 luồng dự báo độc lập, kích hoạt cơ chế giảm đòn bẩy tự động khi thị trường bất đồng.
* **Staging Gate Fail Quarantine**: Cơ chế cách ly các bộ gen không đạt Two-Tier Soft-Gate vào `models_champion/staging/gate_fail/`, bảo vệ an toàn tuyệt đối cho kho Champion models.
* **Auto-Heal Engine**: Hệ thống tự phục hồi của Dinh Số đảm bảo luôn có số trade mỗi ngày. Bao gồm Startup Hook (60s), 3 Scheduled Jobs (00:05/23:00/10:00) và Holiday Guard State Machine (PENDING → INFERENCE_DONE / NO_DRAW_DAY). Hard cap 2 attempts/ngày chống retry vô tận.
* **Smart Incremental Scraper**: Cơ chế cào số thông minh chỉ thêm ngày còn thiếu (pre-fetch DB 1 lần, skip ngày đã có, invalidate cache 1 lần sau batch). Hiệu suất: 4.56ms cho 10 năm dữ liệu, giảm 100% request thừa.
