---
title: Center_3 Architecture Implementation Plan
description: Kiến trúc 2-Stage cho mô hình dự báo Match_3 và Top_3.
tags: [architecture, center3, match3, top3]
---

# Kế Hoạch Triển Khai Kiến Trúc Center_3 (Match_3 & Top_3)

## 1. Phân Tích Yêu Cầu & Root Cause (Vấn Top Hiện Tại)
Hệ thống hiện tại (trong `feature_engineer.py`) cố gắng nhồi nhét target của 3 chữ số (`match_3_hits`, `is_top_3`) vào ma trận Feature Matrix 100 dòng (dành cho Match_2 `00-99`). Nó chỉ đếm 2 số cuối của các giải 3 số, dẫn đến:
- Không thể dự đoán nguyên vẹn 3 chữ số (`000-999`).
- Gây nhiễu dữ liệu (Label Noise) cho thuật toán học vì đặc điểm thống kê của Match_2 và Center_3 hoàn toàn khác nhau.
- Thiếu sự tách biệt giữa **Top_3** (1 giải duy nhất - Giải Special) và **Match_3** (23 giải từ 3 chữ số trở lên ở Miền Bắc).

## 2. Giải Pháp: Kiến Trúc 2-Stage (Center_Digit + Match_2)
Dựa trên xác nhận nghiệp vụ, thay vì dự đoán trực tiếp 1000 class (không hiệu quả và thiếu dữ liệu học), hệ thống sẽ sử dụng Kiến Trúc 2-Stage:
- **Stage 1 (Center_Digit)**: Model học và dự đoán chữ số Hàng Trăm (Center_Digit từ `0-9`).
- **Stage 2 (Ghép Số)**: Lấy Center_Digit từ Stage 1 ghép với các Champion Models của Match_2 / Top_2 (từ `00-99`). Quá trình này sẽ do thuật toán Meta-Learner (hoặc Optimizer) định đoạt để chọn số lượng ghép tối ưu.

Do tính chất phân phối giải thưởng khác nhau, cần tách làm **2 Mô hình riêng biệt**:
1. **Top_3 Model**: Chỉ lấy Center_Digit của Giải Special.
2. **Match_3 Model**: Lấy Center_Digit của TẤT CẢ các giải có >= 3 chữ số.

## 3. Các Bước Triển Khai (Implementation Steps)

### Bước 1: Refactor `feature_engineer.py`
- Xóa các cột vô nghĩa `match_3_hits` và `is_top_3` khỏi hàm `build_dataset()` 100 dòng để chống Train-Serve Skew.
- Viết 2 hàm mới tạo dataset riêng cho Center_Digit (Mỗi ngày sinh 10 dòng từ `0` đến `9`):
  - `build_center_dataset_top3()`: Gắn nhãn (label=1) cho Center_Digit của giải Special.
  - `build_center_dataset_match3()`: Gắn nhãn đếm nhịp (hit count) Center_Digit của tất cả các giải >= 3 chữ số.
- Feature Engineering: Xây dựng bộ đếm Gan, Max Gan, Nhịp 30 ngày cho các Center_Digit (0-9) + Kết hợp Dữ liệu Huyền học.

### Bước 2: Nâng Cấp Tầng Trainers
- Tạo file `trainer_center_top3.py` sử dụng `build_center_dataset_top3()`.
- Tạo file `trainer_center_match3.py` sử dụng `build_center_dataset_match3()`.
- Đảm bảo các mô hình này được huấn luyện và xuất file Champion theo chuẩn MLOps V2.

### Bước 3: Cập Nhật Inference Assembler (`inference_m3_top.py` / `ml_inference_runner.py`)
- Nạp **Champion Center_Digit Top_3** -> Xuất ra N chữ số Center_Digit mạnh nhất.
- Nạp **Champion Match_2 Top_2** -> Xuất ra M cặp số Match_2 mạnh nhất.
- Thực hiện Cross-join (Ghép nối) để sinh tín hiệu Top_3 (`[N] + [M]`).
- Tương tự cho luồng Match_3 (Ghép Center_Digit Match_3 + Match_2).
- Loại bỏ hoàn toàn các patch tạm bợ cũ. Tín hiệu đầu ra phải là list các chuỗi 3 ký tự (VD: `["123", "456"]`).

### Bước 4: Validation & Quality Gate
- Kiểm thử Unit Test cho quá trình build dataset Center_Digit (chống Look-ahead bias).
- Đảm bảo `grading_engine.py` đọc đúng tín hiệu 3 ký tự và tính PnL theo đúng chuẩn của Center_3.
