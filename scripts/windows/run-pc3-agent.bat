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
".venv\Scripts\python.exe" -m agent.main --node-id pc3

endlocal

