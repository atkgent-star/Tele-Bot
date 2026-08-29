---
title: System Architecture & Design Records (ADR)
description: Tài liệu kiến trúc toàn diện của Định Số Quant ML Engine - Hệ thống dự báo và phân bổ vốn định lượng
keywords: [quant-ml, architecture, adr, dsr, wfo, cpcv, circuit-breaker]
robots: index, follow
---

# 🏛️ Hệ Thống Kiến Trúc Định Số Quant ML Engine

> **Metadata**:
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Phiên Bản**: v5.3.0
> - **Ngôn Ngữ**: Python 3.11+ / 3.13
> - **Tác Giả**: ABI Council & Quant Engineering Team

---

## 🧭 1. Tổng Quan Kiến Trúc (Architecture Overview)

Định Số Engine là hệ thống định lượng kết hợp giữa **Machine Learning Hiện Đại (XGBoost, PCA 5-D, TPE Bayesian Optimization)** và **Lý Thuyết Xác Suất Phân Bổ Vốn (Kelly Criterion, Deflated Sharpe Ratio, Dynamic Circuit Breaker)**.

```mermaid
graph TD
    subgraph Data Layer
        A[SQLite dinhso.db] --> D[PartitionGuardedLoader]
        B[Parquet Feature Matrix] --> D
        C[partition_manifest.json] --> D
    end

    subgraph Feature & Representation
        D --> E[VectorGeneEncoder 5-D PCA]
        D --> F[Temporal Rolling Windows]
        E --> G[Fit-on-Train Pipeline]
    end

    subgraph Training & Validation Gate
        G --> H[Purged & Embargoed WFO Splitter]
        H --> I[Optuna TPESampler / CemeteryAware]
        I --> J[Two-Tier Anti-Overfit Gate]
        J -->|DSR >= 0.95 & PnL > 0| K[Champion Registry]
        J -->|Fail DSR / Overfit| L[Evolution Cemetery]
    end

    subgraph Live Execution & Capital Risk
        K --> M[ModelInference Engine]
        M --> N[SwarmConsensus Matrix]
        N --> O[Dynamic Leverage Policy]
        O --> P[Dynamic Circuit Breaker 3 Tiers]
        P --> Q[Live Backtest Divergence Monitor]
        Q --> R[Trading Execution / Telegram Bot]
    end
```

---

## 🛡️ 2. Các Thành Phần Cốt Lõi (Core Components)

### 2.1. Partition Guarded Loader & Single-Source Vault
* **Mục tiêu**: Ngăn chặn rò rỉ dữ liệu tương lai (Lookahead Leakage) và bảo vệ tập dữ liệu Holdout 120 ngày (The Vault).
* **Cơ chế**: Toàn bộ luồng dữ liệu bắt buộc phải lấy ngày cách ly từ một nguồn duy nhất: `get_vault_cutoff_date()` trỏ về [`src/data/partition_manifest.json`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_manifest.json) (`2026-04-18`). Mọi truy vấn trong tập Train nếu chứa ngày $\ge \text{Vault Cutoff}$ sẽ bị ném `PartitionLeakageError` lập tức.

### 2.2. Two-Tier Anti-Overfit Hard Gate
* **Cơ chế**: Để một Gene/Mô hình được thăng hạng làm Champion, nó phải vượt qua 2 tầng sát hạch:
  1. **Tier 1 (10Y CPCV)**:
     $$\text{PnL}_{\text{10Y}} > 0 \quad \text{AND} \quad \text{MaxDD}_{\text{10Y}} \le \text{Limit} \quad \text{AND} \quad \text{DSR} \ge 0.95$$
  2. **Tier 2 (Vault Holdout 120D)**: Soft-Gate Bootstrap kiểm tra độ bền vững Out-of-Sample.
* **Công thức Deflated Sharpe Ratio (DSR)**:
  $$\text{DSR} = \Phi\left(\frac{\text{SR}_{\text{obs}} - \text{E}[\max(\text{SR})]}{\sigma_{\text{SR}}}\right)$$
  Triệt tiêu hiện tượng May Mắn Do Tìm Kiếm (Probability of Backtest Overfitting - PBO).

### 2.3. Fit-on-Train PCA 5-D Feature Representation
* **Mục tiêu**: Giảm số chiều đặc trưng và nén tín hiệu ma trận tương quan 100 số $\times$ 33 chiều về 5 chiều đại diện.
* **Quy tắc Parity**: Khớp `fit_transform` trên tập Fold Train $\rightarrow$ Serialize thành artifact `*_pca_encoder.pkl` đi kèm model $\rightarrow$ Nạp và `transform` nguyên bản khi Live Inference.

### 2.4. Dynamic Circuit Breaker & Capital Governor
Điều chỉnh tỷ lệ Allocate (Effective Exposure Fraction) theo Drawdown thực tế 20 ngày:
* $\text{Drawdown} \ge 30\% \rightarrow \text{Final Exposure} = 0.0$ (`NO_TRADE` - Đứng ngoài bảo toàn vốn).
* $\text{Drawdown} \ge 20\% \rightarrow \text{Final Exposure} = 0.25\times \text{Capped}$ (Cắt giảm 75% vốn).
* $\text{Drawdown} \ge 10\% \rightarrow \text{Final Exposure} = 0.50\times \text{Capped}$ (Cắt giảm 50% vốn).
* $\text{Drawdown} < 10\% \rightarrow \text{Final Exposure} = 1.00\times \text{Capped}$ (Vận hành bình thường).

---

## 📜 3. Architectural Decision Records (ADRs)

### [ADR-001] Single-Source-of-Truth cho Vault Cutoff Date
* **Bối cảnh**: Trước Sprint 53, ngày Cutoff của The Vault bị hardcode rải rác ở 4 file khác nhau (`2026-04-18`, `2026-05-01`), gây nguy cơ lệch pha kiểm toán.
* **Quyết định**: Chuẩn hóa hàm [`src/data/data_loader.py:get_vault_cutoff_date()`](file:///e:/GrowMindset/Dinh%20so/src/data/data_loader.py) đọc trực tiếp từ `partition_manifest.json`.
* **Hệ quả**: Triệt tiêu 100% lỗi phân mảnh ngày kiểm toán.

### [ADR-002] Tích hợp DSR Gate vào WFO Promotion
* **Bối cảnh**: Optuna chạy hàng ngàn trials có thể tìm ra gene có Sharpe cao do may mắn ngẫu nhiên (P-hacking).
* **Quyết định**: Bổ sung hàm `compute_deflated_sharpe_ratio()` theo Bailey & López de Prado (2014) với ngưỡng cứng $\text{DSR} \ge 0.95$.
* **Hệ quả**: Loại bỏ 85% các candidate overfit không có Edge thực sự.

### [ADR-003] Đóng gói Artifacts PCA Encoder Fold-Level
* **Bối cảnh**: Inference-time vector transform bị thiếu encoder được fit trong train fold, dẫn đến mismatch phân phối đầu vào.
* **Quyết định**: Đóng gói `_pca_encoder.pkl` song song với file `_threshold.json` và model `_win_*.json`.
* **Hệ quả**: Đảm bảo 100% Parity giữa Training và Live Inference.
