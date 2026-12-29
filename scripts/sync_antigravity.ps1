param(
    [ValidateSet("sync", "push", "pull")]
    [string]$Mode = "sync",

    [ValidateSet("all", "config", "history")]
    [string]$Scope = "all"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$SyncRoot = Join-Path $RepoRoot "gemini_sync"
$SnapshotsRoot = Join-Path $SyncRoot "snapshots"
$HostSnapshotDir = Join-Path $SnapshotsRoot $env:COMPUTERNAME
$GeminiRoot = Join-Path $env:USERPROFILE ".gemini"

function Invoke-Robocopy {
    param(
        [string]$Source,
        [string]$Destination,
        [string[]]$ExtraArgs = @()
    )

    if (-not (Test-Path $Source)) {
        Write-Host "[SKIP] Source not found: $Source"
        return
    }

    if (-not (Test-Path $Destination)) {
        New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    }

    $argsList = @($Source, $Destination) + $ExtraArgs + @("/R:1", "/W:1", "/NFL", "/NDL", "/NJH", "/NJS")
    & robocopy @argsList | Out-Null
    $rc = $LASTEXITCODE
    if ($rc -ge 8) {
        throw "robocopy failed ($rc): $Source -> $Destination"
    }
    $global:LASTEXITCODE = 0
}

function Get-PythonExe {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { return $py.Source }
    $fallback = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python","C:\Python*" -Filter "python.exe" -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
    if ($fallback) { return $fallback }
    throw "Python executable not found in PATH."
}

function Backup-SqliteSnapshot {
    param(
        [string]$SourceDb,
        [string]$DestDb
    )

    if (-not (Test-Path $SourceDb)) {
        Write-Host "[SKIP] SQLite DB not found: $SourceDb"
        return 0
    }

    $destDir = Split-Path -Parent $DestDb
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    }

    $tmpDb = "$DestDb.tmp_backup"
    if (Test-Path $tmpDb) {
        Remove-Item -Path $tmpDb -Force
    }

    $pyExe = Get-PythonExe
    $pyScript = @'
import sqlite3, sys
src_path, dst_path = sys.argv[1], sys.argv[2]
src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True, timeout=15)
dst = sqlite3.connect(dst_path, timeout=15)
with dst:
    src.backup(dst)
integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
cnt = dst.execute("SELECT count(*) FROM conversation_summaries").fetchone()[0]
src.close()
dst.close()
if integrity != "ok":
    raise RuntimeError(f"integrity_check failed: {integrity}")
print(cnt)
'@
    $cnt = ($pyScript | & $pyExe - $SourceDb $tmpDb) | Select-Object -Last 1
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $tmpDb)) {
        throw "sqlite3 backup failed for $SourceDb"
    }
    $global:LASTEXITCODE = 0
    Move-Item -Path $tmpDb -Destination $DestDb -Force
    return [int]$cnt
}

function Merge-McpConfigs {
    param(
        [string]$LocalMcpPath,
        [string]$RemoteMcpPath,
        [string]$Direction
    )

    $pyExe = Get-PythonExe
    $pyScript = @'
import json, os, re, shutil, sys

local_path, remote_path, direction = sys.argv[1], sys.argv[2], sys.argv[3]
DRIVE_RE = re.compile(r"[A-Za-z]:[\\/]")

def load_mcp(p):
    if not os.path.exists(p):
        return {"mcpServers": {}}
    with open(p, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("mcpServers"), dict):
        data["mcpServers"] = {}
    return data

def has_drive_path(cfg):
    return bool(DRIVE_RE.search(json.dumps(cfg, ensure_ascii=False)))

def save_mcp(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p):
        shutil.copy2(p, p + ".pre_sync.bak")
    raw = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    json.loads(raw)
    with open(p, "w", encoding="utf-8") as f:
        f.write(raw)

local_data = load_mcp(local_path)
remote_data = load_mcp(remote_path)
local_srv = local_data["mcpServers"]
remote_srv = remote_data["mcpServers"]

added_to_local = []
added_to_remote = []
skipped_local_drive = []

if direction in ("sync", "pull"):
    for k, v in remote_srv.items():
        if k not in local_srv:
            local_srv[k] = v
            added_to_local.append(k)
    if direction == "pull":
        save_mcp(local_path, local_data)

if direction in ("sync", "push"):
    for k, v in local_srv.items():
        if k not in remote_srv:
            if has_drive_path(v):
                skipped_local_drive.append(k)
            else:
                remote_srv[k] = v
                added_to_remote.append(k)
    if direction == "sync":
        save_mcp(local_path, local_data)
    save_mcp(remote_path, remote_data)

print(f"[MCP] local_keys={list(local_srv.keys())} remote_keys={list(remote_srv.keys())} +local={added_to_local} +remote={added_to_remote} skipped_drive={skipped_local_drive}")
'@
    $pyScript | & $pyExe - $LocalMcpPath $RemoteMcpPath $Direction
    if ($LASTEXITCODE -ne 0) {
        throw "MCP merge failed ($Direction)"
    }
    $global:LASTEXITCODE = 0
}

