# Starts the camera panel automatically when the computer boots: no window, no browser, before anyone signs in.
# Uses a Task Scheduler task that runs as the current user without storing a password (S4U logon).
# If the panel crashes it is restarted every minute. Output: %LOCALAPPDATA%\kamera-paneli\logs
# Firewall rules for private networks are added too (firewall.ps1), so access from other devices can be
# switched on later in Settings without another administrator prompt.
#
# Normally run from the panel's Settings window (Windows asks for confirmation once; the elevated process
# ends when this script ends).
#   autostart.ps1            turn on (and start now)
#   autostart.ps1 -Off       remove everything the panel added to Windows (uninstall.bat)
#   autostart.ps1 -Status    show status
# After the task exists, Settings switches it off/on without administrator rights: the task stays but does
# nothing while %LOCALAPPDATA%\kamera-paneli\autostart-off exists.
# (Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.)

param([switch]$Off, [switch]$Status, [string]$User, [string]$ResultFile, [string]$LocalAppData)

$ErrorActionPreference = 'Stop'
trap {
    if ($ResultFile) { Set-Content -Path $ResultFile -Value $_.Exception.Message -Encoding UTF8 }
    Write-Error $_ -ErrorAction Continue
    exit 1
}
# Passed by the panel: if another administrator account confirms, still use this user's folders.
if ($LocalAppData) { $env:LOCALAPPDATA = $LocalAppData }
$taskName = 'Kamera Paneli'
$firewallGroup = 'Kamera Paneli'
$projectDir = Split-Path -Parent $PSScriptRoot
$localDir = Join-Path $env:LOCALAPPDATA 'kamera-paneli'
$python = Join-Path $localDir 'venv\Scripts\python.exe'
$logs = Join-Path $localDir 'logs'
$offFlag = Join-Path $localDir 'autostart-off'

function Read-Setting([string]$name, [string]$default) {
    $envFile = Join-Path $localDir 'settings.env'
    if (-not (Test-Path $envFile)) { $envFile = Join-Path $projectDir '.env' }  # older version, not moved yet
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
    # The tray icon (start.bat) would restart its panel: close it first (its panel closes with it).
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
if (-not $admin) { throw 'Administrator rights are needed. Accept the Windows prompt.' }

if ($Off) {
    Stop-Panel
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Remove-NetFirewallRule -Group $firewallGroup -ErrorAction SilentlyContinue
    Remove-Item $offFlag -Force -ErrorAction SilentlyContinue
    # Shortcuts: Startup (sign-in), Start menu and desktop (created by start.bat)
    foreach ($folder in 'Startup', 'Programs', 'Desktop') {
        Remove-Item (Join-Path ([Environment]::GetFolderPath($folder)) 'Kamera Paneli.lnk') -Force -ErrorAction SilentlyContinue
    }
    Remove-Item (Join-Path $localDir 'desktop-shortcut-created') -Force -ErrorAction SilentlyContinue
    Write-Host 'Removed: background task, firewall rules and shortcuts; the panel is stopped.'
    Write-Host 'Your cameras and settings are kept. start.bat starts the panel again.'
    exit 0
}

if (-not (Test-Path $python) -or -not (Test-Path (Join-Path $localDir 'bin\go2rtc.exe'))) {
    throw 'Start the panel once with start.bat first, so everything gets installed. Then run this again.'
}

$port = Read-Setting 'PORT' '8080'

# A panel already running from here (an earlier autostart or start.bat) is stopped; the task starts it again below.
# Not when the panel's Settings window runs this script: it is a child of that panel and would stop itself
# too. The panel then closes by itself, and the task waits until its port is free (start.ps1 -Background).
$fromPanel = [bool]$ResultFile
if (-not $fromPanel) {
    Stop-Panel
    Start-Sleep -Seconds 1
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port is in use (is start.bat still open?). Close it and run this again."
    }
}

$user = if ($User) { $User } else { [Security.Principal.WindowsIdentity]::GetCurrent().Name }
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
    -Description 'Camera panel in the background (Settings > Start automatically).' -Force | Out-Null

# Private networks only. Added even while HOST is local, so access from other devices can be switched on
# later in Settings (the panel then runs without a desktop and cannot ask for administrator rights).
& (Join-Path $PSScriptRoot 'firewall.ps1') -Port $port
Remove-Item $offFlag -Force -ErrorAction SilentlyContinue
# The Startup shortcut stays: at sign-in its tray icon attaches to this background panel (no second panel).

Start-ScheduledTask -TaskName $taskName
if ($fromPanel) { exit 0 }  # the panel moves over to the task by itself
Write-Host 'Autostart is on. The panel is starting in the background now and will start by itself after every reboot.'
$answering = $false
for ($i = 0; $i -lt 60 -and -not $answering; $i++) {
    Start-Sleep -Seconds 1
    try { Invoke-WebRequest "http://127.0.0.1:$port/api/auth/status" -UseBasicParsing -TimeoutSec 1 | Out-Null; $answering = $true } catch {}
}
if ($answering) { Write-Host "Panel is running: http://localhost:$port" }
else { Write-Warning "The panel did not answer yet. Check the logs in $logs" }

Write-Host 'Settings (settings icon in the panel) switch this off again. uninstall.bat removes it completely.'
exit 0
