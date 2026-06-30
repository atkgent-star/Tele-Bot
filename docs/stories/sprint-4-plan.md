# Sprint 4 Plan: Multi-Engine ML Architecture (DestinyQuant v4.0)

## Mục Tiêu (Objective)
Đưa hệ thống dự đoán từ Linear Statistics sang Machine Learning (XGBoost/LightGBM) bằng cách mở rộng không gian đặc trưng (Feature Space) lên quy mô lớn. Tận dụng tối đa sức mạnh của 14 Engine Huyền Học từ hệ sinh thái Vanly và tích hợp 파ipeline Tin tức Sự kiện.

## Kiến Trúc Dữ Liệu (Feature Engineering)

Để Machine Learning có thể nhận diện các mẫu (patterns) phức tạp, chúng ta sẽ xây dựng một ma trận đặc trưng khổng lồ cho mỗi con số (00-99) mỗi ngày.

### 1. Features Thống Kê (Tầng 1 - Quantitative)
- **Time-series Features:** Freq(7, 30, 90), Gan hiện tại, Gan Max lịch sử.
- **Momentum Features:** Hit streak, Miss streak.
- **Correlation Features:** Điểm số cặp với các con số đã nổ hôm qua.
- **Structural Features:** Tổng Top 2, Chạm đầu, Chạm đuôi.

### 2. Features Huyền Học Đa Hệ (Tầng 2 - Vanly 14 Engines)
Thay vì chỉ lấy Ngũ Hành Vượng, chúng ta sẽ query toàn bộ các Engine của Vanly để tạo bộ Features:
- **Kỳ Môn Độn Giáp (Qimen):** Cục số, Trực phù, Trực sử, Cửa mở (Khai/Hưu/Sinh).
- **Bát Tự (Bazi):** Tương sinh/Tương khắc/Xung/Hợp của Thiên Can Địa Chi ngày với giờ lottery draw.
- **Tử Vi (Ziwei):** Cát tinh/Hung tinh chiếu mệnh ngày.
- **Mai Hoa Dịch Số:** Quẻ Thể, Quẻ Dụng, Hào Động (Số lý của quẻ).
- **Phong Thủy/Chiêm Tinh (Stellium/Fengshui):** Tọa độ hành tinh, Góc chiếu.
*Output:* Hàng chục biến categorical và numerical phản ánh "Năng lượng thời không" của thời điểm 18:15.

### 3. Features Tin Tức & Sự Kiện (Tầng 3 - Event-Driven Numerology)
Dựa trên văn hóa "Luận số theo sự kiện" của Việt Nam:
- **Pipeline:** Tích hợp bộ News Crawler (từ hệ thống AI Trading). Quét top 5 tin tức lớn nhất trong ngày (VnExpress, Dân Trí).
- **LLM Extraction:** Dùng LLM trích xuất các "Con số sự kiện" (Ví dụ: Tuổi, năm sinh, biển số xe, ngày tháng lịch sử xuất hiện trong tin tức).
- **Feature Mapping:** Các con số xuất hiện trên mặt báo sẽ được cộng một trọng số gọi là `Event_Boost`.

## Kiến Trúc Huấn Luyện (Model Architecture)

- **Model:** `XGBoost Classifier` hoặc `RandomForestClassifier`.
- **Target Variable (Label):** `1` (nếu con số đó NỔ trong ngày), `0` (nếu XỊT).
- **Quy trình:** 
  1. Gom toàn bộ 365 ngày * 100 số = 36,500 rows dữ liệu.
  2. Gắn Full Features (Stat + Astro 14 Engines + News) vào 36,500 rows này.
  3. Chia tập Train (300 ngày) và Test (65 ngày).
  4. Train model để AI tự tìm ra sự liên kết (Ví dụ: *Khi Quẻ Mai Hoa là Hỏa + Kỳ Môn mở cửa Sinh + Tin tức có tai nạn xe hơi -> Xác suất nổ con 45 tăng vọt*).

## Các Bước Triển Khai (Tasks)
- [ ] **Task 4.1:** Nâng cấp Database Schema để lưu trữ Multi-Engine Astro Cache và Event News.
- [ ] **Task 4.2:** Viết bộ Data Aggregator gọi 14 Vanly API và News Crawler để dán nhãn (Labeling) toàn bộ 365 ngày quá khứ.
- [ ] **Task 4.3:** Xây dựng Pipeline huấn luyện XGBoost và đánh giá Model Metrics (F1-Score, ROC-AUC).
- [ ] **Task 4.4:** Refactor API Server để sử dụng model AI đã trained thay vì Logic If/Else tuyến tính.
