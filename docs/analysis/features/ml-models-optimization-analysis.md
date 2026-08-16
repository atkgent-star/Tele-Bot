---
title: ML Models Optimization Analysis
version: 1.0.0
objective: Phân tích hiệu năng và Top xuất cải tiến tốc độ/RAM cho 24 luồng mô hình Machine Learning trong hệ thống Dinh So.
---

# Phân Tích & Top Xuất Tối Ưu Hóa Hệ Thống 24 Mô Kinh Machine Learning

> [!NOTE]
> Báo cáo phân tích kỹ thuật này đánh giá toàn bộ cấu trúc huấn luyện của các mô hình ML hiện tại (bao gồm các mô hình cơ sở M1/M2/M3 và các mô hình chuyên biệt) để áp dụng các cải tiến tốc độ và tối ưu tài nguyên tương tự như mô hình `M3_top` đã thực hiện thành công.

---

## 1. Hiện Trạng Cổ Chai Hiệu Năng (Performance Bottlenecks)

Qua khảo sát mã nguồn các bộ huấn luyện (trainers), hệ thống đang gặp các vấn đề chính gây chậm và ngốn RAM:

### a) Bùng nổ cột dữ liệu khi One-Hot Encoding (`pd.get_dummies`)
*   **Vấn Top**: Các file như `trainer_vip_ensemble.py` và `trainer_de.py` thực hiện gọi `pd.get_dummies(X_raw)` trên toàn bộ tập dữ liệu thô. Tập dữ liệu này chứa hàng trăm cột phân loại (như can chi bát tự `bazi_`, quẻ kỳ môn `qimen_`, các sao tử vi `ziwei_`).
*   **Hệ quả**: Số lượng cột tăng vọt lên hàng ngàn cột thưa (sparse columns). Việc xử lý ma trận khổng lồ này làm chậm tiến trình phân nhánh cây của XGBoost và dễ gây lỗi tràn bộ nhớ (Out-Of-Memory - OOM).

### b) Thiếu cấu hình tối ưu thuật toán XGBoost
*   **Vấn Top**: Các mô hình chưa áp dụng tham số `tree_method='hist'` (phương pháp chia nhánh dựa trên lược đồ phân nhóm tần suất) vốn là cốt lõi giúp XGBoost tăng tốc độ huấn luyện lên từ 5x - 10x trên dữ liệu lớn.
*   **Hệ quả**: Thuật toán mặc định phải tính toán ngưỡng chia chính xác trên mọi điểm dữ liệu liên tục, cực kỳ tốn CPU.

### c) Lãng phí I/O và RAM do nạp toàn bộ Feature Matrix
*   **Vấn Top**: Trừ `M3_top` sử dụng tệp cache Parquet thu gọn chỉ giữ lại các cột đặc trưng cần thiết, các bộ trainer khác đang gọi trực tiếp `FeatureEngineer.build_dataset()` mà không giới hạn cột hoặc không downcast kiểu dữ liệu (`float64` -> `float32`, `int64` -> `int32`).
*   **Hệ quả**: File cache Parquet đầy đủ nặng trên 200MB, khi nạp vào RAM và giải nén có thể chiếm tới hàng Gigabyte bộ nhớ đệm của Python.

---

## 2. Giải Pháp Cải Tiến Cho Các Nhóm Mô Kinh

Chúng ta có tổng cộng 24 luồng mô hình ML (gồm 18 luồng mô hình cơ sở của M1/M2/M3 cho 6 mục tiêu dự báo, kết hợp với các mô hình chuyên biệt như VIP Ensemble, Top 2, Combo, Khung 3, 3 Center Digit). 

Dưới đây là các giải pháp cải tiến cụ thể:

### Nhóm 1: Các mô hình cơ sở (M1, M2, M3)
*   **Tệp tin liên quan**: `trainer_match2.py`, `trainer_top2.py`, `trainer_match3.py`, `trainer_top3.py`, `trainer_combo2.py`, `trainer_combo3.py` kế thừa từ `base_stream_trainer.py`.
*   **Top xuất cải tiến**:
    1.  **Chuyển đổi sang `tree_method='hist'`**: Cập nhật hàm `train` trong [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) để ép tham số `'tree_method': 'hist'` vào `base_params`.
    2.  **Downcast dữ liệu trước khi train**: Thêm logic ép kiểu dữ liệu về `float32` và `int32` cho ma trận `X_train` và `X_val` ngay tại hàm `train` hoặc `prepare_data`.
    3.  **Lọc đặc trưng sớm**: Sử dụng `get_features` để drop các cột không cần thiết TRƯỚC KHI thực hiện encode biến phân loại, tránh bùng nổ số cột vô ích.

### Nhóm 2: Siêu mô hình VIP Ensemble (`trainer_vip_ensemble.py`)
*   **Đặc thù**: Chạy 300 vòng lặp (max_loops) tiến hóa, mỗi vòng lặp tối ưu 80 trials Optuna. Đây là mô hình ngốn tài nguyên nhất hệ thống.
*   **Top xuất cải tiến**:
    1.  **Thiết lập Cache Parquet thu gọn riêng**: Viết script `cache_vip_ensemble_parquet.py` tương tự như của `M3_top` để lưu trữ riêng ma trận đặc trưng đã được áp dụng màng lọc Vận lý và downcast kiểu dữ liệu.
    2.  **Sử dụng `tree_method='hist'`**: Thêm `'tree_method': 'hist'` vào cấu hình của `xgb.XGBClassifier` ở dòng 164.
    3.  **Optuna Pruning**: Tích hợp cơ chế dừng sớm (`optuna.pruners.MedianPruner`) để khai tử các trial phân bổ vốn có PnL âm hoặc Drawdown quá cao ngay từ những bước đầu.

### Nhóm 3: Mô hình nuôi Khung 3 Ngày & Mô hình Top 2 chuyên biệt
*   **Tệp tin liên quan**: `trainer_l2_khung3.py`, `trainer_de.py`.
*   **Top xuất cải tiến**:
    1.  **Thay thế eval_metric**: Đổi `eval_metric` sang `aucpr` (Precision-Recall AUC) thay vì `auc` thông thường để giải quyết triệt để hiện tượng mất cân bằng nhãn cực độ (chỉ 1/100 cơ hội nổ cho mỗi số Top 2).
    2.  **Giới hạn số lượng cột phân loại**: Chỉ giữ lại các can chi ngày và trực sử Kỳ Môn, loại bỏ các cột Tử Vi thưa (sparse) không mang lại thông tin hữu ích cho mục tiêu dự báo Top 2/Khung.

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Action Plan)

### Bước 1: Hardening Base Trainers
*   Cập nhật [base_stream_trainer.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) để tích hợp `tree_method='hist'` và tối ưu hóa kiểu dữ liệu.

### Bước 2: Tối ưu VIP & DE Trainers
*   Tách biệt quá trình chuẩn bị dữ liệu ra các file Parquet thu gọn, giúp tốc độ nạp dữ liệu giảm xuống còn <1 giây khi chạy tiến hóa dài hạn.
