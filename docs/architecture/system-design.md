---
title: System Design & Architecture
description: Kiến trúc kỹ thuật và Database Schema
tags: [architecture, design, database]
---

# System Architecture: Định Số

> **[CẬP NHẬT 2026-05-30]**: Hệ thống đang được nâng cấp lên Kiến trúc Đấu trường Đa Luồng 7 Tầng. Chi tiết xem tại: [multi-stream-architecture.md](../stories/multi-stream-architecture.md)
> **[CẬP NHẬT 2026-05-31]**: Bổ sung Evolution Engine v2 vào Tầng 6. Chi tiết: [evolution-engine-design.md](evolution-engine-design.md)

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
        boolean is_correct "Trúng hay trượt"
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
  }
  ```
