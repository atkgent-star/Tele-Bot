---
title: Quy Trình Chuẩn Phòng Chống Rò Rỉ Dữ Liệu & Khớp Nhãn Mục Tiêu (Zero Data Leakage & Target Parity SOP)
description: Quy chuẩn kỹ thuật bảo đảm không rò rỉ Lookahead Bias, chuẩn hóa độ trễ thời gian T-1, và triệt tiêu Train-Serve Target Skew trong huấn luyện ML Quant.
keywords: [data-leakage, lookahead-bias, target-parity, lag-shift, sop-mlops-04, dinhso]
sop_code: SOP-MLOPS-04
version: 1.0.0
last_updated: 2026-08-28
---

# 🛡️ SOP-MLOPS-04: Quy Chuẩn Phòng Chống Rò Rỉ Dữ Liệu & Khớp Nhãn Mục Tiêu

> **Mục Tiêu**: Thiết lập hàng rào kỹ thuật bất khả xâm phạm để ngăn chặn toàn bộ các dạng rò rỉ dữ liệu (Lookahead Bias, Target Leakage, In-Sample Stacking Leakage) và sai lệch nhãn mục tiêu (Train-Serve Skew) trong toàn bộ vòng đời huấn luyện và kiểm toán mô hình AI Định Số.

---

## 📌 1. Nguyên Tắc "Lag-1 Tuyệt Đối" (Strict T-1 Shift Rule)

### 1.1. Bản Chất Rủi Ro
Trong các hệ thống chuỗi thời gian (Time Series ML), việc sinh đặc trưng ở ngày $T$ nếu vô tình tham chiếu dữ liệu của ngày $T$ thay vì ngày hôm trước ($T-1$) sẽ tạo ra **Lookahead Bias (Nhìn trước tương lai)**. Mô hình sẽ học được kết quả của chính ngày đó, dẫn đến WinRate ảo trong Backtest ($50\% - 70\%$) nhưng sụp đổ hoàn toàn về $0\%$ khi ra Live.

### 1.2. Quy Định Kỹ Thuật Bắt Buộc
Tại tệp [`src/strategy/feature_engineer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py):
* Mọi phép tính toán độ trễ (Lag) đối với các đặc trưng quá khứ (`_lag1`, `_sinh_count`, `_khac_count`, `_hit_rate_3d`) **bắt buộc phải lấy mốc $T-1$ làm cơ sở**:
  ```python
  # ✅ ĐÚNG — TUÂN THỦ STRICT T-1 SHIFT:
  date_lag1 = sorted_dates[current_idx - 1] if current_idx >= 1 else None  # Ngày T-1
  date_lag2 = sorted_dates[current_idx - 2] if current_idx >= 2 else None  # Ngày T-2
  date_lag3 = sorted_dates[current_idx - 3] if current_idx >= 3 else None  # Ngày T-3
  ```
* **Nghiêm cấm tuyệt đối**: Gán `date_lag1 = date_str` (ngày $T$) khi trích xuất tín hiệu thống kê quá khứ.

---

## 🎯 2. Quy Chuẩn Khớp Nhãn Mục Tiêu (Target Parity)

### 2.1. Phân Định Giữa Phân Hệ Đơn Lẻ & Phân Hệ Cặp Đôi (Combo)
* **Phân hệ Match 2 (`match_2_hits`)**: Nhãn nhị phân hoặc đếm tần suất xuất hiện của **1 con số đơn lẻ** trong 27 giải quay thưởng của ngày $T$ (Xác suất tự nhiên: $\approx 24.0\%$).
* **Phân hệ Combo 2 (`combo_2_hits`)**: Bắt buộc phải là bài toán **Tổ hợp 2 số cùng xuất hiện đồng thời** trong 27 giải (Xác suất tự nhiên ngẫu nhiên: $\approx 7.09\%$).

### 2.2. Quy Tắc Gán Nhãn & Lựa Chọn Huấn Luyện Viên
| Phân Hệ | Nhãn Mục Tiêu Chuẩn | Trainer Được Phép Sử Dụng | Cấm Đoán Tuyệt Đối |
|---|---|---|---|
| **Match 2** | `match_2_hits` | [`BaseStreamTrainer`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) | Cấm áp Payout Combo 2 ($10\text{x}$) |
| **Combo 2** | Nhãn cặp $Y_{(A, B)} = \mathbf{1}_{A \in \text{Draw}} \land \mathbf{1}_{B \in \text{Draw}}$ | [`ComboMetaTrainer`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_combo_meta.py) | **Cấm dùng BaseStreamTrainer với nhãn số đơn** |
| **Top 2** | `is_top_2` | [`BaseStreamTrainer`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) | Cấm gán nhãn giải phụ |

---

## 🔒 3. Nguyên Tắc Cách Ly "Fit-On-Train Only"

1. **Bộ Biến Đổi Không Gian Đặc Trưng (PCA 5-D / Scaler)**:
   - Mọi phép biến đổi `PCA`, `StandardScaler`, `LabelEncoder` bắt buộc phải `fit()` **duy nhất trên tập huấn luyện ($X_{train}$)**.
   - Tập Validation ($X_{val}$), Holdout ($X_{vault}$) và Live Inference **chỉ được phép `transform()`**.
   - Sau khi huấn luyện, tệp biến đổi phải được đóng gói kèm theo Champion dưới dạng:
     `models_champion/{prefix}_win_{pnl}_{hash}_pca_encoder.pkl`.
2. **Tránh Rò Rỉ Đa Tầng Trong Stacking**:
   - Khi Layer 1 sinh điểm xác suất (`scores_history.parquet`) cho Layer 2, bắt buộc phải dùng dự báo Out-of-Fold (OOF) hoặc giới hạn cửa sổ trượt ngắn hạn ($90$ ngày) để tránh Layer 2 học vẹt trên dữ liệu In-Sample của Layer 1.

---

## ⚖️ 4. Quy Trình Kiểm Thẩm Sandbox `/ml-audit` Trước Khi Promote

Bất kỳ mô hình Candidate nào trước khi được thăng hạng làm Champion chính thức trong thư mục `models_champion/` bắt buộc phải vượt qua bài kiểm toán độc lập của Viện Kiểm Sát [`audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py):

