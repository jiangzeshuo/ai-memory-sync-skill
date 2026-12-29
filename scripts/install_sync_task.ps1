# Run in Administrator PowerShell to register the hourly Antigravity config + snapshot task.
$scriptPath = Join-Path $PSScriptRoot "sync_antigravity.ps1"
$taskCmd = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`" -Mode sync -Scope all"

foreach ($old in @("SyncAntigravityToAiMemory", "AntigravityConfigSync")) {
    schtasks /Delete /F /TN $old 2>$null | Out-Null
}

schtasks /Create /F /SC HOURLY /TN "AntigravitySync" /TR $taskCmd
if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Hourly task 'AntigravitySync' registered."
} else {
    Write-Error "Failed to register scheduled task. Please run PowerShell as Administrator."
}
