@echo off
rem Paneli bilgisayar acilinca arka planda (pencere ve tarayici olmadan) baslatir.
rem Starts the panel in the background (no window, no browser) when the computer boots.
rem   otomatik-baslat.bat            ac / turn on
rem   otomatik-baslat.bat --kapat    kapat / turn off   (--off)
rem   otomatik-baslat.bat --durum    durum / status     (--status)
set "ARG="
if /i "%~1"=="--kapat" set "ARG=-Off"
if /i "%~1"=="--off" set "ARG=-Off"
if /i "%~1"=="--durum" set "ARG=-Status"
if /i "%~1"=="--status" set "ARG=-Status"

if "%ARG%"=="-Status" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autostart.ps1" -Status
  pause
  exit /b
)

rem Yonetici izni gerekir (gorev zamanlayici ve guvenlik duvari). / Needs administrator rights.
net session >nul 2>&1
if errorlevel 1 (
  rem Yol ortam degiskeniyle verilir: klasor adindaki ' gibi karakterler komutu bozmasin
  set "SELF=%~f0"
  set "SELFARG=%~1"
  powershell -NoProfile -Command "$a = @{ FilePath = $env:SELF; Verb = 'RunAs' }; if ($env:SELFARG) { $a.ArgumentList = $env:SELFARG }; Start-Process @a"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autostart.ps1" %ARG%
pause
