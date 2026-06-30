# Kế Hoạch Tích Hợp Kiến Trúc VLTK Meta-Learner

**Trạng thái:** Lên Kế Hoạch (Planning)
**Mục tiêu:** Xây dựng hệ thống Phân tích Đa biến (Multivariate Analysis) bằng cách kết hợp Mô hình Chuỗi thời gian (Thống Kê) và Động học Trường năng lượng (Vanly Engine). Hệ thống nhằm tối ưu hóa danh mục phân bổ vốn cho các vị thế Match (Match 2, Match 3), vị thế Top (Top 2, Top 3) và các tổ hợp Combo (CB2, CB3).

---

## 1. Kiến Trúc Tổng Thể (3 Layers)

Hệ thống chuyển dịch từ kiến trúc "Early Fusion" (trộn lẫn dữ liệu thô) sang "Stacking Ensemble" (Tổ hợp Chuyên gia).

### Layer 1: Các Khối Tạo Tín Hiệu Độc Lập (Base Signal Generators)
Không sử dụng Machine Learning ở tầng này. Các khối hoạt động dựa trên Rule-based để sinh ra các "Tập tín hiệu mục tiêu" (Target Signal Sets).

#### 1A. Time-based Generators (Dựa trên Time-stamp)
Sử dụng mốc thời gian chốt dữ liệu hàng ngày (18h15) làm input:
- **Mai Hoa (MH-Time):** Xây dựng cấu trúc Thượng/Hạ quái để trích xuất tín hiệu Tiên Thiên/Hậu Thiên. Có 3 luồng chạy song song: Hệ quy chiếu chung, Hệ quy chiếu cá nhân hóa (TK, LNL).
- **Bát Tự (BZ-Time):** Phân tích Can Chi, xác định Dụng Thần để định vị cấu trúc Ngũ Hành và shadow Âm/Dương của tín hiệu.
- **Kỳ Môn (QM-Time):** Sử dụng ma trận Cửu Cung, Bát Môn ánh xạ lên Lạc Thư.

#### 1B. Autoregressive Feedback (Dựa trên Tín hiệu Lõi Top) ⭐ Trọng Tâm Mới
Sử dụng trọn vẹn 5 phân lớp dữ liệu của **Tín hiệu Top 5 số (D-1)** (Dữ liệu chốt phiên ngày hôm trước) làm Hạt giống (Seed) để sinh tín hiệu cho phiên T.

- **Mai Hoa Feedback (MH-FB):** Cắt lớp 5 phân lớp dữ liệu (VD: Chia nửa, lấy 3 lớp cuối, hoặc tổng 5 lớp) để tạo các cấu trúc Quái và Hào động khác nhau.
- **Numerology Feedback (NUM-FB):** Rút gọn tổng 5 phân lớp dữ liệu thành 1 Chỉ số Đại diện (Core Number), từ đó nội suy ra tập tín hiệu cùng nhóm tổng.
- **Ngũ Hành Feedback (WX-FB):** Ánh xạ 5 phân lớp sang hệ Ngũ Hành. Xác định Hành chiếm ưu thế (Dominant Element) để định hình xu hướng dư khí cho phiên T.
- **Kinh Dịch Feedback (IC-FB):** Sử dụng 5 phân lớp dữ liệu làm biến số cho 6 Hào (Hexagram lines), tạo ra Tập tín hiệu khác biệt hoàn toàn với Mai Hoa.
- **Lạc Thư Feedback (LS-FB):** Trải 5 phân lớp dữ liệu lên ma phương 3x3 để xác định các Cung Năng lượng được kích hoạt, lấy tín hiệu từ các cung đối xung/sinh hợp.

#### 1C. Environmental Multipliers (Hệ số Môi trường)
Không sinh tập tín hiệu trực tiếp, đóng vai trò cấp trọng số (Weights) cho Layer 2:
- Biorhythm Score, Tiết Khí, Cửu Cung Sao.
- Khung giờ hành tinh (Planetary Hours) tại mốc 18h15.

---

### Layer 2: Trọng Tài AI (Meta-Learner)
Đóng vai trò "Màng lọc" (Filter) và "Giao tập" (Intersection).

- **Nhiệm vụ:** Backtest (Kiểm thử quá khứ) các Tập tín hiệu từ Layer 1 với Kết quả thị trường thực tế (Ground Truth) để tìm ra quy luật hội tụ.
- **Cơ chế hoạt động:** *"Trong cấu trúc năng lượng X, khối tín hiệu Y có độ hội tụ cao nhất"*.
- **Đầu ra (Output):** Một danh sách rút gọn (Shortlist) các Tín hiệu có Trọng số Tự tin (Confidence Score) cao nhất.

---

### Layer 3: Tối Ưu Hóa Danh Mục (Portfolio Combinatorics)
Sử dụng Tín hiệu đầu ra từ Layer 2 để phân bổ vốn vào các rổ vị thế:

- **Khối Match (Match 2 / Match 3):** Tối ưu hóa điểm vào lệnh cho các vị thế Match độc lập.
- **Khối Top (Top 2 / Top 3):** Phân tích tín hiệu dành riêng cho các vị thế Top với cấu trúc tỷ lệ rủi ro/lợi nhuận (R:R) cao.
- **Khối Combo (CB2 / CB3):** Thuật toán tìm kiếm sự tương quan cặp. Sử dụng Tiêu chuẩn Kelly (Kelly Criterion) để quyết định tỷ lệ phân bổ vốn nhằm đột phá PnL thông qua các Combo 2, Combo 3.

---

## 2. Chiến Lược Vận Hành & Quản Trị Hệ Thống

### 2.1. Quản Trị Dữ Liệu (Data Pipeline)
- **Offline Backtest:** Tiền tính toán (Pre-calculate) toàn bộ dữ liệu của Layer 1A và 1C cho 10 năm lịch sử. Riêng Layer 1B (Feedback) tính toán tuần tự dựa trên chuỗi dữ liệu thực tế.
- **Garbage Collection (TTL Cache):** Quản lý nghiêm ngặt tài nguyên lưu trữ. Các file JSON chứa tập tín hiệu nháp của từng phiên sẽ bị xóa tự động (purge) vào lúc 05:00 sáng hàng ngày.

### 2.2. Lập Lịch Huấn Luyện (Batch Processing)
- **Khung giờ chạy ngầm:** 23:00 - 05:00 hàng ngày.
- **Học Tăng Cường (Incremental Learning):** Thay vì retrain toàn bộ 10 năm dữ liệu mỗi đêm, Meta-Learner chỉ nạp dữ liệu của phiên T (vừa kết thúc) để cập nhật và điều chỉnh lại Trọng số (Weights) trong file `.brain`.

---

## 3. Lộ Trình Triển Khai (Roadmap)

- **Sprint 1:** Triển khai Layer 1B (Autoregressive Feedback). Viết các scripts xử lý 5 phân lớp dữ liệu qua Mai Hoa, Thần Số, Ngũ Hành, Kinh Dịch, Lạc Thư.
- **Sprint 2:** Xây dựng Data Pipeline cho toàn bộ Layer 1 và khởi tạo cơ chế lưu trữ JSON nén (tránh phình DB).
- **Sprint 3:** Triển khai Layer 2 (Meta-Learner) với thuật toán học tăng cường.
- **Sprint 4:** Hoàn thiện Layer 3 (CB2, CB3) và đưa vào môi trường Sandbox chạy thử nghiệm (Paper Trading).
