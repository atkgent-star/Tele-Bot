# Brief: Nâng Cấp Feature Engineering - Thuật Toán Bóng & Rơi

## 1. Vấn Đề (Problem Statement)
Mô hình XGBoost hiện tại đang học rất tốt dựa trên Tần suất (Freq) và Nhịp gan (Gan Ratio). Tuy nhiên, nó đang bị thiếu hụt hoàn toàn "Bộ gen di truyền" của xổ số truyền thống: **Tính kế thừa từ giải Đặc Biệt (Đề) ngày hôm trước.**
- Thiếu nhận diện bóng dương, bóng âm.
- Thiếu bóc tách chi tiết các loại "Bệt" (Bệt đầu, bệt đuôi, bệt tổng).
- Máy học không thể tự hiểu quy luật Số Bù (100 - x) nếu không được Feature Engineer tạo sẵn.

## 2. Đánh Giá & Đề Xuất Các Feature Mới (New Features)

### A. Nhóm Tính Năng BÓNG (Shadow Features) 🌑☀️
**Đánh giá:** Rất cao. Trong quy luật dòng tiền và lồng cầu, các bộ số thường đi theo "bóng" của nhau.
**Đề xuất các cột Feature (Kiểu 0/1):**
*   `is_bong_duong_de`: Số hiện tại có phải là Bóng Dương của con Đề hôm qua? (Bóng Dương: 0-5, 1-6, 2-7, 3-8, 4-9).
*   `is_bong_am_de`: Số hiện tại có phải là Bóng Âm của con Đề hôm qua? (Bóng Âm: 1-4, 2-9, 3-6, 5-8, 0-7).
*   *Lý do:* XGBoost sẽ học được quy luật: *"Nếu hôm nay thứ 5 + Gan > 80% + Là bóng dương của Đề hôm qua => Bắn lệnh"*.

### B. Nhóm Tính Năng LÔ RƠI / BỆT ĐỀ (Falling Features) ⬇️
**Đánh giá:** Cực kỳ quan trọng. Đề bệt (rơi lại) đầu/đuôi là chuyện xảy ra như cơm bữa.
**Đề xuất các cột Feature (Kiểu 0/1):**
*   `is_bet_de_nguyen_con`: Số hiện tại trùng y chang Đề hôm qua.
*   `is_bet_dau_de`: Số hiện tại có cùng Chạm Đầu với Đề hôm qua (VD qua nổ 15, nay nổ 1x).
*   `is_bet_duoi_de`: Số hiện tại có cùng Chạm Đuôi với Đề hôm qua.
*   `is_bet_tong_de`: Tổng 2 chữ số bằng đúng Tổng của Đề hôm qua.
*   `lo_roi_count`: Nâng cấp cột `is_lo_roi` hiện tại thành số đếm. (Ví dụ: Hôm qua con 15 nổ 3 nháy, thì hôm nay giá trị lô rơi của nó là 3 thay vì 1). Sức nặng của Lô rơi nhiều nháy sẽ khác biệt hoàn toàn.

### C. Nhóm Tính Năng SỐ BÙ (Complement Feature) 🔄
**Đánh giá:** Đây là kỹ thuật "Bắt số bù" rất phổ biến.
**Đề xuất Feature (Kiểu 0/1):**
*   `is_so_bu_de`: Bằng 1 nếu Số hiện tại + Đề hôm qua = 100.
*   *Lý do:* Giúp XGBoost phát hiện ra mối tương quan bù trừ của dòng tiền xổ số.

## 3. Lợi Ích Kỳ Vọng (Expected Impact)
*   **Tăng Win Rate:** Khi XGBoost có thêm 9 Features (cột) này, cây quyết định (Decision Tree) sẽ có thêm hàng trăm ngã rẽ thông minh, không còn bị bó hẹp trong biến "Gan".
*   **Tránh bẫy ảo:** Nếu một con Gan dài ngày nhưng lại không phải Bóng hay Bệt, XGBoost có thể quyết định không vào lệnh để né "Lô giam".

## 4. Kế Hoạch Triển Khai (Next Steps)
- Sửa đổi hàm `build_dataset` trong `src/strategy/feature_engineer.py`.
- Tạo các hàm helper tĩnh (`get_bong_duong`, `get_bong_am`, `get_tong`).
- Sau khi thêm Feature, buộc phải chạy lại Tool 2 (`train_all_streams.py`) để các Model học lại bộ não mới này. Lợi nhuận PnL chắc chắn sẽ phá kỷ lục cũ.
