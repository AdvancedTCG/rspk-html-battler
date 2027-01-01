@echo off
cd /d "%~dp0"
title RSPK HTML Battler
wsl -d Ubuntu -- python3 --version >nul 2>nul
if errorlevel 1 (
  echo The viewer needs WSL with Ubuntu, a free add-on from Microsoft.
  echo.
  echo   1. Right-click the Start button and open Terminal ^(Admin^).
  echo   2. Type:  wsl --install -d Ubuntu
  echo   3. Restart the PC. Open Ubuntu from the Start menu once, and choose a name and password.
  echo   4. Start this file again.
  echo.
  echo More help is in README.md.
  pause
  exit /b 1
)
echo Keep this window open while you play or watch. Closing it stops the viewer.
start "" cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:8765"
wsl -d Ubuntu -- python3 viewer.py
pause
