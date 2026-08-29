---
title: System Architecture v2.13.0
description: Kiến trúc kỹ thuật toàn diện định lượng đa luồng Định Số (DestinyQuant v2.13.0)
tags: [architecture, design, cpcv, living-intelligence, regime-sentinel, a-allocator]
---

# 🏛️ System Architecture v2.13.0: Định Số (DestinyQuant)

> **Phiên bản:** v2.13.0 (Sprint 52 Production Grade)  
> **Cập nhật:** 2026-08-24  
> **Liên kết tham chiếu:** [`prd.md`](../planning/prd.md) · [`living-intelligence-regime-architecture.md`](living-intelligence-regime-architecture.md) · [`daily-regime-sentinel-sop.md`](daily-regime-sentinel-sop.md) · [`sprint52-ml-efficiency-upgrade-plan.md`](../stories/sprint52-ml-efficiency-upgrade-plan.md) · [`sprint51-a-allocator-evolution-plan.md`](../stories/sprint51-a-allocator-evolution-plan.md)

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

---

### 2.6. Living Intelligence Regime Engine & V5 Graph 7 Nodes (Sprint 52)
* **Tài liệu chi tiết:** [`docs/architecture/living-intelligence-regime-architecture.md`](living-intelligence-regime-architecture.md) | [`docs/architecture/daily-regime-sentinel-sop.md`](daily-regime-sentinel-sop.md)
* **Quarantine Gatekeeper:** Tự động khóa $100\%$ các Champion có $PnL \le 0$ (loại bỏ hoàn toàn các lệnh Match3 thua lỗ) trong [`SwarmGeneticHarvester`](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_consensus_matrix.py) và [`model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py).
* **Daily Regime Sentinel Agent:** Tự động kích hoạt lúc 18:40 tại [`src/pipeline/regime_sentinel.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/regime_sentinel.py) để đo Shannon Entropy $H(t)$, khoảng cách Cosine Drift, và xuất bản tin `cache/regime_state_YYYYMMDD.json`.
* **Inference-Time Vector Amplifier:** [`src/strategy/vector_gene_encoder.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/vector_gene_encoder.py) khuếch đại điểm số theo Cosine Affinity với Alpha Centroid mà không cần retrain model cũ.
* **V5 Agentic Pipeline 7 Nodes:** `FetchDataNode` $\to$ `RegimeReadNode` $\to$ `ValidateDataNode` $\to$ `InferenceNode` $\to$ `VectorAmplifyNode` $\to$ `StoreResultNode` $\to$ `AlertNode`.

---

### 2.7. Autonomous Swarm Commander: A_Allocator 2.0 (Sprint 51)
* **Tài liệu chi tiết:** [`docs/stories/sprint51-a-allocator-evolution-plan.md`](../stories/sprint51-a-allocator-evolution-plan.md)
* **Facade Module:** [`src/strategy/a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/a_allocator.py) kết nối `SwarmConsensusMatrixEngine`, `CombinatorialPortfolioEngine`, và `DynamicLeveragePolicy`.
* **Bộ giải 6 Targets:** Tự động giải và phân bổ tối ưu vốn cho 6 mục tiêu (Top2, Top3, Match2, CB2, CB3, CB4) theo chuẩn Payout Offline và trần rủi ro tối đa $15\%$ vốn (`MAX_EFFECTIVE_EXPOSURE = 0.15`).

