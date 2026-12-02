# Starts the camera panel. First run prepares everything (takes a few minutes):
#   - Python virtual environment in %LOCALAPPDATA%\kamera-paneli\venv (outside Google Drive)
#   - Python packages from requirements.txt (reinstalled when the file changes)
#   - go2rtc and ffmpeg (scripts\install-tools.ps1)
# Then opens the panel in the browser. Close this window to stop the panel.
# (Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.)

$ErrorActionPreference = 'Stop'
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
$envFile = Join-Path $projectDir '.env'
if (Test-Path $envFile) {
    $line = Select-String -Path $envFile -Pattern '^\s*PORT\s*=\s*(\d+)' | Select-Object -First 1
    if ($line) { $port = [int]$line.Matches[0].Groups[1].Value }
}
$url = "http://localhost:$port"

# Open the browser as soon as the panel answers.
Start-Process powershell -WindowStyle Hidden -ArgumentList '-NoProfile', '-Command', @"
for (`$i = 0; `$i -lt 60; `$i++) {
    try { Invoke-WebRequest '$url/api/status' -UseBasicParsing -TimeoutSec 1 | Out-Null; Start-Process '$url'; break }
    catch { Start-Sleep -Seconds 1 }
}
"@

Write-Host "Camera panel: $url  (close this window to stop)"
Set-Location $projectDir
& $python -m app.main