function Export-HostSnapshot {
    param(
        [string]$LocalAgyRoot,
        [string]$TargetDir
    )

    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null

    $convSrc = Join-Path $LocalAgyRoot "conversations"
    $convDst = Join-Path $TargetDir "conversations"
    Invoke-Robocopy -Source $convSrc -Destination $convDst -ExtraArgs @("/E", "/XO")

    $brainSrc = Join-Path $LocalAgyRoot "brain"
    $brainDst = Join-Path $TargetDir "brain"
    Invoke-Robocopy -Source $brainSrc -Destination $brainDst -ExtraArgs @("/E", "/XO", "/XD", "tasks", ".system_generated")

    $dbSrc = Join-Path $LocalAgyRoot "conversation_summaries.db"
    $dbDst = Join-Path $TargetDir "conversation_summaries.db"
    $convCount = Backup-SqliteSnapshot -SourceDb $dbSrc -DestDb $dbDst

    $snapManifest = @{
        host               = $env:COMPUTERNAME
        user               = $env:USERNAME
        synced_at          = (Get-Date -Format "yyyy-MM-ddTHH:mm:ssK")
        conversation_count = $convCount
        mode               = "read_only_snapshot"
    } | ConvertTo-Json -Depth 3
    $snapManifestPath = Join-Path $TargetDir "snapshot_manifest.json"
    [System.IO.File]::WriteAllText($snapManifestPath, $snapManifest, [System.Text.UTF8Encoding]::new($false))
    Write-Host "[SNAPSHOT] Exported $convCount conversations -> $TargetDir"
}

$LocalConfigDir = Join-Path $GeminiRoot "config"
$RemoteConfigDir = Join-Path $SyncRoot "config"
$LocalMcp = Join-Path $LocalConfigDir "mcp_config.json"
$RemoteMcp = Join-Path $RemoteConfigDir "mcp_config.json"
$LocalMcpDir = Join-Path $GeminiRoot "antigravity\mcp"
$RemoteMcpDir = Join-Path $SyncRoot "mcp"
$AgyRoot = Join-Path $GeminiRoot "antigravity"

New-Item -ItemType Directory -Force -Path $SyncRoot | Out-Null

if ($Scope -eq "all" -or $Scope -eq "config") {
    $cfgExclude = @("/E", "/XO", "/XD", "node_modules", "sidecars", "/XF", "*.lock", ".migrated", "remote_plugin_sync_state.json", "mcp_config.json", "mcp_config.json.backup", "*.pre_sync.bak")
    if ($Mode -eq "sync") {
        Invoke-Robocopy -Source $LocalConfigDir -Destination $RemoteConfigDir -ExtraArgs $cfgExclude
        Invoke-Robocopy -Source $RemoteConfigDir -Destination $LocalConfigDir -ExtraArgs $cfgExclude
        Invoke-Robocopy -Source $LocalMcpDir -Destination $RemoteMcpDir -ExtraArgs @("/E", "/XO")
        Invoke-Robocopy -Source $RemoteMcpDir -Destination $LocalMcpDir -ExtraArgs @("/E", "/XO")
        Merge-McpConfigs -LocalMcpPath $LocalMcp -RemoteMcpPath $RemoteMcp -Direction "sync"
    } elseif ($Mode -eq "push") {
        Invoke-Robocopy -Source $LocalConfigDir -Destination $RemoteConfigDir -ExtraArgs $cfgExclude
        Invoke-Robocopy -Source $LocalMcpDir -Destination $RemoteMcpDir -ExtraArgs @("/E", "/XO")
        Merge-McpConfigs -LocalMcpPath $LocalMcp -RemoteMcpPath $RemoteMcp -Direction "push"
    } else {
        Invoke-Robocopy -Source $RemoteConfigDir -Destination $LocalConfigDir -ExtraArgs $cfgExclude
        Invoke-Robocopy -Source $RemoteMcpDir -Destination $LocalMcpDir -ExtraArgs @("/E", "/XO")
        Merge-McpConfigs -LocalMcpPath $LocalMcp -RemoteMcpPath $RemoteMcp -Direction "pull"
    }
}

if ($Scope -eq "all" -or $Scope -eq "history") {
    if ($Mode -eq "pull") {
        Write-Host "[INFO] Read-only snapshot mode: history is never pulled into local ~/.gemini/."
        Write-Host "[INFO] Query other machines via: python scripts\query_snapshots.py --days 3"
    } else {
        Export-HostSnapshot -LocalAgyRoot $AgyRoot -TargetDir $HostSnapshotDir
    }
}

$manifest = @{
    source_host    = $env:COMPUTERNAME
    source_user    = $env:USERNAME
    synced_at      = (Get-Date -Format "yyyy-MM-ddTHH:mm:ssK")
    mode           = $Mode
    scope          = $Scope
    history_policy = "per_host_read_only_snapshot"
} | ConvertTo-Json -Depth 3

$manifestPath = Join-Path $SyncRoot "sync_manifest.json"
[System.IO.File]::WriteAllText($manifestPath, $manifest, [System.Text.UTF8Encoding]::new($false))
Write-Host "[OK] Antigravity $Mode ($Scope) completed on $env:COMPUTERNAME."
