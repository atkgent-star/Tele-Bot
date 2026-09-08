---
title: SOP - Huấn Luyện, Di Trú & Vận Hành Luồng Combo (CB2, CB3)
description: Quy trình chuẩn huấn luyện, di trú siêu tham số thr_pct sang số vé mục tiêu [1, 15], kiểm toán Holdout OOS và vận hành dynamic sizing cho các luồng chơi tổ hợp
keywords: [sop, combo-stream, cb2, cb3, dynamic-sizing, holdout-audit, migration]
robots: index, follow
---

# 🛡️ SOP: Huấn Luyện, Di Trú & Vận Hành Luồng Combo
### (Standard Operating Procedure: Combo Stream Governance & Execution)

> **Mã Quy Trình**: `SOP-QUANT-06`  
> **Phiên Bản**: 1.0 (Target Ticket Count & Dual-Layer Edition)  
> **Đối Tượng Thực Hiện**: Quant Researcher, MLOps Engineer & Automation Pipeline  
> **Thời Gian Thực Hiện**: Định kỳ huấn luyện hàng tuần hoặc khi di trú model Combo mới

---

## ⚡ 1. Tóm Tắt Nhanh (Quick Reference)

::: tip 💡 MỤC TIÊU CỐT LÕI
Đảm bảo tất cả các mô hình thuộc luồng tổ hợp (Combo 2, Combo 3) được huấn luyện theo không gian tìm kiếm số vé mục tiêu thực tế (`[1, 15]` cho CB2 và `[1, 10]` cho CB3), lưu trữ theo chuẩn Dual-Layer (`threshold_pct` và `thr_pct`), kiểm toán OOS 738 ngày đạt 100% PnL dương, và vận hành suy luận live chuẩn xác qua `DynamicSizingController`.
:::

---

## 📋 2. Quy Trình Vận Hành Chuẩn (Step-by-Step Procedure)

```mermaid
sequenceDiagram
    autonumber
    actor Quant as Quant / MLOps
    participant Trainer as Combo2Trainer
    participant Optuna as TPESampler (1-15 vé)
    participant Dec as resolve_effective_thr_pct
    participant Champ as models_champion/
    participant Audit as recalculate_holdout
    participant Live as ML Inference & Live Sizing

    Quant->>Trainer: python -m src.strategy.trainers.trainer_combo2 --module m2 --loops 5
    Trainer->>Optuna: Gợi ý siêu tham số thr_pct trong [1, 15]
    Optuna-->>Trainer: Đánh giá Cross-Validation Fold PnL
    Trainer->>Dec: Giải mã sang phân vị xác suất (100 - N)
    Trainer->>Champ: Lưu Champion metadata (threshold_pct & thr_pct song song)
    Quant->>Audit: python -m src.scripts.recalculate_all_champions_holdout
    Audit-->>Quant: Xác nhận PnL dương trên 738 ngày OOS
    Quant->>Live: python -m src.scripts.ml_inference_runner
    Live->>Champ: Đọc metadata & nạp vào DynamicSizingController
    Live-->>Quant: Phát sinh tín hiệu cặp số chính xác & gửi Telegram
```

---

## 🛠️ 3. Các Bước Thực Hiện Chi Tiết

### Bước 1: Huấn Luyện Mô Hình Combo Thế Hệ Mới
Khi cần huấn luyện hoặc tái huấn luyện mô hình Combo, sử dụng lệnh:

```powershell
# Huấn luyện Combo 2 cho Module M2 (VLTK Personal)
python -m src.strategy.trainers.trainer_combo2 --module m2 --loops 5

# Huấn luyện Combo 2 cho Module M1 (Statistical)
python -m src.strategy.trainers.trainer_combo2 --module m1 --loops 5
```

* **Quy chuẩn kiểm tra**:
  * Đảm bảo Optuna log hiển thị `thr_pct` nằm trong dải `1 .. 15`.
  * Sau khi tìm ra Champion mới, kiểm tra file `models_champion/MB_*_combo2*_threshold.json` phải có cả:
    * `"threshold_pct"`: Giá trị thực tế $\ge 90.0$ (ví dụ `95.0`).
    * `"thr_pct"`: Giá trị số vé nguyên (ví dụ `10`).
    * `"n_combos_target"`: Giá trị số vé nguyên (ví dụ `10`).

