# Kế Hoạch Sprint 3: Trí Tuệ Nhân Tạo & Tối Ưu Hóa (Intelligence)

**Mục tiêu cốt lõi:** Biến hệ thống dự đoán từ "Chạy bằng công thức cố định" thành "Tự động học và tiến hóa". Dùng Machine Learning (Optuna/Hyperopt) kết hợp VectorBT để quét hàng triệu cấu hình, từ đó tìm ra "Chén Thánh" (công thức duy nhất tạo ra PnL Dương). Sau cùng, đóng gói toàn bộ thành một API (FastAPI) chuyên nghiệp.

---

## Các Epic & Tính Năng Trọng Tâm

### 1. Vectorized Backtest Engine (Siêu Tốc Độ)
Hiện tại, `SequenceBacktester` dùng vòng lặp `for` truyền thống. Nó đủ tốt để test 30 ngày, nhưng nếu AI cần chạy **10,000 cấu hình khác nhau** (để mò ra trọng số), chạy bằng `for` sẽ mất nhiều ngày. 
- **Giải pháp:** Chuyển đổi dữ liệu sang dạng Ma trận (Pandas / Numpy) và tích hợp `VectorBT`. Điều này giúp hệ thống mô phỏng 10 năm giao dịch chỉ trong vài giây.

### 2. Tự Động Tối Ưu Hóa (AI Hyper-Tuning)
Sử dụng thư viện AI Tuning (như **Optuna** hoặc **Hyperopt**) để cho máy tính tự đấu nghiệm:
- **Biến số máy tự tìm:** 
  - `history_days`: Xem xét 30 ngày, 60 ngày hay 90 ngày quá khứ là tốt nhất?
  - `gan_threshold`: Nên coi số gan là 15 ngày hay 25 ngày?
  - `WEIGHT_STAT` vs `WEIGHT_ASTRO`: Tỷ lệ 60/40, 70/30, hay 50/50?
  - `Boost_Scores`: Nên cộng +20 hay +30 cho Hành Vượng?
- **Mục tiêu của Máy (Objective Function):** Tối đa hóa **PnL (Tổng Lợi Nhuận)**, không phải Win Rate.

### 3. Cổng Giao Tiếp (FastAPI Gateway)
Xây dựng một Backend chuẩn mực công nghiệp để các ứng dụng khác (Web, App, Telegram Bot) có thể gọi lấy số:
- **Endpoint 1:** `/api/v1/predict` (Trả về 5 con số Match, Top 2 VIP hôm nay kèm lý do).
- **Endpoint 2:** `/api/v1/backtest` (Chạy report PnL).
- **Bảo mật:** Rate Limit, xác thực Token chặn Request rác.

---

## Trình tự thực thi (Roadmap)

- **[Bước 1] Task 3.2 - Chuyển đổi VectorBT:** Đập đi xây lại Backtester sang Pandas Vector. (Bắt buộc phải làm trước để ML chạy được).
- **[Bước 2] Task 3.1 - Lắp não Optuna (ML Optimizer):** Khai báo các không gian tìm kiếm (Search Space) và treo máy cho AI tự Training trên 362 ngày data. Trích xuất ra file `best_weights.json`.
- **[Bước 3] Task 3.3 & 3.4 - FastAPI & Security:** Bọc toàn bộ các Module (Statistical, AstroSynthesis, Runner) vào trong một server API.
- **[Bước 4] UAT & Deploy:** Đảm bảo hệ thống bật lên được bằng uvicorn.

---

## Tiêu chí Nghiệm Thu (Definition of Done)
1. Có kịch bản chạy Optimizer và tìm ra được ít nhất một bộ tham số (Weights) mang lại **PnL > 0** trên tập dữ liệu 362 ngày.
2. Endpoint `/api/v1/predict` phản hồi dưới **500ms** (Bỏ qua độ trễ từ Vanly nếu gọi API).
3. Kiến trúc đạt chuẩn sẵn sàng cắm vào UI (Web/Telegram).
