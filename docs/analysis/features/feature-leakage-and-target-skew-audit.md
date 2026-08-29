---
title: Báo Cáo Điều Tra Chuyên Sâu: Rò Rỉ Lookahead Bias & Lệch Nhãn Mục Tiêu Mô Hình 46894495
description: Phân tích nguyên nhân gốc rễ vụ án sai lệch 97.9% PnL giữa backtest và live trade, phơi bày cơ chế Lookahead Bias, nhầm lẫn Lãi kép Kelly và bản vá hệ thống toàn diện.
keywords: [audit-report, lookahead-bias, data-leakage, combo2-bug, model-46894495, dinhso-mlops]
version: 1.0.0
last_updated: 2026-08-28
author: ABI Institutional Audit Board
---

# 🔍 Báo Cáo Điều Tra Chuyên Sâu: Rò Rỉ Lookahead Bias & Lệch Nhãn Mục Tiêu Mô Hình 46894495

> **Tóm Tắt Khởi Điểm**: Mô hình `MB_m2_combo2_win_46894495_e7bc390c6b34` từng được ghi nhận là Champion số 1 phân hệ Combo 2 với lợi nhuận kỳ vọng lên tới hàng chục triệu điểm (thổi phồng thành $+439\text{ triệu đồng}$). Tuy nhiên, khi Viện Kiểm Sát độc lập `/ml-audit` chạy Sandbox độc lập, mô hình bị gắn cờ `FAIL` do độ lệch PnL lên tới **$97.9\%$** và tỷ lệ thắng thực chiến ngoài đời sụp đổ hoàn toàn về $0\%$. 
> 
> Báo cáo này ghi nhận toàn bộ quá trình điều tra ngược dòng, bóc tách nguyên nhân toán học và kiểm chứng bản vá mã nguồn.

---

## 🏛️ 1. Hiện Tượng: Sự Phân Kỳ Giữa Backtest Và Thực Chiến

