---
title: System Architecture v2.9.0
description: Kiến trúc kỹ thuật toàn diện định lượng đa luồng Định Số (DestinyQuant v2.9.0)
tags: [architecture, design, cpcv, regime-vectors, dynamic-sizing]
---

# 🏛️ System Architecture v2.9.0: Định Số (DestinyQuant)

> **Phiên bản:** v2.9.0 (Sprint 49 Production Grade)  
> **Cập nhật:** 2026-08-17  
> **Liên kết tham chiếu:** [`prd.md`](../planning/prd.md) · [`rolling-vault-and-regime-vector-architecture.md`](rolling-vault-and-regime-vector-architecture.md) · [`system-operations-sop.md`](system-operations-sop.md)

---

## 1. Sơ Đồ Kiến Trúc Tổng Thể (High-Level Architecture Diagram)

```mermaid
graph TD
    %% TẦNG 1: DỮ LIỆU & PHÂN VÙNG
    subgraph DataLayer ["1. DATA & ZERO-LEAKAGE PARTITIONING LAYER"]
        A1[Daily Draw Scraper 18:35] --> A2[(dinhso.db - SQLite WAL)]
        A3[Vanly Astro API / Offline Batch] --> A2
        A2 --> A4[PartitionGuardedLoader 10.2Y]
        A5[partition_manifest.json] -->|121 Active + 4 Vault = 125 Blocks| A4
    end

    %% TẦNG 2: ĐẶC TRƯNG HỌC & REGIME VECTORS
    subgraph FeatureLayer ["2. FEATURE MATRIX & 16-D REGIME VECTORS (T-1 ISOLATION)"]
        A4 --> B1[FeatureCacheManager - Parquet / Polars]
        B1 --> B2[Stats Features: Freq, Dormancy, Repeat]
        B1 --> B3[Vận Lý Features: Bát Tự, Kỳ Môn, Ngũ Hành]
        B1 --> B4["MarketRegimeVectorBuilder (16D)"]
        B4 --> B4a["Phân lớp 1: Distribution Drift (W1, H, Gini, Kurt)"]
        B4 --> B4b["Phân lớp 2: Markov Dynamics (λ2, H_trans, Reversal, Drift)"]
        B4 --> B4c["Phân lớp 3: Spectral Fourier FFT (90d window ~45 bins)"]
        B4 --> B4d["Phân lớp 4: Latent PCA Snapshot (z1..z4)"]
    end

    %% TẦNG 3: MÔ HÌNH CƠ SỞ & CPCV OPTUNA
    subgraph ModelLayer ["3. MULTI-STREAM BASE MODELS & CPCV TOURNAMENT"]
        B2 & B3 & B4 --> C1[M1: Thống Kê Vĩ Mô XGBoost]
        B2 & B3 & B4 --> C2[M2: Cá Nhân Hóa VLTK XGBoost]
        B2 & B3 & B4 --> C3[M3: Autoregressive Feedback XGBoost]
        C1 & C2 & C3 --> C4[CPCV 5-Fold Evaluator with Purged Boundaries]
        C4 --> C5["Two-Tier Soft-Gate (Bootstrap Resampling 1000x)"]
        C5 -->|PASS Gate| C6[(models_champion/ - JSON & Joblib)]
    end

    %% TẦNG 4: META-LEARNERS & PORTFOLIO ALLOCATION
    subgraph MetaLayer ["4. META-LEARNER SWARM & ALLOCATION ENGINE"]
        C6 --> D1[M8: Consensus Swarm Ranker]
        C6 --> D2[Layer 2: Combo Meta-Learner C_n^2 Evaluator]
        C6 --> D3[A_Allocator: Multi-Output Regressor Portfolio Commander]
        D1 & D2 & D3 --> D4[CIO Confidence Advisor]
    end

    %% TẦNG 5: QUẢN TRỊ RỦI RO & PHÁT LỆNH
    subgraph ExecutionLayer ["5. DYNAMIC SIZING CONTROLLER & DISPATCH"]
        D4 & B4 --> E1["DynamicSizingController (K_T)"]
        E1 -->|Trend rõ ràng| E1a["CONCENTRATED_ALPHA (Kelly 1.0)"]
        E1 -->|Nhiễu nhẹ| E1b["DEFENSIVE_SHIELD (Kelly 0.5)"]
        E1 -->|Hỗn loạn cực độ| E1c["SYSTEM_PASS (K=0)"]
        E1a & E1b & E1c --> E2[DinhSo Engine & Telegram Bot Dispatch]
        E2 --> E3[React Control Center Dashboard SPA]
    end
```

---

## 2. Các Phân Tầng Kỹ Thuật Chi Tiết

### 2.1. Phân Tầng Dữ Liệu & Phân Vùng Không Rò Rỉ (Partitioning Layer)
* **Quy mô dữ liệu:** 10.2 năm lịch sử (`2016-06-01` $\to$ `2026-08-15`, 3,728 ngày).
* **Cấu trúc phân vùng 125 Blocks (`partition_manifest.json`):**
  * `Active Pool`: 121 Blocks (Block 0 $\to$ Block 120, gồm 120 blocks 30 ngày chuẩn + Block 118 là Partial Block 18 ngày).
    * `Train Pool`: 60 Blocks ngẫu nhiên được mở cho Optuna huấn luyện.
    * `Holdout Pool`: 61 Blocks đóng kín để kiểm định Out-Of-Sample.
  * `The Vault Holdout`: 4 Blocks gần nhất (Block 121 $\to$ 124 = 120 ngày liên tục) làm chốt chặn bảo vệ cuối cùng trước khi đưa mô hình ra Live.
