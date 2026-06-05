@echo off
setlocal
cd /d "%~dp0..\.."

where nssm >nul 2>nul
if errorlevel 1 (
  echo NSSM was not found in PATH.
  echo Install NSSM first, then run this script as Administrator.
  pause
  exit /b 1
)

call "%~dp0setup-venv.bat"
if errorlevel 1 exit /b 1

echo.
echo Choose service to install:
echo   1. PC2 Agent Service
echo   2. PC3 Agent Service
echo.
set /p SERVICE_CHOICE="Enter choice [1-2]: "

if "%SERVICE_CHOICE%"=="1" (
  set "SERVICE_NAME=PcClusterAgentPc2"
  set "NODE_ID=pc2"
) else if "%SERVICE_CHOICE%"=="2" (
  set "SERVICE_NAME=PcClusterAgentPc3"
  set "NODE_ID=pc3"
) else (
  echo Invalid choice.
  pause
  exit /b 1
)

set /p CONTROL_PLANE_HOST="Enter PC1 LAN IP or hostname for this service [127.0.0.1]: "
if "%CONTROL_PLANE_HOST%"=="" set "CONTROL_PLANE_HOST=127.0.0.1"

echo Installing %SERVICE_NAME%...
nssm install %SERVICE_NAME% "%CD%\.venv\Scripts\python.exe"
nssm set %SERVICE_NAME% AppDirectory "%CD%"
nssm set %SERVICE_NAME% AppParameters -m agent.main --node-id %NODE_ID% --control-plane-host %CONTROL_PLANE_HOST%
nssm set %SERVICE_NAME% Start SERVICE_AUTO_START
nssm start %SERVICE_NAME%

echo.
echo %SERVICE_NAME% installed and started.
pause
endlocal

