---
title: Center_3 Architecture Implementation Plan
description: Kiến trúc 2-Stage cho mô hình dự báo Match_3 và Top_3.
tags: [architecture, center3, match3, top3]
---

# Kế Hoạch Triển Khai Kiến Trúc Center_3 (Match_3 & Top_3)

> **[CẬP NHẬT 2026-08-03]** Kế hoạch này được bổ sung sau khi Gap Analysis phát hiện `trainer_center_digit.py` (Task D.4 trong Sprint 14) chưa bao giờ được tạo. Đồng thời nâng cấp để tương thích với **Polars Cache Layer** (Sprint 45).

## 1. Phân Tích Yêu Cầu & Root Cause (Vấn Top Hiện Tại)

Hệ thống hiện tại (trong `feature_engineer.py`) cố gắng nhồi nhét target của 3 chữ số (`match_3_hits`, `is_top_3`) vào ma trận Feature Matrix 100 dòng (dành cho Match_2 `00-99`). Nó chỉ đếm 2 số cuối của các giải 3 số, dẫn đến:
- Không thể dự đoán nguyên vẹn 3 chữ số (`000-999`).
- Gây nhiễu dữ liệu (Label Noise) cho thuật toán học vì đặc điểm thống kê của Match_2 và Center_3 hoàn toàn khác nhau.
- Thiếu sự tách biệt giữa **Top_3** (1 giải duy nhất - Giải Special) và **Match_3** (23 giải từ 3 chữ số trở lên ở Miền Bắc).
- Hàm `build_cang_dataset()` hiện tại thiếu các Feature Thống kê quan trọng (`center_gan`, `center_freq_30d`) và dùng tên thuật ngữ cũ không theo chuẩn Taxonomy.

## 2. Giải Pháp: Kiến Trúc 2-Stage (Center_Digit + Match_2)

Dựa trên xác nhận nghiệp vụ, thay vì dự đoán trực tiếp 1000 class (không hiệu quả và thiếu dữ liệu học), hệ thống sẽ sử dụng Kiến Trúc 2-Stage:
- **Stage 1 (Center_Digit)**: Model học và dự đoán chữ số Hàng Trăm (Center_Digit từ `0-9`).
- **Stage 2 (Ghép Số)**: Lấy Center_Digit từ Stage 1 ghép với các Champion Models của Match_2 / Top_2 (từ `00-99`). Quá trình này sẽ do thuật toán Meta-Learner (hoặc Optimizer) định đoạt để chọn số lượng ghép tối ưu.

Do tính chất phân phối giải thưởng khác nhau, cần tách làm **2 Mô hình riêng biệt**:
1. **Top_3 Model** (`trainer_center_top3.py`): Chỉ lấy Center_Digit của Giải Special.
2. **Match_3 Model** (`trainer_center_match3.py`): Lấy Center_Digit của TẤT CẢ các giải có >= 3 chữ số.

## 3. Các Bước Triển Khai (Implementation Steps)

### Bước 1: Refactor `feature_engineer.py`
- **Đổi tên** `build_cang_dataset()` → `build_center_dataset_top3()` (cho Top_3) và tạo thêm `build_center_dataset_match3()` (cho Match_3).
- **Xóa** các cột vô nghĩa `match_3_hits` và `is_top_3` khỏi hàm `build_dataset()` 100 dòng để chống Train-Serve Skew.
- **Bổ sung Feature** trong cả 2 hàm mới:
  - `center_gan`: Số ngày liên tiếp hàng trăm đó chưa xuất hiện (tái sử dụng logic đã có trong `build_3digit_dataset`).
  - `center_freq_30d`: Tần suất xuất hiện trong 30 ngày gần nhất.
  - Dữ liệu Huyền học (Bazi/QiMen) từ `astro_dict`.

> **⚠️ Polars Compatibility Note:**
> Cả 2 hàm mới PHẢI sử dụng `FeatureCacheManager.save_cache()` để lưu Parquet thay vì `pd.DataFrame.to_parquet()` trực tiếp. `FeatureCacheManager` đã được tích hợp Polars backend (`feature_cache.py` - Sprint 45), đảm bảo tốc độ ghi zstd tối ưu và Schema Drift protection tự động. Không được gọi `pd.read_parquet()` hoặc `pd.to_parquet()` raw trong bất kỳ hàm mới nào.

### Bước 2: Nâng Cấp Tầng Trainers

