#!/usr/bin/env python3
"""Diagnostic script for Engineering Agent Team application."""

import sys
import os
import asyncio
import aiohttp
import json
from pathlib import Path

async def check_backend():
    """Check if backend server is running."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get('http://localhost:8000/health', timeout=5) as response:
                if response.status == 200:
                    data = await response.json()
                    return {
                        "status": "running",
                        "data": data
                    }
                else:
                    return {
                        "status": "error",
                        "error": f"HTTP {response.status}"
                    }
    except Exception as e:
        return {
            "status": "not_running",
            "error": str(e)
        }

async def check_frontend():
    """Check if frontend server is running."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get('http://localhost:3000', timeout=5) as response:
                if response.status == 200:
                    return {
                        "status": "running",
                        "content_type": response.headers.get('Content-Type', '')
                    }
                else:
                    return {
                        "status": "error",
                        "error": f"HTTP {response.status}"
                    }
    except Exception as e:
        return {
            "status": "not_running",
            "error": str(e)
        }

async def check_api_endpoints():
    """Check key API endpoints."""
    endpoints = [
        ("/", "Root endpoint"),
        ("/api/projects", "Projects API"),
        ("/docs", "API documentation")
    ]

    results = []
    async with aiohttp.ClientSession() as session:
        for endpoint, description in endpoints:
            try:
                async with session.get(f'http://localhost:8000{endpoint}', timeout=5) as response:
                    results.append({
                        "endpoint": endpoint,
                        "description": description,
                        "status": response.status,
                        "ok": response.status < 400
                    })
            except Exception as e:
                results.append({
                    "endpoint": endpoint,
                    "description": description,
                    "status": "error",
                    "error": str(e)
                })

    return results

async def check_websocket():
    """Check WebSocket connection."""
    try:
        import websockets
        async with websockets.connect('ws://localhost:8000/ws/test', timeout=5) as ws:
            await ws.send(json.dumps({"type": "ping"}))
            response = await asyncio.wait_for(ws.recv(), timeout=5)
            return {
                "status": "connected",
                "response": json.loads(response)
            }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }

async def check_dependencies():
    """Check if required dependencies are installed."""
    dependencies = [
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("langgraph", "LangGraph"),
        ("anthropic", "Anthropic API"),
        ("gitpython", "GitPython"),
        ("websockets", "WebSockets"),
        ("aiohttp", "AIOHTTP (for diagnostics)")
    ]

    results = []
    for module_name, display_name in dependencies:
        try:
            __import__(module_name)
            results.append({
                "module": display_name,
                "status": "installed"
            })
        except ImportError:
            results.append({
                "module": display_name,
                "status": "missing"
            })

    return results

async def check_config():
    """Check configuration files."""
    config_files = [
        (".env", "Environment variables"),
        ("config/settings.py", "Settings module"),
        ("config/prompts.py", "Prompts module"),
        ("src/visualization/frontend/package.json", "Frontend package.json")
    ]

    results = []
    for file_path, description in config_files:
        path = Path(file_path)
        if path.exists():
            results.append({
                "file": description,
                "status": "exists",
                "size": path.stat().st_size if path.is_file() else 0
            })
        else:
            results.append({
                "file": description,
                "status": "missing"
            })

    return results

async def main():
    """Run all diagnostic checks."""
    print("=" * 60)
    print("Engineering Agent Team - Diagnostic Report")
    print("=" * 60)

    print("\n1. Checking backend server...")
    backend_result = await check_backend()
    print(f"   Status: {backend_result['status']}")
    if 'error' in backend_result:
        print(f"   Error: {backend_result['error']}")

    print("\n2. Checking frontend server...")
    frontend_result = await check_frontend()
    print(f"   Status: {frontend_result['status']}")
    if 'error' in frontend_result:
        print(f"   Error: {frontend_result['error']}")

    print("\n3. Checking API endpoints...")
    api_results = await check_api_endpoints()
    for result in api_results:
        status = result.get('status', 'unknown')
        if isinstance(status, int):
            status = f"HTTP {status}"
        print(f"   {result['endpoint']} ({result['description']}): {status}")

    print("\n4. Checking WebSocket...")
    ws_result = await check_websocket()
    print(f"   Status: {ws_result['status']}")
    if 'error' in ws_result:
        print(f"   Error: {ws_result['error']}")

    print("\n5. Checking dependencies...")
    deps = await check_dependencies()
    for dep in deps:
        status = "✓" if dep['status'] == 'installed' else "✗"
        print(f"   {status} {dep['module']}")

    print("\n6. Checking configuration...")
    configs = await check_config()
    for config in configs:
        status = "✓" if config['status'] == 'exists' else "✗"
        print(f"   {status} {config['file']}")

    print("\n" + "=" * 60)
    print("Diagnostic Summary:")

    # Provide troubleshooting suggestions
    issues = []

    if backend_result['status'] != 'running':
        issues.append("Backend server is not running")

    if frontend_result['status'] != 'running':
        issues.append("Frontend server is not running")

    missing_deps = [d['module'] for d in deps if d['status'] == 'missing']
    if missing_deps:
        issues.append(f"Missing dependencies: {', '.join(missing_deps)}")

    if issues:
        print("\nIssues detected:")
        for issue in issues:
            print(f"  - {issue}")

        print("\nTroubleshooting steps:")
        if backend_result['status'] != 'running':
            print("  1. Start backend server: uvicorn src.api.server:app --reload")

        if frontend_result['status'] != 'running':
            print("  2. Start frontend server: cd src/visualization/frontend && npm run dev")

        if missing_deps:
            print("  3. Install missing dependencies: pip install -e '.[dev]'")

        print("\n  4. Check if ports are available:")
        print("     - Backend: port 8000")
        print("     - Frontend: port 3000")

        print("\n  5. Check configuration:")
        print("     - Ensure .env file exists with ANTHROPIC_API_KEY")
        print("     - Check config/settings.py for correct settings")
    else:
        print("\n✓ All systems operational!")
        print("\nAccess URLs:")
        print("  - Frontend: http://localhost:3000")
        print("  - Backend API: http://localhost:8000")
        print("  - API Docs: http://localhost:8000/docs")

    print("\n" + "=" * 60)

if __name__ == "__main__":
    # Check if required diagnostic dependencies are installed
    try:
        import aiohttp
        import websockets
        asyncio.run(main())
    except ImportError:
        print("Installing diagnostic dependencies...")
        import subprocess
        subprocess.check_call([sys.executable, "-m", "pip", "install", "aiohttp", "websockets"])

        print("\nRe-running diagnostics...")
        asyncio.run(main())