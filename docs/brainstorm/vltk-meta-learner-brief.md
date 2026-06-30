# Brief: Module VLTK (Vanly - Thống Kê) Meta-Learner

## 1. Problem Statement
Hệ thống Dinh So hiện tại trộn lẫn dữ liệu Huyền học (Vanly) và Thống kê (TK) vào cùng một mô hình (Early Fusion), khiến các tín hiệu Huyền học bị lu mờ bởi các trọng số lớn của Thống kê (như Nhịp Gan). Cần một kiến trúc mới để tách bạch, đánh giá hiệu quả độc lập và kết hợp thông minh (Late Fusion / Stacking) nhằm tối ưu hóa PnL cho các vé position đòn bẩy cao (Combo 2, Combo 3, 3 Center Digit).

## 2. Kiến trúc Giải pháp (Ensemble Stacking)

### Bước 1: Base Generators (Rule-Based Engines)
Xây dựng các Module độc lập không dùng ML, chỉ dùng Logic (Rule-based) để sinh ra các "Shortlist" số mỗi ngày vào lúc 18h15.

#### 1A. Module Mai Hoa Thời Gian (MH-Time)
- **Input:** Thời điểm 18h15 hàng ngày (Âm lịch: Năm, Tháng, Ngày, Giờ).
- **Logic:** Tính Thượng/Hạ Quái (mod 8) → Hào Động (mod 6) → Thể/Dụng → Ngũ Hành → Tiên Thiên/Hậu Thiên Số.
- **Output:** `shortlist_mh_time[]` (VD: [86, 68, 22, 82, 28, 05, 50]).
- **Variants:** Chạy 3 bản — Chung (18h15), Bát Tự TK (ngày sinh TK), Bát Tự LNL (ngày sinh Lưu Ngọc Linh).

#### 1B. Multi-Engine Feedback (Dư Khí từ ĐB hôm qua) ⭐ MỚI
Dùng TOÀN BỘ 5 chữ số Giải Đặc Biệt hôm qua (VD: `97686`) làm hạt giống (Seed) cho nhiều Engine khác nhau.
Đặc tính chung: Deterministic, 100% backtestable, Feature trực giao với Thống kê.

**1B-i. Mai Hoa Feedback (MH-FB):**
- **Input:** 2 số cuối ĐB (`86`) + 3 số cuối (`686`) + 5 số đầy đủ (`97686`).
- **Logic 2-cuối:** Số_1(8) → Quẻ Khôn, Số_2(6) → Quẻ Khảm, Hào Động = (8+6)%6.
- **Logic 3-cuối:** Hàng trăm(6) → Thượng Quái, Chục(8) → Hạ Quái, Đơn vị(6) → Hào Động.
- **Logic 5-số:** (9+7+6)%8 → Thượng, (9+7+6+8+6)%8 → Hạ, Tổng%6 → Hào.
- **Output:** 3 bộ `shortlist_mh_fb[]` (mỗi cách cắt cho Shortlist khác nhau).

**1B-ii. Thần Số Học Feedback (NUM-FB):**
- **Input:** Tổng rút gọn 5 chữ số ĐB → Số Chủ Đạo.
- **Logic:** `97686` → 9+7+6+8+6 = 36 → 3+6 = **9** → Gia đình Tổng 9.
- **Output:** `shortlist_num_fb[]` = [09, 18, 27, 36, 45, 54, 63, 72, 81, 90].
- **Ưu điểm:** Sample size lớn (~400 mẫu/nhóm/10 năm). Dễ code, dễ backtest.

**1B-iii. Ngũ Hành Thành Phần Feedback (WX-FB):**
- **Input:** 5 chữ số ĐB → map từng chữ số sang Ngũ Hành.
  - Mapping: 1,2=Mộc | 3,4=Hỏa | 5,6=Thổ | 7,8=Kim | 9,0=Thủy.
- **Logic:** `97686` → [Thủy, Kim, Thổ, Kim, Thổ] → Kim+Thổ chiếm 80% = "Dư Khí Kim/Thổ".
- **Output:** `shortlist_wx_fb[]` = các số 2 chữ số thuộc hành chiếm ưu thế.
- **Ưu điểm:** ~200 mẫu/combo Ngũ Hành/10 năm. Logic đơn giản nhất.

**1B-iv. Kinh Dịch Seeded Feedback (IC-FB):**
- **Input:** 5 chữ số ĐB quyết định 5/6 hào (mỗi digit % 4 → giá trị hào), hào 6 từ tổng.
- **Logic:** Tạo Quẻ Chủ + Quẻ Biến (hệ 6 hào) khác hoàn toàn Mai Hoa (hệ Tam Tài).
- **Output:** `shortlist_ic_fb[]` qua ánh xạ Hậu Thiên Bát Quái.
- **Ưu điểm:** Hệ quy chiếu khác biệt hoàn toàn so với Mai Hoa.

