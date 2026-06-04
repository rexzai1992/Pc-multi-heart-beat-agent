@echo off
setlocal
cd /d "%~dp0..\.."

echo.
echo Preparing Python virtual environment...
echo.

call :find_python

if not defined PYTHON_CMD (
  echo No suitable Python 3.11+ runtime found.
  echo.
  echo Trying to install Python 3.11 with winget...
  echo.

  where winget >nul 2>nul
  if errorlevel 1 (
    echo winget was not found on this Windows PC.
    echo.
    echo Install Python 3.11 or newer manually from:
    echo   https://www.python.org/downloads/windows/
    echo.
    echo Then close this window and run run-cluster.bat again.
    pause
    exit /b 1
  )

  winget install --id Python.Python.3.11 --exact --source winget --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo.
    echo Python installation failed.
    echo You can install it manually with:
    echo   winget install Python.Python.3.11
    echo.
    pause
    exit /b 1
  )

  echo.
  echo Python install finished. Detecting Python again...
  echo.
  call :find_python
)

if not defined PYTHON_CMD (
  echo Python was installed, but this shell cannot find it yet.
  echo.
  echo Close this window, open a new Command Prompt, and run:
  echo   run-cluster.bat
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Using Python command: %PYTHON_CMD%
  echo Creating .venv...
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 (
    echo Failed to create .venv.
    pause
    exit /b 1
  )
)

echo Installing requirements...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install requirements.
  pause
  exit /b 1
)

echo.
echo Environment is ready.
echo.
endlocal
exit /b 0

:find_python
set "PYTHON_CMD="

where py >nul 2>nul
if %errorlevel%==0 (
  py -3.11 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=py -3.11"

  if not defined PYTHON_CMD (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=py -3"
  )

  if not defined PYTHON_CMD (
    py -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=py"
  )
)

if not defined PYTHON_CMD (
  where python >nul 2>nul
  if %errorlevel%==0 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=python"
  )
)
exit /b 0
