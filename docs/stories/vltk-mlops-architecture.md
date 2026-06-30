# VLTK Meta-Learner MLOps v2.0 Architecture (Kiến trúc 3 Module)

> **[CẬP NHẬT 2026-06-06]**: Đã lấp lỗ hổng kiến trúc và chính thức áp dụng mô hình 3 Module phân lớp rõ ràng.

Để tận dụng toàn bộ sức mạnh của 10 năm dữ liệu Huyền học, Tầng ML Layer Level 0 được chia làm 3 Module độc lập, tạo ra 18 nhánh Base Models cung cấp góc nhìn đa chiều cho Meta-Learner:

### 1. Module 1: Ensemble Thống Kê + Vạn Lý Cơ Bản
- **Dữ liệu**: Kéo từ `DailyDraw` và `RegionalAstroCache`.
- **Features**: Tập trung vào Thống kê tần suất (Gan, Nhịp, shadow số) kết hợp các yếu tố Vạn Lý cơ bản (Thiên Can, Địa Chi, Tiết Khí).
- **Mục tiêu**: Tìm kiếm các con số đang có "đà" (Momentum) tốt theo góc nhìn xác suất cổ điển.

### 2. Module 2: Personalized VLTK (Cá nhân hóa)
- **Dữ liệu**: Kéo từ `table_user_vltk_signals`.
- **Features**: Ma trận thưa (Sparse Matrix) sinh ra từ 5 User giả lập x 3 Engines (BZ-Time, QM-Time, MH-Time). Tổng cộng 15 boolean features (`m2_userX_engineY`).
- **Mục tiêu**: Tìm kiếm các con số "hợp vận" với các lá số Bát Tự đại diện, ứng dụng thực tế thuyết Tương Sinh Tương Khắc vào xác suất.

### 3. Module 3: Autoregressive VLTK (Hạt giống hôm trước)
- **Dữ liệu**: Kéo từ `table_vltk_signals`.
- **Features**: Ma trận thưa sinh ra từ tín hiệu Top 5 số ngày hôm trước chạy qua 5 Core Engines (NUM, WX, MH, IC, LS). Tổng cộng 5 boolean features (`m3_engineZ`).
- **Mục tiêu**: Bắt các nhịp sóng hồi (Autoregressive Feedback), xem sự kiện hôm trước tác động thế nào đến con số hôm nay qua lăng kính Dịch Lý.

### 4. Tầng Meta-Evolution Learner (Module 4)
- Áp dụng **Out-Of-Fold (OOF) Stacking**.
- Thuật toán `LogisticRegression` đóng vai trò Trọng Tài, nhận 18 xác suất (probabilities) đầu vào từ M1, M2, M3 để đưa ra Quyết định chốt số cuối cùng, khắc phục nhược điểm Average đơn thuần.
