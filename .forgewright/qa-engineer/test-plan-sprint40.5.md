# QA Pro: Test Plan cho A_Allocator Retrain (Sprint 40.5)

## 1. Mục Tiêu Kiểm Thử
- Đảm bảo tập lệnh `train_a_allocator.py` chạy thành công mà không gặp lỗi kỹ thuật (đặc biệt là lỗi mã hóa Unicode trên Windows).
- Xác minh rằng B2 Calibrator được gọi thành công trong quá trình huấn luyện của A_Allocator (Train-Time Calibration).
- Đảm bảo đầu ra (Mô hình A_Allocator) được ghi thành công vào tệp `cache/models/a_allocator.pkl`.

## 2. Phạm Vi Kiểm Thử (Scope)
- Kịch bản thực thi: `src/scripts/train_a_allocator.py`
- Tích hợp lớp: `A_Allocator.train_allocator()` (`src/strategy/a_allocator.py`)
- Lớp kiểm tra tương thích: `tests/test_a_allocator.py` (Mới thêm)

## 3. The 6-Layer Quality Gate (Thiết kế Kiểm định)
- **Layer 1 - Environment:** Kiểm tra lỗi tương thích OS (Windows stdout encoding `cp1252`).
- **Layer 2 - Security:** Script đọc Database `SessionLocal` an toàn, không query chéo dữ liệu tương lai (Zero-Leakage).
- **Layer 3 - Validation:** Ma trận Đầu vào `X_meta` phải đồng nhất số chiều `(N, 3)` và không chứa giá trị NaN.
- **Layer 4 - Execution:** Chạy script huấn luyện trực tiếp trên Live DB để kiểm tra khả năng Fallback và Logging.
- **Layer 5 - Quality Metrics:** Đánh giá AUC score sau mỗi vòng lặp Stream.
- **Layer 6 - Alignment:** Xác nhận mô hình Allocator hiện tại không còn hiện tượng Distribution Shift (lệch pha Train/Test) theo PRD Vanguard.
