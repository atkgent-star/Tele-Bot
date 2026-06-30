---
title: Real-World Grading & Feedback Loop System Design
status: draft
author: Antigravity (ABI Engine)
date: 2026-06-01
---

# Hệ Thống Tự Động Chấm Điểm Thực Tế & Phản Hồi Vòng Lặp (Real-World Grading & Feedback Loop)

## 1. Tầm Nhìn & Mục Tiêu (Product Vision)
Để DestinyQuant tiến hóa bền vững, việc chỉ đánh giá trên tập dữ liệu Holdout (Backtest) là chưa đủ. Hệ thống cần có **Tầng Chấm Điểm Thực Tế (Real-World Grading)** để đối chiếu trực tiếp các con số do Bot dự báo hàng ngày với Kết Quả lottery draw (draw_result) thực tế được cào về mỗi buổi tối. 

Hệ thống sẽ:
1. **Tự động chấm điểm** (Match kết quả Hit/Trượt) hàng ngày ngay sau khi cào số lúc 18:30.
2. **Tính toán PnL thực tế** dựa trên bảng giá `PAYOUT_CONFIG` đã cấu hình.
3. **Tổng hợp báo cáo tuần/tháng** để xếp hạng lại (Re-rank) độ tin cậy của các Model dựa trên hiệu suất thực tế.
4. **Phản hồi vòng lặp (Feedback Loop)**: Gợi ý tối ưu trọng số hoặc kích hoạt huấn luyện lại (Retrain) cho các model bị tụt giảm hiệu suất thực tế (drawdown).

---

## 2. Quy Trình Vận Hành & Kiến Trúc Hệ Thống (System Workflow)

```mermaid
sequenceDiagram
    autonumber
    participant Engine as DinhSo Engine
    participant DB as SQLite / SignalDB
    participant Scraper as FireAnt/lottery draw Scraper
    participant Evaluator as Grading Engine
    participant UI as React Dashboard

    Engine->>DB: Đọc cấu hình Top N Models (ví dụ: Top 3)
    Engine->>Engine: Run Inference lúc 16:00
    Engine->>DB: Lưu các số dự đoán (Predicted Numbers)
    Engine->>UI: Hiển thị số dự đoán ở Dashboard
    Note over Scraper: Đến 18:30 (Có draw_result thực tế)
    Scraper->>Scraper: Cào draw_result thực tế mới
    Scraper->>DB: Lưu draw_result thực tế
    Evaluator->>DB: Đọc Predicted Numbers & Actual Numbers
    Evaluator->>Evaluator: Chấm điểm (Hit/Trượt) & Tính PnL thực tế
    Evaluator->>DB: Ghi đè trạng thái chấm điểm (HIT/MISS, Real PnL)
    UI->>DB: Lấy dữ liệu lịch sử chấm điểm hiển thị lên UI
```

---

## 3. Thiết Kế Cơ Sở Dữ Liệu (Database Schema)

Để lưu trữ kết quả chấm điểm thực tế, chúng ta sẽ tạo bảng `real_world_grades` hoặc tích hợp thêm các trường vào bảng tín hiệu hiện tại:

```sql
CREATE TABLE IF NOT EXISTS real_world_grades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,                -- Ngày chấm điểm (YYYY-MM-DD)
    region TEXT NOT NULL,              -- Miền (MB, MT, MN)
    stream_id TEXT NOT NULL,           -- Luồng AI (S1, S2...)
    model_name TEXT NOT NULL,          -- Tên model cụ thể
    predictions TEXT NOT NULL,         -- Danh sách số dự đoán (JSON string, vd: "['23', '89']")
    actual_results TEXT NOT NULL,      -- Kết quả lottery draw Hit thưởng thực tế (JSON string)
    status TEXT NOT NULL,              -- Trạng thái: 'HIT' (Hit) hoặc 'MISS' (Trượt)
    hit_numbers TEXT,                  -- Các con số Hit cụ thể
    net_pnl REAL DEFAULT 0.0,          -- Lợi nhuận thực tế tính theo Payout Config
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 4. UI/UX Dashboard - Giao Diện Chấm Điểm & Đánh Giá

Chúng ta sẽ bổ sung một Tab mới mang tên **"Grading & Analytics"** (Chấm Điểm & Phân Tích) trên Sidebar của React Dashboard:

### 4.1 Cấu Hình Lựa Chọn Đỉnh Cao (Inference Settings)
- Cho phép người dùng nhập **Số lượng Model tốt nhất cần sử dụng** (Top N Models: 3 hoặc 5).
- Nút toggle lựa chọn chiến lược Ensemble: **Union** (Lấy hợp - Allocate rộng) hoặc **Intersection** (Lấy giao - lọc số trùng).

### 4.2 Bảng Thống Kê Điểm Thực Tế (Daily Grading Table)
- **Cột**: Ngày | Đài/Miền | Số dự đoán | Kết quả thực tế | Trạng thái (🎯 Hit / ❌ TRƯỢT) | PnL Thực Tế (đỏ/xanh) | Hành động (Xem chi tiết).

### 4.3 Biểu Đồ So Sánh Hiệu Suất (Weekly Comparative Analytics)
- So sánh tỷ lệ thắng (Win Rate) thực tế giữa các Stream AI để chỉ ra đâu là Model "Kiếm tiền thật" tốt nhất tuần qua, phân biệt với kết quả Holdout trên lý thuyết.

---

## 5. Liên Kết Tài Liệu (Internal Links)
- Master PRD: [dashboard-prd.md](../planning/dashboard-prd.md)
- Gap Audit Report: [frontend-audit-report.md](../qa/frontend-audit-report.md)
