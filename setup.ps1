# ABI Framework v2.4.0 - Automated Setup Script
# Run this with: .\setup.ps1

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  ABI Framework v2.4.0 - Setup Assistant  " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Check prerequisites
Write-Host "[1/6] Checking prerequisites..." -ForegroundColor Yellow

# Check Node.js
try {
    $nodeVersion = node -v
    Write-Host "  [OK] Node.js detected: $nodeVersion" -ForegroundColor Green
} catch {
    Write-Host "  [ERROR] Node.js not found! Please install from https://nodejs.org/" -ForegroundColor Red
    exit 1
}

# Check npm
try {
    $npmVersion = npm -v
    Write-Host "  [OK] npm detected: $npmVersion" -ForegroundColor Green
} catch {
    Write-Host "  [ERROR] npm not found!" -ForegroundColor Red
    exit 1
}

# Step 2: Install MCP Server dependencies
Write-Host ""
Write-Host "[2/6] Installing MCP Server dependencies..." -ForegroundColor Yellow
Set-Location "$PSScriptRoot\src\mcp-server"
npm install
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [ERROR] Failed to install MCP Server dependencies" -ForegroundColor Red
    exit 1
}
Write-Host "  [OK] MCP Server dependencies installed" -ForegroundColor Green

# Step 3: Install Figma Plugin dependencies
Write-Host ""
Write-Host "[3/6] Installing Figma Plugin dependencies..." -ForegroundColor Yellow
Set-Location "$PSScriptRoot\src\figma-plugin"
npm install
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [ERROR] Failed to install Figma Plugin dependencies" -ForegroundColor Red
    exit 1
}
Write-Host "  [OK] Figma Plugin dependencies installed" -ForegroundColor Green

# Step 4: Build Figma Plugin
Write-Host ""
Write-Host "[4/6] Building Figma Plugin..." -ForegroundColor Yellow
npm run build
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [ERROR] Failed to build Figma Plugin" -ForegroundColor Red
    exit 1
}
Write-Host "  [OK] Figma Plugin built successfully" -ForegroundColor Green

# Step 5: Create MCP Config Template
Write-Host ""
Write-Host "[5/6] Creating Cursor MCP configuration..." -ForegroundColor Yellow

$mcpConfigPath = "$PSScriptRoot\cursor-mcp-config.json"
$absolutePath = (Resolve-Path "$PSScriptRoot\src\mcp-server\index.ts").Path

$mcpConfig = @{
    mcp = @{
        servers = @{
            "abi-figma-bridge" = @{
                command = "npx"
                args = @("tsx", $absolutePath)
                env = @{}
            }
        }
    }
} | ConvertTo-Json -Depth 10

$mcpConfig | Out-File -FilePath $mcpConfigPath -Encoding UTF8
Write-Host "  [OK] MCP config created: cursor-mcp-config.json" -ForegroundColor Green

# Step 6: Summary
Write-Host ""
Write-Host "[6/6] Installation Summary" -ForegroundColor Yellow
Write-Host ""
Write-Host "  [OK] MCP Server: Ready" -ForegroundColor Green
Write-Host "  [OK] Figma Plugin: Built" -ForegroundColor Green
Write-Host "  [OK] Config File: cursor-mcp-config.json" -ForegroundColor Green
Write-Host ""

# Next steps
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  Next Steps:" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "1. Configure Cursor IDE:" -ForegroundColor White
Write-Host "   - Open Cursor Settings (JSON)" -ForegroundColor Gray
Write-Host "   - Copy content from: cursor-mcp-config.json" -ForegroundColor Gray
Write-Host "   - Restart Cursor" -ForegroundColor Gray
Write-Host ""
Write-Host "2. Install Figma Plugin:" -ForegroundColor White
Write-Host "   - Open Figma Desktop App" -ForegroundColor Gray
Write-Host "   - Right-click -> Plugins -> Development -> Import plugin..." -ForegroundColor Gray
Write-Host "   - Select: src\figma-plugin\manifest.json" -ForegroundColor Gray
Write-Host ""
Write-Host "3. Test the connection:" -ForegroundColor White
Write-Host "   - Start MCP Server: cd src\mcp-server && npm start" -ForegroundColor Gray
Write-Host "   - Run Figma Plugin: ABI Bridge (MCP)" -ForegroundColor Gray
Write-Host "   - Look for 'Connected' status" -ForegroundColor Gray
Write-Host ""
Write-Host "For detailed instructions, see: SETUP.md" -ForegroundColor Yellow
Write-Host ""
Write-Host "Setup complete!" -ForegroundColor Green

Set-Location $PSScriptRoot
