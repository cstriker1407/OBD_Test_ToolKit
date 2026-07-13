@echo off
cd /d %~dp0

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found.
    pause
    exit /b 1
)

python inline_common.py
pause
