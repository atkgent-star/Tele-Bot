# VLTK Meta-Learner: User Flows & Logic Cụ Thể

## 1. Flow Trải Nghiệm Người Dùng (VLTK Dashboard)

```mermaid
graph TD
    A[Mở Dinh So Control Center] --> B[Chọn Tab: VLTK Meta-Learner]
    
    B --> C{Dữ liệu hôm qua đã chốt chưa?}
    C -- Chưa có --> D[Cảnh báo: Chờ kết quả T-1]
    C -- Đã có --> E[Hiển thị Tín Hiệu Lõi (Seed 5 số)]
    
    E --> F[Khu vực Base Generators]
    F --> G1[Khối MH-FB]
    F --> G2[Khối NUM-FB]
    F --> G3[Khối WX-FB]
    F --> G4[Khối IC-FB]
    F --> G5[Khối LS-FB]
    
    G1 --> H[Khu Vực Giao Tập Meta-Learner]
    G2 --> H
    G3 --> H
    G4 --> H
    G5 --> H
    
    H --> I[Hiển thị Shortlist & Confidence Score]
    
    I --> J[Khu Vực Phân Bổ Vốn]
    J --> K[Rổ Match]
    J --> L[Rổ Top]
    J --> M[Rổ Combo (Kelly)]
```

## 2. Flow Xử Lý Bất Đồng Bộ (Background Task)
Mô tả luồng chạy ngầm của Pipeline khi VLTK được nhúng vào hệ thống:

```mermaid
graph TD
    Z1[Scheduler Trigger 23:00] --> Z2[Lấy draw_result Top 5 số của T-1]
    Z2 --> Z3[Gọi 5 Engines sinh tín hiệu nháp]
    Z3 --> Z4[Ghi vào DB table_vltk_signals]
    Z4 --> Z5[Meta-Learner đánh giá Trọng số]
    Z5 --> Z6[Push Event qua WebSocket]
    Z6 --> Z7[React UI tự động cập nhật]
```
