# Product Brief: Phân Tích Lỗi Tiết Trình WFO (WFO Bug Analysis)

## 1. Tóm Tắt Điều Hành (Executive Summary)
Tiến trình WFO (Walk-Forward Optimization) hiện tại có tỷ lệ đào thải 100% đối với các Gene mới (tất cả các model như `m3_match2`, `m3_top2` đều không thể tạo ra Champion mới để promote). Sau khi phân tích file log (`trainer_error.log`) và nghĩa trang đào thải (`evolution_cemetery.jsonl`), hệ thống đang đối mặt với 2 rào cản chí mạng, bao gồm **Nghẽn cổ chai Thời gian (Time Budget)** và **Lỗ hổng Logic tối ưu hóa (Objective Mismatch)**.

## 2. Định Nghĩa Vấn Đề (Problem Statement)
- WFO bị ép thời gian quá chặt (480 giây / 8 phút) so với khối lượng dữ liệu (366.200 rows).
- Các Agent bị tiêu diệt vì 2 nguyên nhân chính:
  1. `bankrupt_dd`: Dần dần bào mòn vốn (Bleeding) cho đến khi vi phạm Drawdown tự định nghĩa.
  2. `negative_kelly_pnl`: Optuna đi sai hướng, tối ưu ra những mô hình không có lợi nhuận thực tế ở tập dữ liệu OOS (Out-of-sample).

## 3. Phân Tích Logic Bào Mòn Vốn (Bleeding)
Từ dữ liệu của Gene `c265431...` (model `m3_match2`):
- `death_day`: 111
- `max_streak_hit`: 1 (Không bao giờ thua 2 ngày liên tiếp)
- `max_dd_hit`: 33.27% (Lỗ 1/3 tài khoản)
- **Giải mã**: Gene này **KHÔNG BỊ LỖI CÔNG THỨC**, mà bản chất nó là một chiến lược "ăn ít, thua nhiều". Mặc dù nó win liên tục để reset chuỗi thua (`streak` về 0), nhưng khoản tiền thắng không đủ bù đắp khoản tiền thua. Theo thời gian, tài khoản từ đỉnh chóp từ từ rỉ máu (bleeding) cho đến khi sụt giảm quá ngưỡng 31.89% mà Optuna tự quy định, dẫn đến án tử `bankrupt_dd`.

## 4. Lỗi Kiến Trúc (Architectural Bugs)

### 4.1. Mismatch giữa Mục Tiêu Tối Ưu (Fitness) và Outer Gate (net_pnl)
Optuna đang được định hướng tối ưu biến `fitness` (tính toán dựa trên Kelly compounding trừ đi các hình phạt penalty). Tuy nhiên, bộ lọc vòng ngoài (Outer Gate) trong mã nguồn (`positive_trials = [t for t in study.trials if ... t.user_attrs.get("net_pnl", -999) > 0]`) lại yêu cầu `net_pnl > 0` (Raw Flat PnL - Allocate đều tay không quản lý vốn phải lãi).
- **Hệ quả**: Optuna có thể tìm ra một bộ tham số giúp tài khoản sống rất lâu nhờ Kelly (fitness cao), nhưng lại bị Outer Gate chém bỏ oan uổng vì Raw PnL bị âm.

### 4.2. Time Budget (8 Phút) vs Search Space
Khối lượng dữ liệu cực lớn (366k rows cho `m3_match2`) khiến XGBoost train rất chậm. Với 480 giây (8 phút), Optuna chỉ kịp chạy được vài trial (thường là ngẫu nhiên - random search) chứ chưa kịp tới điểm hội tụ (convergence).
- **Hệ quả**: AI giống như bị bắt đi tìm mò kim đáy bể trong 8 phút. Hết giờ, nó báo cáo "Không tìm thấy gene nào xài được" và tự giữ lại model cũ.

## 5. Rủi Ro & Mitigation (Risks & Mitigation)
| Rủi Ro | Mức Độ | Đề Xuất Giải Pháp (Mitigation) |
|---------|---------|------------------------|
| Optuna quá ít thời gian để hội tụ | Cao | Nới lỏng Time Budget lên 30 phút, hoặc giảm kích thước dữ liệu (Downsampling) trong Inner CV. |
| Mâu thuẫn logic PnL (Fitness vs Flat) | Cao | Đồng bộ hóa: Outer Gate nên chấm điểm dựa trên Kelly PnL (`kelly_pnl`) thay vì Raw Flat PnL, để tôn trọng triết lý quản trị vốn. |
| Rỉ máu tài khoản chậm (Bleeding) | Trung Bình | Cài đặt hàm trừng phạt `daily_penalty` dốc hơn cho các ngày không có lệnh, ép thuật toán phải tìm kiếm profit margin cao. |

## 6. Bước Tiếp Theo (Next Steps)
- [ ] Chạy `/implement` để cập nhật `base_stream_trainer.py`, đồng bộ điều kiện Outer Gate thành `kelly_pnl > 0`.
- [ ] Mở rộng `Time Budget` trong tệp cấu hình hoặc biến môi trường `OPTUNA_TIMEOUT_PER_FOLD`.
- [ ] (Tùy chọn) Khởi động tiến trình Train lại ban đêm `/goal` để AI có đủ thời gian lai ghép Gene.
