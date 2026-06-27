# M8 Top-K Consensus — Deep Gap Resolution Report
<!-- Metadata -->
> **Trạng thái:** Toàn bộ Gaps đã được đóng thành công.
> **Ngày fix:** 2026-06-22

| Gap ID | Trạng thái | Mô tả hành động |
|---|---|---|
| **GAP 1 (Preflight)** | ✅ FIXED | Đã tạo mới file `scripts/m8_preflight.py`. Script này thực hiện việc quét sự tồn tại của các file core, parse JSON schema hợp lệ của `holdout_results.json` theo đúng format thực tế của hệ thống (`{"champions": [...]}` thay vì theo Kế hoạch cũ) và chặn chạy đè model nếu chưa được backup. |
| **GAP 2 (Constants)** | ✅ FIXED | Đã chèn thêm hằng số `M8_DB_TABLE = "table_model_signals"` vào `src/config/m8_constants.py`. Ngăn chặn lỗi ImportError. |
| **GAP 3 (JSON Schema)** | ✅ CONFIRMED | (Không phải sửa) Code ban đầu của M8 đã dùng cấu trúc `"champions"` khớp với hệ thống hiện tại của Dinh So. Đây là lỗi thiết kế của Plan gốc. Cứ duy trì nguyên bản. |
| **GAP 4 (Feature Matrix)**| ✅ FIXED | Cập nhật hàm `_get_model_features()` trong `src/strategy/m8_consensus_engineer.py`. Giờ đây hệ thống sẽ quét file `models_champion/{model_id}.json` để load chính xác bộ `feature_columns`. Đóng chặt rủi ro rò rỉ và lệch pha dữ liệu (Data Leakage) khi predict_proba. |
| **GAP 5 (Payout Config)** | ✅ CONFIRMED | (Không phải sửa) Code đang import cấu trúc dict phẳng từ `module1_allocator`. Logic Kế hoạch dùng dict lồng nhau không tồn tại trong hệ thống. |
| **GAP 6 (Phase 4.8)** | ✅ FIXED | Chỉnh sửa kiến trúc `ml_inference_runner.py`: Tách toàn bộ Logic Phase 4.8 thành hàm độc lập `run_m8_phase(df_infer, day_data_numbers, infer_date)` theo nguyên tắc Clean Code và Isolation (đúng chuẩn Kế hoạch). |
| **GAP 7 (Integration Test)**| ✅ FIXED | Bổ sung các `assert` nghiêm ngặt vào `scripts/m8_integration_test.py` để kiểm định X.shape, y.shape, và độ dài mảng combo được sinh ra (budget cap). |

Tất cả đã hoàn tất. Kiến trúc sẵn sàng cho Auto-Train.
