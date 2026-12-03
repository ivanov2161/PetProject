@echo off
setlocal EnableDelayedExpansion

set "PROJECT_DIR=%~dp0"
set "PID_FILE=%PROJECT_DIR%.server.pid"
set "LOG_FILE=%PROJECT_DIR%.server.log"
set "ERR_FILE=%PROJECT_DIR%.server.err.log"
if "%HOST%"=="" set "HOST=127.0.0.1"
if "%PORT%"=="" set "PORT=8000"

if exist "%PROJECT_DIR%.venv\Scripts\python.exe" (
    set "PYTHON=%PROJECT_DIR%.venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)

set "ACTION=%~1"
if "%ACTION%"=="" set "ACTION=toggle"

call :check_running
set "RUNNING=!ERRORLEVEL!"

if /I "%ACTION%"=="toggle" (
    if "!RUNNING!"=="0" (
        call :stop_server
    ) else (
        call :start_server
    )
    timeout /t 2 >nul
    exit /b 0
)
if /I "%ACTION%"=="start" (
    call :start_server
    exit /b !ERRORLEVEL!
)
if /I "%ACTION%"=="stop" (
    call :stop_server
    exit /b !ERRORLEVEL!
)
if /I "%ACTION%"=="restart" (
    call :stop_server
    call :start_server
    exit /b !ERRORLEVEL!
)
if /I "%ACTION%"=="status" (
    if "!RUNNING!"=="0" (
        echo Server is running ^(PID: !PID!, http://%HOST%:%PORT%^)
    ) else (
        echo Server is stopped.
    )
    exit /b 0
)

echo Usage: %~nx0 [toggle^|start^|stop^|restart^|status]
exit /b 1

:check_running
set "PID="
if not exist "%PID_FILE%" exit /b 1
set /p PID=<"%PID_FILE%"
if "!PID!"=="" exit /b 1
tasklist /FI "PID eq !PID!" /NH 2>nul | findstr /R /C:" !PID! " >nul
if errorlevel 1 (
    del /q "%PID_FILE%" 2>nul
    exit /b 1
)
exit /b 0

:start_server
call :check_running
if "!ERRORLEVEL!"=="0" (
    echo Server is already running ^(PID: !PID!, http://%HOST%:%PORT%^)
    exit /b 0
)
for /f "usebackq delims=" %%I in (`powershell -NoProfile -Command "$p = Start-Process -FilePath '%PYTHON%' -ArgumentList '\"%PROJECT_DIR%mysite\manage.py\"','runserver','%HOST%:%PORT%','--noreload' -WorkingDirectory '%PROJECT_DIR%mysite' -WindowStyle Hidden -RedirectStandardOutput '%LOG_FILE%' -RedirectStandardError '%ERR_FILE%' -PassThru; $p.Id"`) do set "NEW_PID=%%I"
if "!NEW_PID!"=="" (
    echo Failed to start server.
    exit /b 1
)
echo !NEW_PID!>"%PID_FILE%"
echo Server started ^(PID: !NEW_PID!^) -^> http://%HOST%:%PORT%
echo Logs: %LOG_FILE%
exit /b 0

:stop_server
call :check_running
if not "!ERRORLEVEL!"=="0" (
    echo Server is not running.
    exit /b 0
)
taskkill /PID !PID! /T /F >nul 2>&1
del /q "%PID_FILE%" 2>nul
echo Server stopped ^(PID: !PID!^).
exit /b 0
