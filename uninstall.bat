@echo off
rem Removes what the panel added to Windows: the "when the computer starts" task, its firewall rules,
rem the Startup / Start menu / desktop shortcuts, and stops the panel. Your cameras and settings
rem (data folder, .env) are kept; delete the folder afterwards to remove everything.
rem Needs administrator rights (asks once).

net session >nul 2>&1
if errorlevel 1 (
  rem The path is passed in an environment variable so characters like ' in folder names are safe
  set "SELF=%~f0"
  powershell -NoProfile -Command "Start-Process -FilePath $env:SELF -Verb RunAs"
  exit /b
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\autostart.ps1" -Off
pause
