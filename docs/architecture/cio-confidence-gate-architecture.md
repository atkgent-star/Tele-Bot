# KIẾN TRÚC HỆ THỐNG: BỘ LỌC TỰ TIN CIO & CƠ CHẾ NẮN CHỈNH P_ABS (CIO CONFIDENCE GATE ARCHITECTURE)

> **Metadata**:
> - **Mã kiến trúc**: `ARCH-CIO-001`
> - **Mục tiêu cốt lõi**: Thiết kế chi tiết kiến trúc tầng phòng thủ xác suất (Confidence Gate), giải quyết bài toán chống Allocate mù quán (Blind Betting), nắn chỉnh xác suất hòa vốn thực tế ($P_{abs}$) dựa trên kiểm định ngoài mẫu (Out-Of-Sample Audit) và chuỗi cứu hộ 4 tầng (Fallback Chain) bảo vệ tài khoản giao dịch.
> - **Phiên bản**: 2.0 (Cập nhật sau Sprint 56 & Hotfix CIO Recalibration)
> - **Áp dụng cho**: Toàn bộ các phân hệ Machine Learning (M1, M2, M3, Combo 2, A_Allocator).
> - **Tài liệu liên quan**:
>   - [`docs/sop/sop-post-promote-cio-update.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-post-promote-cio-update.md)
>   - [`docs/architecture/system-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture.md)
>   - [`src/strategy/cio_confidence_advisor.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/cio_confidence_advisor.py)
>   - [`src/pipeline/model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py)

---

## 1. TỔNG QUAN VẤN ĐỀ & BÀI HỌC THỰC CHIẾN

### 1.1. Cạm Bẫy Ngưỡng Tĩnh (Static Threshold Trap)
Trong các hệ thống học máy dự báo nhị phân, xác suất cực đại hàng ngày $P_{max} = \max_{k} P(y_k = 1)$ có phân phối phụ thuộc mạnh mẽ vào:
- **Base Rate** tự nhiên của bài toán (ví dụ: Match 2 có Base Rate $\approx 27\%$, Combo 2 có Base Rate $\approx 7\%$).
- **Số lượng cây (n_estimators)** và **độ sâu (max_depth)** của mô hình XGBoost.
- **Hệ số co cụm xác suất (Probability Calibration)** sau Platt Scaling hoặc Isotonic Regression.

Nếu cấu hình một ngưỡng tĩnh cố định (như $P_{abs} = 0.5795$), khi mô hình thực chiến chỉ dự báo xác suất dao động trong khoảng $0.505 - 0.530$, toàn bộ tín hiệu sẽ bị bộ lọc chuyển thành `NO_TRADE` (PASS oan), gây tê liệt hệ sinh thái giao dịch.

### 1.2. Triết Lý Thiết Kế Bộ Lọc CIO
Ngưỡng tự tin $P_{abs}$ không phải là con số chủ quan của con người. $P_{abs}$ là **ngưỡng xác suất tối thiểu mà tại đó tỷ lệ thắng thực tế trên tập kiểm nghiệm OOS đạt hoặc vượt điểm hòa vốn kỳ vọng (Breakeven Win Rate)**:

$$\mathbb{E}[\text{PnL} \mid P_{model} \ge P_{abs}] \ge 0$$

---

## 2. KIẾN TRÚC LUỒNG DỮ LIỆU & BỘ NẮN CHỈNH CIO

```mermaid
sequenceDiagram
    autonumber
    participant Audit as OOS Audit Store (*_oos_audit.jsonl)
    participant Advisor as CIOConfidenceAdvisor
    participant Cache as Central Cache (cache/cio_confidence_thresholds.json)
    participant Infer as ModelInference (resolve_p_abs)
    participant Engine as Trading Signal Engine

    Note over Audit, Advisor: Chặng 4: Tự động kích hoạt sau khi Promote
    Advisor->>Audit: Đọc toàn bộ hồ sơ giao dịch kiểm định ngoài mẫu
    Advisor->>Advisor: Tính Breakeven Win Rate theo Payout Table
    Advisor->>Advisor: Quét Percentile Scan (10th -> 90th percentile)
    Advisor->>Cache: Lưu trữ ngưỡng P_abs động từng Stream
    
    Note over Cache, Engine: Thời điểm Live Inference (Hàng ngày)
    Engine->>Infer: Kích hoạt dự báo ngày T
    Infer->>Cache: Đọc P_abs từ Tầng 2 (resolve_p_abs)
    Infer->>Infer: So sánh P_max vs P_abs
    alt P_max >= P_abs
        Infer->>Engine: Cho phép phát lệnh Allocate (PENDING)
    else P_max < P_abs
        Infer->>Engine: Đứng ngoài bảo toàn vốn (NO_TRADE)
    end
```

