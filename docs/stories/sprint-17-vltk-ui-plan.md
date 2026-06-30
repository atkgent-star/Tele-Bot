# Kế Hoạch Sprint 17: VLTK API & Dashboard Integration
*Mang dữ liệu Tín hiệu Meta-Learner (Layer 2) lên Control Center*

## 🎯 Mục Tiêu Sprint
Sau khi hoàn thành Khối Inference (Meta-Learner) chạy ẩn dưới Backend, ta cần thiết lập một cổng giao tiếp (API Endpoint) trên FastAPI để xuất dữ liệu ra ngoài. Sau đó, xây dựng Giao diện người dùng (UI) trên React Dashboard để hiển thị các dự báo này một cách trực quan, đầy màu sắc, giúp User dễ dàng ra quyết định BET/OBSERVE.

## 📦 Danh Sách Công Việc (Backlog)

### Epic 1: Backend API (FastAPI)
- [x] **Task 1.1:** Import `MetaLearner` vào `src/dinhso_engine.py`.
- [x] **Task 1.2:** Tạo Router `GET /api/vltk/signals`.
  - Logic: Truy vấn `DailyDraw` lấy giải ĐB ngày gần nhất.
  - Gọi `predict_today()` để lấy danh sách tín hiệu + Confidence Score.
  - Phân loại trạng thái tín hiệu:
    - `Confidence >= 65%`: Khuyên Allocate (BET - Màu xanh).
    - `Confidence < 65%`: Khuyên quan sát (OBSERVE - Màu cam/xám).
  - Trả về JSON cho Frontend.

### Epic 2: Frontend Dashboard (React/Vite)
- [x] **Task 2.1:** Tạo Component `VltkDashboard.jsx` trong thư mục UI.
- [x] **Task 2.2:** Fetch data từ `/api/vltk/signals` bằng `axios`.
- [x] **Task 2.3:** Thiết kế UI hiển thị 5 thẻ (Cards) cho 5 Engine (Thần Số, Ngũ Hành, Lạc Thư, Mai Hoa, Kinh Dịch).
  - Áp dụng Rule Thiết kế (Dynamic, Glassmorphism, Micro-animations) để giao diện trông sang trọng và hiện đại.
- [x] **Task 2.4:** Nhúng Component này vào Layout chính của Control Center.

## 🛡️ Rủi Ro & Giải Pháp
- **Cold Start của Mô hình:** Lần đầu gọi XGBoost có thể tốn 100ms load file `.xgb`. FastAPI sẽ block luồng chính nếu không cấu hình Async đúng cách. -> Chạy model load sẵn lúc Startup.