```mermaid
graph TD
    Cand["Candidate Mới Sinh Ra"] --> Audit["Chạy /ml-audit Sandbox"]
    Audit --> CheckDiff{"Độ Lệch PnL > 10%<br/>hoặc WinRate > 35%?"}
    CheckDiff -->|Có| Reject["🚨 REJECT: Báo Động Data Leak<br/>Cảnh Báo Cách Ly"]
    CheckDiff -->|Không| Pass["✅ PASS: Thăng Hạng Champion"]
    Reject --> Cemetery["Thư Mục Nghĩa Trang:<br/>models_champion/cemetery/"]
```

1. **Ngưỡng Cảnh Báo Data Leak**:
   - Nếu `diff_pct > 10.0%` giữa PnL ghi nhận và PnL Sandbox độc lập $\implies$ **FAIL lập tức**.
   - Nếu WinRate của Combo 2 ghi nhận $> 35.0\%$ $\implies$ **Báo động Đỏ Lookahead Leakage** (do trần xác suất toán học của Combo 2 chỉ là $\approx 20\% - 24\%$).
2. **Quy Chuẩn Nghĩa Trang (Cemetery Protocol)**:
   - Các mô hình bị gắn cờ `status == "FAIL"` được hiển thị trực tiếp trên giao diện Frontend [`MlAuditHub.jsx`](file:///e:/GrowMindset/Dinh%20so/src/frontend_app/src/components/MlAuditHub.jsx).
   - Người vận hành (Operator/User) thực hiện thao tác thủ công (Manual Quarantine) để di chuyển các tệp `.json`, `.pkl`, `.jsonl` vào `models_champion/cemetery/`.

---

## 📋 5. Checklist Nghiệm Thu Trước Mỗi Lần Đóng Bản Phát Hành (Release Gate)

- [ ] `python -m py_compile` hoàn thành trên 100% tệp tin modified.
- [ ] Hàm `fe.build_dataset()` kiểm tra `_lag1` đọc đúng $T-1$, không có giá trị nội nhật.
- [ ] Không có tệp `.db`, `.jsonl` hoặc tệp $> 50\text{MB}$ nằm trong payload staging Cloud Train.
- [ ] Đã chạy `/qa-pro` vượt qua trọn vẹn 10 tầng Institutional Quality Gate.