* **Cơ chế chống rò rỉ (Zero-Leakage Mandate):**
  * [`PartitionGuardedLoader`](file:///e:/GrowMindset/Dinh%20so/src/data/partition_loader.py) sử dụng `set(unique_dates)` tối ưu hóa, tự động chặn và ném ngoại lệ `PartitionViolationError` nếu dữ liệu Holdout/Vault lọt vào luồng huấn luyện.

---

### 2.2. Ma Trận Đặc Trưng & 16-D Market Regime Vectors
* **Module cốt lõi:** [`src/strategy/feature_builders/market_regime_builder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_builders/market_regime_builder.py)
* **Nguyên tắc thời gian:** Chỉ sử dụng dữ liệu $[T - \text{max\_window} \to T-1]$. Ngày $T$ được cô lập 100%.
* **Kiến trúc 16 chiều:**

| Phân lớp | Kích thước | Các chiều đo lường | Cửa sổ thời gian | Mục đích định lượng |
|---|:---:|---|:---:|---|
| **1. Distribution Drift** | 4D | $W_1$ (Wasserstein), $H$ (Entropy), Gini, Kurtosis | 30 ngày | Đo lường mức độ lệch khỏi phân phối đều và độ tập trung năng lượng. |
| **2. Markov Dynamics** | 4D | $\lambda_2$ (Spectral Gap), $H_{\text{trans}}$, Reversal Rate, State Drift | 30 ngày | Đánh giá tính chuyển dịch trạng thái đầu số và tính dừng của chuỗi. |
| **3. Spectral Fourier FFT** | 4D | High/Low Ratio, Spectral Flatness, Dominant Freq, Total Energy | **90 ngày** (~45 bins Nyquist) | Phát hiện chu kỳ dao động ẩn và sóng cộng hưởng dài hạn. |
| **4. Latent Space PCA** | 4D | $z_1, z_2, z_3, z_4$ | 30 ngày | Nén không gian ẩn từ 100 số, serialize theo snapshot tháng (`pca_YYYYMM.pkl`). |

* **Hiệu năng:** Ứng dụng **Vectorized 2D Numpy Coordinate Indexing (`np.add.at`)**, cho phép tính toán ma trận toàn bộ 10 năm chỉ trong **5 mili-giây (0.005s)**.

---

### 2.3. Hệ Thống Kiểm Duyệt Hai Tầng (Two-Tier Outer Gate with Bootstrap)
* **Tier 1 (10-Year Active Pool Gate):**
  * $10Y \text{ Kelly PnL} \ge \text{min\_pnl}$
  * $\text{Max Drawdown}_{10Y} \le \text{limit\_dd}$
  * $\text{Max Loss Streak}_{10Y} \le \text{limit\_streak}$
* **Tier 2 (The Vault 120-Day Soft-Gate):**
  * Thay thế ngưỡng tĩnh cứng nhắc bằng **Bootstrap Resampling (1,000 resamples)**:
    $$\text{Point Estimate} \ge -0.5 \times \sigma_{\text{bootstrap}}$$
  * Bảo vệ các Siêu Gene có tỷ lệ Sharpe cao nhưng PnL âm nhẹ ngẫu nhiên do cỡ mẫu nhỏ ($N=120$).

---

### 2.4. Động Cơ Điều Khiển Quy Mô Lệnh Động (Dynamic Multi-Stream Sizing Controller)
* **Module:** [`src/strategy/dynamic_sizing_controller.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_sizing_controller.py)
* **Công thức toán học:**
  $$K_T = \text{clip}\left(\text{Round}\left(K_{\text{base}} \times \left[ 1 - \alpha \cdot \frac{W_1(T-1) - \mu_W}{\sigma_W} + \beta \cdot \frac{H(T-1) - \mu_H}{\sigma_H} \right]\right), K_{\min}, K_{\max}\right)$$
* **3 Chế độ điều tiết vốn:**
  1. `CONCENTRATED_ALPHA`: Thị trường có Trend ($W_1 > \mu_W, H \le \mu_H$) $\to$ Co cụm các cặp số mạnh nhất, 100% Kelly factor.
  2. `DEFENSIVE_SHIELD`: Thị trường bình thường hoặc nhiễu $\to$ Mở rộng dàn số để phòng thủ tỷ lệ Hit, 50% Kelly factor.
  3. `SYSTEM_PASS`: Thị trường hỗn loạn cực độ ($H > \mu_H + 1.2\sigma_H$) kết hợp điểm tin cậy thấp $\to$ Đứng ngoài thị trường ($K_T = 0$), bảo toàn 100% vốn.

---

### 2.5. Vận Hành Tự Động Hóa & Hạ Tầng MLOps
* **Monthly Vault Rotator (`src/data/vault_rotator.py`):** Tự động thực thi vào ngày 01 hàng tháng theo chuỗi 6 bước bất biến:
  $$\text{Manifest Shift} \longrightarrow \text{PCA Refit} \longrightarrow \text{Retrain M1/M2/M3} \longrightarrow \text{Retrain M8} \longrightarrow \text{Retrain Allocator} \longrightarrow \text{CIO Advisory}$$
* **Cloud GPU Hub Client (`src/mlops/hub_client.py`):** Đóng gói payload nhẹ (< 50MB) an toàn qua bộ lọc 3 lớp, tự động submit job song song qua 5 Shards Kaggle GPU.
