#!/usr/bin/env python3
"""Initialize database with sample LLM providers and models."""

import sys
from pathlib import Path

# Add src to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import engine, SessionLocal
from src.models.llm_models import Base, LLMProvider, LLMModel, AgentModelAssignment
from sqlalchemy.orm import Session
from datetime import datetime


def create_sample_data(db: Session):
    """Create sample LLM providers and models."""

    # Check if data already exists
    existing_providers = db.query(LLMProvider).count()
    if existing_providers > 0:
        print(f"Database already has {existing_providers} providers. Skipping sample data creation.")
        print("To reset database, manually delete the database file and run this script again.")
        return False

    print("Creating sample LLM providers and models...")

    # 1. Anthropic Provider
    anthropic = LLMProvider(
        name="Anthropic",
        provider_type="anthropic",
        base_url="https://api.anthropic.com",
        api_key="sk-ant-oat01-dRef56lGju4KvaCgw0msfIxtqaGHduiM",  # This should be encrypted in production
        config={"version": "2023-06-01"},
        is_active=True
    )
    db.add(anthropic)

    # 2. OpenAI Provider
    openai = LLMProvider(
        name="OpenAI",
        provider_type="openai",
        base_url="https://api.openai.com/v1",
        api_key="",  # Should be configured via frontend
        config={"organization": None},
        is_active=True
    )
    db.add(openai)

    # 3. Google Provider
    google = LLMProvider(
        name="Google",
        provider_type="google",
        base_url="https://generativelanguage.googleapis.com/v1",
        api_key="",  # Should be configured via frontend
        config={"version": "v1"},
        is_active=True
    )
    db.add(google)

    db.commit()

    # Create models for each provider
    models = [
        # Anthropic models
        {
            "name": "Claude 3.5 Sonnet",
            "model_id": "claude-3-5-sonnet-20241022",
            "provider": anthropic,
            "description": "Most intelligent model for complex reasoning tasks",
            "context_length": 200000,
            "max_tokens": 8192,
            "temperature": 0.7,
            "cost_per_token": 0.000003,
            "capabilities": {"planner": True, "developer": True, "tester": True, "project_manager": True},
            "config": {"max_tokens": 8192}
        },
        {
            "name": "Claude 3 Opus",
            "model_id": "claude-3-opus-20240229",
            "provider": anthropic,
            "description": "Most powerful model for highly complex tasks",
            "context_length": 200000,
            "max_tokens": 4096,
            "temperature": 0.7,
            "cost_per_token": 0.000015,
            "capabilities": {"planner": True, "project_manager": True},
            "config": {"max_tokens": 4096}
        },
        {
            "name": "Claude 3 Haiku",
            "model_id": "claude-3-haiku-20240307",
            "provider": anthropic,
            "description": "Fast and efficient model for simple tasks",
            "context_length": 200000,
            "max_tokens": 4096,
            "temperature": 0.7,
            "cost_per_token": 0.00000025,
            "capabilities": {"developer": True, "tester": True},
            "config": {"max_tokens": 4096}
        },

        # OpenAI models
        {
            "name": "GPT-4 Turbo",
            "model_id": "gpt-4-turbo-preview",
            "provider": openai,
            "description": "Latest GPT-4 with improved capabilities",
            "context_length": 128000,
            "max_tokens": 4096,
            "temperature": 0.7,
            "cost_per_token": 0.00001,
            "capabilities": {"planner": True, "developer": True, "tester": True, "project_manager": True},
            "config": {"max_tokens": 4096}
        },
        {
            "name": "GPT-3.5 Turbo",
            "model_id": "gpt-3.5-turbo",
            "provider": openai,
            "description": "Fast and cost-effective model",
            "context_length": 16385,
            "max_tokens": 4096,
            "temperature": 0.7,
            "cost_per_token": 0.0000005,
            "capabilities": {"developer": True, "tester": True},
            "config": {"max_tokens": 4096}
        },

        # Google models
        {
            "name": "Gemini 1.5 Pro",
            "model_id": "gemini-1.5-pro",
            "provider": google,
            "description": "Google's most capable multimodal model",
            "context_length": 1000000,
            "max_tokens": 8192,
            "temperature": 0.7,
            "cost_per_token": 0.0000025,
            "capabilities": {"planner": True, "developer": True, "tester": True},
            "config": {"max_output_tokens": 8192}
        },
        {
            "name": "Gemini 1.5 Flash",
            "model_id": "gemini-1.5-flash",
            "provider": google,
            "description": "Fast and efficient model from Google",
            "context_length": 1000000,
            "max_tokens": 8192,
            "temperature": 0.7,
            "cost_per_token": 0.0000005,
            "capabilities": {"developer": True, "tester": True},
            "config": {"max_output_tokens": 8192}
        }
    ]

    for model_data in models:
        model = LLMModel(
            name=model_data["name"],
            model_id=model_data["model_id"],
            provider_id=model_data["provider"].id,
            description=model_data["description"],
            context_length=model_data["context_length"],
            max_tokens=model_data["max_tokens"],
            temperature=model_data["temperature"],
            cost_per_token=model_data["cost_per_token"],
            capabilities=model_data["capabilities"],
            config=model_data["config"],
            is_active=True
        )
        db.add(model)

    db.commit()
    print(f"Created {len(models)} sample models")

    # Create default agent assignments
    assignments = [
        {"agent_role": "planner", "model_name": "Claude 3.5 Sonnet", "is_default": True},
        {"agent_role": "project_manager", "model_name": "GPT-4 Turbo", "is_default": True},
        {"agent_role": "developer", "model_name": "Claude 3 Haiku", "is_default": True},
        {"agent_role": "tester", "model_name": "Gemini 1.5 Flash", "is_default": True},
    ]

    for assignment_data in assignments:
        # Find the model
        model = db.query(LLMModel).filter(
            LLMModel.name == assignment_data["model_name"]
        ).first()

        if model:
            assignment = AgentModelAssignment(
                agent_role=assignment_data["agent_role"],
                model_id=model.id,
                is_default=assignment_data["is_default"]
            )
            db.add(assignment)

    db.commit()
    print(f"Created {len(assignments)} default agent assignments")

    return True


def main():
    """Main entry point."""
    try:
        # Create all tables
        print("Creating database tables...")
        Base.metadata.create_all(bind=engine)
        print("Tables created successfully")

        # Create sample data
        with SessionLocal() as db:
            create_sample_data(db)

        print("\nDatabase initialization complete!")
        print("\nSample data created:")
        print("  - 3 LLM Providers (Anthropic, OpenAI, Google)")
        print("  - 7 LLM Models (Claude, GPT, Gemini variants)")
        print("  - 4 Default Agent Assignments")
        print("\nYou can now configure models via the API at /api/models")

    except Exception as e:
        print(f"Error initializing database: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()