- **Tạo `trainer_center_top3.py`**:
  - Kế thừa `BaseStreamTrainer`.
  - `STREAM_NAME = "center_top3"`.
  - Dùng `build_center_dataset_top3()` làm data source.
  - Target: `is_top3_center` (binary). Không gian: 10 nhãn (0-9).
  - Imbalance ratio 1:9 (dễ học hơn rất nhiều so với flat 1-Stage 1:999).

- **Tạo `trainer_center_match3.py`**:
  - Kế thừa `BaseStreamTrainer`.
  - `STREAM_NAME = "center_match3"`.
  - Dùng `build_center_dataset_match3()` làm data source.
  - Target: `match3_center_hits` (count, xử lý như regression hoặc multi-class).

- Đảm bảo cả 2 trainer xuất model theo chuẩn MLOps V2: `_golden.json`, `_encode_maps.json`, `_threshold.json`.

### Bước 3: Cập Nhật Inference Assembler

**File:** `src/strategy/inference_m3_top.py` và/hoặc `src/pipeline/model_inference.py`

- Nạp **Champion `center_top3`** → Xuất top-N Center_Digit (0-9) xác suất cao.
- Nạp **Champion `top2`** → Xuất top-M cặp số (00-99) xác suất cao.
- **Cross-join:** Ghép nối `[N center_digits] × [M tail_pairs]` → sinh tín hiệu Top_3 dạng 3 ký tự (VD: `["123", "456"]`).
- Tương tự cho luồng Match_3 (Ghép `center_match3` + `match2`).
- Loại bỏ hoàn toàn các patch tạm bợ cũ. Tín hiệu đầu ra phải là list các chuỗi 3 ký tự.

### Bước 4: Validation & Quality Gate
- Unit Test cho `build_center_dataset_top3()`: Kiểm tra chống Look-ahead bias (center_gan phải dùng dữ liệu của ngày TRƯỚC, không phải ngày hiện tại).
- Kiểm tra `grading_engine.py` đọc đúng tín hiệu 3 ký tự và tính PnL theo đúng chuẩn của Center_3.
- Chạy smoke test: Nạp model `center_top3` và `top2` → sinh tín hiệu 3 ký tự → đảm bảo không crash.

---

## 4. Backlog Tasks (Đưa vào Checklist)

| Task | File Target | Phụ thuộc | Estimate |
|------|------------|-----------|----------|
| `C3.1` Rename `build_cang_dataset` → `build_center_dataset_top3`, thêm Features gan/freq | `feature_engineer.py` | — | 0.5 ngày |
| `C3.2` Tạo `build_center_dataset_match3()` (Dùng hit count tất cả giải) | `feature_engineer.py` | C3.1 | 0.5 ngày |
| `C3.3` Viết `trainer_center_top3.py` kế thừa BaseStreamTrainer | `src/strategy/trainers/` | C3.1 | 0.5 ngày |
| `C3.4` Viết `trainer_center_match3.py` kế thừa BaseStreamTrainer | `src/strategy/trainers/` | C3.2 | 0.5 ngày |
| `C3.5` Cập nhật Inference Assembler — Cross-join 2 Stage → tín hiệu 3 ký tự | `inference_m3_top.py` | C3.3, C3.4 | 1 ngày |
| `C3.6` Unit Test chống Look-ahead bias | `src/tests/` | C3.1 | 0.5 ngày |
| `C3.7` Cập nhật `autotrain_config.json` thêm `center_top3`, `center_match3` | `autotrain_config.json` | C3.3, C3.4 | 0.25 ngày |

**Tổng estimate:** ~3.75 ngày

---

## 5. Tương Thích Polars (Polars Compatibility Checklist)

| Hạng mục | Trạng thái | Ghi chú |
|----------|-----------|---------|
| `FeatureCacheManager.save_cache()` dùng `write_parquet_fast()` (Polars backend) | ✅ Đã có | `feature_cache.py` Sprint 45 |
| `FeatureCacheManager.get_cache()` dùng `read_parquet_fast()` (Polars backend) | ✅ Đã có | Fallback về Pandas nếu lỗi |
| `build_center_dataset_top3()` PHẢI gọi qua `FeatureCacheManager` | ⚠️ Phải làm | Hiện `build_cang_dataset()` không dùng cache |
| `build_center_dataset_match3()` PHẢI gọi qua `FeatureCacheManager` | ⚠️ Phải làm | Function mới, phải build đúng |
| Cột `float64` phải ép về `float32` trước khi lưu | ⚠️ Phải làm | `save_cache` đã tự xử lý, nhưng cần test |
| Cột categorical Bazi/QiMen phải có trong `_encode_maps.json` | ⚠️ Phải làm | Không được dùng fallback encoding tùy tiện (GAP 45.6) |
