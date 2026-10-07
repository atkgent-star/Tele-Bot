# ============================================================
#  DinhSo Engine — Smart Start Script v2
#  Tinh nang AUTO-PATCH: Sua pyvenv.cfg bi loi do Drive sync
#  ma KHONG can rebuild toan bo .venv (nhanh hon 100 lan)
#  Usage: .\start-backend.ps1
# ============================================================

$ErrorActionPreference = "Continue"
$ProjectRoot = $PSScriptRoot

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  DinhSo Engine - Smart Launcher v2" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$venvPath     = Join-Path $ProjectRoot ".venv"
$venvPython   = Join-Path $venvPath "Scripts\python.exe"
$venvCfg      = Join-Path $venvPath "pyvenv.cfg"
$engineScript = Join-Path $ProjectRoot "src\dinhso_engine.py"

# ----- HELPER: Tim Python kha dung tren may hien tai -----
function Find-PythonExe {
    foreach ($candidate in @("python", "python3", "py")) {
        try {
            $ver = & $candidate --version 2>&1
            if ($ver -match "Python 3\.") {
                $resolved = (Get-Command $candidate -ErrorAction SilentlyContinue).Source
                if ($resolved -and (Test-Path $resolved)) { return $resolved }
            }
        } catch {}
    }
    return $null
}

# ----- HELPER: Patch pyvenv.cfg ve dung Python cua may hien tai -----
# Nhanh hon rebuild .venv 100 lan - chi sua 2 dong text
function Repair-VenvConfig {
    param([string]$PythonExe)
    $pyHome = Split-Path $PythonExe -Parent
    Write-Host "  [AUTO-PATCH] Dang va pyvenv.cfg ve Python cua may nay..." -ForegroundColor Yellow
    Write-Host "  [AUTO-PATCH] Python: $PythonExe" -ForegroundColor DarkGray

    # Go read-only neu co (Drive sync doi khi giu co)
    try { Set-ItemProperty -Path $venvCfg -Name IsReadOnly -Value $false -ErrorAction SilentlyContinue } catch {}

    $content = "home = $pyHome`r`ninclude-system-site-packages = false`r`nversion = 3.13.2`r`nexecutable = $PythonExe`r`ncommand = $PythonExe -m venv $venvPath`r`n"
    [System.IO.File]::WriteAllText($venvCfg, $content)

    # Khoa lai Read-Only de chong Drive sync ghi de lan sau
    try { Set-ItemProperty -Path $venvCfg -Name IsReadOnly -Value $true -ErrorAction SilentlyContinue } catch {}

    Write-Host "  [AUTO-PATCH] OK - pyvenv.cfg da duoc va." -ForegroundColor Green
    Write-Host "  [AUTO-PATCH] File khoa Read-Only de chong Drive overwrite." -ForegroundColor Green
}

# ----- KIEM TRA .VENV - Uu tien auto-patch thay vi full setup -----
$venvBroken = $false

if (-not (Test-Path $venvCfg)) {
    Write-Host "  [WARN] Khong tim thay .venv - can chay setup truoc." -ForegroundColor Yellow
    $venvBroken = $true
} else {
    $cfgContent = Get-Content $venvCfg -Raw
    $homePath = $null
    if ($cfgContent -match "home\s*=\s*(.+)") { $homePath = $matches[1].Trim() }

    $homeValid = $homePath -and (Test-Path $homePath)

    if (-not $homeValid) {
        Write-Host "  [WARN] pyvenv.cfg bi Drive Sync ghi de (path may khac):" -ForegroundColor Yellow
        Write-Host "         $homePath" -ForegroundColor DarkGray

        $sysPhon = Find-PythonExe
        if ($sysPhon) {
            $fastApiPath = Join-Path $venvPath "Lib\site-packages\fastapi"
            if (Test-Path $fastApiPath) {
                Repair-VenvConfig -PythonExe $sysPhon
                try {
                    $testVer = & $venvPython --version 2>&1
                    if ($testVer -match "Python") {
                        Write-Host "  [OK] Venv hoat dong sau khi va!" -ForegroundColor Green
                        $venvBroken = $false
                    } else { $venvBroken = $true }
                } catch { $venvBroken = $true }
            } else {
                Write-Host "  [WARN] .venv thieu packages, can full setup..." -ForegroundColor Yellow
                $venvBroken = $true
            }
        } else {
            Write-Host "  [WARN] Khong tim thay Python tren may nay!" -ForegroundColor Red
            $venvBroken = $true
        }
    } else {
        try {
            $testVer = & $venvPython --version 2>&1
            if (-not ($testVer -match "Python")) { $venvBroken = $true }
        } catch { $venvBroken = $true }
        # Dam bao pyvenv.cfg luon duoc khoa Read-Only
        try { Set-ItemProperty -Path $venvCfg -Name IsReadOnly -Value $true -ErrorAction SilentlyContinue } catch {}
    }
}

# ----- FALLBACK: Full setup neu can -----
if ($venvBroken) {
    Write-Host "  [FALLBACK] Chay full setup (lan dau cai dat hoac .venv hong)..." -ForegroundColor Yellow
    Write-Host ""
    $setupScript = Join-Path $ProjectRoot "setup-new-machine.ps1"
    if (Test-Path $setupScript) {
        & $setupScript
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  [ERROR] Setup that bai! Xem log phia tren." -ForegroundColor Red
            exit 1
        }
        try { Set-ItemProperty -Path $venvCfg -Name IsReadOnly -Value $true -ErrorAction SilentlyContinue } catch {}
    } else {
        Write-Host "  [ERROR] Khong tim thay setup-new-machine.ps1!" -ForegroundColor Red
        exit 1
    }
    Write-Host ""
}

# ----- KIEM TRA ENGINE SCRIPT -----
if (-not (Test-Path $engineScript)) {
    Write-Host "  [ERROR] Khong tim thay src\dinhso_engine.py!" -ForegroundColor Red
    exit 1
}

# ----- KIEM TRA PORT 8888 -----
$portCheck = Get-NetTCPConnection -LocalPort 8888 -ErrorAction SilentlyContinue
if ($portCheck) {
    Write-Host "  [WARN] Port 8888 dang duoc su dung!" -ForegroundColor Yellow
    $killOld = Read-Host "  Kill process cu va khoi dong lai? (y/n)"
    if ($killOld -eq "y" -or $killOld -eq "Y") {
        $portCheck | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Seconds 1
        Write-Host "  [OK] Da kill process cu tren port 8888." -ForegroundColor Green
    } else {
        Write-Host "  Huy khoi dong." -ForegroundColor Gray
        exit 0
    }
}

# ----- KHOI DONG ENGINE -----
Write-Host ""
Write-Host "  [START] Khoi dong DinhSo Engine..." -ForegroundColor Green
Write-Host "  URL:    http://localhost:8888" -ForegroundColor Cyan
Write-Host "  Log:    dinhso_engine.log" -ForegroundColor DarkGray
Write-Host ""
Write-Host "  Nhan Ctrl+C de dung." -ForegroundColor DarkGray
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

Set-Location $ProjectRoot
& $venvPython "src\dinhso_engine.py"
