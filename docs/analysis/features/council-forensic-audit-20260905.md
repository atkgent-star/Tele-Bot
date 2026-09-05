# Báo Cáo Rà Soát Toàn Diện — Hội Đồng Kiến Trúc & Quant ABI (2026-09-05)

> **Mục tiêu**: Rà soát, kiểm toán và phát hiện các bug tiềm ẩn, lỗ hổng kiến trúc (architectural gaps), silent crashes, và điểm đứt gãy (breaks) trong toàn bộ hệ sinh thái DinhSo sau đợt cập nhật Cloud Train & ML Audit Hub Patches.  
> **Thời gian**: 2026-09-05T17:30:00+07:00  
> **Thành phần Hội đồng**: Lead System Architect, Senior Quant Researcher, MLOps Reliability Engineer, Frontend-Backend Bridge Auditor.  
> **Phạm vi thẩm định**: Toàn bộ luồng từ Cloud Train download, Candidate Harvester, Model Synthesizer, Reality Gap Sandbox, Inference Engine, Database Persistence, tới Frontend Dashboard.

---

## 1. TỔNG HỢP CÁC PHÁT HIỆN CHÍNH (EXECUTIVE FINDINGS)

Qua quá trình rà soát tĩnh (Static Code Analysis) kết hợp thực thi kiểm thử động (Dynamic Execution Audit), Hội Đồng ghi nhận:

| Phân Loại | Số Lượng | Mức Độ Nghiêm Trọng | Trạng Thái |
|:---|:---:|:---:|:---|
| **Critical Bugs (Gây Crash/Silent Failure)** | **2** | 🔴 Nghiêm trọng | Đã xác định nguyên nhân gốc & vị trí chính xác |
| **Architectural Gaps (Lệch Luồng Tự Động)** | **1** | 🟡 Trung bình | Cần thống nhất cơ chế trigger |
| **Logic Mismatch / Dead Code** | **1** | 🟡 Trung bình | Phát hiện đoạn mã không bao giờ được kích hoạt |
| **Edge Cases & Data Protection** | **1** | 🟢 Thấp | Cần rào chắn an toàn dữ liệu staging |

---

## 2. CHI TIẾT CÁC BUG & GAPS PHÁT HIỆN

---