Khi chạy phân tích hiệu suất đa chiều 10 năm ([`/champion-performance`](file:///e:/GrowMindset/Dinh%20so/.agent/workflows/champion-performance.md)), bức tranh suy thoái phân phối lộ rõ:

| Giai Đoạn Thời Gian | Tỷ Lệ Thắng (WinRate) | Lợi Nhuận Ghi Nhận | Đánh Giá Rủi Ro |
|---|:---:|:---:|---|
| **Năm 2018 (Toàn năm)** | **$66.8\%$** *(241/361 ngày)* | $+361.86\text{ Tr}$ | 🚨 **Vượt trần toán học gấp 3 lần** |
| **Năm 2024 (Toàn năm)** | **$50.0\%$** *(181/362 ngày)* | $+295.46\text{ Tr}$ | 🚨 Ảo giác thắng lớn |
| **Tháng 01 – 04/2026** | **$54.8\% - 67.7\%$** | $+98.07\text{ Tr}$ | Đỉnh điểm Overfitting |
| **Tháng 05/2026** | **$6.5\%$** *(2/31 ngày)* | $-2.22\text{ Tr}$ | Bắt đầu sụp đổ |
| **Tháng 06/2026** | **$10.0\%$** *(3/30 ngày)* | $-173.9\text{ K}$ | Tiếp tục thua lỗ |
| **Tháng 07/2026** | **$0.0\%$** *(0/31 ngày)* | $-1.29\text{ Tr}$ | ❌ **Thua 100% số ngày** |
| **Tháng 08/2026 (Live Trade)** | **$0.0\%$** *(0/10 ngày)* | $-43.0\text{ K}$ | ❌ Thua 10/10 ngày thực chiến |

---

## 🔬 2. Bóc Tách Kỹ Thuật: 3 Lỗi Gốc Rễ Đan Xen

Hội đồng kỹ thuật xác định mô hình không đơn thuần chỉ gặp 1 lỗi mà bị tổn thương đồng thời bởi **3 lỗi hệ thống**:

### 📍 Lỗi 1: Rò Rỉ Thời Gian Lookahead Bias Tại Bộ Sinh Đặc Trưng
- **Tệp tin**: [`src/strategy/feature_engineer.py:L564`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py#L564)
- **Cơ chế lỗi**:
  Biến `date_lag1` được gán bằng chính ngày quay thưởng hiện tại `date_str` ($T$). Do đó, các đặc trưng tưởng chừng là quá khứ (`_lag1`, `_sinh_count`, `_khac_count`) thực chất đang nạp dữ liệu của chính ngày hôm đó. 
- **Hệ quả**: Thuật toán XGBoost phân tích Feature Importance cho thấy `_sinh_count` và `_lag1` chiếm trọn Top 10 Gain (Gain từ $19.2$ đến $88.2$). Mô hình học vẹt dựa trên nhãn nội nhật của ngày quay thưởng.

### 📍 Lỗi 2: Tráo Đổi Nhãn Mục Tiêu (Train-Serve Target Skew)
- **Tệp tin**: [`src/strategy/trainers/base_stream_trainer.py:L247`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L247) và [`src/strategy/feature_engineer.py:L550`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py#L550)
- **Cơ chế lỗi**:
  Nhãn `combo_2_hits` được định nghĩa là:
  ```python
  "combo_2_hits": 1 if daily_lo_counts.get(num_str, 0) >= 1 else 0
  ```
  Đây là nhãn của **Match 2 (1 số về trong 27 giải, xác suất ~24%)**, hoàn toàn không phải nhãn của một Cặp Combo 2 (Combo 2, xác suất tự nhiên ~7%).
- **Hệ quả**: Mô hình giải bài toán dễ (đoán 1 số), nhưng khi đánh giá PnL lại được nhân hệ số thưởng của Combo 2. Khi ra Live Trade, luật chơi bắt buộc cả 2 số trong cặp phải cùng xuất hiện khiến mô hình gãy hoàn toàn.

### 📍 Lỗi 3: Biến Dạng Chỉ Số Tài Chính (Kelly Compounding vs Flat Base Stake)
- **Tệp tin**: [`src/strategy/trainers/base_stream_trainer.py:L1045-L1087`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py#L1045-L1087)
- **Cơ chế lỗi**:
  Trong suốt 10 năm backtest, trainer áp dụng cơ chế Tái đầu tư lãi kép theo tỷ lệ Kelly. Bankroll khởi điểm $10.000\text{ ₫}$ tăng dần theo cấp số nhân lên $47.246.071\text{ ₫}$. Giá trị này được lưu trực tiếp vào trường `oos_pnl` như thể đó là Flat PnL (lợi nhuận cố định).
- **Hệ quả**: Script Leaderboard cũ tiếp tục nhân khống thêm $50\text{x}$ (do cấu hình giả định cũ), biến con số phẳng thực tế $987.662\text{ ₫}$ thành $439\text{ triệu đồng}$ ảo.

---

## 🛠️ 3. Chi Tiết Bản Vá & Nghiệm Thu

### Các Tệp Tin Đã Xử Lý:
1. [`src/strategy/feature_engineer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/feature_engineer.py):
   - Đổi `date_lag1 = sorted_dates[current_idx - 1]` ($T-1$).
   - Đổi `combo_2_hits = 1 if daily_lo_counts >= 2 else 0`.
2. [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py):
   - Bổ sung Guardrail cảnh báo khi huấn luyện Combo trên không gian số đơn lẻ.
3. [`src/strategy/combo_score_exporter.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/combo_score_exporter.py):
   - Chuẩn hóa giới hạn $90$ ngày và ghi chú nguyên tắc Zero Data Leakage.
4. `models_champion/cemetery/`:
   - Khởi tạo thư mục Nghĩa trang sẵn sàng cho thao tác cách ly thủ công từ giao diện Frontend.

### Nghiệm Thu Quality Gate:
- **QA Pro v4.0**: Vượt qua $10/10$ tầng kiểm thử thể chế ([`/qa-pro`](file:///e:/GrowMindset/Dinh%20so/.agent/workflows/qa-pro.md)).
- **Unit Regression**: $32/32$ bài kiểm thử tự động PASSED $100\%$ trong $4.91\text{s}$.
- **Ràng Buộc Nhãn**: Thử nghiệm trên $500$ dòng dữ liệu thực tế: $0$ vi phạm logic toán học.

---

## 📖 4. Tài Liệu Quy Chuẩn Liên Quan
* Quy trình vận hành chuẩn: [`docs/sop/sop-zero-data-leakage-and-target-parity.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-zero-data-leakage-and-target-parity.md)
* Mục lục tri thức hệ thống: [`docs/knowledge-base.md`](file:///e:/GrowMindset/Dinh%20so/docs/knowledge-base.md)
* Báo cáo kiểm toán độc lập: [`src/scripts/audit_champion_gene.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/audit_champion_gene.py)
