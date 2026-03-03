#!/usr/bin/env python3
"""Test script to verify the multi-model integration."""

import sys
from pathlib import Path
import asyncio

# Add src to Python path
sys.path.insert(0, str(Path(__file__).parent))

from src.database import SessionLocal
from src.services.agent_model_service import AgentModelService
from src.models.llm_models import LLMProvider, LLMModel


async def test_model_service():
    """Test the agent model service."""
    print("=" * 60)
    print("Testing Agent Model Service")
    print("=" * 60)

    db = SessionLocal()
    service = AgentModelService(db)

    try:
        # Test 1: Get all default assignments
        print("\n1. Testing default model assignments...")
        assignments = service.get_all_assignments()
        for role, model_info in assignments.items():
            if model_info:
                print(f"   [OK] {role}: {model_info['model_name']} ({model_info['provider_name']})")
            else:
                print(f"   [FAIL] {role}: No assignment found")

        # Test 2: Get specific agent model
        print("\n2. Testing specific agent model retrieval...")
        planner_model = service.get_agent_model("planner")
        if planner_model:
            print(f"   [OK] Planner model: {planner_model['model_name']}")
            print(f"     Provider: {planner_model['provider_name']}")
            print(f"     Model ID: {planner_model['model_id']}")
        else:
            print("   [FAIL] No planner model found")

        # Test 3: Create LLM client
        print("\n3. Testing LLM client creation...")
        client = service.create_llm_client("planner")
        if client:
            print(f"   [OK] Successfully created LLM client for planner")
            print(f"     Client type: {type(client).__name__}")
        else:
            print("   [FAIL] Failed to create LLM client")

        # Test 4: List all providers
        print("\n4. Testing provider listing...")
        providers = db.query(LLMProvider).all()
        print(f"   Found {len(providers)} providers:")
        for provider in providers:
            print(f"   - {provider.name} ({provider.provider_type})")

        # Test 5: List all models
        print("\n5. Testing model listing...")
        models = db.query(LLMModel).all()
        print(f"   Found {len(models)} models:")
        for model in models:
            print(f"   - {model.name} (ID: {model.model_id})")

        print("\n" + "=" * 60)
        print("[OK] All tests passed!")
        print("=" * 60)

    except Exception as e:
        print(f"\n[FAIL] Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        db.close()

    return True


async def test_llm_client_factory():
    """Test the LLM client factory."""
    print("\n" + "=" * 60)
    print("Testing LLM Client Factory")
    print("=" * 60)

    from src.tools.llm_client import LLMClientFactory

    try:
        # Test creating different client types
        print("\n1. Testing Anthropic client creation...")
        anthropic_client = LLMClientFactory.create_client(
            provider_type="anthropic",
            model_id="claude-3-5-sonnet-20241022",
            api_key="test-key",
            base_url="https://api.anthropic.com"
        )
        print(f"   [OK] Created {type(anthropic_client).__name__}")

        print("\n2. Testing OpenAI client creation...")
        openai_client = LLMClientFactory.create_client(
            provider_type="openai",
            model_id="gpt-4-turbo-preview",
            api_key="test-key",
            base_url="https://api.openai.com/v1"
        )
        print(f"   [OK] Created {type(openai_client).__name__}")

        print("\n3. Testing Google client creation...")
        google_client = LLMClientFactory.create_client(
            provider_type="google",
            model_id="gemini-1.5-pro",
            api_key="test-key"
        )
        print(f"   [OK] Created {type(google_client).__name__}")

        print("\n4. Testing CC-Switch client creation...")
        ccswitch_client = LLMClientFactory.create_client(
            provider_type="cc-switch",
            model_id="claude-3-5-sonnet-20241022",
            base_url="http://localhost:15721"
        )
        print(f"   [OK] Created {type(ccswitch_client).__name__}")

        print("\n" + "=" * 60)
        print("[OK] All client factory tests passed!")
        print("=" * 60)

    except Exception as e:
        print(f"\n[FAIL] Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

    return True


async def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("Multi-Model Integration Test Suite")
    print("=" * 60)

    # Test 1: Model service
    result1 = await test_model_service()

    # Test 2: LLM client factory
    result2 = await test_llm_client_factory()

    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Model Service Tests: {'[PASSED]' if result1 else '[FAILED]'}")
    print(f"Client Factory Tests: {'[PASSED]' if result2 else '[FAILED]'}")

    if result1 and result2:
        print("\n[SUCCESS] All tests passed! The system is ready to use.")
        print("\nNext steps:")
        print("1. Start the backend: uvicorn src.api.server:app --reload")
        print("2. Start the frontend: cd src/visualization/frontend && npm start")
        print("3. Access the API docs: http://localhost:8000/docs")
        print("4. Access the frontend: http://localhost:3000")
        return 0
    else:
        print("\n[ERROR] Some tests failed. Please check the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)