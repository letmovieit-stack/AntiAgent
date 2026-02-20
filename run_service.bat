@echo off
REM ============================================================
REM   AntiAgent — Windows Service Setup (Task Scheduler)
REM   Usage:
REM     run_service.bat              — Install auto-start task
REM     run_service.bat /uninstall   — Remove auto-start task
REM ============================================================

set TASK_NAME=AntiAgent Server
set SCRIPT_DIR=%~dp0

if /I "%~1"=="/uninstall" goto :uninstall

echo.
echo ============================================
echo   Installing AntiAgent as a startup task
echo ============================================
echo.

schtasks /Create /TN "%TASK_NAME%" /TR "\"%SCRIPT_DIR%run.bat\"" /SC ONLOGON /RL HIGHEST /F

if %ERRORLEVEL% EQU 0 (
    echo.
    echo [OK] Scheduled task "%TASK_NAME%" created successfully.
    echo     The server will start automatically when you log in.
    echo.
    echo To remove:  run_service.bat /uninstall
) else (
    echo.
    echo [ERROR] Failed to create scheduled task. Try running as Administrator.
)

goto :end

:uninstall
echo.
echo Removing scheduled task "%TASK_NAME%"...
schtasks /Delete /TN "%TASK_NAME%" /F
if %ERRORLEVEL% EQU 0 (
    echo [OK] Task removed.
) else (
    echo [ERROR] Failed to remove. It may not exist or try running as Administrator.
)

:end
pause
