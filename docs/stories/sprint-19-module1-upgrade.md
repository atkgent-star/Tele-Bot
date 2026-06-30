# Kế Hoạch Nâng Cấp Module 1 (Giai Đoạn 1)
*Vạn Lý + Thống Kê $\rightarrow$ 6 Nhánh $\rightarrow$ Portfolio Allocation*

Theo đúng định hướng kiến trúc VLTK, Giai đoạn 1 (Module 1) được định nghĩa là sự kết hợp giữa **Vạn Lý** và **Thống Kê** (Tuyệt đối không dùng số Top 2 hôm trước làm Seed). Module này sẽ rẽ thành 6 nhánh chuyên biệt và cuối cùng hội tụ tại một bộ phân bổ vốn để tối ưu Lợi nhuận/Rủi ro.

## 1. Tái Cấu Trúc Nhánh (The 6 Sub-streams)

Quy hoạch lại 8 file trainer cũ thành đúng 6 nhánh mục tiêu. Mỗi nhánh sẽ là 1 Model XGBoost chuyên biệt.

| Nhánh (Sub-stream) | Nguồn Gốc File Hiện Tại | Cấu Trúc Tương Lai |
| :--- | :--- | :--- |
| **Match 2** | `trainer_l2_intraday.py`, `trainer_vip_ensemble.py` | Gộp và chuẩn hóa thành `trainer_match2.py`. Cung cấp `proba_match2`. |
| **Match 3** | `trainer_center_digit.py` | Cập nhật thành `trainer_match3.py`. Nối Data Match 3. Cung cấp `proba_match3`. |
| **Top 2** | `trainer_de.py` | Chuẩn hóa thành `trainer_top2.py`. Cung cấp `proba_top2`. |
| **Top 3** | `trainer_top3_legacy.py` | Chuẩn hóa thành `trainer_top3.py`. Cung cấp `proba_top3`. |
| **Combo 2** | `trainer_combo_legacy.py` | Chuẩn hóa thành `trainer_combo2.py`. Cung cấp `proba_combo2`. |
| **Combo 3** | `trainer_combo3.py` | Chuẩn hóa thành `trainer_combo3.py`. Cung cấp `proba_combo3`. |

## 2. Xây Dựng Luồng Hội Tụ & Phân Bổ Vốn (Portfolio Allocator)

Tạo file `src/strategy/module1_allocator.py`
- **Đầu vào:** Thu thập 6 xác suất `[proba_match2, proba_match3, proba_top2, proba_top3, proba_combo2, proba_combo3]`.
- **Xử lý:** Tính toán Giá trị Kỳ vọng (Expected Value - EV) cho từng nhánh dựa trên `Payout_Config`. $EV = (Proba \times Payout) - Cost$
- **Hành động:** Sử dụng Fractional Kelly để rót vốn tự động vào các nhánh có EV dương cao nhất trong ngày.
- **Đầu ra:** 1 Lệnh Allocate duy nhất (The Ultimate Ticket) kết hợp tất cả các rổ.

## 3. Đồng Bộ Dữ Liệu (Feature Baseline)

Tinh chỉnh `FeatureEngineer` để xuất ra chung 1 tệp đặc trưng:
- Chứa toàn bộ Data **Thống kê** (Nhịp Match, dormancy, tần suất...).
- Chứa Data **Vạn Lý** thuần túy (Thiên can, Địa chi, Tiết khí, Ngũ hành).
- *Không chứa số Top 2 của ngày hôm trước.*

## 4. Kiểm Định Bằng Random Block Subsampling

Toàn bộ **Module 1 (bao gồm cả 6 nhánh + Allocator)** sẽ được Backtest theo cơ chế bốc khối thời gian ngẫu nhiên (Random Block Subsampling) để chứng minh tính hiệu quả của Luồng Hội Tụ so với Allocate đơn lẻ.
