---
title: SOP — Cài Đặt Môi Trường Trên Máy Mới (Cross-Machine Setup)
description: Quy trình chuẩn để thiết lập và khởi động DinhSo Engine khi chạy dự án trên máy tính mới hoặc sau khi đồng bộ qua Google Drive
keywords: [sop, setup, venv, cross-machine, google-drive, requirements, environment, python313, devpanel]
robots: index, follow
---

# 🖥️ SOP: Cài Đặt Môi Trường Trên Máy Mới

> **Metadata**:
> - **Mã Tài Liệu**: `SOP-ENV-CROSSMACHINE-01`
> - **Phiên Bản**: v1.1 — 2026-09-22
> - **Dự Án**: Định Số Engine (DestinyQuant)
> - **Áp Dụng Khi**: Mở dự án lần đầu trên máy mới, sau khi Google Drive sync làm hỏng `.venv`, hoặc cấu hình DevPanel & Port.
> - **Thời Gian Thực Hiện**: ~5–15 phút (lần đầu), ~30 giây (các lần sau)

---

## 🎯 Mục Tiêu

Đảm bảo bất kỳ máy tính nào cũng có thể khởi động **DinhSo Engine** và **DevPanel** thành công mà không cần setup thủ công phức tạp — kể cả sau khi đồng bộ qua Google Drive hoặc gặp xung đột port.

---

## ⚠️ Root Cause — Tại Sao Máy Mới Không Chạy Được

