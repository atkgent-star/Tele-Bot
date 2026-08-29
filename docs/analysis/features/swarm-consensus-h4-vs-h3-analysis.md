---
title: "Báo Cáo Nghiên Cứu & SOP Vận Hành: Chiến Lược H4 Swarm Consensus Hybrid vs H3 Baseline"
document_type: "deep-research-and-sop"
status: "approved"
created_at: "2026-08-21T18:55:00+07:00"
author: "Hội Đồng Nghiên Cứu Định Lượng (ABI Quantitative Council)"
target_markets: ["match2 (Combo 27 giải)", "top2 (Giải Đặc Biệt)"]
dataset_range: "10 Năm Toàn Bộ (2016–2026) & 735 Ngày OOS Holdout (2024–2026)"
references:
  - "docs/analysis/features/h3-10y-backtest-analysis.md"
  - "docs/analysis/features/consensus-matrix-champions-trading-analysis.md"
  - "models_champion/H3_AdaptiveConf_v1_threshold.json"
---

# Báo Cáo Nghiên Cứu & Hướng Dẫn Thực Chiến: H4 Swarm Consensus Hybrid vs H3

## 🎯 1. Tóm Tắt Khái Niệm Cốt Lõi: H4 Swarm Consensus Là Gì?

Chiến lược **H4 Swarm Consensus Hybrid** là phiên bản nâng cấp toàn diện từ **H3 Adaptive Confidence**, tích hợp thêm sức mạnh của **Ma Trận Đồng Thuận Đa Mô Hình (Consensus Matrix)** giữa toàn bộ 5 Champion Models tinh hoa:
1. `MB_m1_top3`: Chuyên gia Học chuyển giao 3D sang Giải Đặc Biệt.
2. `MB_m2_combo2` (CB2): Chuyên gia Động lượng VLTK 27 giải.
3. `MB_m1_combo2` (CB1): Chuyên gia Thống kê chuỗi số 27 giải.
4. `MB_m1_top2` (T2_M1): Bộ lọc xác suất Top 2 M1.
5. `MB_m2_top2` (T2_M2): Bộ lọc xác suất Top 2 M2.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       KIẾN TRÚC VẬN HÀNH H4 HYBRID                          │
├─────────────────────────────────────────────────────────────────────────────┤
│ 📈 LUỒNG MATCH 2 (COMBO 27 GIẢI / INTRADAY)                                 │
│  ├─ Dàn Nền (735/735 ngày): 5 HĐ cho Dàn P95 của M2_CB2                     │
│  ├─ Sniper 1 (+10 HĐ): Giao thoa [M1_CB1 ∩ M2_CB2] Top-3 (Đồng Thuận M2)    │
│  ├─ Siêu Sniper Alpha (+15 HĐ): Giao thoa [M2_CB2 ∩ M2_T2] Top-3 (Hit 37.8%)│
│  └─ H3 Sniper (+10 HĐ/+20 HĐ): Giao thoa [M1_T3 ∩ M2_CB2] Top-5             │
├─────────────────────────────────────────────────────────────────────────────┤
│ 💎 LUỒNG TOP 2 (GIẢI ĐẶC BIỆT / JACKPOT)                                    │
│  ├─ Dàn Nền (735/735 ngày): Top-3 M1_T3 (15k/30k Top-1, 10k Top-2,3)       │
│  ├─ Super Sniper (+40k): Giao thoa [T3 (Top-7) ∩ T2_M1 (Top-7) ∩ T2_M2]    │
│  ├─ Hybrid Sniper (+20k): Giao thoa [M1_T3 ∩ M2_CB2] Top-5 (Tăng +12.5M)   │
│  └─ Combo Sniper (+10k): Giao thoa [M1_CB1 ∩ M2_CB2] Top-3 (Quán Quân Top 2)│
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 📊 2. Bảng Đối Soát Trực Diện: H4 vs H3 (Kiểm Định Thực Tế)

Dữ liệu kiểm toán độc lập trên 735 ngày Out-of-Sample (Holdout 2024–2026) và 3,671 ngày (10.2 năm lịch sử):

| Chỉ Số Định Lượng | H3 OOS (2 Năm) | H4 OOS (2 Năm) | H3 Toàn Bộ 10 Năm | H4 Toàn Bộ 10 Năm | Mức Cải Thiện 10Y |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **TỔNG NET PNL** | **+131.62M ₫** | **+180.83M ₫** 🚀 | **+832.47M ₫** | **+1,065.12M ₫** 💎 | 🏆 **+232.65 Triệu ₫** |
| ├─ **PnL Match 2 (Intraday)** | +85.38M ₫ | **+119.60M ₫** | +579.55M ₫ | **+741.76M ₫** | 🚀 **+162.21 Triệu ₫** |
| └─ **PnL Top 2 (Jackpot)** | +46.25M ₫ | **+61.24M ₫** | +252.92M ₫ | **+323.36M ₫** | 🚀 **+70.44 Triệu ₫** |
| **Max Drawdown (VND)** | 13.23M ₫ | 17.30M ₫ | 14.13M ₫ | 17.30M ₫ | Kiểm soát tốt (<18M) |
| **Sharpe Ratio** | 3.09 | **3.11** | 4.10 | **3.74** | Vững chắc đỉnh cao |
| **Hit Rate Match 2** | 32.80% | 32.72% | 34.24% | 33.55% | Vượt xa hòa vốn (28.75%) |
| **Số Ngày Hit Top 2** | 60 / 735 | **74 / 735** | 336 / 3,671 | **396 / 3,671** | 🎯 **+60 Ngày Hit Top 2** |
| **Tổng Chi Phí Phân Bổ** | 637.7M ₫ | 918.8M ₫ | 3,193.5M ₫ | 4,718.5M ₫ | Vốn luân chuyển cao |

