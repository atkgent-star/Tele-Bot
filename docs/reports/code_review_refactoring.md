# Báo Cáo Code Review: M8 Pipeline Refactoring & Gap Analysis

Theo yêu cầu `@[/abi]review lại phần vừa code`, em đã tiến hành rà soát kỹ lưỡng (Deep Scan) toàn bộ quá trình chia tách `ml_inference_runner.py` và `feature_engineer.py`, đồng thời đối chiếu chéo với các cảnh báo trong `m8-gap-analysis-deep.md`.

Dưới đây là kết quả đánh giá và các lỗ hổng nghiêm trọng vừa được phát hiện trên hệ thống.

## 1. Đánh giá Code vửa Refactor (Passed)

- **Cấu trúc (Architecture):** Tốt. Việc tách Facade Pattern cho `FeatureEngineer` và Pipeline Modules (Data Ingestion, Model Inference, Allocation, Persistence, Notifications) giúp luồng logic rõ ràng, dễ test.
- **Tính toàn vẹn (Integrity):** `m8_integration_test.py` đã chạy thành công 100%, chứng minh quá trình bóc tách các Builder (Macro, BaziQimen, LotteryTech) không làm hỏng Feature Matrix (kích thước 1000 rows x 9 columns vẫn được giữ nguyên).
- **Subprocess Isolation:** Gửi Telegram report đã được cách ly hoàn toàn qua `subprocess.run()`, triệt tiêu lỗi OpenMP Crash của XGBoost trên môi trường đa luồng.

---

## 2. Các Bug / Lỗ Hổng Nghiêm Trọng Phát Hiện Khi Review (Action Required)

Mặc dù Code Refactoring đúng, nhưng khi chạy thực tế (Dry Run) thì hệ thống **bị Crash** do các vấn đề cốt lõi sau:

> [!CAUTION]
> **Bug 1: Lỗi Schema Cơ Sở Dữ Liệu (`table_model_signals` thiếu cột `tag`)**
> 
> - **Triệu chứng:** Lỗi `(sqlite3.OperationalError) table table_model_signals has no column named tag`.
> - **Nguyên nhân:** SQLAlchemy model `ModelSignal` có trường `tag="[M8 - TOP-K CONSENSUS]"` nhưng bảng vật lý trong DB chưa được ALTER TABLE để thêm cột `tag`.
> - **Độ ưu tiên:** 🔴 CRITICAL - Chặn toàn bộ quá trình ghi kết quả xuống DB của M1/M2/M3.

> [!WARNING]
> **Bug 2: Sự bất nhất Schema của `holdout_results.json` (Trùng khớp GAP 3)**
> 
> - **Tình trạng hiện tại:** 
>   - File `cache/holdout_results.json` đang lưu dưới dạng: `{"champions": [{"name": ...}]}`.
>   - Nhưng hàm `load_best_model` (trong Component 1 mới) lại cố đọc theo dạng `data.get("champions_by_stream", {})`.
>   - Đồng thời, Plan gốc lại yêu cầu `data["m2"]`.
> - **Kết luận:** Hàm `get_champions` trong `m8_consensus_engineer.py` đang dùng đúng Schema thực tế `{"champions": []}`, nhưng `model_inference.py` thì bị sai. Cần thống nhất lại một chuẩn duy nhất toàn hệ thống.

> [!WARNING]
> **Bug 3: Chưa Xử Lý GAP 1 & GAP 2**
> 
> Em nhận ra trong lúc thực hiện Action Items của Audit Report, em đã bỏ sót yêu cầu giải quyết trực tiếp GAP 1 (`scripts/m8_preflight.py`) và GAP 2 (hằng số `M8_DB_TABLE`) theo như anh Top 2 cập ("tôi nói mục 1 và 3").

---

## 3. Top Xuất Plan Khắc Phục Lập Tức (Hotfix Plan)

1. **Vá Database (Bug 1 & GAP 2):**
   - Chạy lệnh `ALTER TABLE table_model_signals ADD COLUMN tag VARCHAR(100) DEFAULT '';` vào SQLite `dinhso.db` để sửa lỗi `OperationalError`.
   - Bổ sung `M8_DB_TABLE = "table_model_signals"` vào `m8_constants.py` (GAP 2).

2. **Đồng bộ Schema JSON (Bug 2 & GAP 3):**
   - Cập nhật lại logic hàm `load_best_model()` trong `src/pipeline/model_inference.py` để parse đúng mảng `data["champions"]` thay vì `champions_by_stream`.
   - Xác nhận format chuẩn cho toàn dự án là `{"champions": [{"name": "...", "stream_type": "match2", "net_pnl": 1000}]}` để kết thúc sự tranh cãi của GAP 3.

3. **Hoàn thiện Pre-flight Script (GAP 1):**
   - Viết file `scripts/m8_preflight.py` thực hiện các bước: Kiểm tra file `holdout_results.json` có đúng Schema không, số lượng Champions có đủ `K` không, DB có sẵn cột `tag` không.

Anh hãy cho phép em thực thi ngay phương án Hotfix này để gỡ Crash và đưa hệ thống M8 lên trạng thái ổn định nhất nhé! Mọi thứ em đã sẵn sàng rồi ạ!
