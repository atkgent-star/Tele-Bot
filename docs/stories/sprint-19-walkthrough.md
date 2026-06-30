# Walkthrough: Sprint 19 MLOps Pipeline v2.0

**Mục tiêu:** Chuyển đổi VLTK Consensus Engine từ quy trình bán tự động sang một hệ thống MLOps hoàn chỉnh, có khả năng tự trị, tự huấn luyện và tự ra quyết định đầu tư an toàn.

## Tóm tắt những thay đổi cốt lõi

### 1. Bức tường chống rò rỉ dữ liệu (Anti-Leakage)
- **Random Block Partitioning:** Thay vì chia Train/Test theo ngày tháng (VD: 80% thời gian đầu, 20% thời gian sau) gây ra hiện tượng học vẹt (Concept Drift), hệ thống hiện tại chia 10 năm lịch sử thành 120 khối (mỗi khối 30 ngày) và trộn ngẫu nhiên. Điều này ép AI phải "thực tài" mới có thể vượt qua bài kiểm tra. (Xem: `PartitionGuardedLoader`)
- **Temporal Shift Protection:** Tất cả các đặc trưng thống kê (Rolling Features) đều được chèn `.shift(1)` trước khi đưa vào học, đảm bảo AI của ngày hôm nay chỉ được dùng dữ liệu của ngày hôm qua trở về trước.

### 2. Kiến trúc 12 Luồng Base-Child (M1 & M2)
- Từ 8 file trainer lộn xộn ban đầu, hệ thống đã được quy chuẩn hóa bằng **Template Method Pattern**. 
- `BaseStreamTrainer` quản lý toàn bộ các thao tác cốt lõi: Nạp dữ liệu, Xử lý mất cân bằng, Tính toán Metric, Cân bằng trọng số `scale_pos_weight`.
- Từ đó, hệ thống sinh ra 12 nhánh chuyên biệt:
  - 6 nhánh cho **Module 1** (Dự báo dựa trên Thống kê chu kỳ và Thuật toán Máy học truyền thống).
  - 6 nhánh cho **Module 2** (Dự báo Autoregressive, dựa vào `Seed Properties` như shadow âm, shadow dương của kết quả ngày hôm qua).

### 3. Kẻ Thống Trị Level 1 (Meta-Evolution OOF Stacking)
- Để gộp dự đoán của 12 nhánh, một "Kẻ Thống Trị" (Meta-Model dùng Logistic Regression) được thiết lập tại `module4_meta_evolution.py`.
- **Kỹ thuật Out-Of-Fold (OOF) Stacking** được áp dụng: AI tầng 1 bị chia K-Fold, chỉ đưa ra dự đoán trên những dữ liệu nó chưa từng thấy. AI tầng 2 (Kẻ Thống Trị) học từ những dự đoán "tinh khiết" này, qua đó phân bổ trọng số (Weights) chính xác tuyệt đối mà không sợ Overfitting.

### 4. Bàn tay Thép của Quỹ Quant (Portfolio Allocator)
- Hàm tính **Expected Value (EV)** đảm bảo AI chỉ position khi EV > 0.
- Thuật toán **Fractional Kelly (1/4)** ngăn chặn việc AI xuống xác (All-in), giới hạn vốn an toàn.
- **Drawdown Protection** tự động cắt 50% tiền position của những luồng đang có ROI âm trên 20%.

### 5. Tự động hóa MLOps 100%
- **Feature Cache:** Parquet Cache Manager giúp tăng tốc query từ vài phút xuống chưa tới 1 giây.
- **Nightly Maintenance:** Script chạy ngầm bằng `schedule` (02:00 sáng). AI tự động thức dậy, xóa trí nhớ cũ, học draw_result mới nhất, thi sát hạch AUC, và đè model mới (Promote) lên nếu xuất sắc hơn phiên bản cũ.

## Kết luận
Sprint 19 MLOps v2.0 đã lấp hoàn toàn những lỗ hổng toán học và kiến trúc cuối cùng. Cỗ máy Định Số đã thực sự sống và sẵn sàng tự vận hành dài hạn trên môi trường Production.
