@echo off
rem Panel sifresini belirler ya da degistirir. Kaldirmak icin: sifre-belirle.bat --kapat
rem Sifre .env dosyasina duz metin olarak degil, PBKDF2 ozeti olarak yazilir.
set "PY=%LOCALAPPDATA%\kamera-paneli\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Once paneli bir kez baslat.bat ile acin; gerekenler kurulsun.
  pause
  exit /b 1
)
cd /d "%~dp0"
"%PY%" -m app.auth %*
pause
