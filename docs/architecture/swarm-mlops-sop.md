---
title: "Swarm MLOps & 2-Stage Training Standard Operating Procedure (SOP)"
version: "v1.0.0"
date: "2026-08-18"
author: "ABI Council & DevOps Specialist"
status: "APPROVED"
tags: ["mlops", "sop", "cloud-train", "swarm", "kaggle", "hub-client"]
---

# 📋 SWARM MLOPS & 2-STAGE TRAINING STANDARD OPERATING PROCEDURE (SOP)

## 🎯 1. MỤC TIÊU & PHẠM VI (PURPOSE & SCOPE)

SOP này chuẩn hóa quy trình 6 bước thực thi từ việc nạp dữ liệu, đóng gói Cloud Train Stage 1, kích hoạt Hook trích xuất 500 Swarm Sub-Champions, huấn luyện Meta-Layer Stage 2 và tích hợp Live Inference phục vụ hệ thống Dinh So.

---

## 🔄 2. QUY TRÌNH 6 BƯỚC VẬN HÀNH CHUẨN (THE 6-STEP RUNBOOK)

```
[Bước 1: Cloud Train Stage 1] ──> [Bước 2: Hub Download & Auto-Hook]
                                                │
                                                ▼
[Bước 4: Allocator WFO]       <── [Bước 3: M8 Stacking Evolution]
        │
        ▼
[Bước 5: Inference Dry-Run]   ──> [Bước 6: Taxonomy & Brain Save]
```

### 📍 BƯỚC 1: ĐÓNG GÓI & KHỞI CHẠY CLOUD TRAIN STAGE 1
1. **Kiểm tra Payload An Toàn:**
   * Mở file [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py).
   * Xác nhận hàm `_package_dataset()` có đầy đủ các ignore patterns: `*.parquet`, `*.jsonl`, `*.db`, `swarm_predictions*`, `swarm_subchampions*`.
2. **Kích hoạt Dispatcher 5 Shards:**
   * Mở file [`cloud_train_pipeline.ipynb`](file:///e:/GrowMindset/Dinh%20so/cloud_train_pipeline.ipynb).
   * Chạy cell gửi 5 jobs song song lên 5 tài khoản Kaggle:
     * Shard 1 (Acc 1): `['m2_combo2', 'm2_combo3', 'm2_match2', 'm2_top2']`
     * Shard 2 (Acc 2): `['m1_combo2', 'm1_combo3', 'm1_match2', 'm1_top2']`
     * Shard 3 (Acc 3): `['m3_combo2', 'm3_combo3', 'm3_match2', 'm3_top2']`
     * Shard 4 (Acc 4): `['m1_top3', 'm2_top3', 'm3_top3', 'm1_match3']`
     * Shard 5 (Acc 5): `['m2_match3', 'm3_match3', 'm3_center_top3', 'm3_center_match3']`

---

### 📍 BƯỚC 2: TẢI VỀ & KÍCH HOẠT HOOK TRÍCH XUẤT SUB-CHAMPIONS TỰ ĐỘNG
* Khi Cloud GPU Hub thông báo `COMPLETED`, chạy lệnh tải artifacts:
  ```powershell
  python -c "from src.mlops.hub_client import CloudGPUHubClient; CloudGPUHubClient().download_and_promote('master_job_id')"
  ```
* Hook tự động sẽ kích hoạt [`SwarmSubchampionExtractor`](file:///e:/GrowMindset/Dinh%20so/src/strategy/swarm_subchampion_extractor.py):
  * Quét toàn bộ 22 SQLite Optuna DBs trong thư mục `models/`.
  * Áp dụng Greedy Max-Min Euclidean Diversity.
  * Xuất file metadata vào `cache/swarm_subchampions_registry.json` và ma trận `cache/swarm_predictions.parquet`.

---

### 📍 BƯỚC 3: TIẾN HÓA M8 CONSENSUS STACKING CLASSIFIER (STAGE 2A)
* Chạy script huấn luyện M8 tại Local CPU:
  ```powershell
  python -m src.strategy.trainers.trainer_m8_consensus
  ```
* **Tiêu chuẩn nghiệm thu (DoD):**
  * $\text{AUC} \ge 0.535$ trên tập Validation OOF.
  * Tự động lưu mô hình Champion vào `models_champion/M8_consensus_champion.joblib`.

---

### 📍 BƯỚC 4: TIẾN HÓA A_ALLOCATOR PORTFOLIO COMMANDER (STAGE 2B)
* Chạy script huấn luyện Allocator WFO:
  ```powershell
  python -m src.strategy.trainers.trainer_a_allocator
  ```
* **Tiêu chuẩn nghiệm thu (DoD):**
  * Sử dụng Polars Zero-Copy Pivot Engine (Độ trễ $< 15\text{ms}$).
  * Sharpe Ratio $\ge 2.10$ trên OOS Test.
  * Tự động lưu trọng số phân bổ vốn vào `models_champion/A_allocator_vanguard_weights.json`.

---

### 📍 BƯỚC 5: KIỂM THỬ ĐỘ TRỄ SUY LUẬN LIVE (DRY-RUN INFERENCE)
* Kiểm tra tốc độ thực thi của Phase 4.6:
  ```powershell
  python ml_inference_runner.py --dry-run
  ```
* **Tiêu chuẩn nghiệm thu (DoD):**
  * Thời gian nạp và tính toán Swarm Features $\le 50\text{ms}$.
  * Xuất bản tín hiệu dự báo đầy đủ cho Telegram Notifier và SSE Dashboard.

---

### 📍 BƯỚC 6: KIỂM TOÁN TỪ VỰNG & CẬP NHẬT KÝ ỨC DỰ ÁN
1. **Chạy Taxonomy Guard:**
   ```powershell
   python tools/taxonomy_guard.py
   ```
   * Đảm bảo output: `[PASS] 0 vi phạm từ vựng nhạy cảm`.
2. **Lưu Ký Ức Master `.brain`:**
   * Chạy lệnh `/save-brain` để cập nhật trạng thái hệ thống và phiên bản mới nhất.

---

## 🚨 3. BẢNG XỬ LÝ SỰ CỐ NHANH (INCIDENT TRIAGE & TROUBLESHOOTING)

| Hiện Tượng | Nguyên Nhân Gốc | Biện Pháp Khắc Phục Tức Thì |
|---|---|---|
| **Kaggle HTTP 408 / REJECTED** | Payload staging vượt 500MB do sót file rác. | Kiểm tra `hub_client.py`, xóa thư mục `export_to_kaggle_staging/`, dọn `models_champion/*.jsonl`. |
| **M8 Không Tìm Thấy Registry** | Thiếu file `cache/swarm_subchampions_registry.json`. | Chạy tay `python -m src.strategy.swarm_subchampion_extractor`. Fallback tự động về Grand Champions. |
| **Allocator Pivot Báo Lỗi Cột** | Missing dates trong dữ liệu OOS audit. | Polars pivot tự động gọi `.fill_null(0.0)`. |
| **Taxonomy Guard Báo Đỏ** | Vi phạm từ cấm trong comment hoặc print log. | Dùng `replace_file_content` sửa theo từ điển trong `docs/architecture/taxonomy-sop.md`. |

---

*Tài liệu SOP vận hành MLOps hệ thống Dinh So — ABI Framework v2.1.0*