### 1. Vấn Đề Cốt Lõi: `.venv` Hardcoded Path & Windows Store Python Alias
Thư mục `.venv/` chứa file [`pyvenv.cfg`](file:///e:/GrowMindset/Dinh%20so/.venv/pyvenv.cfg) với nội dung hardcoded đường dẫn tuyệt đối của máy cũ:
```ini
home = C:\Users\newss\AppData\Local\Microsoft\WindowsApps\Python.3.13...
executable = C:\Users\...\python.exe
```

**Google Drive sync TOÀN BỘ thư mục** — kể cả `.venv/`. Khi dự án được mở trên máy khác:
- ❌ Đường dẫn `C:\Users\newss\...` không tồn tại → Python không chạy được.
- ❌ Lỗi Windows Store Python Alias (`python.exe` trỏ vào App execution alias gây lỗi quyền/không tìm thấy interpreter thực tế).
- ❌ Tất cả `.venv\Scripts\*.exe` đều fail im lặng.

> [!NOTE]
> Khuyến nghị bắt buộc cài đặt **Python 3.13 trực tiếp từ [python.org](https://www.python.org/)** thay vì qua Windows Store để tránh triệt để lỗi App Execution Alias.

---

## 🔧 Các Script & Công Cụ Hỗ Trợ

| Script / Tool | Mục Đích | Dùng Khi |
|--------------|---------|---------|
| [`setup-new-machine.ps1`](file:///e:/GrowMindset/Dinh%20so/setup-new-machine.ps1) | Rebuild `.venv`, cài requirements, verify imports, auto-patch `pyvenv.cfg` | Lần đầu trên máy mới hoặc khi venv bị lỗi nặng |
| [`start-backend.ps1`](file:///e:/GrowMindset/Dinh%20so/start-backend.ps1) | Smart launcher: tự detect venv broken / auto-patch / port conflict → start backend & DevPanel | Mọi lần khởi động |

---

## 📋 Quy Trình Chuẩn

### Lần Đầu Tiên Trên Máy Mới

```
[Tiền điều kiện]
  ├── Python 3.13 (tải từ python.org, đã tích chọn Add Python to PATH)
  ├── Google Drive đã sync xong thư mục "Dinh so"
  └── PowerShell execution policy cho phép chạy script
```

**Bước 1**: Mở PowerShell tại thư mục dự án
```powershell
cd "E:\GrowMindset\Dinh so"
```

**Bước 2**: Cho phép chạy script (nếu cần)
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

**Bước 3**: Chạy setup (Script tự động xử lý auto-patch `pyvenv.cfg` hoặc rebuild sạch)
```powershell
.\setup-new-machine.ps1
```

Script sẽ tự động:
1. ✅ Phát hiện Python 3.13 chính thức từ python.org (tránh Windows Store alias)
2. ✅ Kiểm tra `.venv` có bị "poisoned" (sai đường dẫn) không
3. ✅ Thực hiện auto-patch `pyvenv.cfg` hoặc xóa/tạo mới `.venv` với Python của máy hiện tại
4. ✅ `pip install -r requirements.txt` (90+ packages)
5. ✅ Verify 10 module critical: fastapi, uvicorn, xgboost, optuna, aiogram, APScheduler, pandas, sklearn, sqlalchemy, httpx

**Bước 4**: Khởi động engine & DevPanel
```powershell
.\start-backend.ps1
```

---

### Mọi Lần Khởi Động Sau Đó

```powershell
# Chỉ cần 1 lệnh:
.\start-backend.ps1
```

Script `start-backend.ps1` tích hợp cơ chế thông minh:
- Tự động detect `.venv` broken → gọi `setup-new-machine.ps1` hoặc auto-patch `pyvenv.cfg`
- Kiểm tra port conflict (port 8888 cho Backend, các port DevPanel liên quan) và tự động xử lý hoặc cảnh báo
- Khởi động `src/dinhso_engine.py` và cấu hình DevPanel

---

## 🔎 Chẩn Đoán Lỗi Thường Gặp & Xử Lý Thực Tế

### Lỗi 1: `python` trỏ nhầm Windows Store App Alias
```
[ERROR] Python được gọi từ WindowsApps path hoặc không tìm thấy python.org installer!
```
**Fix**: Gỡ bỏ App execution aliases cho Python trong Windows Settings (`Manage app execution aliases` → tắt `python.exe` và `python3.exe`), sau đó cài đặt chính thức từ [python.org](https://www.python.org/) (Python 3.13+).

---

### Lỗi 2: Script bị chặn bởi Execution Policy
```
.\setup-new-machine.ps1 : File ... cannot be loaded because running scripts is disabled
```
**Fix**:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

### Lỗi 3: `pip install` fail một số package (XGBoost, Polars, v.v.)
Một số package tính toán hiệu năng cao cần Visual C++ Runtime trên Windows.

**Fix**:
```powershell
# Cài Visual C++ Redistributable
winget install Microsoft.VCRedist.2015+.x64
# Sau đó chạy lại setup với quyền force nếu cần:
.\setup-new-machine.ps1 -Force
```

---

### Lỗi 4: Xung Đột Port (Port Conflict Detection)
```
[WARN] Port 8888 hoặc cổng DevPanel đang được sử dụng bởi process khác!
```
**Fix**: `start-backend.ps1` sẽ tự động phát hiện và hỏi xác nhận kill process cũ. Hoặc chạy thủ công script dọn dẹp port:
```powershell
python kill_zombie_8888.py
```

---

### Lỗi 5: Cấu Hình DevPanel & Lỗi Kết Nối
DevPanel yêu cầu cấu hình đúng biến môi trường hoặc file config `.env`. Nếu giao diện DevPanel không kết nối được backend:
- Kiểm tra file `.env` gốc đã được đồng bộ hoặc tạo từ `.env.example`.
- Đảm bảo backend đang chạy đúng trên `http://localhost:8888`.

---

### Lỗi 6: Telegram Bot dừng polling do ISP/Firewall
```
⚠️ Telegram Bot Polling dừng do sự cố kết nối ISP
```
Đây **KHÔNG phải lỗi code** — là ISP/firewall chặn kết nối tới `api.telegram.org`.

**Trạng thái**: DinhSo Core Engine & Web API / DevPanel vẫn chạy bình thường. Bot sẽ tự reconnect khi mạng ổn định.

**Fix tạm thời**: Dùng VPN hoặc đổi DNS sang `8.8.8.8` / `1.1.1.1`.

---

## 🛡️ Phòng Ngừa Trong Tương Lai

### Tuỳ Chọn A: Exclude `.venv` khỏi Drive (Khuyến Nghị)
Trong **Google Drive Desktop App** → **Settings** → **Excluded folders** → Thêm thư mục `.venv`.
> Xem thêm: [`DRIVE_SYNC_NOTES.md`](file:///e:/GrowMindset/Dinh%20so/DRIVE_SYNC_NOTES.md)

### Tuỳ Chọn B: Luôn Dùng `start-backend.ps1`
Script này đã tích hợp auto-detect, auto-patch `pyvenv.cfg`, port conflict check & DevPanel config — chỉ cần 1 lệnh duy nhất.

---

## 📦 Requirements

File [`requirements.txt`](file:///e:/GrowMindset/Dinh%20so/requirements.txt) chứa **90+ packages** — đây là nguồn sự thật duy nhất cho dependencies.

Khi cần cập nhật (sau khi cài thêm package):
```powershell
.venv\Scripts\pip.exe freeze > requirements.txt
```

> [!WARNING]
> Không dùng `pip freeze` từ system Python — phải dùng từ `.venv\Scripts\pip.exe` để chỉ lấy packages trong venv.

---

## 🔗 Tài Liệu Liên Quan

- [`docs/sop/system-operations-sop.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/system-operations-sop.md) — SOP vận hành hệ thống tổng thể
- [`docs/sop/sop-cloud-train-hub.md`](file:///e:/GrowMindset/Dinh%20so/docs/sop/sop-cloud-train-hub.md) — Đóng gói Cloud Train
- [`DRIVE_SYNC_NOTES.md`](file:///e:/GrowMindset/Dinh%20so/DRIVE_SYNC_NOTES.md) — Ghi chú về Drive sync exclusion
