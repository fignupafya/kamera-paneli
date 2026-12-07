@echo off
rem Panel sifresini belirler ya da degistirir. Kaldirmak icin: sifre-belirle.bat --kapat
rem Sets or changes the panel password. To remove it: sifre-belirle.bat --off
rem Sifre .env dosyasina duz metin olarak degil, PBKDF2 ozeti olarak yazilir.
set "PY=%LOCALAPPDATA%\kamera-paneli\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once paneli bir kez baslat.bat ile acin; gerekenler kurulsun.
  echo Start the panel once with baslat.bat first so everything gets installed.
  pause
  exit /b 1
)
cd /d "%~dp0"
"%PY%" -m app.auth %*
pause
