# Phân Tích Logic Học Máy (ML Process Analysis) - Cloud Genes

## 1. Tóm Tắt Khám Phá (Executive Summary)
Sau khi phân tích dữ liệu từ 1,000 hồ sơ "chết" gần nhất (Cemetery) của các model được huấn luyện trên Cloud, tôi đã xác nhận quá trình thuật toán lõi (Optuna hyperparameter tuning) vẫn hoạt động **chính xác về mặt toán học** (phân phối quét không gian rất đều).
Tuy nhiên, có **2 Bug ẩn về mặt Cấu trúc (Structural Bugs)** gây lãng phí tài nguyên máy tính và cản trở việc lai tạo gene tốt.

## 2. Số liệu Thống Kê (Cemetery Data)
- **Tổng mẫu**: 1,000 genes gần nhất từ các luồng (m2_combo2, m1_top2, m2_match2...).
- **Nguyên nhân tử vong (Cause of Death)**:
  - `bankrupt_dd` (Vỡ Drawdown): 975 genes (97.5%)
  - `bankrupt_streak` (Chuỗi thua): 21 genes (2.1%)
- **Phân phối tham số (Parameter Bounds)**:
  - `max_depth`, `lr`, `thr_pct`: Phân phối rất đều giữa các mốc Min - Max, chứng tỏ Optuna đang làm tốt nhiệm vụ tìm kiếm diện rộng.

## 3. Các Bug được phát hiện (Discovered Bugs)

### Bug 1: Dead Hyperparameter (`daily_penalty`) làm phình to Search Space
- **Triệu chứng**: Optuna được lệnh phải liên tục thay đổi tham số `daily_penalty` từ 1,000 đến 50,000 (Avg = 17,876).
- **Nguyên nhân**: Trong một đợt refactor gần đây (Sprint 47), hàm `_evaluate_gene_on_daily_results` đã thay thế hình phạt theo ngày bằng logic Soft Penalty (trừ thẳng 1,000,000). Nhưng `daily_penalty` **chưa bị xóa khỏi hàm khởi tạo Optuna**.
- **Hậu quả**: Optuna bị lãng phí CPU và bộ nhớ để tối ưu một tham số **không có tác dụng**. Nó làm tăng không gian tìm kiếm (Search Space) lên thêm 1 chiều vô ích, khiến quỹ thời gian eo hẹp (8 phút) ngày một quá tải.

### Bug 2: Biên độ Suicidal Kelly (Kelly Fraction Upper Bound)
- **Triệu chứng**: `kelly_fraction` trong Cemetery đôi lúc chạm mốc 0.2979 (gần 30% tài khoản cho một lệnh).
- **Nguyên nhân**: Một số hàm khai báo gốc (như `get_hyperparams`) đặt `upper_bound` của Kelly lên tới 0.30.
- **Hậu quả**: Với các luồng có tỷ lệ Hit thấp như `match2` hay `combo2`, việc bet 30% vốn là hành động tự sát (Suicidal). Chỉ cần thua 2 ngày là lập tức phá vỡ Drawdown Limit và chết. Điều này giải thích tại sao 97.5% gene bị giết bởi `bankrupt_dd`.

## 4. Rủi Ro & Đề Xuất (Mitigation)
| Rủi Ro | Mức Độ | Đề Xuất Khắc Phục (Action) |
|---------|---------|---------------------------|
| Search Space bị nhiễu do Dead Params | Trung Bình | Xóa bỏ `daily_penalty` khỏi danh sách `trial.suggest_float()` và `space` của Optuna. |
| Gene tự sát quá nhanh vì Kelly lớn | Cao | Kéo trần (Ceiling) của `kelly_fraction` trong mọi hàm `get_hyperparams` xuống tối đa `0.15` (15%). |

## 5. Bước Tiếp Theo
- [ ] Xóa `daily_penalty` khỏi `base_stream_trainer.py` để tiết kiệm sức mạnh tính toán.
- [ ] Chỉnh sửa `get_hyperparams` để cap giá trị của `kelly_fraction` <= 0.15.
