# Báo Cáo Phân Tích: Điều Tra Target Leakage Trên Top2 Champions

## 1. Vấn Top (Problem Statement)
Hai chuyên gia (Champions) nhánh `top2` đang cho ra những chỉ số PnL và Win Rate "không tưởng" trên Leaderboard (sau khi chạy MLOps V2 Top 10):
- `MB_m3_top2_win_19616.json`: PnL +319.450.000đ, Win Rate 22.0%
- `MB_m1_top2_win_19674.json`: PnL +364.440.000đ, Win Rate 21.9%

Với trò chơi có Payout 70:1 (Top 2), tỷ lệ thắng tự nhiên chỉ là ~1%. Việc Model AI đạt tỷ lệ thắng 22% (vào lệnh 5 ngày Hit 1 ngày) liên tục trong suốt 5 năm là **bất khả thi về mặt toán học**, báo hiệu dấu hiệu của Ảo giác thống kê (Statistical Illusion) hoặc Rò rỉ dữ liệu (Target Leakage / Look-ahead bias).

Thêm vào đó, báo cáo hiện tại không lưu lịch sử "số nào được allocate" khiến việc truy vết trực quan gặp khó khăn.

## 2. Kết Quả Điều Tra Nguyên Nhân (Root Cause Analysis)

Sau khi phân tích luồng dữ liệu giữa `base_stream_trainer.py` (Nơi tạo ra Model) và `report_mlops_v2_top10.py` (Nơi đánh giá Model), Hội đồng phát hiện ra **Lỗ Hổng Khổng Lồ về Walk-Forward Evaluation**:

### 2.1. Cách Models Được Huấn Luyện (`base_stream_trainer.py`)
- Dữ liệu 5 năm được băm nhỏ.
- Mỗi Model (Chuyên gia) được cấp phát **ngẫu nhiên 85% số ngày trong 5 năm** để làm tập Huấn luyện (Train/Val).
- => Hệ quả: Model đã "nhìn thấy" trước kết quả market của hầu hết các ngày trong tương lai.

### 2.2. Cách Models Được Đánh Giá (`report_mlops_v2_top10.py`)
- Script đọc Model đã lưu từ `models_champion/*.json`.
- Script giả lập Walk-Forward bằng cách chia 5 năm ra làm các khối (Block) 90 ngày.
- Tuy nhiên, script KHÔNG train lại model cho mỗi khối 90 ngày, mà **dùng nguyên Model đã train ở bước trên** để đưa ra dự báo.
- => HẬU QUẢ: Khi dự báo khối 90 ngày của năm 2024, Model đã mang sẵn trong não đáp án của năm 2024 (vì nó được học 85% data của 5 năm lúc train). **Đây là Target Leakage toàn phần.**

### 2.3. Thiếu History Traceability
Code hiện tại loại bỏ hoàn toàn cột `number` trước khi đưa vào Inference để tạo Báo cáo:
`drop_cols = ["date", "number", "year", "region"]`
Do đó, nó chỉ trả về PnL tổng mà không lưu lại con số cụ thể nào đã được chốt, làm mất khả năng đối soát (Audit).

## 3. Kết Luận
1. **Dữ liệu PnL 300+ triệu của 2 models trên là ẢO GIÁC (Fake/Leaked)**. Dữ liệu này không có giá trị thực chiến.
2. Vốn bỏ ra và PnL được tính bằng cách lấy tổng số lệnh x 10,000đ (allocation), tính toán thì đúng logic, nhưng kết quả Win/Lose là sai do AI đã biết trước tương lai.

## 4. Hành Động Top Xuất (Next Steps)
- **Tạm ngưng tin tưởng PnL của Holdout 5-Năm** từ `report_mlops_v2_top10.py` cho đến khi cơ chế Walk-Forward được sửa lại.
- **Giải pháp 1 (Nhanh):** Nếu muốn test mù (OOS) đúng nghĩa, tập Holdout Test không được phép nằm trong 5 năm đã chia cho Training. Phải đẩy tập Training lui về quá khứ (ví dụ 2015-2023) và chỉ dùng 2024-2025 làm Holdout test.
- **Giải pháp 2 (Triệt để):** Viết lại `report_mlops_v2_top10.py` để nó tự động Retrain Model ở đầu mỗi khối 90 ngày thay vì đọc Model JSON tĩnh.
- **Bổ sung Traceability:** Trích xuất mảng các số (numbers) được chọn trong từng phiên giao dịch và lưu kèm vào JSON report để User đối soát.
