@echo off
setlocal
cd /d "%~dp0..\.."

call "%~dp0setup-venv.bat"
if errorlevel 1 exit /b 1

echo.
echo Starting PC3 Web Worker Agent...
echo Local worker status:
echo   http://127.0.0.1:8013/status
echo.
set /p CONTROL_PLANE_HOST="Enter PC1 LAN IP or hostname [127.0.0.1]: "
if "%CONTROL_PLANE_HOST%"=="" set "CONTROL_PLANE_HOST=127.0.0.1"
echo Connecting to PC1 control plane:
echo   ws://%CONTROL_PLANE_HOST%:8000
echo.
".venv\Scripts\python.exe" -m agent.main --node-id pc3 --control-plane-host "%CONTROL_PLANE_HOST%"

endlocal

