# Brief: Avatar Feature Expansion (Zero-Bias Personalization)

## 1. Problem Statement
Hệ thống tạo tín hiệu Huyền học (Layer 1A) hiện tại đang mắc 2 vấn đề lớn:
1. **Thiếu tính cá nhân hóa từ gốc:** Dữ liệu backfill 10 năm đang gán chung 1 rổ số của Ngày (Thời Gian chung) cho toàn bộ 5 User.
2. **Nguy cơ mất mát Alpha do Định kiến (Human Bias):** Việc dự định áp dụng màng lọc "xóa bỏ các số khắc mệnh" là một sự áp đặt chủ quan của con người. Trong lottery draw, các con số tương khắc (Khắc Xuất/Khắc Nhập) trong những hoàn cảnh thời gian (Regime) cụ thể có thể lại là những con số có xác suất Hit cao nhất. Việc lược bỏ sớm sẽ làm "mù mắt" Meta-Learner (Tầng 4), khiến AI không thể đánh giá toàn diện.

## 2. Target Audience
- **Primary:** Hệ thống AI Meta-Learner (XGBoost Tầng 4) - Cần Không gian Đặc trưng (Feature Space) Center Digit rộng Center Digit tốt để tự dò tìm quy luật ẩn.
- **Secondary:** Quant Traders - Những người sẽ tổ chức "Đấu trường Sinh Tử" để chọn ra Avatar/Chiến lược chiến thắng từ Monte Carlo, sau đó đem đi Allocate Live.

## 3. Core Features (Must-Have)
1. **Bazi Personal Engine (`bz_personal_engine.py`):**
   - **Tuyệt đối không lược bỏ số.**
   - Thuật toán lấy gộp (Union) toàn bộ rổ số của: Bản Mệnh User + Can Ngày + Chi Ngày. 
   - Số lượng dao động khoảng 16-24 số / ngày / User.
2. **Qimen Personal Engine (`qm_personal_engine.py`):**
   - Lấy gộp toàn bộ rổ số của: Bản Mệnh User + Cửa Trực Sử + Sao Trực Phù.
3. **Nâng cấp Backfill Script (`backfill_vltk_signals.py`):**
   - Đọc cột `element` (Thủy, Hỏa, Kim...) của từng User từ DB và nạp vào Engine.
   - Lưu lượng dữ liệu mở rộng này xuống bảng `table_user_vltk_signals` với cờ `BZ-Personal` và `QM-Personal`.

## 4. Bổ sung từ Data Scientist: Tính năng Feature Traceability (BẮT BUỘC)
Để trả lời được câu hỏi của người dùng: *"Đối chiếu để xem những số Hit giải sẽ có đặc tính gì, quy luật ra sao cả về chiều rộng lẫn chiều sâu"*, hệ thống bắt buộc phải có tính năng **Truy xuất Nguồn gốc (Feature Traceability)**.
- **Hiện tại:** Engine trả về mảng số vô tri `["01", "10", "34"]`. Tầng 4 chỉ biết nó nổ hay trượt.
- **Giải pháp mới:** Engine phải lưu trữ Metadata siêu chi tiết đi kèm.
  - VD: `{"01": {"source": "Bản mệnh Thủy", "type": "Sinh Trợ"}, "34": {"source": "Can Ngày Mộc", "type": "Tương Khắc"}}`
- **Lợi ích:** Dựa vào bảng Metadata này, AI Tầng 4 mới phân tích được chiều sâu: *“À, con số nổ Top 2 hôm nay tuy là nằm trong rổ số của User A, nhưng nó có đặc tính là Khắc Xuất với Can Ngày”*.

## 5. Success Metrics
- **Đa dạng hóa:** 5 User phải có 5 rổ số với các thành phần và Metadata khác biệt nhau trong cùng 1 ngày.
- **Toàn vẹn Dữ liệu:** Hệ thống sinh đủ 172,680 tín hiệu cá nhân hóa mới mà không gây lỗi Out-of-Memory khi thao tác với SQLite.
- **Tìm ra Kẻ Chiến Thắng (Winner Selection):** Chạy lại lệnh Backtest Monte Carlo 10 năm. AI sẽ tự động in ra Báo cáo: "Avatar nào, mang mệnh gì, Allocate rổ số gộp kiểu nào thì sống sót qua nhiều Chu kỳ 3 tháng nhất".

## 6. Next Steps
1. Xây dựng 2 file Engine Cá nhân hóa có tích hợp xuất Metadata Nguồn Gốc.
2. Cập nhật script Backfill.
3. Chạy lại Backfill Offline (1-2 phút).
4. Khởi chạy lại đấu trường Monte Carlo Backtest.
