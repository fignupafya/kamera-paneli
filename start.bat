@echo off
rem Starts the camera panel in the background; open/quit it from the camera icon next to the clock.
rem The first start installs what it needs (shown in this window), then the window closes by itself.
rem Settings (password, network access, port, autostart) are in the panel itself.
rem To run the panel in this window instead: start.bat -Console
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
if errorlevel 1 pause
