@echo off
setlocal
cd /d "%~dp0"

echo.
echo PC Multi Heart Beat Agent
echo =========================
echo.
echo Choose what to run on this Windows PC:
echo.
echo   1. PC1 Control Plane + Setup UI
echo   2. PC2 AI Worker Agent
echo   3. PC3 Web Worker Agent
echo   4. Install or update Python dependencies only
echo   5. Run Telegram webhook tunnel
echo.
set /p CHOICE="Enter choice [1-5]: "

if "%CHOICE%"=="1" call "%~dp0scripts\windows\run-pc1-control-plane.bat"
if "%CHOICE%"=="2" call "%~dp0scripts\windows\run-pc2-agent.bat"
if "%CHOICE%"=="3" call "%~dp0scripts\windows\run-pc3-agent.bat"
if "%CHOICE%"=="4" call "%~dp0scripts\windows\setup-venv.bat"
if "%CHOICE%"=="5" call "%~dp0scripts\windows\run-teleheartbeat-tunnel.bat"

if not "%CHOICE%"=="1" if not "%CHOICE%"=="2" if not "%CHOICE%"=="3" if not "%CHOICE%"=="4" if not "%CHOICE%"=="5" (
  echo Invalid choice.
  pause
)

endlocal
