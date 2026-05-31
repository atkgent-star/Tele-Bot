---
description: Auto-Update - Self-Update Mechanism from GitHub Releases
---

# /abi-update - ABI Framework Auto-Update

## 🎯 Mục Đích
Tự động kiểm tra và cập nhật ABI Framework lên phiên bản mới nhất từ GitHub mà không cần thủ công `git pull`.

**Inspired by**: AWF Framework's `/awf-update` (v4.0)

## 🔧 Cách Sử Dụng

```
/abi-update
/abi-update --check-only  # Chỉ kiểm tra, không update
/abi-update --force       # Force update (skip confirmation)
```

---

## 📋 Quy Trình Update

### Step 1: Check Current Version
```powershell
# Read from .brain file
$brain = Get-Content ".brain" | ConvertFrom-Json
$currentVersion = $brain.metadata.version  # e.g., "1.9.0"
```

### Step 2: Fetch Latest Release from GitHub

**API Endpoint**:
```
GET https://api.github.com/repos/[USER]/ABI-framework/releases/latest
```

**Response**:
```json
{
  "tag_name": "v1.10.0",
  "name": "v1.10.0 - AWF Integration",
  "body": "Release notes...",
  "assets": [
    {
      "name": "ABI-Framework-v1.10.0.zip",
      "browser_download_url": "https://github.com/.../v1.10.0/ABI-Framework-v1.10.0.zip"
    }
  ]
}
```

### Step 3: Compare Versions
```javascript
function compareVersions(current, latest) {
  // Remove 'v' prefix: "v1.9.0" → "1.9.0"
  const curr = current.replace(/^v/, '').split('.').map(Number);
  const lat = latest.replace(/^v/, '').split('.').map(Number);
  
  for (let i = 0; i < 3; i++) {
    if (lat[i] > curr[i]) return 1;  // Update available
    if (lat[i] < curr[i]) return -1; // Current is newer (dev version?)
  }
  return 0; // Same version
}
```

### Step 4: Show Changelog & Confirm
```
📦 ABI Framework Update Available!

Current Version: v1.9.0
Latest Version:  v1.10.0

📋 What's New:
──────────────────────────────────────
✨ Auto-Save Brain - Eternal Context System
🔄 Auto-Update Workflow
📦 Web-Based Installer
🐛 Security fixes

Full changelog: https://github.com/.../releases/v1.10.0

⚠️ This will:
  - Backup current installation
  - Download and replace ABI Framework files
  - Preserve your .brain and project files

Continue? (Y/n)
```

### Step 5: Backup Current Installation
```powershell
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupPath = "releases/backups/pre-update-v$currentVersion-$timestamp.zip"

# Backup critical files only (not node_modules)
Compress-Archive -Path @(
  "src/mcp-server/*",
  "src/figma-plugin/*",
  ".agent/workflows/*",
  "docs/*",
  "scripts/*",
  ".brain"
) -DestinationPath $backupPath

Write-Host "✅ Backup created: $backupPath"
```

### Step 6: Download Latest Release
```powershell
$downloadUrl = $release.assets[0].browser_download_url
$tempZip = "$env:TEMP\abi-framework-update.zip"

Write-Host "📥 Downloading v$latestVersion..."
Invoke-WebRequest -Uri $downloadUrl -OutFile $tempZip

# Verify download
if (-not (Test-Path $tempZip)) {
  throw "Download failed"
}
```

### Step 7: Extract & Replace
```powershell
$tempExtract = "$env:TEMP\abi-framework-extracted"

# Extract to temp
Expand-Archive -Path $tempZip -DestinationPath $tempExtract -Force

# Replace files (preserve .brain and user data)
$filesToReplace = @(
  "src/mcp-server/dist/*",
  "src/figma-plugin/*",
  ".agent/workflows/*",
  "scripts/*",
  "docs/*"
)

foreach ($pattern in $filesToReplace) {
  $source = Join-Path $tempExtract $pattern
  $dest = Join-Path (Get-Location) $pattern
  Copy-Item $source $dest -Recurse -Force
}

Write-Host "✅ Files updated"
```

