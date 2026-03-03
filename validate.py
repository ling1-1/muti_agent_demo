#!/usr/bin/env python3
"""Basic validation of the codebase."""

import sys
import os
from pathlib import Path

# Add src to Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

def check_imports():
    """Check if main modules can be imported."""
    modules_to_check = [
        ("config.settings", "settings"),
        ("src.agents.base_agent", "BaseAgent"),
        ("src.agents.planner", "PlannerAgent"),
        ("src.agents.project_manager", "ProjectManagerAgent"),
        ("src.agents.developer", "DeveloperAgent"),
        ("src.agents.tester", "TesterAgent"),
        ("src.tools.claude_cli", "ClaudeCLI"),
        ("src.tools.git_operations", "GitManager"),
        ("src.workflows.state", "ProjectState"),
        ("src.workflows.software_development", "SoftwareDevelopmentWorkflow"),
        ("src.api.server", "app"),
        ("src.storage.state_store", "StateStore"),
    ]

    print("Checking imports...")
    errors = []

    for module_name, attr_name in modules_to_check:
        try:
            module = __import__(module_name, fromlist=[attr_name])
            if attr_name:
                getattr(module, attr_name)
            print(f"  √ {module_name}.{attr_name if attr_name else ''}")
        except Exception as e:
            errors.append((module_name, attr_name, str(e)))
            print(f"  × {module_name}.{attr_name if attr_name else ''}: {e}")

    if errors:
        print(f"\nFound {len(errors)} import errors:")
        for module_name, attr_name, error in errors:
            print(f"  - {module_name}.{attr_name}: {error}")
        return False
    else:
        print("\nAll imports successful!")
        return True

def check_files_exist():
    """Check if required files exist."""
    required_files = [
        "requirements.txt",
        "pyproject.toml",
        ".env.example",
        "README.md",
        "src/main.py",
        "src/api/server.py",
        "src/api/websocket.py",
        "src/workflows/software_development.py",
        "config/settings.py",
        "config/prompts.py",
        "src/visualization/frontend/package.json",
        "src/visualization/frontend/src/App.tsx",
        "docker-compose.yml",
        "Dockerfile",
    ]

    print("\nChecking required files...")
    missing_files = []

    for file_path in required_files:
        if Path(file_path).exists():
            print(f"  √ {file_path}")
        else:
            missing_files.append(file_path)
            print(f"  × {file_path}")

    if missing_files:
        print(f"\nMissing {len(missing_files)} files:")
        for file_path in missing_files:
            print(f"  - {file_path}")
        return False
    else:
        print("\nAll required files exist!")
        return True

def main():
    """Run validation checks."""
    print("="*60)
    print("Engineering Agent Team - Codebase Validation")
    print("="*60)

    import_ok = check_imports()
    files_ok = check_files_exist()

    print("\n" + "="*60)
    print("Validation Summary:")
    print(f"  Imports: {'PASS' if import_ok else 'FAIL'}")
    print(f"  Files: {'PASS' if files_ok else 'FAIL'}")
    print("="*60)

    if import_ok and files_ok:
        print("\n[SUCCESS] Codebase validation successful!")
        return 0
    else:
        print("\n[FAILURE] Codebase validation failed!")
        return 1

if __name__ == "__main__":
    sys.exit(main())