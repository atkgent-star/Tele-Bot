# 🔬 BÁO CÁO PHÂN TÍCH CHUYÊN SÂU: TẠI SAO CHAMPION M1 ĐƯỢC TRAIN/HOLDOUT TRÊN 10 NĂM NHƯNG THỰC CHIẾN GẦN ĐÂY LẠI SUY THOÁI?

> **Tài liệu tham chiếu:** 
> - `models_champion/MB_m1_match2_win_337_0392_m1_match2_threshold.json`
> - `models_champion/MB_m1_combo2_win_0_0012_m1_combo2_threshold.json`
> - `docs/analysis/features/deep-cloud-train-forensic-audit.md`
> - `docs/analysis/features/random-block-10y-training-review.md`
> - `docs/stories/sprint48-random-block-cpcv-plan.md`

---

## 🎯 1. BẢN CHẤT KIẾN TRÚC: HỆ THỐNG ĐÃ HUẤN LUYỆN VÀ HOLDOUT 10 NĂM NHƯ THẾ NÀO?

Hệ thống **Dinh So** được xây dựng trên nền tảng dữ liệu **10 năm lịch sử (từ 01/06/2016 đến nay, gồm hơn 3,743 kỳ mở thưởng)**. Quy trình tuyển chọn Champion bao gồm:
1. **Dữ liệu đầu vào 10 năm:** Bao phủ toàn bộ các chu kỳ biến động lớn (giai đoạn trước dịch, dịch bệnh Covid-19, phục hồi và thời kỳ hiện đại 2024-2026).
2. **Kiểm định Walk-Forward & CPCV:** 
   - Chia 10 năm thành các Folds/Blocks độc lập để chống rò rỉ dữ liệu (Lookahead Leakage).
   - Mô hình chỉ được cấp chứng chỉ WFO/CPCV khi vượt qua bài sát hạch Out-of-Sample (OOS) và Holdout với PnL dương và DSR (Deflated Sharpe Ratio) đạt chuẩn.

---

## 🏆 2. TẠI SAO CÁC MÔ HÌNH M1 NÀY ĐƯỢC PHONG LÀM CHAMPION?

### Đối với `MB_m1_match2_win_337_0392_m1_match2`:
1. **Thành tích vượt trội trong đợt tuyển chọn (08/09/2026):**
   - Vượt qua vòng thẩm định với chỉ số Out-of-Sample PnL đạt đỉnh trong toàn bộ dàn ứng viên của Shard.
   - Trong đợt sóng tháng 8/2026, mô hình đạt tỷ lệ thắng ngày lên tới **71.0%** (22/31 ngày thắng).
   - Trong bài kiểm toán Sandbox Holdout (`_audit.json`), mô hình đạt **PnL +17,850,000 đ** với Win Rate bình quân **38.67%** trên 450 lượt Allocate mô phỏng.
   - Chỉ số DSR và Two-Tier Gate thời điểm đó đều đạt chuẩn `PASS`, đưa mô hình lên vị trí **Top 1 Champion** của luồng Combo 2 số Miền Bắc.

### Đối với `MB_m1_combo2_win_0_0012_m1_combo2`:
1. **Thành tích Out-of-Sample:**
   - Là một trong số rất ít Gene duy trì được Net PnL dương trong bài kiểm tra Walk-Forward OOS 738 lệnh.
   - Bài kiểm toán Sandbox Holdout ghi nhận **PnL +3,150,000 đ** với Win Rate 17.24% (vượt trội so với xác suất ngẫu nhiên của Combo 2 là 7.09%).

---

## 📉 3. TẠI SAO KHI VẬN HÀNH THỰC CHIẾN (GẦN ĐÂY) HIỆU SUẤT LẠI SUY GIẢM?

Qua kiểm toán kỹ thuật, có **4 nguyên nhân khoa học** dẫn đến sự phân kỳ (Reality Gap) giữa kết quả Holdout và thực chiến 30 ngày qua:

