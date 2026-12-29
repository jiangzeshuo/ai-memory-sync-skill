# Explicit private local root; foreground, no automatic service or credentials.
param([Parameter(Mandatory=$true)][string]$LocalRoot)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $LocalRoot).Path
if (-not (Test-Path -LiteralPath (Join-Path $root 'everos.toml') -PathType Leaf)) {
    throw 'Initialize this private root with everos init --root first.'
}
$everos = Get-Command everos -CommandType Application -ErrorAction Stop
# Refuse any listener: /health alone does not prove identity/root.
$tcp = New-Object System.Net.Sockets.TcpClient
try {
    $occupied = $tcp.ConnectAsync('127.0.0.1',8000).Wait(1000) -and $tcp.Connected
} catch { $occupied = $false } finally { $tcp.Dispose() }
if ($occupied) { throw 'Port 8000 occupied; confirm service and root manually. No process stopped.' }
$env:EVEROS_ROOT = $root
$env:EVEROS_API__HOST = '127.0.0.1'
$env:EVEROS_API__PORT = '8000'
$env:NO_PROXY = 'localhost,127.0.0.1'
$env:no_proxy = $env:NO_PROXY
& $everos.Source server start --root $root
if ($LASTEXITCODE -ne 0) { throw 'EverOS did not start successfully.' }
