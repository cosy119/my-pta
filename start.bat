@echo off
rem ============================================================
rem  Local AI problem-generating and judging platform
rem  One script for BOTH start and stop (merged from the old
rem  run.bat + stop.bat, following the single start.bat style):
rem
rem    double-click (no argument)  -> start the server.
rem      The server runs INSIDE this window: close this window
rem      to stop it (Ctrl+C also works). Closing the browser
rem      does NOT stop the server.
rem      If the server is already running, this just opens the
rem      browser and exits.
rem
rem    start.bat stop              -> kill whatever is LISTENING
rem      on port 8765 (for the "window is already closed but
rem      something is still on the port" case).
rem
rem  NOTE: keep this file pure ASCII. cmd.exe parses .bat with the
rem  system codepage (GBK on zh-CN Windows); non-ASCII bytes here
rem  would corrupt the script structure.
rem ============================================================
setlocal EnableExtensions
cd /d "%~dp0"

set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set PYTHONDONTWRITEBYTECODE=1

if /i "%~1"=="stop" goto stop

rem ---------------- find *some* Python ----------------
rem  This file only needs *some* Python to run run.py.
rem  run.py then probes every interpreter on the machine and
rem  re-launches itself with the one that really has fastapi and
rem  uvicorn, so it does not matter which python.exe PATH happens
rem  to point at (the py launcher may even point at a broken one).

set "BOOT="
call python -c "import sys" 1>nul 2>&1
if not errorlevel 1 set "BOOT=python"

if not defined BOOT (
    call py -c "import sys" 1>nul 2>&1
    if not errorlevel 1 set "BOOT=py"
)

if not defined BOOT (
    echo [ERROR] No Python found on this machine.
    echo         Install Python 3, then run this file again.
    pause
    endlocal & exit /b 1
)

rem ---------------- start ----------------
call %BOOT% -X utf8 "%~dp0run.py"
set RC=%ERRORLEVEL%
endlocal & exit /b %RC%

rem ---------------- stop ----------------
:stop
rem PORT is set here only: run.py treats a PORT env var as "cloud mode",
rem so the start path must NOT leak this variable into run.py.
set PORT=8765
set FOUND=

echo Looking for a listener on 127.0.0.1:%PORT% ...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:"127.0.0.1:%PORT% .*LISTENING"') do (
    echo   Killing PID %%P ...
    taskkill /F /T /PID %%P 1>nul 2>&1
    set FOUND=1
)

if defined FOUND (
    echo Stopped. Port %PORT% is now free.
) else (
    echo Nothing was listening on port %PORT%. Nothing to do.
)

pause
endlocal
