@echo off
rem Kamera Panelini arka planda baslatir; saatin yanindaki kamera simgesinden acilir/kapatilir.
rem Ilk acilista gerekenleri kurar (bu pencerede gorunur), sonra pencere kendiliginden kapanir.
rem Eski davranis (panel bu pencerede calisir): baslat.bat -Console
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
if errorlevel 1 pause
