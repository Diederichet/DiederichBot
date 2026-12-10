# Run hosting actions from an elevated PowerShell. Logs can be read with ordinary access.
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)]
    [ValidateSet('Install', 'Start', 'Stop', 'Restart', 'Status', 'Logs', 'Update', 'Uninstall')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$TaskName = 'DiederichBot'
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Runtime = Join-Path $Root 'runtime'
$StopFile = Join-Path $Runtime 'stop.request'

function Start-BotTask {
    $Task = Get-ScheduledTask -TaskName $TaskName
    if ($Task.State -eq 'Running') { return }
    if (Test-Path -LiteralPath $StopFile) { Remove-Item -LiteralPath $StopFile }
    Start-ScheduledTask -TaskName $TaskName
}

function Stop-BotTask {
    $Task = Get-ScheduledTask -TaskName $TaskName
    if ($Task.State -in 'Running', 'Queued') {
        New-Item -Path $StopFile -ItemType File -Force | Out-Null
        $Deadline = (Get-Date).AddSeconds(50)
        while ((Get-ScheduledTask -TaskName $TaskName).State -in 'Running', 'Queued') {
            if ((Get-Date) -ge $Deadline) {
                throw 'The task did not stop. Inspect runtime\logs\supervisor.log and Task Scheduler.'
            }
            Start-Sleep -Milliseconds 500
        }
    }
    if (Test-Path -LiteralPath $StopFile) { Remove-Item -LiteralPath $StopFile }
}

switch ($Action) {
    'Install' {
        if (-not (Test-Path -LiteralPath $Python)) {
            throw 'Create .venv and install requirements.txt first.'
        }
        if (-not (Test-Path -LiteralPath (Join-Path $Root '.env'))) {
            throw 'Create and configure .env first.'
        }
        if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
            throw 'The DiederichBot task already exists. Uninstall it before reinstalling.'
        }
        New-Item -Path $Runtime -ItemType Directory -Force | Out-Null
        $Run = New-ScheduledTaskAction -Execute $Python -Argument '-m deploy.supervisor' -WorkingDirectory $Root
        $AtBoot = New-ScheduledTaskTrigger -AtStartup
        $LocalService = New-ScheduledTaskPrincipal -UserId 'S-1-5-19' -LogonType ServiceAccount -RunLevel Limited
        $Settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
            -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName $TaskName -Action $Run -Trigger $AtBoot `
            -Principal $LocalService -Settings $Settings -Description 'Run DiederichBot at boot.' | Out-Null
    }
    'Start' { Start-BotTask }
    'Stop' { Stop-BotTask }
    'Restart' { Stop-BotTask; Start-BotTask }
    'Status' {
        Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State
        Get-ScheduledTaskInfo -TaskName $TaskName | Select-Object LastRunTime, LastTaskResult
    }
    'Logs' {
        foreach ($LogName in 'supervisor.log', 'bot.log') {
            $Log = Join-Path (Join-Path $Runtime 'logs') $LogName
            if (Test-Path -LiteralPath $Log) {
                Write-Output $LogName
                Get-Content -LiteralPath $Log -Tail 50
            }
        }
    }
    'Update' {
        Stop-BotTask
        & $Python -m pip install --upgrade -r (Join-Path $Root 'requirements.txt')
        if ($LASTEXITCODE) { throw 'Dependency update failed. Fix the installation before starting the task.' }
        & $Python -m pip check
        if ($LASTEXITCODE) { throw 'Dependency validation failed. Fix the environment before starting the task.' }
        Start-BotTask
    }
    'Uninstall' {
        Stop-BotTask
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
}
