# Rollback to M4 Script
# This script reverts the project to the pre-A_Allocator state.

Write-Host "========================================"
Write-Host "   ROLLBACK SCRIPT - RESTORE M4 META    "
Write-Host "========================================"

$archiveDir = "cache/models/archive"

# 1. Restore M4 pkl model
if (Test-Path "$archiveDir/m4_meta_evolution.pkl") {
    Copy-Item -Path "$archiveDir/m4_meta_evolution.pkl" -Destination "cache/models/" -Force
    Write-Host "[OK] Restored m4_meta_evolution.pkl"
} else {
    Write-Host "[WARN] m4_meta_evolution.pkl not found in archive."
}

# 2. Revert .bak files
Get-ChildItem -Path $archiveDir -Filter "*.bak_*" | ForEach-Object {
    # Move back to their original locations based on name.
    # Note: Since we don't store original path in archive, we might just put them in src/
    # This is a basic rollback, for code changes, use Git!
    Write-Host "[INFO] Found backup file: $($_.Name). Please restore manually if needed."
}

Write-Host ""
Write-Host "CRITICAL:"
Write-Host "This script only restores the .pkl file."
Write-Host "To rollback the code changes from A_Allocator to M4, please use git:"
Write-Host "  git reset --hard HEAD"
Write-Host "or manually checkout the modified files."
Write-Host "========================================"
