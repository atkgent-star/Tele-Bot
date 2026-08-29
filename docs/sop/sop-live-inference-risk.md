---
title: SOP - Vận Hành Dự Báo Live & Quản Trị Vốn Đa Tầng
description: Quy trình chuẩn chạy dự báo hàng ngày, chấm điểm Alpha Synergy, kích hoạt Dynamic Circuit Breaker và cảnh báo phân kỳ
keywords: [sop, live-inference, capital-risk, circuit-breaker, divergence-monitor]
robots: index, follow
---

# 🛡️ SOP: Quy Trình Vận Hành Dự Báo Live & Quản Trị Vốn

> **Mã Quy Trình**: `SOP-EXEC-03`  
> **Khung Giờ Thực Hiện**: Hàng ngày từ **16h30 đến 17h15** (trước giờ mở thưởng 18h15)  
> **Người Vận Hành**: Automated Orchestrator Cronjob & System Supervisor

---

## 🕒 1. Khung Giờ & Nhiệm Vụ Chi Tiết

```
[16:30]  Bước 1: Tự động tải và xác thực Dữ Liệu Lịch Sử mới nhất
[16:40]  Bước 2: Nạp Champion Models & PCA Encoders -> Tính Feature Matrix
[16:50]  Bước 3: Chạy Swarm Consensus -> Chấm điểm Alpha Kings & Super Snipers
[17:00]  Bước 4: Đánh giá Drawdown 20 ngày -> Kích hoạt Dynamic Circuit Breaker
[17:05]  Bước 5: Giám sát độ phân kỳ Live-vs-Backtest -> Khóa vốn nếu Sharpe sụt giảm
[17:15]  Bước 6: Xuất bản danh sách số dự báo & Tỷ lệ vốn ra Telegram Bot
```

---

## 📋 2. Chi Tiết Các Bước Thực Thi

### Bước 1: Kích Hoạt Luồng Dự Báo Bằng Lệnh
Chạy Orchestrator để tự động hoàn tất 6 bước:
```powershell
python -m src.orchestrator --mode live --date today
```

---

### Bước 2: Kiểm Tra Trạng Thái Dynamic Circuit Breaker
Sau khi chấm điểm ma trận, hệ thống tự động kiểm tra mức Drawdown 20 ngày gần nhất:
* Nếu $\text{Drawdown} \ge 30\%$:
  - Hệ thống tự động chuyển chế độ sang `NO_TRADE`.
  - Ghi log vào `audit_log/circuit_breaker_events.jsonl`.
  - Thông báo Telegram: `🛑 [CẢNH BÁO CẤP 3] ĐỨNG NGOÀI THỊ TRƯỜNG ĐỂ BẢO TOÀN VỐN (Drawdown >= 30%)`.
* Nếu $\text{Drawdown} \ge 20\%$:
  - Chuyển chế độ `DEFENSIVE` $\rightarrow$ Giảm vốn $75\%$ so với mức Kelly chuẩn.
* Nếu $\text{Drawdown} \ge 10\%$:
  - Giảm vốn $50\%$.

---

### Bước 3: Giám Sát Phân Kỳ (Live vs Backtest Divergence)
Hệ thống tự động so sánh:
$$\text{Divergence Ratio} = \frac{\text{Sharpe}_{\text{Live (20d)}}}{\text{Sharpe}_{\text{Backtest (10y)}}}$$
* **Nếu $\text{Divergence Ratio} < 0.50$**:
  - Phát hiện mô hình đang thoái hóa (Model Decay) hoặc thị trường chuyển pha mạnh.
  - Ngay lập tức hạ mức đòn bẩy về $0.0\times$ cho nhánh đó và đề xuất chạy lại WFO tái huấn luyện.

---

### Bước 4: Kiểm Toán Sau Giờ Mở Thưởng (18h35 - Post-Market Audit)
Khi có kết quả Match:
```powershell
# Cập nhật kết quả vào DB và tự động tính PnL
python -m src.scripts.update_daily_results
# Xuất báo cáo PnL
python -m src.scripts.generate_daily_pnl_report
```
Dữ liệu Hit/trượt được ghi nhận vào `dinhso.db` để cập nhật đường cong vốn (Equity Curve) cho ngày tiếp theo.
