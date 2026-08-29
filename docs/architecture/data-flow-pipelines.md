---
title: Data Flow & End-to-End Execution Pipelines
description: Bản đồ luồng dữ liệu chi tiết từ Data Ingestion, Trích xuất đặc trưng, Huấn luyện WFO, Đóng gói Cloud đến Live Inference
keywords: [data-flow, pipelines, ingestion, wfo-training, cloud-packaging, inference]
robots: index, follow
---

# 🔄 Luồng Dữ Liệu & Quy Trình Xử Lý Hệ Thống

> **Metadata**:
> - **Module**: Ingestion, Feature Pipeline, Training Pipeline, Cloud Sync, Live Execution
> - **Độ Trễ Mục Tiêu (Latency SLA)**: Ingestion < 2.0s, Live Inference < 200ms

---

## 🌊 1. Toàn Cảnh Luồng Dữ Liệu (End-to-End Flow)

```mermaid
sequenceDiagram
    autonumber
    participant Web as Web Crawlers
    participant DB as SQLite dinhso.db
    participant Feat as Feature Engineering & PCA
    participant WFO as WFO Trainer & DSR Gate
    participant Hub as Cloud GPU Hub (Kaggle)
    participant Reg as Champion Registry
    participant Live as Model Inference Engine
    participant Risk as Dynamic Circuit Breaker
    participant Tele as Telegram Notification

    Web->>DB: 1. Cào Match hàng ngày (18h30)
    DB->>Feat: 2. Nạp dữ liệu qua PartitionGuardedLoader
    Feat->>Feat: 3. Sinh 33 features + PCA 5-D Fit-on-Train
    Feat->>WFO: 4. Chạy Walk-Forward Optimization (10Y CPCV)
    WFO->>Hub: 5. [Tùy chọn] Đóng gói Payload < 50MB gửi Kaggle GPU
    Hub-->>WFO: 6. Nhận Champion Genes + Weights
    WFO->>WFO: 7. Sát hạch DSR >= 0.95 & PnL > 0 (Two-Tier Gate)
    WFO->>Reg: 8. Đăng ký Champion (Models + PCA Encoders)
    Reg->>Live: 9. Nạp mô hình & Transform PCA cho ngày hôm nay
    Live->>Risk: 10. Chấm điểm ma trận -> Đưa qua Circuit Breaker
    Risk->>Risk: 11. Kiểm tra Drawdown -> Tính Effective Stake Fraction
    Risk->>Tele: 12. Gửi đề xuất lệnh & Báo cáo quản trị vốn (17h00)
```

---

## ⚙️ 2. Chi Tiết Các Tầng Xử Lý (Pipeline Stages)

### 2.1. Giai Đoạn 1: Tiền Xử Lý & Trích Xuất Đặc Trưng (Feature Engineering)
* **Đầu vào**: Dữ liệu Match từ `dinhso.db` với cờ `is_inference == 0` cho tập lịch sử và `is_inference == 1` cho ngày tiếp theo.
* **Xử lý**:
  * Tần suất số xuất hiện trong 3/5/10/30/90 ngày.
  * Tín hiệu Vạn Lý & Mai Hoa Dịch Số từ `VanlyClient`.
  * Tín hiệu Thiên văn hành tinh (Astro aspects).
  * **PCA 5-D Transform**: `VectorGeneEncoder.fit_transform()` được áp dụng độc quyền trên Fold Train của WFO.

### 2.2. Giai Đoạn 2: Huấn Luyện & Sát Hạch (WFO & DSR Gate)
* **Thuật toán**: XGBoost kết hợp Optuna TPESampler và `CemeteryAwareSampler` để né tránh các cụm gene đã tử trận trong lịch sử.
* **Thời gian đệm (Embargo)**: Tự động ngắt 30 ngày giữa tập Train và Val để triệt tiêu độ trễ của các biến động trung bình động (MA30).
* **Kiểm định DSR**: Tính toán Deflated Sharpe Ratio dựa trên số lượng Trials đã duyệt. Nếu $\text{DSR} < 0.95$, gene bị loại bỏ ngay lập tức dù PnL trên mẫu cao.

### 2.3. Giai Đoạn 3: Đóng Gói Cloud & Đồng Bộ (Cloud GPU Hub)
* **Cơ chế lọc Payload Guard**: File [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py) chỉ cho phép đóng gói các file `*.json`, `*.joblib`, `*.pkl` dưới 50MB. Cấm tuyệt đối `*.jsonl` (OOS Audit) và file `.db` lớn để giữ dung lượng ZIP $\approx 47.8\text{ MB}$.
* **Kaggle Kernel Sync**: Kaggle chạy GPU huấn luyện song song 6 luồng $\rightarrow$ Tự động Callback về máy chủ Hub $\rightarrow$ Client tải artifacts về và thăng hạng Champion tự động.

### 2.4. Giai Đoạn 4: Dự Báo Trực Tuyến & Kiểm Soát Rủi Ro (Live Inference & Risk Control)
1. Tải Champion Model và PCA Encoder tương ứng từ `models_champion/`.
2. Biến đổi dữ liệu ngày hôm nay bằng đúng `_pca_encoder.pkl`.
3. Sinh điểm số xác suất cho 100 số $\rightarrow$ Trích xuất Top số dự báo.
4. Đưa qua **Dynamic Circuit Breaker** để xác định trạng thái thị trường (`NO_TRADE`, `DEFENSIVE`, `BALANCED`, `SNIPER_OVERDRIVE`) và tính toán tỷ lệ vốn chính xác.
5. Giám sát độ phân kỳ (Live vs Backtest Divergence Monitor).
