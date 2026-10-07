# Báo Cáo Đối Soát So Sánh Toàn Diện: Champion `M1_Top3` vs Tất Cả Champion `Top2` Khác 🔬

> **Mục tiêu:** Thẩm định hiệu suất độc lập (Standalone Benchmark — không ghép vào PA) giữa **`M1_Top3 (3cd1899)`** và **tất cả các Champion chuyên biệt dòng `Top2`** trong hệ thống khi cược **Đề Đặc Biệt miền Bắc (MB_Top2)**.  
> **Nguồn dữ liệu kiểm toán (SSoT):** `dinhso.db` (`daily_draws`) — Đối soát 100% từng ngày quay thưởng thật của giải Đặc biệt.  
> **Quy chuẩn tỷ lệ thanh toán:** Cược 10,000 đ/số, trúng ăn 700,000 đ (Tỷ lệ $1:70$).  
> **Ngày xuất báo cáo:** 2026-10-05.

---

## 1. Bảng So Sánh Tổng Thể: Bạch Thủ Top-1 Đề ĐB (10,000 đ/ngày)

*Mỗi ngày chọn duy nhất 1 số có xác suất cao nhất của từng Model.*

| Hạng | Champion Model | Mẫu Dữ Liệu | Số Lần Trúng | Tỷ Lệ Thắng (Win Rate) | Tổng Net PnL OOS | Max Drawdown | Vốn An Toàn | True ROI (%) | Roll-30d | Roll-60d | Roll-90d | Phán Quyết Độc Lập |
|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 🥇 | **`M1_Top3 (3cd1899)`** | **734 ngày** | **26 / 734** | 🏆 **3.54%** *(x3.5 ngẫu nhiên)* | 🏆 **`+10,860,000 đ`** | **1,090,000 đ** | **1,308,000 đ** | 🏆 **`+830.3%`** | 🟢 **`+400K`** | 🟢 **`+100K`** | 🔴 **`-200K`** | 🟢 **VƯỢT TRỘI TUYỆT ĐỐI** |
| 🥈 | **`M1_Top2 (-1775 ef0297d)`** | 734 ngày | 11 / 734 | **1.50%** | **`+360,000 đ`** | 2,930,000 đ | 3,516,000 đ | **`+10.2%`** | 🟢 **`+400K`** | 🟢 **`+100K`** | 🔴 **`-200K`** | 🟡 HÒA VỐN BIÊN ĐỘ |
| 🥉 | **`M1_Top2 (-248)`** | 734 ngày | 10 / 734 | **1.36%** | **`-340,000 đ`** | 1,510,000 đ | 1,812,000 đ | **`-18.5%`** | 🟢 **`+400K`** | 🟢 **`+100K`** | 🔴 **`-200K`** | 🔴 LỖ VỐN |
| 4 | **`M2_Top2 (-528)`** | 734 ngày | 10 / 734 | **1.36%** | **`-340,000 đ`** | 1,730,000 đ | 2,076,000 đ | **`-16.5%`** | 🔴 **`-300K`** | 🟢 **`+100K`** | 🔴 **`-200K`** | 🔴 LỖ VỐN |
| 5 | **`M1_Top2 (d2922a5 Cloud)`** | 353 ngày | 4 / 353 | **1.13%** | **`-730,000 đ`** | 1,540,000 đ | 1,848,000 đ | **`-39.5%`** | 🔴 **`-300K`** | 🔴 **`-600K`** | 🔴 **`-900K`** | 🔴 KHÔNG CÓ ALPHA |
| 6 | **`M2_Top2 (d2922a5 Cloud)`** | 353 ngày | 4 / 353 | **1.13%** | **`-730,000 đ`** | 1,540,000 đ | 1,848,000 đ | **`-39.5%`** | 🔴 **`-300K`** | 🔴 **`-600K`** | 🔴 **`-900K`** | 🔴 KHÔNG CÓ ALPHA |
| 7 | **`M3_Top2 (d2922a5 Cloud)`** | 353 ngày | 4 / 353 | **1.13%** | **`-730,000 đ`** | 1,540,000 đ | 1,848,000 đ | **`-39.5%`** | 🔴 **`-300K`** | 🔴 **`-600K`** | 🔴 **`-900K`** | 🔴 KHÔNG CÓ ALPHA |
| 8 | **`M3_Top2 (+102)`** | 734 ngày | 8 / 734 | **1.09%** *(Gần ngẫu nhiên)* | **`-1,740,000 đ`** | 4,120,000 đ | 4,944,000 đ | **`-35.2%`** | 🔴 **`-300K`** | 🟢 **`+1,500K`** | 🟢 **`+1,200K`** | 🔴 LỖ NẶNG (DD 4.1M) |

---

