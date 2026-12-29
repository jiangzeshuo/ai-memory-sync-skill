$Host.UI.RawUI.WindowTitle = "EverOS Memory Server (127.0.0.1:8000)"

# Clean IPv6 bracket entries from NO_PROXY that break httpx on Windows
$env:NO_PROXY = "localhost,127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
$env:no_proxy = $env:NO_PROXY

$RepoRoot = Split-Path -Parent $PSScriptRoot
$EverosRoot = if ($env:EVEROS_ROOT) { $env:EVEROS_ROOT } else { Join-Path $RepoRoot "everos_data" }

$everosCmd = Get-Command everos -ErrorAction SilentlyContinue
if ($everosCmd) {
    $everosExe = $everosCmd.Source
} else {
    $everosExe = Get-ChildItem "$env:APPDATA\Python","$env:LOCALAPPDATA\Programs\Python","C:\Python*" -Filter "everos.exe" -Recurse -Depth 3 -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
}

if (-not $everosExe) {
    Write-Error "everos.exe not found. Install via: pip install -U everos"
    exit 1
}

try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
    if ($h.status -eq "ok") {
        Write-Host "[OK] EverOS is already running (PID: $($h.pid), Version: $($h.version))."
        exit 0
    }
} catch {}

Write-Host "Starting EverOS server..."
Write-Host "Root:     $EverosRoot"
Write-Host "Health:   http://127.0.0.1:8000/health"
Write-Host "API Docs: http://127.0.0.1:8000/docs"
& $everosExe server start --root $EverosRoot
