# System Architecture: Sprint 5 - RL Trading Gym

## 1. High-Level Architecture (The Gym)

```mermaid
graph TD
    A[Database: dinhso.db] --> B[FeatureEngineer.build_dataset]
    B --> C[Data Split: Train 80% / Test 20%]
    
    C --> D[Rule Miner Engine]
    D --> |Quét tổ hợp Gan, Freq, Astro| E[Lọc các Luật có WinRate > 35% & Số lần > 20]
    
    E --> F[Trading Agent Policy]
    
    F --> G[Trading Simulator Gym]
    C --> G
    
    G --> H[Ngày T: Agent kiểm tra Luật]
    H --> I{Luật Match?}
    I -- Có --> J[Xuống tiền 23k/số]
    I -- Không --> K[Đứng ngoài]
    
    J --> L{Kết quả lottery draw thật}
    L -- Hit --> M[Cộng 80k]
    L -- Trượt --> N[Mất 23k]
    
    M --> O[Cập nhật Balance]
    N --> O
    O --> H
```

## 2. Technical Decisions
- **Rule Mining Algorithm**: Thay vì dùng Apriori phức tạp, ta sẽ dùng **Decision Tree (Cây quyết định)** dạng Shallow (depth=3) kết hợp với thuật toán vét cạn có chọn lọc trên các cột quan trọng (`gan`, `freq_30`, `bazi_day_stem`).
- **Reward Function**: `+57k` VND cho mỗi nháy Hit (80 - 23), `-23k` VND cho mỗi lần Allocate trượt.
- **Chống Gian Lận (Anti-Cheat)**: Time-series Split tuyệt đối. Agent không được nhìn thấy ngày `T+1` khi đang ở ngày `T`. Giao dịch Flat-bet.
