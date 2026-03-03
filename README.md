# Engineering Agent Team based on LangGraph

A multi-agent system for automated software development workflow using LangGraph, featuring Planner → PM → Dev(Claude Code) → Tester → iterative fixing workflow with real-time visualization.

## Features

- **Multi-Agent Collaboration**: Planner, Project Manager, Developer, Tester agents working together
- **LangGraph Workflow**: State-driven execution with conditional transitions
- **Hybrid Claude Integration**: Claude API for code generation + Claude Code CLI for execution
- **Real-time Visualization**: React dashboard with WebSocket updates
- **Git Integration**: Automatic version control and project tracking
- **Modular Design**: Extensible agent and tool system

## Architecture

```
┌─────────────────┐    ┌──────────────┐    ┌──────────────┐
│   React Frontend│◄──►│  FastAPI     │◄──►│  LangGraph   │
│   Dashboard     │    │  Backend     │    │  Workflow    │
└─────────────────┘    └──────────────┘    └──────────────┘
                                │
                                ▼
                        ┌──────────────┐
                        │   Agents     │
                        │  + Tools     │
                        └──────────────┘
```

## Quick Start

### Prerequisites

- Python 3.9+
- Node.js 16+ (for frontend)
- Anthropic API key
- Git

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd muti_agent_demo
```

2. Set up Python environment:
```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

3. Configure environment:
```bash
cp .env.example .env
# Edit .env with your Anthropic API key and settings
```

4. Initialize database:
```bash
alembic upgrade head
```

5. Start the backend:
```bash
uvicorn src.api.server:app --reload
```

6. Set up and start frontend:
```bash
cd src/visualization/frontend
npm install
npm start
```

7. Open browser to:
- Backend API: http://localhost:8000
- Frontend: http://localhost:3000
- API Documentation: http://localhost:8000/docs

## Usage

### Starting a New Project

```bash
# Using CLI
muti-agent --project "Create a simple calculator"

# Using API
curl -X POST http://localhost:8000/api/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "calculator", "description": "Simple calculator app"}'
```

### Monitoring Progress

Access the dashboard at http://localhost:3000 to view:
- Real-time workflow execution
- Agent activity logs
- Project progress metrics
- Code quality reports

## Agent Roles

### 1. Planner
- Analyzes project requirements
- Creates architecture design
- Defines technology stack

### 2. Project Manager (PM)
- Breaks down tasks
- Sets priorities and deadlines
- Manages dependencies

### 3. Developer (Dev)
- Implements code using Claude API
- Executes commands via Claude Code CLI
- Integrates components

### 4. Tester
- Creates and runs test cases
- Evaluates code quality
- Reports issues for fixing

## Configuration

See `config/settings.py` for all configurable options:

- **Agent Settings**: Prompt templates, model parameters
- **Workflow Settings**: Iteration limits, timeout values
- **Git Settings**: Repository paths, user configuration
- **API Settings**: Claude model, rate limits

## Development

### Project Structure

```
src/
├── main.py                 # Application entry point
├── workflows/              # LangGraph workflow definitions
├── agents/                 # Agent implementations
├── tools/                  # Tool integrations
├── api/                    # FastAPI server and routes
├── storage/                # State persistence
├── visualization/frontend/ # React frontend
└── config/                 # Configuration management
```

### Adding New Agents

1. Create agent class in `src/agents/`
2. Implement required methods
3. Add to workflow in `src/workflows/software_development.py`
4. Update prompts in `config/prompts.py`

### Extending Tools

1. Create tool class in `src/tools/`
2. Implement tool execution logic
3. Register tool in agent configuration
4. Update API endpoints if needed

## Testing

```bash
# Run all tests
pytest

# Run specific test category
pytest tests/test_agents.py
pytest tests/test_workflows.py
pytest tests/test_api.py
```

## Deployment

### Docker

```bash
# Build and run with Docker Compose
docker-compose up --build

# Production deployment
docker-compose -f docker-compose.prod.yml up -d
```

### Environment Variables

Required environment variables:
- `ANTHROPIC_API_KEY`: Your Anthropic API key
- `DATABASE_URL`: Database connection string
- `SECRET_KEY`: Application secret key

## License

MIT

## Support

For issues and feature requests, please use the issue tracker.