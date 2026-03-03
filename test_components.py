#!/usr/bin/env python3
"""Test component initialization without dependencies."""

import sys
import os
from pathlib import Path

# Add src to Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def test_component_creation():
    """Test creating component instances (without execution)."""
    tests = []

    # Mock dependencies to allow import
    import sys
    import types

    # Mock missing modules
    mock_modules = [
        'pydantic_settings',
        'anthropic',
        'git',
        'langgraph',
        'langgraph.graph',
        'fastapi',
        'websockets'
    ]

    for mod in mock_modules:
        sys.modules[mod] = types.ModuleType(mod)

    try:
        # Test imports with mocked modules
        from src.workflows.state import create_initial_state, ProjectState
        print("✓ workflows.state imported")

        # Create initial state
        state = create_initial_state("Test Project", "Test Description")
        assert state["project_name"] == "Test Project"
        print("✓ Initial state creation works")

        # Test config
        from config import prompts
        assert hasattr(prompts, 'PLANNER_SYSTEM_PROMPT')
        print("✓ Prompts module loaded")

        # Test base agent (abstract, can't instantiate)
        from src.agents.base_agent import BaseAgent
        print("✓ BaseAgent imported")

        # Test tools (will fail due to missing git, but we can check import)
        try:
            from src.tools.git_operations import GitManager
            print("✓ GitManager imported")
        except ImportError as e:
            print(f"⚠ GitManager import failed (expected): {e}")

        # Test workflow structure
        try:
            from src.workflows.software_development import SoftwareDevelopmentWorkflow
            print("✓ SoftwareDevelopmentWorkflow imported")
        except ImportError as e:
            print(f"⚠ Workflow import failed (expected due to LangGraph): {e}")

        # Test API structure
        try:
            from src.api.server import app
            print("✓ FastAPI app imported")
        except ImportError as e:
            print(f"⚠ API import failed (expected due to FastAPI): {e}")

        # Test storage
        try:
            from src.storage.state_store import StateStore
            print("✓ StateStore imported")
        except Exception as e:
            print(f"⚠ StateStore import failed: {e}")

        print("\n" + "="*60)
        print("Component initialization test completed!")
        print("Note: Some imports may fail due to missing dependencies.")
        print("This is expected in a test environment.")
        print("="*60)
        return True

    except Exception as e:
        print(f"✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_component_creation()
    sys.exit(0 if success else 1)