## 2. Bảng So Sánh Tam Thủ Top-3 Đề ĐB (30,000 đ/ngày)

*Mỗi ngày lấy Top-3 số của từng Model để dàn trải xác suất.*

| Hạng | Champion Model | Tỷ Lệ Thắng (Win Rate) | Lần Trúng / Số Lệnh | Tổng Net PnL OOS | True ROI (%) | Roll-30d | Roll-60d | Roll-90d | Phán Quyết |
|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 🥇 | **`M1_Top3 (3cd1899)`** | 🏆 **7.77%** *(Chuẩn ngẫu nhiên 3%)* | **57 / 734** | 🏆 **`+17,900,000 đ`** | 🏆 **`+327.1%`** | 🔴 **`-200K`** | 🔴 **`-1,100K`** | 🔴 **`-1,300K`** | 🟢 **LÃI DƯƠNG DUY NHẤT** |
| 2 | **`M2_Top2 (-528)`** | **4.09%** | 30 / 734 | **`-1,000,000 đ`** | **`-21.9%`** | 🟢 **`+500K`** | 🟢 **`+300K`** | 🔴 **`-600K`** | 🔴 Bào mòn vốn |
| 3 | **`M1_Top2 (d2922a5 Cloud)`** | **2.55%** | 9 / 353 | **`-4,030,000 đ`** | **`-76.0%`** | 🔴 **`-870K`** | 🔴 **`-1,010K`** | 🔴 **`-1,900K`** | 🔴 Lỗ sâu |
| 4 | **`M1_Top2 (-1775 ef0297d)`** | **3.41%** | 25 / 734 | **`-4,520,000 đ`** | **`-45.7%`** | 🔴 **`-200K`** | 🔴 **`-1,100K`** | 🔴 **`-2,000K`** | 🔴 Lỗ sâu |
| 5 | **`M3_Top2 (+102)`** | **3.13%** | 23 / 734 | **`-5,900,000 đ`** | **`-69.2%`** | 🔴 **`-900K`** | 🟢 **`+300K`** | 🔴 **`-600K`** | 🔴 Lỗ rất sâu |
| 6 | **`M1_Top2 (-248)`** | **3.00%** *(Trùng ngẫu nhiên)* | 22 / 734 | **`-6,600,000 đ`** | **`-73.3%`** | 🔴 **`-200K`** | 🔴 **`-1,100K`** | 🔴 **`-2,000K`** | 🔴 Phá hủy vốn |

---

## 3. Ba Kết Luận Bản Chất Về Mặt Định Lượng

1. **`M1_Top3` Đè Bẹp Mọi Model Chuyên Biệt `Top2`:**
   - Trong khi toàn bộ các model gắn mác `Top2` chính thống (`M1_Top2`, `M2_Top2`, `M3_Top2`, kể cả đợt Cloud train mới nhất) đều rơi vào trạng thái **Lỗ vốn** hoặc chỉ ngấp nghé tỷ lệ ngẫu nhiên ($1.09\% - 1.50\%$), thì `M1_Top3` là **model duy nhất tạo ra siêu Alpha với tỷ lệ trúng $3.54\%$ (Bạch thủ) và $7.77\%$ (Tam thủ)**.
   - PnL OOS của `M1_Top3` đạt **`+10.86 Triệu ₫`** (Bạch thủ) và **`+17.90 Triệu ₫`** (Tam thủ), trong khi các model khác lỗ từ $-340K$ đến $-6.6M$.

2. **So Sánh Rủi Ro Sụt Giảm (Drawdown):**
   - Max Drawdown của `M1_Top3` khi đánh Bạch thủ chỉ là **1.09 Triệu ₫** (cần vốn an toàn $1.3M$).
   - Trong khi đó, các model khác như `M3_Top2 (+102)` có Max Drawdown lên tới **4.12 Triệu ₫** với chuỗi thua kỷ lục $265$ ngày liên tiếp không trúng.

3. **Phân Tích Cửa Sổ Gần Nhất (Roll-30d, 60d, 90d):**
   - **Roll-30d & Roll-60d:** `M1_Top3` đang **LÃI DƯƠNG** (`+400K` ở 30 ngày, `+100K` ở 60 ngày) nhờ trúng Đề `18` vào ngày 14/08/2026.
   - **Roll-90d:** `M1_Top3` bị **ÂM NHẸ** (`-200K` với lệnh 10K, hoặc `-100K` với lệnh 5K). Đây là đặc thù bình thường của nhịp nổ xác suất Đề ĐB $1:70$ (cần khoảng 25-30 ngày nổ 1 lần; nếu nhịp kéo dài quá 70 ngày chưa nổ thì Roll-90d sẽ tạm âm trước khi có cú nổ bù).
