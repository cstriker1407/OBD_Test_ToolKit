@echo off
cd /d %~dp0

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found. Please install Python 3.10+
    pause
    exit /b 1
)

python -c "import flask" >nul 2>nul
if errorlevel 1 (
    echo [INFO] First run, installing dependencies...
    python -m pip install -r requirements.txt
)

echo.
echo ============================================================
echo OBD Test ToolKit Web Server
echo Browser: http://localhost:8081
echo Press Ctrl+C to quit
echo ============================================================
echo.

python web\app.py
pause
