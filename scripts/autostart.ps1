# Starts the camera panel automatically when the computer boots: no window, no browser, before anyone signs in.
# Uses a Task Scheduler task that runs as the current user without storing a password (S4U logon).
# If the panel crashes it is restarted every minute. Output: %LOCALAPPDATA%\kamera-paneli\logs
# When the panel is open to the network (HOST=0.0.0.0 in .env) firewall rules are added for private networks.
#
# Usage (needs administrator rights; otomatik-baslat.bat asks for them):
#   autostart.ps1            turn on (and start now)
#   autostart.ps1 -Off       turn off (and stop the panel)
#   autostart.ps1 -Status    show status
# (Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.)

param([switch]$Off, [switch]$Status)

$ErrorActionPreference = 'Stop'
$taskName = 'Kamera Paneli'
$firewallGroup = 'Kamera Paneli'
$projectDir = Split-Path -Parent $PSScriptRoot
$localDir = Join-Path $env:LOCALAPPDATA 'kamera-paneli'
$python = Join-Path $localDir 'venv\Scripts\python.exe'
$logs = Join-Path $localDir 'logs'

function Read-Setting([string]$name, [string]$default) {
    $envFile = Join-Path $projectDir '.env'
    if (Test-Path $envFile) {
        $line = Select-String -Path $envFile -Pattern "^\s*$name\s*=\s*(.+?)\s*$" | Select-Object -Last 1
        if ($line) { return $line.Matches[0].Groups[1].Value.Trim('"', "'") }
    }
    return $default
}

function Stop-Panel {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($task -and $task.State -eq 'Running') { Stop-ScheduledTask -TaskName $taskName }
    # Stopping the task does not always end its child processes: end the panel started from this venv
    # together with its process tree (the venv launcher runs the real python, which runs go2rtc).
    $bin = Join-Path $localDir 'bin'
    $processes = Get-CimInstance Win32_Process
    # The tray icon (baslat.bat) would restart its panel: close it first (its panel closes with it).
    $processes | Where-Object { $_.CommandLine -like '*-m app.tray*' -and $_.ExecutablePath -like "$localDir\*" } |
        ForEach-Object { & taskkill.exe /PID $_.ProcessId /T /F 2>&1 | Out-Null }
    $processes | Where-Object { $_.CommandLine -like '*-m app.main*' -and $_.ExecutablePath -like "$localDir\*" } |
        ForEach-Object { & taskkill.exe /PID $_.ProcessId /T /F 2>&1 | Out-Null }
    $processes | Where-Object { $_.Name -eq 'go2rtc.exe' -and $_.ExecutablePath -like "$bin\*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Show-Status {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if (-not $task) { Write-Host 'Autostart: off'; return }
    $port = Read-Setting 'PORT' '8080'
    $answering = $false
    try { Invoke-WebRequest "http://127.0.0.1:$port/api/auth/status" -UseBasicParsing -TimeoutSec 3 | Out-Null; $answering = $true } catch {}
    Write-Host "Autostart: on (task '$taskName', state: $($task.State))"
    Write-Host "Panel answering on port ${port}: $answering"
    Write-Host "Logs: $logs"
}

if ($Status) { Show-Status; exit 0 }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'Administrator rights are needed. Run otomatik-baslat.bat and accept the prompt.' }

if ($Off) {
    Stop-Panel
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Remove-NetFirewallRule -Group $firewallGroup -ErrorAction SilentlyContinue
    Write-Host 'Autostart turned off and the background panel stopped. (baslat.bat still works as before.)'
    exit 0
}

if (-not (Test-Path $python) -or -not (Test-Path (Join-Path $localDir 'bin\go2rtc.exe'))) {
    throw 'Start the panel once with baslat.bat first, so everything gets installed. Then run this again.'
}

$port = Read-Setting 'PORT' '8080'
$hostSetting = Read-Setting 'HOST' '127.0.0.1'
$webrtcPort = Read-Setting 'GO2RTC_WEBRTC_PORT' '8555'

# A panel already running from here (an earlier autostart or baslat.bat) is stopped; the task starts it again below.
Stop-Panel
Start-Sleep -Seconds 1
if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
    throw "Port $port is in use (is baslat.bat still open?). Close it and run this again."
}

$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$startScript = Join-Path $PSScriptRoot 'start.ps1'
$action = New-ScheduledTaskAction -Execute $powershell -WorkingDirectory $projectDir `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$startScript`" -Background -LocalAppData `"$env:LOCALAPPDATA`""
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT30S'  # let the network come up first
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartInterval (New-TimeSpan -Minutes 1) -RestartCount 999 `
    -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'Camera panel in the background (otomatik-baslat.bat).' -Force | Out-Null

# Open to the network: allow the panel and live video (WebRTC) on private networks only.
Remove-NetFirewallRule -Group $firewallGroup -ErrorAction SilentlyContinue
if ($hostSetting -notin @('127.0.0.1', 'localhost')) {
    New-NetFirewallRule -DisplayName "Kamera Paneli (TCP $port)" -Group $firewallGroup -Direction Inbound `
        -Protocol TCP -LocalPort $port -Action Allow -Profile Private, Domain | Out-Null
    foreach ($protocol in 'TCP', 'UDP') {
        New-NetFirewallRule -DisplayName "Kamera Paneli WebRTC ($protocol $webrtcPort)" -Group $firewallGroup `
            -Direction Inbound -Protocol $protocol -LocalPort $webrtcPort -Action Allow -Profile Private, Domain | Out-Null
    }
}

Start-ScheduledTask -TaskName $taskName
Write-Host 'Autostart is on. The panel is starting in the background now and will start by itself after every reboot.'
$answering = $false
for ($i = 0; $i -lt 60 -and -not $answering; $i++) {
    Start-Sleep -Seconds 1
    try { Invoke-WebRequest "http://127.0.0.1:$port/api/auth/status" -UseBasicParsing -TimeoutSec 1 | Out-Null; $answering = $true } catch {}
}
if ($answering) { Write-Host "Panel is running: http://localhost:$port" }
else { Write-Warning "The panel did not answer yet. Check the logs in $logs" }

if ($hostSetting -in @('127.0.0.1', 'localhost')) {
    Write-Host "Note: HOST is $hostSetting, so only this computer can open the panel. For other devices set HOST=0.0.0.0 in .env and run this again."
} elseif (-not (Read-Setting 'PANEL_PASSWORD_HASH' '')) {
    Write-Warning 'The panel is open to the network without a password. Set one with sifre-belirle.bat, then run this again.'
} else {
    Write-Host "Other devices: http://<this-computer's-IP>:$port (firewall allows it on private networks)"
}
Write-Host 'Turn off: otomatik-baslat.bat --kapat   Status: otomatik-baslat.bat --durum'
