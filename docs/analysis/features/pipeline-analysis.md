# Phân Tích Quy Trình "Full Luồng" (Full Pipeline) của Dinh So

Xin lỗi vì đã vội vã sửa code mà chưa cung cấp cho bạn báo cáo phân tích trước. Dưới đây là phân tích chi tiết về quy trình "Full Luồng" hiện tại của hệ thống và giải thích tại sao lại có sự phân tách giữa các module huấn luyện.

## 1. Khái Niệm "Full Luồng" Hiện Tại Là Gì?

Trong hệ thống Dinh So, **Full Luồng** được định nghĩa tại file `src/orchestrator.py` qua hàm `run_full_pipeline(mode="weekly")`. Kịch bản này được gọi là "5 Bước SOP chạy tuần tự" nhằm chống quá tải RAM và khóa Database (SQLite Database Lock).

Khi kích hoạt **Full Luồng**, hệ thống gọi theo thứ tự các tiến trình sau:

1. **Data Ingestion (Thu thập dữ liệu):**
   - Lấy draw_result mới nhất: `python -m src.scripts.bulk_scrape`
   - Lấy dữ liệu Huyền học: `python -m src.scripts.astro_aggregator`
2. **Feature Caching:**
   - Cập nhật ma trận dữ liệu Parquet: `python -m src.strategy.cache_m3_top_parquet`
3. **Holdout Validation:**
   - Kiểm định mù (Blind-test) các chuyên gia: `python -m src.strategy.holdout_validator`
4. **Meta-Evolution Training (M4):**
   - Huấn luyện siêu trọng tài: `python -m src.scripts.train_m4_meta`
5. **Report & Dashboard Generation:**
   - Sinh báo cáo Holdout Top 10 và tạo HTML cho Frontend: `python -m src.scripts.report_mlops_v2_top10` & `generate_html`
6. **Inference (Chốt số):**
   - Chạy luồng Inference sinh tín hiệu chốt số cuối cùng: `python -m src.scripts.ml_inference_runner`
7. **Cleanup:**
   - Dọn dẹp các mô hình rác khỏi RAM và đĩa cứng: `python scripts/cleanup_models.py`

## 2. Vì Sao Trong "Full Luồng" Lại Chỉ Thấy `train_m4_meta`?

Bạn có thắc mắc rất chuẩn xác: **"Sao lại chỉ Huấn luyện (Train) mô hình AI (train_m4_meta)???"**

Lý do là ở kiến trúc hiện tại, các mô hình Core (M1, M2, M3) nặng nề hơn rất nhiều và được thiết kế để huấn luyện ở các luồng nền riêng biệt nhằm tiết kiệm thời gian cho luồng chính:
- **Auto-Train Background (`master_dispatcher_job`):** Chạy ngầm 24/7 tìm tham số Optuna.
- **Nightly Maintenance (`src/mlops/nightly_maintenance.py`):** Chạy vào lúc 02:00 sáng mỗi ngày. File này sẽ gọi `BacktestRunner` để huấn luyện Incremental Training và Promote 6 model Core nhánh (Match, Top 2, Center Digit, v.v...).

Vì vậy, `run_full_pipeline` (chỉ chạy lúc 02:00 sáng Thứ 7) được thiết kế để "mặc định rằng M1-M3 đã được train ở nền", và nó chỉ tập trung train lớp vỏ ngoài cùng là **M4 (Meta-Learner)**.

## 3. Top Xuất Sửa Đổi Theo Đúng Ý Tưởng Của Bạn

Khi bạn yêu cầu: *"Cài đặt giờ để hệ thống auto thực hiện từ train => ra kết quả, dashboard, overview.... bắt đầu từ 19h55"*, thì ý tưởng thiết kế tốt nhất là **gom tất cả vào một mối duy nhất** để đảm bảo tính đồng bộ tuyệt đối mỗi tối.

### Kế Hoạch Sửa Đổi Top Xuất (Implementation Plan):

1. **Bổ sung Nightly Maintenance vào Full Luồng:**
   - Thêm một bước kích hoạt `src/mlops/nightly_maintenance.py` (Huấn luyện M1-M3) chèn vào giữa bước số (3) và (4) trong `orchestrator.py`.
   - Như vậy, `run_full_pipeline` thực sự trở thành "Full Luồng 100%" (Train Core -> Train M4 -> Báo Cáo -> Inference).

2. **Cập nhật Cron Schedule trong `dinhso_engine.py`:**
   - Thay đổi lịch chạy `scheduled_weekly_job` (đang ở 02:00 sáng Thứ 7) thành `scheduled_full_pipeline_job` chạy ở **19:55 hàng ngày**.
   - Hủy bỏ các lịch trình thừa mứa (như lịch 02:00 AM của `nightly_maintenance.py` và lịch daily 20:00) nếu bạn chỉ muốn tập trung xử lý vào 19:55 để tránh xung đột hệ thống.

---

Vui lòng xác nhận xem cách ghép nối này đã khớp với tầm nhìn về một luồng 19:55 khép kín của bạn chưa nhé!
