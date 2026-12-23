$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Script = Join-Path $Root 'run_daily.bat'
if (-not (Test-Path $Script)) { throw 'run_daily.bat missing' }
$Action = New-ScheduledTaskAction -Execute "$env:ComSpec" -Argument ('/d /c ""' + $Script + '""') -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -Daily -At 8:30AM
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$Principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive
Register-ScheduledTask -TaskName 'FinWorld V1.1 Daily ETF Research' -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Force
Write-Host 'Task enabled at 08:30 local PC time when logged in. No paper order or API key used.'
