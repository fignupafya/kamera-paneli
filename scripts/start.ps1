# Starts the camera panel. First run prepares everything (takes a few minutes):
#   - Python virtual environment in %LOCALAPPDATA%\kamera-paneli\venv (outside Google Drive)
#   - Python packages from requirements.txt (reinstalled when the file changes)
#   - go2rtc and ffmpeg (scripts\install-tools.ps1)
# Then starts the panel in the background with an icon in the notification area (next to the clock) and
# opens it in the browser. Right-click the icon to open, restart or quit the panel.
#   -Console    : old behaviour, panel runs in this window (close the window to stop it)
#   -Background : no browser, output goes to %LOCALAPPDATA%\kamera-paneli\logs (used by the "when the computer starts" task)
# (Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.)

param([switch]$Background, [switch]$Console, [string]$LocalAppData)

$ErrorActionPreference = 'Stop'
# Task Scheduler may start us without the user's environment: autostart passes the folder explicitly.
if ($LocalAppData) { $env:LOCALAPPDATA = $LocalAppData }
$projectDir = Split-Path -Parent $PSScriptRoot
$localDir = Join-Path $env:LOCALAPPDATA 'kamera-paneli'
$venv = Join-Path $localDir 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
$requirements = Join-Path $projectDir 'requirements.txt'
$stamp = Join-Path $venv 'requirements.sha256'

if (-not (Test-Path $python)) {
    Write-Host 'Creating Python environment...'
    if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python not found. Install Python 3.11+ from python.org and try again.' }
    python -m venv $venv
}

$hash = (Get-FileHash $requirements -Algorithm SHA256).Hash
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $hash) {
    Write-Host 'Installing Python packages...'
    & $python -m pip install --disable-pip-version-check -q -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed.' }
    Set-Content $stamp $hash
}

& (Join-Path $PSScriptRoot 'install-tools.ps1')

$port = 8080
# Settings live outside the project folder; an older version's .env is used until the panel moves it.
$envFile = Join-Path $localDir 'settings.env'
if (-not (Test-Path $envFile) -and (Test-Path (Join-Path $projectDir '.env'))) { $envFile = Join-Path $projectDir '.env' }
if (Test-Path $envFile) {
    $line = Select-String -Path $envFile -Pattern '^\s*PORT\s*=\s*[''"]?(\d+)' | Select-Object -Last 1
    if ($line) { $port = [int]$line.Matches[0].Groups[1].Value }
}
$url = "http://localhost:$port"

if ($Background) {
    # Started by Task Scheduler at boot: no window, no browser. Each start overwrites the previous log.
    # Settings can switch this off without administrator rights: the task then finds this file and stops.
    if (Test-Path (Join-Path $localDir 'autostart-off')) { exit 0 }
    # Stopped from the tray icon earlier: that lasts until the next boot (this run).
    Remove-Item (Join-Path $localDir 'background-stopped') -Force -ErrorAction SilentlyContinue
    # Turned on from Settings: the panel that asked is closing now. Wait until it has let go of its ports.
    $go2rtcPort = 1984
    if (Test-Path $envFile) {
        $line = Select-String -Path $envFile -Pattern '^\s*GO2RTC_API_PORT\s*=\s*[''"]?(\d+)' | Select-Object -Last 1
        if ($line) { $go2rtcPort = [int]$line.Matches[0].Groups[1].Value }
    }
    for ($i = 0; $i -lt 60; $i++) {
        $busy = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
            Where-Object { $_.LocalPort -in @($port, $go2rtcPort) }
        if (-not $busy) { break }
        Start-Sleep -Seconds 1
    }
    $logs = Join-Path $localDir 'logs'
    New-Item -ItemType Directory -Force $logs | Out-Null
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONUNBUFFERED = '1'
    Set-Location $projectDir
    $panel = Start-Process $python -ArgumentList '-m', 'app.main' -WorkingDirectory $projectDir -NoNewWindow -PassThru `
        -RedirectStandardOutput (Join-Path $logs 'panel.log') -RedirectStandardError (Join-Path $logs 'panel-errors.log')
    $panel.WaitForExit()
    exit $panel.ExitCode  # non-zero: Task Scheduler restarts the panel
}

if (-not $Console) {
    # Tray icon (pythonw: no window). It opens the browser itself, or just the browser if the panel already runs.
    $pythonw = Join-Path $venv 'Scripts\pythonw.exe'
    # Shortcuts with the panel's icon (a .bat file cannot have one): Start menu always (kept up to date),
    # desktop only the first time (if the user deletes it, it stays deleted).
    function New-PanelShortcut([string]$path) {
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
        $shortcut.TargetPath = $pythonw
        $shortcut.Arguments = '-m app.tray'
        $shortcut.WorkingDirectory = $projectDir
        $shortcut.IconLocation = (Join-Path $projectDir 'web\favicon.ico')
        $shortcut.Description = 'Kamera Paneli'
        $shortcut.Save()
    }
    try {
        New-PanelShortcut (Join-Path ([Environment]::GetFolderPath('Programs')) 'Kamera Paneli.lnk')
        $desktopDone = Join-Path $localDir 'desktop-shortcut-created'
        if (-not (Test-Path $desktopDone)) {
            New-PanelShortcut (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Kamera Paneli.lnk')
            Set-Content $desktopDone 'The desktop shortcut was created once; it is not recreated if deleted.'
        }
        # Startup shortcut (Settings > start automatically): only give an existing one the panel's icon.
        $startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'Kamera Paneli.lnk'
        if (Test-Path $startup) {
            $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($startup)
            $shortcut.IconLocation = (Join-Path $projectDir 'web\favicon.ico')
            $shortcut.Save()
        }
    } catch { Write-Warning "Could not create shortcuts: $($_.Exception.Message)" }
    Start-Process $pythonw -ArgumentList '-m', 'app.tray' -WorkingDirectory $projectDir
    Write-Host "Camera panel is starting in the background: look for the camera icon next to the clock."
    exit 0
}

# Open the browser as soon as the panel answers.
Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command', @"
for (`$i = 0; `$i -lt 60; `$i++) {
    try { Invoke-WebRequest '$url/api/auth/status' -UseBasicParsing -TimeoutSec 1 | Out-Null; Start-Process '$url'; break }
    catch { Start-Sleep -Seconds 1 }
}
"@

Write-Host "Camera panel: $url  (close this window to stop)"
Set-Location $projectDir
& $python -m app.main
