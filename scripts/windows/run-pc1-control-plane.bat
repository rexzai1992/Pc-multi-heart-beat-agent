@echo off
setlocal
cd /d "%~dp0..\.."

call "%~dp0setup-venv.bat"
if errorlevel 1 exit /b 1

echo.
echo Starting PC1 Control Plane...
echo Setup UI:
echo   http://127.0.0.1:8000/setup
echo.
echo For PC2/PC3, use the PC1 LAN IP instead of 127.0.0.1.
echo.
".venv\Scripts\python.exe" -m control_plane.main

endlocal

