---
title: SOP - Đóng Gói & Huấn Luyện Trên Cloud GPU Hub (Kaggle MLOps)
description: Quy trình chuẩn đóng gói mã nguồn, kiểm soát dung lượng Payload < 50MB và theo dõi Cloud Training Pipeline
keywords: [sop, cloud-train, kaggle-gpu, hub-client, payload-guard, mlops]
robots: index, follow
---

# ☁️ SOP: Quy Trình Đóng Gói & Huấn Luyện Cloud GPU Hub

> **Mã Quy Trình**: `SOP-MLOPS-02` *(Đồng bộ Sprint 61)*  
> **Mục Tiêu**: Tận dụng GPU T4/P100 trên Cloud Kaggle để huấn luyện song song đa luồng với độ trễ thấp  
> **Giới Hạn Nghiêm Ngặt**: Payload gói ZIP upload **BẮT BUỘC < 500MB (Thực tế $\approx 47.8\text{ MB}$)**

---

## 🚨 1. Quy Tắc Bất Di Bất Dịch (Payload Guardrails)

> [!CAUTION]
> **Lỗi từng tái phát 3+ lần**: Thư mục `models_champion/` bị copy toàn bộ lên Cloud khiến payload vượt ngưỡng tiếp nhận, gây lỗi `Kaggle REJECTED HTTP 408`.

**Quy tắc lọc bắt buộc:**
* ✅ **CHO PHÉP**: `*.json` (bao gồm `*_threshold.json`, `*_preprocessing.json`, `*_activation.json`, `*_equity_curve.json`), `*.joblib` (kể cả `*_element_router.joblib`), `*.pkl` (kể cả `*_pca_encoder.pkl`, `*_regime_scaler.pkl`, `*_element_router.pkl`) — tất cả $< 50\text{ MB}$.
* ❌ **CẤM TUYỆT ĐỐI**: `*.jsonl` (OOS Audit nặng 100–315MB/file), `*.db` (SQLite lớn), `cache/features/`, `.log`, `.zip`.

---

## 📋 2. Quy Trình Vận Hành 4 Bước

### Bước 1: Kiểm Tra Dung Lượng Staging Trước Khi Đóng Gói
Chạy script kiểm tra kích thước thư mục staging:
```powershell
Get-ChildItem -Path models_champion -Recurse -File |
  Where-Object { $_.Extension -match "\.(jsonl|db|sqlite)$" } |
  ForEach-Object { "CẢNH BÁO: Tệp cấm tồn tại: $($_.Name) ($([math]::Round($_.Length/1MB, 1)) MB)" }
```
Nếu phát hiện tệp `*.jsonl` $> 20\text{ MB}$, chạy lệnh dọn dẹp:
```python
import os
for f in os.listdir("models_champion"):
    if f.endswith("_oos_audit.jsonl") and os.path.getsize(os.path.join("models_champion", f)) > 20*1024*1024:
        os.remove(os.path.join("models_champion", f))
        print(f"Deleted {f}")
```

---

### Bước 2: Đóng Gói & Gửi Job Lên Cloud Hub
Thực thi lệnh đóng gói/gửi job thông qua `src.mlops.hub_client` (lưu ý: `selected_models` rỗng sẽ fail-closed):
```powershell
.\.venv\Scripts\python.exe -c "
from src.mlops.hub_client import submit_ml_job
result = submit_ml_job(n_trials=300, timeout_seconds=10800, selected_models=['m1_match2', 'm2_match2', 'm3_match2'])
print('Job Submitted Successfully:', result)
"
```

---

### Bước 3: Giám Sát Trạng Thái Huấn Luyện (Polling Status & Shards)
Kiểm tra tiến độ thực thi trên Cloud Kaggle qua Engine `:8888` hoặc `CloudDispatchCoordinator`:
```powershell
curl http://localhost:8888/api/pipeline/cloud_status
curl http://localhost:8888/api/pipeline/cloud_shards_detail
```
Nếu khóa dispatch bị kẹt do sự cố ngoài ý muốn (khi chắc chắn không còn shard đang chạy ngầm), dùng Emergency **Reset Cloud Lock**:
```powershell
curl -X POST http://localhost:8888/api/cloud-train/reset-lock
```
*Các trạng thái hợp lệ:*
* `PENDING`: Đang xếp hàng chờ phân bổ GPU.
* `RUNNING`: Đang chạy Optuna WFO song song trên Kaggle Kernel.
* `ARTIFACT_PENDING / AUDIT_QUEUED`: Đang tải artifacts vào `models_staging/` và kiểm toán độc lập Stage 3/4.
* `COMPLETED / COMPLETED_NEW_CHAMP / COMPLETED_NO_CHAMP`: Đã hoàn thành chu trình.
* `FAILED / REJECTED`: Bị từ chối (Kiểm tra payload size, `cloudStatus.error` hoặc log Kaggle).

---

### Bước 4: Tải Artifacts Vào Staging & Kiểm Toán Độc Lập (Download Into Staging)
Khi Shard hoàn tất (Webhook hoặc Polling tự kích hoạt):
```powershell
.\.venv\Scripts\python.exe -c "
from src.mlops.hub_client import download_and_promote
outcome = download_and_promote(job_id='<shard_job_id>')
print('Staging outcome:', outcome)
"
```
> [!IMPORTANT]
> Artifacts tải về được cô lập trong [`models_staging/`](file:///e:/GrowMindset/Dinh%20so/models_staging/) kèm bộ sidecar (`BUNDLE_SIDECAR_SUFFIXES`: `_threshold.json`, `_preprocessing.json`, `_activation.json`, `_pca_encoder.pkl`, `_regime_scaler.pkl`, `_element_router.joblib/.pkl`, `_equity_curve.json`) và **CHỈ** vào `models_champion/` sau khi vượt qua Reality Gap + 8-Metric Audit + PromotionGate.
Sau khi tải xong, theo dõi tab **ML Audit & Backtest Hub** hoặc chạy `.\.venv\Scripts\python.exe -m src.scripts.reaudit_staging_candidates --mode review` nếu cần tái kiểm toán candidate trong Staging.
