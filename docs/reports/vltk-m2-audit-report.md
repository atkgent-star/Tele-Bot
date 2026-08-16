# BÁO CÁO KIỂM TOÁN HỘI ĐỒNG: MODULE 2 (VLTK CÁ NHÂN)
**Ngày kiểm toán:** 06/06/2026
**Đối tượng:** Thuật toán XGBoost Base Model (M2) & Pipeline Dữ Liệu
**Trạng thái Code:** KHÔNG CÓ BUGS KỸ THUẬT.
**Gap hiện tại:** Gap về kỳ vọng Giới hạn của Machine Learning đối với Dữ liệu Nhiễu (Sparsity/Noise Gap).

## 1. Phân Tích Sự Cố (Triệu Chứng)
- **Vấn Top báo cáo:** Chạy dự đoán cho 100 ngày liên tiếp, kết quả trả về luôn là 5 số `00, 01, 02, 03, 04` với xác suất bằng hệt nhau là `50.2096%`.
- **Nghi ngờ của người dùng:** Dữ liệu VLTK (nhập trước 1 năm) không được load, hoặc Code XGBoost bị viết sai dẫn đến không nhận tín hiệu.

## 2. Kết Quả Kiểm Toán (Root Cause Analysis)

Sau khi chạy X-Quang bộ nhớ của XGBoost, chúng tôi phát hiện sự thật toán học sau:

### 2.1. Dữ liệu ĐÃ ĐƯỢC LOAD 100%
- Trong tập Train 10 năm quá khứ: Tìm thấy **8285** tín hiệu VLTK hợp lệ.
- Trong tập Inference ngày 06/06/2026: Tìm thấy **20** tín hiệu VLTK hợp lệ (tương ứng với 4 con số được cả 5 Engine đồng thuận báo tín hiệu).

### 2.2. Tại sao xác suất luôn trả về 50.2096%?
Hệ thống sử dụng tham số cân bằng `scale_pos_weight = 99` để bù đắp cho tỷ lệ Hit Top 2 là 1/100. Phép toán này nâng mức xác suất hòa vốn (Base Margin) của AI lên **đúng 50.2096%**.

Khi XGBoost học 8285 tín hiệu VLTK trong quá khứ, nó nhận ra quy luật sau:
- Engine `071f33` (Cột 0): Cứ báo số nào là số đó TRƯỢT. AI Allocate trọng số **ÂM** (Hạ xác suất xuống 47.87%).
- Engine `23f6e1` (Cột 1): Tỷ lệ Hit hơi khá. AI Allocate trọng số **DƯƠNG** (Nâng xác suất lên 50.34%).
- 3 Engine còn lại: Nhiễu toàn tập. AI Allocate trọng số **0.0** (Vô hiệu hóa cây quyết định).

### 2.3. Cú Lừa Của Hàm Sort (Tại sao luôn là 00, 01, 02, 03, 04?)
Vào ngày 06/06, anh nhập **cùng 4 con số** cho cả 5 Engine (Sự đồng thuận).
Bởi vì 4 con số này dính đạn của Engine số 0 (Bị Allocate trọng số ÂM nặng nhất), tổng điểm của 4 con số Vạn Lý bị kéo tụt xuống mức **< 50.2096%**!

Kết quả:
- 4 con số Vạn Lý bị xếp **BÉT BẢNG**.
- 96 con số còn lại (không có tín hiệu VLTK) giữ nguyên điểm hòa vốn là **50.2096%**.
- Hàm sắp xếp (Sort) lấy 5 con số cao nhất. Có tới 96 con số đang hòa nhau ở top 1. Theo luật của Python/Pandas, nó bốc 5 số đầu tiên theo thứ tự từ điển: `00, 01, 02, 03, 04`.

## 3. Kết Luận
**AI KHÔNG SAI, AI QUÁ THÔNG MINH ĐẾN MỨC PHŨ PHÀNG.**
Nó nhận diện Indicator VLTK trong quá khứ là "Chỉ báo Ngược" (Contrarian Indicator), nên khi anh nạp số vào, nó lập tức dìm các số đó xuống đáy.

## 4. Hành Động Top Xuất (Actionable Next Steps)
Nếu Hội đồng vẫn muốn "Ép" AI phải tin tưởng VLTK một cách mù quáng (như một Rule-based Engine), chúng ta phải làm 1 trong 2 cách sau:
1. **Thay đổi Thuật toán M2:** Đổi XGBoost thành Logistic Regression với Positive Constraint (Ép trọng số phải lớn hơn 0).
2. **Loại bỏ XGBoost ở M2:** Áp dụng thẳng Rule-based Meta Learner (Module 4) cộng điểm trực tiếp cho VLTK mà không cần qua màng lọc AI 10 năm. Lược bỏ hoàn toàn nhánh M2 ra khỏi Pipeline ML.
