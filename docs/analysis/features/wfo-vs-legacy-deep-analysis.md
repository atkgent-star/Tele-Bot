# Phân Tích Chuyên Sâu: WFO Pipeline vs Legacy Model vs PRD V5

## 1. Tóm Tắt Khám Phá Cốt Lõi (Executive Summary)

Sau khi đối chiếu sâu giữa **Mô hình Cũ (Legacy `AutoTrainerL2`)**, **Mô hình WFO Hiện Tại (`base_stream_trainer.py`)**, và **Yêu Cầu PRD V5 (Agentic Trading Core)**, chúng tôi đã phát hiện ra lý do chính xác khiến WFO gặp phải những rủi ro tử vong (Drawdown Bankrupt) mà mô hình trước đó không hề gặp phải:

> 🔴 **Sự cố mất Cơ chế Phòng thủ "Đứng Ngoài Thị Trường" (Pass / No-Bet Rule)**

---

## 2. Bảng So Sánh Chi Tiết (Legacy vs WFO vs PRD)

| Tiêu chí | Mô Hình Cũ (`AutoTrainerL2`) | Mô Hình WFO Hiện Tại (`base_stream_trainer.py`) | PRD V5 Yêu Cầu (Agentic Core) |
|---|---|---|---|
| **Cơ chế Ngưỡng Allocate** | **Absolute Probability Threshold ($P_{min}$)** (Ví dụ: Ngưỡng cố định 35% - 40%) | **Relative Percentile Cutoff (`thr_pct`)** (Ví dụ: Chọn top 20% hoặc top 50% cao nhất) | **Confidence-Based Risk Gate** (Chỉ bet khi $P > P_{min}$ hoặc qua Brier Calibration) |
| **Hành vi khi Thị Trường Nhiễu (Low Confidence)** | **TỰ ĐỘNG ĐỨNG NGOÀI (PASS / 0 BETS)**: Nếu tất cả xác suất ngày đó < $P_{min}$, agent Allocate 0 lệnh. | **ÉP BẮT BUỘC PHẢI Allocate**: Ngưỡng phần trăm Percentile ép agent chọn top N bất chấp xác suất cao nhất chỉ là 0.05 (5%). | **CHO PHÉP BENCH / PASS**: Agent phải có quyền không ra quân khi độ tin cậy thấp. |
| **Tần suất Allocate** | Allocate linh hoạt (Chỉ Allocate những ngày có quẻ/tín hiệu đẹp). | Allocate liên tục mỗi ngày (Chảy máu vốn liên tục). | Allocate tối ưu hóa theo Kelly & Brier Score. |
| **Inference Thực Tế (`model_inference.py`)** | Đọc `threshold` tuyệt đối từ file config để lọc. | Bỏ qua `thr_pct`, ép lấy `top_k` (Cố định 2-10 số/ngày). | Tích hợp CIO Agent & Risk Gate kiểm soát Allocate. |

---

## 3. Phân Tích Nguyên Nhân Kỹ Thuật (Root Cause Analysis)

### 3.1. Sai lầm khi chuyển sang Percentile (`thr_pct`)
- Trong mô hình cũ `AutoTrainerL2`, Optuna tối ưu tham số `threshold = trial.suggest_float('threshold', 0.28, 0.45)`. Đây là **Xác suất Tuyệt đối**. Nếu ngày hôm đó quẻ xấu, xác suất cao nhất chỉ đạt 0.25, mô hình sẽ không xuống tiền -> Bảo toàn vốn.
- Trong WFO, code chuyển sang dùng `thr_pct = percentile(preds, 85)`. Đây là **Thứ hạng Tương đối**. Kể cả khi xác suất cả ngày hôm đó cực kỳ tệ (thấp nhất 0.01, cao nhất 0.04), lệnh `percentile` vẫn bắt buộc lọc ra 15% số tốt nhất của ngày đó để xuống tiền -> Agent bị đẩy vào thế **"Tự sát cưỡng bức"**.

### 3.2. Đứt gãy ở Live Inference
- File `model_inference.py` đang dùng hàm `sort_values().head(top_k)`. Việc này biến agent thành một kẻ nghiện Allocate: Ngày nào cũng phải Allocate đúng `top_k` số bất chấp mô hình có tự tin hay không.

---

## 4. Giải Pháp Kiến Trúc Mới (Proposed Architecture)

Để trả lại bản năng "Biết sợ và Biết dừng" cho Agent theo đúng PRD V5:

1. **Khôi phục Absolute Confidence Threshold ($P_{abs}$)**:
   - Thay vì dùng `thr_pct` thuần túy, kết hợp thêm điều kiện:
     $$\text{Is\_Bet} = (\text{Pred\_Prob} \ge P_{abs}) \quad \text{AND} \quad (\text{Pred\_Prob} \ge \text{Percentile}(preds, thr\_pct))$$
   - Nếu $P_{max} < P_{abs}$, agent sẽ trả về `0 bets` cho ngày hôm đó.

2. **Lưu $P_{abs}$ vào Metadata Champion**:
   - Khi export file `_threshold.json`, lưu cả `threshold_pct` lẫn `min_confidence_prob` (ngưỡng xác suất tối thiểu để xuống tiền).

3. **Cập nhật Live Inference Engine (`model_inference.py`)**:
   - Thêm bộ lọc Confidence Gate: Nếu `score < min_confidence_prob`, loại bỏ số đó khỏi danh sách Allocate ngày hôm đó.

---

## 5. Bước Tiếp Theo (Action Items)
- [ ] Cập nhật `base_stream_trainer.py` để hỗ trợ Absolute Confidence Cutoff.
- [ ] Cập nhật `model_inference.py` đọc `min_confidence_prob` để dừng Allocate khi agent không tự tin.
