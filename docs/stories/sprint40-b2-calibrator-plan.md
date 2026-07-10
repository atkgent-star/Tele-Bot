---
title: "Sprint 40: B2 Calibrator (Defensive Guard)"
description: Kế hoạch triển khai Walk-Forward Probability Calibration
status: "planned"
date: 2026-07-09
---

# 🎯 Sprint 40 — B2 Calibrator Plan

## 1. Mục Tiêu Sprint (Sprint Goal)
Xây dựng lớp **B2 Calibrator (Bộ Nắn Chỉnh Xác Suất)** thuộc Defensive Guards. Nhiệm vụ của B2 là nhận các xác suất thô (Raw Probabilities) từ các Model (M1, M2, M3) và "nắn" lại thành Xác suất thực (True Probability) trước khi đưa vào A-Allocator. Việc này giúp chống lại hiện tượng lạm phát xác suất (Probability Overconfidence) thường gặp ở XGBoost do sử dụng `scale_pos_weight`.

## 2. Thiết Kế Hệ Thống (System Design)

### 2.1. File `src/strategy/b2_calibrator.py`
- Tạo mới hoàn toàn (thay thế mock hardcode `b2` trong `dinhso_engine.py` L1350).
- Chứa class `B2_Calibrator`.
- **Logic cốt lõi (Walk-Forward Calibration):**
  - Đọc cửa sổ lịch sử 30 ngày (Dự báo vs Kết quả thực).
  - Sử dụng Platt Scaling hoặc Isotonic Regression từ `sklearn.calibration`.
  - Hỗ trợ công thức Khử trọng số (Un-weighting formula) như đã ứng dụng thành công ở `inference_m3_top.py`:
    `p_calibrated = p / (p + w * (1 - p))` (với `w` là scale_pos_weight).

### 2.2. Điểm Tích Hợp (Integration Hook)
- **Train Time:** Tích hợp vào `a_allocator.py` (Hoặc chạy sau khi gen meta-features) để nắn xác suất OOS trước khi huấn luyện Meta Model.
- **Inference Time:** Sửa `dinhso_engine.py` (cụ thể là `get_system_defenses()`) để B2 đọc model hoặc threshold đã calibrate và áp dụng cho tín hiệu mới.

## 3. Các Bước Triển Khai Chi Tiết (Implementation Tasks)

1. **Task 1: Tạo Module B2 Core**
   - Tạo file `src/strategy/b2_calibrator.py`.
   - Implement hàm `fit()` (học từ historical proba vs actual).
   - Implement hàm `calibrate()` (biến đổi raw proba).
   
2. **Task 2: Tích hợp vào Inference Pipeline**
   - Trong `src/scripts/ml_inference_runner.py` và `src/pipeline/model_inference.py`, gọi `B2_Calibrator.calibrate()` để nắn chỉnh `proba_dict` trước khi gọi `run_allocator()`.
   - Xóa mock data hardcode của B2 trong `src/dinhso_engine.py` (`get_system_defenses()`).

3. **Task 3: Unit Test Brier Score**
   - Thêm metric **Brier Score** (Mean Squared Error của xác suất).
   - Đảm bảo `BrierScore(Calibrated) <= BrierScore(Raw)`.

## 4. Rủi Ro & Top 2 Phòng (Guardrails)
- **Chống rớt dữ liệu (Fallback):** Nếu B2 không đủ dữ liệu (chưa đủ 30 ngày) để train Isotonic Regression, phải Fallback về Platt Scaling công thức thuần (hoặc trả về raw_proba) chứ không được crash hệ thống.
- **Global Rule 2:** Cập nhật các thay đổi vào `.brain` và không ghi đè mất Master Docs.

## 5. DoD (Definition of Done)
- [x] B2 chạy ổn định, không ném exception.
- [x] Xác suất đầu ra của M1/M2/M3 bị nắn giảm xuống thực tế (VD: 99% -> 35%).
- [x] UI trên `Overview.jsx` hiển thị trạng thái thực của B2 (Thay vì Mock data).
