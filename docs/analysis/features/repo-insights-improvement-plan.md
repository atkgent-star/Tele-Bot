---
title: Repo Insights & ML Improvement Plan
version: 1.0.0
objective: Học hỏi từ các repository quant nguồn mở (Freqtrade, Nautilus, ML4T) để Top xuất cải tiến cho hệ thống Machine Learning của Dinh So.
---

# Kế Hoạch Cải Tiến ML Học Hỏi Từ Các Repository Quant Nguồn Mở (Repo Insights)

> [!NOTE]
> Báo cáo này tổng hợp các ý tưởng thiết kế và kỹ thuật tối ưu hóa từ 24+ dự án Quant nguồn mở phổ biến (như Freqtrade/FreqAI, Nautilus Trader, ML4T, và các nghiên cứu của Marcos López de Prado) để tích hợp vào hệ thống Machine Learning và tối ưu hóa phân bổ vốn của Dinh So.

---

## 1. Các Ý Tưởng Học Hỏi & Top Xuất Áp Dụng

Dưới đây là các kỹ thuật thực chiến từ các repository nguồn mở hàng đầu có thể trực tiếp giải quyết các vấn đề hiện tại của Dinh So:

### a) Freqtrade / FreqAI: Nhận diện Regime & Dynamic Thresholding
*   **Kỹ thuật gốc**: FreqAI sử dụng PCA (Principal Component Analysis) và SVM để phát hiện các mẫu dữ liệu ngoại lai (Outliers) hoặc các thời kỳ thị trường biến động bất thường trước khi đưa vào mô hình học máy. Đồng thời, nó tự động điều chỉnh ngưỡng position (`threshold`) theo độ biến động (Volatility).
*   **Ứng dụng vào Dinh So**:
    1.  **Regime Detector Agent**: Sử dụng mô hình học máy phụ để phân loại ngày lottery draw hiện tại thuộc loại năng lượng nào (Ví dụ: ngày lặp số nhiều vs. ngày số mới phân tán).
    2.  **Ngưỡng position động (Dynamic Confidence Veto)**: Thay vì dùng một mức cố định `min_proba` (như 3.66% của `M3_top`), hệ thống sẽ nâng ngưỡng này lên khi lịch sử 10 ngày gần nhất có xu hướng quay số bất ổn (loạn nhịp), và giảm ngưỡng xuống khi có chu kỳ ổn định.

### b) Nautilus Trader: Cấu trúc Dữ liệu Arrow & Actor-based
*   **Kỹ thuật gốc**: Nautilus là nền tảng giao dịch tần suất cao viết bằng Rust/Cython, sử dụng định dạng Apache Arrow và Parquet làm hạt nhân truyền dẫn dữ liệu cực nhanh giữa Portfolio, Risk, và Execution.
*   **Ứng dụng vào Dinh So**:
    1.  **Arrow-based Feature Pipeline**: Chuyển đổi toàn bộ cơ chế truyền tải data thô từ SQLite/JSON thành các bảng Arrow Memory để loại bỏ độ trễ parse JSON của Python trong quá trình chạy `nightly_maintenance.py`.
    2.  **Parquet Streamlining**: Chuyển đổi cấu trúc Feature Matrix của toàn bộ 24 mô hình sang dạng tệp nén Parquet phân mảnh theo ngày/tháng để load On-demand, tránh nạp ma trận khổng lồ vào RAM.

### c) ML4T & De Prado (Advances in Financial ML): Xử lý Imbalance & Leakage
*   **Kỹ thuật gốc**: De Prado Top xuất cơ chế **Sample Weighting** dựa trên độ hiếm/tính duy nhất (Uniqueness) của nhãn và phương pháp **Purged/K-Fold Cross-Validation** để loại bỏ rò rỉ dữ liệu giữa tập Train và Test khi nhãn có tính liên tục (overlap).
*   **Ứng dụng vào Dinh So**:
    1.  **Sample Weighting theo Gan (Uniqueness)**: Gán trọng số lớn hơn cho các ngày có số nổ "khó đoán" (Gan cao) và giảm trọng số cho các ngày số nổ lặp đi lặp lại để mô hình học cách bắt các điểm đột phá (Breakout).
    2.  **Đồng bộ hóa Purged Cross-Validation**: Áp dụng cơ chế `PurgedTimeSeriesSplit` (hiện tại mới có ở `M3_top`) cho toàn bộ 24 mô hình cơ sở để đảm bảo tập Test hoàn toàn cô lập với tập Train.

---

## 2. Kế Hoạch Triển Khai Cho Hệ Thống Dinh So

Chúng ta sẽ chia kế hoạch nâng cấp làm 3 giai đoạn:

```mermaid
graph LR
    G1[Giai đoạn 1: Data Engine] --> G2[Giai đoạn 2: Model Tuning]
    G2 --> G3[Giai đoạn 3: Dynamic Gate]
```

### Giai đoạn 1: Chuyển dịch toàn bộ Pipeline sang Parquet & Arrow
*   **Mục tiêu**: Tối ưu I/O, giải quyết triệt để vấn đề nạp dữ liệu chậm của 24 mô hình.
*   **Hành động**: Viết module `src/data/arrow_feeder.py` để chuyển đổi dữ liệu từ SQLite sang Arrow Format, cấp dữ liệu trực tiếp cho XGBoost.

### Giai đoạn 2: Đồng bộ hóa Purged Split & Loss Function `aucpr`
*   **Mục tiêu**: Chống Overfitting và giải quyết hiện tượng mất cân bằng nhãn nặng (Class Imbalance).
*   **Hành động**:
    *   Tích hợp `PurgedTimeSeriesSplit` vào lớp cha `BaseStreamTrainer`.
    *   Chuyển cấu hình `eval_metric` mặc định sang `aucpr` đối với các mô hình dự báo mục tiêu đề (Top 2/3) và Combo.

### Giai đoạn 3: Triển khai Dynamic Threshold & Volatility Gate
*   **Mục tiêu**: Tự động hóa việc điều chỉnh phân bổ vốn dựa trên độ rủi ro ngắn hạn của hệ thống.
*   **Hành động**: Nâng cấp `MetaOptimizer.py` để đọc chỉ số biến động nổ số trong 7 ngày gần nhất và tự động co giãn tỷ lệ Kelly.
