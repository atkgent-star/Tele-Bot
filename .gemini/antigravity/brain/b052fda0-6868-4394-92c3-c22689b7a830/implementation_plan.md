# KẾ HOẠCH TÁI CẤU TRÚC: KIẾN TRÚC SUY LUẬN & META-LEARNER (MODULE 4)

Quá trình kiểm toán kỹ thuật theo yêu cầu của Hội đồng đã làm rõ một lỗ hổng nghiêm trọng (Gap) giữa Tài liệu Thiết kế (`vltk-meta-learner-architecture.md`) và Thực trạng Code (`predict_today.py`). Việc hệ thống trả về `012345` không phải do AI hỏng, mà do Kiến trúc Suy luận (Inference) đang bị cắt xén (Bypass).

## 1. Phân Tích Lỗ Hổng Kiến Trúc (Architectural Gap)

Theo thiết kế ban đầu, VLTK Pipeline là một hệ thống **Stacking Ensemble**:
- **Layer 1:** Gồm M1 (Thống kê Toán học - biến thiên liên tục), M2 (VLTK Cá nhân - nhị phân), M3 (VLTK Autoregressive - nhị phân).
- **Layer 2:** Meta-Learner (Module 4) kết hợp xác suất của M1, M2, M3 bằng `LogisticRegression` để ra kết quả cuối.

**Thực trạng Sai Lệch (Gap):**
File `predict_today.py` hiện tại **CHỈ gọi duy nhất nhánh M2** và xuất thẳng kết quả ra màn hình. Vì M2 chỉ nhận vào dữ liệu nhị phân (1/0) từ Vạn Lý, và AI đánh giá dữ liệu này là nhiễu, nó trả về mức điểm hòa vốn `50.2096%` cho gần 100 con số. Do không có thuật toán Break-tie (Phá vỡ thế hòa), Pandas tự động xếp hạng `00 01 02 03 04` lên Top 1. 

**Về câu hỏi số lượng quẻ Vạn Lý:**
Qua kiểm tra mã nguồn `numerology_engine.py`, `wuxing_engine.py`, v.v..., mỗi quẻ VLTK sinh ra khoảng từ **6 đến 11 số**. 5 Engine kết hợp lại tạo ra khoảng **20 - 30 số** mỗi ngày. Tỷ lệ này là quá ít để phân loại, dẫn đến 70-80 số còn lại bị cào bằng điểm.

## 2. Giải Pháp Nâng Cấp (Model Improvement)

Để biến hệ thống thành một cỗ máy dự báo thực sự, chúng ta cần hoàn thiện Kiến trúc Stacking Ensemble và thiết kế lại Hàm Xếp Hạng.

> [!IMPORTANT]
> **Thay đổi cốt lõi:** Các con số sẽ không bao giờ bị đồng điểm (Tie) nữa. Xác suất sẽ là sự kết hợp (Weighted Sum) giữa Tần suất Toán Học (M1) và Tín Hiệu Vạn Lý (M2, M3).

### Giai đoạn 1: Triển khai Meta-Learner (Module 4)
- Viết mới `src/strategy/vltk/meta_learner.py`.
- Tầng này sẽ nhận Đầu vào (Inputs) là 3 xác suất: `proba_m1`, `proba_m2`, `proba_m3`.
- Sử dụng thuật toán **Logistic Regression với Positive Constraints (Non-Negative Weights)**. Thuật toán này ép hệ thống KHÔNG BAO GIỜ được đánh điểm ÂM cho tín hiệu VLTK. Nghĩa là: Nếu có VLTK thì được cộng điểm, nếu không có thì giữ nguyên, tuyệt đối không bị trừ điểm như hiện tại.

### Giai đoạn 2: Nâng cấp Pipeline Suy Luận (`predict_today.py`)
- Thay vì chỉ chạy M2, Script sẽ gọi cả **M1 (Thống kê Gan/Nháy)** để lấy nền tảng xác suất biến thiên (như anh đã thấy trong `prove_ml.py` với các mức 70%, 58%).
- Gọi M2/M3 để lấy điểm cộng (Bonus Points).
- Truyền toàn bộ qua `MetaLearner.predict()`.

### Giai đoạn 3: Thuật toán Break-Tie Cơ học
- Áp dụng nguyên tắc Tie-breaker: Nếu 2 con số có xác suất AI bằng nhau chính xác đến 4 chữ số thập phân, hệ thống sẽ tự động so sánh **Số ngày Gan** -> **Tần suất 30 ngày** để xếp hạng. Không bao giờ để Pandas xếp hạng theo bảng chữ cái (00 01 02 03).

## 3. Lộ Trình Thực Thi
- **B1:** Xóa bỏ `predict_today.py` rác hiện tại, tạo module `inference_pipeline.py` chuẩn mực.
- **B2:** Chỉnh sửa `base_stream_trainer.py` để lưu trữ cả mô hình M1, M2, M3 một cách đồng bộ.
- **B3:** Viết Logic cho Meta Learner và hàm Break-tie.

## 4. Câu hỏi cho Hội đồng
1. Với Meta Learner, anh muốn thiết lập Trọng Số Cứng (Hard-coded Weights) (Ví dụ: Thống kê chiếm 70% quyết định, Vạn Lý chiếm 30%) hay để AI (Logistic Regression) tự động tìm ra trọng số tốt nhất qua 10 năm dữ liệu?
2. Có cần em cấu hình cho hệ thống luôn luôn hiển thị các chỉ số phụ (Số ngày Gan, Số nháy Lô Rơi) bên cạnh Xác suất để anh dễ đưa ra quyết định tay không?

*Đợi Hội đồng phê duyệt để tiến hành đập đi xây lại.*
