$ErrorActionPreference = "Stop"

$RepoPath = Split-Path -Parent $PSScriptRoot
$HostTag  = $env:COMPUTERNAME
$TimeTag  = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

Set-Location $RepoPath

$dirty = git status --porcelain
if ($dirty) {
    git add -A
    git commit -m "auto-sync($HostTag): $TimeTag"
}

git rev-parse --verify HEAD 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "No commits yet; nothing to push."
    exit 0
}

$remotes = git remote
if ($remotes -notcontains "origin") {
    Write-Warning "Git remote 'origin' is not configured. Add it via: git remote add origin <REPO_URL>"
    exit 0
}

$branch = (git rev-parse --abbrev-ref HEAD).Trim()
$remoteBranch = git ls-remote --heads origin $branch 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Failed to reach remote 'origin'. Check SSH key permissions or network."
    exit 1
}

if ($remoteBranch) {
    git pull --rebase origin $branch
    if ($LASTEXITCODE -ne 0) {
        git rebase --abort 2>$null
        $backupBranch = "conflict-$HostTag-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
        git checkout -b $backupBranch
        git push -u origin $backupBranch
        git checkout $branch
        Write-Warning "Sync conflict detected. Local commits backed up to remote branch: $backupBranch"
        exit 1
    }
}

git push -u origin $branch
Write-Host "Synced hub to GitHub (origin/$branch) from $HostTag at $TimeTag."