---

## 3. THUẬT TOÁN PERCENTILE SCAN TÌM NGƯỠNG HÒA VỐN

Hàm `_compute_p_abs_from_audit(stream_name, records)` trong [`cio_confidence_advisor.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/cio_confidence_advisor.py) triển khai thuật toán quét phân vị:

1. **Trích xuất dữ liệu**: Lấy danh sách các cặp $(p_i, win_i)$ từ các bản ghi OOS Audit trong 3 tháng gần nhất.
2. **Loại trừ dữ liệu rác**: Yêu cầu số lượng mẫu Allocate tối thiểu $N \ge 30$. Nếu không đủ mẫu, trả về ngưỡng mặc định an toàn.
3. **Quét phân vị từ thấp lên cao (10th $\rightarrow$ 90th percentile)**:
   - Với mỗi mức phân vị $q \in [10, 20, \dots, 90]$:
     - Đặt $P_{candidate} = \text{percentile}(p, q)$.
     - Lọc các lệnh có $p_i \ge P_{candidate}$.
     - Tính tỷ lệ thắng con: $WR_{sub} = \frac{\sum win_{filtered}}{N_{filtered}}$.
     - **Nếu $WR_{sub} \ge WR_{breakeven}$**: Chọn ngay $P_{candidate}$ làm $P_{abs}$ và dừng quét. (Đảm bảo tìm ra ngưỡng lọc thấp nhất để tối đa hóa số lượng cơ hội đầu tư mà vẫn có lãi).

---

## 4. CHUỖI CỨU HỘ 4 TẦNG (RESOLVE_P_ABS FALLBACK CHAIN)

Để đảm bảo hệ thống không bao giờ bị dừng đột ngột (Zero-Crash Guarantee) khi thiếu tệp tin cấu hình, hàm `resolve_p_abs` trong [`model_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py) thực thi 4 chặng cứu hộ độc lập:

```mermaid
graph TD
    T1{"Tầng 1: Env Override?<br/>DINHSO_CONFIDENCE_THRESHOLD_{STREAM}"}
    T1 -- Có --> R1["Sử dụng giá trị Env Override (Ưu tiên gỡ lỗi khẩn cấp)"]
    T1 -- Không --> T2{"Tầng 2: CIO Central Cache?<br/>cache/cio_confidence_thresholds.json"}
    T2 -- Có --> R2["Sử dụng P_abs nắn chỉnh từ OOS Audit"]
    T2 -- Không --> T3{"Tầng 3: Gene Metadata?<br/>models_champion/{model}_threshold.json"}
    T3 -- Có --> R3["Sử dụng p_abs_oos_p10 trong Gene"]
    T3 -- Không --> R4["Tầng 4: Default Safe (p_abs = 0.0 - Mở Allocate an toàn)"]
```

---

## 5. THỰC THI BẢO MẬT & HIỆU NĂNG

- **Tốc độ tra cứu (Lookup Latency)**: Tầng 2 đọc từ bộ nhớ JSON đã tiền biên dịch với thời gian trung vị **`0.071ms`** (< 10ms SLA), không tạo overhead cho tiến trình suy luận.
- **Thời gian quét toàn bộ OOS (Full Advisory Duration)**: Quét 28 tệp OOS Audit lớn (> 10,000 bản ghi) chỉ mất **`317.8ms`** (< 2.0s SLA).
- **Tính trọn vẹn của dữ liệu**: Tệp `cache/cio_confidence_thresholds.json` được ghi theo cơ chế Atomic Write (ghi tạm `.tmp` rồi đổi tên `os.replace`), chống hỏng file khi có đa tiến trình cùng truy cập.
