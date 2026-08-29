---
description: Báo cáo phân tích hiệu suất đa chiều của Champion/Gene theo khối thời gian (6 tháng năm cũ, 30 ngày năm 2026), số ngày tham gia, số lệnh, Win/Hit, Vốn thực bỏ, Vốn luân chuyển, PnL, ROI, ROE
---

# /champion-performance — Báo Cáo Phân Tích Hiệu Suất Đa Chiều Champion / Gene 📈

## 🎯 Mục Đích
Workflow cung cấp công cụ phân tích hiệu quả thực chiến chuyên sâu cho từng Champion Model / Gene ML qua 10 năm dữ liệu lịch sử theo chuẩn Báo Cáo Đầu Tư Tài Chính Định Lượng (Quant Portfolio Report), bao gồm:
1. **Chiều Thời Gian (Temporal Slicing)**:
   - **Các năm cũ (2016 – 2025)**: Phân bổ theo khối **6 tháng** (`YYYY-H1`, `YYYY-H2`).
   - **Năm hiện tại (2026)**: Phân bổ chi tiết theo khối **30 ngày / từng tháng** (`2026-M01` đến `2026-M08`).
2. **Các Chiều Chỉ Số Định Lượng (Quant Metrics)**:
   - **Số ngày tham gia (Traded Days / Total Days)**: Tỷ lệ mở lệnh thực tế dựa trên bộ lọc Gene Sniper (`p_abs >= threshold`).
   - **Số lệnh trade & Số lượng số trade (Orders / Traded Numbers)**: Quy mô và số lượng tài sản giải ngân.
   - **Số lượng Win & Tỷ lệ thắng (Winning Sessions / Win Rate %)**: Số phiên có lãi ròng.
   - **Số lượng Hit (Total Hits)**: Tổng số nháy nổ / số lần ăn cặp Combo.
   - **Vốn thực bỏ (Required Capital / Capital at Risk)**: Vốn đệm tối thiểu cần chuẩn bị để vượt qua Max Drawdown.
   - **Tổng vốn luân chuyển (Total Turnover Capital)**: Tổng tiền cược tích lũy luân chuyển.
   - **Lợi nhuận ròng PnL (Net PnL)**: Tiền thưởng trừ Tiền cược (VNĐ).
   - **Tỷ suất sinh lời ROI (Turnover ROI % & True Capital ROI %)**: Biên lợi nhuận trên mỗi đồng cược và tỷ suất sinh lời trên vốn thực bỏ.
   - **Tỷ suất hoàn vốn ROE (%)**: Return on Invested Capital.

---

## 💻 Cú Pháp Sử Dụng (Slash Commands)

```bash
/champion-performance                          # Phân tích Grand Champion tốt nhất hiện tại (Offline Payout)
/champion-performance --model MB_m2_combo2     # Phân tích 1 Model / Gene cụ thể
/champion-performance --stream combo2          # Phân tích các Champion thuộc luồng Combo 2
/champion-performance --stream match2          # Phân tích các Champion thuộc luồng Match 2
/champion-performance --payout online          # So sánh đối chiếu với tỷ lệ Payout Online
/champion-performance --all                    # Quét và xuất báo cáo toàn bộ kho models_champion/
```

---

## 📋 Quy Trình Thực Thi Của AI Agent

### Bước 1: Tiếp nhận tham số & Xác định Model
- AI đọc tham số từ câu lệnh user (`--model`, `--stream`, `--payout`).
- Mặc định sử dụng **Payout Offline** ($1:10$ cho Combo 2, $1:40$ cho Combo 3, $23/80$ cho Match 2, $1/70$ cho Top 2) để đảm bảo $100\%$ tính trung thực.

### Bước 2: Chạy Script Phân Tích Đa Chiều
- Thực thi lệnh phân tích ngầm:
  ```bash
  python -m src.scripts.report_champion_performance --model [MODEL_NAME] --payout [offline/online]
  ```

### Bước 3: Trình bày Báo Cáo Đa Chiều (Markdown Table)
Báo cáo xuất ra với cấu trúc chuẩn:
1. **Tổng Kết Toàn Bộ Chu Kỳ (10-Year Lifetime Summary)**:
   - Tổng ngày khảo thí, Số ngày tham gia (% Tham gia).
   - Số lệnh / Con số trade, Số phiên thắng (Win Rate %), Tổng nháy Hit.
   - Vốn thực bỏ (Required Capital), Tổng vốn luân chuyển (Turnover).
   - Lợi nhuận ròng PnL, Turnover ROI, Capital ROI (ROE), Max Drawdown.
2. **Bảng Phân Tích Chi Tiết Khối Thời Gian**:
   - Bảng 11 cột phân tách rõ ràng từng khối `YYYY-H1/H2` và `2026-M01` đến `2026-M08`.

---

## 🛡️ Quy Tắc Kỹ Thuật Bắt Buộc (Critical Guardrails)
1. **Zero Hardcode**: Mọi tỷ lệ trả thưởng bắt buộc lấy động từ [`payout_config.json`](file:///e:/GrowMindset/Dinh%20so/payout_config.json) qua hàm `get_payout_config()`.
2. **True Sizing & Insurance**: Luồng Combo 2 tính đủ chi phí cặp xiên ($23\text{k}$) và bảo hiểm Match 2 ($400\text{k}$) để phản ánh chính xác $100\%$ chi phí thực tế.
3. **Legal Taxonomy**: Tuyệt đối tuân thủ Taxonomy chuẩn định lượng (Lệnh, Phân bổ vốn, Khớp lệnh, PnL, ROI, ROE).
