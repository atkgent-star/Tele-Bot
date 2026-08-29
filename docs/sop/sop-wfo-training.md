---
title: SOP - Huấn Luyện Định Lượng Walk-Forward Optimization (WFO)
description: Quy trình chuẩn vận hành huấn luyện mô hình ML kết hợp Deflated Sharpe Ratio và Two-Tier Anti-Overfit Gate
keywords: [sop, wfo-training, optuna, dsr-gate, anti-overfit, champion-promotion]
robots: index, follow
---

# 📖 SOP: Quy Trình Huấn Luyện Walk-Forward Optimization (WFO)

> **Mã Quy Trình**: `SOP-QUANT-01`  
> **Áp Dụng Cho**: Tất cả các Stream (Match2, Top2, Combo2, Combo3, Combo4)  
> **Tần Suất**: Định kỳ hàng tuần hoặc khi thị trường có biến động chế độ (Regime Shift)

---

## 🎯 1. Mục Tiêu & Điều Kiện Tiên Quyết

* **Mục tiêu**: Tìm kiếm bộ siêu tham số (Gene) có tỷ suất sinh lời cao, kiểm soát Drawdown $< 50\%$, và chứng minh được Edge thực sự thông qua **Deflated Sharpe Ratio (DSR) $\ge 0.95$**.
* **Điều kiện tiên quyết**:
  - Dữ liệu `dinhso.db` đã được cập nhật kết quả mới nhất.
  - Tệp `partition_manifest.json` đã được xác nhận phân vùng sạch.
  - Bộ nhớ RAM khả dụng $\ge 4.0\text{ GB}$.

---

## 📋 2. Các Bước Thực Hiện Chi Tiết

### Bước 1: Khởi Tạo Môi Trường & Xác Nhận Phân Vùng
Trước khi chạy lệnh train, kiểm tra tính toàn vẹn của Partition Loader:
```powershell
python -c "from src.data.data_loader import get_vault_cutoff_date; print('Vault Cutoff Date:', get_vault_cutoff_date())"
```
*Yêu cầu kết quả:* Phải in ra `2026-04-18`. Tuyệt đối không được xuất hiện lỗi thiếu manifest.

---

### Bước 2: Kích Hoạt Huấn Luyện Cục Bộ (Local WFO)
Chạy lệnh huấn luyện theo luồng mong muốn (ví dụ `match2`):
```powershell
# Chạy WFO cho Match 2 với 100 trials Optuna và bật Cemetery-Aware
python -m src.strategy.trainers.trainer_match_2 --trials 100 --time-budget 3600
```

Trong quá trình huấn luyện, quan sát log:
1. `[Embargo] Áp dụng 30 ngày đệm`: Xác nhận khoảng cách cách ly giữa Train Fold và Val Fold.
2. `[PCA Sanity]`: Đảm bảo 5-D PCA giải thích $\ge 35\%$ tổng phương sai (Explained Variance).
3. `[Cemetery]`: Xác nhận Sampler tự động né tránh các gene tử trận trong `evolution_cemetery.jsonl`.

---

### Bước 3: Sát Hạch Two-Tier Anti-Overfit Gate
Hệ thống tự động thực hiện tính toán DSR và kiểm tra 2 tầng:
* **Tier 1 (10Y CPCV)**:
  - $\text{PnL}_{\text{10Y}} > 0$
  - $\text{Max Drawdown} \le \text{Ngưỡng Gene}$
  - $\text{DSR} \ge 0.95$
* **Tier 2 (The Vault Holdout)**:
  - Kiểm tra độ bền vững Out-of-Sample 120 ngày.

*Nếu Thỏa Mãn*: Hệ thống tự động ghi nhận Champion mới vào `models_champion/` kèm theo 2 tệp artifact bắt buộc:
1. `*_threshold.json` (Thông số gene + Ngưỡng phân vị xác suất).
2. `*_pca_encoder.pkl` (Mô hình PCA 5 chiều tương ứng).

*Nếu Thất Bại*: Gene bị ghi nhận vào `cache/evolution_cemetery.jsonl` làm dữ liệu bài học tiêu cực cho các vòng lặp sau.

---

## ❓ 3. Xử Lý Sự Cố Thường Gặp (Troubleshooting)

<details>
<summary><strong>1. Lỗi DSR Rejection liên tục (Không thăng hạng được Champion)</strong></summary>

- **Nguyên nhân**: Số lượng trials quá lớn trong khi Sharpe quan sát được không đủ cao, dẫn đến $E[\max(\text{SR})]$ tăng vọt khiến $\text{DSR} < 0.95$.
- **Khắc phục**: Thu hẹp không gian tìm kiếm siêu tham số trong `GENE_SEARCH_SPACE`, tập trung vào các vùng lân cận của Top 10 Champion trước đó thay vì quét ngẫu nhiên.
</details>

<details>
<summary><strong>2. Cảnh báo PCA Explained Variance < 35%</strong></summary>

- **Nguyên nhân**: Ma trận đặc trưng đầu vào có độ nhiễu cao, 5 thành phần chính không đủ để đại diện tín hiệu.
- **Khắc phục**: Kiểm tra lại dữ liệu `cache/features/`, loại bỏ các cột đặc trưng có Mutual Information (MI) thấp.
</details>
