# Installs the external programs the panel needs into the tools folder (outside Google Drive):
#   go2rtc  - live video in the browser            https://github.com/AlexxIT/go2rtc
#   ffmpeg  - playing recordings from Tapo SD cards https://github.com/BtbN/FFmpeg-Builds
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

function Get-LatestAsset([string]$repo, [string]$assetName) {
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -Headers @{ 'User-Agent' = 'kamera-paneli' }
    $asset = $release.assets | Where-Object { $_.name -eq $assetName } | Select-Object -First 1
    if (-not $asset) { throw "$assetName not found in the latest $repo release ($($release.tag_name))." }
    return $asset
}

function Install-FromZip([string]$repo, [string]$assetName, [string[]]$exeNames) {
    $targets = $exeNames | ForEach-Object { Join-Path $ToolsDir "$_.exe" }
    if (-not $Force -and -not ($targets | Where-Object { -not (Test-Path $_) })) {
        Write-Host "Already installed: $($exeNames -join ', ')"
        return
    }
    $asset = Get-LatestAsset $repo $assetName
    $zip = Join-Path $env:TEMP $asset.name
    $unpack = Join-Path $env:TEMP ([IO.Path]::GetFileNameWithoutExtension($asset.name))
    Write-Host "Downloading $($asset.name) ($([math]::Round($asset.size / 1MB)) MB)..."
    Invoke-WebRequest $asset.browser_download_url -OutFile $zip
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

Install-FromZip 'AlexxIT/go2rtc' 'go2rtc_win64.zip' @('go2rtc')
Install-FromZip 'BtbN/FFmpeg-Builds' 'ffmpeg-master-latest-win64-gpl.zip' @('ffmpeg', 'ffprobe')
