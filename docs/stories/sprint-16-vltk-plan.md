# Kế Hoạch Sprint 16: VLTK Meta-Learner (Layer 2)
*Xây dựng AI Trọng Tài (Referee Model) để chấm điểm Tín hiệu Huyền học*

## 🎯 Mục Tiêu Sprint
Hệ thống Layer 1B đã sinh ra 17.960 tín hiệu nháp từ 5 Engine. Nhưng không phải Engine nào cũng đúng trong mọi hoàn cảnh. Nhiệm vụ của Meta-Learner (Layer 2) là học hỏi dữ liệu quá khứ, đánh giá phong độ (Rolling Accuracy) của từng Engine để chấm điểm **Confidence Score (0-100%)** cho các tín hiệu tương lai.

## 📦 Danh Sách Công Việc (Backlog)

### Epic 1: Feature Engineering (Chuẩn bị Dữ liệu Huấn luyện)
- [x] **Task 1.1 - Khai thác DB:** Đọc toàn bộ bảng `table_vltk_signals`, loại bỏ các ngày chưa có `hit_count` (Pending).
- [x] **Task 1.2 - Tạo Đặc trưng (Features):**
  - X1: Loại Engine (One-hot encoding: NUM, WX, LS, MH, IC).
  - X2: Biến thời gian (Thứ trong tuần, Tháng).
  - X3: Rolling Win-Rate (Tỷ lệ thắng 7 ngày, 30 ngày gần nhất của Engine đó).
- [x] **Task 1.3 - Nhãn (Labels):** y = 1 (nếu `hit_count` > 0), y = 0 (nếu `hit_count` == 0).

### Epic 2: Model Training & Evaluation
- [x] **Task 2.1 - Huấn luyện:** Code `MetaLearner` sử dụng thuật toán `XGBoost Classifier`.
- [x] **Task 2.2 - Đánh giá & Export:** Test model trên Holdout Set (20% dữ liệu cuối), in ra ROC-AUC và xuất model ra `models/vltk_meta_learner.xgb`.

### Epic 3: Inference & Integration
- [x] **Task 3.1 - Inference Pipeline:** Viết hàm `predict_today()` để lấy Giải ĐB hôm qua -> 5 Engine sinh tín hiệu -> Meta-Learner chấm điểm Confidence.
- [x] **Task 3.2 - Cập nhật DB:** Lưu lại kết quả dự báo có kèm `confidence` vào DB cho hệ thống UI React đọc.

## 🛡️ Kiến trúc & Công nghệ
- **Ngôn ngữ/Thư viện:** Python, Pandas, Scikit-learn, XGBoost.
- **Tương thích:** Tách biệt hoàn toàn với Layer 3 (Mô hình Match/Top 2 Thống kê). Khối VLTK hoạt động độc lập (Ensemble cấp cao).
