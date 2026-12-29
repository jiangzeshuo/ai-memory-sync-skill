param(
    [switch]$WithDesktopShortcuts
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ScriptsDir = $PSScriptRoot
$StartupDir = [Environment]::GetFolderPath("Startup")
$DesktopDir = [Environment]::GetFolderPath("Desktop")

$pyCmd = Get-Command pythonw -ErrorAction SilentlyContinue
if ($pyCmd) {
    $pythonw = $pyCmd.Source
} else {
    $pyExe = (Get-Command python -ErrorAction SilentlyContinue).Source
    if ($pyExe) {
        $candidate = Join-Path (Split-Path -Parent $pyExe) "pythonw.exe"
        $pythonw = if (Test-Path $candidate) { $candidate } else { $pyExe }
    } else {
        throw "Python executable not found in PATH."
    }
}

$ws = New-Object -ComObject WScript.Shell

# 1. EverOS background startup shortcut
$everosStartup = Join-Path $StartupDir "EverOSServer.lnk"
$sc1 = $ws.CreateShortcut($everosStartup)
$sc1.TargetPath = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$sc1.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ScriptsDir\start_everos.ps1`""
$sc1.WorkingDirectory = $RepoRoot
$sc1.WindowStyle = 7
$sc1.Save()

# 2. Web Control Panel windowless startup shortcut
$panelStartup = Join-Path $StartupDir "AISyncControlPanel.lnk"
$sc2 = $ws.CreateShortcut($panelStartup)
$sc2.TargetPath = $pythonw
$sc2.Arguments = "`"$ScriptsDir\control_panel_server.py`""
$sc2.WorkingDirectory = $ScriptsDir
$sc2.Save()

# 3. Antigravity config + snapshot login sync shortcut
$syncStartup = Join-Path $StartupDir "AntigravityConfigSync.lnk"
$sc3 = $ws.CreateShortcut($syncStartup)
$sc3.TargetPath = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$sc3.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ScriptsDir\sync_antigravity.ps1`" -Mode sync -Scope all"
$sc3.WorkingDirectory = $RepoRoot
$sc3.WindowStyle = 7
$sc3.Save()

Write-Host "[OK] Startup shortcuts created in: $StartupDir"

if ($WithDesktopShortcuts) {
    $d1 = Join-Path $DesktopDir "Start EverOS.lnk"
    $sd1 = $ws.CreateShortcut($d1)
    $sd1.TargetPath = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    $sd1.Arguments = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$ScriptsDir\start_everos.ps1`""
    $sd1.WorkingDirectory = $RepoRoot
    $sd1.Save()

    $d2 = Join-Path $DesktopDir "Sync Antigravity.lnk"
    $sd2 = $ws.CreateShortcut($d2)
    $sd2.TargetPath = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    $sd2.Arguments = "-NoExit -NoProfile -ExecutionPolicy Bypass -File `"$ScriptsDir\sync_antigravity.ps1`" -Mode sync -Scope all"
    $sd2.WorkingDirectory = $RepoRoot
    $sd2.Save()
    Write-Host "[OK] Desktop shortcuts created in: $DesktopDir"
}
