#!/usr/bin/env python3
"""Complete system test - Frontend + Backend + Database integration."""

import sys
import asyncio
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.database import SessionLocal
from src.services.agent_model_service import AgentModelService
from src.models.llm_models import LLMProvider, LLMModel


def print_section(title):
    """Print a section header."""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_success(message):
    """Print success message."""
    print(f"[OK] {message}")


def print_error(message):
    """Print error message."""
    print(f"[FAIL] {message}")


def print_info(message):
    """Print info message."""
    print(f"[INFO] {message}")


async def test_database():
    """Test database connection and data."""
    print_section("Testing Database")

    try:
        db = SessionLocal()

        # Test providers
        providers = db.query(LLMProvider).all()
        print_success(f"Found {len(providers)} LLM providers")
        for p in providers:
            print(f"  - {p.name} ({p.provider_type})")

        # Test models
        models = db.query(LLMModel).all()
        print_success(f"Found {len(models)} LLM models")
        for m in models:
            print(f"  - {m.name} (Provider ID: {m.provider_id})")

        # Test agent service
        service = AgentModelService(db)
        assignments = service.get_all_assignments()
        print_success(f"Found {len(assignments)} agent assignments")
        for role, assignment in assignments.items():
            if assignment:
                model_info = service.get_agent_model(role)
                print(f"  - {role}: {model_info['model_name']}")

        db.close()
        return True

    except Exception as e:
        print_error(f"Database test failed: {e}")
        return False


async def test_backend_api():
    """Test backend API endpoints."""
    print_section("Testing Backend API")

    try:
        import httpx

        base_url = "http://localhost:8000"

        async with httpx.AsyncClient(timeout=5.0) as client:
            # Test health endpoint
            try:
                response = await client.get(f"{base_url}/health")
                if response.status_code == 200:
                    print_success("Health check endpoint working")
                else:
                    print_error(f"Health check failed: {response.status_code}")
            except Exception as e:
                print_error(f"Backend not running: {e}")
                print_info("Please start backend: uvicorn src.api.server:app --reload")
                return False

            # Test providers endpoint
            response = await client.get(f"{base_url}/api/models/providers")
            if response.status_code == 200:
                providers = response.json()
                print_success(f"Providers API working ({len(providers)} providers)")
            else:
                print_error(f"Providers API failed: {response.status_code}")

            # Test models endpoint
            response = await client.get(f"{base_url}/api/models/models")
            if response.status_code == 200:
                models = response.json()
                print_success(f"Models API working ({len(models)} models)")
            else:
                print_error(f"Models API failed: {response.status_code}")

            # Test agent defaults endpoint
            response = await client.get(f"{base_url}/api/models/agents/defaults")
            if response.status_code == 200:
                defaults = response.json()
                print_success(f"Agent defaults API working ({len(defaults)} assignments)")
            else:
                print_error(f"Agent defaults API failed: {response.status_code}")

            # Test projects endpoint
            response = await client.get(f"{base_url}/api/projects")
            if response.status_code == 200:
                data = response.json()
                projects = data.get('projects', [])
                print_success(f"Projects API working ({len(projects)} projects)")
            else:
                print_error(f"Projects API failed: {response.status_code}")

        return True

    except Exception as e:
        print_error(f"API test failed: {e}")
        return False


async def test_frontend():
    """Test frontend availability."""
    print_section("Testing Frontend")

    try:
        import httpx

        frontend_url = "http://localhost:3000"

        async with httpx.AsyncClient(timeout=5.0) as client:
            try:
                response = await client.get(frontend_url)
                if response.status_code == 200:
                    print_success("Frontend is running")
                    print_info(f"Access at: {frontend_url}")
                else:
                    print_error(f"Frontend returned: {response.status_code}")
            except Exception as e:
                print_error(f"Frontend not running: {e}")
                print_info("Please start frontend: cd src/visualization/frontend && npm start")
                return False

        return True

    except Exception as e:
        print_error(f"Frontend test failed: {e}")
        return False


def print_system_status():
    """Print system status and URLs."""
    print_section("System Status")

    print("\n[SERVICES]")
    print("  Backend API:  http://localhost:8000")
    print("  API Docs:     http://localhost:8000/docs")
    print("  Frontend:     http://localhost:3000")

    print("\n[FRONTEND PAGES]")
    print("  1. Dashboard (Workflow Monitor)")
    print("  2. Project Management")
    print("  3. Agent Configuration")
    print("  4. Model Management")

    print("\n[DATABASE]")
    print("  Database: muti_agent_db (MySQL)")
    print("  Tables: llm_providers, llm_models, agent_model_assignments")


def print_next_steps():
    """Print next steps for the user."""
    print_section("Next Steps")

    print("\n[QUICK START]")
    print("  1. Run: start.bat")
    print("     (This will start both backend and frontend)")
    print()
    print("  2. Open browser: http://localhost:3000")
    print()
    print("  3. Navigate to 'Project Management'")
    print()
    print("  4. Click 'Create New Project'")
    print()
    print("  5. Fill in project details and click 'Create'")

    print("\n[MANUAL START]")
    print("  Backend:")
    print("    .venv\\Scripts\\activate")
    print("    uvicorn src.api.server:app --reload")
    print()
    print("  Frontend:")
    print("    cd src\\visualization\\frontend")
    print("    npm install  # First time only")
    print("    npm start")

    print("\n[CONFIGURATION]")
    print("  - Add cc-switch: Go to 'Model Management' > 'Add Provider'")
    print("  - Configure agents: Go to 'Agent Configuration'")
    print("  - View projects: Go to 'Project Management'")

    print("\n[DOCUMENTATION]")
    print("  - Frontend Guide: FRONTEND_GUIDE.md")
    print("  - Integration Summary: INTEGRATION_SUMMARY.md")
    print("  - Quick Start: QUICK_START.md")


async def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("  ENGINEERING AGENT TEAM - SYSTEM TEST")
    print("=" * 60)

    results = {}

    # Test 1: Database
    results['database'] = await test_database()

    # Test 2: Backend API
    results['backend'] = await test_backend_api()

    # Test 3: Frontend
    results['frontend'] = await test_frontend()

    # Print summary
    print_section("Test Summary")
    print(f"\nDatabase:  {'[PASSED]' if results['database'] else '[FAILED]'}")
    print(f"Backend:   {'[PASSED]' if results['backend'] else '[FAILED]'}")
    print(f"Frontend:  {'[PASSED]' if results['frontend'] else '[FAILED]'}")

    all_passed = all(results.values())

    if all_passed:
        print("\n[SUCCESS] All tests passed!")
        print_system_status()
        print_next_steps()
        return 0
    else:
        print("\n[WARNING] Some tests failed.")
        print("\nMake sure:")
        print("  1. Database is initialized: python init_db.py")
        print("  2. Backend is running: uvicorn src.api.server:app --reload")
        print("  3. Frontend is running: cd src/visualization/frontend && npm start")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)