#!/usr/bin/env python3
"""Quick diagnostic for frontend issues."""

import urllib.request
import urllib.error
import json
import sys

def check_url(url, timeout=10):
    """Check if URL is accessible."""
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return {
                "status": response.status,
                "content_type": response.headers.get('Content-Type'),
                "success": True
            }
    except urllib.error.HTTPError as e:
        return {
            "status": e.code,
            "error": f"HTTP Error: {e.code} {e.reason}",
            "success": False
        }
    except urllib.error.URLError as e:
        return {
            "status": "error",
            "error": f"URL Error: {e.reason}",
            "success": False
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e),
            "success": False
        }

def main():
    print("Frontend Diagnostic")
    print("=" * 50)

    # Check frontend
    print("\n1. Checking frontend (http://localhost:3000)...")
    frontend = check_url("http://localhost:3000")
    if frontend["success"]:
        print(f"   ✓ Status: {frontend['status']}")
        print(f"   Content-Type: {frontend.get('content_type', 'unknown')}")
    else:
        print(f"   ✗ Error: {frontend.get('error', 'Unknown error')}")

    # Check backend
    print("\n2. Checking backend API (http://localhost:8000)...")
    backend = check_url("http://localhost:8000/health")
    if backend["success"]:
        print(f"   ✓ Status: {backend['status']}")
    else:
        print(f"   ✗ Error: {backend.get('error', 'Unknown error')}")

    # Check API endpoints
    print("\n3. Checking API endpoints...")
    endpoints = [
        ("http://localhost:8000/", "Root"),
        ("http://localhost:8000/api/projects", "Projects API"),
        ("http://localhost:8000/docs", "API Docs")
    ]

    for url, name in endpoints:
        result = check_url(url, timeout=5)
        if result["success"]:
            print(f"   ✓ {name}: HTTP {result['status']}")
        else:
            print(f"   ✗ {name}: {result.get('error', 'Failed')}")

    # Check WebSocket endpoint (simplified)
    print("\n4. Checking WebSocket readiness...")
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        result = sock.connect_ex(('localhost', 8000))
        if result == 0:
            print("   ✓ WebSocket port (8000) is open")
        else:
            print(f"   ✗ WebSocket port (8000) connection failed: {result}")
        sock.close()
    except Exception as e:
        print(f"   ✗ WebSocket check error: {e}")

    print("\n" + "=" * 50)
    print("Troubleshooting Suggestions:")

    if not frontend["success"]:
        print("\n1. Frontend not responding:")
        print("   - Ensure Vite dev server is running: cd src/visualization/frontend && npm run dev")
        print("   - Check for errors in the terminal where npm run dev is running")
        print("   - Try accessing http://localhost:3000 in browser with developer tools open (F12)")
        print("   - Check browser console for JavaScript errors")

    if not backend["success"]:
        print("\n2. Backend not responding:")
        print("   - Ensure backend server is running: uvicorn src.api.server:app --reload")
        print("   - Check for Python errors in the backend terminal")
        print("   - Verify .env file exists with ANTHROPIC_API_KEY")
        print("   - Check if port 8000 is available: netstat -an | findstr :8000")

    # Check if API proxy is working
    print("\n3. API Proxy configuration:")
    print("   - Frontend Vite config proxies /api to http://localhost:8000")
    print("   - Test proxy: curl http://localhost:3000/api/health")
    print("   - Should return same as http://localhost:8000/health")

    print("\n4. Common issues:")
    print("   - CORS issues: Backend CORS configured for http://localhost:3000")
    print("   - WebSocket connection: Frontend connects to ws://localhost:8000/ws")
    print("   - Missing dependencies: Run 'npm install' in frontend directory")
    print("   - Build errors: Check TypeScript compilation")

    print("\n5. Quick fixes:")
    print("   a) Restart backend: uvicorn src.api.server:app --reload")
    print("   b) Restart frontend: cd src/visualization/frontend && npm run dev")
    print("   c) Clear browser cache or try incognito mode")
    print("   d) Check both terminals for error messages")

if __name__ == "__main__":
    main()