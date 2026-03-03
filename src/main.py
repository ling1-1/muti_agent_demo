#!/usr/bin/env python3
"""Main entry point for Engineering Agent Team application."""

import asyncio
import argparse
import logging
import sys
from pathlib import Path

# Add src to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.workflows.software_development import SoftwareDevelopmentWorkflow
from config.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_workflow_cli(project_name: str, project_description: str, config: dict):
    """Run workflow from CLI.

    Args:
        project_name: Name of the project
        project_description: Description of the project
        config: Configuration dictionary
    """
    logger.info(f"Starting workflow for project: {project_name}")

    try:
        workflow = SoftwareDevelopmentWorkflow()
        result = await workflow.run(project_name, project_description, config)

        # Print summary
        print("\n" + "="*60)
        print("WORKFLOW COMPLETED")
        print("="*60)
        print(f"Project: {result.get('project_name')}")
        print(f"Status: {result.get('workflow_status')}")
        print(f"Total tasks: {result.get('total_tasks', 0)}")
        print(f"Completed tasks: {result.get('completed_tasks_count', 0)}")
        print(f"Success rate: {result.get('success_rate', 0):.1%}")
        print(f"Files created: {len(result.get('files_created', []))}")
        print(f"Git branch: {result.get('git_branch', 'N/A')}")

        if result.get('errors'):
            print(f"\nErrors encountered: {len(result['errors'])}")
            for error in result['errors']:
                print(f"  - {error.get('error_message')}")

        if result.get('files_created'):
            print(f"\nFiles created:")
            for file in result.get('files_created', []):
                print(f"  - {file}")

        print("\n" + "="*60)

    except Exception as e:
        logger.error(f"Workflow execution failed: {e}", exc_info=True)
        print(f"\nError: {e}", file=sys.stderr)
        sys.exit(1)


async def start_api_server():
    """Start the FastAPI server."""
    import uvicorn
    logger.info(f"Starting API server on {settings.host}:{settings.port}")
    uvicorn.run(
        "src.api.server:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Engineering Agent Team - Multi-agent software development workflow"
    )
    parser.add_argument(
        "--project",
        help="Project name (for CLI mode)"
    )
    parser.add_argument(
        "--description",
        help="Project description (for CLI mode)"
    )
    parser.add_argument(
        "--config",
        help="Configuration file (JSON/YAML)"
    )
    parser.add_argument(
        "--server",
        action="store_true",
        help="Start API server instead of running workflow"
    )
    parser.add_argument(
        "--list-agents",
        action="store_true",
        help="List available agents"
    )
    parser.add_argument(
        "--version",
        action="version",
        version="Engineering Agent Team 0.1.0"
    )

    args = parser.parse_args()

    if args.list_agents:
        print("Available agents:")
        print("  - planner: Analyzes requirements and creates architectural plans")
        print("  - project_manager: Breaks down plans into executable tasks")
        print("  - developer: Implements tasks using Claude API and CLI")
        print("  - tester: Tests implementations and ensures quality standards")
        return

    if args.server:
        asyncio.run(start_api_server())
    elif args.project:
        # CLI mode
        if not args.description:
            print("Error: --description is required when using --project", file=sys.stderr)
            sys.exit(1)

        config = {}
        if args.config:
            import yaml
            try:
                with open(args.config, 'r') as f:
                    config = yaml.safe_load(f) or {}
            except Exception as e:
                print(f"Error loading config file: {e}", file=sys.stderr)
                sys.exit(1)

        asyncio.run(run_workflow_cli(args.project, args.description, config))
    else:
        # Default: start API server
        asyncio.run(start_api_server())


if __name__ == "__main__":
    main()