### 📌 Nguyên nhân 1: Hiện tượng dịch chuyển phân phối chu kỳ (Regime Shift sau đỉnh sóng)
* **Quy luật thị trường:** Dữ liệu số học không có phân phối dừng (Non-stationary). Sau một chu kỳ bùng nổ bất thường vào tháng 8/2026 (Win Rate 71%), thị trường tự nhiên bước vào pha điều chỉnh và hạn hán (Dry Drawdown Phase) vào tháng 9 và tháng 10.
* **Hậu quả:** Champion M1 được tối ưu hóa trọng số tốt nhất cho các tín hiệu của đợt sóng hưng thịnh. Khi bước sang pha thị trường khác biệt, các đặc trưng quen thuộc bị lệch pha, khiến tỷ lệ Hit sụt giảm về mức 17.57%.

### 📌 Nguyên nhân 2: Bản chất của Module M1 là "Thống Kê Thuần Túy" (Tĩnh, thiếu Autoregressive)
* **Cơ chế M1:** Module 1 chỉ dựa trên các đặc trưng thống kê: tần suất (frequency), chu kỳ gan (gap), độ lệch chuẩn.
* **Điểm yếu:** Khác với **Module M2** (Personalized Tử Vi/VLTK), **Module M3** (Autoregressive tự học phản hồi từ tín hiệu ngày D-1) và **Module M4** (Meta-Learner), Module M1 **không có khả năng tự sửa sai theo ngày**. Khi một con số bị giam gan hoặc phân phối đảo chiều, M1 vẫn tiếp tục chọn lại con số đó theo quán tính thống kê cũ (hiện tượng lặp số 99, 75 trong tháng 10).

### 📌 Nguyên nhân 3: Sự khác biệt giữa cơ chế Allocate Holdout và Allocate Live
* **Trong Holdout Lab:** Mô hình được đánh giá trên Allocate đơn lẻ hoặc phân bổ tỷ lệ động (Kelly sizing tối ưu).
* **Trong Live Trade:** Tín hiệu phát sinh cố định 3 số/ngày. Với cơ cấu trả thưởng Miền Bắc, khi Allocate 3 số/ngày mà không Hit nháy kép, tỷ lệ Lỗ/Lãi lên tới **6.27 : 1** (thua mất 345k, thắng ăn 55k). Điều này đòi hỏi Win Rate thực chiến phải duy trì trên 86% mới bảo toàn được vốn — một ngưỡng quá khắc nghiệt khi thị trường rơi vào nhịp hạn hán.

### 📌 Nguyên nhân 4: Giới hạn của bộ chia WFO Sequential cũ (Thời điểm phong Champion 08/09)
* Champion hiện tại được phong vào ngày **08/09/2026**, thời điểm hệ thống đang sử dụng Sequential Expanding WFO. Cơ chế này giúp model học rất sâu các nhịp gần nhất nhưng chưa trải qua toàn bộ 122 blocks ngẫu nhiên của chuẩn CPCV Sprint 48.

---

## 🛡️ 4. GIẢI PHÁP & ĐỊNH HƯỚNG CỨU CÁNH CHO HỆ THỐNG

1. **Không để M1 tác chiến đơn độc:**
   - Bản chất của M1 là cung cấp tín hiệu thống kê nền móng (Base Statistical Feature), không sinh ra để gánh toàn bộ danh mục thực chiến.
2. **Kích hoạt A_Allocator 2.0 (Portfolio Orchestrator):**
   - Đưa M1 về làm 1 thành phần trong danh mục đa tầng (kết hợp với M2, M3, M4 và PA Sniper) để các module có tính năng tự hồi quy (M3) và nắn chỉnh xác suất (B2 Calibrator) cân bằng lại drawdown.
3. **Thực thi Retrain 10-Year CPCV (Random Block 122 Blocks):**
   - Chạy đợt Retrain mới với chuẩn Sprint 48/53 trên Cloud GPU Hub để tìm kiếm Champion thế hệ mới có Alpha bất biến qua toàn bộ 10 năm mà không bị phụ thuộc vào bất kỳ đợt sóng ngắn hạn nào.

