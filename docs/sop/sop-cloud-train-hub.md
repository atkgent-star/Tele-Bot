---
title: SOP - Đóng Gói & Huấn Luyện Trên Cloud GPU Hub (Kaggle MLOps)
description: Quy trình chuẩn đóng gói mã nguồn, kiểm soát dung lượng Payload < 50MB và theo dõi Cloud Training Pipeline
keywords: [sop, cloud-train, kaggle-gpu, hub-client, payload-guard, mlops]
robots: index, follow
---

# ☁️ SOP: Quy Trình Đóng Gói & Huấn Luyện Cloud GPU Hub

> **Mã Quy Trình**: `SOP-MLOPS-02`  
> **Mục Tiêu**: Tận dụng GPU T4/P100 trên Cloud Kaggle để huấn luyện song song đa luồng với độ trễ thấp  
> **Giới Hạn Nghiêm Ngặt**: Payload gói ZIP upload **BẮT BUỘC < 500MB (Thực tế $\approx 47.8\text{ MB}$)**

---

## 🚨 1. Quy Tắc Bất Di Bất Dịch (Payload Guardrails)

> [!CAUTION]
> **Lỗi từng tái phát 3+ lần**: Thư mục `models_champion/` bị copy toàn bộ lên Cloud khiến payload vượt ngưỡng tiếp nhận, gây lỗi `Kaggle REJECTED HTTP 408`.

**Quy tắc lọc bắt buộc:**
* ✅ **CHO PHÉP**: `*.json`, `*.joblib`, `*.pkl` (kích thước $< 50\text{ MB}$).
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
Thực thi lệnh gửi job thông qua Hub Client:
```powershell
python -c "
from src.mlops.hub_client import CloudGpuHubClient
client = CloudGpuHubClient()
job_id = client.submit_training_job(streams=['match2', 'top2', 'combo2'], trials_per_stream=150)
print(f'Job Submitted Successfully: {job_id}')
"
```

---

### Bước 3: Giám Sát Trạng Thái Huấn Luyện (Polling Status)
Kiểm tra tiến độ thực thi trên Cloud Kaggle:
```powershell
python -c "
from src.mlops.hub_client import CloudGpuHubClient
client = CloudGpuHubClient()
status = client.get_job_status()
print('Trạng Thái Job:', status)
"
```
*Các trạng thái hợp lệ:*
* `PENDING`: Đang xếp hàng chờ phân bổ GPU.
* `RUNNING`: Đang chạy Optuna WFO song song trên Kaggle Kernel.
* `COMPLETED`: Đã hoàn thành và tạo xong artifacts.
* `FAILED / REJECTED`: Bị từ chối (Kiểm tra ngay payload size hoặc log Kaggle).

---

### Bước 4: Tải & Tự Động Thăng Hạng Champion (Download & Promote)
Khi trạng thái chuyển sang `COMPLETED`:
```powershell
python -c "
from src.mlops.hub_client import CloudGpuHubClient
client = CloudGpuHubClient()
client.download_and_promote_champions()
print('Đã đồng bộ Champion mới về thư mục models_champion/!')
"
```
Sau khi tải xong, chạy `/qa-pro` để kiểm toán độc lập chất lượng mô hình vừa tải về.
