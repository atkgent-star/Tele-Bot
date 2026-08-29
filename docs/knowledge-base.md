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

## 🏛️ 1. Tài Liệu Kiến Trúc Kỹ Thuật (Architecture & Design)

| Tài Liệu | Mô Tả | Đường Dẫn Nhanh |
|:---|:---|:---:|
| **Hệ Thống Kiến Trúc Tổng Thể** | Bản thiết kế kiến trúc toàn diện, Two-Tier Gate, DSR, PCA 5-D và các quyết định thiết kế (ADRs). | [`system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md) |
| **Thiết Kế Cơ Sở Dữ Liệu** | Thiết kế bảng SQLite WAL, ma trận Parquet và cơ chế cách ly vùng cấm (The Vault Quarantine). | [`database-design.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/database-design.md) |
| **Bản Đồ Luồng Dữ Liệu** | Luồng dữ liệu chi tiết từ Data Ingestion $\rightarrow$ Feature Engineering $\rightarrow$ WFO $\rightarrow$ Live Inference. | [`data-flow-pipelines.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/data-flow-pipelines.md) |
| **Điều Tra Rò Rỉ Lookahead Bias** | Bóc tách nguyên nhân lệch 97.9% PnL của model 46894495, Lookahead Bias Lag-1, và Target Skew. | [`feature-leakage-and-target-skew-audit.md`](file:///e:/GrowMindset/Dinh%20so/docs/analysis/features/feature-leakage-and-target-skew-audit.md) |

---

## 📖 2. Quy Trình Vận Hành Tiêu Chuẩn (SOPs)

| Quy Trình | Mã SOP | Đối Tượng Áp Dụng | Đường Dẫn |
|:---|:---:|:---|:---:|
| **Huấn Luyện WFO & DSR Gate** | `SOP-QUANT-01` | Walk-Forward Optimization, Optuna TPESampler, Cemetery-Aware, Deflated Sharpe Ratio. | [`sop-wfo-training.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-wfo-training.md) |
| **Đóng Gói & Train Trên Kaggle GPU** | `SOP-MLOPS-02` | Bộ lọc Payload Guard $< 50\text{MB}$, Gửi & Nhận artifacts tự động từ Cloud GPU Hub. | [`sop-cloud-train-hub.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-cloud-train-hub.md) |
| **Vận Hành Live & Quản Trị Vốn** | `SOP-EXEC-03` | Chấm điểm Alpha Synergy, kích hoạt Dynamic Circuit Breaker 3 tầng, cảnh báo Model Decay. | [`sop-live-inference-risk.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-live-inference-risk.md) |
| **Phòng Chống Rò Rỉ & Khớp Nhãn** | `SOP-MLOPS-04` | Nguyên tắc Lag-1 Tuyệt Đối (T-1), chuẩn hóa nhãn cặp Combo 2, Fit-on-Train, Cemetery SOP. | [`sop-zero-data-leakage-and-target-parity.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-zero-data-leakage-and-target-parity.md) |

---

## 📚 3. Tài Liệu Tham Chiếu Lập Trình (API Reference)

| Phân Hệ API | Chức Năng Chính | Đường Dẫn |
|:---|:---|:---:|
| **Trainers & Allocators API** | `BaseStreamTrainer`, `compute_deflated_sharpe_ratio()`, `A_Allocator`, `WFOSplitter`. | [`trainers-allocator-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/trainers-allocator-api.md) |
| **Risk Governor & Circuit Breakers API** | `compute_final_stake_fraction()`, `DynamicLeveragePolicy`, `LiveBacktestDivergenceMonitor`. | [`risk-circuit-breaker-api.md`](file:///e:/GrowMindset/Dinh%20so/docs/api/risk-circuit-breaker-api.md) |

---

## 🔍 4. Chỉ Mục Tra Cứu Khái Niệm Cốt Lõi (Glossary)

* **CPCV (Combinatorial Purged Cross-Validation)**: Kỹ thuật phân chia tập dữ liệu huấn luyện tổ hợp có thanh lọc Lookahead Leakage.
* **DSR (Deflated Sharpe Ratio)**: Chỉ số Sharpe đã được hiệu chỉnh độ lệch và số lượng trials để triệt tiêu may mắn ngẫu nhiên (PBO). Ngưỡng chuẩn: $\text{DSR} \ge 0.95$.
* **The Vault**: Tập dữ liệu Holdout 120 ngày gần nhất được niêm phong tuyệt đối, chỉ phục vụ kiểm toán sau khi mô hình đã đóng băng.
* **Dynamic Circuit Breaker**: Cơ chế tự động giảm vốn $50\% \rightarrow 75\% \rightarrow 100\%$ khi Drawdown 20 ngày chạm các mốc $10\% \rightarrow 20\% \rightarrow 30\%$.
* **Payload Guard**: Bộ lọc bảo vệ đóng gói Cloud Kaggle luôn $< 50\text{MB}$, cấm các tệp `.jsonl` và `.db`.
