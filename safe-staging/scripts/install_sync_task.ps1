# Opt-in only. Staged allowlisted files only; no live client folder or auto-elevation.
param([Parameter(Mandatory=$true)][string]$Job,
      [string]$TaskName='AI-Memory-Sync-Staging',
      [switch]$Apply)
$ErrorActionPreference='Stop'
$jobPath=(Resolve-Path -LiteralPath $Job).Path
$scriptPath=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'run_job.py')).Path
$py=(Get-Command python -CommandType Application -ErrorAction Stop).Source
if ($TaskName -notmatch '^[A-Za-z0-9_-]{1,64}$') { throw 'Invalid task name.' }
if ($jobPath.Contains('"') -or $scriptPath.Contains('"')) { throw 'Invalid path.' }
& $py -X utf8 $scriptPath --job $jobPath
if ($LASTEXITCODE -ne 0) { throw 'Dry-run failed; no task registered.' }
if (-not $Apply) { Write-Output 'Preview only. Re-run with -Apply to register hourly task.'; return }
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) { throw 'Task already exists; refusing replacement.' }
$arguments='-X utf8 "'+$scriptPath+'" --job "'+$jobPath+'" --apply'
$action=New-ScheduledTaskAction -Execute $py -Argument $arguments -WorkingDirectory $PSScriptRoot
$trigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddHours(1) -RepetitionInterval (New-TimeSpan -Hours 1)
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description 'Explicitly approved AI memory staging, no live-profile sync' -RunLevel Limited
