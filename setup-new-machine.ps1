# ============================================================
#  DinhSo Engine — Setup for New Machine
#  Chạy 1 lần khi mở dự án trên máy mới hoặc sau khi sync Drive
#  Usage: .\setup-new-machine.ps1
# ============================================================

param(
    [switch]$Force  # Dùng -Force để xóa .venv cũ và rebuild hoàn toàn
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  DinhSo Engine — Setup For New Machine" -ForegroundColor Cyan
Write-Host "  Version: 2026-09-21" -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# ─────────────────────────────────────────────────────────────
# BƯỚC 1: Tìm Python
# ─────────────────────────────────────────────────────────────
Write-Host "[1/5] Tìm Python..." -ForegroundColor Yellow

$pythonCmd = $null
$pythonVersion = $null

# Thử python3 trước, sau đó python
foreach ($candidate in @("python3", "python", "py")) {
    try {
        $ver = & $candidate --version 2>&1
        if ($ver -match "Python (\d+\.\d+\.\d+)") {
            $pythonCmd = $candidate
            $pythonVersion = $matches[1]
            break
        }
    } catch { }
}

if (-not $pythonCmd) {
    Write-Host "  [ERROR] Không tìm thấy Python trong PATH!" -ForegroundColor Red
    Write-Host "  Cài Python tại: https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "  Đảm bảo tick 'Add Python to PATH' khi cài." -ForegroundColor Yellow
    exit 1
}

# Kiểm tra version >= 3.10
$versionParts = $pythonVersion -split "\."
$major = [int]$versionParts[0]
$minor = [int]$versionParts[1]

if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 10)) {
    Write-Host "  [ERROR] Python $pythonVersion quá cũ. Cần >= 3.10" -ForegroundColor Red
    exit 1
}

Write-Host "  [OK] Tìm thấy: $pythonCmd ($pythonVersion)" -ForegroundColor Green

# ─────────────────────────────────────────────────────────────
# BƯỚC 2: Kiểm tra .venv hiện tại có bị "poisoned" không
# ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "[2/5] Kiểm tra .venv..." -ForegroundColor Yellow

$venvPath = Join-Path $ProjectRoot ".venv"
$venvPython = Join-Path $venvPath "Scripts\python.exe"
$venvCfg = Join-Path $venvPath "pyvenv.cfg"
$needRebuild = $false

if (Test-Path $venvCfg) {
    # Đọc home path trong pyvenv.cfg
    $cfgContent = Get-Content $venvCfg -Raw
    if ($cfgContent -match "home\s*=\s*(.+)") {
        $venvHome = $matches[1].Trim()
        
        # Kiểm tra xem path trong cfg có tồn tại không
        if (-not (Test-Path $venvHome)) {
            Write-Host "  [WARN] .venv bị 'poisoned' từ máy khác!" -ForegroundColor Yellow
            Write-Host "         home trỏ đến: $venvHome" -ForegroundColor DarkGray
            Write-Host "         Đường dẫn này không tồn tại trên máy này." -ForegroundColor DarkGray
            $needRebuild = $true
        } elseif (-not (Test-Path $venvPython)) {
            Write-Host "  [WARN] .venv tồn tại nhưng python.exe bị thiếu." -ForegroundColor Yellow
            $needRebuild = $true
        } else {
            # Thử chạy python trong venv để xác nhận hoạt động
            try {
                $testOutput = & $venvPython --version 2>&1
                if ($testOutput -match "Python") {
                    Write-Host "  [OK] .venv hoạt động bình thường: $testOutput" -ForegroundColor Green
                } else {
                    $needRebuild = $true
                }
            } catch {
                Write-Host "  [WARN] .venv không chạy được. Sẽ rebuild." -ForegroundColor Yellow
                $needRebuild = $true
            }
        }
    }
} else {
    Write-Host "  [INFO] Chưa có .venv. Sẽ tạo mới." -ForegroundColor Yellow
    $needRebuild = $true
}

if ($Force) {
    Write-Host "  [INFO] -Force flag: Sẽ xóa và rebuild hoàn toàn." -ForegroundColor Yellow
    $needRebuild = $true
}

