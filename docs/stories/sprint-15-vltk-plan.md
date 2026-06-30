# Kế Hoạch Sprint 15: VLTK Meta-Learner Integration
*Thực thi phân lớp Autoregressive Feedback từ Tín hiệu Top (D-1)*

## 🎯 Mục Tiêu Sprint
Hoàn thành **Layer 1B** (Khối sinh tín hiệu từ Tín hiệu Top D-1) và thiết lập cơ sở hạ tầng (Database Schema) cho Meta-Learner. Đảm bảo toàn bộ 10 năm dữ liệu quá khứ được generate thành công để phục vụ việc huấn luyện ML ở Sprint tiếp theo.

## 📦 Danh Sách Công Việc (Backlog)

### Epic 1: Database & Hạ Tầng
- [x] **Task 1.1:** Tạo bảng `table_vltk_signals` trong `src/data/database.py` bằng SQLAlchemy.
- [x] **Task 1.2:** Viết kịch bản tự động dọn rác (Garbage Collection) TTL xóa dữ liệu dự báo quá 3 ngày (chỉ giữ lại dữ liệu đã gán nhãn).
- [x] **Task 1.3:** Nâng cấp `feature_engineer.py` (dòng 235-241) để lưu trữ TOÀN BỘ 5 phân lớp của Tín hiệu Top thay vì chỉ lấy 2 phân lớp cuối.

### Epic 2: Phát triển các Core Engines (Layer 1B)
*(Viết Native Python `src/astro/` để chạy Offline thay vì gọi API Vanly nhằm đảm bảo Batch Job ban đêm không bị nghẽn mạng).*

- [x] **Task 2.1 - Thần Số Học (NUM-FB):** Viết logic rút gọn 5 phân lớp thành Core Number và ánh xạ ra tập tín hiệu cùng tổng.
- [x] **Task 2.2 - Ngũ Hành (WX-FB):** Viết logic đếm phân phối Ngũ Hành (1-2 Mộc, 3-4 Hỏa...) để tìm Dominant Element và sinh tập tín hiệu shadow.
- [x] **Task 2.3 - Lạc Thư Cửu Cung (LS-FB):** Code logic map ma phương 3x3 và lấy tín hiệu đối xung.
- [x] **Task 2.4 - Mai Hoa (MH-FB):** Viết engine Mai Hoa native python (hoặc dùng `lunar-python`) hỗ trợ gieo quẻ từ tổ hợp 5 phân lớp dữ liệu (tổng đầu/tổng cuối). Phân tách rõ output Tiên Thiên và Hậu Thiên.
- [x] **Task 2.5 - Kinh Dịch (IC-FB):** Viết logic gieo 6 hào từ 5 phân lớp dữ liệu.

### Epic 3: Pipeline & Backtesting
- [x] **Task 3.1:** Viết script `src/scripts/generate_vltk_history.py` chạy lặp qua 10 năm draw_result.
- [x] **Task 3.2:** Bơm dữ liệu từ 5 Engine vào bảng `table_vltk_signals`.
- [x] **Task 3.3:** Viết hàm cập nhật Ground Truth (Độ hội tụ thực tế) cho các tín hiệu lịch sử.

## 🛡️ Rủi Ro & Giải Pháp
- **Tắc nghẽn CPU:** `generate_vltk_history.py` cần tính toán hàng vạn quẻ. Giải pháp: Dùng `concurrent.futures.ProcessPoolExecutor` chia nhỏ theo năm.
- **Rác Database:** Phải áp dụng Rule 4 — Các file log/tạm của quá trình generate phải lưu vào `.abi_cache/tmp/`.
