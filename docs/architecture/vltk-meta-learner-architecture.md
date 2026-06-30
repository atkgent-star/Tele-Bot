# VLTK Meta-Learner System Architecture

## 1. High-Level Architecture (Stacking Ensemble)

```mermaid
graph TD
    %% TẦNG 0: DATA INGESTION
    A[Daily Draw T-1\n5-digit Top Signal] --> B(Module 3: Autoregressive VLTK)
    B --> C[NUM-FB Engine]
    B --> D[WX-FB Engine]
    B --> E[MH-FB Engine]
    B --> F[LS-FB Engine]
    B --> G[IC-FB Engine]
    
    C --> H{table_vltk_signals\nSQLite}
    D --> H
    E --> H
    F --> H
    G --> H
    
    Vanly[Vanly JSON Cache\n11 Years x 3 Regions] --> L1A(Module 2: Personalized VLTK)
    L1A --> BZ[BZ-Time]
    L1A --> QM[QM-Time]
    L1A --> MHT[MH-Time]
    
    BZ --> H2{table_user_vltk_signals\nSQLite}
    QM --> H2
    MHT --> H2
    
    Stat[Historical DB\nThống Kê, Gan, Nhịp] --> M1(Module 1: Ensemble Thống Kê + Vạn Lý Cơ Bản)
    
    %% TẦNG 1: ML MODELS (18 Base Models)
    H --> M3_XGB[M3 Trainers\n6 XGBoost Models]
    H2 --> M2_XGB[M2 Trainers\n6 XGBoost Models]
    M1 --> M1_XGB[M1 Trainers\n6 XGBoost Models]
    
    %% TẦNG 2: META-LEARNER
    M1_XGB --> I(Module 4: Meta-Evolution Learner\nK-Fold OOF Stacking)
    M2_XGB --> I
    M3_XGB --> I
    
    Env[Layer 1C: Env Multipliers\nBiorhythm, Planetary] --> I
    
    I --> J[Weighted Intersection Shortlist]
    
    J --> K(Layer 3: Portfolio Allocator)
    K --> L[Match Positions]
    K --> M[Top Positions]
    K --> N[Combo Positions\nFractional Kelly]
```

## 2. Database Schema Design
Bảng lưu trữ được thiết kế để chứa hàng chục triệu bản ghi (10 năm x 365 ngày x 5 engine x N signals) nhưng giữ kích thước nhỏ thông qua chuẩn hóa.

```python
# src/data/database.py
class VLTKSignal(Base):
    __tablename__ = "table_vltk_signals"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(String(10), index=True) # YYYY-MM-DD
    engine = Column(String(10), index=True) # 'NUM', 'WX', 'MH', 'IC', 'LS'
    variant = Column(String(15)) # 'TiênThiên', 'HậuThiên', '5digit'
    
    # Chuỗi JSON nén, VD: "[12, 34, 56]"
    signal_list = Column(String) 
    
    # 0.0 đến 1.0 (Meta-Learner weight)
    confidence = Column(Float, default=0.0) 
    
    # Số lượng tín hiệu trong mảng đã hội tụ với draw_result thực tế
    hit_count = Column(Integer, default=-1) 
    
    __table_args__ = (
        UniqueConstraint('date', 'engine', 'variant', name='_date_engine_variant_uc'),
    )

class UserVLTKSignal(Base):
    __tablename__ = "table_user_vltk_signals"

    id = Column(Integer, primary_key=True, index=True)
    user_id_hash = Column(String, index=True) # Phân tách riêng cho từng User
    date = Column(String(10), index=True)     # YYYY-MM-DD
    region = Column(String(2), index=True)    # MB, MT, MN
    engine = Column(String(10), index=True)   # 'BZ-Time', 'QM-Time', 'MH-Time'
    variant = Column(String(15))
    signal_list = Column(String)              # Chuỗi JSON nén siêu nhẹ
    confidence = Column(Float, default=0.0)
    hit_count = Column(Integer, default=-1)

    __table_args__ = (
        UniqueConstraint('user_id_hash', 'date', 'region', 'engine', 'variant', name='_user_date_region_engine_variant_uc'),
    )
```

## 3. Tech Stack Decisions
- **Rule-based Engines (Layer 1):** Native Python thay vì TypeScript. Lý do: Giảm thiểu độ trễ mạng (Network Latency) khi batch processing 10 năm dữ liệu (tương đương hơn 18.000 quẻ Mai Hoa).
- **Meta-Learner (Layer 2):** Bắt đầu bằng `LogisticRegression` kết hợp `L2 Regularization`. XGBoost sẽ dễ bị Overfitting do nhiễu loạn của thị trường số học.
- **Tối ưu Vốn (Layer 3):** Half-Kelly Criterion (Fractional Kelly) kết hợp với Drawdown Guard -20% (Max DD hard stop).

## 4. API & Integration
Không cần thêm API công khai. Các Engine chạy nội bộ dưới dạng Service Classes:
- `src/strategy/vltk/numerology_engine.py`
- `src/strategy/vltk/wuxing_engine.py`
- `src/strategy/vltk/meihua_engine.py`

## 5. Garbage Collection (TTL)
Tất cả các bản ghi có `hit_count = -1` (tức là tín hiệu nháp tương lai) nếu có `date` < `today - 3 days` sẽ bị xóa tự động vào lúc 05:00 bằng một Job của APScheduler. Khắc phục hoàn toàn tình trạng OOM và phình to ổ đĩa.