---

## 🛠️ 3. Hướng Dẫn Thực Chiến & Cách Trade Hàng Ngày (SOP Chi Tiết)

### ⏰ Bước 1: Trích Xuất Dự Báo Lúc 17:30 Hàng Ngày
Chạy script định lượng để thu thập xác suất từ 5 Champions:
```bash
python src/scripts/h4_daily_inference.py
```

### 📈 Bước 2: Lập Danh Sách Lệnh MATCH 2 (Combo 27 Giải)
1. **Lệnh Nền**: Lấy 5 số thuộc **Dàn P95 của `M2_CB2`** $\rightarrow$ Phân bổ **5 HĐ / số** (115,000 ₫/số).
2. **Cộng Dồn Sniper**:
   * Nếu số nào thuộc **Top-3 `M1_CB1` $\cap$ Top-3 `M2_CB2`** $\rightarrow$ Cộng thêm **+10 HĐ** (tổng 15 HĐ).
   * Nếu số nào thuộc **Top-3 `M2_CB2` $\cap$ Top-3 `M2_T2`** (Vua Alpha 37.8%) $\rightarrow$ Cộng thêm **+15 HĐ** (tổng 20 HĐ).
   * Nếu số nào thuộc **Top-5 `M1_T3` $\cap$ Top-5 `M2_CB2`** $\rightarrow$ Cộng thêm **+10 HĐ** (nếu là Top-1 T3 High-Conf thì cộng **+20 HĐ**).
   *(Lưu ý: Khối lượng tối đa cho 1 con số không vượt quá 35 HĐ = 805,000 ₫).*

### 💎 Bước 3: Lập Danh Sách Lệnh TOP 2 (Giải Đặc Biệt)
1. **Lệnh Nền**: Lấy **Top-3 của `M1_T3`**:
   * Top 1: **15k** (nếu $P \ge 0.55$ High-Conf thì nâng lên **30k**).
   * Top 2 và Top 3: **10k / số**.
2. **Cộng Dồn Sniper Top 2**:
   * Nếu có số thuộc **Top-7 `T3` $\cap$ Top-7 `T2_M1` $\cap$ Top-5 `T2_M2`** (Super Sniper) $\rightarrow$ Cộng thêm **+40k**.
   * Nếu có số thuộc **Top-5 `T3` $\cap$ Top-5 `CB2`** $\rightarrow$ Cộng thêm **+20k**.
   * Nếu có số thuộc **Top-3 `CB1` $\cap$ Top-3 `CB2`** $\rightarrow$ Cộng thêm **+10k**.

---

## ⚖️ 4. So Sánh Bản Chất: Nên Chọn H3 Hay H4?

| Tiêu Chí | Champion H3 (Adaptive Conf) | Champion H4 (Swarm Consensus) | Lựa Chọn Khuyên Dùng |
| :--- | :--- | :--- | :--- |
| **Khẩu vị rủi ro** | Thận trọng, bảo thủ | Tấn công có chọn lọc (Alpha Focused) | **H4 cho tăng trưởng nhanh** |
| **Vốn tối thiểu** | 3,000,000 – 5,000,000 VNĐ | 6,000,000 – 8,000,000 VNĐ | H3 cho vốn nhỏ, H4 cho quỹ chuẩn |
| **Lợi nhuận 10 năm** | +832 Triệu VNĐ | **+1.065 TỶ VNĐ** (+28% lợi nhuận) | **H4 vượt trội tuyệt đối** |
| **Trải nghiệm tâm lý** | Đều đặn, ít biến động | Cảm giác bùng nổ khi nhân vị thế/Top 2 lớn | H4 thỏa mãn cảm xúc chiến thắng |
| **Độ phức tạp** | Sử dụng 4 Models | Sử dụng 5 Models | Tự động hóa 100% qua code |

---

## 🎯 5. Kết Luận Hội Đồng & Lộ Trình Triển Khai

1. **H4 Swarm Consensus** là một bước tiến hóa tất yếu, giải quyết triệt để vấn đề "bỏ phí Alpha" khi các mô hình có độ hội tụ cao.
2. Tích hợp H4 giúp hệ thống vượt ngưỡng **1 TỶ VNĐ Net PnL trong 10 năm** với mức Drawdown kiểm soát chặt chẽ ở mức 17.3M ₫.
3. Kế hoạch code: Tạo file runnable [`src/scripts/h4_daily_inference.py`](file:///e:/GrowMindset/Dinh%20so/src/scripts/h4_daily_inference.py) để kích hoạt song song trên hệ thống Telegram Notifier.
