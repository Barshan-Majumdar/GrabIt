@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo Created .env from .env.example. Edit .env to set a strong JWT_SECRET and passwords.
    )
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [WARNING] ffmpeg not found on PATH. Video/audio merging will fail until ffmpeg is installed.
)

if not exist "venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo Failed to create venv. Make sure Python 3.11+ is installed.
        pause
        exit /b 1
    )
    echo Installing Python dependencies...
    venv\Scripts\python.exe -m pip install --upgrade pip
    venv\Scripts\python.exe -m pip install -r requirements.txt
)

echo Starting GrabIt server...
venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8765
