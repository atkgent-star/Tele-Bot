# Technical Architecture: ML System (Sprint 4)

## 1. System Overview
Hệ thống chuyển đổi từ **Linear Statistical Rule-based Engine** sang **XGBoost ML Pipeline**. Kiến trúc xoay quanh 3 thành phần chính: Feature Store (SQLite), Training Pipeline (Scikit-Learn/XGBoost), và Inference Gateway (FastAPI).

## 2. ML Architecture Diagram
```mermaid
graph TD
    A[Raw Data: SQLite] --> B[Feature Engineering]
    B --> C[Statistical Features: 6 Signals]
    B --> D[Astro Features: Bazi, Qimen]
    C --> E[Feature Matrix (X, y)]
    D --> E
    E --> F[Train/Test Split 80/20]
    F --> G[XGBoost Classifier]
    G --> H[Model Evaluation: Precision/Recall/PnL]
    H --> I[Save Model: xgboost_v1.pkl]
    I --> J[FastAPI Inference Engine]
    J --> K[Predict Tomorrow's Numbers]
```

## 3. Data Schema & Feature Engineering
### 3.1 Khối lượng dữ liệu (Data Volume)
- 730 ngày x 100 số = **73,000 samples**.
- Nhãn (Label `y`): `1` (Trúng Lô), `0` (Trượt).

### 3.2 Xử lý Đặc trưng (Feature Extraction)
1. **Stat Features (Numerical)**:
   - `gan_days`: Số ngày gan (0-30+).
   - `freq_30d`: Tần suất xuất hiện trong 30 ngày (0-15).
   - `hot_streak`: Chuỗi trúng liên tiếp.
2. **Astro Features (Categorical -> One-Hot/Ordinal)**:
   - `bazi_day_stem`: Can ngày (Giáp, Ất... -> 1-10).
   - `bazi_day_branch`: Chi ngày (Tý, Sửu... -> 1-12).
   - `qimen_door`: Cửa (Khai, Hưu, Sinh... -> 1-8).

## 4. Tech Stack Quyết định
- **XGBoost**: Lựa chọn số 1 cho dữ liệu bảng (Tabular Data). Chống overfitting tốt, có thể xử lý Missing values, giải thích được (Feature Importance).
- **Scikit-Learn**: Dùng cho Cross-validation, Train/Test Split, và Encoding (LabelEncoder).
- **Joblib**: Lưu trữ mô hình `.pkl`.
- **Pandas**: Quản lý Dataframe trong bộ nhớ để feed vào XGBoost.

## 5. MLOps (Triển khai & Quản lý)
- **Huấn luyện định kỳ**: Mỗi cuối tuần, hệ thống cào thêm 7 ngày dữ liệu mới và Retrain model, đè lên file `.pkl` hiện tại để tránh "Data Drift".
- **Real-time Inference**: `FastAPI` load file `.pkl` 1 lần vào RAM khi khởi động (`@app.on_event("startup")`), đảm bảo API phản hồi dưới `100ms`.
