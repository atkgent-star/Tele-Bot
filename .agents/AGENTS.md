# ABI Framework — Agent Guide (DinhSo Project)

> File này được AI tự động nạp vào MỌI phiên làm việc mới.
> Bất kỳ agent nào chỉnh sửa code liên quan đến Cloud Train / MLOps PHẢI đọc hết file này trước.

---

## 🚨 CRITICAL RULE — CLOUD TRAIN PAYLOAD GUARD (BUG TÁI PHÁT 3+ LẦN)

> **VI PHẠM QUY TẮC NÀY = BUG TÁI PHÁT = KAGGLE REJECTED HTTP 408**

### Vấn đề
Mỗi lần Cloud Train bị lỗi `REJECTED` hoặc `HTTP 408`, nguyên nhân là thư mục `models_champion/`
bị upload toàn bộ lên Kaggle mà KHÔNG lọc, khiến payload > 2.5GB.

**Cụ thể:**
- File `*_oos_audit.jsonl` có thể nặng 100MB–315MB/file
- File `*.json` model lớn có thể nặng 60–120MB
- Optuna KHÔNG tự dọn Champion cũ → `models_champion/` ngày càng phình to

### Quy tắc cố định (KHÔNG được sửa, KHÔNG được bypass)

File cần thay đổi: [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py)
Hàm cần bảo vệ: `_package_dataset()` tại khu vực `models_champion`

| Loại file | Được phép upload Cloud? | Lý do |
|-----------|------------------------|-------|
| `*.json` (threshold/gene, < 50MB) | ✅ CÓ | Gene config nhỏ, cần để train |
| `*.joblib` (< 50MB) | ✅ CÓ | Model file cần để warm start |
| `*.pkl` (< 50MB) | ✅ CÓ | Encoder maps |
| `*.jsonl` (OOS Audit) | ❌ TUYỆT ĐỐI KHÔNG | Nặng 100–315MB/file |
| `*.db` / `*.sqlite` | ❌ TUYỆT ĐỐI KHÔNG | Database, không dùng trên Cloud |
| Bất kỳ file > 50MB | ❌ TUYỆT ĐỐI KHÔNG | Hard cap bảo vệ payload |

### Giải pháp đã implement (Không được thay thế bằng `shutil.copytree` blindly)

```python
# ✅ ĐÚNG — Đã implement với ALLOWED/FORBIDDEN extension filter + 50MB hard cap
ALLOWED_EXTENSIONS = {".json", ".joblib", ".pkl"}
FORBIDDEN_EXTENSIONS = {".jsonl", ".db", ".sqlite", ".log", ".txt", ".zip"}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50MB

# ❌ SAI — TUYỆT ĐỐI KHÔNG dùng lại dòng này
shutil.copytree("models_champion", models_champion_dest)  # <-- BUG GỐC
```

### Cách kiểm tra trước khi push Cloud Train
```powershell
# Chạy lệnh này để xác nhận payload < 500MB
Get-ChildItem -Path export_to_kaggle_staging -Recurse -File |
  Measure-Object -Property Length -Sum |
  ForEach-Object { "Staging size: $([math]::Round($_.Sum/1MB, 1)) MB" }
```
Nếu > 500MB → **DỪNG LẠI, kiểm tra lại bộ lọc**.

---

## 📦 Quy tắc đóng gói Cloud Train (Hub Client SOP)

### File nào được upload lên Kaggle?
```
dinhso.db          ← Sau khi VACUUM (xóa table rác: vltk_signals, astro_cache, audit_log)
src/               ← Source code (bỏ node_modules, frontend_app, __pycache__)
cache/             ← Chỉ file config (bỏ *.parquet, *.pkl, features/)
docs/data/         ← Parquet files cần thiết cho features
models/            ← Optuna DB (bỏ *.db lớn, bỏ cloud_artifacts)
models_champion/   ← CHỈ *.json + *.joblib + *.pkl, tất cả < 50MB
```

### File tuyệt đối không được upload
```
models_champion/*.jsonl     ← OOS Audit (100–315MB/file)
models_champion/*.db        ← DB files
cache/features/             ← Feature matrix cache (có thể hàng GB)
export_to_kaggle_staging/   ← Thư mục staging tạm (xóa sau khi zip)
releases/                   ← Release artifacts
*.log                       ← Log files
```

---

## 🔄 Quy trình Cloud Train (Sequence chuẩn)

```
1. DS đóng gói dinhso_core.zip → POST /api/submit lên CGH
2. CGH (Cloud GPU Hub) nhận ZIP, sync lên Kaggle Dataset
3. CGH tạo Kernel từ notebook template
4. Kaggle chạy train → gửi callback về CGH webhook
5. CGH lưu artifacts, DS poll /api/status rồi download về local
```

**Nếu `REJECTED`** → Kiểm tra payload size. Payload limit CGH: **< 500MB**.
**Nếu `HTTP 408`** → Payload quá lớn, upload timeout.
**Nếu `FAILED`** → Lỗi runtime trên Kaggle, xem log qua `download_and_promote()`.

---

## 🧹 Dọn dẹp `models_champion/` định kỳ

Optuna sinh Champion mới nhưng **KHÔNG tự xóa Champion cũ**. Sau nhiều vòng train,
thư mục phình to. Chạy script dọn dẹp này định kỳ:

```python
# Chạy để xóa OOS Audit > 20MB (các file đã tích lũy)
import os
champ_dir = "models_champion"
for f in os.listdir(champ_dir):
    if f.endswith("_oos_audit.jsonl"):
        path = os.path.join(champ_dir, f)
        size = os.path.getsize(path)
        if size > 20 * 1024 * 1024:  # > 20MB
            os.remove(path)
            print(f"Deleted {f} ({size/1024/1024:.1f}MB)")
```

---

## 📂 Cấu trúc thư mục quan trọng

| Thư mục | Mục đích | Giới hạn size |
|---------|---------|---------------|
| `models_champion/` | Lưu Champion genes + model files | Không giới hạn local, chỉ upload < 50MB/file |
| `models/` | Optuna DB files | Không upload `.db` lên Cloud |
| `cache/features/` | Feature matrix cache | KHÔNG upload bao giờ |
| `export_to_kaggle/` | ZIP staging cho upload | Xóa sau khi upload xong |
| `export_to_kaggle_staging/` | Thư mục tạm trước khi zip | Xóa sau khi zip |
| `releases/` | Deploy artifacts | Không upload lên Kaggle |

---

## 🔗 Files quan trọng cần đọc khi sửa MLOps

- [`src/mlops/hub_client.py`](file:///e:/GrowMindset/Dinh%20so/src/mlops/hub_client.py) — Cloud Train pipeline
- [`src/strategy/trainers/base_stream_trainer.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/base_stream_trainer.py) — Base WFO trainer
- [`src/strategy/trainers/trainer_a_allocator.py`](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_a_allocator.py) — A_Allocator (Unified Commander)
- [`cloud_job_state.json`](file:///e:/GrowMindset/Dinh%20so/cloud_job_state.json) — Trạng thái Cloud jobs

*ABI Framework v2.1.0 — DinhSo Project Guard Rules*
