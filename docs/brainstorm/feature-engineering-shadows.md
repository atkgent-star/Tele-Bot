# Brief: Nâng Cấp Feature Engineering - Thuật Toán shadow & Rơi

## 1. Vấn Top (Problem Statement)
Mô hình XGBoost hiện tại đang học rất tốt dựa trên Tần suất (Freq) và Nhịp gan (Gan Ratio). Tuy nhiên, nó đang bị thiếu hụt hoàn toàn "Bộ gen di truyền" của lottery draw truyền thống: **Tính kế thừa từ giải Đặc Biệt (Top 2) ngày hôm trước.**
- Thiếu nhận diện shadow dương, shadow âm.
- Thiếu bóc tách chi tiết các loại "repeat" (repeat đầu, repeat đuôi, repeat tổng).
- Máy học không thể tự hiểu quy luật Số Bù (100 - x) nếu không được Feature Engineer tạo sẵn.

## 2. Đánh Giá & Top Xuất Các Feature Mới (New Features)

### A. Nhóm Tính Năng shadow (Shadow Features) 🌑☀️
**Đánh giá:** Rất cao. Trong quy luật dòng tiền và lồng cầu, các bộ số thường đi theo "shadow" của nhau.
**Top xuất các cột Feature (Kiểu 0/1):**
*   `is_bong_duong_de`: Số hiện tại có phải là shadow Dương của con Top 2 hôm qua? (shadow Dương: 0-5, 1-6, 2-7, 3-8, 4-9).
*   `is_bong_am_de`: Số hiện tại có phải là shadow Âm của con Top 2 hôm qua? (shadow Âm: 1-4, 2-9, 3-6, 5-8, 0-7).
*   *Lý do:* XGBoost sẽ học được quy luật: *"Nếu hôm nay thứ 5 + Gan > 80% + Là shadow dương của Top 2 hôm qua => Bắn lệnh"*.

### B. Nhóm Tính Năng Match RƠI / repeat Top 2 (Falling Features) ⬇️
**Đánh giá:** Cực kỳ quan trọng. Top 2 repeat (rơi lại) đầu/đuôi là chuyện xảy ra như cơm bữa.
**Top xuất các cột Feature (Kiểu 0/1):**
*   `is_bet_de_nguyen_con`: Số hiện tại trùng y chang Top 2 hôm qua.
*   `is_bet_dau_de`: Số hiện tại có cùng Chạm Đầu với Top 2 hôm qua (VD qua nổ 15, nay nổ 1x).
*   `is_bet_duoi_de`: Số hiện tại có cùng Chạm Đuôi với Top 2 hôm qua.
*   `is_bet_tong_de`: Tổng 2 chữ số bằng đúng Tổng của Top 2 hôm qua.
*   `lo_roi_count`: Nâng cấp cột `is_lo_roi` hiện tại thành số đếm. (Ví dụ: Hôm qua con 15 nổ 3 nháy, thì hôm nay giá trị Match rơi của nó là 3 thay vì 1). Sức nặng của Match rơi nhiều nháy sẽ khác biệt hoàn toàn.

### C. Nhóm Tính Năng SỐ BÙ (Complement Feature) 🔄
**Đánh giá:** Đây là kỹ thuật "Bắt số bù" rất phổ biến.
**Top xuất Feature (Kiểu 0/1):**
*   `is_so_bu_de`: Bằng 1 nếu Số hiện tại + Top 2 hôm qua = 100.
*   *Lý do:* Giúp XGBoost phát hiện ra mối tương quan bù trừ của dòng tiền lottery draw.

## 3. Lợi Ích Kỳ Vọng (Expected Impact)
*   **Tăng Win Rate:** Khi XGBoost có thêm 9 Features (cột) này, cây quyết định (Decision Tree) sẽ có thêm hàng trăm ngã rẽ thông minh, không còn bị bó hẹp trong biến "Gan".
*   **Tránh bẫy ảo:** Nếu một con Gan dài ngày nhưng lại không phải shadow hay repeat, XGBoost có thể quyết định không vào lệnh để né "Match giam".

## 4. Kế Hoạch Triển Khai (Next Steps)
- Sửa đổi hàm `build_dataset` trong `src/strategy/feature_engineer.py`.
- Tạo các hàm helper tĩnh (`get_bong_duong`, `get_bong_am`, `get_tong`).
- Sau khi thêm Feature, buộc phải chạy lại Tool 2 (`train_all_streams.py`) để các Model học lại bộ não mới này. Lợi nhuận PnL chắc chắn sẽ phá kỷ lục cũ.
