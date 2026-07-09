---
title: System Design & Architecture
description: Kiến trúc kỹ thuật và Database Schema
tags: [architecture, design, database]
---

# System Architecture: Định Số

> **[CẬP NHẬT 2026-05-30]**: Hệ thống đang được nâng cấp lên Kiến trúc Đấu trường Đa Luồng 7 Tầng. Chi tiết xem tại: [multi-stream-architecture.md](../stories/multi-stream-architecture.md)
> **[CẬP NHẬT 2026-05-31]**: Bổ sung Evolution Engine v2 vào Tầng 6. Chi tiết: [evolution-engine-design.md](evolution-engine-design.md)
> **[CẬP NHẬT 2026-05-31]**: Tích hợp Frontend cấu hình Telegram Bot qua FastAPI StaticFiles: [feature-telegram-bot-ui-plan.md](../stories/feature-telegram-bot-ui-plan.md)
> **[CẬP NHẬT 2026-06-06]**: Nâng cấp Kiến trúc MLOps v2.0 (Chống Data Leakage, Caching, Ensemble of Ensembles). Chi tiết: [sprint-19-mlops-pipeline-plan.md](../stories/sprint-19-mlops-pipeline-plan.md)

## 1. High-Level Architecture (Microservice)
Định Số chạy độc lập bằng Python, giao tiếp với hệ sinh thái qua API:
- **Core Engine (Python)**: Xử lý logic Backtest (VectorBT), Scraper (BeautifulSoup), ML Optimizer (Scikit-learn).
- **Vanly Gateway (NodeJS - localhost:5173)**: Cung cấp API Huyền học (Can Chi, Quẻ Mai Hoa).
- **Telegram Server**: Giao diện người dùng.
- **Database (SQLite)**: Lưu trữ dữ liệu lịch sử (Local, siêu tốc độ).

## 2. Lựa Chọn Tech Stack
| Component | Technology | Lý Do |
|---|---|---|
| **Language** | Python 3.11+ | Hệ sinh thái Data/ML vô đối (Pandas, VectorBT). |
| **Database** | SQLite (via aiosqlite/SQLAlchemy) | Gọn nhẹ, không cần setup DB server phức tạp cho MVP. |
| **Scraper** | httpx + BeautifulSoup4 | Async crawling nhanh chóng. |
| **Backtester** | VectorBT | Backtest triệu kịch bản bằng vectorization (Numpy), siêu nhanh. |
| **Bot UI** | python-telegram-bot | Hỗ trợ async native tốt nhất. |

## 3. Database Schema (ERD)
```mermaid
erDiagram
    daily_draws ||--o{ predictions : validates
    
    daily_draws {
        string date PK "YYYY-MM-DD"
        string special_prize
        string first_prize
        json all_prizes "Mảng chứa toàn bộ signal"
        json metadata "Thêm thông tin Can Chi ngày"
        timestamp created_at
    }
    
    predictions {
        uuid id PK
        string date FK
        string hexagram_main "Quẻ Chủ"
        string hexagram_mutual "Quẻ Hỗ"
        string hexagram_changed "Quẻ Biến"
        string predicted_numbers "Array các số dự đoán"
        boolean is_correct "Hit hay trượt"
        float confidence_score "Điểm ML"
        timestamp created_at
    }
    
    ml_weights {
        int id PK
        string model_version
        json weights "Trọng số từng quẻ/can chi"
        float win_rate_backtest
        timestamp updated_at
    }
```

## 4. API Contracts (Gọi sang Vanly)
**GET http://localhost:5173/api/astro/meihua**
- **Input**: `{ "date": "2026-05-29T10:00:00Z" }`
- **Output**:
  ```json
  {
    "success": true,
    "data": {
      "hexagram": {
        "main": { "id": 1, "name": "Thuần Càn" },
        "mutual": { "id": 43, "name": "Trạch Thiên Quải" },
        "changed": { "id": 14, "name": "Hỏa Thiên Đại Hữu" }
      },
      "elements": { "day": "Kim", "month": "Hỏa" }
  }
  ```

## 5. MLOps Architecture v2.0 (Expert Review)
Hệ thống AI dự báo được chia thành 4 tầng kiến trúc chặt chẽ nhằm chống Data Leakage và tối ưu hóa Portfolio:

```mermaid
graph TD
    %% Data Layer
    subgraph Data Layer
        P[partition_manifest.json] --> |Khóa 5 năm| H[Holdout Live]
        P --> |Mở 5 năm| T[Train Pool]
        T --> PL[PartitionGuardedLoader]
        H -.-> |Raise Error| PL
    end

    %% Feature Layer
    subgraph Feature Engineering
        PL --> FE[FeatureCacheManager]
        FE --> |shift 1 - Anti-leakage| F1[Stats: Dormancy, Match pattern]
        FE --> F2[Vanly: Cyclical Encoding]
        FE --> F3[Seed Properties]
    end

    %% ML Level 0
    subgraph ML Level 0 - Base Learners
        F1 --> M1[Module 1: Pure Stats + Vanly]
        F2 --> M1
        F1 --> M2[Module 2: Autoregressive Seed]
        F2 --> M2
        F3 --> M2
        M1 --> |6 probas| PA1[Module 1 Allocator]
        M2 --> |6 probas| PA2[Module 2 Allocator]
    end

    %% Vanguard Architecture (Epic 12)
    subgraph ML Level 1 - Vanguard Architecture
        M1 --> |OOF 6 probas| A[A_Allocator: XGBoost + TimeSeriesSplit]
        M2 --> |OOF 6 probas| A
        
        B1[B1 Regime Radar: HMM] -.-> |State & Cluster| B2[B2 Calibrator: Platt/Isotonic]
        B2 -.-> |Probability Scaling| A
        
        B3[B3 Circuit Breaker: KL + IF] -.-> |HARD STOP SIGNAL| Final
        
        A --> |Dynamically Weighted Signal| Final[Final Consensus Signal]
    end
```
