# ======================================================================
# ABI-Framework (Antigravity + BMAD Integration) - Windows Installer
# ======================================================================
# Version: 2.4.0
# Description: Installs ABI-Framework workflows globally for AI agents
# ======================================================================

Write-Host ""
Write-Host "=====================================" -ForegroundColor Cyan
Write-Host "  ABI-Framework Installer v2.4.0" -ForegroundColor Cyan
Write-Host "  Antigravity + BMAD Integration" -ForegroundColor Cyan
Write-Host "=====================================" -ForegroundColor Cyan
Write-Host ""

# Configuration
$GLOBAL_WORKFLOWS_DIR = "$env:USERPROFILE\.gemini\antigravity\global_workflows"
$GEMINI_CONFIG_FILE = "$env:USERPROFILE\.gemini\GEMINI.md"
$FRAMEWORK_SOURCE = "$PSScriptRoot\.agent\workflows"

# Step 1: Create global workflows directory
Write-Host "[1/4] Creating global workflows directory..." -ForegroundColor Yellow
if (!(Test-Path $GLOBAL_WORKFLOWS_DIR)) {
    New-Item -ItemType Directory -Force -Path $GLOBAL_WORKFLOWS_DIR | Out-Null
    Write-Host "  [OK] Created: $GLOBAL_WORKFLOWS_DIR" -ForegroundColor Green
}
else {
    Write-Host "  [OK] Directory already exists" -ForegroundColor Green
}

# Step 2: Copy workflows
Write-Host ""
Write-Host "[2/4] Installing workflows..." -ForegroundColor Yellow

if (Test-Path $FRAMEWORK_SOURCE) {
    Copy-Item -Path "$FRAMEWORK_SOURCE\*" -Destination "$GLOBAL_WORKFLOWS_DIR\" -Force -Recurse
    Write-Host "  [OK] All workflows installed to global directory" -ForegroundColor Green
}
else {
    Write-Host "  [ERROR] Source workflows not found at $FRAMEWORK_SOURCE" -ForegroundColor Red
    exit 1
}

# Step 3: Create/Update GEMINI.md
Write-Host ""
Write-Host "[3/4] Configuring GEMINI.md global rules..." -ForegroundColor Yellow

$SOURCE_GEMINI = "$PSScriptRoot\GEMINI.md"
if (Test-Path $SOURCE_GEMINI) {
    $GEMINI_CONTENT = Get-Content $SOURCE_GEMINI -Raw
}
else {
    Write-Host "  [ERROR] GEMINI.md not found at $SOURCE_GEMINI" -ForegroundColor Red
    exit 1
}

# Write or replace GEMINI.md
Set-Content -Path $GEMINI_CONFIG_FILE -Value $GEMINI_CONTENT
Write-Host "  [OK] Updated global GEMINI.md with v2.4 rules" -ForegroundColor Green

# Step 4: Verify installation
Write-Host ""
Write-Host "[4/4] Verifying installation..." -ForegroundColor Yellow

$workflowCount = (Get-ChildItem -Path $GLOBAL_WORKFLOWS_DIR -Filter "*.md").Count
if ($workflowCount -ge 30) {
    Write-Host "  [OK] Found $workflowCount workflows installed" -ForegroundColor Green
}
else {
    Write-Host "  [Warning] Expected >30 workflows (v2.4), found $workflowCount" -ForegroundColor Red
}

# Success message
Write-Host ""
Write-Host "=====================================" -ForegroundColor Green
Write-Host "  Installation Complete!" -ForegroundColor Green
Write-Host "=====================================" -ForegroundColor Green
Write-Host ""
Write-Host "ABI Framework v2.4 is now active globally." -ForegroundColor Cyan
Write-Host ""

Set-Location $PSScriptRoot