# ─────────────────────────────────────────────────────────────
# BƯỚC 3: Rebuild .venv nếu cần
# ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "[3/5] Cài đặt Virtual Environment..." -ForegroundColor Yellow

if ($needRebuild) {
    # Xóa .venv cũ
    if (Test-Path $venvPath) {
        Write-Host "  Đang xóa .venv cũ..." -ForegroundColor DarkGray
        Remove-Item -Recurse -Force $venvPath
        Write-Host "  [OK] Đã xóa .venv cũ." -ForegroundColor DarkGray
    }

    # Tạo .venv mới với Python của máy hiện tại
    Write-Host "  Đang tạo .venv mới với $pythonCmd ($pythonVersion)..." -ForegroundColor DarkGray
    & $pythonCmd -m venv $venvPath
    
    if (-not (Test-Path $venvPython)) {
        Write-Host "  [ERROR] Không thể tạo .venv! Kiểm tra Python có hỗ trợ venv không." -ForegroundColor Red
        exit 1
    }
    Write-Host "  [OK] Đã tạo .venv tại: $venvPath" -ForegroundColor Green
} else {
    Write-Host "  [OK] .venv đã hợp lệ, bỏ qua bước tạo mới." -ForegroundColor Green
}

# ─────────────────────────────────────────────────────────────
# BƯỚC 4: Cài pip requirements
# ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "[4/5] Cài đặt Python packages..." -ForegroundColor Yellow

$reqFile = Join-Path $ProjectRoot "requirements.txt"
if (-not (Test-Path $reqFile)) {
    Write-Host "  [ERROR] Không tìm thấy requirements.txt!" -ForegroundColor Red
    exit 1
}

Write-Host "  Đang nâng cấp pip..." -ForegroundColor DarkGray
& $venvPython -m pip install --upgrade pip --quiet

Write-Host "  Đang cài packages từ requirements.txt..." -ForegroundColor DarkGray
Write-Host "  (Có thể mất 5-15 phút nếu lần đầu)" -ForegroundColor DarkGray
& $venvPython -m pip install -r $reqFile

if ($LASTEXITCODE -ne 0) {
    Write-Host "  [ERROR] Cài package thất bại! Xem log phía trên." -ForegroundColor Red
    exit 1
}
Write-Host "  [OK] Đã cài xong tất cả packages." -ForegroundColor Green

# ─────────────────────────────────────────────────────────────
# BƯỚC 5: Verify critical imports
# ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "[5/5] Kiểm tra các module quan trọng..." -ForegroundColor Yellow

$checkScript = @"
import sys
modules = ['fastapi', 'uvicorn', 'xgboost', 'optuna', 'aiogram', 'APScheduler', 'pandas', 'sklearn', 'sqlalchemy', 'httpx']
failed = []
for m in modules:
    try:
        __import__(m.lower().replace('apscheduler', 'apscheduler'))
        print(f'  [OK] {m}')
    except ImportError as e:
        print(f'  [FAIL] {m}: {e}')
        failed.append(m)
if failed:
    print(f'\nFailed: {failed}')
    sys.exit(1)
else:
    print('\nTat ca module OK!')
"@

& $venvPython -c $checkScript

if ($LASTEXITCODE -ne 0) {
    Write-Host "  [WARN] Một số module bị lỗi. Thử chạy lại hoặc cài thủ công." -ForegroundColor Yellow
} else {
    Write-Host "  [OK] Tất cả module hoạt động." -ForegroundColor Green
}

# ─────────────────────────────────────────────────────────────
# HOÀN THÀNH
# ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  SETUP HOÀN TẤT!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  Khởi động DinhSo Engine:" -ForegroundColor White
Write-Host "    .\start-backend.ps1" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Hoặc thủ công:" -ForegroundColor White
Write-Host "    .\.venv\Scripts\Activate.ps1" -ForegroundColor DarkGray
Write-Host "    python src\dinhso_engine.py" -ForegroundColor DarkGray
Write-Host ""
