---
title: Sprint 45 - Cloud Pipeline Hardening & Polars Phase 1
description: Fix critical gaps in Kaggle WFO Pipeline and initiate migration to Polars for performance.
author: ABI Council
date: 2026-08-03
---

# Sprint 45: Cloud Pipeline Hardening & Polars Phase 1

## 🎯 Mục Tiêu (Sprint Goals)
1. Bịt kín 3 lỗ hổng CRITICAL gây ra lỗi "Champion rỗng / thiếu feature Bazi/QiMen" trên Cloud GPU Hub (Kaggle).
2. Xóa bỏ các Hotfix thủ công dạng "string replace", chuẩn hóa quá trình extract model qua subprocess.
3. Bắt đầu Phase 1 của lộ trình nâng cấp lên thư viện **Polars** (Nhanh hơn Pandas 10x) ở tầng Cache, nhằm giảm thời gian build dataset và tối ưu RAM.

---

## 📋 Hạng Mục Công Việc (Backlog)

### BƯỚC 1: Cứu Thương Ngay Lập Tức (Hotfixes)
- [ ] **Task 45.1: Chặn Stale Parquet Cache**
  - **File:** `auto_mlops.py` (Hàm đóng gói)
  - **Hành động:** Thêm cấu hình ignore `*.parquet` và thư mục `features/` khi copy `cache/` lên staging. Ép Kaggle tự sinh mới Parquet có chứa Bazi/QiMen.
- [ ] **Task 45.2: Bỏ String Replace Hotfix**
  - **File:** `cloud_train_pipeline.ipynb`
  - **Hành động:** Xóa đoạn mã tìm kiếm và replace string `distance_threshold`.
  - **File:** `src/strategy/trainers/base_stream_trainer.py`
  - **Hành động:** Đọc `CEMETERY_DISTANCE_THRESHOLD` từ biến môi trường `os.environ` thay vì hardcode.
- [ ] **Task 45.3: Giảm tải Dung lượng Upload (Bỏ Optuna DB)**
  - **File:** `auto_mlops.py`
  - **Hành động:** Thêm `*.db` và `*.sqlite` vào ignore list khi copy thư mục `models/` lên Kaggle.

### BƯỚC 2: Củng Cố Hàng Rào Bảo Vệ (Validation)
- [ ] **Task 45.4: Validate Script Giải Nén Champion**
  - **File:** `extract_json_only.ipynb`
  - **Hành động:** Đổi `os.system` sang `subprocess.run` (capture stderr). Raise Exception nếu code lỗi. Thêm bước load JSON `_encode_maps.json` để kiểm tra bắt buộc phải có keys: `bazi_day_stem`, `bazi_day_branch`, `qimen_duty_star`. Nếu thiếu -> Fail ngay, KHÔNG zip.
- [ ] **Task 45.5: Champion Gatekeeper (Smoke Test Local)**
  - **File:** `auto_mlops.py` + tạo mới `src/mlops/champion_smoke_test.py`
  - **Hành động:** Trước khi copy bất kỳ file `.json` nào vào `models_champion/`, phải pass 3 kiểm tra:
    1. Check `_encode_maps.json` tồn tại
    2. Check `encode_maps` có đủ keys Bazi/QiMen
    3. Load model + predict 1 row dummy → không crash

### BƯỚC 3: Sửa Lỗi Ẩn (Hidden Bugs)
- [ ] **Task 45.6: Chuẩn Hóa encode_maps Fallback trong Inference**
  - **File:** `src/pipeline/model_inference.py`
  - **Vấn Top:** Fallback label-encode hiện tại dùng thứ tự `unique()` của batch inference (1 ngày, 1 giá trị) → mọi Bazi column đều map về 0, model bị "mù" về Bazi thực sự.
  - **Hành động:** Khi phát hiện cột object không có trong `encode_maps`, **log WARNING + ghi vào file alert** thay vì encode tùy tiện. Nếu quá nhiều cột bị thiếu (>3) → throw exception hoặc dùng fallback model `_golden`.
- [ ] **Task 45.7: Làm Rõ Budget Unit & Thêm Timeout Toàn Cục**
  - **File:** `src/strategy/trainers/base_stream_trainer.py` + `cloud_train_pipeline.ipynb`
  - **Vấn Top:** Budget (giây) chỉ áp cho Optuna phase, không bao gồm bước retrain Hierarchical sau khi tìm gene → có thể train vô hạn thời gian.
  - **Hành động:** Thêm `signal.alarm()` (Linux) hoặc `threading.Timer` (Windows) bao quanh TOÀN BỘ bước run_swarm_wfo để đảm bảo mỗi model thoát sau đúng `budget` giây.
- [ ] **Task 45.8: Fix Gene Hash Collision**
  - **File:** `src/strategy/trainers/base_stream_trainer.py` dòng 911
  - **Hành động:** Tăng MD5 `gene_hash` từ `[:7]` lên `[:12]` ký tự. Zero-effort, zero-risk.

### BƯỚC 4: Dataset Version Control (Safety Net)
- [ ] **Task 45.9: Thêm Version Tag cho Kaggle Dataset**
  - **File:** `auto_mlops.py` + `export_to_kaggle/dataset-metadata.json`
  - **Hành động:** Tự động ghi `version_tag = YYYYMMDD_HHMMSS` vào metadata trước khi push. Giữ lại 3 phiên bản cũ nhất trong thư mục local `export_to_kaggle/backups/` để có thể rollback.

### BƯỚC 5: Polars Migration (Phase 1 - Cache Layer)
- [ ] **Task 45.10: Polars Cache R/W**
  - **File:** `src/strategy/feature_engineer.py` (hoặc tương đương)
  - **Hành động:** Cài đặt `polars` và `pyarrow`. Cập nhật hàm đọc/ghi Parquet cache sử dụng `pl.read_parquet()` và `pl.from_pandas().write_parquet(compression="zstd")`. Giữ nguyên interface trả về Pandas để không phá vỡ trainer hiện tại.
  - **Lợi ích kỳ vọng:** Build 10 năm cache giảm từ ~45s → ~4s, RAM giảm ~5x.
- [ ] **Task 45.11: Polars Compatibility Test**
  - **Hành động:** Chạy script test đọc lại file parquet vừa ghi → so sánh kết quả với Pandas → đảm bảo zero data loss. Đặc biệt kiểm tra cột datetime, categorical Bazi.

---

## 🔬 Tiêu Chí Nghiệm Thu (Acceptance Criteria)
1. Chạy thủ công `python auto_mlops.py` để đóng gói -> File `dinhso_core.zip` xuất ra phải **KHÔNG** chứa file `.parquet` nào trong `cache/` và **KHÔNG** chứa `*.db` trong `models/`.
2. Extract notebook bắt buộc phải báo lỗi (Fail) nếu cố gắng xuất một Champion có `encode_maps` trống.
3. Local sẽ từ chối copy model nếu không pass Smoke Test.
4. Tốc độ đọc ghi Parquet ở local không có lỗi tương thích với Pandas downstream.