**1B-v. Lạc Thư / Cửu Cung Feedback (LS-FB):**
- **Input:** 5 chữ số ĐB đặt lên Ma phương Lạc Thư 3×3.
  ```
  4 | 9 | 2        (Tốn - Ly - Khôn)
  3 | 5 | 7   →    (Chấn - Trung - Đoài)
  8 | 1 | 6        (Cấn - Khảm - Càn)
  ```
- **Logic:** Xác định cung kích hoạt → sinh số từ cung đối xung hoặc sinh hợp.
- **Output:** `shortlist_ls_fb[]` ~8 số.

**Rủi ro & Mitigation chung cho 1B:**
- Sample size nhỏ cho MH-FB, IC-FB (~55/quẻ). Mitigation: Gộp quẻ theo Ngũ Hành Thể (5 nhóm).
- NUM-FB và WX-FB có sample lớn, ưu tiên backtest sớm nhất.

#### 1C. Module Bát Tự (BZ-Time / BZ-TK / BZ-LNL)
- **Logic:** Dịch Can Chi Nhật Chủ / Dụng Thần → Ngũ Hành → shadow Số → Shortlist Số.

#### 1D. Module Kỳ Môn (QM-Time)
- **Logic:** Cửu Cung / Bát Môn → Lạc Thư → Shortlist Số.

#### 1E. Confidence Multipliers (Không sinh số, chỉ tăng/giảm trọng số)
- **Energy Engine:** Biorhythm + Tiết Khí + Cửu Cung Sao → Overall Energy Score (0-100).
- **Planetary Hours:** Cát tinh/Hung tinh tại giờ 18h15 → Multiplier (0.5x - 2.0x).

#### Data Pipeline
- Pre-calculate 10 năm quá khứ + 10 năm tương lai cho Module 1A, 1C, 1D, 1E.
- Module 1B (Feedback) backtest offline toàn bộ lịch sử (vì ĐB mỗi ngày đã biết).
- Module 1B chạy online mỗi tối (ngay sau khi có draw_result) để sinh Shortlist cho ngày mai.

### Bước 2: Meta-Learner (Trọng tài AI)
Thay vì bắt AI tự học quy luật tử vi, AI sẽ đóng vai trò "Trọng tài" đánh giá độ chính xác của các Chuyên gia (Base Generators) ở Bước 1.
- **Input:** Shortlist MH-Time, MH-Feedback, BZ (TK/LNL), QM, Top Số Thống kê, Energy Score, Planetary Hour.
- **Task:** Backtest với draw_result thực tế để tìm quy luật:
  - *"Trong điều kiện ngày X, Chuyên gia Y dự đoán chính xác nhất"*.
  - *"Khi MH-Feedback và MH-Time cùng cho ra con 68, xác suất Hit tăng gấp 3 lần"*.
  - *"Shortlist VL cho TK chính xác hơn Chung vào các ngày Mộc vượng"*.
- **Output:** Giao tập (Intersection) có trọng số của các Chuyên gia tin cậy nhất → Top Các Số Base (Tâm).

### Bước 3: Combinatorial Models (Tối ưu hóa Danh mục)
Xây dựng các Module chuyên ghép số:
- **VLTK CB2 (Combo 2 - Combo 2):** Lấy Top Số từ Meta-Learner ghép cặp. AI sẽ học cách phân bổ vốn (Kelly Criterion) giữa Allocate Match bảo toàn vốn và Allocate Combo 2 đột phá PnL.
- **VLTK CB3 (Combo 3 - Combo 3 / 3 Center Digit):** Ghép 3 số có độ tương quan (Correlation) cao nhất hoặc được support bởi nhiều Chuyên gia nhất.

### Bước 4: Portfolio Diversification (Đa dạng hóa Danh mục)
Module tối ưu phân bổ vốn TOÀN HỆ THỐNG:
- **Input:** Tín hiệu từ tất cả Module (VLTK Match2, Top2, CB2, CB3, Ensemble cũ).
- **Task:** So sánh PnL thực tế của từng danh mục, tìm tỷ lệ phân bổ vốn tối ưu.
- **Output:** Bảng phân bổ vốn động hàng ngày (VD: 40% Match2, 30% CB2, 20% Top2, 10% CB3).

## 3. Vận Hành & Tối Ưu (Batch & Cleanup)
- **Time Window:** 23h00 - 05h00.
- **Nhiệm vụ:** Retrain Meta-Learner bằng Incremental Learning (chỉ cập nhật trọng số với draw_result của ngày hôm đó, không train lại toàn bộ 10 năm).
- **Garbage Collection (Dọn rác):** Implement cơ chế TTL (Time-To-Live) cho các file JSON dự đoán nháp. Khóa (Freeze) bộ não (.brain / weights) cho từng Module để tái sử dụng mà không cần load lại từ đầu.

## 4. Success Metrics
- PnL của danh mục CB2/CB3 cao hơn tối thiểu 15% so với Allocate Base đơn lẻ.
- Win-rate của Meta-Learner trong việc "chọn đúng Chuyên gia của ngày" đạt > 60%.
- Giảm thiểu dung lượng ổ đĩa thừa thông qua Garbage Collection tự động mỗi đêm.
