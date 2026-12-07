# Installs the external programs the panel needs into the tools folder (outside Google Drive):
#   go2rtc  - live video in the browser (required)          https://github.com/AlexxIT/go2rtc
#   ffmpeg  - playing recordings from camera SD cards (optional) https://github.com/BtbN/FFmpeg-Builds
# Already installed programs are skipped; use -Force to reinstall.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\install-tools.ps1 [-ToolsDir <folder>] [-Force]
# (Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.)

param(
    [string]$ToolsDir = (Join-Path $env:LOCALAPPDATA 'kamera-paneli\bin'),
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # Invoke-WebRequest is very slow with the progress bar
New-Item -ItemType Directory -Force $ToolsDir | Out-Null
$headers = @{ 'User-Agent' = 'kamera-paneli' }

# Finds a release asset whose name matches one of the patterns, trying each release in order.
# $releases: '@newest' = the newest release; anything else = a release tag (BtbN keeps fixed file names under tag 'latest').
function Find-Asset([string]$repo, [string[]]$releases, [string[]]$patterns) {
    foreach ($release in $releases) {
        $url = if ($release -eq '@newest') { "https://api.github.com/repos/$repo/releases/latest" } else { "https://api.github.com/repos/$repo/releases/tags/$release" }
        try { $info = Invoke-RestMethod $url -Headers $headers } catch { continue }
        foreach ($pattern in $patterns) {
            $asset = $info.assets | Where-Object { $_.name -match $pattern } | Select-Object -First 1
            if ($asset) { return $asset }
        }
    }
    throw "No matching download found in $repo ($($patterns -join ' / '))."
}

# Downloads with a progress bar. A stalled connection is dropped and resumed where it stopped
# (Invoke-WebRequest in PowerShell 5.1 has no read timeout and can hang forever on a dead connection).
# Uses curl.exe, which ships with Windows 10 and later; falls back to Invoke-WebRequest without it.
function Save-Download([string]$url, [string]$file, [long]$size) {
    # A file left by an earlier run may belong to an older build (BtbN replaces 'latest' daily): never reuse it.
    Remove-Item $file -Force -ErrorAction SilentlyContinue
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (-not (Test-Path $curl)) {
        Invoke-WebRequest $url -OutFile $file -TimeoutSec 600
        return
    }
    for ($attempt = 1; $attempt -le 5; $attempt++) {
        if ((Test-Path $file) -and (Get-Item $file).Length -eq $size) { return }
        # -C - resumes a partial file; --speed-limit/--speed-time drop a connection stuck below 1 KB/s for 30 s
        & $curl -L --fail --progress-bar -C - --connect-timeout 20 --speed-limit 1024 --speed-time 30 -o $file $url
        if ($LASTEXITCODE -eq 0) {
            if ((Get-Item $file).Length -eq $size) { return }
            Remove-Item $file -Force  # wrong size (file replaced on the server meanwhile): start over
            continue
        }
        if ($LASTEXITCODE -eq 33) { Remove-Item $file -Force }  # server cannot resume: start over
        Write-Host "Download interrupted (curl exit code $LASTEXITCODE), retrying ($attempt/5)..."
        Start-Sleep -Seconds 3
    }
    throw "Download failed: $url"
}

function Install-FromZip($asset, [string[]]$exeNames) {
    $zip = Join-Path $env:TEMP $asset.name
    $unpack = Join-Path $env:TEMP ([IO.Path]::GetFileNameWithoutExtension($asset.name))
    Write-Host "Downloading $($asset.name) ($([math]::Round($asset.size / 1MB)) MB)..."
    Save-Download $asset.browser_download_url $zip $asset.size
    Remove-Item $unpack -Recurse -Force -ErrorAction SilentlyContinue
    Expand-Archive $zip -DestinationPath $unpack
    foreach ($name in $exeNames) {
        # Exe names inside archives vary (e.g. go2rtc_windows_amd64.exe), so match by prefix.
        $found = Get-ChildItem $unpack -Recurse -Filter "$name*.exe" | Sort-Object { $_.Name.Length } | Select-Object -First 1
        if (-not $found) { throw "$name.exe not found in $($asset.name)." }
        Move-Item $found.FullName (Join-Path $ToolsDir "$name.exe") -Force
    }
    Remove-Item $zip, $unpack -Recurse -Force
    Write-Host "Installed: $($exeNames -join ', ') -> $ToolsDir"
}

function Test-Installed([string[]]$exeNames) {
    -not $Force -and -not ($exeNames | Where-Object { -not (Test-Path (Join-Path $ToolsDir "$_.exe")) })
}

# go2rtc is required: without it there is no live video.
if (Test-Installed @('go2rtc')) {
    Write-Host 'Already installed: go2rtc'
} else {
    Install-FromZip (Find-Asset 'AlexxIT/go2rtc' @('@newest') @('^go2rtc_win64\.zip$')) @('go2rtc')
}

# ffmpeg is optional: only playing SD card recordings needs it. A failure here does not stop the panel.
if (Test-Installed @('ffmpeg', 'ffprobe')) {
    Write-Host 'Already installed: ffmpeg, ffprobe'
} else {
    try {
        $asset = Find-Asset 'BtbN/FFmpeg-Builds' @('latest', '@newest') @('^ffmpeg-master-latest-win64-gpl\.zip$', '^ffmpeg-.*-win64-gpl\.zip$')
        Install-FromZip $asset @('ffmpeg', 'ffprobe')
    } catch {
        Write-Warning "ffmpeg could not be installed ($($_.Exception.Message)). The panel works, but playing camera recordings will not until ffmpeg is installed. Run this script again later."
    }
}