---

### Bước 2: Di Trú Mô Hình Champion Hiện Hữu
Nếu hệ thống có các model Champion cũ (chưa có cấu trúc Dual-Layer), bắt buộc chạy công cụ di trú:

```powershell
# Chạy migration an toàn kèm backup tự động (.bak)
python -m tools.migrate_combo_champions
```

* **Tiêu chuẩn nghiệm thu**:
  * Toàn bộ các file `_threshold.json` của `combo2` và `combo3` đều được bổ sung trường `"threshold_pct"` chuẩn hóa.
  * Các file sao lưu gốc `.bak` được tạo đầy đủ để sẵn sàng khôi phục nếu cần.

---

### Bước 3: Kiểm Toán Holdout Độc Lập 738 Ngày OOS
Bắt buộc chạy script kiểm toán toàn bộ kho vũ khí trước khi kích hoạt giao dịch:

```powershell
python -m src.scripts.recalculate_all_champions_holdout
```

* **Quy tắc cổng chất lượng (Quality Gate)**:
  * **100% Champions** trong bảng tổng kết phải có trạng thái `PROFIT` (PnL > 0).
  * Luồng `combo2` phải có tổng PnL dương và Win Rate thực tế $\ge 10\%$.

---

### Bước 4: Kiểm Thử Động Quy Mô Vị Thế (Dynamic Sizing)
Xác nhận bộ điều khiển quy mô vị thế [`DynamicSizingController`](file:///e:/GrowMindset/Dinh%20so/src/strategy/dynamic_sizing_controller.py) nhận diện đúng số vé của Gene:

```powershell
# Chạy bộ test kiểm định Dynamic Sizing
python -m pytest tests/unit/test_dynamic_sizing_controller.py
```

* **Hành vi chuẩn**:
  * Khi thị trường có Trend rõ ràng (`CONCENTRATED_ALPHA`), số lượng cặp vé được co cụm về mục tiêu của Gene.
  * Khi thị trường hỗn loạn (`SYSTEM_PASS`), cơ chế Selective Gate kích hoạt đứng ngoài (0 lệnh).

---

### Bước 5: Vận Hành Suy Luận Thực Tế (Live Execution)
Chạy pipeline suy luận hàng ngày:

```powershell
python -m src.scripts.ml_inference_runner
```

* **Kiểm tra đầu ra**:
  * Bảng `model_signals` trong SQLite phải lưu mảng số cặp chính xác do Gene quyết định.
  * Tín hiệu gửi lên Telegram phải hiển thị đầy đủ danh sách cặp số, không bị cắt cụt cứng bởi `[:5]`.

---

## ⚠️ 4. Xử Lý Sự Cố & Khắc Phục Lệch Số (Troubleshooting)

| Hiện Tượng | Nguyên Nhân Gốc | Cách Khắc Phục |
| :--- | :--- | :--- |
| **Model Combo chỉ sinh ra 1 con số** | Giá trị `thr_pct` cũ $> 99.0$ khiến chỉ có 1 số vượt ngưỡng xác suất. | Chạy ngay `python -m tools.migrate_combo_champions` để quy đổi sang số vé tối thiểu $N=2$. |
| **Telegram chỉ hiển thị 5 cặp số** | Cache của phiên bản cũ hoặc code bị hardcode `[:5]`. | Kiểm tra file [`src/pipeline/notifications.py`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/notifications.py), đảm bảo duyệt qua toàn bộ `nums_str`. |
| **Lỗi `percentile value must be between 0 and 100`** | Gọi trực tiếp `np.percentile` với giá trị `thr_pct` nhỏ ($1 .. 15$) mà không qua giải mã. | Luôn bao bọc giá trị qua `resolve_effective_thr_pct(raw_thr, stream)`. |
