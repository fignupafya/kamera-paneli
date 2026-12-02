@echo off
rem Kamera Panelini baslatir (ilk acilista gerekenleri kurar). Kapatmak icin bu pencereyi kapatin.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
if errorlevel 1 pause
