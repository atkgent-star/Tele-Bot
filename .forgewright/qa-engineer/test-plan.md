# QA Pro: Test Plan cho B2 Calibrator (Sprint 40)

## 1. Mục Tiêu Kiểm Thử
- Đảm bảo Module B2 Calibrator (Bộ Nắn Chỉnh Xác Suất) khử lạm phát đúng cấu trúc toán học của Platt Scaling và Isotonic Regression.
- Chặn đứt gãy kết nối cơ sở dữ liệu `ModelSignal`.
- Bảo đảm "Không Distribution Shift" khi kết nối với A_Allocator.

## 2. Phạm Vi Kiểm Thử (Scope)
- Lớp `B2_Calibrator` (`src/strategy/b2_calibrator.py`)
- Lệnh nắn chỉnh OOS `calibrate_array()` trong `train_allocator` (`src/strategy/a_allocator.py`)
- Lệnh nắn chỉnh Inference `calibrate()` trong `run_m1_m2_inference` (`src/scripts/ml_inference_runner.py`)
- Unit Test Validation (`tests/test_b2_calibrator.py`)
- Cấu hình UI Component B2 Status trên `Overview.jsx`

## 3. The 6-Layer Quality Gate (Thiết kế Kiểm định)
- **Layer 1 - Environment:** Frontend không bị crash do dead code, Backend không bị import vòng.
- **Layer 2 - Security:** Module không lưu Log nhạy cảm, không có prompt injection.
- **Layer 3 - Validation:** Schema `proba_dict` tương thích 100% trước và sau nắn chỉnh.
- **Layer 4 - Execution:** Unit tests phải pass và Brier Score (MSE) bắt buộc phải giảm.
- **Layer 5 - Quality Metrics:** Tốc độ query DB `ModelSignal` dưới 2 giây.
- **Layer 6 - Alignment:** Kiểm tra chéo (Cross-check) với Sprint 40 PRD để đảm bảo đã làm đủ Isotonic Regression thay vì chỉ Fallback.
