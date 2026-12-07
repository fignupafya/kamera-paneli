# Allows the camera panel through Windows Firewall on private networks (home Wi-Fi), so phones and other
# devices can open it. Needs administrator rights: the panel's Settings window runs this with a Windows
# confirmation prompt; the elevated process ends as soon as the rules are written.
#   firewall.ps1 -Port 8080     allow the panel port and live video (go2rtc)
#   firewall.ps1 -Off           remove the rules
# (Messages are ASCII on purpose: Windows PowerShell 5.1 misreads UTF-8 scripts without a BOM.)

param([int]$Port = 8080, [switch]$Off, [string]$ResultFile, [string]$LocalAppData)

$ErrorActionPreference = 'Stop'
trap {
    if ($ResultFile) { Set-Content -Path $ResultFile -Value $_.Exception.Message -Encoding UTF8 }
    Write-Error $_ -ErrorAction Continue
    exit 1
}
if ($LocalAppData) { $env:LOCALAPPDATA = $LocalAppData }
$group = 'Kamera Paneli'

Remove-NetFirewallRule -Group $group -ErrorAction SilentlyContinue
if ($Off) { exit 0 }

New-NetFirewallRule -DisplayName "Kamera Paneli (TCP $Port)" -Group $group -Direction Inbound `
    -Protocol TCP -LocalPort $Port -Action Allow -Profile Private, Domain | Out-Null
# Live video (WebRTC) goes straight to go2rtc; allow the program itself so its port can change freely.
$go2rtc = Join-Path $env:LOCALAPPDATA 'kamera-paneli\bin\go2rtc.exe'
New-NetFirewallRule -DisplayName 'Kamera Paneli (go2rtc)' -Group $group -Direction Inbound `
    -Program $go2rtc -Action Allow -Profile Private, Domain | Out-Null
exit 0
