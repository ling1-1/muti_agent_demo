@echo off
REM Startup script for Engineering Agent Team

echo ========================================
echo Engineering Agent Team - Startup Script
echo ========================================
echo.

REM Check if virtual environment exists
if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found!
    echo Please run: python -m venv .venv
    pause
    exit /b 1
)

REM Activate virtual environment
echo [1/4] Activating virtual environment...
call .venv\Scripts\activate.bat

REM Check if database is initialized
echo [2/4] Checking database...
python -c "from src.database import SessionLocal; db = SessionLocal(); db.close()" 2>nul
if errorlevel 1 (
    echo [INFO] Database not initialized. Running init_db.py...
    python init_db.py
    if errorlevel 1 (
        echo [ERROR] Database initialization failed!
        pause
        exit /b 1
    )
)

REM Start backend in a new window
echo [3/4] Starting backend server...
start "Backend Server" cmd /k "cd /d %CD% && .venv\Scripts\activate.bat && uvicorn src.api.server:app --reload --host 0.0.0.0 --port 8000"

REM Wait a bit for backend to start
timeout /t 3 /nobreak >nul

REM Start frontend in a new window
echo [4/4] Starting frontend...
start "Frontend Server" cmd /k "cd /d %CD%\src\visualization\frontend && npm start"

echo.
echo ========================================
echo Servers are starting...
echo ========================================
echo.
echo Backend:  http://localhost:8000
echo API Docs: http://localhost:8000/docs
echo Frontend: http://localhost:3000
echo.
echo Press any key to open browser...
pause >nul

REM Open browser
start http://localhost:3000

echo.
echo Servers are running in separate windows.
echo Close those windows to stop the servers.
echo.
pause