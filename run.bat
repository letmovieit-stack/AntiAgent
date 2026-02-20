@echo off
echo ============================================
echo   AntiAgent Server - Starting...
echo ============================================

cd /d "%~dp0"

REM Activate virtual environment
if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
) else (
    echo [WARNING] Virtual environment not found. Run: python -m venv venv
    echo           Then: venv\Scripts\activate && pip install -r requirements.txt
    pause
    exit /b 1
)

REM Start the server
echo Starting FastAPI server on http://0.0.0.0:8000 ...
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --reload

pause
