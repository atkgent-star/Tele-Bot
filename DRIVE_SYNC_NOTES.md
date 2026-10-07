# ============================================================
#  Google Drive Sync Exclusion — DinhSo Project
#  File này KHÔNG phải .gitignore — dùng cho Google Drive
#  Cập nhật: 2026-09-22 (v2 — bổ sung Python 3.13 fix)
# ============================================================
#
#  ⚠️  QUAN TRỌNG:
#  Google Drive không đọc file này tự động.
#  Bạn phải dùng Google Drive Desktop App → Settings → "Excluded folders"
#  để thêm thủ công các thư mục bên dưới.
#
#  Hoặc dùng script: .\exclude-from-drive.ps1
#
# ============================================================
#
#  DANH SÁCH THƯ MỤC/FILE KHÔNG NÊN SYNC LÊN DRIVE:
#
#  .venv/
#    Lý do: Virtual environment chứa đường dẫn Python hardcoded theo máy.
#    Nếu sync sang máy khác → bị "poisoned" → engine không chạy được.
#    Giải pháp: Mỗi máy tự tạo .venv bằng: .\setup-new-machine.ps1
#    Auto-fix: start-backend.ps1 tự patch pyvenv.cfg nếu bị Drive ghi đè.
#
#  __pycache__/
#    Lý do: File bytecode Python, không portable giữa các phiên bản Python.
#
#  cache/
#    Lý do: Cache dữ liệu lớn (có thể hàng GB), không cần sync.
#
#  export_to_kaggle_staging/
#    Lý do: Thư mục staging tạm cho Cloud Train, có thể rất lớn (>500MB).
#    Nếu KHÔNG xóa trước khi sync → lần bắn Cloud Train sau sẽ bị lỗi:
#      [WinError 183] Cannot create a file when that file already exists
#    Fix nhanh: Remove-Item -Recurse -Force "export_to_kaggle_staging"
#
#  models_champion/*.jsonl  (OOS Audit files)
#    Lý do: Các file _oos_audit.jsonl có thể 100–315MB/file.
#    Chỉ cần dữ liệu model .json + .joblib < 50MB cho Cloud Train.
#
# ============================================================
#
#  ✅ GIẢI PHÁP CĂN BẢN — TRÁNH LỖI DRIVE SYNC VĨNH VIỄN:
#
#  Cài Python 3.13 chính thức từ python.org trên TẤT CẢ các máy:
#    winget install --id Python.Python.3.13 -e
#
#  Lý do: python.org installer dùng path cố định:
#    C:\Users\[user]\AppData\Local\Programs\Python\Python313\
#  → pyvenv.cfg sync sang máy nào cũng trỏ đúng python.exe
#  → Không còn bị lỗi "path không tìm thấy" khi Drive sync .venv/
#  → start-backend.ps1 vẫn có cơ chế auto-patch làm backup an toàn.
#
# ============================================================
