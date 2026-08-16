# Product Requirements Document: DestinyQuant Sprint 4 (XGBoost ML)

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: Advanced Predictive Architecture (XGBoost ML)
**Goal**: Transition the engine from linear statistical scoring to a non-linear, tree-based machine learning model (XGBoost) that correlates 14 Vanly Metaphysical Engines with Statistical features to predict lottery numbers.
**Target Users**: System Operators, End Users (via Telegram/Web)

### User Stories (English)
- As an AI Quant, I want to extract historical Astro/Event data, so that I can create a rich feature matrix.
- As an ML Engineer, I want to train an XGBoost Classifier on 730 days of data, so that it can find hidden correlations between Metaphysics and Lottery results.
- As a User, I want the API to use the trained model for predictions, so that I get the highest possible Win Rate.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: Kiến trúc Dự báo Học Máy (XGBoost)
**Mục tiêu**: Nâng cấp bộ não dự báo từ chấm điểm tuyến tính (Optuna) lên mô hình học máy phi tuyến (XGBoost). Mô hình sẽ tự học mối liên hệ giữa năng lượng Bát tự/Kỳ môn và các chỉ số thống kê tần suất để tính xác suất nổ của từng con số.
**Đối tượng sử dụng**: Hệ thống backend, Người chơi (qua Bot).

### User Stories (Vietnamese)
- Là hệ thống, tôi muốn thu thập dữ liệu 2 năm (730 ngày) của Thống kê và Huyền học để làm Data Labeling.
- Là Data Scientist, tôi muốn huấn luyện XGBoost phân loại (Classifier) để tìm ra "chén thánh" phi tuyến.
- Là người dùng cuối, tôi muốn nhận kết quả từ AI với độ tự tin (Confidence Score) trên 85%.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL flatten Vanly JSON responses into a 2D numerical matrix (Feature Engineering).
**REQ-F-002**: XGBoost Model SHALL be trained to predict binary outcome (1 = Win, 0 = Lose).
**REQ-F-003**: Model SHALL be saved to disk (`models/xgboost_v1.pkl`) for inference without retraining.
**REQ-F-004**: FastAPI endpoint `/api/predict` SHALL load the `.pkl` model and output `confidence_score`.

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Luồng Nghiệp Vụ (XGBoost Pipeline)
1. **Feature Extraction**: Đọc `AstroFeatureCache` và kết quả lottery draw từ DB. Biến đổi dữ liệu chữ (Quẻ, Can Chi) thành số (One-Hot Encoding).
2. **Training**: Chia tập dữ liệu 730 ngày (80% Train, 20% Test). Chạy XGBoost Classifier.
3. **Evaluation**: Đo lường Precision, Recall, và F1-Score.
4. **Inference**: Khi người dùng gọi API, hệ thống lấy dữ liệu Huyền học ngày mai, đẩy vào Model và trả về Top 5 con số có % nổ cao nhất.

---

## 5. Goals & Success Metrics
- **Metric 1**: Win Rate của Match (Broad) trên tập Test đạt > 80%.
- **Metric 2**: Tốc độ suy luận (Inference time) qua FastAPI < 200ms.

## 6. Feature Breakdown

### 6.1 Epic: ML Training Pipeline
**Priority**: P0
- **US-001**: Feature Engineering (One-Hot Encoding cho Astro data)
- **US-002**: XGBoost Model Training Loop
- **US-003**: Backtest & Metrics Dashboard (Tính PnL dựa trên Model)

### 6.2 Epic: API Integration
**Priority**: P0
- **US-004**: Refactor `src/api/server.py` để nhúng Model.

## 7. Open Questions
- Làm sao để biến đổi các đặc tính "Ngũ Hành" (Kim, Mộc, Thủy, Hỏa, Thổ) thành số cho XGBoost hiểu tốt nhất? (Top xuất: Ordinal Encoding hoặc One-Hot Encoding).
