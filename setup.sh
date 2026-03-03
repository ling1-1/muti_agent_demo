#!/bin/bash

# Engineering Agent Team Setup Script

set -e

echo "========================================="
echo "Engineering Agent Team Setup"
echo "========================================="

# Check Python version
echo "Checking Python version..."
python3 --version || { echo "Python 3 is required"; exit 1; }

# Create virtual environment
echo "Creating virtual environment..."
python3 -m venv .venv

# Activate virtual environment
echo "Activating virtual environment..."
if [ -f ".venv/bin/activate" ]; then
    source .venv/bin/activate
elif [ -f ".venv/Scripts/activate" ]; then
    source .venv/Scripts/activate
else
    echo "Could not find virtual environment activation script"
    exit 1
fi

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip

# Install dependencies
echo "Installing Python dependencies..."
pip install -e ".[dev]"

# Create .env file if it doesn't exist
if [ ! -f ".env" ]; then
    echo "Creating .env file from template..."
    cp .env.example .env
    echo "Please edit .env file to add your Anthropic API key"
fi

# Initialize database
echo "Initializing database..."
mkdir -p data
python -c "from src.storage.state_store import StateStore; store = StateStore(); print('Database initialized')" || echo "Database initialization may require dependencies"

# Setup git repository for projects
echo "Setting up Git repository for projects..."
mkdir -p projects
cd projects
git init || echo "Git may not be installed, but projects directory created"
cd ..

# Frontend setup
echo "Setting up frontend..."
cd src/visualization/frontend
npm install || { echo "npm may not be installed, skipping frontend setup"; }
cd ../../..

echo ""
echo "========================================="
echo "Setup Complete!"
echo "========================================="
echo ""
echo "Next steps:"
echo "1. Edit .env file and add your Anthropic API key"
echo "2. Activate the virtual environment:"
echo "   - On Unix: source .venv/bin/activate"
echo "   - On Windows: .venv\\Scripts\\activate"
echo "3. Start the backend server:"
echo "   uvicorn src.api.server:app --reload"
echo "4. In a new terminal, start the frontend:"
echo "   cd src/visualization/frontend && npm run dev"
echo "5. Open browser to http://localhost:3000"
echo ""
echo "Or run a workflow directly:"
echo "   python src/main.py --project \"My Project\" --description \"Project description\""
echo ""