### Step 8: Verify Installation
```powershell
# Check if critical files exist
$criticalFiles = @(
  "src/mcp-server/dist/index.js",
  "src/figma-plugin/manifest.json",
  ".agent/workflows/auto-save-brain.md"
)

foreach ($file in $criticalFiles) {
  if (-not (Test-Path $file)) {
    throw "Verification failed: Missing $file"
  }
}

Write-Host "✅ Verification passed"
```

### Step 9: Update .brain Version
```powershell
$brain.metadata.version = $latestVersion
$brain.metadata.last_updated = (Get-Date).ToUniversalTime().ToString("o")
$brain | ConvertTo-Json -Depth 10 | Set-Content ".brain"
```

### Step 10: Restart MCP Server (If Running)
```powershell
# Check if ABI MCP Server task is running
$task = Get-ScheduledTask -TaskName "ABI MCP Server" -ErrorAction SilentlyContinue

if ($task -and $task.State -eq "Running") {
  Write-Host "🔄 Restarting MCP Server..."
  Stop-ScheduledTask -TaskName "ABI MCP Server"
  Start-Sleep -Seconds 2
  Start-ScheduledTask -TaskName "ABI MCP Server"
  Write-Host "✅ MCP Server restarted"
}
```

---

## 🔙 Rollback Mechanism

If update fails at any step:

```powershell
function Rollback {
  param($backupPath, $reason)
  
  Write-Host "❌ Update failed: $reason"
  Write-Host "🔄 Rolling back..."
  
  # Extract backup
  Expand-Archive -Path $backupPath -DestinationPath "." -Force
  
  Write-Host "✅ Rollback complete. You are back on v$currentVersion"
  exit 1
}

# Usage
try {
  # ... update steps ...
} catch {
  Rollback -backupPath $backupPath -reason $_.Exception.Message
}
```

---

## ⚙️ Configuration

User can customize via `.brain` (optional):
```json
{
  "update_config": {
    "auto_check": false,
    "check_interval_days": 7,
    "allow_pre_release": false,
    "github_repo": "USER/ABI-framework"
  }
}
```

---

## 🧪 Testing

### Manual Test
```powershell
# Test on v1.9.0 → v1.10.0
1. Manually set .brain version to "1.9.0"
2. Run: /abi-update
3. Verify:
   - Changelog displayed correctly
   - Backup created
   - Files replaced
   - .brain version updated to "1.10.0"
   - MCP server restarted
```

### Edge Cases
- [ ] No internet connection → Show error
- [ ] GitHub API rate limit → Show retry message
- [ ] Already on latest → Show "Already up-to-date"
- [ ] Dev version (1.11.0-alpha) → Don't downgrade
- [ ] Corrupt download → Rollback automatically

---

## 🛠️ AI Agent Instructions

When user invokes `/abi-update`:

1. **Check GitHub API**:
   - URL: `https://api.github.com/repos/[USER]/ABI-framework/releases/latest`
   - Handle rate limits (403)
   - Handle network errors

2. **Parse Version**:
   - Current: from `.brain`
   - Latest: from API response `tag_name`

3. **Compare**:
   - If same → "Already up-to-date"
   - If current > latest → "You are on a dev version"
   - If latest > current → Proceed

4. **Show Changelog**:
   - Extract `body` from API response
   - Format nicely with emojis

5. **Confirm**:
   - Unless `--force` flag
   - Wait for user "Y/n"

6. **Execute Update**:
   - Backup → Download → Extract → Replace → Verify
   - If any step fails → Rollback

7. **Update Brain**:
   - Change `metadata.version`
   - Add to `decisions` array

8. **Restart Server**:
   - Only if auto-start is enabled

---

## 🔗 Related Commands

- `/save-brain`: Manual version lock
- `/version`: Show current version info

**Stay Up-to-Date Effortlessly! 🚀**

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Update | `—` (Script utility) | — |

**Nạp**: Workflow tự xử lý qua shell/script.

### 🚩 Red Flags
- Không hỏi confirm trước khi ghi đè (nếu thiếu `--force`)
- Ghi đè `.brain` làm mất history của người dùng
- Cập nhật fail nhưng im lặng không rollback

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "New version is out, I'll just unpack it" | Unpacking without backup risks bricking the workspace. Always backup first. |

### ✅ Verification Checklist
- [ ] Was the backup created successfully before replacing files?
- [ ] Did the update preserve the `.brain` historical data?