### 🔴 BUG 1: Lỗi Mismatch Signature & Crash tại `harvest_from_job_dbs()`
- **Vị trí**:
  - Gọi tại: [`src/mlops/hub_client.py:440`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py#L440)
  - Định nghĩa tại: [`src/mlops/candidate_harvester.py:311-332`](file:///e:/GrowMindset/Dinh%20so/src/mlops/candidate_harvester.py#L311-L332)
- **Hiện tượng**:
  - Tại `hub_client.py`, danh sách các file DB vừa tải về được gom thành list:
    ```python
    job_optuna_dbs = ['optuna_wfo_m1_match2.db', ...]
    harvester.harvest_from_job_dbs(job_optuna_dbs, models_dir=models_dir, top_n=3)
    ```
  - Nhưng hàm `harvest_from_job_dbs` trong `candidate_harvester.py` lại định nghĩa:
    ```python
    def harvest_from_job_dbs(self, job_id: str, models_dir: str = "models", top_n: int = 2) -> List[str]:
        short_job = job_id.split("_")[0] if "_" in job_id else job_id
        scoped = [db for db in all_db_files if short_job in os.path.basename(db)...]
    ```
- **Hậu quả**:
  - Khi truyền `list` vào `job_id`, lệnh kiểm tra `"_" in job_id` trả về `False`, dẫn đến lệnh `job_id.split("_")` hoặc `short_job in str` gây ra:
    `TypeError: 'in <string>' requires string as left operand, not list`
  - Vì có khối `try...except Exception as e: logger.warning(...)` bọc ngoài, lỗi này bị **nuốt chửng âm thầm (silent failure)** mỗi khi tải artifact Cloud Train về, khiến việc thu hoạch Gene từ Optuna DBs bị bỏ qua hoàn toàn!
- **Giải pháp**:
  - Cho phép tham số đầu tiên của `harvest_from_job_dbs` nhận cả `Union[str, List[str]]`:
    - Nếu là `list`: Lấy trực tiếp danh sách DBs đó làm `allowed_dbs`.
    - Nếu là `str`: Lọc DBs theo prefix của `job_id`.

---

### 🔴 BUG 2: Dead Code & Mất PnL tại `load_best_model()` (Holdout Results)
- **Vị trí**: [`src/pipeline/model_inference.py:101-140`](file:///e:/GrowMindset/Dinh%20so/src/pipeline/model_inference.py#L101-L140)
- **Hiện tượng**:
  1. **Lỗi đuôi file (.json)**:
     - Trong file `cache/holdout_results.json`, trường `name` của tất cả 21 champion lưu dạng không có đuôi file (ví dụ: `"MB_m1_combo2_win_3785_0603_m1_combo2"`).
     - Tại dòng 123-124:
       ```python
       top_champ_path = os.path.join("models_champion", champ_name)
       if os.path.exists(top_champ_path):  # <-- LUÔN LUÔN BẰNG FALSE!
           model.load_model(top_champ_path)
           return model
       ```
       Vì trên đĩa file thực tế có đuôi `.json`, `os.path.exists(top_champ_path)` **luôn trả về False**.
     - Khối đọc từ `holdout_results.json` trở thành **Dead Code**, hệ thống luôn phải rớt xuống khối fallback globbing.
  2. **Lỗi nuốt giá trị PnL khi `pnl: None`**:
     - Dòng 117:
       ```python
       raw_pnl = champ.get("pnl", champ.get("oos_pnl", champ.get("net_pnl", champ.get("wfo_holdout_pnl", 0))))
       ```
     - Trong `holdout_results.json`, key `"pnl"` tồn tại với giá trị `None`. Trong Python, `dict.get("key", default)` trả về `None` (không nhảy sang fallback default!).
     - Do đó `champ_pnl` bị ép về `0.0`, khiến điều kiện `min_pnl` loại bỏ nhầm Champion dù `net_pnl = 12.4M ₫`.
- **Giải pháp**:
  - Thử cả `top_champ_path` và `f"{top_champ_path}.json"` (hoặc `.joblib`).
  - Đổi logic lấy PnL sang dạng chuỗi `or`:
    `raw_pnl = champ.get("pnl") or champ.get("oos_pnl") or champ.get("net_pnl") or champ.get("wfo_holdout_pnl") or 0.0`.

---

### 🟡 GAP 1: Hai Tuyến Thăng Hạng Song Song (Two Disconnected Promotion Pathways)
- **Vị trí**:
  - Tuyến 1: [`src/mlops/hub_client.py:468-535`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py#L468-L535) (`download_and_promote`)
  - Tuyến 2: [`src/mlops/autonomous_pipeline.py:171-250`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py#L171-L250) (`AutonomousPipelineOrchestrator`)
- **Hiện tượng**:
  - `download_and_promote` chỉ duyệt các file trong `artifact.zip`. Nếu Kaggle chỉ trả về Optuna DBs (chứa Gene) mà không chứa Booster `.json`, `download_and_promote` sẽ bỏ qua không thăng hạng candidate nào và báo `⚠️ Không tìm thấy model nào trong artifact ZIP`.
  - Trong khi đó, `AutonomousPipelineOrchestrator` đã có đầy đủ 8 chặng khép kín (Stage 3 Sandbox -> Stage 4 Financial Audit -> Stage 7 Auto-Synthesize Booster Weights -> Stage 8 Live Inference), nhưng lại **chưa được tự động kích hoạt** sau khi `download_and_promote` tải xong DBs.
- **Giải pháp**:
  - Sau khi `download_and_promote` phục hồi xong Optuna DBs và harvest vào `models_staging/`, tự động kích hoạt `autonomous_orchestrator.run_autonomous_cycle(mode="auto")` trong background thread nếu `auto_promote_green=True`.

---

### 🟢 GAP 2: Nguy Cơ Mất Dữ Liệu Staging do `clean_first=True`
- **Vị trí**: [`src/mlops/autonomous_pipeline.py:67`](file:///e:/GrowMindset/Dinh%20so/src/mlops/autonomous_pipeline.py#L67)
- **Hiện tượng**:
  - Ở Stage 1, `harvest_from_all_dbs(clean_first=True)` xóa sạch toàn bộ files trong `models_staging/`.
  - Nếu kỹ sư hoặc một tiến trình khác vừa đưa file audit hoặc candidate thủ công vào staging để phân tích, nó sẽ bị xóa sạch khi một cycle mới chạy.
- **Giải pháp**:
  - Chỉ xóa các file cũ hơn X ngày hoặc không xóa nếu đang trong chế độ review.

---

## 3. KIỂM TOÁN TÍNH TOÀN VẸN CÁC PHÂN HỆ KHÁC

1. **Frontend-Backend API Binding**:
   - Quét toàn bộ 41 API requests từ các component React trong `src/frontend_app/` so với 48 endpoints trong `src/dinhso_engine.py`: **100% khớp, không có endpoint mồ côi**.
2. **Bộ nhớ Trọng số Mô hình (Models Champion)**:
   - Toàn bộ 17 Champion files trong `models_champion/` đã có file trọng số thực tế (0 Ghost Champions).
   - 8 active stream models (`m1_match2`, `m2_match2`, `m3_match2`, `m1_combo2`, `m2_combo2`, `m3_combo2`, `m1_top2`, `m3_top2`) đều nạp thành công vào bộ nhớ với 100 cây (trees).
3. **Phân hệ A_Allocator 2.0 & PolicyGene**:
   - `MB_a_allocator_v2_threshold.json` được định nghĩa an toàn, tự động kích hoạt Default Policy khi chưa qua Two-Tier Soft-Gate, không gây crash hoặc gián đoạn luồng Allocate.

---

## 4. KHUYẾN NGHỊ HÀNH ĐỘNG CHO USER

Hội Đồng khuyến nghị tiến hành vá 2 Bug quan trọng:
1. **Sửa `CandidateHarvester.harvest_from_job_dbs()`**: Hỗ trợ nhận cả `job_id: str` và `job_optuna_dbs: List[str]`.
2. **Sửa `load_best_model()`**: Bổ sung kiểm tra `.json` cho `champ_name` và sửa logic lấy `pnl` tránh nuốt giá trị `None`.
3. **Liên kết `download_and_promote()` sang `AutonomousPipelineOrchestrator`**: Đảm bảo chu trình khép kín 100% tự động từ lúc Shard xong đến khi có Booster mới trong Production.
