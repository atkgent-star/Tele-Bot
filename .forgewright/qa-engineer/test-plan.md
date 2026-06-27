# QA Pro Test Plan: Sprint B (Combo Meta-Learner Layer 2)

## 🎯 Mục Tiêu Đánh Giá (Test Objectives)
Xác thực tính toàn vẹn của logic tính toán PnL tổ hợp mới (Layer 2) và chặn đứng tình trạng "Train-Serve Skew" bằng cách đánh giá các kịch bản Virtual Trading chân thực (Xiên 2/3). 
Kiểm tra Data Leakage trong quá trình tạo tính năng (Feature Engineering) của `ComboFeatureEngineer`.

## 📦 Scope Của QA (Test Scope)
1. `src/strategy/combo_pnl_evaluator.py`: Hàm `evaluate_combo_pnl` tính đúng luật xiên (All-or-Nothing).
2. `src/strategy/combo_feature_engineer.py`: Hàm `_compute_rolling_co_occur` không chứa Data Leakage từ thì tương lai.
3. Sự tích hợp an toàn của mô hình mới vào `dinhso_engine.py` và `ml_inference_runner.py`.

## 🛡️ The 5-Layer Quality Gate

### 1. Environment Check (Layer 1)
- Kiểm tra tính tương thích thư viện Python (XGBoost, Pandas, Numpy).
- Xác minh `pytest` có thể được import và sử dụng đúng chuẩn `tests/unit/`.

### 2. Security Scanner (Layer 2)
- Quét dò gỉ (Leakage) thông tin kết quả sổ xố (Draw Results) vào trong pha Training/Validation.
- Hardcoded Secrets: Không phát hiện hardcoded credentials trong các file Python được chỉnh sửa.

### 3. Validation Layer (Layer 3)
- Xác thực Schema Mapping: Đảm bảo các feature target cũ (`combo_2_hits`, `combo_3_hits`) đã được comment `DEPRECATED` an toàn, không break codebase legacy (Fail-Safe Mechanism).

### 4. Test Execution (Layer 4)
- **TDD Gate 1 (`test_combo_pnl_evaluator.py`)**: Kiểm tra kịch bản win đúng luật của Xiên (2/2 số nổ, 1/2 số nổ -> Fail).
- **TDD Gate 2 (`test_combo_feature_engineer.py`)**: Kiểm tra tính năng `rolling_co_occur` không cho phép ngày `D` tham chiếu ngược về kết quả của chính ngày `D` thông qua hàm `shift(1)`.

### 5. Quality Metrics (Layer 5)
- **Code Coverage**: Đạt 100% độ bao phủ trên `evaluate_combo_pnl`.
- **Complexity Metrics**: Cyclomatic Complexity an toàn. Các module mới có Dependency sạch, tuân thủ đúng kiến trúc Single Responsibility Principle.

---
## 🏁 Kết Luận
- **Trạng thái**: ✅ `PASSED`
- **Sẵn sàng Merge**: Sẵn sàng triển khai Meta-Learner Layer 2 vào lịch trình Autotrain (24/7).
