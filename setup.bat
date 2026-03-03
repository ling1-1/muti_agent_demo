@echo off
REM Engineering Agent Team Setup Script for Windows

echo =========================================
echo Engineering Agent Team Setup
echo =========================================

REM Check Python version
echo Checking Python version...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is required but not found
    echo Please install Python 3.8 or higher from https://www.python.org/downloads/
    exit /b 1
)

REM Check Python version is 3.8+
python -c "import sys; exit(0 if sys.version_info >= (3, 8) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.8 or higher is required
    echo Current version:
    python --version
    echo Please upgrade Python from https://www.python.org/downloads/
    exit /b 1
)
echo [OK] Python version check passed

REM Create virtual environment
echo Creating virtual environment...
python -m venv .venv

REM Activate virtual environment
echo Activating virtual environment...
call .venv\Scripts\activate.bat
if errorlevel 1 (
    echo Could not activate virtual environment
    exit /b 1
)

REM Upgrade pip
echo Upgrading pip...
python -m pip install --upgrade pip

REM Install dependencies
echo Installing Python dependencies...
pip install -e ".[dev]"

REM Create .env file if it doesn't exist
if not exist ".env" (
    echo Creating .env file from template...
    copy .env.example .env >nul
    echo Please edit .env file to add your Anthropic API key
)

REM Initialize database
echo Initializing database...
mkdir data 2>nul
python -c "from src.storage.state_store import StateStore; store = StateStore(); print('Database initialized')" 2>nul || echo Database initialization may require dependencies

REM Setup git repository for projects
echo Setting up Git repository for projects...
mkdir projects 2>nul
cd projects
git init >nul 2>&1 || echo Git may not be installed, but projects directory created
cd ..

REM Frontend setup
echo Setting up frontend...
cd src\visualization\frontend
call npm install 2>nul || echo npm may not be installed, skipping frontend setup
cd ..\..\..

echo.
echo =========================================
echo Setup Complete!
echo =========================================
echo.
echo Next steps:
echo 1. Edit .env file and add your Anthropic API key
echo 2. Activate the virtual environment:
echo    .venv\Scripts\activate.bat
echo 3. Start the backend server:
echo    uvicorn src.api.server:app --reload
echo 4. In a new terminal, start the frontend:
echo    cd src\visualization\frontend && npm run dev
echo 5. Open browser to http://localhost:3000
echo.
echo Or run a workflow directly:
echo    python src/main.py --project "My Project" --description "Project description"
echo.